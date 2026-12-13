"""Controlador de predicción instantánea en tiempo real."""
from modelo.bares_modelo import BaresModelo
from modelo.database_modelo import ErrorAlmacenamiento
from modelo.prediccion_modelo import PrediccionModelo
from controlador.cache_controlador import CacheMemoria


class PrediccionControlador:
    def __init__(self, modelo: PrediccionModelo, bares: BaresModelo, sesion, cache: CacheMemoria = None):
        self.modelo = modelo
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
            activos = self.cache.obtener("bares:activos", 2.0, self.bares.listar_activos)
            if self.rol == "propietario":
                uid = self.usuario.get("id")
                return [b for b in activos if b["propietario_id"] == uid]
            return activos
        except ErrorAlmacenamiento:
            return []

    def predecir(self, tipo: str, bar_id: str | None = None) -> dict:
        bares = self.bares_disponibles()
        if self.rol == "propietario":
            bar_id = bares[0]["id"] if bares else None

        if bar_id:
            bar = next((b for b in bares if b["id"] == bar_id), None)
            cap = float(bar["capacidad"]) if bar else 100.0
        else:
            cap = float(sum(b["capacidad"] for b in bares)) if bares else 100.0

        maximo = cap if tipo == "aforo" else 120.0
        minimo = 0.0 if tipo == "aforo" else 30.0
        ver = self.modelo.sensores.version() or "0"
        clave = f"pred:{tipo}:{bar_id or 'todos'}:{ver}"
        try:
            return self.cache.obtener(
                clave,
                1.5,
                lambda: self.modelo.prediccion(tipo, bar_id=bar_id, maximo=maximo, minimo=minimo),
            )
        except ErrorAlmacenamiento:
            return {
                "suficiente": False,
                "actual": 0.0,
                "historico": [],
                "proyeccion": [],
                "tendencia": "estable",
                "pendiente": 0.0,
                "r2": 0.0,
                "alerta": None,
            }