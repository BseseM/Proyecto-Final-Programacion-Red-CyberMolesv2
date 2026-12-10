# Base de datos de seguridad de usuarios

import hashlib  # Biblioteca para gestión de funciones hash criptográficas
import hmac     # Biblioteca para firmado de hashes
import secrets  # Biblioteca para generación de numeros aleatorios criptograficamente seguros
import sqlite3  # Biblioteca para generar bases de datos en código
from datetime import datetime  # Biblioteca para gestión de formato de fecha

# Esquema de la base de datos de los usuarios
ESQUEMA_SEGURIDAD = """
CREATE TABLE IF NOT EXISTS credenciales_usuarios (
    usuario       TEXT PRIMARY KEY,
    rol           TEXT NOT NULL,
    hash_password TEXT NOT NULL,
    sal           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tokens_operador (
    token         TEXT PRIMARY KEY,
    nombre        TEXT NOT NULL,
    activo        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS intentos_invalidos (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    registrado_en TEXT NOT NULL,
    canal         TEXT NOT NULL,
    origen        TEXT NOT NULL,
    motivo        TEXT NOT NULL
);
"""

# Genera contraseña hasheada
def hash_password(clave, sal):
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        clave.encode("utf-8"),
        sal.encode("utf-8"),
        100_000,
    )
    return digest.hex()

# Genera instancia de la base de datos
class GestorSeguridad:

    def __init__(self, ruta_db):
        self.ruta_db = ruta_db
        conexion = sqlite3.connect(self.ruta_db, timeout=10)
        conexion.executescript(ESQUEMA_SEGURIDAD)
        conexion.commit()
        conexion.close()
        self.asegurar_credenciales_iniciales()

    def conectar(self):
        conexion = sqlite3.connect(self.ruta_db, timeout=10)
        conexion.row_factory = sqlite3.Row
        return conexion

    def asegurar_credenciales_iniciales(self):
        with self.conectar() as con:
            total_usuarios = con.execute("SELECT COUNT(*) AS c FROM credenciales_usuarios").fetchone()["c"]
            if total_usuarios == 0:
                sal = secrets.token_hex(8)
                con.execute(
                    "INSERT INTO credenciales_usuarios (usuario, rol, hash_password, sal) VALUES (?, ?, ?, ?)",
                    ("admin", "admin", hash_password("admin123", sal), sal),
                )

            total_tokens = con.execute("SELECT COUNT(*) AS c FROM tokens_operador").fetchone()["c"]
            if total_tokens == 0:
                con.execute(
                    "INSERT INTO tokens_operador (token, nombre, activo) VALUES (?, ?, 1)",
                    ("token-operador-dev", "operador-default"),
                )
            con.commit()

    def autenticar_admin(self, usuario, password):
        if not usuario or not password:
            return False
        with self.conectar() as con:
            fila = con.execute(
                "SELECT rol, hash_password, sal FROM credenciales_usuarios WHERE usuario = ?",
                (usuario,),
            ).fetchone()
        if not fila or fila["rol"] != "admin":
            return False
        calculado = hash_password(password, fila["sal"])
        return hmac.compare_digest(calculado, fila["hash_password"])

    def autenticar_operador(self, token):
        if not token:
            return False
        with self.conectar() as con:
            fila = con.execute(
                "SELECT token FROM tokens_operador WHERE token = ? AND activo = 1",
                (token,),
            ).fetchone()
        return fila is not None

    def registrar_intento_invalido(self, canal, origen, motivo):
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._conectar() as con:
            con.execute(
                "INSERT INTO intentos_invalidos (registrado_en, canal, origen, motivo) VALUES (?, ?, ?, ?)",
                (ahora, canal, origen, motivo),
            )
            con.commit()
