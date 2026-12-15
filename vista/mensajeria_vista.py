"""Vista de mensajería privada 1 a 1 con filtrado por rol (tema oscuro original)."""
import flet as ft

from vista import componentes_vista as c


class MensajeriaVista:
    def __init__(self, page: ft.Page, mensajes_ctl):
        self.page = page
        self.ctl = mensajes_ctl
        self.activo_id: str | None = None
        self.filtro: str = ""

        self._buscador = c.campo(
            hint_text="Buscar contacto...",
            on_change=self._al_filtrar,
        )
        self._lista_contactos = ft.Column(spacing=6, scroll=ft.ScrollMode.AUTO, expand=True)
        self._cabecera_chat = ft.Row(spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)
        self._lista_mensajes = ft.ListView(expand=True, spacing=8, auto_scroll=True)
        self._entrada = c.campo(
            hint_text="Escribe un mensaje...",
            expand=True,
            on_submit=self._enviar,
        )
        self._zona_envio = ft.Row(
            [
                self._entrada,
                c.boton("Enviar", self._enviar, icono=ft.Icons.SEND),
            ],
            spacing=10,
            visible=False,
        )

        panel_izq = ft.Container(
            width=300,
            padding=16,
            border=ft.Border(right=ft.BorderSide(1, c.BORDE)),
            content=ft.Column(
                [
                    ft.Text("Contactos", size=16, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    self._buscador,
                    ft.Divider(height=1, color=c.BORDE),
                    self._lista_contactos,
                ],
                spacing=10,
                expand=True,
            ),
        )

        panel_der = ft.Container(
            expand=True,
            padding=16,
            content=ft.Column(
                [
                    self._cabecera_chat,
                    ft.Divider(height=1, color=c.BORDE),
                    self._lista_mensajes,
                    self._zona_envio,
                ],
                spacing=10,
                expand=True,
            ),
        )

        self.raiz = c.tarjeta(
            ft.Row([panel_izq, panel_der], spacing=0, expand=True),
            padding=0,
            height=540,
        )

    def cargar(self):
        self._pintar()

    def actualizar(self):
        self._pintar()

    def _al_filtrar(self, e):
        self.filtro = self._buscador.value or ""
        self._pintar()
        self.page.update()

    def _seleccionar(self, uid: str):
        self.activo_id = uid
        self._pintar()
        self.page.update()

    def _enviar(self, e):
        if not self.activo_id:
            return
        texto = self._entrada.value or ""
        ok, msg = self.ctl.enviar(self.activo_id, texto)
        if ok:
            self._entrada.value = ""
            self._pintar()
        else:
            c.notificar(self.page, msg, error=True)
        self.page.update()

    def _pintar(self):
        contactos = self.ctl.conversaciones(self.filtro)
        if self.activo_id and not any(u["id"] == self.activo_id for u in contactos):
            todos = self.ctl.conversaciones("")
            if not any(u["id"] == self.activo_id for u in todos):
                self.activo_id = None

        items_contactos = []
        if not contactos:
            items_contactos.append(
                ft.Container(
                    padding=16,
                    content=ft.Text("No hay contactos disponibles.", size=12, color=c.SUAVE),
                )
            )

        for u in contactos:
            sel = u["id"] == self.activo_id
            etq_rol = c.ETIQUETA_ROL.get(u.get("rol"), "")
            tono_rol = c.TONO_ROL.get(u.get("rol"), "gris")
            sub_local = f" · {u['local']}" if u.get("local") else ""
            preview = u.get("ultimo") or f"{etq_rol}{sub_local}"

            fila_sup = [
                ft.Text(
                    u["nombre"],
                    size=13,
                    weight=ft.FontWeight.BOLD,
                    color=c.TEXTO,
                    expand=True,
                    no_wrap=True,
                ),
                c.chip(etq_rol, tono_rol),
            ]
            if u.get("no_leidos", 0) > 0:
                fila_sup.append(
                    ft.Container(
                        content=ft.Text(
                            str(u["no_leidos"]),
                            size=10,
                            weight=ft.FontWeight.BOLD,
                            color="#ffffff",
                        ),
                        bgcolor=c.ROJO_T,
                        border_radius=10,
                        padding=c.pad(6, 2),
                    )
                )

            items_contactos.append(
                ft.Container(
                    bgcolor="#2a3150" if sel else c.BG,
                    border=ft.Border.all(1, c.ACENTO if sel else c.BORDE),
                    border_radius=12,
                    padding=c.pad(10, 8),
                    ink=True,
                    on_click=lambda e, uid=u["id"]: self._seleccionar(uid),
                    content=ft.Row(
                        [
                            c.avatar(u["nombre"], radio=16),
                            ft.Column(
                                [
                                    ft.Row(fila_sup, spacing=6),
                                    ft.Text(preview, size=11, color=c.SUAVE, no_wrap=True),
                                ],
                                spacing=3,
                                expand=True,
                            ),
                        ],
                        spacing=10,
                    ),
                )
            )

        self._lista_contactos.controls = items_contactos

        todos_sin_filtro = self.ctl.conversaciones("")
        activo = next((u for u in todos_sin_filtro if u["id"] == self.activo_id), None)

        if not activo:
            self._cabecera_chat.controls = [
                ft.Icon(ft.Icons.CHAT_BUBBLE_OUTLINE, color=c.SUAVE, size=20),
                ft.Text("Selecciona un contacto para iniciar conversación", size=14, color=c.SUAVE),
            ]
            self._lista_mensajes.controls = [
                ft.Container(
                    padding=32,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        "Elige un usuario o propietario de la lista de la izquierda.",
                        size=13,
                        color=c.SUAVE,
                    ),
                )
            ]
            self._zona_envio.visible = False
            return

        etq_rol = c.ETIQUETA_ROL.get(activo.get("rol"), "")
        tono_rol = c.TONO_ROL.get(activo.get("rol"), "gris")
        detalle = f"{etq_rol} · {activo['local']}" if activo.get("local") else etq_rol

        self._cabecera_chat.controls = [
            c.avatar(activo["nombre"], radio=18),
            ft.Column(
                [
                    ft.Text(activo["nombre"], size=15, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                    ft.Text(detalle, size=11, color=c.SUAVE),
                ],
                spacing=1,
                expand=True,
            ),
            c.chip(etq_rol, tono_rol),
        ]
        self._zona_envio.visible = True

        mensajes = self.ctl.historial(activo["id"], marcar_leidos=True)
        if not mensajes:
            self._lista_mensajes.controls = [
                ft.Container(
                    padding=24,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(
                        f"Aún no hay mensajes con {activo['nombre']}. ¡Escribe el primero!",
                        size=12,
                        color=c.SUAVE,
                    ),
                )
            ]
            return

        burbujas = []
        for m in mensajes:
            propio = m["propio"]
            pie = [ft.Text(m["hora"], size=10, color=c.SUAVE)]
            if propio:
                leido = m["estado"] == "leido"
                icono_est = ft.Icons.DONE_ALL if m["estado"] in ("entregado", "leido") else ft.Icons.DONE
                pie.append(ft.Icon(icono_est, size=13, color=c.VERDE_T if leido else c.SUAVE))

            burbuja = ft.Container(
                bgcolor="#222a47" if propio else c.BG,
                border=ft.Border.all(1, c.ACENTO if propio else c.BORDE),
                border_radius=12,
                padding=c.pad(12, 8),
                width=420,
                content=ft.Column(
                    [
                        ft.Text(m["texto"], size=13, color=c.TEXTO),
                        ft.Row(pie, spacing=4, alignment=ft.MainAxisAlignment.END),
                    ],
                    spacing=4,
                ),
            )
            burbujas.append(
                ft.Row(
                    [burbuja],
                    alignment=ft.MainAxisAlignment.END if propio else ft.MainAxisAlignment.START,
                )
            )
        self._lista_mensajes.controls = burbujas