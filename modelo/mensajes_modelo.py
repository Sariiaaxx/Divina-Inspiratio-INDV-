"""Modelo de mensajería privada 1 a 1 con reglas de comunicación por rol (mensajes.json)."""
from datetime import datetime, timedelta

from modelo.gestor_modelo import BLOQUEO as CERROJO, GestorModelo

PARES_PROHIBIDOS = {
    frozenset(("vecino", "autoridad")),
    frozenset(("vecino", "admin")),
}


def ahora(desplazamiento_segundos: int = 0) -> str:
    return (datetime.now() + timedelta(seconds=desplazamiento_segundos)).strftime("%Y-%m-%d %H:%M:%S")


def comunicacion_permitida(rol_a: str | None, rol_b: str | None) -> bool:
    if not rol_a or not rol_b:
        return False
    return frozenset((rol_a, rol_b)) not in PARES_PROHIBIDOS


class MensajesModelo:
    def __init__(self):
        self._gestor = GestorModelo("mensajes.json")
        self._usuarios = GestorModelo("usuarios.json")

    def _leer(self) -> list:
        return list(self._gestor.leer() or [])

    def _usuario(self, uid: str):
        return next((u for u in (self._usuarios.leer() or []) if u["id"] == uid), None)

    def mensajes_ultimo_minuto(self, remitente_id: str) -> int:
        limite = ahora(-60)
        return sum(1 for m in self._leer()
                   if m["remitente_id"] == remitente_id and m["creado"] >= limite)

    def enviar(self, remitente_id: str, destinatario_id: str, contenido: str) -> dict:
        if remitente_id == destinatario_id:
            raise ValueError("No puedes enviarte mensajes a ti mismo.")
        texto = (contenido or "").strip()
        if not texto:
            raise ValueError("El mensaje no puede estar vacío.")
        if len(texto) > 1000:
            raise ValueError("El mensaje supera el máximo de 1000 caracteres.")

        u_rem = self._usuario(remitente_id)
        u_des = self._usuario(destinatario_id)
        if u_rem and u_des and not comunicacion_permitida(u_rem["rol"], u_des["rol"]):
            raise ValueError("La mensajería entre estos roles no está permitida.")

        with CERROJO:
            mensajes = self._leer()
            mensaje = {
                "id": max((m["id"] for m in mensajes), default=0) + 1,
                "remitente_id": remitente_id,
                "destinatario_id": destinatario_id,
                "contenido": texto,
                "estado": "enviado",
                "creado": ahora(),
                "entregado_en": None,
                "leido_en": None,
            }
            mensajes.append(mensaje)
            self._gestor.guardar(mensajes)
            return mensaje

    def entregar_pendientes(self, destinatario_id: str) -> list[dict]:
        with CERROJO:
            mensajes = self._leer()
            usuarios = {u["id"]: u for u in (self._usuarios.leer() or [])}
            pendientes = [m for m in mensajes
                          if m["destinatario_id"] == destinatario_id and m["estado"] == "enviado"]
            if not pendientes:
                return []
            ts = ahora()
            for m in pendientes:
                m["estado"] = "entregado"
                m["entregado_en"] = ts
            self._gestor.guardar(mensajes)
            return [
                {"id": m["id"], "remitente_id": m["remitente_id"],
                 "remitente": usuarios[m["remitente_id"]]["nombre"],
                 "remitente_rol": usuarios[m["remitente_id"]]["rol"],
                 "contenido": m["contenido"]}
                for m in sorted(pendientes, key=lambda m: m["id"])
                if m["remitente_id"] in usuarios
            ]

    def conversacion(self, usuario_id: str, otro_id: str, marcar_leidos: bool = True, limite: int = 80) -> list[dict]:
        with CERROJO:
            mensajes = self._leer()
            if marcar_leidos:
                ts, cambio = ahora(), False
                for m in mensajes:
                    if (m["remitente_id"] == otro_id and m["destinatario_id"] == usuario_id
                            and m["estado"] != "leido"):
                        m["estado"], m["leido_en"], cambio = "leido", ts, True
                if cambio:
                    self._gestor.guardar(mensajes)
            conv = [m for m in mensajes
                    if {m["remitente_id"], m["destinatario_id"]} == {usuario_id, otro_id}]
            return sorted(conv, key=lambda m: m["id"])[-limite:]

    def ultimos_mensajes(self, usuario_id: str) -> dict[str, dict]:
        ultimos: dict[str, dict] = {}
        for m in sorted(self._leer(), key=lambda m: m["id"]):
            if usuario_id not in (m["remitente_id"], m["destinatario_id"]):
                continue
            otro = m["destinatario_id"] if m["remitente_id"] == usuario_id else m["remitente_id"]
            ultimos[otro] = {
                "otro_id": otro, "id": m["id"], "remitente_id": m["remitente_id"],
                "destinatario_id": m["destinatario_id"], "contenido": m["contenido"],
                "estado": m["estado"], "creado": m["creado"],
            }
        return ultimos

    def no_leidos_total(self, usuario_id: str) -> int:
        return sum(1 for m in self._leer()
                   if m["destinatario_id"] == usuario_id and m["estado"] != "leido")

    def no_leidos_por_contacto(self, usuario_id: str) -> dict[str, int]:
        cuenta: dict[str, int] = {}
        for m in self._leer():
            if m["destinatario_id"] == usuario_id and m["estado"] != "leido":
                cuenta[m["remitente_id"]] = cuenta.get(m["remitente_id"], 0) + 1
        return cuenta