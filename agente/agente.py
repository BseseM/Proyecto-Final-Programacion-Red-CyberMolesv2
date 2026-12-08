import psutil
import socket
import os
import re
import time
import uuid
from datetime import datetime, timezone

RUTA_CONFIG = "config_agente.py"
RUTA_ID_NODO = ".id_nodo" # Es el archivo donde se almacema el id unico del nodo creado
                          # este agente es quien crea el id del nodo

#configuracion para el agente al ejecutarse en un nodo
CONFIGURACION_POR_DEFECTO = {
    "token": "CAMBIAR_POR_TOKEN", # Generado por el servidor
    "servidor_host": "IP", 
    "puerto_udp": 5001,
    "puerto_tcp": 5000,
    "intervalo_segundos": 5,
    "servicios_vigilados": ["ssh", "docker"],
    "ruta_log_auth": "/var/log/auth.log",
    "umbral_intentos_fallidos": 3,
    "espera_reintento_regundos": 2,
    "timeout_ack_segundos": 3.0,
}

def obtener_o_crear_id_nodo(ruta_archivo): #ruta_archivo = RUTA_ID_NODO
    """Generar el identificar unico del nodo monitoreado (hostname + sufijo) y guardarlo localmente"""
    if os.path.exist(ruta_archivo): # si ya se creo el id se recupera del archivo
        with open(ruta_archivo, "r", encoding="utf-8") as archivo: # "r" es para leer (read)
            id_guardado = archivo.read().strip()
            if id_guardado:
                return id_guardado

    # si aun no tiene su id generado, se genera y almacena            
    nombre_equipo = socket.gethostname()
    sufijo_unico = uuid.uuid4().hex[:6]
    id_nodo = f"{nombre_equipo}-{sufijo_unico}"

    with open(ruta_archivo, "w", encoding="utf-8") as archivo: # "w" es para escribir (write)
        archivo.write(id_nodo)
    return id_nodo

def cargar_configuracion(ruta_archivo):
    """Cargar la configuracion local del nodo o crea el archivo como plantilla"""
    if not os.path.exist(ruta_archivo): # si no existe el archivo lo crea    
        with open(ruta_archivo, "w", encoding="utf-8") as archivo:
            json.dump(CONFIGURACION_POR_DEFECTO, archivo, indent=4, ensure_ascii=False)
        raise FileNotFoundError(
            f"Se creo {ruta_archivo}. Configurar el token y la IP del servidor antes de ejecutar"
        )
        
    with open(ruta_archivo, "r", encoding="utf-8") as archivo:
        config_archivo = json.load(archivo)

        config = dict(CONFIGURACION_POR_DEFECTO)
        config.update(config_archivo)

        token = (config.get("token") or "").strip()
        if not token or token == "CAMBIAR_POR_TOKEN":
            raise ValueError(f"Configura el token en '{ruta_archivo}''")

        config["token"] = token
        config["id_nodo"] = obtener_o_crear_id_nodo()
        return config

def verificar_servicios(servicios_vigilado):
    return

                           
def obtener_metricas():
    memoria = psutil.virtual_memory().percent
    disco = psutil.disk_usage('/').percent
    cpu =  psutil.cpu_percent(interval=1)

    return (memoria, disco,cpu)


def enviar_latido_udp():
    metricas = obtener_metricas()
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cliente.sendto(metricas.encode*("utf-8"), (HOST, PUERTO))
    
    return
    
def reportes_tcp():
    return

if __name__ == '__main__':
    print(obtener_metricas())
    print(socket.gethostname())


