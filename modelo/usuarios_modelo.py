"""Modelo de usuarios con roles, almacenado en usuarios.json."""
import hashlib
import hmac
import secrets
from datetime import datetime

from modelo.gestor_modelo import BLOQUEO as CERROJO, GestorModelo

ROLES = ("admin", "autoridad", "propietario", "vecino")
ITERACIONES = 200_000

ADMIN_NOMBRE = "Admin Supremo"
ADMIN_CORREO = "admin@divineinspiratio.com"
ADMIN_PASSWORD = "Admin2026!"


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class UsuarioExistente(Exception):
    """Ya hay un usuario con ese correo."""


class UsuariosModel:
    def __init__(self):
        self._gestor = GestorModelo("usuarios.json")
        self._bares = GestorModelo("bares.json")
        self._codigos = GestorModelo("codigos.json")
        self._mensajes = GestorModelo("mensajes.json")
        self._reservas = GestorModelo("reservas.json")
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

    def _leer(self) -> list:
        return list(self._gestor.leer() or [])

    def _asegurar_admin(self):
        with CERROJO:
            usuarios = self._leer()
            if not any(u.get("rol") == "admin" for u in usuarios):
                if any(u["correo"] == ADMIN_CORREO for u in usuarios):
                    return
                usuarios.append(self._nuevo(ADMIN_NOMBRE, ADMIN_CORREO, ADMIN_PASSWORD, "admin"))
                self._gestor.guardar(usuarios)

    # ---------- lectura ----------
    def listar(self) -> list:
        return sorted(self._leer(), key=lambda u: (u["creado"], u["nombre"]))

    def contar(self) -> int:
        return len(self._leer())

    def listar_pagina(self, pagina: int, tamano: int):
        """Paginación: devuelve (filas, total, pagina_real)."""
        todos = self.listar()
        total = len(todos)
        paginas = max(1, -(-total // tamano))
        pagina = min(max(1, pagina), paginas)
        return todos[(pagina - 1) * tamano: pagina * tamano], total, pagina

    def obtener(self, uid: str):
        return next((u for u in self._leer() if u["id"] == uid), None)

    def buscar_por_correo(self, correo: str):
        correo = self._normalizar(correo)
        return next((u for u in self._leer() if u["correo"] == correo), None)

    def directorio(self, excluir_id: str) -> list:
        """Contactos para mensajería: sin correo ni datos de acceso."""
        locales = {
            b["propietario_id"]: b["nombre"]
            for b in (self._bares.leer() or [])
            if b.get("estado") != "cerrado_permanente"
        }
        contactos = [
            {"id": u["id"], "nombre": u["nombre"], "rol": u["rol"], "local": locales.get(u["id"])}
            for u in self._leer() if u["id"] != excluir_id
        ]
        return sorted(contactos, key=lambda c: c["nombre"])

    # ---------- escritura ----------
    def registrar(self, nombre: str, correo: str, password: str, rol: str = "vecino") -> dict:
        if rol not in ROLES or rol == "admin":
            raise ValueError("Rol no permitido en el registro.")
        usuario = self._nuevo(nombre, correo, password, rol)
        with CERROJO:
            usuarios = self._leer()
            if any(u["correo"] == usuario["correo"] for u in usuarios):
                raise UsuarioExistente(usuario["correo"])
            usuarios.append(usuario)
            self._gestor.guardar(usuarios)
        return usuario

    def eliminar(self, uid: str):
        """Elimina el usuario, su código de invitación, su local, sus mensajes y sus reservas."""
        with CERROJO:
            usuarios = self._leer()
            usuario = next((u for u in usuarios if u["id"] == uid), None)
            if usuario is None:
                return None
            correo = self._normalizar(usuario["correo"])
            codigos = [
                c for c in (self._codigos.leer() or [])
                if str(c.get("usado_por") or "").lower() != correo
            ]
            self._codigos.guardar(codigos)
            bares_todos = self._bares.leer() or []
            ids_bares = {b["id"] for b in bares_todos if b.get("propietario_id") == uid}
            self._bares.guardar([b for b in bares_todos if b.get("propietario_id") != uid])
            self._mensajes.guardar([
                m for m in (self._mensajes.leer() or [])
                if uid not in (m.get("remitente_id"), m.get("destinatario_id"))
            ])
            self._reservas.guardar([
                r for r in (self._reservas.leer() or [])
                if r.get("usuario_id") != uid and r.get("bar_id") not in ids_bares
            ])
            self._gestor.guardar([u for u in usuarios if u["id"] != uid])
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