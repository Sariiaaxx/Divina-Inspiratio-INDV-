"""Componentes visuales reutilizables (tema oscuro original)."""
import flet as ft

ABIERTO = "abierto"
TEMPORAL = "cerrado_temporal"
PERMANENTE = "cerrado_permanente"

ETIQUETA_ROL = {
    "admin": "Admin Supremo",
    "autoridad": "Autoridad",
    "propietario": "Propietario",
    "vecino": "Vecino",
}
TONO_ROL = {"admin": "morado", "autoridad": "azul", "propietario": "ambar", "vecino": "verde"}
NIVEL_TONO = {"ok": "verde", "aviso": "ambar", "critico": "rojo"}

BG = "#101117"
SIDEBAR = "#151722"
PANEL = "#1b1e2a"
BORDE = "#2f3342"
TEXTO = "#f3f5fa"
SUAVE = "#8b8fa3"
ACENTO = "#7c9bff"
ERROR = "#ff7b8a"
VERDE_T = "#5fdc9a"
ROJO_T = "#ff8a9a"
AMBAR_T = "#f0b35a"
AZUL_T = "#7c9bff"
MORADO_T = "#c39bff"

HEX_FONDO = "#171b29"
HEX_BORDE = "#3a4366"
CALLE_BG = "#23283b"
CALLE_BORDE = "#4c567a"
CALLE_MARCA = "#6d7aa8"
PARCELA_VACIA_BG = "#252936"
PARCELA_BG = "#1d2233"

TONOS = {
    "verde": ("#1c3a2e", "#5fdc9a"),
    "rojo": ("#3d2230", "#ff8a9a"),
    "ambar": ("#3d3020", "#f0b35a"),
    "azul": ("#222a47", "#7c9bff"),
    "morado": ("#2f2345", "#c39bff"),
    "gris": ("#252936", "#9aa0b4"),
}


def es_oscuro() -> bool:
    return True


def aplicar_tema(page: ft.Page):
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = BG


def pad(h, v=None):
    v = h if v is None else v
    return ft.Padding(left=h, right=h, top=v, bottom=v)


def cuadricula(controles: list, columnas: int = 3, spacing: int = 16, run_spacing: int = 16) -> ft.Control:
    """Organiza controles en filas fijas sin usar Row(wrap=True)."""
    if not controles:
        return ft.Container()
    cols = max(1, columnas)
    filas = [
        ft.Row(
            controles[i : i + cols],
            spacing=spacing,
            vertical_alignment=ft.CrossAxisAlignment.START,
        )
        for i in range(0, len(controles), cols)
    ]
    return ft.Column(filas, spacing=run_spacing)


def tarjeta(
    contenido,
    padding=20,
    width=None,
    ancho=None,
    height=None,
    alto=None,
    expand=False,
    radio=16,
    bg=None,
    borde=None,
    **kwargs,
):
    w = ancho if ancho is not None else width
    h = alto if alto is not None else height
    return ft.Container(
        content=contenido,
        bgcolor=bg or PANEL,
        border=ft.Border.all(1, borde or BORDE),
        border_radius=radio,
        padding=padding,
        width=w,
        height=h,
        expand=expand,
        **kwargs,
    )


def encabezado(titulo, subtitulo=None, derecha=None):
    izq = [ft.Text(titulo, size=18, weight=ft.FontWeight.BOLD, color=TEXTO)]
    if subtitulo:
        izq.append(ft.Text(subtitulo, size=13, color=SUAVE))
    fila = [ft.Column(izq, spacing=2, expand=True)]
    if derecha:
        fila.append(derecha)
    return ft.Row(fila, vertical_alignment=ft.CrossAxisAlignment.CENTER)


def campo(
    label=None,
    value="",
    password=False,
    multiline=False,
    min_lines=1,
    max_lines=1,
    keyboard_type=None,
    width=None,
    ancho=None,
    expand=False,
    on_submit=None,
    on_change=None,
    hint_text=None,
    **kwargs,
):
    w = ancho if ancho is not None else width
    return ft.TextField(
        label=label,
        hint_text=hint_text,
        value=value,
        password=password,
        can_reveal_password=password,
        multiline=multiline,
        min_lines=min_lines,
        max_lines=max_lines,
        keyboard_type=keyboard_type,
        width=w,
        expand=expand,
        on_submit=on_submit,
        on_change=on_change,
        bgcolor=BG,
        border_color=BORDE,
        focused_border_color=ACENTO,
        color=TEXTO,
        label_style=ft.TextStyle(color=SUAVE),
        hint_style=ft.TextStyle(color=SUAVE),
        border_radius=12,
        **kwargs,
    )


def boton(
    texto,
    on_click,
    variante="primario",
    icono=None,
    pequeno=False,
    expand=False,
    width=None,
    ancho=None,
    **kwargs,
):
    w = ancho if ancho is not None else width
    estilos = {
        "primario": (ACENTO, "#0f1220", None),
        "neutro": (PANEL, TEXTO, BORDE),
        "suave": ("#222a47", ACENTO, None),
        "peligro": ("#3d2230", ROJO_T, None),
    }
    bg, fg, borde = estilos.get(variante, estilos["primario"])
    items = ([ft.Icon(icono, size=16 if pequeno else 18, color=fg)] if icono else []) + [
        ft.Text(texto, size=12 if pequeno else 14, weight=ft.FontWeight.BOLD, color=fg)
    ]
    return ft.Container(
        content=ft.Row(items, spacing=8, alignment=ft.MainAxisAlignment.CENTER, tight=not expand),
        bgcolor=bg,
        border=ft.Border.all(1, borde) if borde else None,
        border_radius=10 if pequeno else 12,
        padding=pad(12 if pequeno else 16, 7 if pequeno else 12),
        ink=True,
        on_click=on_click,
        expand=expand,
        width=w,
        **kwargs,
    )


def chip(texto, tono="gris"):
    bg, fg = TONOS.get(tono, TONOS["gris"])
    return ft.Container(
        content=ft.Text(texto, size=11, weight=ft.FontWeight.BOLD, color=fg),
        bgcolor=bg,
        border_radius=20,
        padding=pad(10, 4),
    )


def chip_estado(bar):
    est = bar.get("estado")
    if est == ABIERTO:
        return chip("Abierto", "verde")
    if est == TEMPORAL:
        quien = bar.get("cerrado_por")
        etq = {
            "autoridad": "Cerrado (Autoridad)",
            "admin": "Cerrado (Admin)",
            "protocolo": "Cerrado (Protocolo)",
        }.get(quien, "Cerrado temporal")
        return chip(etq, "rojo" if quien == "protocolo" else "ambar")
    return chip("Cerrado definitivo", "gris")


def avatar(nombre, radio=18):
    iniciales = "".join(p[0].upper() for p in (nombre or "?").split()[:2]) or "?"
    return ft.CircleAvatar(
        content=ft.Text(iniciales, size=int(radio * 0.7), weight=ft.FontWeight.BOLD, color="#ffffff"),
        bgcolor=ACENTO,
        radius=radio,
    )


def stat(etiqueta, valor, detalle="", width=None, expand=True):
    items = [
        ft.Text(etiqueta, size=11, weight=ft.FontWeight.BOLD, color=SUAVE),
        ft.Text(str(valor), size=26, weight=ft.FontWeight.BOLD, color=TEXTO),
    ]
    if detalle:
        items.append(ft.Text(detalle, size=12, color=SUAVE))
    return tarjeta(ft.Column(items, spacing=4), padding=18, width=width, expand=(expand and width is None))


def fila(celdas, pesos, cabecera=False):
    controles = []
    for celda, peso in zip(celdas, pesos):
        if isinstance(celda, str):
            celda = ft.Text(
                celda,
                size=11 if cabecera else 13,
                weight=ft.FontWeight.BOLD if cabecera else ft.FontWeight.NORMAL,
                color=SUAVE if cabecera else TEXTO,
            )
        controles.append(ft.Container(content=celda, expand=int(peso * 10)))
    return ft.Container(
        content=ft.Row(controles, spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=pad(12, 10 if cabecera else 12),
        bgcolor=BG if cabecera else None,
        border=ft.Border(bottom=ft.BorderSide(1, BORDE)),
    )


def barra_aforo(actual, maximo, ancho=140):
    pct = min(1.0, (actual / maximo) if maximo else 0.0)
    color = VERDE_T if pct < 0.75 else (AMBAR_T if pct < 0.95 else ROJO_T)
    return ft.Container(
        width=ancho,
        height=7,
        bgcolor=BORDE,
        border_radius=6,
        content=ft.Row(
            [ft.Container(width=round(max(0, ancho * pct)), height=7, bgcolor=color, border_radius=6)],
            spacing=0,
        ),
    )


def tarjeta_sensor(ind):
    tono = ind.get("tono") or NIVEL_TONO.get(ind.get("nivel"), "verde")
    _, fg = TONOS[tono]
    pct = max(0.0, min(1.0, float(ind.get("pct", 0) or 0)))
    return tarjeta(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(
                            str(ind.get("titulo", "")),
                            size=13,
                            weight=ft.FontWeight.BOLD,
                            color=SUAVE,
                            expand=True,
                        ),
                        chip(str(ind.get("etiqueta") or ind.get("nivel", "ok")).upper(), tono),
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                ft.Row(
                    [
                        ft.Text(str(ind.get("valor", "—")), size=24, weight=ft.FontWeight.BOLD, color=TEXTO),
                        ft.Text(str(ind.get("unidad", "")), size=13, color=SUAVE),
                    ],
                    spacing=6,
                    vertical_alignment=ft.CrossAxisAlignment.END,
                ),
                ft.Container(
                    width=220,
                    height=6,
                    bgcolor=BORDE,
                    border_radius=6,
                    content=ft.Row(
                        [ft.Container(width=round(220 * pct), height=6, bgcolor=fg, border_radius=6)],
                        spacing=0,
                    ),
                ),
                ft.Text(str(ind.get("detalle", "")), size=12, color=SUAVE),
            ],
            spacing=8,
        ),
        padding=16,
        width=265,
    )


def banner(alerta):
    nivel = alerta.get("nivel", "aviso")
    tono = "rojo" if nivel == "critico" else ("azul" if nivel == "info" else "ambar")
    bg, fg = TONOS[tono]
    icono = (
        ft.Icons.WARNING_AMBER
        if nivel == "critico"
        else (ft.Icons.AC_UNIT if nivel == "info" else ft.Icons.NOTIFICATIONS_ACTIVE)
    )
    return ft.Container(
        bgcolor=bg,
        border=ft.Border.all(1, fg),
        border_radius=12,
        padding=pad(14, 10),
        content=ft.Row(
            [
                ft.Icon(icono, color=fg, size=20),
                ft.Column(
                    [
                        ft.Text(alerta["titulo"], size=13, weight=ft.FontWeight.BOLD, color=fg),
                        ft.Text(alerta["mensaje"], size=12, color=fg),
                    ],
                    spacing=2,
                    expand=True,
                ),
            ],
            spacing=12,
        ),
    )


def aviso_info(texto):
    bg, fg = TONOS["azul"]
    return ft.Container(
        bgcolor=bg,
        border=ft.Border.all(1, fg),
        border_radius=12,
        padding=pad(14, 10),
        content=ft.Row(
            [
                ft.Icon(ft.Icons.INFO_OUTLINE, color=fg, size=18),
                ft.Text(texto, size=12, color=fg, expand=True),
            ],
            spacing=10,
        ),
    )


def paginador(pagina, total_paginas, al_cambiar):
    if total_paginas <= 1:
        return ft.Container()
    return ft.Row(
        [
            boton("Anterior", lambda e: al_cambiar(max(1, pagina - 1)), "neutro", pequeno=True)
            if pagina > 1
            else ft.Container(),
            ft.Text(f"Página {pagina} de {total_paginas}", size=12, color=SUAVE),
            boton("Siguiente", lambda e: al_cambiar(min(total_paginas, pagina + 1)), "neutro", pequeno=True)
            if pagina < total_paginas
            else ft.Container(),
        ],
        alignment=ft.MainAxisAlignment.END,
        spacing=10,
    )


def notificar(page: ft.Page, texto: str, error: bool = False):
    sb = ft.SnackBar(
        content=ft.Text(texto, color="#ffffff", weight=ft.FontWeight.BOLD),
        bgcolor=ERROR if error else "#1e6f46",
    )
    if hasattr(page, "show_dialog"):
        page.show_dialog(sb)
    else:
        page.overlay.append(sb)
        sb.open = True
        page.update()


def abrir_dialogo(page: ft.Page, dlg: ft.AlertDialog):
    if hasattr(page, "show_dialog"):
        page.show_dialog(dlg)
    else:
        page.dialog = dlg
        dlg.open = True
        page.update()


def cerrar_dialogo(page: ft.Page, dlg: ft.AlertDialog):
    if hasattr(page, "pop_dialog"):
        page.pop_dialog()
    else:
        dlg.open = False
        page.update()


def dialogo(page: ft.Page, titulo: str, contenido: ft.Control, texto_ok: str, al_confirmar, peligro: bool = False):
    dlg = ft.AlertDialog(
        modal=True,
        bgcolor=PANEL,
        title=ft.Text(titulo, color=TEXTO, weight=ft.FontWeight.BOLD),
        content=contenido,
        actions=[
            ft.TextButton(
                content=ft.Text("Cancelar", color=SUAVE),
                on_click=lambda e: cerrar_dialogo(page, dlg),
            ),
            ft.TextButton(
                content=ft.Text(
                    texto_ok,
                    color=ROJO_T if peligro else ACENTO,
                    weight=ft.FontWeight.BOLD,
                ),
                on_click=lambda e: al_confirmar(dlg),
            ),
        ],
    )
    abrir_dialogo(page, dlg)


def confirmar(page: ft.Page, titulo: str, mensaje: str, al_confirmar, texto_ok: str = "Confirmar"):
    def ok(dlg):
        cerrar_dialogo(page, dlg)
        al_confirmar()

    dialogo(
        page,
        titulo,
        ft.Text(mensaje, color=SUAVE, width=360),
        texto_ok,
        ok,
        peligro=True,
    )


def dialogo_alerta(page: ft.Page, criticas: list):
    dlg = ft.AlertDialog(
        modal=True,
        bgcolor=PANEL,
        title=ft.Row(
            [
                ft.Icon(ft.Icons.WARNING_AMBER, color=ROJO_T),
                ft.Text("Alerta crítica activa", color=ROJO_T, weight=ft.FontWeight.BOLD),
            ],
            spacing=8,
        ),
        content=ft.Column(
            [ft.Text(f"• {a['mensaje']}", color=TEXTO, size=13) for a in criticas],
            tight=True,
            width=420,
            spacing=8,
        ),
        actions=[
            ft.TextButton(
                content=ft.Text("Entendido", color=ACENTO, weight=ft.FontWeight.BOLD),
                on_click=lambda e: cerrar_dialogo(page, dlg),
            )
        ],
    )
    abrir_dialogo(page, dlg)