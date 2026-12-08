#!/usr/bin/env python3
# ============================================================
# SIMULADOR DE AGENTE (solo para pruebas y demostracion)
# ------------------------------------------------------------
# Envia un latido UDP o un evento TCP con el formato del protocolo,
# sin necesitar psutil ni un nodo real. Tambien sirve de ejemplo
# para el agente de nodo (Integrante 1).
#
# Uso:
#   python simulador_agente.py latido NODO TOKEN [cpu]
#   python simulador_agente.py evento NODO TOKEN servicio_detenido|accesos_fallidos
# ============================================================

import socket
import sys
import time
import uuid

from config import PUERTO_TCP_EVENTOS, PUERTO_UDP_LATIDOS, TAMANO_BLOQUE
from protocolo import CATEGORIAS_EVENTO, DELIMITADOR, codificar, decodificar

SERVIDOR = "localhost"  # o la IP del servidor central
CPU_PREDETERMINADA = 10.0
TIEMPO_ESPERA_ACK = 5
USO = (
    "Uso:\n"
    "  python simulador_agente.py latido NODO TOKEN [cpu]\n"
    "  python simulador_agente.py evento NODO TOKEN " + "|".join(CATEGORIAS_EVENTO)
)


def enviar_latido(nodo_id, token, cpu):
    latido = {
        "tipo": "latido",
        "nodo_id": nodo_id,
        "token": token,
        "marca_tiempo": time.time(),
        "metricas": {"cpu": cpu, "memoria": 40.0, "disco": 50.0},
        "servicios": {"ssh": True},
    }
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    # En UDP no hay connect(): cada datagrama lleva su destino.
    # El "\n" que agrega codificar() no estorba: json.loads lo ignora.
    cliente.sendto(codificar(latido), (SERVIDOR, PUERTO_UDP_LATIDOS))
    cliente.close()
    print("Latido enviado (UDP no confirma la entrega).")


def enviar_evento(nodo_id, token, categoria):
    evento = {
        "tipo": "evento",
        # Identificador unico: si el agente reintenta, debe usar el mismo.
        "evento_id": str(uuid.uuid4()),
        "nodo_id": nodo_id,
        "token": token,
        "marca_tiempo": time.time(),
        "categoria": categoria,
        "detalle": {"origen": "simulador"},
    }
    cliente = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Si el servidor no contesta en 5 s, recv() lanza socket.timeout.
    cliente.settimeout(TIEMPO_ESPERA_ACK)
    try:
        cliente.connect((SERVIDOR, PUERTO_TCP_EVENTOS))
        cliente.sendall(codificar(evento))

        # La respuesta tambien termina en "\n": se acumula hasta tenerla completa.
        buffer = b""
        while DELIMITADOR not in buffer:
            datos = cliente.recv(TAMANO_BLOQUE)
            if not datos:
                break  # el servidor cerro sin responder
            buffer += datos
        linea = buffer.split(DELIMITADOR, 1)[0]
        print("Respuesta del servidor:", decodificar(linea))
    except OSError as error:  # incluye conexion rechazada y socket.timeout
        print("No se recibio confirmacion:", error)
    finally:
        cliente.close()


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("latido", "evento"):
        sys.exit(USO)
    accion, nodo_id, token = sys.argv[1], sys.argv[2], sys.argv[3]

    if accion == "latido":
        cpu = float(sys.argv[4]) if len(sys.argv) > 4 else CPU_PREDETERMINADA
        enviar_latido(nodo_id, token, cpu)
    elif len(sys.argv) > 4 and sys.argv[4] in CATEGORIAS_EVENTO:
        enviar_evento(nodo_id, token, sys.argv[4])
    else:
        sys.exit(USO)


if __name__ == "__main__":
    main()
