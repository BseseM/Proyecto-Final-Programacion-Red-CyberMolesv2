#!/usr/bin/env python3
# ============================================================
# SIMULADOR DE AGENTE (solo para pruebas y demostracion)
# ------------------------------------------------------------
# Envia latidos UDP y eventos TCP con el formato del protocolo,
# sin necesitar psutil ni un nodo real. Tambien sirve de ejemplo
# para el agente de nodo (Integrante 1).
#
# Uso:
#   python simulador_agente.py NODO TOKEN latido --cpu 95 --repetir 3
#   python simulador_agente.py NODO TOKEN evento accesos_fallidos
# ============================================================

import argparse
import socket
import time
import uuid

from config import PUERTO_TCP_EVENTOS, PUERTO_UDP_LATIDOS, TAMANO_BLOQUE_TCP
from protocolo import (
    CATEGORIAS_EVENTO,
    DELIMITADOR,
    TIPO_ACK,
    TIPO_EVENTO,
    TIPO_LATIDO,
    codificar_linea,
    decodificar_json,
)

INTERVALO_LATIDO = 5
REINTENTOS_EVENTO = 3
ESPERA_ENTRE_REINTENTOS = 2
TIEMPO_ESPERA_ACK = 5


def leer_argumentos():
    analizador = argparse.ArgumentParser(description="Simulador de agente de nodo")
    analizador.add_argument("nodo_id")
    analizador.add_argument("token")
    analizador.add_argument("--servidor", default="localhost", help="IP del servidor central")
    subcomandos = analizador.add_subparsers(dest="accion", required=True)

    latido = subcomandos.add_parser("latido", help="enviar latidos UDP")
    latido.add_argument("--cpu", type=float, default=10.0)
    latido.add_argument("--memoria", type=float, default=40.0)
    latido.add_argument("--disco", type=float, default=50.0)
    latido.add_argument("--repetir", type=int, default=1, help="cuantos latidos enviar")

    evento = subcomandos.add_parser("evento", help="enviar un evento critico TCP")
    evento.add_argument("categoria", choices=sorted(CATEGORIAS_EVENTO))
    return analizador.parse_args()


def enviar_latidos(argumentos):
    destino = (argumentos.servidor, PUERTO_UDP_LATIDOS)
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for numero in range(1, argumentos.repetir + 1):
        latido = {
            "tipo": TIPO_LATIDO,
            "nodo_id": argumentos.nodo_id,
            "token": argumentos.token,
            "marca_tiempo": time.time(),
            "metricas": {
                "cpu": argumentos.cpu,
                "memoria": argumentos.memoria,
                "disco": argumentos.disco,
            },
            "servicios": {"ssh": True},
        }
        # En UDP cada datagrama es un mensaje: no hace falta delimitador.
        cliente.sendto(codificar_linea(latido).rstrip(DELIMITADOR), destino)
        print(f"Latido {numero}/{argumentos.repetir} enviado a {destino}")
        if numero < argumentos.repetir:
            time.sleep(INTERVALO_LATIDO)
    cliente.close()


def enviar_evento(argumentos):
    evento = {
        "tipo": TIPO_EVENTO,
        # El mismo evento_id en cada reintento permite al servidor no duplicarlo.
        "evento_id": str(uuid.uuid4()),
        "nodo_id": argumentos.nodo_id,
        "token": argumentos.token,
        "marca_tiempo": time.time(),
        "categoria": argumentos.categoria,
        "detalle": {"origen": "simulador"},
    }
    for intento in range(1, REINTENTOS_EVENTO + 1):
        try:
            respuesta = enviar_y_esperar_respuesta(argumentos.servidor, evento)
        except OSError as error:
            print(f"Intento {intento}: sin confirmacion ({error})")
            time.sleep(ESPERA_ENTRE_REINTENTOS)
            continue

        if respuesta.get("tipo") == TIPO_ACK:
            print("ACK recibido:", respuesta)
        else:
            # Un error de validacion no se arregla reintentando.
            print("El servidor rechazo el evento:", respuesta)
        return
    print("No se obtuvo ACK despues de", REINTENTOS_EVENTO, "intentos")


def enviar_y_esperar_respuesta(ip_servidor, evento):
    with socket.create_connection((ip_servidor, PUERTO_TCP_EVENTOS), timeout=TIEMPO_ESPERA_ACK) as cliente:
        cliente.sendall(codificar_linea(evento))
        buffer = b""
        while DELIMITADOR not in buffer:
            datos = cliente.recv(TAMANO_BLOQUE_TCP)
            if not datos:
                raise ConnectionError("el servidor cerro la conexion sin responder")
            buffer += datos
    linea, _ = buffer.split(DELIMITADOR, 1)
    return decodificar_json(linea)


def main():
    argumentos = leer_argumentos()
    if argumentos.accion == "latido":
        enviar_latidos(argumentos)
    else:
        enviar_evento(argumentos)


if __name__ == "__main__":
    main()
