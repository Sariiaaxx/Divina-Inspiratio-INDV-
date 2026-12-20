"""Modelo de sensores en JSON.

sensores.json: lista con un registro por local (estado en vivo, alertas activas e historial de lecturas).
eventos_simulador.json: cola de eventos pendientes del simulador.
"""
import threading
from datetime import datetime

from modelo.gestor_modelo import GestorModelo

CERROJO = threading.RLock()
MAX_HISTORIAL = 1000  # lecturas máximas guardadas por local


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class SensoresModelo:
    def __init__(self):
        self._sensores = GestorModelo("sensores.json")
        self._eventos = GestorModelo("eventos_simulador.json")

    def _leer(self) -> list:
        datos = self._sensores.leer()
        return list(datos) if isinstance(datos, list) else []

    def version(self) -> str | None:
        valores = [r["timestamp"] for r in self._leer() if r.get("timestamp")]
        return max(valores) if valores else None

    def registros(self) -> dict[str, dict]:
        return {
            r["bar_id"]: {k: v for k, v in r.items() if k != "historial"}
            for r in self._leer() if "bar_id" in r
        }

    def guardar_tick(self, registros: list[dict], lecturas: list[tuple]):
        if not registros:
            return
        with CERROJO:
            actuales = {r["bar_id"]: r for r in self._leer() if "bar_id" in r}

            por_bar: dict[str, list] = {}
            for bar_id, tipo, valor, unidad, estado, abierto, momento in lecturas or []:
                por_bar.setdefault(bar_id, []).append((tipo, valor, unidad, estado, momento))

            for r in registros:
                bid, ts = r["bar_id"], r["timestamp"]
                previo = actuales.get(bid, {})
                historial = list(previo.get("historial", []))
                sensores = dict(previo.get("sensores", {}))
                siguiente = (historial[-1]["id"] + 1) if historial else 1

                for i, (tipo, valor, unidad, estado, momento) in enumerate(por_bar.get(bid, [])):
                    historial.append({"id": siguiente + i, "tipo": tipo, "valor": valor,
                                      "unidad": unidad, "estado": estado, "momento": momento})
                    if tipo != "aforo":
                        sensores[tipo] = {"valor": float(valor), "unidad": unidad, "estado": estado}

                alertas_previas = previo.get("alertas", {})
                alertas = {}
                for tipo in r.get("alertas", {}):
                    if tipo in alertas_previas:
                        alertas[tipo] = {"desde": alertas_previas[tipo]["desde"],
                                         "ticks": alertas_previas[tipo]["ticks"] + 1}
                    else:
                        alertas[tipo] = {"desde": ts, "ticks": 1}

                af = r["aforo"]
                actuales[bid] = {
                    "bar_id": bid,
                    "abierto": bool(r["abierto"]),
                    "timestamp": ts,
                    "aforo": {"actual": int(af["actual"]), "maximo": int(af["maximo"]),
                              "entradas": int(af["entradas"]), "salidas": int(af["salidas"])},
                    "sensores": sensores,
                    "alertas": alertas,
                    "historial": historial[-MAX_HISTORIAL:],
                }
            self._sensores.guardar(list(actuales.values()))

    def encolar_evento(self, numero: int, tipo: str):
        with CERROJO:
            eventos = list(self._eventos.leer() or [])
            siguiente = max((e["id"] for e in eventos), default=0) + 1
            eventos.append({"id": siguiente, "numero": numero, "tipo": tipo,
                            "creado": ahora(), "procesado": False})
            self._eventos.guardar(eventos)

    def tomar_eventos(self) -> list[dict]:
        with CERROJO:
            eventos = list(self._eventos.leer() or [])
            pendientes = [e for e in eventos if not e.get("procesado")][:20]
            if not pendientes:
                return []
            ids = {p["id"] for p in pendientes}
            self._eventos.guardar([e for e in eventos if e["id"] not in ids])
            return [{"id": p["id"], "numero": p["numero"], "tipo": p["tipo"]} for p in pendientes]

    def ultimas_lecturas(self, tipo: str, bar_id: str | None = None, limite: int = 24) -> list[dict]:
        """Devuelve las últimas lecturas en tiempo real ordenadas cronológicamente."""
        registros = self._leer()

        if bar_id:
            r = next((r for r in registros if r.get("bar_id") == bar_id), None)
            filas = [h for h in (r or {}).get("historial", []) if h["tipo"] == tipo][-limite:]
            return [{"id": h["id"], "momento": h["momento"], "valor": h["valor"]} for h in filas]

        por_momento: dict[str, list] = {}
        for r in registros:
            for h in r.get("historial", []):
                if h["tipo"] == tipo:
                    por_momento.setdefault(h["momento"], []).append(float(h["valor"]))
        momentos = sorted(por_momento)[-limite:]
        return [
            {"momento": m,
             "valor": sum(por_momento[m]) if tipo == "aforo" else sum(por_momento[m]) / len(por_momento[m])}
            for m in momentos
        ]