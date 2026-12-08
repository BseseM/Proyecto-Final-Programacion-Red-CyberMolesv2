# ============================================================
# F7. ALMACENAMIENTO DE METRICAS, EVENTOS Y ALERTAS (D1 y D2)
# ------------------------------------------------------------
# Base de datos SQLite (modulo sqlite3 de la libreria estandar).
#   D1: tabla nodos (estado y ultimo latido de cada nodo)
#   D2: tablas metricas, eventos y alertas (historial)
# Tambien guarda los tokens de nodo y los umbrales porque F4 y F6
# los necesitan; su alta y edicion corresponden a F10 y F12.
#
# Cada operacion abre su propia conexion: el servidor usa varios
# hilos y una conexion de sqlite3 no debe compartirse entre hilos.
# ============================================================

import hashlib
import hmac
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime

from config import UMBRALES_PREDETERMINADOS

ESTADO_SIN_DATOS = "sin_datos"
ESTADO_EN_LINEA = "en_linea"
ESTADO_SIN_RESPUESTA = "sin_respuesta"

# Fila de umbrales que aplica a todos los nodos sin configuracion propia.
UMBRALES_GLOBALES = "*"

# Una espera mayor evita "database is locked" cuando dos hilos escriben a la vez.
TIEMPO_ESPERA_BLOQUEO = 10
LIMITE_CONSULTA = 100

ESQUEMA = """
CREATE TABLE IF NOT EXISTS nodos (
    nodo_id       TEXT PRIMARY KEY,
    hash_token    TEXT NOT NULL,
    estado        TEXT NOT NULL DEFAULT 'sin_datos',
    ultimo_latido REAL,
    ultima_ip     TEXT,
    servicios     TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS metricas (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    nodo_id             TEXT NOT NULL REFERENCES nodos (nodo_id),
    registrado_en       TEXT NOT NULL,
    marca_tiempo_agente REAL NOT NULL,
    cpu                 REAL NOT NULL,
    memoria             REAL NOT NULL,
    disco               REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos (
    evento_id           TEXT PRIMARY KEY,
    nodo_id             TEXT NOT NULL REFERENCES nodos (nodo_id),
    registrado_en       TEXT NOT NULL,
    marca_tiempo_agente REAL NOT NULL,
    categoria           TEXT NOT NULL,
    detalle             TEXT NOT NULL,
    ip_origen           TEXT
);

CREATE TABLE IF NOT EXISTS alertas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nodo_id       TEXT NOT NULL REFERENCES nodos (nodo_id),
    registrado_en TEXT NOT NULL,
    tipo          TEXT NOT NULL,
    severidad     TEXT NOT NULL,
    mensaje       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS umbrales (
    nodo_id          TEXT PRIMARY KEY,
    cpu_max          REAL NOT NULL,
    memoria_max      REAL NOT NULL,
    disco_max        REAL NOT NULL,
    intervalo_latido REAL NOT NULL,
    latidos_perdidos INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_metricas_nodo_fecha ON metricas (nodo_id, registrado_en);
CREATE INDEX IF NOT EXISTS idx_eventos_nodo_fecha ON eventos (nodo_id, registrado_en);
CREATE INDEX IF NOT EXISTS idx_alertas_nodo_fecha ON alertas (nodo_id, registrado_en);
"""


def fecha_actual():
    """Fecha local en ISO 8601; como texto se ordena y compara cronologicamente."""
    return datetime.now().isoformat(timespec="seconds")


def calcular_hash_token(token):
    # Se guarda el hash y no el token: si alguien copia la base de datos,
    # no obtiene tokens validos para hacerse pasar por un nodo.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Almacenamiento:

    def __init__(self, ruta_base_datos):
        self.ruta_base_datos = ruta_base_datos
        with self._transaccion() as conexion:
            # WAL permite leer (API de consulta) mientras otro hilo escribe.
            conexion.execute("PRAGMA journal_mode = WAL")
            conexion.executescript(ESQUEMA)

    @contextmanager
    def _transaccion(self):
        conexion = sqlite3.connect(self.ruta_base_datos, timeout=TIEMPO_ESPERA_BLOQUEO)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON")
        try:
            # "with conexion" hace commit si todo sale bien y rollback si hay error,
            # pero no cierra la conexion; por eso el close() va en finally.
            with conexion:
                yield conexion
        finally:
            conexion.close()

    # ---------------- nodos y tokens (D1, D4) ----------------

    def registrar_nodo(self, nodo_id, token):
        try:
            with self._transaccion() as conexion:
                conexion.execute(
                    "INSERT INTO nodos (nodo_id, hash_token) VALUES (?, ?)",
                    (nodo_id, calcular_hash_token(token)),
                )
        except sqlite3.IntegrityError as error:
            raise ValueError(f"el nodo '{nodo_id}' ya esta registrado") from error

    def verificar_token(self, nodo_id, token):
        with self._transaccion() as conexion:
            fila = conexion.execute(
                "SELECT hash_token FROM nodos WHERE nodo_id = ?", (nodo_id,)
            ).fetchone()
        if fila is None:
            return False
        # compare_digest tarda lo mismo acierte o falle: no revela pistas por tiempo.
        return hmac.compare_digest(fila["hash_token"], calcular_hash_token(token))

    def guardar_latido(self, latido, ip_origen, recibido_en=None):
        """Actualiza D1 y agrega las metricas a D2. Devuelve el estado anterior del nodo."""
        recibido_en = time.time() if recibido_en is None else recibido_en
        metricas = latido["metricas"]
        with self._transaccion() as conexion:
            fila = conexion.execute(
                "SELECT estado FROM nodos WHERE nodo_id = ?", (latido["nodo_id"],)
            ).fetchone()
            conexion.execute(
                "UPDATE nodos SET estado = ?, ultimo_latido = ?, ultima_ip = ?, servicios = ? "
                "WHERE nodo_id = ?",
                (
                    ESTADO_EN_LINEA,
                    recibido_en,
                    ip_origen,
                    json.dumps(latido.get("servicios", {})),
                    latido["nodo_id"],
                ),
            )
            conexion.execute(
                "INSERT INTO metricas (nodo_id, registrado_en, marca_tiempo_agente, cpu, memoria, disco) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    latido["nodo_id"],
                    fecha_actual(),
                    latido["marca_tiempo"],
                    metricas["cpu"],
                    metricas["memoria"],
                    metricas["disco"],
                ),
            )
        return None if fila is None else fila["estado"]

    def marcar_sin_respuesta(self, nodo_id):
        with self._transaccion() as conexion:
            conexion.execute(
                "UPDATE nodos SET estado = ? WHERE nodo_id = ?", (ESTADO_SIN_RESPUESTA, nodo_id)
            )

    def nodos_en_linea(self):
        """Nodos que ya enviaron latidos y siguen en linea: los que hay que vigilar."""
        with self._transaccion() as conexion:
            filas = conexion.execute(
                "SELECT nodo_id, ultimo_latido FROM nodos WHERE estado = ?", (ESTADO_EN_LINEA,)
            ).fetchall()
        return [dict(fila) for fila in filas]

    def listar_nodos(self):
        with self._transaccion() as conexion:
            filas = conexion.execute(
                "SELECT nodo_id, estado, ultimo_latido, ultima_ip, servicios FROM nodos ORDER BY nodo_id"
            ).fetchall()
        nodos = []
        for fila in filas:
            nodo = dict(fila)
            nodo["servicios"] = json.loads(nodo["servicios"])
            if nodo["ultimo_latido"] is not None:
                nodo["ultimo_latido"] = datetime.fromtimestamp(nodo["ultimo_latido"]).isoformat(
                    timespec="seconds"
                )
            nodos.append(nodo)
        return nodos

    # ---------------- eventos y alertas (D2) ----------------

    def guardar_evento(self, evento, ip_origen):
        """Devuelve True si el evento es nuevo y False si ya estaba guardado."""
        with self._transaccion() as conexion:
            # Si el ACK se perdio, el agente reenvia el mismo evento_id:
            # OR IGNORE evita guardarlo dos veces.
            cursor = conexion.execute(
                "INSERT OR IGNORE INTO eventos "
                "(evento_id, nodo_id, registrado_en, marca_tiempo_agente, categoria, detalle, ip_origen) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    evento["evento_id"],
                    evento["nodo_id"],
                    fecha_actual(),
                    evento["marca_tiempo"],
                    evento["categoria"],
                    json.dumps(evento.get("detalle", {}), ensure_ascii=False),
                    ip_origen,
                ),
            )
        return cursor.rowcount == 1

    def guardar_alerta(self, nodo_id, tipo, severidad, mensaje):
        alerta = {
            "nodo_id": nodo_id,
            "registrado_en": fecha_actual(),
            "tipo": tipo,
            "severidad": severidad,
            "mensaje": mensaje,
        }
        with self._transaccion() as conexion:
            cursor = conexion.execute(
                "INSERT INTO alertas (nodo_id, registrado_en, tipo, severidad, mensaje) "
                "VALUES (:nodo_id, :registrado_en, :tipo, :severidad, :mensaje)",
                alerta,
            )
        alerta["id"] = cursor.lastrowid
        return alerta

    # ---------------- umbrales (D5) ----------------

    def obtener_umbrales(self, nodo_id):
        """Umbrales propios del nodo; si no tiene, los globales; si no hay, los predeterminados."""
        with self._transaccion() as conexion:
            fila = conexion.execute(
                "SELECT cpu_max, memoria_max, disco_max, intervalo_latido, latidos_perdidos "
                "FROM umbrales WHERE nodo_id IN (?, ?) "
                "ORDER BY nodo_id = ? DESC LIMIT 1",
                (nodo_id, UMBRALES_GLOBALES, nodo_id),
            ).fetchone()
        if fila is None:
            return dict(UMBRALES_PREDETERMINADOS)
        return dict(fila)

    def configurar_umbrales(self, nodo_id=UMBRALES_GLOBALES, **cambios):
        """Guarda umbrales para un nodo o, con nodo_id="*", para todos."""
        desconocidos = set(cambios) - set(UMBRALES_PREDETERMINADOS)
        if desconocidos:
            raise ValueError(f"umbrales desconocidos: {', '.join(sorted(desconocidos))}")

        umbrales = self.obtener_umbrales(nodo_id)
        umbrales.update(cambios)
        umbrales["nodo_id"] = nodo_id
        with self._transaccion() as conexion:
            conexion.execute(
                "INSERT OR REPLACE INTO umbrales "
                "(nodo_id, cpu_max, memoria_max, disco_max, intervalo_latido, latidos_perdidos) "
                "VALUES (:nodo_id, :cpu_max, :memoria_max, :disco_max, :intervalo_latido, :latidos_perdidos)",
                umbrales,
            )
        return umbrales

    # ---------------- consultas (para la API REST de F9) ----------------
    # desde / hasta: texto ISO, p. ej. "2026-12-08" o "2026-12-08T15:00:00".
    # desde es inclusivo y hasta es exclusivo ("antes de").

    def consultar_metricas(self, nodo_id=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        filas = self._consultar("metricas", None, nodo_id, None, desde, hasta, limite)
        return [dict(fila) for fila in filas]

    def consultar_eventos(self, nodo_id=None, categoria=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        filas = self._consultar("eventos", "categoria", nodo_id, categoria, desde, hasta, limite)
        eventos = []
        for fila in filas:
            evento = dict(fila)
            evento["detalle"] = json.loads(evento["detalle"])
            eventos.append(evento)
        return eventos

    def consultar_alertas(self, nodo_id=None, tipo=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        filas = self._consultar("alertas", "tipo", nodo_id, tipo, desde, hasta, limite)
        return [dict(fila) for fila in filas]

    def _consultar(self, tabla, columna_tipo, nodo_id, valor_tipo, desde, hasta, limite):
        # tabla y columna_tipo vienen del propio codigo, nunca del usuario;
        # los valores del usuario siempre van como parametros "?" (evita inyeccion SQL).
        condiciones = []
        parametros = []
        if nodo_id is not None:
            condiciones.append("nodo_id = ?")
            parametros.append(nodo_id)
        if valor_tipo is not None:
            condiciones.append(f"{columna_tipo} = ?")
            parametros.append(valor_tipo)
        if desde is not None:
            condiciones.append("registrado_en >= ?")
            parametros.append(desde)
        if hasta is not None:
            condiciones.append("registrado_en < ?")
            parametros.append(hasta)

        consulta = f"SELECT * FROM {tabla}"
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        consulta += " ORDER BY registrado_en DESC, rowid DESC LIMIT ?"
        parametros.append(limite)

        with self._transaccion() as conexion:
            return conexion.execute(consulta, parametros).fetchall()
