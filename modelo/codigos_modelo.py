"""Modelo de códigos de invitación de un solo uso con sincronización con registros/codigos.json."""
import secrets

from modelo.database_modelo import BaseDatos, ErrorIntegridad, obtener_bd, ahora
from modelo.gestor_modelo import GestorModelo

PREFIJOS = {"autoridad": "AUT", "propietario": "PRO"}
ALFABETO = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _bloque(n=4) -> str:
    return "".join(secrets.choice(ALFABETO) for _ in range(n))


class CodigosModel:
    def __init__(self, bd: BaseDatos = None):
        self.db = bd or obtener_bd()
        self._gestor = GestorModelo("codigos.json")
        self._importar_json()
        self._exportar_json()

    # ---------- sincronización JSON <-> SQLite ----------
    def _importar_json(self):
        for c in self._gestor.leer():
            if c.get("rol") not in PREFIJOS:
                continue
            creado = str(c.get("creado", "")).replace("T", " ")[:19] or ahora()
            usado_en = str(c["usado_en"]).replace("T", " ")[:19] if c.get("usado_en") else None
            try:
                self.db.ejecutar(
                    "INSERT INTO codigos_invitacion (codigo, rol, creado, usado, usado_por, usado_en) "
                    "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
                    (self._norm(c["codigo"]), c["rol"], creado, bool(c.get("usado")),
                     c.get("usado_por"), usado_en),
                )
            except (KeyError, ErrorIntegridad):
                continue

    def _exportar_json(self):
        datos = [
            {
                "codigo": c["codigo"],
                "rol": c["rol"],
                "usado": bool(c["usado"]),
                "creado": str(c["creado"]).replace(" ", "T"),
                "usado_por": c["usado_por"],
                "usado_en": str(c["usado_en"]).replace(" ", "T") if c["usado_en"] else None,
            }
            for c in self.listar()
        ]
        self._gestor.guardar(datos)

    @staticmethod
    def _norm(codigo: str) -> str:
        return (codigo or "").strip().upper()

    def listar(self) -> list:
        return self.db.consultar("SELECT * FROM codigos_invitacion ORDER BY creado DESC, codigo")

    def listar_pagina(self, pagina: int, tamano: int):
        """Paginación: devuelve (filas, total, pagina_real)."""
        total = self.db.uno("SELECT COUNT(*) AS n FROM codigos_invitacion")["n"]
        paginas = max(1, -(-total // tamano))
        pagina = min(max(1, pagina), paginas)
        filas = self.db.consultar(
            "SELECT * FROM codigos_invitacion ORDER BY creado DESC, codigo LIMIT ? OFFSET ?",
            (tamano, (pagina - 1) * tamano))
        return filas, total, pagina

    def generar(self, rol: str) -> dict:
        if rol not in PREFIJOS:
            raise ValueError("Solo se generan códigos para Autoridad y Propietario.")
        while True:
            codigo = f"{PREFIJOS[rol]}-{_bloque()}-{_bloque()}"
            try:
                self.db.ejecutar(
                    "INSERT INTO codigos_invitacion (codigo, rol, creado, usado) VALUES (?, ?, ?, ?)",
                    (codigo, rol, ahora(), False))
                creado = self.db.uno("SELECT * FROM codigos_invitacion WHERE codigo = ?", (codigo,))
                self._exportar_json()
                return creado
            except ErrorIntegridad:
                continue

    def validar(self, codigo: str, rol: str) -> bool:
        return self.db.uno(
            "SELECT 1 AS ok FROM codigos_invitacion WHERE codigo = ? AND rol = ? AND usado = ?",
            (self._norm(codigo), rol, False)) is not None

    def consumir(self, codigo: str, rol: str, correo: str) -> bool:
        """Valida y gasta el código en UNA sola sentencia: dos registros a la vez no pueden usarlo."""
        gastado = self.db.ejecutar(
            "UPDATE codigos_invitacion SET usado = ?, usado_por = ?, usado_en = ? "
            "WHERE codigo = ? AND rol = ? AND usado = ?",
            (True, correo.strip().lower(), ahora(), self._norm(codigo), rol, False)) == 1
        if gastado:
            self._exportar_json()
        return gastado