"""Dashboard del Propietario: mapa, gestión de su local, reservas, sensores y conflictos."""
import flet as ft

from vista import componentes_vista as c
from vista.base_vista import PanelBase
from vista.mapa_calle_vista import MapaCalleVista
from controlador.crud_bares_controlador import COLORES_BAR

NUM = ft.KeyboardType.NUMBER


class PropietarioVista(PanelBase):
    SECCIONES = [
        ("mapa", ft.Icons.MAP, "Mapa de la calle"),
        ("local", ft.Icons.STOREFRONT, "Mi local"),
        ("sensores", ft.Icons.BAR_CHART, "Sensores"),
        ("conflictos", ft.Icons.REPORT_PROBLEM, "Informar conflicto"),
    ]

    def en_vivo(self, clave):
        if clave == "conflictos":
            return False
        return clave in ("mapa", "sensores", "local") and self.crud.mi_local() is not None

    def _pintar_nav(self):
        bar = self.crud.mi_local()
        pend = self.reservas.pendientes_de_bar(bar["id"]) if (bar and self.reservas) else 0
        items = []
        for k, i, e in self._secciones():
            badge = self._no_leidos if k == "mensajes" else (pend if k == "local" else 0)
            items.append(self._item(i, e, k == self.seccion, lambda ev, k=k: self.ir(k), badge))
        self._nav.controls = items

    def render(self, clave):
        if clave == "mapa":
            mapa = MapaCalleVista(
                self.page,
                self.auth,
                self.crud,
                self.sensores,
                self.reservas,
                self.conflictos,
                al_actualizar=self.refrescar,
                al_ir=self.ir,
            )
            return ("Mapa de la calle", "Reclama una parcela libre o gestiona tu local", [mapa.construir()])
        bar = self.crud.mi_local()
        if clave == "conflictos":
            return self._vista_informar_conflicto(bar)
        if clave == "sensores":
            return self._sensores(bar)
        if bar is None:
            return ("Da de alta tu local", "Solo puedes tener un local en la calle", [self._formulario()])
        return ("Mi local", "Gestiona tu local y las solicitudes de reserva", [self._gestion(bar)])

    # ---------- informar conflicto en su local ----------
    def _vista_informar_conflicto(self, mi_bar):
        bares = self.conflictos.bares_disponibles() if self.conflictos else []
        if not bares:
            return (
                "Informar de un conflicto",
                "Avisa a la Policía / Autoridad de cualquier incidente en tu local",
                [c.tarjeta(ft.Text("No hay locales dados de alta todavía.", color=c.SUAVE))],
            )

        valor_inicial = mi_bar["id"] if mi_bar else bares[0]["id"]
        selector = ft.RadioGroup(
            value=valor_inicial,
            content=ft.Column(
                [
                    ft.Radio(
                        value=b["id"],
                        label=f"Nº {b['numero']} · {b['nombre']}"
                        + (" (Mi local)" if mi_bar and b["id"] == mi_bar["id"] else ""),
                    )
                    for b in bares
                ],
                spacing=6,
            ),
        )
        relato = c.campo(
            hint_text="Escribe aquí los detalles de lo ocurrido...",
            multiline=True,
            min_lines=4,
            max_lines=6,
        )

        def enviar(e):
            if not self.conflictos:
                return
            ok, msg = self.conflictos.reportar(selector.value, relato.value)
            if ok:
                relato.value = ""
                c.notificar(self.page, msg)
                self.refrescar()
            else:
                c.notificar(self.page, msg, error=True)

        formulario = c.tarjeta(
            ft.Column(
                [
                    c.encabezado(
                        "Reportar incidencia a la Autoridad",
                        "Notificación inmediata para intervención policial o de seguridad.",
                    ),
                    ft.Text("Establecimiento afectado:", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    selector,
                    ft.Text("Relato de lo sucedido:", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    relato,
                    ft.Row(
                        [
                            c.boton(
                                "Enviar alerta a la Autoridad",
                                enviar,
                                "peligro",
                                icono=ft.Icons.REPORT_PROBLEM,
                            )
                        ]
                    ),
                ],
                spacing=12,
                width=640,
            )
        )
        return (
            "Informar de un conflicto",
            "Comunica incidentes en tu establecimiento a la Policía / Autoridad",
            [formulario],
        )

    # ---------- sensores (solo de su propio local) ----------
    def _sensores(self, bar):
        if bar is None:
            return (
                "Sensores",
                "Lecturas de tu local",
                [c.tarjeta(ft.Text("Primero da de alta tu local en «Mi local» o desde el mapa.", color=c.SUAVE))],
            )
        indicadores = self.sensores.indicadores(bar["id"])
        if not indicadores:
            return (
                "Sensores",
                f"Lecturas de {bar['nombre']}",
                [c.tarjeta(ft.Text("Esperando las primeras lecturas del simulador…", color=c.SUAVE))],
            )
        contenido = []
        if bar["estado"] != c.ABIERTO:
            contenido.append(
                c.aviso_info("Tu local está cerrado: el aforo marca 0 y los sensores están en reposo.")
            )
        contenido.append(
            c.cuadricula(
                [c.tarjeta_sensor(i) for i in indicadores],
                columnas=3,
                spacing=16,
                run_spacing=16,
            )
        )
        return ("Sensores en vivo", f"Lecturas de {bar['nombre']} · se actualizan solas", contenido)

    # ---------- alta ----------
    def _selector_colores(self, color_inicial=None):
        sel = {"valor": color_inicial or COLORES_BAR[0][0]}
        fila = ft.Row(spacing=8)

        def pintar():
            fila.controls = [
                ft.Container(
                    width=30,
                    height=30,
                    border_radius=15,
                    bgcolor=hex_c,
                    border=ft.Border.all(3, c.TEXTO if sel["valor"] == hex_c else c.BG),
                    tooltip=etq,
                    ink=True,
                    on_click=lambda e, h=hex_c: elegir(h),
                )
                for hex_c, etq in COLORES_BAR
            ]

        def elegir(h):
            sel["valor"] = h
            pintar()
            self.page.update()

        pintar()
        return fila, sel

    def _formulario(self):
        nombre = c.campo("Nombre del local")
        cap = c.campo("Capacidad de aforo", keyboard_type=NUM)
        num = c.campo("Número en la calle (1-5)", keyboard_type=NUM)
        ape = c.campo("Apertura (HH:MM)", "18:00", expand=True)
        cie = c.campo("Cierre (HH:MM)", "02:00", expand=True)
        swatches, color_sel = self._selector_colores()
        ocupados = self.crud.numeros_ocupados()
        ayuda = (
            ("Números ocupados: " + ", ".join(map(str, ocupados)))
            if ocupados
            else "Todos los números están libres."
        )

        def crear(e):
            ok, msg = self.crud.crear_local(
                nombre.value, cap.value, num.value, ape.value, cie.value, color_sel["valor"]
            )
            if ok:
                c.notificar(self.page, msg)
                self.refrescar()
            else:
                c.notificar(self.page, msg, error=True)

        return c.tarjeta(
            ft.Column(
                [
                    c.encabezado("Datos del local", "Se publicará en el mapa de los Bajos de Argüelles"),
                    nombre,
                    cap,
                    num,
                    ft.Text(ayuda, size=12, color=c.SUAVE),
                    ft.Text("Color identificativo en el mapa:", size=12, color=c.SUAVE),
                    swatches,
                    ft.Row([ape, cie], spacing=12),
                    ft.Row([c.boton("Crear local", crear, icono=ft.Icons.ADD)]),
                ],
                spacing=14,
                width=480,
            )
        )

    # ---------- gestión ----------
    def _gestion(self, b):
        abierto = b["estado"] == c.ABIERTO
        color_bar = b.get("color") or c.ACENTO
        detalle = ft.Row(
            [
                self._dato("Nº en la calle", b["numero"]),
                self._dato("Aforo máximo", b["capacidad"]),
                self._dato("Horario", f"{b['apertura']} – {b['cierre']}"),
            ],
            spacing=40,
        )
        af = self.sensores.aforo_de(b["id"]) if abierto else None
        if abierto and af:
            aforo = [
                ft.Text(f"{af[0]} / {af[1]} personas", size=16, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                c.barra_aforo(af[0], af[1], 320),
                ft.Text("Incluye sensor de proximidad + reservas aceptadas.", size=11, color=c.SUAVE),
            ]
        elif abierto:
            aforo = [ft.Text("Esperando lecturas del sensor…", size=13, color=c.SUAVE)]
        else:
            aforo = [ft.Text("El aforo marca 0 mientras el local está cerrado.", size=13, color=c.SUAVE)]

        if abierto:
            cierre = c.boton(
                "Cerrar temporalmente",
                lambda e: self.ejecutar(self.crud.cerrar_temporal(b["id"])),
                "suave",
                icono=ft.Icons.LOCK_CLOCK,
            )
        else:
            cierre = c.boton(
                "Reabrir local",
                lambda e: self.ejecutar(self.crud.abrir(b["id"])),
                "suave",
                icono=ft.Icons.LOCK_OPEN,
            )
        definitivo = c.boton(
            "Cerrar definitivamente",
            lambda e: c.confirmar(
                self.page,
                "Cerrar definitivamente",
                "Se eliminará tu local y su número quedará libre para otro propietario. "
                "Esta acción no se puede deshacer.",
                lambda: self.ejecutar(self.crud.cerrar_permanente(b["id"])),
                "Cerrar definitivamente",
            ),
            "peligro",
            icono=ft.Icons.DELETE,
        )

        todas_res = self.reservas.reservas_de_bar(b["id"]) if self.reservas else []
        pendientes = [r for r in todas_res if r.get("estado") == "pendiente"]
        aceptadas = [r for r in todas_res if r.get("estado") == "activa"]

        bloque_reservas = [
            ft.Divider(color=c.BORDE),
            ft.Text(
                f"Solicitudes de reserva pendientes ({len(pendientes)})",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=c.AMBAR_T if pendientes else c.SUAVE,
            ),
        ]
        if pendientes:
            for r in pendientes:
                bloque_reservas.append(
                    ft.Container(
                        bgcolor=c.BG,
                        border=ft.Border.all(1, c.AMBAR_T),
                        border_radius=10,
                        padding=c.pad(12, 10),
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(
                                            f"{r['usuario_nombre']} · {r['personas']} persona(s)",
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=c.TEXTO,
                                        ),
                                        ft.Text(
                                            f"Motivo: {r['motivo']} · Firma: {r['firma']}",
                                            size=11,
                                            color=c.SUAVE,
                                        ),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                c.boton(
                                    "Aceptar",
                                    lambda e, rid=r["id"]: self.ejecutar(self.reservas.aceptar_reserva(rid)),
                                    "primario",
                                    icono=ft.Icons.CHECK,
                                    pequeno=True,
                                ),
                                c.boton(
                                    "Rechazar",
                                    lambda e, rid=r["id"]: self.ejecutar(self.reservas.rechazar_reserva(rid)),
                                    "peligro",
                                    icono=ft.Icons.CLOSE,
                                    pequeno=True,
                                ),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
        else:
            bloque_reservas.append(ft.Text("No hay solicitudes pendientes.", size=12, color=c.SUAVE))

        bloque_reservas.append(
            ft.Text(
                f"Reservas aceptadas en curso ({len(aceptadas)})",
                size=14,
                weight=ft.FontWeight.BOLD,
                color=c.VERDE_T if aceptadas else c.SUAVE,
            )
        )
        if aceptadas:
            for r in aceptadas:
                bloque_reservas.append(
                    ft.Container(
                        bgcolor=c.BG,
                        border=ft.Border.all(1, c.BORDE),
                        border_radius=10,
                        padding=c.pad(12, 10),
                        content=ft.Row(
                            [
                                ft.Column(
                                    [
                                        ft.Text(
                                            f"{r['usuario_nombre']} · +{r['personas']} pers. ocupando aforo",
                                            size=13,
                                            weight=ft.FontWeight.BOLD,
                                            color=c.TEXTO,
                                        ),
                                        ft.Text(
                                            f"Motivo: {r['motivo']} · Firma: {r['firma']}",
                                            size=11,
                                            color=c.SUAVE,
                                        ),
                                    ],
                                    spacing=2,
                                    expand=True,
                                ),
                                c.boton(
                                    "Finalizar reserva",
                                    lambda e, rid=r["id"]: self.ejecutar(self.reservas.finalizar_reserva(rid)),
                                    "suave",
                                    icono=ft.Icons.CHECK_CIRCLE_OUTLINE,
                                    pequeno=True,
                                ),
                            ],
                            spacing=8,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                        ),
                    )
                )
        else:
            bloque_reservas.append(ft.Text("No hay reservas aceptadas actualmente.", size=12, color=c.SUAVE))

        return c.tarjeta(
            ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(width=14, height=14, border_radius=7, bgcolor=color_bar),
                            ft.Text(b["nombre"], size=22, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                            c.chip_estado(b),
                        ],
                        spacing=12,
                    ),
                    detalle,
                    ft.Divider(color=c.BORDE),
                    ft.Text("Aforo actual", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    *aforo,
                    *bloque_reservas,
                    ft.Divider(color=c.BORDE),
                    ft.Row(
                        [
                            c.boton("Editar local", lambda e: self._editar(b), "neutro", icono=ft.Icons.EDIT),
                            cierre,
                            definitivo,
                        ],
                        spacing=10,
                    ),
                ],
                spacing=14,
            )
        )

    @staticmethod
    def _dato(etiqueta, valor):
        return ft.Column(
            [
                ft.Text(etiqueta, size=12, color=c.SUAVE),
                ft.Text(str(valor), size=16, weight=ft.FontWeight.BOLD, color=c.TEXTO),
            ],
            spacing=2,
        )

    def _editar(self, b):
        nombre = c.campo("Nombre", b["nombre"])
        cap = c.campo("Capacidad", str(b["capacidad"]), keyboard_type=NUM)
        ape = c.campo("Apertura (HH:MM)", b["apertura"], expand=True)
        cie = c.campo("Cierre (HH:MM)", b["cierre"], expand=True)
        swatches, color_sel = self._selector_colores(b.get("color"))
        error = ft.Text("", size=12, color=c.ERROR)

        def guardar(dlg):
            ok, msg = self.crud.editar_local(
                b["id"], nombre.value, cap.value, ape.value, cie.value, color_sel["valor"]
            )
            if ok:
                c.cerrar_dialogo(self.page, dlg)
                c.notificar(self.page, msg)
                self.refrescar()
            else:
                error.value = msg
                self.page.update()

        c.dialogo(
            self.page,
            "Editar local",
            ft.Column(
                [
                    nombre,
                    cap,
                    ft.Text("Color en el mapa:", size=12, color=c.SUAVE),
                    swatches,
                    ft.Row([ape, cie], spacing=10),
                    error,
                ],
                tight=True,
                width=390,
                spacing=12,
            ),
            "Guardar",
            guardar,
        )