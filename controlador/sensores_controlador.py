"""Filtra y prepara los datos de sensores.json según el rol del usuario.

Las vistas nunca leen sensores.json: todo pasa por aquí, así que un Vecino jamás
recibe temperatura, caudal ni métricas internas, solo si cada local está lleno o disponible.
"""
from datetime import datetime

from modelo.bares_modelo import BaresModelo, ABIERTO, NUMEROS
from modelo.gestor_modelo import ErrorAlmacenamiento
from modelo.sensores_modelo import SensoresModelo

DATOS_FRESCOS_SEG = 15
LIMITE_CASI_LLENO = 0.85
TIPOS_EVENTO = {"fuego": "Incendio", "fuga": "Fuga de agua", "llenazo": "Aforo completo"}

# Quién ve cada alerta (las no listadas: Admin, Autoridad y el propietario del local)
VISIBILIDAD = {"fuego": {"admin", "autoridad", "propietario", "vecino"}}   # evacuación: todos
VISIBILIDAD_POR_DEFECTO = {"admin", "autoridad", "propietario"}

TITULOS_ALERTA = {"fuego": "EVACUACIÓN · Posible incendio", "fuga": "Posible fuga de agua",
                  "inundacion": "Posible inundación", "ruido": "Ruido por encima del límite",
                  "humo": "Humo de tabaco detectado"}
ETIQUETAS_ALERTA = {"fuego": "Fuego", "fuga": "Fuga", "inundacion": "Inundación",
                    "ruido": "Ruido", "humo": "Humo"}
SENSOR_DE_ALERTA = {"fuego": "temperatura", "fuga": "caudal", "inundacion": "humedad",
                    "ruido": "ruido", "humo": "calidad_aire"}
TEXTO_PROPIO = {"fuga": "Caudal anómalo en tu local: posible fuga de agua",
                "inundacion": "Posible inundación en tu local",
                "ruido": "Ruido por encima del límite en tu local: riesgo de multa",
                "humo": "Se detecta humo de tabaco en tu local"}
TEXTO_AJENO = {"fuga": "Posible fuga de agua", "inundacion": "Posible inundación",
               "ruido": "Ruido por encima del límite", "humo": "Humo de tabaco detectado"}

ORDEN_SENSORES = ["temperatura", "caudal", "humedad", "ruido", "calidad_aire"]
TITULOS_SENSOR = {"temperatura": "Temperatura", "caudal": "Caudal", "humedad": "Humedad",
                  "ruido": "Ruido", "calidad_aire": "Calidad del aire"}
DECIMALES = {"ruido": 0, "calidad_aire": 0}
NIVEL_SENSOR = {"normal": "ok", "aviso": "aviso", "critico": "critico"}
DETALLES = {
    "temperatura": {"ok": "Climatización normal", "aviso": "Temperatura elevada", "critico": "¡Riesgo de incendio!"},
    "caudal": {"ok": "Consumo normal", "aviso": "Consumo elevado", "critico": "¡Posible fuga de agua!"},
    "humedad": {"ok": "Ambiente normal", "aviso": "Humedad alta", "critico": "¡Posible inundación!"},
    "ruido": {"ok": "Nivel permitido", "aviso": "Cerca del límite", "critico": "Supera el límite"},
    "calidad_aire": {"ok": "Aire limpio", "aviso": "Partículas elevadas", "critico": "Humo detectado"},
}
GENERICO = {"ok": "Normal", "aviso": "Valor elevado", "critico": "Valor crítico"}
TEXTO_DISPONIBILIDAD = {"disponible": "Disponible", "casi_lleno": "Casi lleno", "lleno": "Lleno",
                        "cerrado": "Cerrado"}
ORDEN_NIVEL = {"critico": 0, "aviso": 1}


def _disponibilidad(actual, maximo):
    if actual >= maximo:
        return "lleno"
    return "casi_lleno" if actual >= maximo * LIMITE_CASI_LLENO else "disponible"


class SensoresControlador:
    def __init__(self, sensores: SensoresModelo, bares: BaresModelo, sesion):
        self.sensores = sensores
        self.bares = bares
        self._sesion = sesion

    @property
    def usuario(self):
        return self._sesion() or {}

    @property
    def rol(self):
        return self.usuario.get("rol")

    # ---------- acceso a datos ----------
    def _registros(self):
        """bar_id -> registro válido (ignora formatos antiguos o incompletos)."""
        try:
            lista = self.sensores.listar()
        except ErrorAlmacenamiento:
            return {}
        return {r["bar_id"]: r for r in lista
                if isinstance(r, dict) and "bar_id" in r and isinstance(r.get("aforo"), dict)
                and isinstance(r.get("sensores"), dict) and isinstance(r.get("alertas"), dict)}

    def _activos(self):
        try:
            return self.bares.listar_activos()
        except ErrorAlmacenamiento:
            return []

    def _visibles(self):
        """Locales cuyos sensores puede ver el rol actual."""
        activos = self._activos()
        if self.rol in ("admin", "autoridad"):
            return activos
        if self.rol == "propietario":
            return [b for b in activos if b["propietario_id"] == self.usuario.get("id")]
        return []

    def titulo_sensor(self, clave):
        return TITULOS_SENSOR.get(clave, clave.replace("_", " ").capitalize())

    def claves_sensores(self):
        """Sensores presentes en los datos (en orden); así un sensor nuevo aparece solo."""
        claves = []
        for r in self._registros().values():
            claves += [k for k in r["sensores"] if k not in claves]
        claves.sort(key=lambda k: ORDEN_SENSORES.index(k) if k in ORDEN_SENSORES else 99)
        return claves or ["temperatura", "caudal"]

    # ---------- estado del simulador ----------
    def estado_simulador(self):
        if not self._activos():
            return {"activo": True, "ultima": None}   # nada que simular
        ultima = self.sensores.ultima_actualizacion()
        activo = ultima is not None and (datetime.now() - ultima).total_seconds() <= DATOS_FRESCOS_SEG
        return {"activo": activo, "ultima": ultima}

    # ---------- indicadores (Admin, Autoridad y propietario de ese local) ----------
    def aforo_de(self, bar_id):
        """(actual, máximo) o None si el rol no puede ver ese local."""
        bar = next((b for b in self._visibles() if b["id"] == bar_id), None)
        r = self._registros().get(bar_id)
        if not bar or not r:
            return None
        return min(r["aforo"].get("actual", 0), bar["capacidad"]), bar["capacidad"]

    def indicadores(self, bar_id):
        bar = next((b for b in self._visibles() if b["id"] == bar_id), None)
        r = self._registros().get(bar_id)
        if not bar or not r:
            return []
        cerrado = bar["estado"] != ABIERTO
        cap = bar["capacidad"]
        actual = 0 if cerrado else min(r["aforo"].get("actual", 0), cap)
        disp = "cerrado" if cerrado else _disponibilidad(actual, cap)
        ind = [{"clave": "aforo", "titulo": "Sensor de distancia (aforo)", "valor": str(actual),
                "unidad": f"/ {cap}", "pct": actual / cap if cap else 0,
                "nivel": {"lleno": "critico", "casi_lleno": "aviso"}.get(disp, "ok"),
                "detalle": f"{TEXTO_DISPONIBILIDAD[disp]} · Entradas {r['aforo'].get('entradas', 0)} "
                           f"· Salidas {r['aforo'].get('salidas', 0)}"}]
        for clave, s in r["sensores"].items():
            try:
                v, tope = float(s["valor"]), float(s.get("max") or 100)
            except (KeyError, TypeError, ValueError):
                continue
            nivel = NIVEL_SENSOR.get(s.get("estado"), "ok")
            ind.append({"clave": clave, "titulo": self.titulo_sensor(clave),
                        "valor": f"{v:.{DECIMALES.get(clave, 1)}f}", "unidad": s.get("unidad", ""),
                        "pct": min(v / tope, 1.0), "nivel": nivel,
                        "detalle": "En reposo (local cerrado)" if cerrado
                        else DETALLES.get(clave, GENERICO)[nivel]})
        return ind

    def panel_global(self):
        """Admin/Autoridad: una fila por cada número de la calle (1-5)."""
        if self.rol not in ("admin", "autoridad"):
            return []
        por_numero = {b["numero"]: b for b in self._activos()}
        alertas = {}
        for a in self.alertas_visibles():
            alertas.setdefault(a["bar_id"], []).append(a)
        return [{"numero": n, "bar": por_numero.get(n),
                 "indicadores": self.indicadores(por_numero[n]["id"]) if n in por_numero else [],
                 "alertas": alertas.get(por_numero[n]["id"], []) if n in por_numero else []}
                for n in NUMEROS]

    def estadisticas(self):
        bares = self._visibles()
        regs = self._registros()
        abiertos = [b for b in bares if b["estado"] == ABIERTO]
        aforo = sum(min(regs[b["id"]]["aforo"].get("actual", 0), b["capacidad"])
                    for b in abiertos if b["id"] in regs)
        capacidad = sum(b["capacidad"] for b in abiertos)
        return {"total": len(bares), "abiertos": len(abiertos), "cerrados": len(bares) - len(abiertos),
                "aforo": aforo, "capacidad": capacidad,
                "ocupacion": round(100 * aforo / capacidad) if capacidad else 0}

    # ---------- vista pública (todos los roles, incluido Vecino) ----------
    def estado_calle(self):
        """Por local: solo datos públicos y si está lleno o disponible. Nada técnico."""
        por_numero = {b["numero"]: b for b in self._activos()}
        regs = self._registros()
        calle = []
        for n in NUMEROS:
            b = por_numero.get(n)
            if b is None:
                calle.append({"numero": n, "bar": None, "disponibilidad": None})
                continue
            publico = {k: b[k] for k in ("id", "numero", "nombre", "estado", "apertura", "cierre")}
            r = regs.get(b["id"])
            if b["estado"] != ABIERTO:
                disp = "cerrado"
            elif r and r.get("abierto"):
                disp = _disponibilidad(r["aforo"].get("actual", 0), b["capacidad"])
            else:
                disp = None   # sin lecturas todavía
            calle.append({"numero": n, "bar": publico, "disponibilidad": disp})
        return calle

    # ---------- alertas ----------
    def alertas_visibles(self):
        """Alertas activas que el rol actual tiene permiso de ver."""
        rol, uid = self.rol, self.usuario.get("id")
        if rol not in ("admin", "autoridad", "propietario", "vecino"):
            return []
        bares = {b["id"]: b for b in self._activos()}
        resultado = []
        for bar_id, r in self._registros().items():
            bar = bares.get(bar_id)
            if not bar or bar["estado"] != ABIERTO:
                continue
            propio = rol == "propietario" and bar["propietario_id"] == uid
            for tipo, info in r["alertas"].items():
                if rol not in VISIBILIDAD.get(tipo, VISIBILIDAD_POR_DEFECTO):
                    continue
                if rol == "propietario" and tipo != "fuego" and not propio:
                    continue  # el propietario solo recibe avisos de su local
                resultado.append(self._alerta(tipo, r, bar, info, propio, rol))
        resultado.sort(key=lambda a: ORDEN_NIVEL[a["nivel"]])
        return resultado

    @staticmethod
    def _alerta(tipo, r, bar, info, propio, rol):
        nombre, n = bar["nombre"], bar["numero"]
        s = r["sensores"].get(SENSOR_DE_ALERTA.get(tipo, ""), {})
        valor = f"{s['valor']:g} {s.get('unidad', '')}".strip() if "valor" in s else ""
        detalle = rol in ("admin", "autoridad") or propio   # ¿puede ver valores exactos?
        if tipo == "fuego":
            if propio:
                msg = f"Temperatura crítica en tu local ({valor}). Evacúa a los clientes y llama al 112."
            elif detalle:
                msg = f"Posible incendio en «{nombre}» (nº {n}): {valor}."
            else:  # vecinos y propietarios de otros locales: sin datos de sensores
                msg = (f"Posible incendio en «{nombre}» (local {n}). Evacúe la zona y "
                       "siga las indicaciones de los servicios de emergencia.")
        elif propio:
            msg = f"{TEXTO_PROPIO.get(tipo, 'Alerta en tu local')} ({valor})."
        else:
            msg = f"{TEXTO_AJENO.get(tipo, 'Alerta')} en «{nombre}» (nº {n}): {valor}."
        return {"clave": f"{bar['id']}:{tipo}:{info.get('desde')}", "tipo": tipo,
                "nivel": "critico" if tipo == "fuego" else "aviso",
                "titulo": TITULOS_ALERTA.get(tipo, f"Alerta: {tipo}"),
                "etiqueta": ETIQUETAS_ALERTA.get(tipo, tipo), "mensaje": msg,
                "bar_id": bar["id"], "numero": n, "nombre": nombre}

    # ---------- pruebas (solo Admin) ----------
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
        if bar["estado"] != ABIERTO:
            return False, "Ese local está cerrado: sus sensores están en reposo."
        try:
            self.sensores.encolar_evento(n, tipo)
        except ErrorAlmacenamiento as e:
            return False, str(e)
        aviso = "" if self.estado_simulador()["activo"] else \
            " Ojo: el simulador no está en marcha, se aplicará cuando lo arranques."
        return True, f"«{TIPOS_EVENTO[tipo]}» enviado al local {n}; se aplica en unos segundos.{aviso}"