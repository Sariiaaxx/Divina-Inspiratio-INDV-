"""Estructura común de los dashboards: sidebar oscuro, cierre de sesión fiable y alertas."""
import threading
import time
import traceback

import flet as ft

from vista import componentes_vista as c

INTERVALO_VISTA = 2.0  # segundos entre refrescos automáticos


class PanelBase:
    SECCIONES = []  # (clave, icono, etiqueta)

    SECCIONES_COMUNES = [
        ("prediccion", ft.Icons.TRENDING_UP, "Predicción"),
        ("mensajes", ft.Icons.CHAT, "Mensajes"),
    ]

    def __init__(self, page, auth, crud, sensores, mensajes, prediccion,
                 reservas=None, conflictos=None):
        self.page, self.auth, self.crud, self.sensores = page, auth, crud, sensores
        self.mensajes, self.prediccion = mensajes, prediccion
        self.reservas, self.conflictos = reservas, conflictos
        self.seccion = self.SECCIONES[0][0]
        self._titulo = ft.Text(size=26, weight=ft.FontWeight.BOLD, color=c.TEXTO)
        self._subtitulo = ft.Text(size=14, color=c.SUAVE)
        self._nav = ft.Column(spacing=4)
        self._banner = ft.Column(spacing=8)
        self._cuerpo = ft.Column(spacing=16, expand=True, scroll=ft.ScrollMode.AUTO)
        self._vistas = set()
        self._conflictos_vistos = set()
        self._raiz = None
        self._mensajeria = None
        self._prediccion_v = None
        self._no_leidos = 0
        self._activo = True

    @property
    def usuario(self):
        return self.auth.usuario_actual or {}

    def render(self, clave):
        """Devuelve (titulo, subtitulo, [controles]) de la sección."""
        raise NotImplementedError

    def en_vivo(self, clave):
        """False en secciones con formularios, para no borrar lo que se escribe."""
        return True

    def _secciones(self):
        if self.usuario.get("rol") == "vecino":
            comunes = [s for s in self.SECCIONES_COMUNES if s[0] != "prediccion"]
        else:
            comunes = self.SECCIONES_COMUNES
        return self.SECCIONES + comunes

    def _en_vivo(self, clave):
        return clave not in ("prediccion", "mensajes") and self.en_vivo(clave)

    def _render(self, clave):
        if clave == "prediccion" and self.usuario.get("rol") == "vecino":
            clave = self.SECCIONES[0][0]
            self.seccion = clave

        if clave == "mensajes":
            if self._mensajeria is None:
                from vista.mensajeria_vista import MensajeriaVista
                self._mensajeria = MensajeriaVista(self.page, self.mensajes)
            self._mensajeria.cargar()
            return "Mensajes", "Chat 1 a 1 con otros usuarios permitidos", [self._mensajeria.raiz]

        if clave == "prediccion":
            if self._prediccion_v is None:
                from vista.prediccion_vista import PrediccionVista
                self._prediccion_v = PrediccionVista(self.page, self.prediccion)
            self._prediccion_v.cargar()
            return (
                "Predicción",
                "Ruido y aforo previstos en tiempo real (regresión lineal)",
                [self._prediccion_v.raiz],
            )
        return self.render(clave)

    def _cerrar_sesion(self, e=None):
        self._activo = False
        self.auth.cerrar_sesion()

    # ---------- refresco ----------
    def ir(self, clave):
        if clave == "prediccion" and self.usuario.get("rol") == "vecino":
            return
        self.seccion = clave
        self.refrescar()

    def _pintar_cuerpo(self):
        titulo, sub, controles = self._render(self.seccion)
        self._titulo.value, self._subtitulo.value = titulo, sub
        self._cuerpo.controls = controles

    def _actualizar_banner(self):
        alertas = self.sensores.alertas_visibles()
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
        self._pintar_nav()
        self._actualizar_banner()
        if actualizar:
            self.page.update()

    def _pintar_nav(self):
        self._nav.controls = [
            self._item(
                i, e, k == self.seccion, lambda ev, k=k: self.ir(k),
                self._no_leidos if k == "mensajes" else 0,
            )
            for k, i, e in self._secciones()
        ]

    def ejecutar(self, resultado):
        ok, msg = resultado
        c.notificar(self.page, msg, error=not ok)
        if ok:
            self.refrescar()

    # ---------- actualización en vivo ----------
    def _montado(self):
        return self._activo and bool(self.page.controls) and self.page.controls[0] is self._raiz

    def _bucle(self):
        time.sleep(0.5)
        while self._montado():
            try:
                self._tick()
            except Exception:
                traceback.print_exc()
                break
            time.sleep(INTERVALO_VISTA)

    def _tick(self):
        if not self._montado():
            return
        if self._en_vivo(self.seccion):
            self._pintar_cuerpo()
        alertas = self._actualizar_banner()
        self._notificar_nuevas(alertas)
        self._notificar_conflictos()
        self._tick_mensajes()
        if self.seccion == "mensajes" and self._mensajeria:
            self._mensajeria.actualizar()
        elif self.seccion == "prediccion" and self._prediccion_v:
            self._prediccion_v.refrescar_si_toca()
        if self._montado():
            self.page.update()

    def _tick_mensajes(self):
        nuevos = self.mensajes.recibir_nuevos()
        abierto = self._mensajeria.activo_id if (self.seccion == "mensajes" and self._mensajeria) else None
        fuera = [m for m in nuevos if m["de_id"] != abierto]
        if fuera:
            texto = f"Mensaje de {fuera[0]['de']}: {fuera[0]['texto']}"
            if len(fuera) > 1:
                texto += f"  (+{len(fuera) - 1} más)"
            c.notificar(self.page, texto)
        self._no_leidos = self.mensajes.no_leidos()
        self._pintar_nav()

    def _notificar_nuevas(self, alertas):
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
            c.notificar(self.page, texto, error=nuevas[0]["nivel"] != "info")

    def _notificar_conflictos(self):
        if not self.conflictos or self.usuario.get("rol") not in ("autoridad", "admin"):
            return
        pendientes = self.conflictos.pendientes()
        nuevos = [cf for cf in pendientes if cf["id"] not in self._conflictos_vistos]
        self._conflictos_vistos.update(cf["id"] for cf in nuevos)
        if nuevos:
            cf = nuevos[0]
            texto = f"Nuevo conflicto en «{cf['bar_nombre']}» (nº {cf['bar_numero']}): {cf['relato'][:70]}"
            c.notificar(self.page, texto, error=True)

    # ---------- construcción ----------
    def _item(self, icono, etiqueta, activo, on_click, badge=0, color_texto=None):
        fg = color_texto or (c.TEXTO if activo else c.SUAVE)
        ic = color_texto or (c.ACENTO if activo else c.SUAVE)
        fila = [
            ft.Icon(icono, size=18, color=ic),
            ft.Text(
                etiqueta,
                size=13,
                color=fg,
                weight=ft.FontWeight.BOLD if (activo or color_texto) else ft.FontWeight.NORMAL,
                expand=True,
                no_wrap=True,
            ),
        ]
        if badge:
            fila.append(
                ft.Container(
                    content=ft.Text(
                        str(min(badge, 99)), size=11, weight=ft.FontWeight.BOLD, color="#ffffff"
                    ),
                    bgcolor=c.ROJO_T,
                    border_radius=10,
                    padding=c.pad(7, 2),
                )
            )
        return ft.Container(
            content=ft.Row(fila, spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            padding=c.pad(12, 9),
            border_radius=10,
            ink=True,
            on_click=on_click,
            bgcolor="#2a3150" if activo else None,
            border=ft.Border(left=ft.BorderSide(3, c.ACENTO)) if activo else None,
        )

    def construir(self):
        self._activo = True
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.bgcolor = c.BG
        self.refrescar(actualizar=False)
        rol = c.ETIQUETA_ROL.get(self.usuario.get("rol"), "")
        nombre = self.usuario.get("nombre", "")

        logo = ft.Column(
            [
                ft.Text("Divine\nInspiratio", size=24, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                ft.Text("BAJOS DE ARGÜELLES", size=10, weight=ft.FontWeight.BOLD, color=c.SUAVE),
            ],
            spacing=3,
        )
        perfil = ft.Row(
            [
                c.avatar(nombre, radio=16),
                ft.Column(
                    [
                        ft.Text(nombre, size=12, weight=ft.FontWeight.BOLD, color=c.TEXTO, no_wrap=True),
                        ft.Text(rol, size=11, color=c.SUAVE),
                    ],
                    spacing=0,
                    expand=True,
                ),
            ],
            spacing=10,
        )

        zona_nav_scroll = ft.Column(
            [self._nav],
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=4,
        )

        sidebar = ft.Container(
            width=235,
            bgcolor=c.SIDEBAR,
            border=ft.Border(right=ft.BorderSide(1, c.BORDE)),
            padding=c.pad(14, 18),
            content=ft.Column(
                [
                    logo,
                    ft.Container(height=8),
                    zona_nav_scroll,
                    ft.Divider(height=12, color=c.BORDE),
                    perfil,
                    self._item(
                        ft.Icons.LOGOUT,
                        "Cerrar sesión",
                        False,
                        self._cerrar_sesion,
                        color_texto=c.ROJO_T,
                    ),
                ],
                spacing=6,
                expand=True,
            ),
        )

        chip_usuario = ft.Container(
            content=ft.Row(
                [
                    c.avatar(nombre, radio=16),
                    ft.Column(
                        [
                            ft.Text(nombre, size=12, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                            ft.Text(rol, size=11, color=c.SUAVE),
                        ],
                        spacing=0,
                    ),
                ],
                spacing=8,
            ),
            border=ft.Border.all(1, c.BORDE),
            border_radius=14,
            padding=c.pad(10, 6),
            bgcolor=c.PANEL,
        )

        cabecera = ft.Row(
            [ft.Column([self._titulo, self._subtitulo], spacing=2, expand=True), chip_usuario],
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        principal = ft.Container(
            expand=True,
            padding=c.pad(26, 22),
            content=ft.Column([cabecera, self._banner, self._cuerpo], spacing=16, expand=True),
        )
        self._raiz = ft.Container(
            expand=True,
            bgcolor=c.BG,
            content=ft.Row([sidebar, principal], expand=True, spacing=0),
        )
        threading.Thread(target=self._bucle, daemon=True, name="refresco-vista").start()
        return self._raiz

    # ---------- bloques reutilizables ----------
    def bloque_stats(self, extra=None):
        s = self.sensores.estadisticas()
        principales = [
            c.stat("LOCALES ABIERTOS", s["abiertos"], f"de {s['total']} locales activos"),
            c.stat("AFORO ACTUAL", s["aforo"], f"de {s['capacidad']} plazas abiertas"),
            c.stat("OCUPACIÓN", f"{s['ocupacion']} %", "de los locales abiertos"),
            c.stat("CERRADOS TEMPORALMENTE", s["cerrados"], "locales"),
        ]
        fila_1 = ft.Row(principales, spacing=14)
        if not extra:
            return fila_1
        fila_2 = ft.Row(extra, spacing=14)
        return ft.Column([fila_1, fila_2], spacing=14)

    def _chips_alertas(self, alertas):
        return [
            c.chip(
                a["etiqueta"],
                "rojo" if a["nivel"] == "critico" else ("azul" if a["nivel"] == "info" else "ambar"),
            )
            for a in alertas
        ]

    def bloque_sensores_globales(self):
        claves = self.sensores.claves_sensores()
        pesos = [0.6, 2.0, 1.4] + [1.4] * len(claves) + [2.4]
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

                celdas = (
                    [
                        str(f["numero"]),
                        ft.Text(bar["nombre"], size=13, color=c.TEXTO, weight=ft.FontWeight.BOLD),
                        valor("aforo"),
                    ]
                    + [valor(k) for k in claves]
                    + [
                        c.cuadricula(
                            [c.chip_estado(bar)] + self._chips_alertas(f["alertas"]),
                            columnas=2,
                            spacing=6,
                            run_spacing=4,
                        )
                    ]
                )
            filas.append(c.fila(celdas, pesos))
        tabla_scroll = ft.Row(
            [ft.Container(width=980, content=ft.Column(filas, spacing=0))],
            scroll=ft.ScrollMode.AUTO,
        )
        return c.tarjeta(
            ft.Column(
                [
                    c.encabezado("Sensores de la calle", "Actualización en vivo · locales 1 al 5"),
                    tabla_scroll,
                ],
                spacing=12,
            )
        )

    def bloque_locales_detalle(self):
        bloques = []
        for f in self.sensores.panel_global():
            n, bar = f["numero"], f["bar"]
            if bar is None:
                bloques.append(
                    c.tarjeta(
                        ft.Row(
                            [
                                ft.Text(f"Local {n}", size=16, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                                c.chip("Sin local", "gris"),
                            ],
                            spacing=12,
                        )
                    )
                )
                continue
            cuerpo = [
                ft.Row(
                    [
                        ft.Text(
                            f"Local {n} · {bar['nombre']}",
                            size=16,
                            weight=ft.FontWeight.BOLD,
                            color=c.TEXTO,
                        ),
                        c.chip_estado(bar),
                    ]
                    + self._chips_alertas(f["alertas"]),
                    spacing=10,
                )
            ]
            if f["indicadores"]:
                cuerpo.append(
                    c.cuadricula(
                        [c.tarjeta_sensor(i) for i in f["indicadores"]],
                        columnas=3,
                        spacing=16,
                        run_spacing=16,
                    )
                )
            else:
                cuerpo.append(ft.Text("Esperando las primeras lecturas…", size=13, color=c.SUAVE))
            bloques.append(c.tarjeta(ft.Column(cuerpo, spacing=14)))
        return ft.Column(bloques, spacing=16)

    def _aforo(self, b):
        af = self.sensores.aforo_de(b["id"]) if b["estado"] == c.ABIERTO else None
        if not af:
            return ft.Text("—", color=c.SUAVE)
        return ft.Column(
            [
                ft.Text(f"{af[0]} / {af[1]}", size=13, color=c.TEXTO),
                c.barra_aforo(af[0], af[1]),
            ],
            spacing=4,
        )

    def acciones_cierre(self, b, definitivo=False):
        acc = []
        if b["estado"] == c.ABIERTO:
            acc.append(
                c.boton(
                    "Cerrar temporal",
                    lambda e, bid=b["id"]: self.ejecutar(self.crud.cerrar_temporal(bid)),
                    "suave",
                    pequeno=True,
                )
            )
        elif b["estado"] == c.TEMPORAL:
            acc.append(
                c.boton(
                    "Reabrir",
                    lambda e, bid=b["id"]: self.ejecutar(self.crud.abrir(bid)),
                    "suave",
                    pequeno=True,
                )
            )
        if definitivo and b["estado"] != c.PERMANENTE:
            acc.append(
                c.boton(
                    "Cerrar definitivo",
                    lambda e, bar=b: c.confirmar(
                        self.page,
                        "Cerrar definitivamente",
                        f"«{bar['nombre']}» quedará cerrado para siempre y su número de calle se liberará.",
                        lambda: self.ejecutar(self.crud.cerrar_permanente(bar["id"])),
                        "Cerrar definitivo",
                    ),
                    "peligro",
                    pequeno=True,
                )
            )
        return acc

    def tabla_bares(self, bares, acciones=None):
        pesos = [0.6, 2.2, 1.8, 1.4, 1.7] + ([2.8] if acciones else [])
        cab = ["Nº", "Local", "Aforo", "Horario", "Estado"] + (["Acciones"] if acciones else [])
        filas = [c.fila(cab, pesos, cabecera=True)]
        if not bares:
            filas.append(
                ft.Container(
                    padding=24,
                    content=ft.Text("Todavía no hay locales dados de alta.", color=c.SUAVE),
                )
            )
        for b in bares:
            local = ft.Column(
                [
                    ft.Text(b["nombre"], size=13, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    ft.Text(b.get("propietario_nombre", ""), size=11, color=c.SUAVE),
                ],
                spacing=2,
            )
            celdas = [
                str(b["numero"]),
                local,
                self._aforo(b),
                f"{b['apertura']} – {b['cierre']}",
                c.chip_estado(b),
            ]
            if acciones:
                celdas.append(ft.Row(acciones(b), spacing=6))
            filas.append(c.fila(celdas, pesos))
        return ft.Row(
            [ft.Container(width=920, content=ft.Column(filas, spacing=0))],
            scroll=ft.ScrollMode.AUTO,
        )