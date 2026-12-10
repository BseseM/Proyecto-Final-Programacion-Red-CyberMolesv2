# F11 Y F12. GESTION DE NODOS, UMBRALES, SERVICIOS VIGILADOS Y ORDENES DE CONTROL

import json     # Biblioteca de gestión del formato JSON
import secrets  # Biblioteca para generación de numeros aleatorios criptograficamente seguros
import sqlite3  # Biblioteca para generar bases de datos en código
import uuid     # Biblioteca para generar identificadores únicos
from datetime import datetime   # Biblioteca para gestión de formato de fecha

# Esquema de base de datos de recursos monitoreados
ESQUEMA_CONTROL = """
CREATE TABLE IF NOT EXISTS servicios_vigilados (
    nodo_id    TEXT PRIMARY KEY,
    servicios  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ordenes_control (
    orden_id       TEXT PRIMARY KEY,
    nodo_id        TEXT NOT NULL,
    accion         TEXT NOT NULL,
    parametros     TEXT NOT NULL,
    estado         TEXT NOT NULL DEFAULT 'pendiente',
    resultado      TEXT,
    creada_en      TEXT NOT NULL,
    actualizada_en TEXT NOT NULL
);
"""

# Comandos
ACCIONES_VALIDAS = ("reiniciar_servicio", "aislar_nodo")

# Instancia de la base de datos
class GestorControl:

    def __init__(self, almacenamiento, seguridad):
        self.almacenamiento = almacenamiento
        self.seguridad = seguridad
        conexion = sqlite3.connect(self.almacenamiento.ruta_base_datos, timeout=10)
        conexion.executescript(ESQUEMA_CONTROL)
        conexion.commit()
        conexion.close()

    def conectar(self):
        conexion = sqlite3.connect(self.almacenamiento.ruta_base_datos, timeout=10)
        conexion.row_factory = sqlite3.Row
        return conexion

    def alta_nodo(self, nodo_id):
        token = secrets.token_hex(16)
        self.almacenamiento.registrar_nodo(nodo_id, token)
        return {"nodo_id": nodo_id, "token": token}

    def configurar_nodo(self, nodo_id, umbrales=None, servicios=None):
        umbrales_actualizados = None
        if umbrales:
            umbrales_actualizados = self.almacenamiento.configurar_umbrales(nodo_id, umbrales)

        servicios_actualizados = None
        if servicios is not None:
            limpios = [str(s).strip() for s in servicios if str(s).strip()]
            with self._conectar() as con:
                con.execute(
                    "INSERT OR REPLACE INTO servicios_vigilados (nodo_id, servicios) VALUES (?, ?)",
                    (nodo_id, json.dumps(limpios, ensure_ascii=False)),
                )
                con.commit()
            servicios_actualizados = limpios

        return {
            "nodo_id": nodo_id,
            "umbrales": (
                umbrales_actualizados
                if umbrales_actualizados is not None
                else self.almacenamiento.obtener_umbrales(nodo_id)
            ),
            "servicios_vigilados": (
                servicios_actualizados
                if servicios_actualizados is not None
                else self.obtener_servicios_vigilados(nodo_id)
            ),
        }

    def obtener_servicios_vigilados(self, nodo_id):
        with self._conectar() as con:
            fila = con.execute(
                "SELECT servicios FROM servicios_vigilados WHERE nodo_id = ?",
                (nodo_id,),
            ).fetchone()
        if not fila:
            return ["ssh", "docker"]
        return json.loads(fila["servicios"])

    def crear_orden(self, nodo_id, accion, parametros=None):
        if accion not in ACCIONES_VALIDAS:
            raise ValueError(f"Accion no valida '{accion}'. Usa: {ACCIONES_VALIDAS}")

        orden_id = str(uuid.uuid4())
        ahora = datetime.now().isoformat(timespec="seconds")
        params = parametros or {}

        with self._conectar() as con:
            con.execute(
                """
                INSERT INTO ordenes_control
                (orden_id, nodo_id, accion, parametros, estado, resultado, creada_en, actualizada_en)
                VALUES (?, ?, ?, ?, 'pendiente', NULL, ?, ?)
                """,
                (orden_id, nodo_id, accion, json.dumps(params, ensure_ascii=False), ahora, ahora),
            )
            con.commit()

        return {
            "orden_id": orden_id,
            "nodo_id": nodo_id,
            "accion": accion,
            "parametros": params,
            "estado": "pendiente",
        }

    def obtener_ordenes_pendientes(self, nodo_id):
        with self._conectar() as con:
            filas = con.execute(
                "SELECT orden_id, nodo_id, accion, parametros, estado, creada_en "
                "FROM ordenes_control WHERE nodo_id = ? AND estado = 'pendiente' ORDER BY creada_en ASC",
                (nodo_id,),
            ).fetchall()
        return [
            {
                "orden_id": f["orden_id"],
                "nodo_id": f["nodo_id"],
                "accion": f["accion"],
                "parametros": json.loads(f["parametros"]),
                "estado": f["estado"],
                "creada_en": f["creada_en"],
            }
            for f in filas
        ]

    def reportar_resultado_orden(self, orden_id, exitoso, detalle):
        ahora = datetime.now().isoformat(timespec="seconds")
        nuevo_estado = "completada" if exitoso else "fallida"
        with self._conectar() as con:
            cur = con.execute(
                "UPDATE ordenes_control SET estado = ?, resultado = ?, actualizada_en = ? WHERE orden_id = ?",
                (nuevo_estado, detalle, ahora, orden_id),
            )
            con.commit()
            return cur.rowcount == 1

    def listar_ordenes(self, nodo_id=None):
        consulta = (
            "SELECT orden_id, nodo_id, accion, parametros, estado, resultado, creada_en, actualizada_en "
            "FROM ordenes_control"
        )
        params = []
        if nodo_id:
            consulta += " WHERE nodo_id = ?"
            params.append(nodo_id)
        consulta += " ORDER BY creada_en DESC"

        with self._conectar() as con:
            filas = con.execute(consulta, params).fetchall()
        return [
            {
                "orden_id": f["orden_id"],
                "nodo_id": f["nodo_id"],
                "accion": f["accion"],
                "parametros": json.loads(f["parametros"]),
                "estado": f["estado"],
                "resultado": f["resultado"],
                "creada_en": f["creada_en"],
                "actualizada_en": f["actualizada_en"],
            }
            for f in filas
        ]
