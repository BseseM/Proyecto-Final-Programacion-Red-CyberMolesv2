#!/usr/bin/env python3
# ============================================================
# SERVIDOR CENTRAL: RECEPCION, ALERTAS Y ALMACENAMIENTO
# Integrante 2 (F4 a F7)
# ------------------------------------------------------------
# Arranca tres hilos que trabajan al mismo tiempo:
#   1. receptor de latidos UDP              (F4)
#   2. receptor de eventos TCP + su pool    (F5)
#   3. vigilante de nodos sin respuesta     (F6)
# Todo lo que reciben se guarda en SQLite   (F7).
#
# Uso:  python servidor_central.py     (Ctrl+C para detener)
# ============================================================

import logging
import threading

from almacenamiento import Almacenamiento
from config import (
    BACKLOG_TCP,
    HILOS_POOL_TCP,
    HOST_ESCUCHA,
    PERIODO_REVISION_NODOS,
    PUERTO_TCP_EVENTOS,
    PUERTO_UDP_LATIDOS,
    RUTA_BASE_DATOS,
)
from evaluador import EvaluadorAlertas, vigilar_nodos
from receptor_tcp import atender_eventos, crear_socket_tcp
from receptor_udp import atender_latidos, crear_socket_udp

registro = logging.getLogger("servidor_central")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )

    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    evaluador = EvaluadorAlertas(almacenamiento)
    # Una sola senal compartida: al activarla, los tres hilos terminan su ciclo.
    detener = threading.Event()

    servidor_udp = crear_socket_udp(HOST_ESCUCHA, PUERTO_UDP_LATIDOS)
    servidor_tcp = crear_socket_tcp(HOST_ESCUCHA, PUERTO_TCP_EVENTOS, BACKLOG_TCP)

    hilos = [
        threading.Thread(
            target=atender_latidos,
            args=(servidor_udp, almacenamiento, evaluador, detener),
            name="latidos-udp",
        ),
        threading.Thread(
            target=atender_eventos,
            args=(servidor_tcp, almacenamiento, evaluador, detener, HILOS_POOL_TCP),
            name="eventos-tcp",
        ),
        threading.Thread(
            target=vigilar_nodos,
            args=(evaluador, detener, PERIODO_REVISION_NODOS),
            name="vigilante",
        ),
    ]
    for hilo in hilos:
        hilo.start()
    registro.info("Servidor central en marcha. Base de datos: %s", RUTA_BASE_DATOS)

    try:
        # join() con tiempo limite deja que Ctrl+C llegue al hilo principal.
        while any(hilo.is_alive() for hilo in hilos):
            for hilo in hilos:
                hilo.join(timeout=1)
    except KeyboardInterrupt:
        registro.info("Deteniendo el servidor...")
    finally:
        detener.set()
        for hilo in hilos:
            hilo.join()
        servidor_udp.close()
        servidor_tcp.close()
        registro.info("Servidor central detenido.")


if __name__ == "__main__":
    main()
