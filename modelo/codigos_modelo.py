"""Modelo de códigos de invitación de un solo uso, almacenado en codigos.json."""
import secrets
from datetime import datetime

from modelo.gestor_modelo import BLOQUEO as CERROJO, GestorModelo

PREFIJOS = {"autoridad": "AUT", "propietario": "PRO"}
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _normal(ts) -> str:
    return str(ts or "").replace("T", " ")[:19]


def _bloque(n=4) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(n))


class CodigosModel:
    def __init__(self):
        self._gestor = GestorModelo("codigos.json")

    @staticmethod
    def _norm(codigo: str) -> str:
        return (codigo or "").strip().upper()

    def _leer(self) -> list:
        return [c for c in (self._gestor.leer() or []) if c.get("rol") in PREFIJOS and c.get("codigo")]

    def listar(self) -> list:
        # Orden: más recientes primero; a igual fecha, por código ascendente.
        filas = sorted(self._leer(), key=lambda c: c["codigo"])
        return sorted(filas, key=lambda c: _normal(c.get("creado")), reverse=True)

    def listar_pagina(self, pagina: int, tamano: int):
        """Paginación: devuelve (filas, total, pagina_real)."""
        todos = self.listar()
        total = len(todos)
        paginas = max(1, -(-total // tamano))
        pagina = min(max(1, pagina), paginas)
        return todos[(pagina - 1) * tamano: pagina * tamano], total, pagina

    def generar(self, rol: str) -> dict:
        if rol not in PREFIJOS:
            raise ValueError("Solo se generan códigos para Autoridad y Propietario.")
        with CERROJO:
            codigos = self._leer()
            existentes = {c["codigo"] for c in codigos}
            while True:
                codigo = f"{PREFIJOS[rol]}-{_bloque()}-{_bloque()}"
                if codigo not in existentes:
                    break
            nuevo = {
                "codigo": codigo, "rol": rol, "usado": False,
                "creado": ahora(), "usado_por": None, "usado_en": None,
            }
            codigos.append(nuevo)
            self._gestor.guardar(codigos)
            return nuevo

    def validar(self, codigo: str, rol: str) -> bool:
        codigo = self._norm(codigo)
        return any(
            c["codigo"] == codigo and c["rol"] == rol and not c.get("usado")
            for c in self._leer())

    def consumir(self, codigo: str, rol: str, correo: str) -> bool:
        """Valida y gasta el código de forma atómica: dos registros a la vez no pueden usarlo."""
        codigo = self._norm(codigo)
        with CERROJO:
            codigos = self._leer()
            for c in codigos:
                if c["codigo"] == codigo and c["rol"] == rol and not c.get("usado"):
                    c["usado"] = True
                    c["usado_por"] = correo.strip().lower()
                    c["usado_en"] = ahora()
                    self._gestor.guardar(codigos)
                    return True
        return False

    # Alias: el controlador de autenticación llama a este método como `usar`.
    usar = consumir