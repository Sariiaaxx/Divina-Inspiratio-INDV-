"""Utilidad común: lectura/escritura segura de archivos JSON en registros/."""
import functools
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

DIR_REGISTROS = Path(__file__).resolve().parent.parent / "registros"

# Bloqueo entre hilos de la propia app. Entre procesos (app <-> simulador) se usa
# escritura atómica + reintentos si Windows tiene el archivo abierto un instante.
BLOQUEO = threading.RLock()


def con_bloqueo(funcion):
    """Decorador: hace atómica una operación leer-modificar-guardar."""
    @functools.wraps(funcion)
    def interna(*args, **kwargs):
        with BLOQUEO:
            return funcion(*args, **kwargs)
    return interna


class ErrorAlmacenamiento(Exception):
    """El archivo JSON no se pudo leer o escribir."""


class GestorModelo:
    INTENTOS = 6

    def __init__(self, nombre_archivo: str, directorio=DIR_REGISTROS):
        self.archivo = Path(directorio) / nombre_archivo
        try:
            self.archivo.parent.mkdir(parents=True, exist_ok=True)
            if not self.archivo.exists():
                self.guardar([])
        except OSError as e:
            raise ErrorAlmacenamiento(f"No se pudo preparar 'registros/': {e}")

    def leer(self) -> list:
        with BLOQUEO:
            return self._leer()

    def _leer(self) -> list:
        ultimo = None
        for intento in range(self.INTENTOS):
            try:
                with open(self.archivo, "r", encoding="utf-8") as f:
                    datos = json.load(f)
                if not isinstance(datos, list):
                    raise ValueError("Estructura inesperada")
                return datos
            except ValueError as e:               # incluye JSONDecodeError
                ultimo = e
                if intento < 2:                   # otro proceso puede estar escribiendo
                    time.sleep(0.1)
                    continue
                break
            except PermissionError as e:          # Windows: otro proceso lo tiene abierto
                ultimo = e
                time.sleep(0.05 * (intento + 1))
            except OSError as e:
                raise ErrorAlmacenamiento(f"No se pudo leer {self.archivo.name}: {e}")
        if isinstance(ultimo, ValueError):
            copia = self.archivo.with_name(
                f"{self.archivo.stem}.corrupto-{datetime.now():%Y%m%d%H%M%S}.json")
            try:
                os.replace(self.archivo, copia)
            except OSError:
                pass
            self.guardar([])
            raise ErrorAlmacenamiento(
                f"{self.archivo.name} estaba dañado. Se guardó una copia "
                f"({copia.name}) y se creó uno nuevo.")
        raise ErrorAlmacenamiento(f"No se pudo leer {self.archivo.name}: {ultimo}")

    def guardar(self, datos: list):
        with BLOQUEO:
            self._guardar(datos)

    def _guardar(self, datos: list):
        tmp = self.archivo.with_suffix(".tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=2)
            for intento in range(self.INTENTOS + 4):
                try:
                    os.replace(tmp, self.archivo)  # escritura atómica
                    return
                except PermissionError:            # otro proceso lo está leyendo un instante
                    if intento == self.INTENTOS + 3:
                        raise
                    time.sleep(0.05)
        except OSError as e:
            raise ErrorAlmacenamiento(f"No se pudo guardar {self.archivo.name}: {e}")