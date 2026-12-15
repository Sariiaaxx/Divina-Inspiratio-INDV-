"""Controlador CRUD de locales: permisos por rol, colores y bloqueo por protocolo."""
from modelo.database_modelo import ErrorAlmacenamiento
from modelo.bares_modelo import (
    BaresModelo, ABIERTO, TEMPORAL, PERMANENTE, NUMEROS, NumeroOcupado, COLORES_BAR
)
from modelo.sensores_modelo import SensoresModelo
from modelo.usuarios_modelo import UsuariosModel
from controlador.cache_controlador import CacheMemoria

__all__ = ["CrudBaresControlador", "ABIERTO", "TEMPORAL", "PERMANENTE", "NUMEROS", "COLORES_BAR"]

RANGO = {"propietario": 1, "autoridad": 2, "admin": 3, "protocolo": 2}


class CrudBaresControlador:
    def __init__(self, bares: BaresModelo, usuarios: UsuariosModel, sesion,
                 cache: CacheMemoria = None, sensores: SensoresModelo = None):
        self.bares = bares
        self.usuarios = usuarios
        self._sesion = sesion
        self.cache = cache or CacheMemoria()
        self.sensores = sensores

    @property
    def usuario(self):
        return self._sesion() or {}

    @property
    def rol(self):
        return self.usuario.get("rol")

    def numeros_ocupados(self):
        try:
            return self.cache.obtener("bares:ocupados", 2.0, self.bares.numeros_ocupados)
        except ErrorAlmacenamiento:
            return []

    def mi_local(self):
        if self.rol != "propietario":
            return None
        uid = self.usuario.get("id")
        try:
            return self.cache.obtener(f"bares:mio:{uid}", 2.0, lambda: self.bares.por_propietario(uid))
        except ErrorAlmacenamiento:
            return None

    def listar_bares(self):
        if self.rol not in ("admin", "autoridad"):
            return []
        try:
            lista = self.cache.obtener(
                f"bares:lista:{self.rol}", 2.0,
                self.bares.listar_todos if self.rol == "admin" else self.bares.listar_activos)
            nombres = {u["id"]: u["nombre"] for u in self.cache.obtener(
                "usuarios:directorio:todos", 10.0, lambda: self.usuarios.directorio(""))}
        except ErrorAlmacenamiento:
            return []
        return [dict(b, propietario_nombre=nombres.get(b.get("propietario_id"), "—")) for b in lista]

    def _ejecutar(self, accion, mensaje_ok):
        try:
            accion()
        except NumeroOcupado as e:
            return False, str(e)
        except (ValueError, ErrorAlmacenamiento) as e:
            return False, str(e)
        self.cache.invalidar("bares:")
        return True, mensaje_ok

    def _es_suyo(self, bar):
        return bar["propietario_id"] == self.usuario.get("id")

    def _bar(self, bar_id):
        bar = self.bares.obtener(bar_id)
        if bar is None or bar["estado"] == PERMANENTE:
            raise ValueError("El local no existe.")
        return bar

    def _comprobar_gestion(self, bar):
        if self.rol in ("admin", "autoridad"):
            return
        if self.rol == "propietario" and self._es_suyo(bar):
            return
        raise ValueError("No tienes permiso sobre este local.")

    def crear_local(self, nombre, capacidad, numero, apertura, cierre, color="#7c9bff"):
        def accion():
            if self.rol != "propietario":
                raise ValueError("Solo los propietarios pueden dar de alta un local.")
            self.bares.crear(nombre, capacidad, numero, self.usuario["id"], apertura, cierre, color)
        return self._ejecutar(accion, "Local creado y publicado en el mapa.")

    def editar_local(self, bar_id, nombre, capacidad, apertura, cierre, color="#7c9bff"):
        def accion():
            bar = self._bar(bar_id)
            if not (self.rol == "propietario" and self._es_suyo(bar)):
                raise ValueError("Solo el propietario puede editar su local.")
            self.bares.actualizar(bar_id, nombre, capacidad, apertura, cierre, color)
        return self._ejecutar(accion, "Local actualizado.")

    def cerrar_temporal(self, bar_id, por_protocolo: bool = False):
        def accion():
            bar = self._bar(bar_id)
            self._comprobar_gestion(bar)
            quien = "protocolo" if (por_protocolo and self.rol in ("admin", "autoridad")) else self.rol
            self.bares.cambiar_estado(bar_id, TEMPORAL, cerrado_por=quien)
        return self._ejecutar(accion, "Local cerrado temporalmente.")

    def abrir(self, bar_id):
        def accion():
            bar = self._bar(bar_id)
            self._comprobar_gestion(bar)
            quien = bar.get("cerrado_por") or "propietario"
            if RANGO.get(self.rol, 0) < RANGO.get(quien, 1):
                nombre = {
                    "autoridad": "la Autoridad",
                    "admin": "el Admin Supremo",
                    "protocolo": "la Autoridad o el Admin tras verificar seguridad",
                }.get(quien, "un superior")
                raise ValueError(f"Este local lo cerró {nombre}; no puedes reabrirlo todavía.")
            if self.sensores:
                reg = self.sensores.registros().get(bar_id, {})
                temp = float(reg.get("sensores", {}).get("temperatura", {}).get("valor", 20.0))
                caudal = float(reg.get("sensores", {}).get("caudal", {}).get("valor", 0.0))
                if temp > 45.0 or caudal > 25.0:
                    raise ValueError("No se puede reabrir: persiste una condición crítica de incendio o inundación.")
            self.bares.cambiar_estado(bar_id, ABIERTO)
        return self._ejecutar(accion, "Local abierto de nuevo.")

    def cerrar_permanente(self, bar_id):
        def accion():
            bar = self._bar(bar_id)
            if self.rol == "admin":
                self.bares.cambiar_estado(bar_id, PERMANENTE, cerrado_por="admin")
            elif self.rol == "propietario" and self._es_suyo(bar):
                self.bares.eliminar(bar_id)
            else:
                raise ValueError("No tienes permiso para cerrar este local definitivamente.")
        return self._ejecutar(accion, "Local cerrado definitivamente. La parcela queda libre.")