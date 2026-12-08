# ============================================================
# F4. RECEPCION Y VALIDACION DE LATIDOS UDP
# ------------------------------------------------------------
# Ciclo de vida del servidor UDP (fasciculo 1, Tema 16):
#    socket(SOCK_DGRAM) -> bind() -> recvfrom() -> close()
# Sin listen() ni accept(): en UDP no hay conexiones.
# El latido no recibe respuesta: si se pierde, nadie avisa, y por eso
# F6 cuenta los latidos faltantes para detectar nodos caidos.
# ============================================================

import logging
import socket

from config import TAMANO_MAXIMO_DATAGRAMA, TIEMPO_ESPERA_ESCUCHA
from protocolo import MensajeInvalido, decodificar_json, validar_latido

registro = logging.getLogger("receptor_udp")


def crear_socket_udp(host, puerto):
    servidor_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    servidor_udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor_udp.bind((host, puerto))
    # recvfrom() deja de bloquear cada segundo para poder revisar si hay que detenerse.
    servidor_udp.settimeout(TIEMPO_ESPERA_ESCUCHA)
    return servidor_udp


def atender_latidos(servidor_udp, almacenamiento, evaluador, detener):
    registro.info("Escuchando latidos UDP en %s", servidor_udp.getsockname())
    while not detener.is_set():
        try:
            # recvfrom devuelve los datos Y quien los envio (no hay conexion).
            datos, direccion = servidor_udp.recvfrom(TAMANO_MAXIMO_DATAGRAMA)
        except socket.timeout:
            continue
        except OSError:
            # El socket se cerro mientras se esperaba: el servidor se esta deteniendo.
            break

        try:
            procesar_datagrama(datos, direccion, almacenamiento, evaluador)
        except Exception:
            # Un datagrama problematico no debe tumbar la recepcion de los demas nodos.
            registro.exception("Error al procesar el latido de %s", direccion[0])


def procesar_datagrama(datos, direccion, almacenamiento, evaluador):
    """Devuelve True si el latido se acepto y False si se descarto."""
    ip_origen = direccion[0]
    try:
        latido = decodificar_json(datos)
        validar_latido(latido)
    except MensajeInvalido as error:
        registro.warning("Latido descartado de %s: %s", ip_origen, error)
        return False

    if not almacenamiento.verificar_token(latido["nodo_id"], latido["token"]):
        registro.warning(
            "Latido descartado de %s: token no registrado para '%s'", ip_origen, latido["nodo_id"]
        )
        return False

    evaluador.procesar_latido(latido, ip_origen)
    registro.debug("Latido de %s (%s)", latido["nodo_id"], ip_origen)
    return True
