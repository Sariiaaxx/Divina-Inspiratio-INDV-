"""Modelo de mensajería privada 1 a 1 con reglas de comunicación por rol."""
from modelo.database_modelo import BaseDatos, ahora, obtener_bd

PARES_PROHIBIDOS = {
    frozenset(("vecino", "autoridad")),
    frozenset(("vecino", "admin")),
}


def comunicacion_permitida(rol_a: str | None, rol_b: str | None) -> bool:
    if not rol_a or not rol_b:
        return False
    return frozenset((rol_a, rol_b)) not in PARES_PROHIBIDOS


class MensajesModelo:
    def __init__(self, bd: BaseDatos | None = None):
        self.db = bd or obtener_bd()

    def mensajes_ultimo_minuto(self, remitente_id: str) -> int:
        limite = ahora(-60)
        fila = self.db.uno(
            "SELECT COUNT(*) AS n FROM mensajes WHERE remitente_id = ? AND creado >= ?",
            (remitente_id, limite),
        )
        return int(fila["n"]) if fila else 0

    def enviar(self, remitente_id: str, destinatario_id: str, contenido: str) -> dict:
        if remitente_id == destinatario_id:
            raise ValueError("No puedes enviarte mensajes a ti mismo.")
        texto = (contenido or "").strip()
        if not texto:
            raise ValueError("El mensaje no puede estar vacío.")
        if len(texto) > 1000:
            raise ValueError("El mensaje supera el máximo de 1000 caracteres.")

        u_rem = self.db.uno("SELECT rol FROM usuarios WHERE id = ?", (remitente_id,))
        u_des = self.db.uno("SELECT rol FROM usuarios WHERE id = ?", (destinatario_id,))
        if u_rem and u_des and not comunicacion_permitida(u_rem["rol"], u_des["rol"]):
            raise ValueError("La mensajería entre estos roles no está permitida.")

        ts = ahora()
        self.db.ejecutar(
            "INSERT INTO mensajes (remitente_id, destinatario_id, contenido, estado, creado) "
            "VALUES (?, ?, ?, 'enviado', ?)",
            (remitente_id, destinatario_id, texto, ts),
        )
        return self.db.uno(
            "SELECT * FROM mensajes WHERE remitente_id = ? AND destinatario_id = ? ORDER BY id DESC LIMIT 1",
            (remitente_id, destinatario_id),
        )

    def entregar_pendientes(self, destinatario_id: str) -> list[dict]:
        with self.db.transaccion():
            pendientes = self.db.consultar(
                "SELECT m.id, m.remitente_id, u.nombre AS remitente, u.rol AS remitente_rol, m.contenido "
                "FROM mensajes m "
                "JOIN usuarios u ON u.id = m.remitente_id "
                "WHERE m.destinatario_id = ? AND m.estado = 'enviado' "
                "ORDER BY m.id ASC",
                (destinatario_id,),
            )
            if pendientes:
                ts = ahora()
                ids = [p["id"] for p in pendientes]
                marcadores = ", ".join(["?"] * len(ids))
                self.db.ejecutar(
                    f"UPDATE mensajes SET estado = 'entregado', entregado_en = ? "
                    f"WHERE id IN ({marcadores})",
                    [ts] + ids,
                )
            return pendientes

    def conversacion(self, usuario_id: str, otro_id: str, marcar_leidos: bool = True, limite: int = 80) -> list[dict]:
        if marcar_leidos:
            self.db.ejecutar(
                "UPDATE mensajes SET estado = 'leido', leido_en = ? "
                "WHERE remitente_id = ? AND destinatario_id = ? AND estado <> 'leido'",
                (ahora(), otro_id, usuario_id),
            )
        filas = self.db.consultar(
            "SELECT id, remitente_id, destinatario_id, contenido, estado, creado, entregado_en, leido_en "
            "FROM mensajes "
            "WHERE (remitente_id = ? AND destinatario_id = ?) "
            "   OR (remitente_id = ? AND destinatario_id = ?) "
            "ORDER BY id DESC LIMIT ?",
            (usuario_id, otro_id, otro_id, usuario_id, limite),
        )
        return list(reversed(filas))

    def ultimos_mensajes(self, usuario_id: str) -> dict[str, dict]:
        filas = self.db.consultar(
            "SELECT DISTINCT ON (otro_id) otro_id, id, remitente_id, destinatario_id, contenido, estado, creado "
            "FROM ("
            "    SELECT "
            "        CASE WHEN remitente_id = ? THEN destinatario_id ELSE remitente_id END AS otro_id, "
            "        id, remitente_id, destinatario_id, contenido, estado, creado "
            "    FROM mensajes "
            "    WHERE remitente_id = ? OR destinatario_id = ?"
            ") sub "
            "ORDER BY otro_id, id DESC",
            (usuario_id, usuario_id, usuario_id),
        )
        return {f["otro_id"]: f for f in filas}

    def no_leidos_total(self, usuario_id: str) -> int:
        fila = self.db.uno(
            "SELECT COUNT(*) AS n FROM mensajes WHERE destinatario_id = ? AND estado <> 'leido'",
            (usuario_id,),
        )
        return int(fila["n"]) if fila else 0

    def no_leidos_por_contacto(self, usuario_id: str) -> dict[str, int]:
        filas = self.db.consultar(
            "SELECT remitente_id, COUNT(*) AS n FROM mensajes "
            "WHERE destinatario_id = ? AND estado <> 'leido' "
            "GROUP BY remitente_id",
            (usuario_id,),
        )
        return {f["remitente_id"]: int(f["n"]) for f in filas}