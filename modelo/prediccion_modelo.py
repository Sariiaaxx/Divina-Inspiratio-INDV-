"""Predicción en tiempo real mediante regresión lineal sobre las lecturas recientes."""
from modelo.bares_modelo import BaresModelo
from modelo.sensores_modelo import SensoresModelo
from controlador.sensores_controlador import umbral_ruido_actual


class PrediccionModelo:
    def __init__(self, sensores: SensoresModelo, bares: BaresModelo):
        self.sensores = sensores
        self.bares = bares

    def prediccion(
        self,
        tipo: str,
        bar_id: str | None = None,
        maximo: float = 120.0,
        minimo: float = 0.0,
        pasos_futuros: int = 6,
    ) -> dict:
        serie = self.sensores.ultimas_lecturas(tipo, bar_id=bar_id, limite=24)
        n = len(serie)
        if n < 2:
            ultimo = float(serie[0]["valor"]) if n == 1 else 0.0
            return {
                "suficiente": False,
                "actual": round(ultimo, 1),
                "historico": [
                    {"etiqueta": s["momento"][11:19], "valor": round(float(s["valor"]), 1)}
                    for s in serie
                ],
                "proyeccion": [],
                "tendencia": "estable",
                "pendiente": 0.0,
                "r2": 0.0,
                "alerta": None,
            }

        ys = [float(s["valor"]) for s in serie]
        xs = list(range(n))

        media_x = sum(xs) / n
        media_y = sum(ys) / n
        num = sum((x - media_x) * (y - media_y) for x, y in zip(xs, ys))
        den = sum((x - media_x) ** 2 for x in xs)

        pendiente = (num / den) if den > 0 else 0.0
        intercepto = media_y - pendiente * media_x

        ss_tot = sum((y - media_y) ** 2 for y in ys)
        ss_res = sum((y - (intercepto + pendiente * x)) ** 2 for x, y in zip(xs, ys))
        r2 = max(0.0, min(1.0, 1.0 - (ss_res / ss_tot))) if ss_tot > 0 else 1.0

        historico = [
            {"etiqueta": s["momento"][11:19], "valor": round(y, 1)}
            for s, y in zip(serie, ys)
        ]

        proyeccion = []
        for k in range(1, pasos_futuros + 1):
            x_fut = (n - 1) + k
            y_pred = max(minimo, min(maximo, intercepto + pendiente * x_fut))
            proyeccion.append({
                "etiqueta": f"+{k * 3}s",
                "valor": round(y_pred, 1),
            })

        umbral_cambio = 0.25 if tipo == "aforo" else 0.4
        if pendiente > umbral_cambio:
            tendencia = "sube"
        elif pendiente < -umbral_cambio:
            tendencia = "baja"
        else:
            tendencia = "estable"

        alerta = None
        pico_futuro = max((p["valor"] for p in proyeccion), default=ys[-1])
        if tipo == "ruido":
            limite = umbral_ruido_actual()
            if pico_futuro > limite:
                alerta = f"Se prevé superar el límite acústico ({limite:.0f} dB) hasta {pico_futuro:.1f} dB."
        elif tipo == "aforo" and maximo > 0:
            if pico_futuro >= maximo:
                alerta = f"Se prevé alcanzar el aforo máximo ({int(maximo)} personas) en los próximos instantes."
            elif pico_futuro >= maximo * 0.85:
                alerta = f"Ocupación prevista elevada: {pico_futuro:.0f} / {int(maximo)} personas."

        return {
            "suficiente": True,
            "actual": round(ys[-1], 1),
            "historico": historico,
            "proyeccion": proyeccion,
            "tendencia": tendencia,
            "pendiente": round(pendiente, 3),
            "r2": round(r2, 2),
            "alerta": alerta,
        }