"""Dashboard del Vecino: Mapa Bajos de Argüelles, reservas, informe de conflictos y mensajes."""
import flet as ft

from vista import componentes_vista as c
from vista.base_vista import PanelBase
from vista.mapa_calle_vista import MapaCalleVista


class VecinoVista(PanelBase):
    SECCIONES = [
        ("mapa", ft.Icons.MAP, "Mapa de la calle"),
        ("conflictos", ft.Icons.REPORT_PROBLEM, "Informar conflicto"),
    ]

    def en_vivo(self, clave):
        return clave == "mapa"

    def render(self, clave):
        if clave == "conflictos":
            return self._vista_informar_conflicto()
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
        return (
            "Bajos de Argüelles",
            "Consulta disponibilidad en tiempo real o reserva mesa en tu establecimiento favorito",
            [mapa.construir()],
        )

    def _vista_informar_conflicto(self):
        bares = self.conflictos.bares_disponibles() if self.conflictos else []
        if not bares:
            return (
                "Informar de un conflicto",
                "Comunica incidencias directamente a la Autoridad",
                [c.tarjeta(ft.Text("No hay establecimientos dados de alta actualmente.", color=c.SUAVE))],
            )

        selector = ft.RadioGroup(
            value=bares[0]["id"],
            content=ft.Column(
                [ft.Radio(value=b["id"], label=f"Nº {b['numero']} · {b['nombre']}") for b in bares],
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
                        "Nuevo reporte de conflicto",
                        "Tu aviso llegará al instante al panel de la Policía / Autoridad.",
                    ),
                    ft.Text("Selecciona el establecimiento:", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    selector,
                    ft.Text("Relato de lo sucedido:", size=12, weight=ft.FontWeight.BOLD, color=c.SUAVE),
                    relato,
                    ft.Row(
                        [
                            c.boton(
                                "Enviar informe a la Autoridad",
                                enviar,
                                "peligro",
                                icono=ft.Icons.SEND,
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
            "Notifica incidencias en los locales de los Bajos de Argüelles",
            [formulario],
        )