"""Modelo de sensores: lee registros/sensores.json (lo escribe assets/simulador_sensores.py)."""
import os
from datetime import datetime

from modelo.gestor_modelo import GestorModelo, con_bloqueo


class SensoresModelo:
    def __init__(self, gestor: GestorModelo = None, gestor_eventos: GestorModelo = None):
        self.gestor = gestor or GestorModelo("sensores.json")
        self.gestor_eventos = gestor_eventos or GestorModelo("eventos_simulador.json")

    def listar(self) -> list:
        return self.gestor.leer()

    def obtener(self, bar_id: str):
        return next((r for r in self.gestor.leer() if r.get("bar_id") == bar_id), None)

    def ultima_actualizacion(self):
        """Momento de la última escritura del simulador (None si no hay archivo)."""
        try:
            return datetime.fromtimestamp(os.path.getmtime(self.gestor.archivo))
        except OSError:
            return None

    @con_bloqueo
    def encolar_evento(self, numero: int, tipo: str):
        """Pide al simulador que fuerce un evento (lo recoge en su próxima lectura)."""
        eventos = self.gestor_eventos.leer()
        eventos.append({"numero": numero, "tipo": tipo,
                        "creado": datetime.now().isoformat(timespec="seconds")})
        self.gestor_eventos.guardar(eventos)