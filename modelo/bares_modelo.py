"""Modelo de locales (tabla bares) con color personalizado en PostgreSQL."""
import re
import secrets

from modelo.database_modelo import BaseDatos, ErrorIntegridad, obtener_bd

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
COLUMNAS = "id, nombre, capacidad, numero, color, estado, cerrado_por, propietario_id, apertura, cierre"


class NumeroOcupado(ValueError):
    """El número de la calle ya lo usa otro local."""


class BaresModelo:
    def __init__(self, bd: BaseDatos = None):
        self.db = bd or obtener_bd()

    def listar_todos(self) -> list:
        return self.db.consultar(f"SELECT {COLUMNAS} FROM bares ORDER BY numero, nombre")

    def listar_activos(self) -> list:
        return self.db.consultar(
            f"SELECT {COLUMNAS} FROM bares WHERE estado <> ? ORDER BY numero", (PERMANENTE,))

    def obtener(self, bar_id: str):
        return self.db.uno(f"SELECT {COLUMNAS} FROM bares WHERE id = ?", (bar_id,))

    def por_propietario(self, uid: str):
        return self.db.uno(
            f"SELECT {COLUMNAS} FROM bares WHERE propietario_id = ? AND estado <> ?", (uid, PERMANENTE))

    def numeros_ocupados(self) -> list:
        return [f["numero"] for f in self.db.consultar(
            "SELECT numero FROM bares WHERE estado <> ? ORDER BY numero", (PERMANENTE,))]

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
        try:
            with self.db.transaccion():
                if self.por_propietario(propietario_id):
                    raise ValueError("Ya tienes un local dado de alta. Solo se permite uno por propietario.")
                if numero in self.numeros_ocupados():
                    raise NumeroOcupado(f"El número {numero} de la calle ya está ocupado.")
                self.db.ejecutar(
                    f"INSERT INTO bares ({COLUMNAS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    tuple(bar[k] for k in COLUMNAS.split(", ")))
        except ErrorIntegridad:
            raise NumeroOcupado(f"El número {numero} ya está ocupado o ya tienes un local.")
        return bar

    def actualizar(self, bar_id, nombre, capacidad, apertura, cierre, color="#7c9bff"):
        nombre, capacidad, apertura, cierre, color = self._validar(nombre, capacidad, apertura, cierre, color)
        n = self.db.ejecutar(
            "UPDATE bares SET nombre = ?, capacidad = ?, color = ?, apertura = ?, cierre = ? WHERE id = ?",
            (nombre, capacidad, color, apertura, cierre, bar_id))
        if n == 0:
            raise ValueError("El local no existe.")
        return self.obtener(bar_id)

    def cambiar_estado(self, bar_id, estado, cerrado_por=None):
        n = self.db.ejecutar(
            "UPDATE bares SET estado = ?, cerrado_por = ? WHERE id = ?",
            (estado, None if estado == ABIERTO else cerrado_por, bar_id))
        if n == 0:
            raise ValueError("El local no existe.")
        return self.obtener(bar_id)

    def cerrar_todos_por_protocolo(self) -> int:
        return self.db.ejecutar(
            "UPDATE bares SET estado = ?, cerrado_por = 'protocolo' WHERE estado = ?",
            (TEMPORAL, ABIERTO))

    def eliminar(self, bar_id) -> bool:
        return self.db.ejecutar("DELETE FROM bares WHERE id = ?", (bar_id,)) > 0