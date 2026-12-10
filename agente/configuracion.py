# PROGRAMA QUE CARGA LA CONFIGURACION DEL AGENTE Y RESUELVE EL ID DEL NODO

import json
import os
import socket

RUTA_CONFIG = "config_agente.json"
RUTA_ID_NODO = ".id_nodo"

CONFIGURACION_POR_DEFECTO = {
    "nodo_id": "",
    "token": "CAMBIAR_POR_TOKEN_DEL_SERVIDOR",
    "servidor_host": "127.0.0.1",
    "puerto_udp": 5001,
    "puerto_tcp": 5002,
    "intervalo_segundos": 5,
    "servicios_vigilados": ["ssh", "docker"],
    "ruta_log_auth": "/var/log/auth.log",
    "umbral_intentos_fallidos": 3,
    "reintentos_tcp": 3,
    "espera_reintento_segundos": 2,
    "timeout_ack_segundos": 3.0,
    "puerto_rpc_https": 8444,
    "url_rpc_https": "",
    "verificar_tls": False,
    "ruta_cert_servidor": "",
    "simular_ordenes_remotas": True,
}


def obtener_o_crear_id_nodo(configurado: str = "", ruta_archivo: str = RUTA_ID_NODO) -> str:
    """Usa el nodo_id configurado o recupera/genera uno local basado en hostname."""
    if configurado and configurado.strip():
        return configurado.strip()

    if os.path.exists(ruta_archivo):
        with open(ruta_archivo, "r", encoding="utf-8") as archivo:
            id_guardado = archivo.read().strip()
            if id_guardado:
                return id_guardado

    nodo_id = socket.gethostname()
    with open(ruta_archivo, "w", encoding="utf-8") as archivo:
        archivo.write(nodo_id)
    return nodo_id


def cargar_configuracion(ruta_archivo: str = RUTA_CONFIG) -> dict:
    """Carga la configuracion local del nodo o crea un archivo plantilla."""
    if not os.path.exists(ruta_archivo):
        with open(ruta_archivo, "w", encoding="utf-8") as archivo:
            json.dump(CONFIGURACION_POR_DEFECTO, archivo, indent=4, ensure_ascii=False)
        raise FileNotFoundError(
            f"Se creo '{ruta_archivo}'. Configura ahi 'nodo_id', 'token' y 'servidor_host' antes de ejecutar."
        )

    with open(ruta_archivo, "r", encoding="utf-8") as archivo:
        config_archivo = json.load(archivo)

    config = dict(CONFIGURACION_POR_DEFECTO)
    config.update(config_archivo)

    token = (config.get("token") or "").strip()
    if not token or token == "CAMBIAR_POR_TOKEN_DEL_SERVIDOR":
        raise ValueError(f"Configura un 'token' valido en '{ruta_archivo}'.")

    config["token"] = token
    config["nodo_id"] = obtener_o_crear_id_nodo(config.get("nodo_id", ""))
    return config
