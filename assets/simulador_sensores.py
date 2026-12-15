#!/usr/bin/env python3
"""Simulador de sensores en PostgreSQL + Panel de Control Interactivo de los 5 Protocolos.

Uso:
    python assets/simulador_sensores.py             # Abre el panel interactivo en Flet
    python assets/simulador_sensores.py --headless  # Ejecución continua en terminal
"""
from datetime import datetime
from pathlib import Path
import random
import sys
import threading
import time

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import flet as ft

from modelo.bares_modelo import BaresModelo, ABIERTO, TEMPORAL
from modelo.database_modelo import obtener_bd, ahora
from modelo.reservas_modelo import ReservasModelo
from modelo.sensores_modelo import SensoresModelo
from controlador.sensores_controlador import (
    UMBRAL_CAUDAL_INUNDACION,
    UMBRAL_TEMP_INCENDIO,
    UMBRAL_TEMP_FRIO,
    umbral_ruido_actual,
)

UNIDADES = {
    "temperatura": "°C",
    "caudal": "L/min",
    "humedad": "%",
    "ruido": "dB",
    "calidad_aire": "µg/m³",
}


class MotorSimulador:
    def __init__(self):
        self.bd = obtener_bd()
        self.bares = BaresModelo(self.bd)
        self.sensores = SensoresModelo(self.bd)
        self.reservas = ReservasModelo(self.bd)
        self.estado_actual: dict[str, dict] = {}
        self.forzados: dict[str, dict] = {}
        self.ultimo_mensaje: str = "Listo para simular"

    def _registrar(self, msg: str):
        self.ultimo_mensaje = f"[{datetime.now():%H:%M:%S}] {msg}"
        print(self.ultimo_mensaje)

    def _valores_base(self, bar: dict) -> dict:
        abierto = bar["estado"] == ABIERTO
        prev = self.estado_actual.get(bar["id"], {})
        if not abierto:
            return {
                "aforo": 0,
                "temperatura": round(random.uniform(16.0, 19.0), 1),
                "caudal": 0.0,
                "humedad": round(random.uniform(42.0, 52.0), 1),
                "ruido": round(random.uniform(32.0, 38.0), 1),
                "calidad_aire": round(random.uniform(10.0, 18.0), 1),
            }
        cap = bar["capacidad"]
        prev_af = prev.get("aforo", random.randint(0, max(1, cap // 2)))
        delta_af = random.randint(-2, 3)
        aforo = max(0, min(cap, prev_af + delta_af))
        return {
            "aforo": aforo,
            "temperatura": round(min(26.0, max(18.0, prev.get("temperatura", 21.5) + random.uniform(-0.4, 0.4))), 1),
            "caudal": round(max(0.0, min(6.0, prev.get("caudal", 1.2) + random.uniform(-0.3, 0.3))), 1),
            "humedad": round(min(68.0, max(38.0, prev.get("humedad", 48.0) + random.uniform(-1.0, 1.0))), 1),
            "ruido": round(min(62.0, max(45.0, prev.get("ruido", 54.0) + random.uniform(-2.0, 2.0))), 1),
            "calidad_aire": round(min(45.0, max(12.0, prev.get("calidad_aire", 22.0) + random.uniform(-2.0, 2.0))), 1),
        }

    def reabrir_si_protocolo(self, bar_ids: list[str]):
        """Reabre los locales que estuvieran cerrados por un protocolo anterior para poder probar otro."""
        for b in self.bares.listar_activos():
            if b["id"] in bar_ids and b["estado"] == TEMPORAL and b.get("cerrado_por") == "protocolo":
                self.bares.cambiar_estado(b["id"], ABIERTO)

    def aplicar_manual(self, bar_ids: list[str], valores: dict, reabrir_previos: bool = False):
        if reabrir_previos:
            self.reabrir_si_protocolo(bar_ids)
        for bid in bar_ids:
            self.forzados[bid] = dict(valores)
        self.tick()

    def restablecer_normal(self):
        self.forzados.clear()
        activos = self.bares.listar_activos()
        self.reabrir_si_protocolo([b["id"] for b in activos])
        self.tick()

    def tick(self):
        activos = self.bares.listar_activos()
        if not activos:
            return

        for ev in self.sensores.tomar_eventos():
            bar_ev = next((b for b in activos if b["numero"] == ev["numero"]), None)
            if not bar_ev:
                continue
            tipo = ev["tipo"]
            bid = bar_ev["id"]
            if tipo == "fuego":
                self.forzados[bid] = {"temperatura": 64.0}
            elif tipo in ("fuga", "inundacion"):
                self.forzados[bid] = {"caudal": 33.0}
            elif tipo == "frio":
                self.reabrir_si_protocolo([bid])
                self.forzados[bid] = {"temperatura": 10.5}
            elif tipo == "ruido":
                self.reabrir_si_protocolo([bid])
                self.forzados[bid] = {"ruido": 92.0}
            elif tipo == "llenazo":
                self.reabrir_si_protocolo([bid])
                self.forzados[bid] = {"aforo": bar_ev["capacidad"]}
            self._registrar(f"Evento remoto recibido: {tipo} -> Local {ev['numero']}")

        # Refrescar activos tras posibles reaperturas
        activos = self.bares.listar_activos()
        ts = ahora()
        limite_ruido = umbral_ruido_actual()
        inundacion_detectada = False
        registros = []
        lecturas = []

        for bar in activos:
            bid = bar["id"]
            vals = self._valores_base(bar)
            if bid in self.forzados:
                vals.update(self.forzados[bid])
            self.estado_actual[bid] = vals

            abierto = bar["estado"] == ABIERTO
            cap = bar["capacidad"]
            aforo = min(int(vals["aforo"]), cap) if abierto else 0
            alertas = {}

            temp = float(vals["temperatura"])
            caudal = float(vals["caudal"])
            humedad = float(vals["humedad"])
            ruido = float(vals["ruido"])
            aire = float(vals["calidad_aire"])

            # 1. Protocolo de Caudal (Inundación en bajos)
            if caudal > UMBRAL_CAUDAL_INUNDACION:
                inundacion_detectada = True
                alertas["inundacion"] = {"desde": ts, "ticks": 1}

            # 2. Protocolo de Altas Temperaturas (Incendio)
            if temp > UMBRAL_TEMP_INCENDIO:
                alertas["fuego"] = {"desde": ts, "ticks": 1}
                if abierto:
                    self.bares.cambiar_estado(bid, TEMPORAL, cerrado_por="protocolo")
                    n_can = self.reservas.cancelar_por_bar(
                        bid, "Cancelada automáticamente por protocolo de incendio."
                    )
                    abierto = False
                    aforo = 0
                    self._registrar(
                        f"PROTOCOLO INCENDIO en «{bar['nombre']}»: cerrado y {n_can} reservas canceladas."
                    )

            # 3. Protocolo de Bajas Temperaturas (Aviso preventivo frío)
            if abierto and temp < UMBRAL_TEMP_FRIO:
                alertas["frio"] = {"desde": ts, "ticks": 1}

            # 4. Protocolo de Ruido (Control acústico nocturno)
            if abierto and ruido > limite_ruido:
                alertas["ruido"] = {"desde": ts, "ticks": 1}

            # 5. Protocolo de Proximidad (Aforo máximo)
            if abierto and aforo >= cap:
                alertas["llenazo"] = {"desde": ts, "ticks": 1}

            estados_sensor = {
                "temperatura": "critico" if temp > UMBRAL_TEMP_INCENDIO else ("aviso" if temp < UMBRAL_TEMP_FRIO else "normal"),
                "caudal": "critico" if caudal > UMBRAL_CAUDAL_INUNDACION else ("aviso" if caudal > 15.0 else "normal"),
                "humedad": "critico" if humedad > 88.0 else ("aviso" if humedad > 75.0 else "normal"),
                "ruido": "critico" if ruido > limite_ruido else ("aviso" if ruido > limite_ruido - 5 else "normal"),
                "calidad_aire": "critico" if aire > 100.0 else ("aviso" if aire > 60.0 else "normal"),
            }

            registros.append({
                "bar_id": bid,
                "abierto": abierto,
                "timestamp": ts,
                "aforo": {
                    "actual": aforo,
                    "maximo": cap,
                    "entradas": aforo,
                    "salidas": max(0, cap - aforo) if abierto else 0,
                },
                "alertas": alertas,
                "evento": None,
            })

            lecturas.append((
                bid, "aforo", float(aforo), "personas",
                "critico" if aforo >= cap and abierto else "normal", abierto, ts,
            ))
            for tipo_s, unidad in UNIDADES.items():
                lecturas.append((bid, tipo_s, float(vals[tipo_s]), unidad, estados_sensor[tipo_s], abierto, ts))

        self.sensores.guardar_tick(registros, lecturas)

        if inundacion_detectada:
            cerrados = self.bares.cerrar_todos_por_protocolo()
            canceladas = self.reservas.cancelar_todas_protocolo(
                "Cancelada automáticamente por protocolo de inundación en los bajos."
            )
            if cerrados or canceladas:
                self._registrar(
                    f"PROTOCOLO INUNDACIÓN GLOBAL: {cerrados} bares cerrados y {canceladas} reservas canceladas."
                )


def iniciar_panel_flet(page: ft.Page):
    page.title = "Simulador de Sensores & Protocolos · Divine Inspiratio"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#101117"
    page.padding = 20

    motor = MotorSimulador()
    auto_activo = {"valor": True}
    seleccion = {"destino": "todos"}
    lock_tick = threading.Lock()

    estado_lbl = ft.Text("Simulación automática: ACTIVA (cada 3 s)", color="#5fdc9a", weight=ft.FontWeight.BOLD)
    feedback_lbl = ft.Text("Pulsa un protocolo o ajusta los sliders para enviar valores.", size=12, color="#7c9bff")

    s_temp = ft.Slider(min=0, max=80, divisions=160, value=21.5, label="{value} °C")
    s_caudal = ft.Slider(min=0, max=40, divisions=80, value=1.5, label="{value} L/min")
    s_hum = ft.Slider(min=0, max=100, divisions=100, value=48, label="{value} %")
    s_ruido = ft.Slider(min=30, max=120, divisions=90, value=55, label="{value} dB")
    s_aire = ft.Slider(min=0, max=150, divisions=150, value=22, label="{value} µg/m³")
    s_aforo = ft.Slider(min=0, max=200, divisions=200, value=10, label="{value} pers.")

    lbl_temp = ft.Text("21.5 °C", width=85, color="#ffffff")
    lbl_caudal = ft.Text("1.5 L/min", width=85, color="#ffffff")
    lbl_hum = ft.Text("48 %", width=85, color="#ffffff")
    lbl_ruido = ft.Text("55 dB", width=85, color="#ffffff")
    lbl_aire = ft.Text("22 µg/m³", width=85, color="#ffffff")
    lbl_aforo = ft.Text("10 pers.", width=85, color="#ffffff")

    def enlazar_slider(slider, lbl, sufijo, dec=1):
        def on_ch(e):
            v = round(slider.value, dec) if dec else int(round(slider.value))
            lbl.value = f"{v} {sufijo}"
            page.update()
        slider.on_change = on_ch

    enlazar_slider(s_temp, lbl_temp, "°C", 1)
    enlazar_slider(s_caudal, lbl_caudal, "L/min", 1)
    enlazar_slider(s_hum, lbl_hum, "%", 0)
    enlazar_slider(s_ruido, lbl_ruido, "dB", 0)
    enlazar_slider(s_aire, lbl_aire, "µg/m³", 0)
    enlazar_slider(s_aforo, lbl_aforo, "pers.", 0)

    selector_row = ft.Row(wrap=True, spacing=8)

    def reconstruir_selector():
        bares = motor.bares.listar_activos()
        opciones = [("todos", "Toda la calle (1-5)")] + [
            (b["id"], f"Local {b['numero']} · {b['nombre']} (cap. {b['capacidad']})") for b in bares
        ]
        selector_row.controls = [
            ft.Container(
                content=ft.Text(
                    etq,
                    size=12,
                    weight=ft.FontWeight.BOLD,
                    color="#0f1220" if seleccion["destino"] == k else "#ffffff",
                ),
                bgcolor="#7c9bff" if seleccion["destino"] == k else "#1b1e2a",
                border=ft.Border.all(1, "#2f3342"),
                border_radius=16,
                padding=ft.Padding(left=12, right=12, top=6, bottom=6),
                ink=True,
                on_click=lambda e, k=k: elegir_destino(k),
            )
            for k, etq in opciones
        ]

    def elegir_destino(k):
        seleccion["destino"] = k
        bares = motor.bares.listar_activos()
        if k != "todos":
            bar_sel = next((b for b in bares if b["id"] == k), None)
            if bar_sel:
                cap = max(1, int(bar_sel["capacidad"]))
                s_aforo.max = max(cap, 50)
                s_aforo.divisions = int(s_aforo.max)
                if s_aforo.value > cap:
                    s_aforo.value = cap
                    lbl_aforo.value = f"{cap} pers."
        reconstruir_selector()
        page.update()

    def ids_objetivo() -> list[str]:
        bares = motor.bares.listar_activos()
        if seleccion["destino"] == "todos":
            return [b["id"] for b in bares]
        return [seleccion["destino"]]

    def aplicar_sliders(e):
        with lock_tick:
            ids = ids_objetivo()
            if not ids:
                feedback_lbl.value = "No hay bares dados de alta en la calle."
                page.update()
                return
            vals = {
                "temperatura": round(s_temp.value, 1),
                "caudal": round(s_caudal.value, 1),
                "humedad": round(s_hum.value, 1),
                "ruido": round(s_ruido.value, 1),
                "calidad_aire": round(s_aire.value, 1),
                "aforo": int(round(s_aforo.value)),
            }
            seguro = vals["temperatura"] <= UMBRAL_TEMP_INCENDIO and vals["caudal"] <= UMBRAL_CAUDAL_INUNDACION
            motor.aplicar_manual(ids, vals, reabrir_previos=seguro)
            feedback_lbl.value = (
                f"Aplicado ({len(ids)} local/es): Temp {vals['temperatura']}°C · "
                f"Caudal {vals['caudal']} L/min · Ruido {vals['ruido']} dB · Aforo {vals['aforo']}"
            )
            reconstruir_selector()
        page.update()

    def disparar_protocolo(tipo: str):
        with lock_tick:
            bares = motor.bares.listar_activos()
            if not bares:
                feedback_lbl.value = "No hay bares activos para disparar el protocolo."
                page.update()
                return
            ids = ids_objetivo()
            if tipo == "inundacion":
                s_caudal.value = 32.0
                lbl_caudal.value = "32.0 L/min"
                motor.aplicar_manual([b["id"] for b in bares], {"caudal": 32.0}, reabrir_previos=False)
                feedback_lbl.value = "Protocolo 1 activado: Caudal 32.0 L/min -> Todos los locales cerrados."
            elif tipo == "incendio":
                objetivo = [ids[0]]
                bar_obj = next((b for b in bares if b["id"] == objetivo[0]), bares[0])
                s_temp.value = 62.0
                lbl_temp.value = "62.0 °C"
                motor.aplicar_manual(objetivo, {"temperatura": 62.0}, reabrir_previos=False)
                feedback_lbl.value = f"Protocolo 2 activado: 62.0 °C en «{bar_obj['nombre']}» -> Incendio y cierre."
            elif tipo == "frio":
                s_temp.value = 10.5
                lbl_temp.value = "10.5 °C"
                motor.aplicar_manual(ids, {"temperatura": 10.5}, reabrir_previos=True)
                feedback_lbl.value = "Protocolo 3 activado: 10.5 °C -> Aviso preventivo de frío enviado."
            elif tipo == "ruido":
                s_ruido.value = 92
                lbl_ruido.value = "92 dB"
                motor.aplicar_manual(ids, {"ruido": 92.0}, reabrir_previos=True)
                feedback_lbl.value = "Protocolo 4 activado: 92 dB -> Notificación acústica enviada a Policía."
            elif tipo == "proximidad":
                cap_max = 0
                motor.reabrir_si_protocolo(ids)
                for b in bares:
                    if b["id"] in ids:
                        cap_b = int(b["capacidad"])
                        cap_max = max(cap_max, cap_b)
                        motor.forzados[b["id"]] = {"aforo": cap_b}
                s_aforo.max = max(200, cap_max)
                s_aforo.divisions = int(s_aforo.max)
                s_aforo.value = cap_max
                lbl_aforo.value = f"{cap_max} pers."
                motor.tick()
                feedback_lbl.value = "Protocolo 5 activado: Aforo al 100% -> Local(es) marcado(s) como LLENO."
            elif tipo == "normal":
                s_temp.value, lbl_temp.value = 21.5, "21.5 °C"
                s_caudal.value, lbl_caudal.value = 1.5, "1.5 L/min"
                s_hum.value, lbl_hum.value = 48, "48 %"
                s_ruido.value, lbl_ruido.value = 55, "55 dB"
                s_aire.value, lbl_aire.value = 22, "22 µg/m³"
                s_aforo.value, lbl_aforo.value = 8, "8 pers."
                motor.restablecer_normal()
                feedback_lbl.value = "Valores normales restablecidos y locales reabiertos."
            reconstruir_selector()
        page.update()

    def toggle_auto(e):
        auto_activo["valor"] = not auto_activo["valor"]
        estado_lbl.value = (
            "Simulación automática: ACTIVA (cada 3 s)"
            if auto_activo["valor"]
            else "Simulación automática: PAUSADA (solo manual)"
        )
        estado_lbl.color = "#5fdc9a" if auto_activo["valor"] else "#f0b35a"
        page.update()

    def fila_slider(titulo, slider, lbl):
        return ft.Row(
            [
                ft.Text(titulo, width=160, color="#8b8fa3", size=13),
                ft.Container(content=slider, expand=True),
                lbl,
            ],
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    def btn_proto(texto, color_bg, color_txt, clave):
        return ft.Container(
            content=ft.Text(texto, size=12, weight=ft.FontWeight.BOLD, color=color_txt),
            bgcolor=color_bg,
            border_radius=10,
            padding=ft.Padding(left=12, right=12, top=9, bottom=9),
            ink=True,
            on_click=lambda e, c=clave: disparar_protocolo(c),
        )

    reconstruir_selector()
    with lock_tick:
        motor.tick()

    panel = ft.Column(
        [
            ft.Row(
                [
                    ft.Text("Panel de Control del Simulador IoT", size=22, weight=ft.FontWeight.BOLD, color="#ffffff"),
                    estado_lbl,
                    ft.OutlinedButton(content=ft.Text("Pausar / Reanudar"), on_click=toggle_auto),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
            feedback_lbl,
            ft.Text("1. Selecciona el ámbito objetivo:", size=13, color="#8b8fa3"),
            selector_row,
            ft.Container(
                bgcolor="#1b1e2a",
                border=ft.Border.all(1, "#2f3342"),
                border_radius=14,
                padding=16,
                content=ft.Column(
                    [
                        ft.Text("2. Disparo rápido de los 5 Protocolos de Emergencia", size=15, weight=ft.FontWeight.BOLD),
                        ft.Row(
                            [
                                btn_proto("1. Caudal / Inundación (Global)", "#3d2230", "#ff8a9a", "inundacion"),
                                btn_proto("2. Altas Temp. / Incendio", "#3d2230", "#ff8a9a", "incendio"),
                                btn_proto("3. Bajas Temp. / Aviso Frío", "#222a47", "#7c9bff", "frio"),
                                btn_proto("4. Ruido Nocturno (Policía)", "#3d3020", "#f0b35a", "ruido"),
                                btn_proto("5. Proximidad / Llenazo", "#3d3020", "#f0b35a", "proximidad"),
                                btn_proto("Restablecer Normales", "#1c3a2e", "#5fdc9a", "normal"),
                            ],
                            wrap=True,
                            spacing=8,
                        ),
                    ],
                    spacing=10,
                ),
            ),
            ft.Container(
                bgcolor="#1b1e2a",
                border=ft.Border.all(1, "#2f3342"),
                border_radius=14,
                padding=16,
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text("3. Ajuste manual de sensores", size=15, weight=ft.FontWeight.BOLD),
                                ft.Container(
                                    content=ft.Text(
                                        "Aplicar valores ahora",
                                        size=13,
                                        weight=ft.FontWeight.BOLD,
                                        color="#0f1220",
                                    ),
                                    bgcolor="#7c9bff",
                                    border_radius=10,
                                    padding=ft.Padding(left=14, right=14, top=8, bottom=8),
                                    ink=True,
                                    on_click=aplicar_sliders,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        fila_slider("Temperatura (°C)", s_temp, lbl_temp),
                        fila_slider("Caudal agua (L/min)", s_caudal, lbl_caudal),
                        fila_slider("Humedad (%)", s_hum, lbl_hum),
                        fila_slider("Ruido (dB)", s_ruido, lbl_ruido),
                        fila_slider("Calidad aire (µg/m³)", s_aire, lbl_aire),
                        fila_slider("Aforo (personas)", s_aforo, lbl_aforo),
                    ],
                    spacing=6,
                ),
            ),
        ],
        spacing=14,
        scroll=ft.ScrollMode.AUTO,
        expand=True,
    )

    page.add(panel)

    def bucle_fondo():
        while True:
            time.sleep(3.0)
            if auto_activo["valor"]:
                try:
                    with lock_tick:
                        motor.tick()
                        reconstruir_selector()
                    page.update()
                except Exception as ex:
                    print(f"Error en tick: {ex}")

    threading.Thread(target=bucle_fondo, daemon=True).start()


if __name__ == "__main__":
    if "--headless" in sys.argv:
        m = MotorSimulador()
        print("Simulador iniciado en modo terminal (--headless) conectado a Supabase.")
        while True:
            m.tick()
            time.sleep(3.0)
    else:
        (getattr(ft, "run", None) or ft.app)(iniciar_panel_flet)