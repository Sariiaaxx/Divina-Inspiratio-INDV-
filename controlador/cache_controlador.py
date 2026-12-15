"""Caché en memoria con caducidad (TTL) e invalidación inteligente (HU-12)."""
import threading
import time


class CacheMemoria:
    """Evita repetir consultas SQL iguales.

    * TTL: cada entrada caduca sola.
    * version: si cambia (p. ej. la marca de la última lectura del simulador) la entrada se recarga.
    * invalidar(prefijo): los controladores borran lo afectado tras cada escritura."""

    def __init__(self):
        self._datos = {}
        self._lock = threading.RLock()
        self.aciertos = 0
        self.fallos = 0

    def obtener(self, clave, ttl, cargar, version=None):
        ahora = time.monotonic()
        with self._lock:
            entrada = self._datos.get(clave)
            if entrada and entrada[0] > ahora and entrada[2] == version:
                self.aciertos += 1
                return entrada[1]
        valor = cargar()  # fuera del bloqueo: una consulta lenta no bloquea a los demás
        with self._lock:
            self._datos[clave] = (time.monotonic() + ttl, valor, version)
            self.fallos += 1
        return valor

    def invalidar(self, *prefijos):
        """Sin argumentos vacía todo; con prefijos, solo las claves que empiecen por ellos."""
        with self._lock:
            if not prefijos:
                self._datos.clear()
                return
            for clave in [k for k in self._datos if k.startswith(prefijos)]:
                del self._datos[clave]

    def estadisticas(self) -> dict:
        total = self.aciertos + self.fallos
        return {"aciertos": self.aciertos, "fallos": self.fallos, "entradas": len(self._datos),
                "tasa_acierto": self.aciertos / total if total else 0.0}