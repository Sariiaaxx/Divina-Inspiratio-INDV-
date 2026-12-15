"""Modelo de reservas de aforo (tabla reservas) en PostgreSQL.

Ciclo de vida de una reserva:
    PENDIENTE -> ACTIVA (aceptada por el propietario) -> FINALIZADA (libera el aforo)
    PENDIENTE -> NULA (rechazada por el propietario)
    PENDIENTE / ACTIVA -> CANCELADA (cancelada por el vecino)
    PENDIENTE / ACTIVA -> CANCELADA_PROTOCOLO (incendio / inundación)

Solo las reservas ACTIVA suman al aforo.
"""
import secrets

from modelo.database_modelo import BaseDatos, ahora, obtener_bd

PENDIENTE = "pendiente"
ACTIVA = "activa"
NULA = "nula"
FINALIZADA = "finalizada"
CANCELADA = "cancelada"
CANCELADA_PROTOCOLO = "cancelada_protocolo"
COMPLETADA = "completada"

# Estados "vivos": todavía no han terminado ni se han cancelado
ESTADOS_VIVOS = (PENDIENTE, ACTIVA)


class ReservasModelo:
    def __init__(self, bd: BaseDatos | None = None):
        self.db = bd or obtener_bd()

    # ---------- aforo ----------
    def plazas_reservadas(self, bar_id: str) -> int:
        """Plazas de reservas ACEPTADAS (son las que suman al aforo)."""
        fila = self.db.uno(
            "SELECT COALESCE(SUM(personas), 0) AS total FROM reservas WHERE bar_id = ? AND estado = ?",
            (bar_id, ACTIVA),
        )
        return int(fila["total"]) if fila else 0

    def plazas_pendientes(self, bar_id: str) -> int:
        """Plazas de solicitudes todavía pendientes de aprobar."""
        fila = self.db.uno(
            "SELECT COALESCE(SUM(personas), 0) AS total FROM reservas WHERE bar_id = ? AND estado = ?",
            (bar_id, PENDIENTE),
        )
        return int(fila["total"]) if fila else 0

    def plazas_por_bar(self) -> dict[str, int]:
        filas = self.db.consultar(
            "SELECT bar_id, COALESCE(SUM(personas), 0) AS total FROM reservas "
            "WHERE estado = ? GROUP BY bar_id",
            (ACTIVA,),
        )
        return {f["bar_id"]: int(f["total"]) for f in filas}

    # ---------- consultas ----------
    def obtener(self, reserva_id: str) -> dict | None:
        return self.db.uno("SELECT * FROM reservas WHERE id = ?", (reserva_id,))

    def listar_por_usuario(self, usuario_id: str) -> list[dict]:
        return self.db.consultar(
            "SELECT r.*, b.nombre AS bar_nombre, b.numero AS bar_numero "
            "FROM reservas r "
            "JOIN bares b ON b.id = r.bar_id "
            "WHERE r.usuario_id = ? "
            "ORDER BY r.creado DESC LIMIT 50",
            (usuario_id,),
        )

    def listar_por_bar(self, bar_id: str) -> list[dict]:
        """Reservas pendientes y aceptadas de un local (pendientes primero)."""
        return self.db.consultar(
            "SELECT r.*, u.nombre AS usuario_nombre "
            "FROM reservas r "
            "JOIN usuarios u ON u.id = r.usuario_id "
            "WHERE r.bar_id = ? AND r.estado IN (?, ?) "
            "ORDER BY CASE WHEN r.estado = ? THEN 0 ELSE 1 END, r.creado ASC",
            (bar_id, PENDIENTE, ACTIVA, PENDIENTE),
        )

    # ---------- escritura ----------
    def crear(self, bar_id: str, usuario_id: str, personas: int, motivo: str, firma: str) -> dict:
        """Crea la reserva en estado PENDIENTE (el propietario debe aceptarla)."""
        motivo = (motivo or "").strip()
        firma = (firma or "").strip()
        if not motivo:
            raise ValueError("Debes indicar el motivo o nota breve de la reserva.")
        if not firma:
            raise ValueError("Debes introducir tu firma para confirmar la reserva.")
        if personas < 1:
            raise ValueError("La reserva debe ser para al menos 1 persona.")

        rid = secrets.token_hex(6)
        ts = ahora()
        self.db.ejecutar(
            "INSERT INTO reservas (id, bar_id, usuario_id, personas, motivo, firma, estado, creado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (rid, bar_id, usuario_id, personas, motivo[:140], firma[:80], PENDIENTE, ts),
        )
        return self.db.uno("SELECT * FROM reservas WHERE id = ?", (rid,))

    def cambiar_estado(self, reserva_id: str, nuevo_estado: str, estado_esperado: str,
                       motivo: str | None = None) -> bool:
        """Cambia el estado solo si la reserva sigue en `estado_esperado`.

        Es atómico (un único UPDATE ... WHERE estado = esperado), así que dos
        clics seguidos no pueden aceptar / finalizar la misma reserva dos veces.
        """
        if motivo is None:
            n = self.db.ejecutar(
                "UPDATE reservas SET estado = ? WHERE id = ? AND estado = ?",
                (nuevo_estado, reserva_id, estado_esperado),
            )
        else:
            n = self.db.ejecutar(
                "UPDATE reservas SET estado = ?, motivo_cancelacion = ? WHERE id = ? AND estado = ?",
                (nuevo_estado, motivo[:180], reserva_id, estado_esperado),
            )
        return n == 1

    def cancelar_usuario(self, reserva_id: str, usuario_id: str) -> bool:
        """El vecino cancela su reserva (pendiente o ya aceptada)."""
        return self.db.ejecutar(
            "UPDATE reservas SET estado = ?, motivo_cancelacion = 'Cancelada por el usuario' "
            "WHERE id = ? AND usuario_id = ? AND estado IN (?, ?)",
            (CANCELADA, reserva_id, usuario_id, PENDIENTE, ACTIVA),
        ) == 1

    def cancelar_por_bar(self, bar_id: str, motivo: str) -> int:
        return self.db.ejecutar(
            "UPDATE reservas SET estado = ?, motivo_cancelacion = ? "
            "WHERE bar_id = ? AND estado IN (?, ?)",
            (CANCELADA_PROTOCOLO, motivo[:180], bar_id, PENDIENTE, ACTIVA),
        )

    def cancelar_todas_protocolo(self, motivo: str) -> int:
        return self.db.ejecutar(
            "UPDATE reservas SET estado = ?, motivo_cancelacion = ? WHERE estado IN (?, ?)",
            (CANCELADA_PROTOCOLO, motivo[:180], PENDIENTE, ACTIVA),
        )