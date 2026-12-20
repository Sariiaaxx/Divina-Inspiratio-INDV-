
"""Modelo de reportes de conflictos, almacenado en conflictos.json."""
from datetime import datetime

from modelo.gestor_modelo import BLOQUEO, GestorModelo


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ConflictosModelo:
    def __init__(self):
        self._gestor = GestorModelo("conflictos.json")
        self._bares = GestorModelo("bares.json")
        self._usuarios = GestorModelo("usuarios.json")

    def _leer(self) -> list:
        return list(self._gestor.leer() or [])

    def crear(self, bar_id: str, usuario_id: str, relato: str) -> dict:
        texto = (relato or "").strip()
        if len(texto) < 5:
            raise ValueError("Describe brevemente lo sucedido (mínimo 5 caracteres).")
        with BLOQUEO:
            conflictos = self._leer()
            conflicto = {
                "id": max((c["id"] for c in conflictos), default=0) + 1,
                "bar_id": bar_id,
                "usuario_id": usuario_id,
                "relato": texto[:1000],
                "estado": "pendiente",
                "creado": ahora(),
            }
            conflictos.append(conflicto)
            self._gestor.guardar(conflictos)
            return conflicto

    def _enriquecer(self, filas: list[dict]) -> list[dict]:
        """Añade nombre/número del local y nombre del usuario (omite reportes huérfanos)."""
        bares = {b["id"]: b for b in (self._bares.leer() or [])}
        usuarios = {u["id"]: u for u in (self._usuarios.leer() or [])}
        return [
            {**c,
             "bar_nombre": bares[c["bar_id"]]["nombre"],
             "bar_numero": bares[c["bar_id"]]["numero"],
             "usuario_nombre": usuarios[c["usuario_id"]]["nombre"]}
            for c in filas
            if c["bar_id"] in bares and c["usuario_id"] in usuarios
        ]

    def listar_pendientes(self, bar_id: str | None = None) -> list[dict]:
        filas = [c for c in self._leer()
                 if c["estado"] == "pendiente" and (not bar_id or c["bar_id"] == bar_id)]
        filas.sort(key=lambda c: c["id"], reverse=True)
        return self._enriquecer(filas)[:50]

    def listar_todos(self, limite: int = 50) -> list[dict]:
        filas = sorted(self._leer(), key=lambda c: c["id"], reverse=True)
        return self._enriquecer(filas)[:limite]

    def marcar_atendido(self, conflicto_id: int) -> bool:
        with BLOQUEO:
            conflictos = self._leer()
            for c in conflictos:
                if c["id"] == conflicto_id and c["estado"] == "pendiente":
                    c["estado"] = "atendido"
                    self._gestor.guardar(conflictos)
                    return True
        return False