# ============================================================
# F7. ALMACENAMIENTO DE METRICAS, EVENTOS Y ALERTAS
# ------------------------------------------------------------
# Base de datos SQLite (modulo sqlite3, viene con Python).
# Almacenes del DFD de nivel 1:
#   D1 "Nodos y metricas"
#       tabla nodos    -> estado y ultimo latido de cada nodo
#       tabla metricas -> historial de CPU, memoria y disco
#   D2 "Eventos y alertas"
#       tabla eventos  -> eventos criticos reportados por TCP
#       tabla alertas  -> alertas generadas por F6
#   D5 "Configuracion y umbrales"
#       tabla umbrales -> limites propios de cada nodo
#   D4 "Credenciales y tokens" (de Javier, F10)
#       tabla intentos_invalidos -> latidos y eventos con token falso
#       (la misma tabla donde Javier guarda los intentos de REST y XML-RPC)
# El hash del token del nodo (que en el DFD pertenece a D4) se guarda
# en la tabla nodos porque F4 y F5 lo necesitan para validar; su alta
# formal y el resto de D4 corresponden a F10 y F12 (Integrante 3).
#
# Cada metodo abre y cierra su propia conexion porque el servidor
# usa varios hilos, y una conexion de sqlite3 no debe compartirse
# entre hilos.
# ============================================================

import hashlib
import json
import sqlite3
import time
from datetime import datetime

from config import UMBRALES_PREDETERMINADOS

ESTADO_SIN_DATOS = "sin_datos"          # registrado, pero aun no envia latidos
ESTADO_EN_LINEA = "en_linea"
ESTADO_SIN_RESPUESTA = "sin_respuesta"

# Si dos hilos escriben a la vez, el segundo espera hasta 10 s en lugar
# de fallar con "database is locked".
TIEMPO_ESPERA_BLOQUEO = 10

# Maximo de filas que devuelve una consulta si no se indica otro limite.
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
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nodo_id       TEXT NOT NULL,
    registrado_en TEXT NOT NULL,
    cpu           REAL NOT NULL,
    memoria       REAL NOT NULL,
    disco         REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS eventos (
    evento_id     TEXT PRIMARY KEY,
    nodo_id       TEXT NOT NULL,
    registrado_en TEXT NOT NULL,
    categoria     TEXT NOT NULL,
    detalle       TEXT NOT NULL,
    ip_origen     TEXT
);

CREATE TABLE IF NOT EXISTS alertas (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nodo_id       TEXT NOT NULL,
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

CREATE TABLE IF NOT EXISTS intentos_invalidos (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    registrado_en TEXT NOT NULL,
    canal         TEXT NOT NULL,
    origen        TEXT NOT NULL,
    motivo        TEXT NOT NULL
);
"""


def fecha_actual():
    """Fecha y hora local como texto, p. ej. "2026-12-08T15:30:00".

    En este formato el texto se ordena igual que las fechas, asi que
    las consultas por rango pueden compararlo con >= y <.
    """
    return datetime.now().isoformat(timespec="seconds")


def calcular_hash(token):
    # Se guarda el hash SHA-256 y no el token: si alguien copia la base de
    # datos, no obtiene tokens validos para hacerse pasar por un nodo.
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Almacenamiento:

    def __init__(self, ruta_base_datos):
        self.ruta_base_datos = ruta_base_datos
        conexion = sqlite3.connect(self.ruta_base_datos)
        conexion.executescript(ESQUEMA)  # crea las tablas si no existen
        conexion.close()

    # ---------------- funciones base ----------------
    # Todas las consultas pasan por aqui; los valores siempre van como
    # parametros "?" y nunca pegados al texto SQL (evita inyeccion SQL).

    def _leer(self, consulta, parametros=()):
        """Ejecuta un SELECT y devuelve las filas como lista de diccionarios."""
        conexion = sqlite3.connect(self.ruta_base_datos, timeout=TIEMPO_ESPERA_BLOQUEO)
        conexion.row_factory = sqlite3.Row  # permite fila["columna"]
        try:
            filas = conexion.execute(consulta, parametros).fetchall()
        finally:
            conexion.close()
        return [dict(fila) for fila in filas]

    def _escribir(self, consulta, parametros=()):
        """Ejecuta un INSERT/UPDATE, lo confirma y devuelve cuantas filas cambiaron."""
        conexion = sqlite3.connect(self.ruta_base_datos, timeout=TIEMPO_ESPERA_BLOQUEO)
        try:
            cursor = conexion.execute(consulta, parametros)
            conexion.commit()
            return cursor.rowcount
        finally:
            conexion.close()

    # ---------------- nodos y metricas (D1) ----------------

    def registrar_nodo(self, nodo_id, token):
        try:
            self._escribir(
                "INSERT INTO nodos (nodo_id, hash_token) VALUES (?, ?)",
                (nodo_id, calcular_hash(token)),
            )
        except sqlite3.IntegrityError:
            # nodo_id es PRIMARY KEY: no puede repetirse.
            raise ValueError(f"el nodo '{nodo_id}' ya esta registrado")

    def verificar_token(self, nodo_id, token):
        filas = self._leer(
            "SELECT nodo_id FROM nodos WHERE nodo_id = ? AND hash_token = ?",
            (nodo_id, calcular_hash(token)),
        )
        return len(filas) == 1

    def registrar_intento_invalido(self, canal, origen, motivo):
        """Guarda un latido o evento con token falso (F10). canal es "UDP" o "TCP"."""
        # Misma tabla y columnas que usa seguridad.py de Javier, asi el operador
        # ve en un solo lugar los intentos de UDP, TCP, REST y XML-RPC.
        self._escribir(
            "INSERT INTO intentos_invalidos (registrado_en, canal, origen, motivo) VALUES (?, ?, ?, ?)",
            (fecha_actual(), canal, origen, motivo),
        )

    def obtener_estado(self, nodo_id):
        filas = self._leer("SELECT estado FROM nodos WHERE nodo_id = ?", (nodo_id,))
        return filas[0]["estado"] if filas else None

    def guardar_latido(self, latido, ip_origen):
        """Actualiza el ultimo latido del nodo y agrega sus metricas al historial (ambos en D1)."""
        self._escribir(
            "UPDATE nodos SET estado = ?, ultimo_latido = ?, ultima_ip = ?, servicios = ? "
            "WHERE nodo_id = ?",
            (
                ESTADO_EN_LINEA,
                # Se usa la hora del servidor y no la del agente: si el reloj
                # del nodo esta mal, el calculo de "sin respuesta" seguiria bien.
                time.time(),
                ip_origen,
                json.dumps(latido.get("servicios", {})),
                latido["nodo_id"],
            ),
        )
        metricas = latido["metricas"]
        self._escribir(
            "INSERT INTO metricas (nodo_id, registrado_en, cpu, memoria, disco) "
            "VALUES (?, ?, ?, ?, ?)",
            (latido["nodo_id"], fecha_actual(), metricas["cpu"], metricas["memoria"], metricas["disco"]),
        )

    def marcar_sin_respuesta(self, nodo_id):
        self._escribir("UPDATE nodos SET estado = ? WHERE nodo_id = ?", (ESTADO_SIN_RESPUESTA, nodo_id))

    def nodos_en_linea(self):
        """Nodos que estan enviando latidos: son los que F6 debe vigilar."""
        return self._leer(
            "SELECT nodo_id, ultimo_latido FROM nodos WHERE estado = ?", (ESTADO_EN_LINEA,)
        )

    def listar_nodos(self):
        """Todos los nodos con su estado, listos para mostrarse (F9)."""
        nodos = self._leer(
            "SELECT nodo_id, estado, ultimo_latido, ultima_ip, servicios FROM nodos ORDER BY nodo_id"
        )
        for nodo in nodos:
            nodo["servicios"] = json.loads(nodo["servicios"])
            # ultimo_latido se guarda en segundos (para poder restar);
            # aqui se convierte a fecha legible.
            if nodo["ultimo_latido"] is not None:
                fecha = datetime.fromtimestamp(nodo["ultimo_latido"])
                nodo["ultimo_latido"] = fecha.isoformat(timespec="seconds")
        return nodos

    # ---------------- eventos y alertas (D2) ----------------

    def guardar_evento(self, evento, ip_origen):
        """Devuelve True si el evento es nuevo y False si ya estaba guardado."""
        # evento_id es PRIMARY KEY. Si el agente reenvia el mismo evento,
        # "OR IGNORE" no lo inserta otra vez y no cambia ninguna fila.
        filas_insertadas = self._escribir(
            "INSERT OR IGNORE INTO eventos (evento_id, nodo_id, registrado_en, categoria, detalle, ip_origen) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                evento["evento_id"],
                evento["nodo_id"],
                fecha_actual(),
                evento["categoria"],
                json.dumps(evento.get("detalle", {}), ensure_ascii=False),
                ip_origen,
            ),
        )
        return filas_insertadas == 1

    def guardar_alerta(self, nodo_id, tipo, severidad, mensaje):
        alerta = {
            "nodo_id": nodo_id,
            "registrado_en": fecha_actual(),
            "tipo": tipo,
            "severidad": severidad,
            "mensaje": mensaje,
        }
        self._escribir(
            "INSERT INTO alertas (nodo_id, registrado_en, tipo, severidad, mensaje) VALUES (?, ?, ?, ?, ?)",
            (nodo_id, alerta["registrado_en"], tipo, severidad, mensaje),
        )
        return alerta

    # ---------------- umbrales (D5) ----------------

    def obtener_umbrales(self, nodo_id):
        """Umbrales del nodo; si no tiene, los predeterminados de config.py."""
        filas = self._leer(
            "SELECT cpu_max, memoria_max, disco_max, intervalo_latido, latidos_perdidos "
            "FROM umbrales WHERE nodo_id = ?",
            (nodo_id,),
        )
        if filas:
            return filas[0]
        return dict(UMBRALES_PREDETERMINADOS)  # copia, para no modificar la constante

    def configurar_umbrales(self, nodo_id, cambios):
        """Cambia algunos umbrales de un nodo, p. ej. {"cpu_max": 80}. F12 debe usar este metodo."""
        for clave in cambios:
            if clave not in UMBRALES_PREDETERMINADOS:
                raise ValueError(f"umbral desconocido: {clave}")

        umbrales = self.obtener_umbrales(nodo_id)
        umbrales.update(cambios)
        # INSERT OR REPLACE: crea la fila del nodo o reemplaza la que ya tenia.
        self._escribir(
            "INSERT OR REPLACE INTO umbrales "
            "(nodo_id, cpu_max, memoria_max, disco_max, intervalo_latido, latidos_perdidos) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                nodo_id,
                umbrales["cpu_max"],
                umbrales["memoria_max"],
                umbrales["disco_max"],
                umbrales["intervalo_latido"],
                umbrales["latidos_perdidos"],
            ),
        )
        return umbrales

    # ---------------- consultas por nodo, tipo y fecha ----------------
    # desde y hasta son fechas en texto: "2026-12-08" o "2026-12-08T15:00:00".
    # desde incluye esa fecha; hasta es "antes de" esa fecha.

    def consultar_metricas(self, nodo_id=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        return self._consultar_historial("metricas", None, nodo_id, None, desde, hasta, limite)

    def consultar_eventos(self, nodo_id=None, categoria=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        eventos = self._consultar_historial("eventos", "categoria", nodo_id, categoria, desde, hasta, limite)
        for evento in eventos:
            evento["detalle"] = json.loads(evento["detalle"])  # texto JSON -> dict
        return eventos

    def consultar_alertas(self, nodo_id=None, tipo=None, desde=None, hasta=None, limite=LIMITE_CONSULTA):
        return self._consultar_historial("alertas", "tipo", nodo_id, tipo, desde, hasta, limite)

    def _consultar_historial(self, tabla, columna_tipo, nodo_id, valor_tipo, desde, hasta, limite):
        """Arma un SELECT con solo los filtros que se pidieron (los None se ignoran)."""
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

        # tabla y columna_tipo los escribe este mismo archivo, nunca el usuario,
        # por eso se pueden pegar al texto; los valores del usuario van como "?".
        consulta = f"SELECT * FROM {tabla}"
        if condiciones:
            consulta += " WHERE " + " AND ".join(condiciones)
        # Lo mas reciente primero (rowid desempata registros del mismo segundo).
        consulta += " ORDER BY registrado_en DESC, rowid DESC LIMIT ?"
        parametros.append(limite)
        return self._leer(consulta, parametros)
