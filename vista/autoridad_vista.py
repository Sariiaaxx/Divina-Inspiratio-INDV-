"""Dashboard de la Autoridad / Policía: Mapa Hexagonal, sensores, conflictos y locales."""
import flet as ft

from vista import componentes_vista as c
from vista.base_vista import PanelBase
from vista.mapa_calle_vista import MapaCalleVista


class AutoridadVista(PanelBase):
    SECCIONES = [
        ("mapa", ft.Icons.MAP, "Mapa de la calle"),
        ("dashboard", ft.Icons.DASHBOARD, "Sensores"),
        ("conflictos", ft.Icons.REPORT_PROBLEM, "Conflictos"),
        ("bares", ft.Icons.STOREFRONT, "Bares"),
    ]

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
            )
            return (
                "Mapa Policial · Bajos de Argüelles",
                "Inspecciona sensores, conflictos y clausura locales por protocolo",
                [mapa.construir()],
            )
        if clave == "dashboard":
            return (
                "Sensores",
                "Sensores de cada local, del 1 al 5 · en vivo",
                [self.bloque_stats(), self.bloque_locales_detalle()],
            )
        if clave == "conflictos":
            return self._vista_conflictos()
        tabla = self.tabla_bares(self.crud.listar_bares(), lambda b: self.acciones_cierre(b))
        return (
            "Locales de la calle",
            "Cierre temporal por inspección o protocolo de seguridad",
            [c.tarjeta(ft.Column([c.encabezado("Todos los locales"), tabla], spacing=12))],
        )

    def _vista_conflictos(self):
        lista = self.conflictos.todos() if self.conflictos else []
        pesos = [1.2, 1.8, 1.6, 3.2, 1.2, 1.3]
        filas = [c.fila(["Hora", "Local", "Vecino", "Relato", "Estado", "Acción"], pesos, True)]
        if not lista:
            filas.append(
                ft.Container(padding=20, content=ft.Text("No hay conflictos registrados.", color=c.SUAVE))
            )
        for cf in lista:
            pend = cf["estado"] == "pendiente"
            acc = (
                c.boton(
                    "Atender",
                    lambda e, cid=cf["id"]: self.ejecutar(self.conflictos.atender(cid)),
                    "suave",
                    pequeno=True,
                )
                if pend
                else ft.Text("—", color=c.SUAVE)
            )
            filas.append(
                c.fila(
                    [
                        cf["creado"][11:16],
                        f"Nº {cf['bar_numero']} · {cf['bar_nombre']}",
                        cf["usuario_nombre"],
                        cf["relato"],
                        c.chip("Pendiente", "rojo") if pend else c.chip("Atendido", "verde"),
                        acc,
                    ],
                    pesos,
                )
            )
        return (
            "Reportes de conflictos",
            "Incidencias notificadas por los usuarios en tiempo real",
            [c.tarjeta(ft.Column([c.encabezado("Conflictos reportados"), ft.Column(filas, spacing=0)], spacing=12))],
        )