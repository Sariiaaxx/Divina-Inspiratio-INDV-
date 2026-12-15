"""Modelo de sensores en PostgreSQL: estado en vivo, alertas, eventos y lecturas para predicción."""
from modelo.database_modelo import BaseDatos, ahora, obtener_bd


class SensoresModelo:
    def __init__(self, bd: BaseDatos | None = None):
        self.db = bd or obtener_bd()

    def version(self) -> str | None:
        fila = self.db.uno("SELECT MAX(actualizado) AS v FROM estado_local")
        return fila["v"] if fila and fila["v"] else None

    def registros(self) -> dict[str, dict]:
        estados = self.db.consultar("SELECT * FROM estado_local")
        if not estados:
            return {}

        ultimas = self.db.consultar(
            "SELECT DISTINCT ON (bar_id, tipo) bar_id, tipo, valor, unidad, estado, momento "
            "FROM lecturas_sensores "
            "WHERE tipo <> 'aforo' "
            "ORDER BY bar_id, tipo, id DESC"
        )
        sensores_por_bar: dict[str, dict] = {}
        for u in ultimas:
            sensores_por_bar.setdefault(u["bar_id"], {})[u["tipo"]] = {
                "valor": float(u["valor"]),
                "unidad": u["unidad"],
                "estado": u["estado"],
            }

        alertas_filas = self.db.consultar(
            "SELECT bar_id, tipo, desde, ticks FROM alertas_sensores WHERE activa = TRUE"
        )
        alertas_por_bar: dict[str, dict] = {}
        for a in alertas_filas:
            alertas_por_bar.setdefault(a["bar_id"], {})[a["tipo"]] = {
                "desde": a["desde"],
                "ticks": a["ticks"],
            }

        salida: dict[str, dict] = {}
        for e in estados:
            bid = e["bar_id"]
            salida[bid] = {
                "bar_id": bid,
                "abierto": bool(e["abierto"]),
                "timestamp": e["actualizado"],
                "aforo": {
                    "actual": int(e["aforo_actual"]),
                    "maximo": int(e["aforo_maximo"]),
                    "entradas": int(e["entradas"]),
                    "salidas": int(e["salidas"]),
                },
                "sensores": sensores_por_bar.get(bid, {}),
                "alertas": alertas_por_bar.get(bid, {}),
            }
        return salida

    def guardar_tick(self, registros: list[dict], lecturas: list[tuple]):
        if not registros:
            return
        with self.db.transaccion():
            for r in registros:
                bid = r["bar_id"]
                af = r["aforo"]
                ts = r["timestamp"]
                self.db.ejecutar(
                    "INSERT INTO estado_local "
                    "(bar_id, abierto, aforo_actual, aforo_maximo, entradas, salidas, actualizado) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (bar_id) DO UPDATE SET "
                    "abierto = EXCLUDED.abierto, "
                    "aforo_actual = EXCLUDED.aforo_actual, "
                    "aforo_maximo = EXCLUDED.aforo_maximo, "
                    "entradas = EXCLUDED.entradas, "
                    "salidas = EXCLUDED.salidas, "
                    "actualizado = EXCLUDED.actualizado",
                    (
                        bid,
                        bool(r["abierto"]),
                        int(af["actual"]),
                        int(af["maximo"]),
                        int(af["entradas"]),
                        int(af["salidas"]),
                        ts,
                    ),
                )

                activas_nuevas = set(r.get("alertas", {}).keys())
                activas_bd = {
                    f["tipo"]
                    for f in self.db.consultar(
                        "SELECT tipo FROM alertas_sensores WHERE bar_id = ? AND activa = TRUE",
                        (bid,),
                    )
                }

                for tipo_a in activas_nuevas:
                    if tipo_a in activas_bd:
                        self.db.ejecutar(
                            "UPDATE alertas_sensores SET ticks = ticks + 1 "
                            "WHERE bar_id = ? AND tipo = ? AND activa = TRUE",
                            (bid, tipo_a),
                        )
                    else:
                        self.db.ejecutar(
                            "INSERT INTO alertas_sensores (bar_id, tipo, desde, ticks, activa) "
                            "VALUES (?, ?, ?, 1, TRUE)",
                            (bid, tipo_a, ts),
                        )

                for tipo_cerrar in activas_bd - activas_nuevas:
                    self.db.ejecutar(
                        "UPDATE alertas_sensores SET activa = FALSE, hasta = ? "
                        "WHERE bar_id = ? AND tipo = ? AND activa = TRUE",
                        (ts, bid, tipo_cerrar),
                    )

            if lecturas:
                self.db.ejecutar_muchos(
                    "INSERT INTO lecturas_sensores "
                    "(bar_id, tipo, valor, unidad, estado, abierto, momento) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    lecturas,
                )

    def encolar_evento(self, numero: int, tipo: str):
        self.db.ejecutar(
            "INSERT INTO eventos_simulador (numero, tipo, creado, procesado) VALUES (?, ?, ?, FALSE)",
            (numero, tipo, ahora()),
        )

    def tomar_eventos(self) -> list[dict]:
        with self.db.transaccion():
            pendientes = self.db.consultar(
                "SELECT id, numero, tipo FROM eventos_simulador "
                "WHERE procesado = FALSE ORDER BY id ASC LIMIT 20"
            )
            if pendientes:
                ids = [p["id"] for p in pendientes]
                marcadores = ", ".join(["?"] * len(ids))
                self.db.ejecutar(
                    f"UPDATE eventos_simulador SET procesado = TRUE WHERE id IN ({marcadores})",
                    ids,
                )
            return pendientes

    def ultimas_lecturas(self, tipo: str, bar_id: str | None = None, limite: int = 24) -> list[dict]:
        """Devuelve las últimas lecturas en tiempo real ordenadas cronológicamente."""
        if bar_id:
            filas = self.db.consultar(
                "SELECT id, momento, valor FROM lecturas_sensores "
                "WHERE tipo = ? AND bar_id = ? "
                "ORDER BY id DESC LIMIT ?",
                (tipo, bar_id, limite),
            )
            return list(reversed(filas))

        agg = "SUM(valor)" if tipo == "aforo" else "AVG(valor)"
        filas = self.db.consultar(
            f"SELECT momento, {agg} AS valor FROM lecturas_sensores "
            "WHERE tipo = ? "
            "GROUP BY momento "
            "ORDER BY momento DESC LIMIT ?",
            (tipo, limite),
        )
        return list(reversed(filas))