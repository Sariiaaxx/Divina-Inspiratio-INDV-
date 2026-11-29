"""Estructura común de los dashboards: sidebar, cabecera, alertas y refresco en vivo."""
import threading
import time
import traceback

import flet as ft

from vista import componentes_vista as c

INTERVALO_VISTA = 2.0  # segundos entre refrescos automáticos


class PanelBase:
    SECCIONES = []  # (clave, icono, etiqueta)

    def __init__(self, page, auth, crud, sensores):
        self.page, self.auth, self.crud, self.sensores = page, auth, crud, sensores
        self.seccion = self.SECCIONES[0][0]
        self._titulo = ft.Text(size=26, weight=ft.FontWeight.BOLD, color=c.TEXTO)
        self._subtitulo = ft.Text(size=14, color=c.SUAVE)
        self._nav = ft.Column(spacing=6)
        self._banner = ft.Column(spacing=8)
        self._cuerpo = ft.Column(spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)
        self._vistas = set()   # alertas ya notificadas en pantalla
        self._raiz = None

    @property
    def usuario(self):
        return self.auth.usuario_actual or {}

    def render(self, clave):
        """Devuelve (titulo, subtitulo, [controles]) de la sección."""
        raise NotImplementedError

    def en_vivo(self, clave):
        """False en secciones con formularios, para no borrar lo que se escribe."""
        return True

    # ---------- refresco ----------
    def ir(self, clave):
        self.seccion = clave
        self.refrescar()

    def _pintar_cuerpo(self):
        titulo, sub, controles = self.render(self.seccion)
        self._titulo.value, self._subtitulo.value = titulo, sub
        self._cuerpo.controls = controles

    def _actualizar_banner(self):
        alertas = self.sensores.alertas_visibles()  # ya filtradas por rol
        controles = [c.banner(a) for a in alertas[:6]]
        if not self.sensores.estado_simulador()["activo"]:
            texto = "Sin lecturas recientes de los sensores."
            if self.usuario.get("rol") == "admin":
                texto += " Arranca el simulador en otra terminal: python assets/simulador_sensores.py"
            controles.append(c.aviso_info(texto))
        self._banner.controls = controles
        return alertas

    def refrescar(self, actualizar=True):
        self._pintar_cuerpo()
        self._nav.controls = [self._item(i, e, k == self.seccion, lambda ev, k=k: self.ir(k))
                              for k, i, e in self.SECCIONES]
        self._actualizar_banner()
        if actualizar:
            self.page.update()

    def ejecutar(self, resultado):
        """Muestra el (ok, mensaje) de un controlador y refresca si fue bien."""
        ok, msg = resultado
        c.notificar(self.page, msg, error=not ok)
        if ok:
            self.refrescar()

    # ---------- actualización en vivo ----------
    def _montado(self):
        return bool(self.page.controls) and self.page.controls[0] is self._raiz

    def _bucle(self):
        time.sleep(0.5)  # espera a que el router monte la vista
        while self._montado():
            try:
                self._tick()
            except Exception:
                traceback.print_exc()
                break
            time.sleep(INTERVALO_VISTA)

    def _tick(self):
        if self.en_vivo(self.seccion):
            self._pintar_cuerpo()
        alertas = self._actualizar_banner()
        self._notificar_nuevas(alertas)
        self.page.update()

    def _notificar_nuevas(self, alertas):
        """SnackBar para avisos nuevos y diálogo para evacuaciones nuevas."""
        nuevas = [a for a in alertas if a["clave"] not in self._vistas]
        self._vistas.update(a["clave"] for a in nuevas)
        if not nuevas:
            return
        criticas = [a for a in nuevas if a["nivel"] == "critico"]
        if criticas:
            c.dialogo_alerta(self.page, criticas)
        else:
            texto = f"{nuevas[0]['titulo']}: {nuevas[0]['mensaje']}"
            if len(nuevas) > 1:
                texto += f"  (+{len(nuevas) - 1} más)"
            c.notificar(self.page, texto, error=True)

    # ---------- construcción ----------
    def _item(self, icono, etiqueta, activo, on_click):
        return ft.Container(
            content=ft.Row([ft.Icon(icono, size=18, color=c.ACENTO if activo else c.SUAVE),
                            ft.Text(etiqueta, size=14, color=c.TEXTO if activo else c.SUAVE,
                                    weight=ft.FontWeight.BOLD if activo else ft.FontWeight.NORMAL)],
                           spacing=12),
            padding=c.pad(14, 12), border_radius=10, ink=True, on_click=on_click,
            bgcolor="#2a3150" if activo else None,
            border=ft.Border(left=ft.BorderSide(3, c.ACENTO)) if activo else None)

    def construir(self):
        self.refrescar(actualizar=False)
        rol = c.ETIQUETA_ROL.get(self.usuario.get("rol"), "")
        nombre = self.usuario.get("nombre", "")

        logo = ft.Column([
            ft.Text("Divine\nInspiratio", size=26, weight=ft.FontWeight.BOLD, color=c.TEXTO),
            ft.Text("MONITORIZACIÓN", size=10, weight=ft.FontWeight.BOLD, color=c.SUAVE)], spacing=4)
        perfil = ft.Row([c.avatar(nombre), ft.Column([
            ft.Text(nombre, size=13, weight=ft.FontWeight.BOLD, color=c.TEXTO),
            ft.Text(rol, size=11, color=c.SUAVE)], spacing=0)], spacing=10)
        sidebar = ft.Container(
            width=230, bgcolor=c.SIDEBAR, padding=c.pad(14, 22),
            content=ft.Column([
                logo, ft.Container(height=14), self._nav, ft.Container(expand=True),
                ft.Divider(color=c.BORDE), perfil, ft.Container(height=4),
                self._item(ft.Icons.LOGOUT, "Cerrar sesión", False,
                           lambda e: self.auth.cerrar_sesion())], expand=True))

        chip_usuario = ft.Container(
            content=ft.Row([c.avatar(nombre), ft.Column([
                ft.Text(nombre, size=12, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                ft.Text(rol, size=11, color=c.SUAVE)], spacing=0)], spacing=10),
            border=ft.Border.all(1, c.BORDE), border_radius=14, padding=c.pad(12, 8), bgcolor=c.PANEL)

        cabecera = ft.Row([ft.Column([self._titulo, self._subtitulo], spacing=2, expand=True),
                           chip_usuario], vertical_alignment=ft.CrossAxisAlignment.START)
        principal = ft.Container(expand=True, padding=c.pad(28, 24), content=ft.Column(
            [cabecera, self._banner, self._cuerpo], spacing=16, expand=True))
        self._raiz = ft.Container(expand=True, bgcolor=c.BG,
                                  content=ft.Row([sidebar, principal], expand=True, spacing=0))
        threading.Thread(target=self._bucle, daemon=True, name="refresco-vista").start()
        return self._raiz

    # ---------- bloques reutilizables ----------
    def bloque_stats(self, extra=None):
        s = self.sensores.estadisticas()
        tarjetas = [
            c.stat("LOCALES ABIERTOS", s["abiertos"], f"de {s['total']} locales activos"),
            c.stat("AFORO ACTUAL", s["aforo"], f"de {s['capacidad']} plazas abiertas"),
            c.stat("OCUPACIÓN", f"{s['ocupacion']} %", "de los locales abiertos"),
            c.stat("CERRADOS TEMPORALMENTE", s["cerrados"], "locales"),
        ] + (extra or [])
        return ft.Row(tarjetas, wrap=True, spacing=16, run_spacing=16)

    def _chips_alertas(self, alertas):
        return [c.chip(a["etiqueta"], "rojo" if a["nivel"] == "critico" else "ambar") for a in alertas]

    def bloque_sensores_globales(self):
        """Admin/Autoridad: tabla resumen con los sensores de los locales 1 al 5."""
        claves = self.sensores.claves_sensores()
        pesos = [0.7, 2.2, 1.5] + [1.5] * len(claves) + [2.6]
        cab = ["Nº", "Local", "Aforo"] + [self.sensores.titulo_sensor(k) for k in claves] + ["Estado / alertas"]
        filas = [c.fila(cab, pesos, cabecera=True)]
        for f in self.sensores.panel_global():
            bar, ind = f["bar"], {i["clave"]: i for i in f["indicadores"]}
            if bar is None:
                celdas = [str(f["numero"]), ft.Text("Sin local", color=c.SUAVE)] + ["—"] * (len(claves) + 2)
            else:
                def valor(k):
                    i = ind.get(k)
                    return c.chip(f"{i['valor']} {i['unidad']}", c.NIVEL_TONO[i["nivel"]]) if i else "—"
                celdas = [str(f["numero"]),
                          ft.Text(bar["nombre"], size=13, color=c.TEXTO, weight=ft.FontWeight.BOLD),
                          valor("aforo")] + [valor(k) for k in claves] + [
                          ft.Row([c.chip_estado(bar)] + self._chips_alertas(f["alertas"]),
                                 spacing=6, wrap=True)]
            filas.append(c.fila(celdas, pesos))
        return c.tarjeta(ft.Column([
            c.encabezado("Sensores de la calle", "Actualización en vivo · locales 1 al 5"),
            ft.Column(filas, spacing=0)], spacing=12))

    def bloque_locales_detalle(self):
        """Una tarjeta por local (1 al 5) con TODOS sus sensores."""
        bloques = []
        for f in self.sensores.panel_global():
            n, bar = f["numero"], f["bar"]
            if bar is None:
                bloques.append(c.tarjeta(ft.Row([ft.Text(f"Local {n}", size=16, weight=ft.FontWeight.BOLD,
                                                         color=c.TEXTO), c.chip("Sin local", "gris")], spacing=12)))
                continue
            cuerpo = [ft.Row([ft.Text(f"Local {n} · {bar['nombre']}", size=16, weight=ft.FontWeight.BOLD,
                                      color=c.TEXTO), c.chip_estado(bar)] + self._chips_alertas(f["alertas"]),
                             spacing=10, wrap=True)]
            if f["indicadores"]:
                cuerpo.append(ft.Row([c.tarjeta_sensor(i) for i in f["indicadores"]],
                                     wrap=True, spacing=16, run_spacing=16))
            else:
                cuerpo.append(ft.Text("Esperando las primeras lecturas…", size=13, color=c.SUAVE))
            bloques.append(c.tarjeta(ft.Column(cuerpo, spacing=14)))
        return ft.Column(bloques, spacing=16)

    def _aforo(self, b):
        af = self.sensores.aforo_de(b["id"]) if b["estado"] == c.ABIERTO else None
        if not af:
            return ft.Text("—", color=c.SUAVE)
        return ft.Column([ft.Text(f"{af[0]} / {af[1]}", size=13, color=c.TEXTO),
                          c.barra_aforo(af[0], af[1])], spacing=4)

    def acciones_cierre(self, b, definitivo=False):
        """Botones de cierre/reapertura de un local (admin y autoridad)."""
        acc = []
        if b["estado"] == c.ABIERTO:
            acc.append(c.boton("Cerrar temporal", lambda e: self.ejecutar(
                self.crud.cerrar_temporal(b["id"])), "suave", pequeno=True))
        elif b["estado"] == c.TEMPORAL:
            acc.append(c.boton("Reabrir", lambda e: self.ejecutar(
                self.crud.abrir(b["id"])), "suave", pequeno=True))
        if definitivo and b["estado"] != c.PERMANENTE:
            acc.append(c.boton("Cerrar definitivo", lambda e: c.confirmar(
                self.page, "Cerrar definitivamente",
                f"«{b['nombre']}» quedará cerrado para siempre y su número de calle se liberará.",
                lambda: self.ejecutar(self.crud.cerrar_permanente(b["id"])), "Cerrar definitivo"),
                "peligro", pequeno=True))
        return acc

    def tabla_bares(self, bares, acciones=None):
        pesos = [0.6, 2.2, 1.8, 1.4, 1.7] + ([2.8] if acciones else [])
        cab = ["Nº", "Local", "Aforo", "Horario", "Estado"] + (["Acciones"] if acciones else [])
        filas = [c.fila(cab, pesos, cabecera=True)]
        if not bares:
            filas.append(ft.Container(padding=24, content=ft.Text(
                "Todavía no hay locales dados de alta.", color=c.SUAVE)))
        for b in bares:
            local = ft.Column([ft.Text(b["nombre"], size=13, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                               ft.Text(b.get("propietario_nombre", ""), size=11, color=c.SUAVE)], spacing=2)
            celdas = [str(b["numero"]), local, self._aforo(b),
                      f"{b['apertura']} – {b['cierre']}", c.chip_estado(b)]
            if acciones:
                celdas.append(ft.Row(acciones(b), spacing=6, wrap=True))
            filas.append(c.fila(celdas, pesos))
        return ft.Column(filas, spacing=0)