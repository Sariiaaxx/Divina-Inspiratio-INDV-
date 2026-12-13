"""Mapa interactivo hexagonal tipo 'Bajos de Argüelles' con calle peatonal intermedia."""
import flet as ft
import flet.canvas as cv

from vista import componentes_vista as c
from controlador.crud_bares_controlador import ABIERTO, COLORES_BAR

ANCHO_HEX = 900
ALTO_HEX = 530


class MapaCalleVista:
    def __init__(self, page, auth, crud, sensores, reservas=None, conflictos=None, al_actualizar=None, al_ir=None):
        self.page = page
        self.auth = auth
        self.crud = crud
        self.sensores = sensores
        self.reservas = reservas
        self.conflictos = conflictos
        self.al_actualizar = al_actualizar
        self.al_ir = al_ir

    @property
    def usuario(self):
        return self.auth.usuario_actual or {}

    @property
    def rol(self):
        return self.usuario.get("rol")

    def _refrescar(self):
        if self.al_actualizar:
            self.al_actualizar()
        else:
            self.page.update()

    # ---------- calle / micro-plaza intermedia ----------
    def _calle_intermedia(self) -> ft.Control:
        marcas = [
            ft.Container(width=28, height=3, bgcolor=c.CALLE_MARCA, border_radius=2)
            for _ in range(9)
        ]
        return ft.Container(
            width=740,
            height=54,
            bgcolor=c.CALLE_BG,
            border=ft.Border(
                top=ft.BorderSide(2, c.CALLE_BORDE),
                bottom=ft.BorderSide(2, c.CALLE_BORDE),
            ),
            border_radius=10,
            padding=c.pad(16, 4),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Icon(ft.Icons.DIRECTIONS_WALK, size=14, color=c.SUAVE),
                            ft.Text(
                                "CALLE / MICRO-PLAZA PEATONAL · LOS BAJOS DE ARGÜELLES",
                                size=10,
                                weight=ft.FontWeight.BOLD,
                                color=c.SUAVE,
                            ),
                            ft.Icon(ft.Icons.PARK_OUTLINED, size=14, color=c.SUAVE),
                        ],
                        alignment=ft.MainAxisAlignment.CENTER,
                        spacing=8,
                    ),
                    ft.Row(marcas, alignment=ft.MainAxisAlignment.SPACE_EVENLY),
                ],
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=5,
            ),
        )

    def _pasaje_vertical(self) -> ft.Control:
        """Callejón peatonal entre el local 4 y el local 5 (como en el plano real)."""
        return ft.Container(
            width=44,
            height=148,
            bgcolor=c.CALLE_BG,
            border=ft.Border(
                left=ft.BorderSide(2, c.CALLE_BORDE),
                right=ft.BorderSide(2, c.CALLE_BORDE),
            ),
            border_radius=8,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                [
                    ft.Container(width=3, height=18, bgcolor=c.CALLE_MARCA, border_radius=2),
                    ft.Container(width=3, height=18, bgcolor=c.CALLE_MARCA, border_radius=2),
                    ft.Container(width=3, height=18, bgcolor=c.CALLE_MARCA, border_radius=2),
                ],
                alignment=ft.MainAxisAlignment.SPACE_EVENLY,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    # ---------- construcción principal ----------
    def construir(self) -> ft.Control:
        parcelas = self.sensores.estado_calle()
        fila_arriba = [self._parcela(p, ancho=225) for p in parcelas[:3]]
        fila_abajo = [
            self._parcela(parcelas[3], ancho=250),
            self._pasaje_vertical(),
            self._parcela(parcelas[4], ancho=250),
        ]

        hexagono = cv.Canvas(
            width=ANCHO_HEX,
            height=ALTO_HEX,
            shapes=[
                cv.Path(
                    [
                        cv.Path.MoveTo(120, 12),
                        cv.Path.LineTo(ANCHO_HEX - 120, 12),
                        cv.Path.LineTo(ANCHO_HEX - 16, ALTO_HEX / 2),
                        cv.Path.LineTo(ANCHO_HEX - 120, ALTO_HEX - 12),
                        cv.Path.LineTo(120, ALTO_HEX - 12),
                        cv.Path.LineTo(16, ALTO_HEX / 2),
                        cv.Path.Close(),
                    ],
                    paint=ft.Paint(color=c.HEX_FONDO, style=ft.PaintingStyle.FILL),
                ),
                cv.Path(
                    [
                        cv.Path.MoveTo(120, 12),
                        cv.Path.LineTo(ANCHO_HEX - 120, 12),
                        cv.Path.LineTo(ANCHO_HEX - 16, ALTO_HEX / 2),
                        cv.Path.LineTo(ANCHO_HEX - 120, ALTO_HEX - 12),
                        cv.Path.LineTo(120, ALTO_HEX - 12),
                        cv.Path.LineTo(16, ALTO_HEX / 2),
                        cv.Path.Close(),
                    ],
                    paint=ft.Paint(color=c.HEX_BORDE, stroke_width=3, style=ft.PaintingStyle.STROKE),
                ),
            ],
        )

        contenido_interior = ft.Container(
            width=ANCHO_HEX,
            height=ALTO_HEX,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                [
                    ft.Text("ZONA NORTE · BAJOS DE ARGÜELLES", size=11, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    ft.Row(fila_arriba, alignment=ft.MainAxisAlignment.CENTER, spacing=18),
                    self._calle_intermedia(),
                    ft.Row(fila_abajo, alignment=ft.MainAxisAlignment.CENTER, spacing=16),
                    ft.Text("Pulsa sobre cualquier parcela para interactuar según tu rol", size=11, color=c.SUAVE),
                ],
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                alignment=ft.MainAxisAlignment.CENTER,
                spacing=12,
            ),
        )

        mapa_stack = ft.Row(
            [ft.Stack([hexagono, contenido_interior], width=ANCHO_HEX, height=ALTO_HEX)],
            alignment=ft.MainAxisAlignment.CENTER,
            scroll=ft.ScrollMode.AUTO,
        )

        leyenda = ft.Row(
            [
                c.chip("Disponible", "gris"),
                c.chip("Abierto", "verde"),
                c.chip("Lleno / Protocolo", "rojo"),
                c.chip("Aviso Frío", "azul"),
            ],
            spacing=8,
            wrap=True,
        )

        bloques = [c.tarjeta(ft.Column([leyenda, mapa_stack], spacing=12), padding=18)]
        if self.rol == "vecino" and self.reservas:
            bloques.append(self._tarjeta_mis_reservas())
        return ft.Column(bloques, spacing=16)

    # ---------- parcela rectangular ----------
    def _parcela(self, info: dict, ancho: int) -> ft.Control:
        num = info["numero"]
        bar = info["bar"]
        if bar is None:
            puede_reclamar = self.rol == "propietario" and self.crud.mi_local() is None
            sub = "Pulsa para reclamar parcela" if puede_reclamar else "Parcela disponible"
            return ft.Container(
                width=ancho,
                height=148,
                bgcolor=c.PARCELA_VACIA_BG,
                border=ft.Border.all(2, c.BORDE),
                border_radius=14,
                padding=14,
                ink=True,
                tooltip=f"Parcela {num} · Disponible",
                on_click=lambda e, n=num: self._al_pulsar_vacia(n),
                content=ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(f"Nº {num}", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                                c.chip("Disponible", "gris"),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                        ),
                        ft.Container(expand=True),
                        ft.Text("Sin propietario", size=15, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                        ft.Text(sub, size=11, color=c.SUAVE),
                    ],
                    spacing=4,
                ),
            )

        color_bar = bar.get("color") or c.ACENTO
        disp = info["disponibilidad"]
        ocup = min(info["aforo_actual"] + info["reservado"], info["capacidad"])
        cap = info["capacidad"]

        if disp == "protocolo":
            chip_est = c.chip("Cerrado protocolo", "rojo")
        elif disp == "cerrado":
            chip_est = c.chip("Cerrado", "ambar")
        elif disp == "lleno":
            chip_est = c.chip("LLENO", "rojo")
        elif disp == "casi_lleno":
            chip_est = c.chip("Casi lleno", "ambar")
        else:
            chip_est = c.chip("Abierto", "verde")

        extras = []
        if info.get("aviso_frio"):
            extras.append(ft.Text("❄ Frío interior", size=11, color=c.AZUL_T, weight=ft.FontWeight.BOLD))

        tip_lineas = [
            f"Local {num}: {bar['nombre']}",
            f"Estado: {bar['estado']} ({disp or 'sin datos'})",
            f"Aforo: {info['aforo_actual']}/{cap} (+{info['reservado']} reservadas aceptadas)",
            f"Horario: {bar['apertura']} – {bar['cierre']}",
        ]
        if info.get("aviso_frio"):
            tip_lineas.append("Aviso: Temperatura baja en el interior")

        return ft.Container(
            width=ancho,
            height=148,
            bgcolor=c.PARCELA_BG,
            border=ft.Border.all(2.5, color_bar),
            border_radius=14,
            padding=12,
            ink=True,
            tooltip="\n".join(tip_lineas),
            on_click=lambda e, inf=info: self._al_pulsar_bar(inf),
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(width=12, height=12, border_radius=6, bgcolor=color_bar),
                            ft.Text(f"Nº {num}", size=11, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                            ft.Container(expand=True),
                            chip_est,
                        ],
                        spacing=6,
                    ),
                    ft.Text(bar["nombre"], size=16, weight=ft.FontWeight.BOLD, color=c.TEXTO, no_wrap=True),
                    ft.Text(f"Horario: {bar['apertura']} – {bar['cierre']}", size=11, color=c.SUAVE),
                    c.barra_aforo(ocup, cap, ancho - 28),
                    ft.Row(
                        [
                            ft.Text(f"Ocupación: {ocup}/{cap}", size=11, color=c.TEXTO),
                            ft.Container(expand=True),
                            *extras,
                        ]
                    ),
                ],
                spacing=5,
            ),
        )

    # ---------- acciones al pulsar parcela vacía ----------
    def _al_pulsar_vacia(self, numero: int):
        if self.rol != "propietario":
            c.notificar(self.page, f"La parcela {numero} está libre para un nuevo propietario.")
            return
        if self.crud.mi_local() is not None:
            c.notificar(self.page, "Ya tienes un local asignado en los Bajos.", error=True)
            return
        self._modal_crear_bar(numero)

    def _modal_crear_bar(self, numero: int):
        nombre = c.campo("Nombre del bar")
        cap = c.campo("Aforo máximo (personas)", "40", keyboard_type=ft.KeyboardType.NUMBER)
        ape = c.campo("Apertura (HH:MM)", "18:00", expand=True)
        cie = c.campo("Cierre (HH:MM)", "02:00", expand=True)
        color_sel = {"valor": COLORES_BAR[0][0]}
        error = ft.Text("", size=12, color=c.ERROR)
        swatches = ft.Row(spacing=8)

        def pintar_swatches():
            swatches.controls = [
                ft.Container(
                    width=30,
                    height=30,
                    border_radius=15,
                    bgcolor=hex_c,
                    border=ft.Border.all(3, c.TEXTO if color_sel["valor"] == hex_c else c.BG),
                    tooltip=etq,
                    ink=True,
                    on_click=lambda e, h=hex_c: elegir_color(h),
                )
                for hex_c, etq in COLORES_BAR
            ]

        def elegir_color(h):
            color_sel["valor"] = h
            pintar_swatches()
            self.page.update()

        pintar_swatches()

        def guardar(dlg):
            ok, msg = self.crud.crear_local(
                nombre.value, cap.value, numero, ape.value, cie.value, color_sel["valor"]
            )
            if ok:
                c.cerrar_dialogo(self.page, dlg)
                c.notificar(self.page, msg)
                self._refrescar()
            else:
                error.value = msg
                self.page.update()

        c.dialogo(
            self.page,
            f"Reclamar Parcela Nº {numero}",
            ft.Column(
                [
                    nombre,
                    cap,
                    ft.Text("Color identificativo en el mapa:", size=12, color=c.SUAVE),
                    swatches,
                    ft.Row([ape, cie], spacing=10),
                    error,
                ],
                tight=True,
                width=390,
                spacing=10,
            ),
            "Crear mi bar",
            guardar,
        )

    # ---------- acciones al pulsar bar existente ----------
    def _al_pulsar_bar(self, info: dict):
        bar = info["bar"]
        if self.rol == "propietario":
            if bar["propietario_id"] == self.usuario.get("id"):
                self._modal_propietario_propio(info)
            else:
                c.notificar(self.page, f"«{bar['nombre']}» pertenece a otro propietario (solo lectura).")
        elif self.rol in ("autoridad", "admin"):
            self._modal_inspeccion_autoridad(info)
        else:
            self._modal_vecino_bar(info)

    def _modal_propietario_propio(self, info: dict):
        bar = info["bar"]
        indicadores = self.sensores.indicadores(bar["id"])
        resumen = [
            ft.Text(f"{i['titulo']}: {i['valor']} {i['unidad']} ({i['detalle']})", size=12, color=c.TEXTO)
            for i in indicadores
        ] or [ft.Text("Esperando lecturas de sensores…", size=12, color=c.SUAVE)]

        todas_res = self.reservas.reservas_de_bar(bar["id"]) if self.reservas else []
        pendientes = [r for r in todas_res if r.get("estado") == "pendiente"]
        aceptadas = [r for r in todas_res if r.get("estado") == "activa"]

        def gestionar_res(dlg, rid: str, accion: str):
            if accion == "aceptar":
                ok, msg = self.reservas.aceptar_reserva(rid)
            elif accion == "rechazar":
                ok, msg = self.reservas.rechazar_reserva(rid)
            else:
                ok, msg = self.reservas.finalizar_reserva(rid)
            c.cerrar_dialogo(self.page, dlg)
            c.notificar(self.page, msg, error=not ok)
            self._refrescar()

        abierto = bar["estado"] == ABIERTO

        def toggle_estado(dlg):
            res = self.crud.cerrar_temporal(bar["id"]) if abierto else self.crud.abrir(bar["id"])
            c.cerrar_dialogo(self.page, dlg)
            ok, msg = res
            c.notificar(self.page, msg, error=not ok)
            self._refrescar()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=c.PANEL,
            title=ft.Text(
                f"Mi local · {bar['nombre']} (Nº {bar['numero']})",
                color=c.TEXTO,
                weight=ft.FontWeight.BOLD,
            ),
            content=ft.Column(
                [
                    ft.Text(
                        f"Horario: {bar['apertura']} – {bar['cierre']} · Capacidad: {bar['capacidad']}",
                        color=c.SUAVE,
                    ),
                    ft.Divider(color=c.BORDE),
                    ft.Text("Sensores en tiempo real:", weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    *resumen,
                    ft.Divider(color=c.BORDE),
                    ft.Text(
                        f"Solicitudes pendientes ({len(pendientes)}):",
                        weight=ft.FontWeight.BOLD,
                        color=c.AMBAR_T if pendientes else c.TEXTO,
                    ),
                ],
                tight=True,
                width=470,
                spacing=8,
                scroll=ft.ScrollMode.AUTO,
            ),
            actions=[
                ft.TextButton(
                    content=ft.Text("Cerrar", color=c.SUAVE),
                    on_click=lambda e: c.cerrar_dialogo(self.page, dlg),
                ),
                ft.TextButton(
                    content=ft.Text(
                        "Cerrar temporalmente" if abierto else "Reabrir local",
                        color=c.ACENTO,
                        weight=ft.FontWeight.BOLD,
                    ),
                    on_click=lambda e: toggle_estado(dlg),
                ),
            ],
        )

        if pendientes:
            for r in pendientes:
                dlg.content.controls.append(
                    ft.Row(
                        [
                            ft.Text(
                                f"• {r['usuario_nombre']} ({r['personas']} pers.) — {r['motivo']}",
                                size=12,
                                color=c.TEXTO,
                                expand=True,
                            ),
                            c.boton(
                                "Aceptar",
                                lambda e, rid=r["id"]: gestionar_res(dlg, rid, "aceptar"),
                                "primario",
                                pequeno=True,
                            ),
                            c.boton(
                                "Rechazar",
                                lambda e, rid=r["id"]: gestionar_res(dlg, rid, "rechazar"),
                                "peligro",
                                pequeno=True,
                            ),
                        ],
                        spacing=6,
                    )
                )
        else:
            dlg.content.controls.append(
                ft.Text("Sin solicitudes pendientes.", size=12, color=c.SUAVE)
            )

        dlg.content.controls.append(
            ft.Text(
                f"Reservas aceptadas en curso ({len(aceptadas)}):",
                weight=ft.FontWeight.BOLD,
                color=c.VERDE_T if aceptadas else c.TEXTO,
            )
        )
        if aceptadas:
            for r in aceptadas:
                dlg.content.controls.append(
                    ft.Row(
                        [
                            ft.Text(
                                f"• {r['usuario_nombre']} (+{r['personas']} pers.) — {r['motivo']}",
                                size=12,
                                color=c.TEXTO,
                                expand=True,
                            ),
                            c.boton(
                                "Finalizar",
                                lambda e, rid=r["id"]: gestionar_res(dlg, rid, "finalizar"),
                                "suave",
                                pequeno=True,
                            ),
                        ],
                        spacing=6,
                    )
                )
        else:
            dlg.content.controls.append(
                ft.Text("Sin reservas aceptadas en curso.", size=12, color=c.SUAVE)
            )

        c.abrir_dialogo(self.page, dlg)

    def _modal_inspeccion_autoridad(self, info: dict):
        bar = info["bar"]
        indicadores = self.sensores.indicadores(bar["id"])
        lista_ind = [
            ft.Text(f"• {i['titulo']}: {i['valor']} {i['unidad']} — {i['detalle']}", size=12, color=c.TEXTO)
            for i in indicadores
        ] or [ft.Text("Sin lecturas recientes.", size=12, color=c.SUAVE)]

        conflictos_bar = self.conflictos.pendientes(bar["id"]) if self.conflictos else []
        lista_conf = [
            ft.Text(
                f"⚠ [{cf['creado'][11:16]}] {cf['usuario_nombre']}: {cf['relato']}",
                size=12,
                color=c.AMBAR_T,
            )
            for cf in conflictos_bar
        ] or [ft.Text("Sin conflictos pendientes en este local.", size=12, color=c.SUAVE)]

        abierto = bar["estado"] == ABIERTO

        def accion_cierre(dlg):
            res = (
                self.crud.cerrar_temporal(bar["id"], por_protocolo=True)
                if abierto
                else self.crud.abrir(bar["id"])
            )
            c.cerrar_dialogo(self.page, dlg)
            ok, msg = res
            c.notificar(self.page, msg, error=not ok)
            self._refrescar()

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=c.PANEL,
            title=ft.Text(
                f"Inspección · Local {bar['numero']} ({bar['nombre']})",
                color=c.TEXTO,
                weight=ft.FontWeight.BOLD,
            ),
            content=ft.Column(
                [
                    ft.Text(
                        f"Estado: {bar['estado']} · Horario: {bar['apertura']} – {bar['cierre']}",
                        color=c.SUAVE,
                    ),
                    ft.Divider(color=c.BORDE),
                    ft.Text("Lecturas de sensores:", weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    *lista_ind,
                    ft.Divider(color=c.BORDE),
                    ft.Text("Conflictos reportados:", weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    *lista_conf,
                ],
                tight=True,
                width=450,
                spacing=6,
                scroll=ft.ScrollMode.AUTO,
            ),
            actions=[
                ft.TextButton(
                    content=ft.Text("Cerrar ventana", color=c.SUAVE),
                    on_click=lambda e: c.cerrar_dialogo(self.page, dlg),
                ),
                ft.TextButton(
                    content=ft.Text(
                        "Clausurar por protocolo" if abierto else "Levantar cierre / Reabrir",
                        color=c.ROJO_T if abierto else c.VERDE_T,
                        weight=ft.FontWeight.BOLD,
                    ),
                    on_click=lambda e: accion_cierre(dlg),
                ),
            ],
        )
        c.abrir_dialogo(self.page, dlg)

    def _modal_vecino_bar(self, info: dict):
        bar = info["bar"]
        disp = info["disponibilidad"]
        ocup = min(info["aforo_actual"] + info["reservado"], info["capacidad"])
        cap = info["capacidad"]

        personas = c.campo("Cantidad de personas", "2", keyboard_type=ft.KeyboardType.NUMBER)
        motivo = c.campo("Motivo o nota breve (ej. Cumpleaños de Ana)")
        firma = c.campo("Tu firma (nombre completo)", self.usuario.get("nombre", ""))
        error = ft.Text("", size=12, color=c.ERROR)

        avisos = []
        if info.get("aviso_frio"):
            avisos.append(c.aviso_info("Aviso: Temperatura baja en el interior del establecimiento."))
        if bar["estado"] != ABIERTO or disp in ("cerrado", "protocolo", "lleno"):
            avisos.append(
                ft.Text(
                    "Este establecimiento no admite reservas en este momento (cerrado, lleno o bajo protocolo).",
                    size=12,
                    color=c.ERROR,
                )
            )

        def confirmar_reserva(dlg):
            if not self.reservas:
                return
            ok, msg = self.reservas.reservar(bar["id"], personas.value, motivo.value, firma.value)
            if ok:
                c.cerrar_dialogo(self.page, dlg)
                c.notificar(self.page, msg)
                self._refrescar()
            else:
                error.value = msg
                self.page.update()

        def ir_a_conflictos(dlg):
            c.cerrar_dialogo(self.page, dlg)
            if self.al_ir:
                self.al_ir("conflictos")

        acciones = []
        if self.al_ir:
            acciones.append(
                ft.TextButton(
                    content=ft.Text("Informar conflicto", color=c.ROJO_T),
                    on_click=lambda e: ir_a_conflictos(dlg),
                )
            )
        acciones.extend(
            [
                ft.TextButton(
                    content=ft.Text("Cancelar", color=c.SUAVE),
                    on_click=lambda e: c.cerrar_dialogo(self.page, dlg),
                ),
                ft.TextButton(
                    content=ft.Text("Solicitar reserva", color=c.ACENTO, weight=ft.FontWeight.BOLD),
                    on_click=lambda e: confirmar_reserva(dlg),
                ),
            ]
        )

        dlg = ft.AlertDialog(
            modal=True,
            bgcolor=c.PANEL,
            title=ft.Text(f"{bar['nombre']} · Local {bar['numero']}", color=c.TEXTO, weight=ft.FontWeight.BOLD),
            content=ft.Column(
                [
                    ft.Text(
                        f"Horario: {bar['apertura']} – {bar['cierre']} · Ocupación: {ocup}/{cap} plazas",
                        color=c.SUAVE,
                    ),
                    *avisos,
                    ft.Divider(color=c.BORDE),
                    ft.Text("Solicitar reserva de aforo:", weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    personas,
                    motivo,
                    firma,
                    error,
                ],
                tight=True,
                width=410,
                spacing=10,
            ),
            actions=acciones,
        )
        c.abrir_dialogo(self.page, dlg)

    # ---------- listado de reservas del vecino ----------
    def _tarjeta_mis_reservas(self) -> ft.Control:
        lista = self.reservas.mis_reservas()
        pesos = [1.8, 0.9, 2.2, 1.8, 1.5, 1.4]
        filas = [c.fila(["Local", "Pers.", "Motivo", "Firma", "Estado", "Acción"], pesos, True)]
        if not lista:
            filas.append(
                ft.Container(padding=16, content=ft.Text("Aún no has realizado reservas.", color=c.SUAVE))
            )
        for r in lista:
            est = r["estado"]
            if est == "pendiente":
                chip_r = c.chip("Pendiente", "ambar")
                acc = c.boton(
                    "Cancelar", lambda e, rid=r["id"]: self._cancelar_res(rid), "peligro", pequeno=True
                )
            elif est == "activa":
                chip_r = c.chip("Aceptada", "verde")
                acc = c.boton(
                    "Cancelar", lambda e, rid=r["id"]: self._cancelar_res(rid), "peligro", pequeno=True
                )
            elif est == "finalizada":
                chip_r = c.chip("Finalizada", "azul")
                acc = ft.Text(r.get("motivo_cancelacion") or "Espacio restaurado", size=11, color=c.SUAVE)
            elif est == "nula":
                chip_r = c.chip("Nula", "rojo")
                acc = ft.Text(r.get("motivo_cancelacion") or "Rechazada por el local", size=11, color=c.ROJO_T)
            elif est == "cancelada_protocolo":
                chip_r = c.chip("Cancelada protocolo", "rojo")
                acc = ft.Text(r.get("motivo_cancelacion") or "Emergencia", size=11, color=c.ROJO_T)
            else:
                chip_r = c.chip(est.capitalize(), "gris")
                acc = ft.Text("—", color=c.SUAVE)
            filas.append(
                c.fila(
                    [
                        f"Nº {r['bar_numero']} · {r['bar_nombre']}",
                        str(r["personas"]),
                        r["motivo"],
                        r["firma"],
                        chip_r,
                        acc,
                    ],
                    pesos,
                )
            )
        return c.tarjeta(
            ft.Column(
                [
                    c.encabezado("Mis reservas", "Actualizadas según aprobación del propietario y protocolos"),
                    ft.Column(filas, spacing=0),
                ],
                spacing=10,
            )
        )

    def _cancelar_res(self, reserva_id: str):
        ok, msg = self.reservas.cancelar_reserva(reserva_id)
        c.notificar(self.page, msg, error=not ok)
        self._refrescar()