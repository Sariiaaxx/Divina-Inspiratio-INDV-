"""Modelo de locales con color personalizado, almacenado en bares.json."""
import re
import secrets
import threading

from modelo.gestor_modelo import GestorModelo

CERROJO = threading.RLock()

ABIERTO = "abierto"
TEMPORAL = "cerrado_temporal"
PERMANENTE = "cerrado_permanente"
NUMEROS = (1, 2, 3, 4, 5)
RE_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RE_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
COLORES_BAR = [
    ("#7c9bff", "Azul Índigo"),
    ("#5fdc9a", "Verde Esmeralda"),
    ("#f0b35a", "Ámbar Dorado"),
    ("#ff7b9c", "Coral"),
    ("#b388ff", "Violeta"),
    ("#4dd0e1", "Turquesa"),
    ("#ff8a65", "Terracota"),
    ("#aed581", "Lima Suave"),
]


class NumeroOcupado(ValueError):
    """El número de la calle ya lo usa otro local."""


class BaresModelo:
    def __init__(self):
        self._gestor = GestorModelo("bares.json")

    def _leer(self) -> list:
        return list(self._gestor.leer() or [])

    def listar_todos(self) -> list:
        return sorted(self._leer(), key=lambda b: (b["numero"], b["nombre"]))

    def listar_activos(self) -> list:
        return sorted((b for b in self._leer() if b["estado"] != PERMANENTE), key=lambda b: b["numero"])

    def obtener(self, bar_id: str):
        return next((b for b in self._leer() if b["id"] == bar_id), None)

    def por_propietario(self, uid: str):
        return next(
            (b for b in self._leer() if b["propietario_id"] == uid and b["estado"] != PERMANENTE), None)

    def numeros_ocupados(self) -> list:
        return sorted(b["numero"] for b in self._leer() if b["estado"] != PERMANENTE)

    @staticmethod
    def _entero(valor, campo):
        try:
            return int(str(valor).strip())
        except ValueError:
            raise ValueError(f"{campo} debe ser un número entero.")

    def _validar(self, nombre, capacidad, apertura, cierre, color="#7c9bff"):
        nombre = (nombre or "").strip()
        if not 2 <= len(nombre) <= 40:
            raise ValueError("El nombre debe tener entre 2 y 40 caracteres.")
        capacidad = self._entero(capacidad, "La capacidad")
        if not 1 <= capacidad <= 5000:
            raise ValueError("La capacidad debe estar entre 1 y 5000 personas.")
        apertura, cierre = (apertura or "").strip(), (cierre or "").strip()
        if not (RE_HORA.match(apertura) and RE_HORA.match(cierre)):
            raise ValueError("Los horarios deben tener formato HH:MM (por ejemplo 18:00).")
        color = (color or "#7c9bff").strip()
        if not RE_COLOR.match(color):
            color = "#7c9bff"
        return nombre, capacidad, apertura, cierre, color

    def crear(self, nombre, capacidad, numero, propietario_id, apertura="18:00", cierre="02:00", color="#7c9bff"):
        nombre, capacidad, apertura, cierre, color = self._validar(nombre, capacidad, apertura, cierre, color)
        numero = self._entero(numero, "El número de calle")
        if numero not in NUMEROS:
            raise ValueError("El número de calle debe estar entre 1 y 5.")
        bar = {
            "id": secrets.token_hex(6), "nombre": nombre, "capacidad": capacidad,
            "numero": numero, "color": color, "estado": ABIERTO, "cerrado_por": None,
            "propietario_id": propietario_id, "apertura": apertura, "cierre": cierre,
        }
        with CERROJO:
            bares = self._leer()
            activos = [b for b in bares if b["estado"] != PERMANENTE]
            if any(b["propietario_id"] == propietario_id for b in activos):
                raise ValueError("Ya tienes un local dado de alta. Solo se permite uno por propietario.")
            if any(b["numero"] == numero for b in activos):
                raise NumeroOcupado(f"El número {numero} de la calle ya está ocupado.")
            bares.append(bar)
            self._gestor.guardar(bares)
        return bar

    def _modificar(self, bar_id, cambios: dict):
        with CERROJO:
            bares = self._leer()
            bar = next((b for b in bares if b["id"] == bar_id), None)
            if bar is None:
                raise ValueError("El local no existe.")
            bar.update(cambios)
            self._gestor.guardar(bares)
            return bar

    def actualizar(self, bar_id, nombre, capacidad, apertura, cierre, color="#7c9bff"):
        nombre, capacidad, apertura, cierre, color = self._validar(nombre, capacidad, apertura, cierre, color)
        return self._modificar(bar_id, {
            "nombre": nombre, "capacidad": capacidad, "color": color,
            "apertura": apertura, "cierre": cierre})

    def cambiar_estado(self, bar_id, estado, cerrado_por=None):
        return self._modificar(bar_id, {
            "estado": estado, "cerrado_por": None if estado == ABIERTO else cerrado_por})

    def cerrar_todos_por_protocolo(self) -> int:
        with CERROJO:
            bares = self._leer()
            n = 0
            for b in bares:
                if b["estado"] == ABIERTO:
                    b["estado"], b["cerrado_por"] = TEMPORAL, "protocolo"
                    n += 1
            if n:
                self._gestor.guardar(bares)
            return n

    def eliminar(self, bar_id) -> bool:
        with CERROJO:
            bares = self._leer()
            restantes = [b for b in bares if b["id"] != bar_id]
            if len(restantes) == len(bares):
                return False
            self._gestor.guardar(restantes)
            return True