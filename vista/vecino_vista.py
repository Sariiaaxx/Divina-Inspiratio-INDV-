"""Dashboard del Vecino: solo ve si cada local está abierto y lleno o disponible."""
from datetime import datetime

import flet as ft

from vista import componentes_vista as c
from vista.base_vista import PanelBase


class VecinoVista(PanelBase):
    SECCIONES = [("calle", ft.Icons.STOREFRONT, "La calle")]

    def render(self, clave):
        pesos = [0.6, 2.4, 1.7, 2.0, 1.6]
        filas = [c.fila(["Nº", "Local", "Estado", "Disponibilidad", "Horario"], pesos, True)]
        for f in self.sensores.estado_calle():   # solo datos públicos: nada de temperatura ni caudal
            b = f["bar"]
            if b is None:
                filas.append(c.fila([str(f["numero"]), ft.Text("Sin local", color=c.SUAVE),
                                     c.chip("Libre", "gris"), "—", "—"], pesos))
                continue
            filas.append(c.fila([str(f["numero"]),
                                 ft.Text(b["nombre"], size=13, weight=ft.FontWeight.BOLD, color=c.TEXTO),
                                 c.chip_estado(b), c.chip_disponibilidad(f["disponibilidad"]),
                                 f"{b['apertura']} – {b['cierre']}"], pesos))
        leyenda = ft.Row([c.chip_disponibilidad("disponible"), c.chip_disponibilidad("casi_lleno"),
                          c.chip_disponibilidad("lleno")], spacing=8)
        pie = ft.Text(f"Última actualización: {datetime.now():%H:%M:%S}", size=12, color=c.SUAVE)
        return ("La calle", "Qué locales están abiertos y si tienen sitio · en vivo",
                [c.tarjeta(ft.Column([c.encabezado("Estado de los locales", "Vista de solo lectura"),
                                      ft.Column(filas, spacing=0), leyenda, pie], spacing=12))])