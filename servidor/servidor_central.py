#!/usr/bin/env python3
# ============================================================
# SERVIDOR CENTRAL: RECEPCION, ALERTAS Y ALMACENAMIENTO
# Integrante 2 (F4 a F7)
# ------------------------------------------------------------
# Arranca tres hilos que trabajan al mismo tiempo:
#   1. receptor de latidos UDP                 (F4)
#   2. receptor de eventos TCP con su pool     (F5)
#   3. vigilante de nodos sin respuesta        (F6)
# Todo lo que reciben se guarda en SQLite      (F7).
#
# Uso:  python servidor_central.py     (Ctrl+C para detenerlo)
# ============================================================

import threading
import time

from almacenamiento import Almacenamiento
from config import HOST, PUERTO_TCP_EVENTOS, PUERTO_UDP_LATIDOS, RUTA_BASE_DATOS
from evaluador import EvaluadorAlertas, vigilar_nodos
from receptor_tcp import atender_eventos, crear_socket_tcp
from receptor_udp import atender_latidos, crear_socket_udp


def main():
    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    evaluador = EvaluadorAlertas(almacenamiento)

    servidor_udp = crear_socket_udp(HOST, PUERTO_UDP_LATIDOS)
    servidor_tcp = crear_socket_tcp(HOST, PUERTO_TCP_EVENTOS)

    # daemon=True: los hilos terminan solos cuando termina el programa principal.
    hilos = [
        threading.Thread(target=atender_latidos, args=(servidor_udp, almacenamiento, evaluador), daemon=True),
        threading.Thread(target=atender_eventos, args=(servidor_tcp, almacenamiento, evaluador), daemon=True),
        threading.Thread(target=vigilar_nodos, args=(evaluador,), daemon=True),
    ]
    for hilo in hilos:
        hilo.start()
    print("Servidor central en marcha. Base de datos:", RUTA_BASE_DATOS)
    print("Presione Ctrl+C para detenerlo.")

    try:
        # El hilo principal solo espera el Ctrl+C; el trabajo lo hacen los tres hilos.
        # Se duerme en pasos de 1 s porque en Windows un join() sin limite
        # no deja que Ctrl+C interrumpa el programa.
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDeteniendo el servidor...")
    finally:
        servidor_udp.close()
        servidor_tcp.close()
        print("Servidor central detenido.")


if __name__ == "__main__":
    main()
