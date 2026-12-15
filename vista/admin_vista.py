"""Dashboard del Admin Supremo: mapa, locales, usuarios, códigos, conflictos, predicción y mensajes."""
import flet as ft

from vista import componentes_vista as c
from vista.base_vista import PanelBase
from vista.mapa_calle_vista import MapaCalleVista

TAMANO_PAGINA = 8


class AdminVista(PanelBase):
    SECCIONES = [
        ("mapa", ft.Icons.MAP, "Mapa de la calle"),
        ("locales", ft.Icons.STOREFRONT, "Locales y sensores"),
        ("usuarios", ft.Icons.PEOPLE, "Usuarios"),
        ("codigos", ft.Icons.VPN_KEY, "Códigos invitación"),
        ("conflictos", ft.Icons.REPORT_PROBLEM, "Conflictos"),
    ]

    def __init__(self, page, auth, crud, sensores, mensajes, prediccion,
                 reservas=None, conflictos=None):
        super().__init__(page, auth, crud, sensores, mensajes, prediccion, reservas, conflictos)
        self.pag_usuarios = 1
        self.pag_codigos = 1
        self._ultimo_codigo = None

    def en_vivo(self, clave):
        return clave in ("mapa", "locales", "conflictos")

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
            extra_stat = [c.stat("USUARIOS REGISTRADOS", self.auth.total_usuarios(), "en la plataforma", width=240)]
            return (
                "Panel de Control · Admin Supremo",
                "Supervisión global de los Bajos de Argüelles en tiempo real",
                [self.bloque_stats(extra_stat), mapa.construir()],
            )

        if clave == "locales":
            return self._vista_locales()
        if clave == "usuarios":
            return self._vista_usuarios()
        if clave == "codigos":
            return self._vista_codigos()
        if clave == "conflictos":
            return self._vista_conflictos()

        return self.render("mapa")

    # ---------- locales y sensores ----------
    def _listar_bares(self) -> list[dict]:
        for metodo in ("listar_todos", "listar", "todos", "listar_activos"):
            fn = getattr(self.crud, metodo, None)
            if callable(fn):
                return fn()
        return []

    def _vista_locales(self):
        bares = self._listar_bares()
        tarjeta_gestion = c.tarjeta(
            ft.Column(
                [
                    c.encabezado(
                        "Gestión de locales",
                        "Control de apertura, cierre temporal o clausura definitiva",
                    ),
                    self.tabla_bares(bares, acciones=lambda b: self.acciones_cierre(b, definitivo=True)),
                ],
                spacing=12,
            )
        )
        return (
            "Locales y sensores",
            "Estado operativo y lecturas en vivo de toda la calle",
            [self.bloque_stats(), tarjeta_gestion, self.bloque_sensores_globales()],
        )

    # ---------- usuarios ----------
    def _vista_usuarios(self):
        filas_u, total, self.pag_usuarios = self.auth.listar_usuarios_pagina(
            self.pag_usuarios, TAMANO_PAGINA
        )
        total_paginas = max(1, -(-total // TAMANO_PAGINA))

        pesos = [2.2, 2.4, 1.4, 1.4, 1.2]
        filas = [c.fila(["Usuario", "Correo", "Rol", "Alta", "Acciones"], pesos, cabecera=True)]

        if not filas_u:
            filas.append(
                ft.Container(padding=24, content=ft.Text("No hay usuarios registrados.", color=c.SUAVE))
            )

        for u in filas_u:
            rol = u.get("rol", "vecino")
            etq_rol = c.ETIQUETA_ROL.get(rol, rol)
            tono_rol = c.TONO_ROL.get(rol, "gris")
            creado = (u.get("creado") or "")[:10]

            usuario_celda = ft.Row(
                [
                    c.avatar(u.get("nombre", "?"), radio=15),
                    ft.Text(u.get("nombre", ""), size=13, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                ],
                spacing=10,
            )

            if rol == "admin" or u.get("id") == self.usuario.get("id"):
                accion = ft.Text("Protegido", size=12, color=c.SUAVE)
            else:
                accion = c.boton(
                    "Eliminar",
                    lambda e, usr=u: c.confirmar(
                        self.page,
                        "Eliminar usuario",
                        f"Se eliminará la cuenta de «{usr['nombre']}», su código de invitación asociado y sus datos.",
                        lambda: self._borrar_usuario(usr["id"]),
                        "Eliminar",
                    ),
                    "peligro",
                    pequeno=True,
                )

            filas.append(
                c.fila(
                    [
                        usuario_celda,
                        u.get("correo", ""),
                        c.chip(etq_rol, tono_rol),
                        creado,
                        accion,
                    ],
                    pesos,
                )
            )

        def cambiar_pag(p):
            self.pag_usuarios = p
            self.refrescar()

        tabla_scroll = ft.Row(
            [ft.Container(width=860, content=ft.Column(filas, spacing=0))],
            scroll=ft.ScrollMode.AUTO,
        )

        contenido = c.tarjeta(
            ft.Column(
                [
                    c.encabezado(
                        f"Usuarios registrados ({total})",
                        "Al dar de baja un usuario también se elimina su código de invitación asociado",
                    ),
                    tabla_scroll,
                    c.paginador(self.pag_usuarios, total_paginas, cambiar_pag),
                ],
                spacing=12,
            )
        )
        return ("Usuarios", "Administración de cuentas y roles", [contenido])

    def _borrar_usuario(self, uid: str):
        self.ejecutar(self.auth.eliminar_usuario(uid))

    # ---------- códigos de invitación ----------
    def _vista_codigos(self):
        filas_c, total, self.pag_codigos = self.auth.listar_codigos_pagina(
            self.pag_codigos, TAMANO_PAGINA
        )
        total_paginas = max(1, -(-total // TAMANO_PAGINA))

        def generar(rol: str):
            ok, res = self.auth.generar_codigo(rol)
            if ok:
                self._ultimo_codigo = (rol, res)
                c.notificar(self.page, f"Código generado ({c.ETIQUETA_ROL.get(rol, rol)}): {res}")
                self.refrescar()
            else:
                c.notificar(self.page, res, error=True)

        botones_gen = ft.Row(
            [
                c.boton(
                    "Generar código Propietario",
                    lambda e: generar("propietario"),
                    "primario",
                    icono=ft.Icons.STOREFRONT,
                    pequeno=True,
                ),
                c.boton(
                    "Generar código Autoridad",
                    lambda e: generar("autoridad"),
                    "suave",
                    icono=ft.Icons.SHIELD,
                    pequeno=True,
                ),
            ],
            spacing=8,
        )

        bloques_sup = []
        if self._ultimo_codigo:
            rol_gen, cod_gen = self._ultimo_codigo
            bloques_sup.append(
                c.aviso_info(
                    f"Último código generado para {c.ETIQUETA_ROL.get(rol_gen, rol_gen)}: {cod_gen}"
                )
            )

        pesos = [2.0, 1.5, 2.5, 1.4]
        filas = [c.fila(["Código", "Rol asignado", "Estado / Usado por", "Creado"], pesos, cabecera=True)]

        if not filas_c:
            filas.append(
                ft.Container(padding=24, content=ft.Text("Aún no se han generado códigos.", color=c.SUAVE))
            )

        for item in filas_c:
            codigo_txt = item.get("codigo") or item.get("id") or "—"
            rol = item.get("rol", "")
            usado_por = item.get("usado_por")
            usado = bool(item.get("usado")) or bool(usado_por)

            estado_celda = (
                c.chip(f"Usado · {usado_por}", "gris")
                if usado
                else c.chip("Disponible", "verde")
            )

            filas.append(
                c.fila(
                    [
                        ft.Text(codigo_txt, size=13, weight=ft.FontWeight.BOLD, color=c.ACENTO),
                        c.chip(c.ETIQUETA_ROL.get(rol, rol), c.TONO_ROL.get(rol, "gris")),
                        estado_celda,
                        (item.get("creado") or "")[:16],
                    ],
                    pesos,
                )
            )

        def cambiar_pag(p):
            self.pag_codigos = p
            self.refrescar()

        tabla_scroll = ft.Row(
            [ft.Container(width=820, content=ft.Column(filas, spacing=0))],
            scroll=ft.ScrollMode.AUTO,
        )

        contenido = c.tarjeta(
            ft.Column(
                [
                    c.encabezado(
                        f"Códigos de invitación ({total})",
                        "Necesarios para el registro de Propietarios y Autoridad",
                        derecha=botones_gen,
                    ),
                    *bloques_sup,
                    tabla_scroll,
                    c.paginador(self.pag_codigos, total_paginas, cambiar_pag),
                ],
                spacing=12,
            )
        )
        return ("Códigos de invitación", "Generación y seguimiento de altas autorizadas", [contenido])

    # ---------- conflictos ----------
    def _vista_conflictos(self):
        lista = self.conflictos.pendientes() if self.conflictos else []
        pesos = [0.8, 1.8, 1.6, 3.2, 1.3]
        filas = [c.fila(["Hora", "Local", "Reportado por", "Relato", "Acción"], pesos, cabecera=True)]

        if not lista:
            filas.append(
                ft.Container(
                    padding=24,
                    content=ft.Text("No hay conflictos pendientes en este momento.", color=c.SUAVE),
                )
            )

        for cf in lista:
            filas.append(
                c.fila(
                    [
                        (cf.get("creado") or "")[11:16],
                        f"Nº {cf.get('bar_numero')} · {cf.get('bar_nombre')}",
                        cf.get("usuario_nombre", "—"),
                        ft.Text(cf.get("relato", ""), size=12, color=c.TEXTO),
                        c.boton(
                            "Marcar resuelto",
                            lambda e, cid=cf["id"]: self._resolver_conflicto(cid),
                            "suave",
                            pequeno=True,
                        ),
                    ],
                    pesos,
                )
            )

        tabla_scroll = ft.Row(
            [ft.Container(width=860, content=ft.Column(filas, spacing=0))],
            scroll=ft.ScrollMode.AUTO,
        )

        contenido = c.tarjeta(
            ft.Column(
                [
                    c.encabezado(
                        f"Conflictos reportados ({len(lista)})",
                        "Incidencias notificadas por vecinos y propietarios",
                    ),
                    tabla_scroll,
                ],
                spacing=12,
            )
        )
        return ("Conflictos", "Supervisión de incidencias en la calle", [contenido])

    def _resolver_conflicto(self, cid: str):
        if not self.conflictos:
            return
        for metodo in ("resolver", "atender", "cerrar", "marcar_resuelto", "eliminar"):
            fn = getattr(self.conflictos, metodo, None)
            if callable(fn):
                res = fn(cid)
                if isinstance(res, tuple):
                    self.ejecutar(res)
                else:
                    c.notificar(self.page, "Conflicto marcado como resuelto.")
                    self.refrescar()
                return