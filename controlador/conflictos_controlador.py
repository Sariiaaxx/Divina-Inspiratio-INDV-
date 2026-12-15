"""Controlador de reportes de conflictos y alertas en tiempo real para Autoridad/Admin."""
from modelo.bares_modelo import BaresModelo
from modelo.conflictos_modelo import ConflictosModelo
from modelo.database_modelo import ErrorAlmacenamiento
from controlador.cache_controlador import CacheMemoria


class ConflictosControlador:
    def __init__(self, conflictos: ConflictosModelo, bares: BaresModelo,
                 sesion, cache: CacheMemoria = None):
        self.conflictos = conflictos
        self.bares = bares
        self._sesion = sesion
        self.cache = cache or CacheMemoria()

    @property
    def usuario(self):
        return self._sesion() or {}

    @property
    def rol(self):
        return self.usuario.get("rol")

    def bares_disponibles(self) -> list[dict]:
        try:
            return self.cache.obtener("bares:activos", 2.0, self.bares.listar_activos)
        except ErrorAlmacenamiento:
            return []

    def reportar(self, bar_id: str, relato: str):
        uid = self.usuario.get("id")
        if not uid:
            return False, "Debes iniciar sesión para reportar un conflicto."
        if not bar_id:
            return False, "Selecciona el establecimiento donde ocurrió el conflicto."
        try:
            bar = self.bares.obtener(bar_id)
            if not bar:
                return False, "El establecimiento seleccionado no existe."
            self.conflictos.crear(bar_id, uid, relato)
        except (ValueError, ErrorAlmacenamiento) as e:
            return False, str(e)
        self.cache.invalidar("conflictos:")
        return True, f"Conflicto reportado en «{bar['nombre']}». La Autoridad ha sido alertada."

    def pendientes(self, bar_id: str | None = None) -> list[dict]:
        if self.rol not in ("admin", "autoridad"):
            return []
        try:
            clave = f"conflictos:pendientes:{bar_id or 'todos'}"
            return self.cache.obtener(clave, 1.5, lambda: self.conflictos.listar_pendientes(bar_id))
        except ErrorAlmacenamiento:
            return []

    def todos(self) -> list[dict]:
        if self.rol not in ("admin", "autoridad"):
            return []
        try:
            return self.cache.obtener("conflictos:todos", 2.0, self.conflictos.listar_todos)
        except ErrorAlmacenamiento:
            return []

    def atender(self, conflicto_id: int):
        if self.rol not in ("admin", "autoridad"):
            return False, "Acción reservada a la Autoridad o Admin."
        try:
            ok = self.conflictos.marcar_atendido(conflicto_id)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        if not ok:
            return False, "El reporte ya estaba atendido."
        self.cache.invalidar("conflictos:")
        return True, "Conflicto marcado como atendido."