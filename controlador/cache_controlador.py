"""Caché en memoria con caducidad, versión opcional e invalidación por prefijo."""
import threading
import time


class CacheMemoria:
    def __init__(self):
        self._datos: dict[str, tuple] = {}  # clave -> (valor, caduca_en, version)
        self._cerrojo = threading.RLock()

    def obtener(self, clave: str, ttl: float, cargar, version=None):
        """Devuelve el valor cacheado si no ha caducado y la versión coincide; si no, llama a `cargar()`."""
        ahora = time.monotonic()
        with self._cerrojo:
            entrada = self._datos.get(clave)
            if entrada and entrada[1] > ahora and entrada[2] == version:
                return entrada[0]
        valor = cargar()  # fuera del cerrojo: si falla, no se cachea nada
        with self._cerrojo:
            self._datos[clave] = (valor, time.monotonic() + ttl, version)
        return valor

    def invalidar(self, *prefijos: str):
        """Elimina las entradas cuya clave empiece por alguno de los prefijos (sin prefijos: todo)."""
        with self._cerrojo:
            if not prefijos:
                self._datos.clear()
                return
            for clave in [k for k in self._datos if k.startswith(prefijos)]:
                del self._datos[clave]