#!/usr/bin/env python3
"""
Simulador autónomo de sensores - Divine Inspiratio.

Se ejecuta APARTE de la aplicación (otra terminal):

    python assets/simulador_sensores.py

Cada pocos segundos lee registros/bares.json y escribe en registros/sensores.json
las lecturas de cada local:
  * Sensor de distancia (aforo): entradas, salidas y estado disponible/casi lleno/lleno.
  * Sensor de temperatura (°C).
  * Sensor de caudal (L/min).
  * Extras ya preparados (humedad, ruido, calidad del aire): pon "activo": True en SENSORES.

Local cerrado -> aforo 0 y sensores en reposo.
Solo usa la librería estándar y no importa nada de la aplicación.
"""
import argparse
import json
import os
import random
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------- rutas (relativas a la raíz del proyecto, funcionan desde cualquier directorio) ----------
RAIZ = Path(__file__).resolve().parent.parent
REGISTROS = RAIZ / "registros"
ARCHIVO_BARES = REGISTROS / "bares.json"
ARCHIVO_SENSORES = REGISTROS / "sensores.json"
ARCHIVO_EVENTOS = REGISTROS / "eventos_simulador.json"   # eventos forzados desde el panel del Admin

INTERVALO = 3.0            # segundos entre lecturas
LIMITE_CASI_LLENO = 0.85   # aforo >= 85 % -> "casi lleno"


def temp_base(ahora):
    """Temperatura de climatización según la estación."""
    if ahora.month in (12, 1, 2):
        return 21.0     # invierno: calefacción
    if ahora.month in (6, 7, 8):
        return 24.5     # verano: aire acondicionado
    return 22.5


# ---------- definición de sensores (para añadir uno nuevo, basta una entrada aquí) ----------
SENSORES = {
    "temperatura": {"activo": True, "unidad": "°C", "max": 80, "decimales": 1, "reposo": 18.0,
                    "normal": lambda ocup, ahora: temp_base(ahora) + 2.5 * ocup,
                    "alfa": 0.15, "ruido": 0.2, "aviso": 35, "critico": 50,
                    "alerta": ("fuego", 50, 40)},              # (tipo, umbral ON, umbral OFF)
    "caudal": {"activo": True, "unidad": "L/min", "max": 40, "decimales": 1, "reposo": 0.0,
               "normal": lambda ocup, ahora: 1.0 + 5.0 * ocup,
               "alfa": 0.30, "ruido": 0.4, "aviso": 15, "critico": 25,
               "alerta": ("fuga", 25, 18)},
    # --- extras (desactivados): cambia "activo" a True para simularlos ---
    "humedad": {"activo": False, "unidad": "%", "max": 100, "decimales": 1, "reposo": 45.0,
                "normal": lambda ocup, ahora: 50.0 + 8 * ocup,
                "alfa": 0.15, "ruido": 0.8, "aviso": 70, "critico": 85,
                "alerta": ("inundacion", 85, 75)},
    "ruido": {"activo": False, "unidad": "dB", "max": 120, "decimales": 0, "reposo": 35.0,
              "normal": lambda ocup, ahora: 52.0 + 20 * ocup,
              "alfa": 0.35, "ruido": 2.0, "aviso": 76, "critico": 80,
              "alerta": ("ruido", 80, 76)},
    "calidad_aire": {"activo": False, "unidad": "µg/m³", "max": 150, "decimales": 0, "reposo": 8.0,
                     "normal": lambda ocup, ahora: 12.0 + 8 * ocup,
                     "alfa": 0.30, "ruido": 2.0, "aviso": 50, "critico": 80,
                     "alerta": ("humo", 80, 50)},
}

# Eventos anómalos: "prob" = probabilidad por lectura y local abierto; "duracion" en lecturas.
EVENTOS = {
    "fuego": {"sensor": "temperatura", "objetivo": 75.0, "alfa": 0.25, "duracion": (10, 14), "prob": 0.0015},
    "fuga": {"sensor": "caudal", "objetivo": 45.0, "alfa": 0.35, "duracion": (8, 14), "prob": 0.006},
    "llenazo": {"sensor": None, "duracion": (6, 12), "prob": 0.010},   # aforo hasta el máximo
    "inundacion": {"sensor": "humedad", "objetivo": 98.0, "alfa": 0.30, "duracion": (10, 16), "prob": 0.004},
    "ruido_alto": {"sensor": "ruido", "objetivo": 96.0, "alfa": 0.50, "duracion": (3, 10), "prob": 0.012},
    "humo": {"sensor": "calidad_aire", "objetivo": 140.0, "alfa": 0.50, "duracion": (4, 14), "prob": 0.010},
}


def sensores_activos():
    return [n for n, c in SENSORES.items() if c["activo"]]


def evento_disponible(tipo):
    ev = EVENTOS.get(tipo)
    return bool(ev) and (ev["sensor"] is None or SENSORES[ev["sensor"]]["activo"])


# ---------- JSON seguro (Windows: reintenta si otro proceso tiene el archivo abierto) ----------
def leer_json(ruta, defecto):
    for intento in range(6):
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return defecto
        except (PermissionError, json.JSONDecodeError, OSError):
            time.sleep(0.05 * (intento + 1))
    return defecto


def escribir_json_seguro(ruta, datos):
    """Escribe en un temporal y lo sustituye de golpe: nadie lee un JSON a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(f"{ruta.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    for _ in range(20):
        try:
            os.replace(tmp, ruta)
            return True
        except PermissionError:       # un lector lo tiene abierto un instante
            time.sleep(0.05)
    try:
        tmp.unlink()
    except OSError:
        pass
    return False


# ---------- lógica de simulación ----------
def estado_aforo(actual, maximo):
    if actual >= maximo:
        return "lleno"
    return "casi_lleno" if actual >= maximo * LIMITE_CASI_LLENO else "disponible"


def lectura(nombre, valor):
    cfg = SENSORES[nombre]
    valor = round(max(0.0, valor), cfg["decimales"])
    estado = "critico" if valor >= cfg["critico"] else "aviso" if valor >= cfg["aviso"] else "normal"
    return {"valor": valor, "unidad": cfg["unidad"], "estado": estado, "max": cfg["max"]}


def registro_inicial(bar, ahora):
    return {"bar_id": bar["id"], "numero": bar["numero"], "nombre": bar["nombre"], "abierto": False,
            "timestamp": ahora.isoformat(timespec="seconds"),
            "aforo": {"actual": 0, "maximo": int(bar["capacidad"]), "entradas": 0, "salidas": 0,
                      "estado": "cerrado"},
            "sensores": {n: lectura(n, SENSORES[n]["reposo"]) for n in sensores_activos()},
            "alertas": {}, "evento": None}


def evento_aleatorio():
    for tipo, ev in EVENTOS.items():
        if evento_disponible(tipo) and random.random() < ev["prob"]:
            return {"tipo": tipo, "restante": random.randint(*ev["duracion"])}
    return None


def actualizar_alertas(r, ahora_iso):
    """Activa/desactiva alertas con histéresis (no parpadean en el umbral)."""
    activas = r["alertas"]
    for nombre in sensores_activos():
        tipo, on, off = SENSORES[nombre]["alerta"]
        valor = r["sensores"][nombre]["valor"]
        if tipo in activas:
            if valor < off:
                del activas[tipo]
            else:
                activas[tipo]["ticks"] += 1
        elif valor >= on:
            activas[tipo] = {"desde": ahora_iso, "ticks": 1}


def simular_bar(r, bar, abierto, ahora):
    cap = int(bar["capacidad"])
    r.update(numero=bar["numero"], nombre=bar["nombre"], abierto=abierto,
             timestamp=ahora.isoformat(timespec="seconds"))
    aforo = r["aforo"]
    aforo["maximo"] = cap
    for n in sensores_activos():                       # sensor nuevo activado -> aparece solo
        r["sensores"].setdefault(n, lectura(n, SENSORES[n]["reposo"]))
    for n in [k for k in r["sensores"] if k not in sensores_activos()]:
        del r["sensores"][n]                           # sensor desactivado -> desaparece

    if not abierto:                                    # local cerrado: aforo 0 y sensores en reposo
        aforo.update(actual=0, estado="cerrado")
        for n in sensores_activos():
            r["sensores"][n] = lectura(n, SENSORES[n]["reposo"])
        r["alertas"], r["evento"] = {}, None
        return

    # --- sensor de distancia: entradas y salidas ---
    ev = r.get("evento") or evento_aleatorio()
    r["evento"] = ev
    tipo_ev = ev["tipo"] if ev else None
    actual = min(aforo["actual"], cap)
    if "fuego" in r["alertas"]:                        # evacuación
        entradas, salidas = 0, random.randint(3, 8)
    elif tipo_ev == "llenazo":                         # pico: la gente entra hasta el máximo
        entradas, salidas = random.randint(3, 6), 0
    else:
        ocup = actual / cap
        entradas = random.randint(0, 3) if random.random() < 0.75 else 0
        salidas = random.randint(0, 3) if random.random() < 0.2 + 0.6 * ocup else 0
    nuevo = max(0, min(cap, actual + entradas - salidas))   # nunca supera el aforo máximo
    aforo["entradas"] += max(0, nuevo - actual)
    aforo["salidas"] += max(0, actual - nuevo)
    aforo["actual"], aforo["estado"] = nuevo, estado_aforo(nuevo, cap)

    # --- resto de sensores: tienden a su valor normal (o al del evento) con ruido ---
    ocup = nuevo / cap
    for n in sensores_activos():
        cfg = SENSORES[n]
        objetivo, alfa = cfg["normal"](ocup, ahora), cfg["alfa"]
        if ev and EVENTOS[ev["tipo"]]["sensor"] == n:
            objetivo, alfa = EVENTOS[ev["tipo"]]["objetivo"], EVENTOS[ev["tipo"]]["alfa"]
        v = r["sensores"][n]["valor"]
        v += (objetivo - v) * alfa + random.gauss(0, cfg["ruido"])
        r["sensores"][n] = lectura(n, v)
    if ev:
        ev["restante"] -= 1
        if ev["restante"] <= 0:
            r["evento"] = None
    actualizar_alertas(r, r["timestamp"])


def cargar_estado():
    """Recupera las lecturas anteriores para continuar sin saltos."""
    estado = {}
    for r in leer_json(ARCHIVO_SENSORES, []):
        if isinstance(r, dict) and "bar_id" in r and isinstance(r.get("aforo"), dict) \
                and isinstance(r.get("sensores"), dict) and isinstance(r.get("alertas"), dict):
            estado[r["bar_id"]] = r
    return estado


def tomar_eventos():
    """Lee y vacía la cola de eventos forzados desde el panel del Admin."""
    eventos = leer_json(ARCHIVO_EVENTOS, [])
    if isinstance(eventos, list) and eventos:
        escribir_json_seguro(ARCHIVO_EVENTOS, [])
        return [e for e in eventos if isinstance(e, dict)]
    return []


def tick(estado, ahora=None):
    ahora = ahora or datetime.now()
    bares = [b for b in leer_json(ARCHIVO_BARES, [])
             if isinstance(b, dict) and {"id", "numero", "nombre", "capacidad"} <= b.keys()
             and b.get("estado") != "cerrado_permanente"]
    bares.sort(key=lambda b: b["numero"])
    forzados = tomar_eventos()
    nuevos = []
    for bar in bares:
        r = estado.get(bar["id"]) or registro_inicial(bar, ahora)
        abierto = bar.get("estado") == "abierto"
        if abierto:
            for ev in forzados:
                if ev.get("numero") == bar["numero"] and evento_disponible(ev.get("tipo")):
                    r["evento"] = {"tipo": ev["tipo"],
                                   "restante": random.randint(*EVENTOS[ev["tipo"]]["duracion"])}
        simular_bar(r, bar, abierto, ahora)
        nuevos.append(r)
    estado.clear()
    estado.update({r["bar_id"]: r for r in nuevos})
    if not escribir_json_seguro(ARCHIVO_SENSORES, nuevos):
        print("  aviso: no se pudo escribir sensores.json (en uso); se reintentará.")
    return nuevos


def resumen(nuevos):
    abiertos = [r for r in nuevos if r["abierto"]]
    alertas = [f"{t}@{r['numero']}" for r in nuevos for t in r["alertas"]]
    aforo = sum(r["aforo"]["actual"] for r in abiertos)
    return (f"[{datetime.now():%H:%M:%S}] {len(nuevos)} locales ({len(abiertos)} abiertos) | "
            f"aforo total {aforo} | alertas: {', '.join(alertas) or 'ninguna'}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    p = argparse.ArgumentParser(description="Simulador autónomo de sensores")
    p.add_argument("--intervalo", type=float, default=INTERVALO, help="segundos entre lecturas (3-5)")
    p.add_argument("--una-vez", action="store_true", help="genera una sola lectura y termina")
    p.add_argument("--forzar", action="store_true", help="arranca aunque parezca haber otro simulador")
    p.add_argument("--semilla", type=int, help="semilla aleatoria (pruebas reproducibles)")
    args = p.parse_args()
    if args.semilla is not None:
        random.seed(args.semilla)

    REGISTROS.mkdir(parents=True, exist_ok=True)
    if not args.forzar and not args.una_vez and ARCHIVO_SENSORES.exists() \
            and time.time() - ARCHIVO_SENSORES.stat().st_mtime < args.intervalo * 3:
        print("Ya hay otro simulador escribiendo en sensores.json. Ciérralo o usa --forzar.")
        return 1

    estado = cargar_estado()
    print(f"Simulador de sensores en marcha (cada {args.intervalo:g} s). Datos: {ARCHIVO_SENSORES}")
    print("Pulsa Ctrl+C para detenerlo.")
    try:
        while True:
            print(resumen(tick(estado)))
            if args.una_vez:
                break
            time.sleep(args.intervalo)
    except KeyboardInterrupt:
        print("\nSimulador detenido.")
    return 0


if __name__ == "__main__":
    sys.exit(main())