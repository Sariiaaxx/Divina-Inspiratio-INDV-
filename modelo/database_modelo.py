"""Capa de conexión centralizada a PostgreSQL (Supabase) con pool y transacciones."""
from contextlib import contextmanager
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import threading

from dotenv import load_dotenv
import psycopg2
from psycopg2 import IntegrityError, OperationalError, pool
from psycopg2.extras import RealDictCursor

RAIZ = Path(__file__).resolve().parent.parent
RUTA_ENV = RAIZ / ".env"
RUTA_SCHEMA = RAIZ / "database" / "schema.sql"

load_dotenv(RUTA_ENV)


class ErrorAlmacenamiento(Exception):
    """Error al leer o escribir en el almacenamiento persistente."""


class ErrorBaseDatos(ErrorAlmacenamiento):
    """Error de conexión o ejecución en PostgreSQL."""


class ErrorIntegridad(ErrorBaseDatos):
    """Violación de restricción UNIQUE, CHECK o FOREIGN KEY."""


def ahora(offset_seg: int = 0) -> str:
    dt = datetime.now() + timedelta(seconds=offset_seg)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def a_fecha(valor) -> datetime | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.replace(tzinfo=None) if valor.tzinfo else valor
    texto = str(valor).strip().replace("Z", "")
    try:
        dt = datetime.fromisoformat(texto)
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
            try:
                return datetime.strptime(texto, fmt)
            except ValueError:
                continue
        return None


def _normalizar_fila(fila: dict | None) -> dict | None:
    if fila is None:
        return None
    salida = {}
    for k, v in fila.items():
        if isinstance(v, datetime):
            salida[k] = v.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(v, date):
            salida[k] = v.strftime("%Y-%m-%d")
        else:
            salida[k] = v
    return salida


def _adaptar_sql(sql: str) -> str:
    """Convierte marcadores '?' fuera de literales de texto a '%s' para psycopg2."""
    resultado = []
    en_comilla = False
    for ch in sql:
        if ch == "'":
            en_comilla = not en_comilla
            resultado.append(ch)
        elif ch == "?" and not en_comilla:
            resultado.append("%s")
        else:
            resultado.append(ch)
    return "".join(resultado)


class BaseDatos:
    def __init__(self, database_url: str | None = None):
        load_dotenv(RUTA_ENV)
        self.url = (database_url or os.environ.get("DATABASE_URL") or "").strip()
        if not self.url or "[PASSWORD]" in self.url or "TU_PASSWORD" in self.url:
            raise ErrorBaseDatos(
                "Configura DATABASE_URL con tu contraseña real de Supabase en el archivo .env "
                "de la raíz del proyecto."
            )
        self._local = threading.local()
        try:
            self._pool = pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=10,
                dsn=self.url,
                connect_timeout=10,
                sslmode="require",
            )
            self._inicializar_esquema()
        except psycopg2.Error as e:
            raise ErrorBaseDatos(f"No se pudo conectar con Supabase PostgreSQL: {e}") from e

    @staticmethod
    def _envolver_error(err: psycopg2.Error) -> ErrorBaseDatos:
        if isinstance(err, IntegrityError):
            return ErrorIntegridad(str(err))
        return ErrorBaseDatos(str(err))

    def _inicializar_esquema(self):
        if not RUTA_SCHEMA.exists():
            raise ErrorBaseDatos(f"No se encontró el esquema SQL en {RUTA_SCHEMA}")
        sql = RUTA_SCHEMA.read_text(encoding="utf-8")
        lineas = [l for l in sql.splitlines() if not l.strip().startswith("--")]
        sentencias = [s.strip() for s in "\n".join(lineas).split(";") if s.strip()]
        with self.transaccion():
            conn = self._local.conn
            with conn.cursor() as cur:
                for sentencia in sentencias:
                    cur.execute(sentencia)

    @contextmanager
    def transaccion(self):
        nivel = getattr(self._local, "nivel", 0)
        if nivel == 0:
            try:
                conn = self._pool.getconn()
                conn.autocommit = False
            except psycopg2.Error as e:
                raise self._envolver_error(e) from e
            self._local.conn = conn
            self._local.nivel = 1
            try:
                yield self
                conn.commit()
            except Exception as e:
                try:
                    conn.rollback()
                except psycopg2.Error:
                    pass
                if isinstance(e, psycopg2.Error):
                    raise self._envolver_error(e) from e
                raise
            finally:
                self._local.nivel = 0
                self._local.conn = None
                self._pool.putconn(conn)
        else:
            conn = self._local.conn
            sp = f"sp_{nivel}"
            self._local.nivel = nivel + 1
            try:
                with conn.cursor() as cur:
                    cur.execute(f"SAVEPOINT {sp}")
                yield self
                with conn.cursor() as cur:
                    cur.execute(f"RELEASE SAVEPOINT {sp}")
            except Exception as e:
                try:
                    with conn.cursor() as cur:
                        cur.execute(f"ROLLBACK TO SAVEPOINT {sp}")
                        cur.execute(f"RELEASE SAVEPOINT {sp}")
                except psycopg2.Error:
                    pass
                if isinstance(e, psycopg2.Error):
                    raise self._envolver_error(e) from e
                raise
            finally:
                self._local.nivel = nivel

    @contextmanager
    def _cursor(self):
        if getattr(self._local, "nivel", 0) > 0:
            with self._local.conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
            return
        conn = None
        try:
            conn = self._pool.getconn()
            conn.autocommit = True
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield cur
        except psycopg2.Error as e:
            raise self._envolver_error(e) from e
        finally:
            if conn is not None:
                self._pool.putconn(conn, close=isinstance(e, OperationalError) if "e" in locals() else False)

    def consultar(self, sql: str, params=()) -> list[dict]:
        q = _adaptar_sql(sql)
        try:
            with self._cursor() as cur:
                cur.execute(q, tuple(params))
                return [_normalizar_fila(dict(r)) for r in cur.fetchall()]
        except psycopg2.Error as e:
            raise self._envolver_error(e) from e

    def uno(self, sql: str, params=()) -> dict | None:
        q = _adaptar_sql(sql)
        try:
            with self._cursor() as cur:
                cur.execute(q, tuple(params))
                fila = cur.fetchone()
                return _normalizar_fila(dict(fila)) if fila is not None else None
        except psycopg2.Error as e:
            raise self._envolver_error(e) from e

    def ejecutar(self, sql: str, params=()) -> int:
        q = _adaptar_sql(sql)
        try:
            with self._cursor() as cur:
                cur.execute(q, tuple(params))
                return cur.rowcount
        except psycopg2.Error as e:
            raise self._envolver_error(e) from e

    def ejecutar_muchos(self, sql: str, seq_params) -> int:
        q = _adaptar_sql(sql)
        datos = [tuple(p) for p in seq_params]
        if not datos:
            return 0
        try:
            with self._cursor() as cur:
                cur.executemany(q, datos)
                return cur.rowcount
        except psycopg2.Error as e:
            raise self._envolver_error(e) from e

    @staticmethod
    def hora(columna: str) -> str:
        return f"date_trunc('hour', {columna})"


_BD_INSTANCIA: BaseDatos | None = None
_BD_LOCK = threading.Lock()


def obtener_bd(database_url: str | None = None) -> BaseDatos:
    global _BD_INSTANCIA
    if database_url is not None:
        return BaseDatos(database_url)
    with _BD_LOCK:
        if _BD_INSTANCIA is None:
            _BD_INSTANCIA = BaseDatos()
        return _BD_INSTANCIA