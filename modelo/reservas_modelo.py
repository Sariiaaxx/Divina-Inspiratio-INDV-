"""Modelo de reservas de aforo, almacenado en reservas.json.

Ciclo de vida de una reserva:
    PENDIENTE -> ACTIVA (aceptada por el propietario) -> FINALIZADA (libera el aforo)
    PENDIENTE -> NULA (rechazada por el propietario)
    PENDIENTE / ACTIVA -> CANCELADA (cancelada por el vecino)
    PENDIENTE / ACTIVA -> CANCELADA_PROTOCOLO (incendio / inundación)

Solo las reservas ACTIVA suman al aforo.
"""
import secrets
from datetime import datetime

from modelo.gestor_modelo import BLOQUEO as CERROJO, GestorModelo

PENDIENTE = "pendiente"
ACTIVA = "activa"
NULA = "nula"
FINALIZADA = "finalizada"
CANCELADA = "cancelada"
CANCELADA_PROTOCOLO = "cancelada_protocolo"
COMPLETADA = "completada"

# Estados "vivos": todavía no han terminado ni se han cancelado
ESTADOS_VIVOS = (PENDIENTE, ACTIVA)


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ReservasModelo:
    def __init__(self):
        self._gestor = GestorModelo("reservas.json")
        self._bares = GestorModelo("bares.json")
        self._usuarios = GestorModelo("usuarios.json")

    def _leer(self) -> list:
        return list(self._gestor.leer() or [])

    # ---------- aforo ----------
    def _plazas(self, bar_id: str, estado: str) -> int:
        return sum(int(r["personas"]) for r in self._leer()
                   if r["bar_id"] == bar_id and r["estado"] == estado)

    def plazas_reservadas(self, bar_id: str) -> int:
        """Plazas de reservas ACEPTADAS (son las que suman al aforo)."""
        return self._plazas(bar_id, ACTIVA)

    def plazas_pendientes(self, bar_id: str) -> int:
        """Plazas de solicitudes todavía pendientes de aprobar."""
        return self._plazas(bar_id, PENDIENTE)

    def plazas_por_bar(self) -> dict[str, int]:
        total: dict[str, int] = {}
        for r in self._leer():
            if r["estado"] == ACTIVA:
                total[r["bar_id"]] = total.get(r["bar_id"], 0) + int(r["personas"])
        return total

    # ---------- consultas ----------
    def obtener(self, reserva_id: str) -> dict | None:
        return next((r for r in self._leer() if r["id"] == reserva_id), None)

    def listar_por_usuario(self, usuario_id: str) -> list[dict]:
        bares = {b["id"]: b for b in (self._bares.leer() or [])}
        filas = [r for r in self._leer() if r["usuario_id"] == usuario_id and r["bar_id"] in bares]
        filas.sort(key=lambda r: r["creado"], reverse=True)
        return [
            {**r, "bar_nombre": bares[r["bar_id"]]["nombre"], "bar_numero": bares[r["bar_id"]]["numero"]}
            for r in filas[:50]
        ]

    def listar_por_bar(self, bar_id: str) -> list[dict]:
        """Reservas pendientes y aceptadas de un local (pendientes primero)."""
        usuarios = {u["id"]: u for u in (self._usuarios.leer() or [])}
        filas = [r for r in self._leer()
                 if r["bar_id"] == bar_id and r["estado"] in ESTADOS_VIVOS and r["usuario_id"] in usuarios]
        filas.sort(key=lambda r: (0 if r["estado"] == PENDIENTE else 1, r["creado"]))
        return [{**r, "usuario_nombre": usuarios[r["usuario_id"]]["nombre"]} for r in filas]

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

        reserva = {
            "id": secrets.token_hex(6), "bar_id": bar_id, "usuario_id": usuario_id,
            "personas": personas, "motivo": motivo[:140], "firma": firma[:80],
            "estado": PENDIENTE, "creado": ahora(), "motivo_cancelacion": None,
        }
        with CERROJO:
            reservas = self._leer()
            reservas.append(reserva)
            self._gestor.guardar(reservas)
        return reserva

    def _cambiar(self, condicion, cambios: dict) -> int:
        """Aplica `cambios` a todas las reservas que cumplan `condicion`, de forma atómica."""
        with CERROJO:
            reservas = self._leer()
            n = 0
            for r in reservas:
                if condicion(r):
                    r.update(cambios)
                    n += 1
            if n:
                self._gestor.guardar(reservas)
            return n

    def cambiar_estado(self, reserva_id: str, nuevo_estado: str, estado_esperado: str,
                       motivo: str | None = None) -> bool:
        """Cambia el estado solo si la reserva sigue en `estado_esperado`.

        Es atómico (todo ocurre bajo el bloqueo), así que dos clics seguidos
        no pueden aceptar / finalizar la misma reserva dos veces.
        """
        cambios = {"estado": nuevo_estado}
        if motivo is not None:
            cambios["motivo_cancelacion"] = motivo[:180]
        return self._cambiar(
            lambda r: r["id"] == reserva_id and r["estado"] == estado_esperado, cambios) == 1

    def cancelar_usuario(self, reserva_id: str, usuario_id: str) -> bool:
        """El vecino cancela su reserva (pendiente o ya aceptada)."""
        return self._cambiar(
            lambda r: r["id"] == reserva_id and r["usuario_id"] == usuario_id
            and r["estado"] in ESTADOS_VIVOS,
            {"estado": CANCELADA, "motivo_cancelacion": "Cancelada por el usuario"}) == 1

    def cancelar_por_bar(self, bar_id: str, motivo: str) -> int:
        return self._cambiar(
            lambda r: r["bar_id"] == bar_id and r["estado"] in ESTADOS_VIVOS,
            {"estado": CANCELADA_PROTOCOLO, "motivo_cancelacion": motivo[:180]})

    def cancelar_todas_protocolo(self, motivo: str) -> int:
        return self._cambiar(
            lambda r: r["estado"] in ESTADOS_VIVOS,
            {"estado": CANCELADA_PROTOCOLO, "motivo_cancelacion": motivo[:180]})