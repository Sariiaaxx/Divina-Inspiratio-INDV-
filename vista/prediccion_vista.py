"""Vista de predicción en tiempo real con gráfica Canvas y actualización automática cada tick."""
import flet as ft
import flet.canvas as cv

from vista import componentes_vista as c


class PrediccionVista:
    def __init__(self, page, prediccion_ctl):
        self.page = page
        self.ctl = prediccion_ctl
        self.tipo = "ruido"
        self.bar_id = None
        self._cont_selector = ft.Row(spacing=8, scroll=ft.ScrollMode.AUTO)
        self._cont_metricas = ft.Row(spacing=16)
        self._cont_alerta = ft.Column(spacing=8)
        self._cont_grafica = ft.Column(spacing=10)
        self.raiz = ft.Column(
            [
                self._cont_selector,
                self._cont_alerta,
                self._cont_metricas,
                self._cont_grafica,
            ],
            spacing=16,
        )

    def cargar(self):
        self.actualizar()

    def refrescar_si_toca(self):
        """Se ejecuta en cada tick en vivo para actualizar la regresión al instante."""
        self.actualizar()

    def _elegir_tipo(self, nuevo_tipo: str):
        self.tipo = nuevo_tipo
        self.actualizar()
        self.page.update()

    def _elegir_bar(self, nuevo_bar_id: str | None):
        self.bar_id = nuevo_bar_id
        self.actualizar()
        self.page.update()

    def actualizar(self):
        bares = self.ctl.bares_disponibles()
        if self.ctl.rol == "propietario":
            self.bar_id = bares[0]["id"] if bares else None
        elif self.bar_id and not any(b["id"] == self.bar_id for b in bares):
            self.bar_id = None

        chips_tipo = [
            self._pill("Ruido (dB)", self.tipo == "ruido", lambda e: self._elegir_tipo("ruido")),
            self._pill("Aforo (personas)", self.tipo == "aforo", lambda e: self._elegir_tipo("aforo")),
        ]
        chips_bar = []
        if self.ctl.rol != "propietario":
            chips_bar.append(
                self._pill("Toda la calle", self.bar_id is None, lambda e: self._elegir_bar(None))
            )
        for b in bares:
            chips_bar.append(
                self._pill(
                    f"Nº {b['numero']} · {b['nombre']}",
                    self.bar_id == b["id"],
                    lambda e, bid=b["id"]: self._elegir_bar(bid),
                )
            )
        self._cont_selector.controls = chips_tipo + [ft.Container(width=12)] + chips_bar

        res = self.ctl.predecir(self.tipo, self.bar_id)
        unidad = "dB" if self.tipo == "ruido" else "pers."

        self._cont_alerta.controls = (
            [c.banner({"nivel": "aviso", "titulo": "Alerta predictiva", "mensaje": res["alerta"]})]
            if res["alerta"]
            else []
        )

        tendencia_txt = {
            "sube": f"Al alza (+{res['pendiente']} {unidad}/tick)",
            "baja": f"A la baja ({res['pendiente']} {unidad}/tick)",
            "estable": "Estable",
        }.get(res["tendencia"], "Estable")

        ultimo_proj = res["proyeccion"][-1]["valor"] if res["proyeccion"] else res["actual"]

        self._cont_metricas.controls = [
            c.stat("LECTURA ACTUAL", f"{res['actual']} {unidad}", "recopilada ahora mismo"),
            c.stat("PROYECCIÓN (+18 s)", f"{ultimo_proj} {unidad}", "estimación lineal"),
            c.stat("TENDENCIA", tendencia_txt, f"ajuste R² = {res['r2']}"),
        ]

        self._cont_grafica.controls = [
            c.tarjeta(
                ft.Column(
                    [
                        c.encabezado(
                            f"Evolución y proyección en vivo ({'Ruido' if self.tipo == 'ruido' else 'Aforo'})",
                            "Azul: lecturas reales recopiladas · Ámbar: proyección lineal inmediata",
                        ),
                        self._dibujar_grafica(res, unidad),
                    ],
                    spacing=12,
                )
            )
        ]

    def _pill(self, texto: str, activo: bool, on_click) -> ft.Control:
        return ft.Container(
            content=ft.Text(
                texto,
                size=12,
                weight=ft.FontWeight.BOLD,
                color="#0f1220" if activo else c.TEXTO,
            ),
            bgcolor=c.ACENTO if activo else c.PANEL,
            border=ft.Border.all(1, c.ACENTO if activo else c.BORDE),
            border_radius=16,
            padding=c.pad(12, 6),
            ink=True,
            on_click=on_click,
        )

    def _dibujar_grafica(self, res: dict, unidad: str) -> ft.Control:
        hist = res["historico"]
        proj = res["proyeccion"]
        if not res["suficiente"]:
            return ft.Container(
                padding=24,
                content=ft.Text(
                    "Recopilando primeras lecturas en tiempo real… (en unos segundos aparecerá la curva).",
                    color=c.SUAVE,
                ),
            )

        todos = [p["valor"] for p in hist] + [p["valor"] for p in proj]
        v_min = min(todos)
        v_max = max(todos)
        if v_max - v_min < 5:
            v_min = max(0.0, v_min - 5.0)
            v_max = v_max + 5.0

        ancho = 760
        alto = 220
        pad_x = 36
        pad_y = 24
        util_w = ancho - 2 * pad_x
        util_h = alto - 2 * pad_y
        total_pts = len(hist) + len(proj)

        def coord(idx: int, val: float) -> tuple[float, float]:
            x = pad_x + (idx / max(1, total_pts - 1)) * util_w
            norm = (val - v_min) / max(0.001, v_max - v_min)
            y = alto - pad_y - norm * util_h
            return x, y

        shapes = [
            cv.Line(pad_x, pad_y, pad_x, alto - pad_y, paint=ft.Paint(color="#2f3342", stroke_width=1.5)),
            cv.Line(pad_x, alto - pad_y, ancho - pad_x, alto - pad_y, paint=ft.Paint(color="#2f3342", stroke_width=1.5)),
        ]

        pts_hist = [coord(i, p["valor"]) for i, p in enumerate(hist)]
        for i in range(len(pts_hist) - 1):
            shapes.append(
                cv.Line(
                    pts_hist[i][0], pts_hist[i][1],
                    pts_hist[i + 1][0], pts_hist[i + 1][1],
                    paint=ft.Paint(color="#7c9bff", stroke_width=3),
                )
            )
        for px, py in pts_hist:
            shapes.append(cv.Circle(px, py, 4, paint=ft.Paint(color="#7c9bff", style=ft.PaintingStyle.FILL)))

        pts_proj = [pts_hist[-1]] + [coord(len(hist) + j, p["valor"]) for j, p in enumerate(proj)]
        for i in range(len(pts_proj) - 1):
            shapes.append(
                cv.Line(
                    pts_proj[i][0], pts_proj[i][1],
                    pts_proj[i + 1][0], pts_proj[i + 1][1],
                    paint=ft.Paint(color="#f0b35a", stroke_width=3),
                )
            )
        for px, py in pts_proj[1:]:
            shapes.append(cv.Circle(px, py, 4, paint=ft.Paint(color="#f0b35a", style=ft.PaintingStyle.FILL)))

        etiquetas_proj = c.cuadricula(
            [
                ft.Text(
                    f"{p['etiqueta']}: {p['valor']} {unidad}",
                    size=11,
                    color=c.AMBAR_T,
                    weight=ft.FontWeight.BOLD,
                )
                for p in proj
            ],
            columnas=4,
            spacing=14,
            run_spacing=6,
        )

        return ft.Column(
            [
                ft.Row(
                    [
                        ft.Text(f"Máx: {v_max:.1f} {unidad}", size=11, color=c.SUAVE),
                        ft.Text(f"Mín: {v_min:.1f} {unidad}", size=11, color=c.SUAVE),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ft.Row([cv.Canvas(width=ancho, height=alto, shapes=shapes)], scroll=ft.ScrollMode.AUTO),
                etiquetas_proj,
            ],
            spacing=8,
        )