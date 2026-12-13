"""Modelo de usuarios (tabla usuarios) con roles en PostgreSQL."""
import hashlib
import hmac
import secrets

from modelo.database_modelo import BaseDatos, ErrorIntegridad, obtener_bd, ahora

ROLES = ("admin", "autoridad", "propietario", "vecino")
ITERACIONES = 200_000

ADMIN_NOMBRE = "Admin Supremo"
ADMIN_CORREO = "admin@divineinspiratio.com"
ADMIN_PASSWORD = "Admin2026!"


class UsuarioExistente(Exception):
    """Ya hay un usuario con ese correo."""


class UsuariosModel:
    def __init__(self, bd: BaseDatos = None):
        self.db = bd or obtener_bd()
        self._asegurar_admin()

    # ---------- utilidades ----------
    @staticmethod
    def _hash(password: str, salt: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), ITERACIONES
        ).hex()

    @staticmethod
    def _normalizar(correo: str) -> str:
        return correo.strip().lower()

    def _nuevo(self, nombre, correo, password, rol) -> dict:
        salt = secrets.token_hex(16)
        return {
            "id": secrets.token_hex(8),
            "nombre": nombre.strip(),
            "correo": self._normalizar(correo),
            "salt": salt,
            "password_hash": self._hash(password, salt),
            "rol": rol,
            "creado": ahora(),
        }

    def _insertar(self, u: dict):
        self.db.ejecutar(
            "INSERT INTO usuarios (id, nombre, correo, salt, password_hash, rol, creado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (u["id"], u["nombre"], u["correo"], u["salt"], u["password_hash"], u["rol"], u["creado"]),
        )

    def _asegurar_admin(self):
        if self.db.uno("SELECT COUNT(*) AS n FROM usuarios WHERE rol = ?", ("admin",))["n"] == 0:
            try:
                self._insertar(self._nuevo(ADMIN_NOMBRE, ADMIN_CORREO, ADMIN_PASSWORD, "admin"))
            except ErrorIntegridad:
                pass

    # ---------- lectura ----------
    def listar(self) -> list:
        return self.db.consultar("SELECT * FROM usuarios ORDER BY creado, nombre")

    def contar(self) -> int:
        return self.db.uno("SELECT COUNT(*) AS n FROM usuarios")["n"]

    def listar_pagina(self, pagina: int, tamano: int):
        """Paginación: devuelve (filas, total, pagina_real)."""
        total = self.contar()
        paginas = max(1, -(-total // tamano))
        pagina = min(max(1, pagina), paginas)
        filas = self.db.consultar(
            "SELECT * FROM usuarios ORDER BY creado, nombre LIMIT ? OFFSET ?",
            (tamano, (pagina - 1) * tamano),
        )
        return filas, total, pagina

    def obtener(self, uid: str):
        return self.db.uno("SELECT * FROM usuarios WHERE id = ?", (uid,))

    def buscar_por_correo(self, correo: str):
        return self.db.uno("SELECT * FROM usuarios WHERE correo = ?", (self._normalizar(correo),))

    def directorio(self, excluir_id: str) -> list:
        """Contactos para mensajería: sin correo ni datos de acceso."""
        return self.db.consultar(
            "SELECT u.id, u.nombre, u.rol, b.nombre AS local FROM usuarios u "
            "LEFT JOIN bares b ON b.propietario_id = u.id AND b.estado <> 'cerrado_permanente' "
            "WHERE u.id <> ? ORDER BY u.nombre",
            (excluir_id,),
        )

    # ---------- escritura ----------
    def registrar(self, nombre: str, correo: str, password: str, rol: str = "vecino") -> dict:
        if rol not in ROLES or rol == "admin":
            raise ValueError("Rol no permitido en el registro.")
        usuario = self._nuevo(nombre, correo, password, rol)
        try:
            self._insertar(usuario)
        except ErrorIntegridad:
            raise UsuarioExistente(usuario["correo"])
        return usuario

    def eliminar(self, uid: str):
        """Elimina el usuario, el código de invitación usado por él y (en cascada) su local y mensajes."""
        with self.db.transaccion():
            usuario = self.obtener(uid)
            if usuario is None:
                return None
            correo = self._normalizar(usuario["correo"])
            self.db.ejecutar("DELETE FROM codigos_invitacion WHERE LOWER(usado_por) = ?", (correo,))
            self.db.ejecutar("DELETE FROM usuarios WHERE id = ?", (uid,))
        return usuario

    def validar_credenciales(self, correo: str, password: str):
        usuario = self.buscar_por_correo(correo)
        if not usuario:
            self._hash(password, secrets.token_hex(16))
            return None
        try:
            calculado = self._hash(password, usuario["salt"])
        except ValueError:
            return None
        return usuario if hmac.compare_digest(usuario["password_hash"], calculado) else None