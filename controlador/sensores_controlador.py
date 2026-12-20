"""Evaluación de sensores en tiempo real y ejecución de los 5 protocolos automáticos."""
from datetime import datetime

from modelo.bares_modelo import BaresModelo, ABIERTO, NUMEROS
from modelo.gestor_modelo import ErrorAlmacenamiento
from modelo.reservas_modelo import ReservasModelo
from modelo.sensores_modelo import SensoresModelo
from controlador.cache_controlador import CacheMemoria

def a_fecha(valor):
    """Convierte la marca de tiempo guardada en el JSON ('AAAA-MM-DD HH:MM:SS') en datetime."""
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor
    try:
        return datetime.fromisoformat(str(valor).replace("T", " ")[:19])
    except ValueError:
        return None


DATOS_FRESCOS_SEG = 20
LIMITE_CASI_LLENO = 0.85

# Umbrales de los 5 protocolos
UMBRAL_CAUDAL_INUNDACION = 25.0   # L/min -> cierra TODOS los locales de los bajos
UMBRAL_TEMP_INCENDIO = 45.0       # °C -> cierra el local y cancela sus reservas
UMBRAL_TEMP_FRIO = 14.0           # °C -> aviso preventivo a vecinos
UMBRAL_AIRE_MALO = 60.0           # µg/m³ -> calidad del aire mala: enciende el ventilador
UMBRAL_TEMP_CALOR = 28.0          # °C -> calor moderado (sin llegar a incendio): enciende el ventilador

TIPOS_EVENTO = {
    "fuego": "Incendio",
    "fuga": "Inundación (caudal)",
    "frio": "Bajas temperaturas",
    "ruido": "Ruido nocturno",
    "llenazo": "Aforo completo",
}

VISIBILIDAD = {
    "fuego": {"admin", "autoridad", "propietario", "vecino"},
    "inundacion": {"admin", "autoridad", "propietario", "vecino"},
    "fuga": {"admin", "autoridad", "propietario", "vecino"},
    "frio": {"admin", "autoridad", "propietario", "vecino"},
}
VISIBILIDAD_POR_DEFECTO = {"admin", "autoridad", "propietario"}

TITULOS_ALERTA = {
    "fuego": "PROTOCOLO INCENDIO · Evacuación y cierre",
    "inundacion": "PROTOCOLO INUNDACIÓN · Cierre preventivo de bajos",
    "fuga": "PROTOCOLO CAUDAL · Riesgo de inundación",
    "frio": "AVISO PREVENTIVO · Baja temperatura interior",
    "ruido": "PROTOCOLO RUIDO · Exceso acústico detectado",
    "humo": "Humo de tabaco detectado",
}
ETIQUETAS_ALERTA = {
    "fuego": "Incendio",
    "inundacion": "Inundación",
    "fuga": "Caudal",
    "frio": "Frío",
    "ruido": "Ruido",
    "humo": "Humo",
}
SENSOR_DE_ALERTA = {
    "fuego": "temperatura",
    "inundacion": "caudal",
    "fuga": "caudal",
    "frio": "temperatura",
    "ruido": "ruido",
    "humo": "calidad_aire",
}

ESCALAS = {"temperatura": 80.0, "caudal": 40.0, "humedad": 100.0, "ruido": 120.0, "calidad_aire": 150.0}
ORDEN_SENSORES = ["temperatura", "caudal", "humedad", "ruido", "calidad_aire"]
TITULOS_SENSOR = {
    "temperatura": "Temperatura",
    "caudal": "Caudal",
    "humedad": "Humedad",
    "ruido": "Ruido",
    "calidad_aire": "Calidad del aire",
}
DECIMALES = {"ruido": 0, "calidad_aire": 0}
NIVEL_SENSOR = {"normal": "ok", "aviso": "aviso", "critico": "critico"}
DETALLES = {
    "temperatura": {"ok": "Climatización normal", "aviso": "Temperatura fuera de confort", "critico": "¡Riesgo de incendio!"},
    "caudal": {"ok": "Drenaje normal", "aviso": "Caudal elevado", "critico": "¡Peligro de inundación!"},
    "humedad": {"ok": "Ambiente normal", "aviso": "Humedad alta", "critico": "Humedad crítica"},
    "ruido": {"ok": "Nivel permitido", "aviso": "Cerca del límite horario", "critico": "Supera el límite acústico"},
    "calidad_aire": {"ok": "Aire limpio", "aviso": "Partículas elevadas", "critico": "Humo detectado"},
}
GENERICO = {"ok": "Normal", "aviso": "Valor elevado", "critico": "Valor crítico"}
TEXTO_DISPONIBILIDAD = {
    "disponible": "Disponible",
    "casi_lleno": "Casi lleno",
    "lleno": "Lleno",
    "cerrado": "Cerrado",
    "protocolo": "Cerrado protocolo",
}
ORDEN_NIVEL = {"critico": 0, "aviso": 1, "info": 2}


def umbral_ruido_actual(ahora_dt: datetime | None = None) -> float:
    """Límite acústico según franja horaria y día de la semana."""
    dt = ahora_dt or datetime.now()
    hora = dt.hour
    dia = dt.weekday()  # 0=Lunes ... 6=Domingo
    if dia in (4, 5):  # Viernes y Sábado
        return 75.0 if 0 <= hora < 8 else 80.0
    if hora >= 22 or hora < 8:  # Noche entre semana (Dom-Jue)
        return 65.0
    return 80.0


def _disponibilidad(actual, maximo):
    if actual >= maximo:
        return "lleno"
    return "casi_lleno" if actual >= maximo * LIMITE_CASI_LLENO else "disponible"


def estado_ventilador(abierto: bool, temperatura: float | None, aire: float | None) -> tuple[bool, str]:
    """Decide si el ventilador del local está encendido y por qué.

    Se enciende con el local abierto si la calidad del aire es mala o hace calor
    (por encima de UMBRAL_TEMP_CALOR pero sin llegar a incendio).
    Con temperatura de incendio se apaga: ahí manda el protocolo de incendio.
    """
    if not abierto:
        return False, "Apagado (local cerrado)"
    if temperatura is not None and temperatura > UMBRAL_TEMP_INCENDIO:
        return False, "Apagado por seguridad (protocolo de incendio)"
    motivos = []
    if aire is not None and aire > UMBRAL_AIRE_MALO:
        motivos.append(f"calidad del aire mala ({aire:.0f} µg/m³)")
    if temperatura is not None and temperatura > UMBRAL_TEMP_CALOR:
        motivos.append(f"calor ({temperatura:.1f} °C)")
    if motivos:
        return True, "Activado por " + " y ".join(motivos)
    return False, "En reposo · aire y temperatura normales"


class SensoresControlador:
    def __init__(self, sensores: SensoresModelo, bares: BaresModelo, sesion,
                 cache: CacheMemoria = None, reservas: ReservasModelo = None):
        self.sensores = sensores
        self.bares = bares
        self._sesion = sesion
        self.cache = cache or CacheMemoria()
        self.reservas = reservas or ReservasModelo()
        self._ultima_eval_version = None

    @property
    def usuario(self):
        return self._sesion() or {}

    @property
    def rol(self):
        return self.usuario.get("rol")

    def _version(self):
        return self.cache.obtener("sensores:version", 0.5, self.sensores.version)

    def _registros(self):
        try:
            ver = self._version()
            regs = self.cache.obtener("sensores:registros", 30.0, self.sensores.registros, version=ver)
            if ver and ver != self._ultima_eval_version:
                self._ultima_eval_version = ver
                self._aplicar_protocolos_automaticos(regs)
            return regs
        except ErrorAlmacenamiento:
            return {}

    def _activos(self):
        try:
            return self.cache.obtener("bares:activos", 2.0, self.bares.listar_activos)
        except ErrorAlmacenamiento:
            return []

    def _reservas_aceptadas_map(self) -> dict:
        try:
            return self.cache.obtener("reservas:plazas", 2.0, self.reservas.plazas_por_bar)
        except ErrorAlmacenamiento:
            return {}

    def _aplicar_protocolos_automaticos(self, regs: dict):
        """Aplica las acciones obligatorias de los 5 protocolos sobre bares y reservas."""
        bares = {b["id"]: b for b in self._activos()}
        inundacion_global = False
        for bar_id, r in regs.items():
            s = r.get("sensores", {})
            caudal = float(s.get("caudal", {}).get("valor", 0))
            temp = float(s.get("temperatura", {}).get("valor", 20))
            if caudal > UMBRAL_CAUDAL_INUNDACION or "inundacion" in r.get("alertas", {}) or "fuga" in r.get("alertas", {}):
                if caudal > UMBRAL_CAUDAL_INUNDACION:
                    inundacion_global = True
            if temp > UMBRAL_TEMP_INCENDIO or "fuego" in r.get("alertas", {}):
                bar = bares.get(bar_id)
                if bar and bar["estado"] == ABIERTO:
                    self.bares.cambiar_estado(bar_id, "cerrado_temporal", cerrado_por="protocolo")
                    self.reservas.cancelar_por_bar(
                        bar_id, "Cancelada automáticamente por protocolo de altas temperaturas (incendio)."
                    )
                    self.cache.invalidar("bares:", "reservas:")
        if inundacion_global:
            cerrados = self.bares.cerrar_todos_por_protocolo()
            canceladas = self.reservas.cancelar_todas_protocolo(
                "Cancelada automáticamente por protocolo de inundación en los Bajos de Argüelles."
            )
            if cerrados or canceladas:
                self.cache.invalidar("bares:", "reservas:")

    def _visibles(self):
        activos = self._activos()
        if self.rol in ("admin", "autoridad"):
            return activos
        if self.rol == "propietario":
            return [b for b in activos if b["propietario_id"] == self.usuario.get("id")]
        return []

    def titulo_sensor(self, clave):
        return TITULOS_SENSOR.get(clave, clave.replace("_", " ").capitalize())

    def claves_sensores(self):
        claves = []
        for r in self._registros().values():
            claves += [k for k in r["sensores"] if k not in claves]
        claves.sort(key=lambda k: ORDEN_SENSORES.index(k) if k in ORDEN_SENSORES else 99)
        return claves or ["temperatura", "caudal", "humedad", "ruido", "calidad_aire"]

    def estado_simulador(self):
        if not self._activos():
            return {"activo": True, "ultima": None}
        try:
            ultima = a_fecha(self._version())
        except ErrorAlmacenamiento:
            ultima = None
        activo = ultima is not None and (datetime.now() - ultima).total_seconds() <= DATOS_FRESCOS_SEG
        return {"activo": activo, "ultima": ultima}

    def aforo_de(self, bar_id):
        bar = next((b for b in self._activos() if b["id"] == bar_id), None)
        r = self._registros().get(bar_id)
        if not bar:
            return None
        base = r["aforo"].get("actual", 0) if r else 0
        reservado = self._reservas_aceptadas_map().get(bar_id, 0) if bar["estado"] == ABIERTO else 0
        actual = min(base + reservado, bar["capacidad"])
        return actual, bar["capacidad"]

    def indicadores(self, bar_id):
        bar = next((b for b in self._visibles() if b["id"] == bar_id), None)
        r = self._registros().get(bar_id)
        if not bar or not r:
            return []
        cerrado = bar["estado"] != ABIERTO
        cap = bar["capacidad"]
        base = r["aforo"].get("actual", 0)
        reservado = 0 if cerrado else self._reservas_aceptadas_map().get(bar_id, 0)
        actual = 0 if cerrado else min(base + reservado, cap)
        disp = "cerrado" if cerrado else _disponibilidad(actual, cap)
        extra_res = f" · +{reservado} reservadas" if reservado else ""
        ind = [{
            "clave": "aforo", "titulo": "Sensor de proximidad (aforo)", "valor": str(actual),
            "unidad": f"/ {cap}", "pct": actual / cap if cap else 0,
            "nivel": {"lleno": "critico", "casi_lleno": "aviso"}.get(disp, "ok"),
            "detalle": f"{TEXTO_DISPONIBILIDAD[disp]} · Entradas {r['aforo'].get('entradas', 0)} "
                       f"· Salidas {r['aforo'].get('salidas', 0)}{extra_res}",
        }]
        for clave, s in r["sensores"].items():
            try:
                v, tope = float(s["valor"]), ESCALAS.get(clave, 100.0)
            except (KeyError, TypeError, ValueError):
                continue
            nivel = NIVEL_SENSOR.get(s.get("estado"), "ok")
            ind.append({
                "clave": clave, "titulo": self.titulo_sensor(clave),
                "valor": f"{v:.{DECIMALES.get(clave, 1)}f}", "unidad": s.get("unidad", ""),
                "pct": min(v / tope, 1.0), "nivel": nivel,
                "detalle": "En reposo (local cerrado)" if cerrado
                else DETALLES.get(clave, GENERICO)[nivel],
            })
        s = r.get("sensores", {})
        temp_v = s.get("temperatura", {}).get("valor")
        aire_v = s.get("calidad_aire", {}).get("valor")
        encendido, motivo = estado_ventilador(
            not cerrado,
            float(temp_v) if temp_v is not None else None,
            float(aire_v) if aire_v is not None else None,
        )
        ind.append({
            "clave": "ventilador", "titulo": "Ventilador",
            "valor": "ENCENDIDO" if encendido else "APAGADO", "unidad": "",
            "pct": 1.0 if encendido else 0.0, "nivel": "ok",
            "tono": "azul" if encendido else "gris",
            "etiqueta": "ON" if encendido else "OFF",
            "detalle": motivo,
        })
        return ind

    def panel_global(self):
        if self.rol not in ("admin", "autoridad"):
            return []
        por_numero = {b["numero"]: b for b in self._activos()}
        alertas = {}
        for a in self.alertas_visibles():
            alertas.setdefault(a["bar_id"], []).append(a)
        return [
            {
                "numero": n, "bar": por_numero.get(n),
                "indicadores": self.indicadores(por_numero[n]["id"]) if n in por_numero else [],
                "alertas": alertas.get(por_numero[n]["id"], []) if n in por_numero else [],
            }
            for n in NUMEROS
        ]

    def estadisticas(self):
        bares = self._visibles()
        regs = self._registros()
        reservas_map = self._reservas_aceptadas_map()
        abiertos = [b for b in bares if b["estado"] == ABIERTO]
        aforo = 0
        for b in abiertos:
            base = regs[b["id"]]["aforo"].get("actual", 0) if b["id"] in regs else 0
            res = reservas_map.get(b["id"], 0)
            aforo += min(base + res, b["capacidad"])
        capacidad = sum(b["capacidad"] for b in abiertos)
        return {
            "total": len(bares), "abiertos": len(abiertos), "cerrados": len(bares) - len(abiertos),
            "aforo": aforo, "capacidad": capacidad,
            "ocupacion": round(100 * aforo / capacidad) if capacidad else 0,
        }

    def estado_calle(self):
        """Datos de las 5 parcelas para el mapa hexagonal y vistas por rol."""
        por_numero = {b["numero"]: b for b in self._activos()}
        regs = self._registros()
        reservas_map = self._reservas_aceptadas_map()
        calle = []
        for n in NUMEROS:
            b = por_numero.get(n)
            if b is None:
                calle.append({"numero": n, "bar": None, "disponibilidad": None})
                continue
            r = regs.get(b["id"])
            aforo_actual = min(r["aforo"].get("actual", 0), b["capacidad"]) if (r and b["estado"] == ABIERTO) else 0
            reservado = reservas_map.get(b["id"], 0) if b["estado"] == ABIERTO else 0
            temp = float(r["sensores"].get("temperatura", {}).get("valor", 20.0)) if r else 20.0
            aviso_frio = (b["estado"] == ABIERTO and temp < UMBRAL_TEMP_FRIO) or (
                bool(r) and "frio" in r.get("alertas", {})
            )
            protocolo_activo = b.get("cerrado_por") == "protocolo" or (
                bool(r) and bool({"fuego", "inundacion"} & set(r.get("alertas", {})))
            )
            if b["estado"] != ABIERTO:
                disp = "protocolo" if protocolo_activo else "cerrado"
            else:
                disp = _disponibilidad(aforo_actual + reservado, b["capacidad"])

            info_bar = dict(b)
            calle.append({
                "numero": n,
                "bar": info_bar,
                "disponibilidad": disp,
                "aforo_actual": aforo_actual,
                "reservado": reservado,
                "capacidad": b["capacidad"],
                "aviso_frio": aviso_frio,
                "protocolo_activo": protocolo_activo,
                "temperatura": temp if self.rol in ("admin", "autoridad", "propietario") else None,
            })
        return calle

    def alertas_visibles(self):
        rol, uid = self.rol, self.usuario.get("id")
        if rol not in ("admin", "autoridad", "propietario", "vecino"):
            return []
        bares = {b["id"]: b for b in self._activos()}
        resultado = []
        for bar_id, r in self._registros().items():
            bar = bares.get(bar_id)
            if not bar:
                continue
            propio = rol == "propietario" and bar["propietario_id"] == uid
            alertas_dict = dict(r.get("alertas", {}))
            temp_val = r.get("sensores", {}).get("temperatura", {}).get("valor")
            if bar["estado"] == ABIERTO and temp_val is not None and float(temp_val) < UMBRAL_TEMP_FRIO:
                alertas_dict.setdefault("frio", {"desde": r.get("timestamp"), "ticks": 1})

            for tipo, info in alertas_dict.items():
                if bar["estado"] != ABIERTO and tipo not in ("fuego", "inundacion", "fuga"):
                    continue
                if rol not in VISIBILIDAD.get(tipo, VISIBILIDAD_POR_DEFECTO):
                    continue
                if rol == "propietario" and tipo not in ("fuego", "inundacion", "fuga") and not propio:
                    continue
                resultado.append(self._alerta(tipo, r, bar, info, propio, rol))
        resultado.sort(key=lambda a: ORDEN_NIVEL[a["nivel"]])
        return resultado

    @staticmethod
    def _alerta(tipo, r, bar, info, propio, rol):
        nombre, n = bar["nombre"], bar["numero"]
        s = r.get("sensores", {}).get(SENSOR_DE_ALERTA.get(tipo, ""), {})
        valor = f"{s['valor']:g} {s.get('unidad', '')}".strip() if "valor" in s else ""
        detalle = rol in ("admin", "autoridad") or propio
        if tipo == "fuego":
            msg = (f"Temperatura crítica en «{nombre}» (local {n}) ({valor}). Local cerrado y reservas canceladas."
                   if detalle else f"Emergencia por altas temperaturas en «{nombre}» (local {n}). Evacúe la zona.")
        elif tipo in ("inundacion", "fuga"):
            msg = (f"Caudal crítico en los bajos ({valor}). Cierre preventivo de todos los locales y reservas canceladas."
                   if detalle else "Protocolo de inundación en los Bajos de Argüelles: locales cerrados preventivamente.")
        elif tipo == "frio":
            msg = f"Aviso: Temperatura baja en el interior de «{nombre}» (local {n})."
        elif tipo == "ruido":
            limite = umbral_ruido_actual()
            msg = f"Local infractor «{nombre}» (nº {n}): {valor} (límite horario: {limite:.0f} dB)."
        else:
            msg = f"Alerta ({tipo}) en «{nombre}» (nº {n}): {valor}."

        nivel = "critico" if tipo in ("fuego", "inundacion", "fuga") else ("info" if tipo == "frio" else "aviso")
        return {
            "clave": f"{bar['id']}:{tipo}:{info.get('desde')}", "tipo": tipo,
            "nivel": nivel, "titulo": TITULOS_ALERTA.get(tipo, f"Alerta: {tipo}"),
            "etiqueta": ETIQUETAS_ALERTA.get(tipo, tipo), "mensaje": msg,
            "bar_id": bar["id"], "numero": n, "nombre": nombre,
        }

    def forzar_evento(self, numero, tipo):
        if self.rol != "admin":
            return False, "Acción reservada al Admin Supremo."
        try:
            n = int(str(numero).strip())
        except ValueError:
            return False, "Introduce el número del local (1-5)."
        if tipo not in TIPOS_EVENTO:
            return False, "Tipo de evento desconocido."
        bar = next((b for b in self._activos() if b["numero"] == n), None)
        if bar is None:
            return False, f"No hay ningún local en el número {n}."
        try:
            self.sensores.encolar_evento(n, tipo)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        return True, f"«{TIPOS_EVENTO[tipo]}» enviado al local {n}."