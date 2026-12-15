"""Controlador de reservas de aforo con aprobación, finalización y protocolos."""
from modelo.bares_modelo import BaresModelo, ABIERTO
from modelo.database_modelo import ErrorAlmacenamiento
from modelo.reservas_modelo import ReservasModelo, PENDIENTE, ACTIVA, NULA, FINALIZADA
from modelo.sensores_modelo import SensoresModelo
from controlador.cache_controlador import CacheMemoria


class ReservasControlador:
    def __init__(self, reservas: ReservasModelo, bares: BaresModelo,
                 sensores: SensoresModelo, sesion, cache: CacheMemoria = None):
        self.reservas = reservas
        self.bares = bares
        self.sensores = sensores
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

    # ---------- helpers ----------
    def _cargar_para_gestion(self, reserva_id: str):
        """Devuelve (reserva, bar, error). Valida existencia y permisos del propietario."""
        reserva = self.reservas.obtener(reserva_id)
        if not reserva:
            return None, None, "No se encontró la reserva."
        bar = self.bares.obtener(reserva["bar_id"])
        if not bar:
            return reserva, None, "Local no encontrado."
        if self.rol == "propietario" and bar.get("propietario_id") != self.uid:
            return reserva, bar, "No tienes permiso sobre este local."
        return reserva, bar, None

    def _aforo_sensor(self, bar: dict) -> int:
        reg = self.sensores.registros().get(bar["id"])
        if not reg:
            return 0
        return min(reg.get("aforo", {}).get("actual", 0), bar["capacidad"])

    # ---------- consultas ----------
    def mis_reservas(self) -> list[dict]:
        if not self.uid:
            return []
        try:
            return self.reservas.listar_por_usuario(self.uid)
        except ErrorAlmacenamiento:
            return []

    def reservas_de_bar(self, bar_id: str) -> list[dict]:
        """Reservas pendientes y aceptadas ('activa') de un local."""
        try:
            return self.reservas.listar_por_bar(bar_id)
        except ErrorAlmacenamiento:
            return []

    def pendientes_de_bar(self, bar_id: str) -> int:
        return sum(1 for r in self.reservas_de_bar(bar_id) if r.get("estado") == PENDIENTE)

    # ---------- acciones vecino ----------
    def reservar(self, bar_id: str, personas_txt: str, motivo: str, firma: str):
        if not self.uid:
            return False, "Debes iniciar sesión para reservar."
        try:
            personas = int(str(personas_txt).strip())
        except ValueError:
            return False, "Introduce un número válido de personas."
        if personas < 1:
            return False, "La reserva debe ser para al menos 1 persona."

        try:
            with self.reservas.db.transaccion():
                bar = self.bares.obtener(bar_id)
                if not bar or bar["estado"] != ABIERTO:
                    return False, "No se puede reservar: el establecimiento está cerrado o bajo protocolo."

                regs = self.sensores.registros()
                reg = regs.get(bar_id, {})
                alertas = set(reg.get("alertas", {}).keys())
                if alertas & {"fuego", "inundacion", "fuga"}:
                    return False, "No se puede reservar: hay un protocolo de emergencia activo en este local."

                for otro_reg in regs.values():
                    if {"inundacion", "fuga"} & set(otro_reg.get("alertas", {}).keys()):
                        return False, "Reservas bloqueadas: protocolo de inundación activo en los Bajos."

                aforo_actual = self._aforo_sensor(bar)
                ya_aceptadas = self.reservas.plazas_reservadas(bar_id)
                ya_pendientes = self.reservas.plazas_pendientes(bar_id)

                if aforo_actual + ya_aceptadas >= bar["capacidad"]:
                    return False, "El local está LLENO actualmente."

                disponibles = bar["capacidad"] - (aforo_actual + ya_aceptadas + ya_pendientes)
                if personas > disponibles:
                    return False, (
                        f"Aforo insuficiente: quedan {max(0, disponibles)} plazas libres "
                        f"({aforo_actual + ya_aceptadas} ocupadas + {ya_pendientes} pendientes de {bar['capacidad']})."
                    )

                # Nace en estado PENDIENTE (lo decide el modelo)
                self.reservas.crear(bar_id, self.uid, personas, motivo, firma)
        except (ValueError, ErrorAlmacenamiento) as e:
            return False, str(e)

        self.cache.invalidar("reservas:")
        return True, f"Solicitud de reserva enviada para {personas} persona(s) en «{bar['nombre']}»."

    def cancelar_reserva(self, reserva_id: str):
        if not self.uid:
            return False, "Sesión no válida."
        try:
            ok = self.reservas.cancelar_usuario(reserva_id, self.uid)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        if not ok:
            return False, "No se pudo cancelar la reserva."
        self.cache.invalidar("reservas:")
        return True, "Reserva cancelada."

    # ---------- acciones propietario ----------
    def aceptar_reserva(self, reserva_id: str):
        if self.rol not in ("propietario", "admin"):
            return False, "Solo el propietario puede aceptar reservas."
        try:
            with self.reservas.db.transaccion():
                reserva, bar, error = self._cargar_para_gestion(reserva_id)
                if error:
                    return False, error
                if bar["estado"] != ABIERTO:
                    return False, "No puedes aceptar reservas mientras el local está cerrado."

                personas = int(reserva.get("personas", 0))
                aforo_sensor = self._aforo_sensor(bar)
                ya_aceptadas = self.reservas.plazas_reservadas(bar["id"])

                if aforo_sensor + ya_aceptadas + personas > bar["capacidad"]:
                    libres = max(0, bar["capacidad"] - (aforo_sensor + ya_aceptadas))
                    return False, f"Aforo insuficiente para aceptar ({personas} pers. solicitadas, {libres} libres)."

                if not self.reservas.cambiar_estado(reserva_id, ACTIVA, PENDIENTE):
                    return False, "La reserva ya no está pendiente."
        except ErrorAlmacenamiento as e:
            return False, str(e)

        self.cache.invalidar("reservas:")
        return True, f"Reserva aceptada (+{personas} personas añadidas al aforo)."

    def rechazar_reserva(self, reserva_id: str):
        if self.rol not in ("propietario", "admin"):
            return False, "Solo el propietario puede rechazar reservas."
        try:
            _, _, error = self._cargar_para_gestion(reserva_id)
            if error:
                return False, error
            ok = self.reservas.cambiar_estado(
                reserva_id, NULA, PENDIENTE, motivo="Rechazada por el propietario"
            )
            if not ok:
                return False, "La reserva ya no está pendiente."
        except ErrorAlmacenamiento as e:
            return False, str(e)

        self.cache.invalidar("reservas:")
        return True, "Reserva rechazada. Al cliente le aparecerá como nula."

    def finalizar_reserva(self, reserva_id: str):
        """Da por acabada una reserva aceptada y libera sus plazas del aforo."""
        if self.rol not in ("propietario", "admin"):
            return False, "Solo el propietario puede finalizar reservas."
        try:
            reserva, _, error = self._cargar_para_gestion(reserva_id)
            if error:
                return False, error
            personas = int(reserva.get("personas", 0))
            ok = self.reservas.cambiar_estado(
                reserva_id, FINALIZADA, ACTIVA, motivo="Finalizada · espacio restaurado"
            )
            if not ok:
                return False, "Solo se pueden finalizar reservas que estén aceptadas."
        except ErrorAlmacenamiento as e:
            return False, str(e)

        self.cache.invalidar("reservas:")
        return True, f"Reserva finalizada ({personas} plaza(s) liberadas y espacio restaurado)."