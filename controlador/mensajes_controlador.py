"""Controlador de mensajería privada 1 a 1 con filtrado estricto de contactos por rol."""
from modelo.database_modelo import ErrorAlmacenamiento
from modelo.mensajes_modelo import MensajesModelo, comunicacion_permitida
from modelo.usuarios_modelo import UsuariosModel
from controlador.cache_controlador import CacheMemoria

MAX_POR_MINUTO = 30


class MensajesControlador:
    def __init__(self, modelo: MensajesModelo, usuarios: UsuariosModel, sesion, cache: CacheMemoria = None):
        self.modelo = modelo
        self.usuarios = usuarios
        self._sesion = sesion
        self.cache = cache or CacheMemoria()

    @property
    def usuario(self):
        return self._sesion() or {}

    @property
    def uid(self):
        return self.usuario.get("id")

    @property
    def rol(self):
        return self.usuario.get("rol")

    def conversaciones(self, filtro: str = "") -> list[dict]:
        if not self.uid:
            return []
        try:
            todos = self.cache.obtener(
                f"usuarios:directorio:{self.uid}", 5.0, lambda: self.usuarios.directorio(self.uid)
            )
            no_leidos = self.modelo.no_leidos_por_contacto(self.uid)
            ultimos = self.modelo.ultimos_mensajes(self.uid)
        except ErrorAlmacenamiento:
            return []

        q = (filtro or "").strip().lower()
        permitidos = []
        for u in todos:
            if not comunicacion_permitida(self.rol, u.get("rol")):
                continue
            nombre = u.get("nombre", "")
            local = u.get("local") or ""
            if q and q not in nombre.lower() and q not in local.lower():
                continue

            ult = ultimos.get(u["id"])
            ultimo_id = ult["id"] if ult else None
            ultimo_remitente_id = ult["remitente_id"] if ult else None
            ultimo_propio = (ult["remitente_id"] == self.uid) if ult else False
            ultimo_estado = ult["estado"] if ult else ""
            texto_ult = ult["contenido"] if ult else ""
            momento_ult = ult["creado"] if ult else ""
            hora_ult = momento_ult[11:16] if len(momento_ult) >= 16 else ""

            permitidos.append(
                {
                    "id": u["id"],
                    "usuario_id": u["id"],
                    "nombre": nombre,
                    "rol": u.get("rol"),
                    "local": u.get("local"),
                    "no_leidos": no_leidos.get(u["id"], 0),
                    "ultimo_id": ultimo_id,
                    "ultimo_remitente_id": ultimo_remitente_id,
                    "ultimo_propio": ultimo_propio,
                    "ultimo_estado": ultimo_estado,
                    "ultimo": texto_ult,
                    "ultimo_texto": texto_ult,
                    "ultimo_mensaje": texto_ult,
                    "hora": hora_ult,
                    "momento": momento_ult,
                    "ultimo_creado": momento_ult,
                }
            )

        con_chat = sorted(
            [p for p in permitidos if p["momento"]],
            key=lambda p: p["momento"],
            reverse=True,
        )
        sin_chat = sorted(
            [p for p in permitidos if not p["momento"]],
            key=lambda p: p["nombre"].lower(),
        )
        return con_chat + sin_chat

    contactos = conversaciones

    def enviar(self, destinatario_id: str, contenido: str):
        if not self.uid:
            return False, "Debes iniciar sesión."
        if not destinatario_id:
            return False, "Selecciona un contacto primero."

        dest = next((u for u in self.conversaciones() if u["id"] == destinatario_id), None)
        if not dest:
            return False, "No tienes permiso para enviar mensajes a este usuario."

        try:
            if self.modelo.mensajes_ultimo_minuto(self.uid) >= MAX_POR_MINUTO:
                return False, "Has enviado demasiados mensajes en el último minuto. Espera unos segundos."
            self.modelo.enviar(self.uid, destinatario_id, contenido)
        except (ValueError, ErrorAlmacenamiento) as e:
            return False, str(e)
        return True, "Mensaje enviado."

    def recibir_nuevos(self) -> list[dict]:
        if not self.uid:
            return []
        try:
            pendientes = self.modelo.entregar_pendientes(self.uid)
        except ErrorAlmacenamiento:
            return []
        return [
            {"id": p["id"], "de_id": p["remitente_id"], "de": p["remitente"], "texto": p["contenido"]}
            for p in pendientes
            if comunicacion_permitida(self.rol, p.get("remitente_rol"))
        ]

    def historial(self, otro_id: str, marcar_leidos: bool = True) -> list[dict]:
        if not self.uid or not otro_id:
            return []
        try:
            filas = self.modelo.conversacion(self.uid, otro_id, marcar_leidos=marcar_leidos)
        except ErrorAlmacenamiento:
            return []
        return [
            {
                "id": f["id"],
                "propio": f["remitente_id"] == self.uid,
                "remitente_id": f["remitente_id"],
                "destinatario_id": f["destinatario_id"],
                "texto": f["contenido"],
                "contenido": f["contenido"],
                "estado": f["estado"],
                "hora": f["creado"][11:16],
                "creado": f["creado"],
            }
            for f in filas
        ]

    conversacion = historial
    mensajes_con = historial
    obtener_mensajes = historial

    def no_leidos(self) -> int:
        if not self.uid:
            return 0
        try:
            return self.modelo.no_leidos_total(self.uid)
        except ErrorAlmacenamiento:
            return 0