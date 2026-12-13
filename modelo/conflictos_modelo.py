"""Modelo de reportes de conflictos (tabla conflictos) en PostgreSQL."""
from modelo.database_modelo import BaseDatos, ahora, obtener_bd


class ConflictosModelo:
    def __init__(self, bd: BaseDatos | None = None):
        self.db = bd or obtener_bd()

    def crear(self, bar_id: str, usuario_id: str, relato: str) -> dict:
        texto = (relato or "").strip()
        if len(texto) < 5:
            raise ValueError("Describe brevemente lo sucedido (mínimo 5 caracteres).")
        ts = ahora()
        self.db.ejecutar(
            "INSERT INTO conflictos (bar_id, usuario_id, relato, estado, creado) "
            "VALUES (?, ?, ?, 'pendiente', ?)",
            (bar_id, usuario_id, texto[:1000], ts),
        )
        return self.db.uno(
            "SELECT * FROM conflictos WHERE bar_id = ? AND usuario_id = ? ORDER BY id DESC LIMIT 1",
            (bar_id, usuario_id),
        )

    def listar_pendientes(self, bar_id: str | None = None) -> list[dict]:
        sql = (
            "SELECT c.id, c.bar_id, c.usuario_id, c.relato, c.estado, c.creado, "
            "       b.nombre AS bar_nombre, b.numero AS bar_numero, u.nombre AS usuario_nombre "
            "FROM conflictos c "
            "JOIN bares b ON b.id = c.bar_id "
            "JOIN usuarios u ON u.id = c.usuario_id "
            "WHERE c.estado = 'pendiente'"
        )
        params = []
        if bar_id:
            sql += " AND c.bar_id = ?"
            params.append(bar_id)
        sql += " ORDER BY c.id DESC LIMIT 50"
        return self.db.consultar(sql, params)

    def listar_todos(self, limite: int = 50) -> list[dict]:
        return self.db.consultar(
            "SELECT c.id, c.bar_id, c.usuario_id, c.relato, c.estado, c.creado, "
            "       b.nombre AS bar_nombre, b.numero AS bar_numero, u.nombre AS usuario_nombre "
            "FROM conflictos c "
            "JOIN bares b ON b.id = c.bar_id "
            "JOIN usuarios u ON u.id = c.usuario_id "
            "ORDER BY c.id DESC LIMIT ?",
            (limite,),
        )

    def marcar_atendido(self, conflicto_id: int) -> bool:
        return self.db.ejecutar(
            "UPDATE conflictos SET estado = 'atendido' WHERE id = ? AND estado = 'pendiente'",
            (conflicto_id,),
        ) == 1