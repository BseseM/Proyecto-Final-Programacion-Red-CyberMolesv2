# ============================================================
# F4. RECEPCION Y VALIDACION DE LATIDOS UDP
# ------------------------------------------------------------
# Ciclo de vida del servidor UDP (fasciculo 1):
#     socket(SOCK_DGRAM) -> bind() -> recvfrom() -> close()
# No hay listen() ni accept(): en UDP no existen las conexiones.
#
# El servidor NO responde a los latidos. Si uno se pierde nadie se
# entera; por eso F6 cuenta los latidos que faltan para saber si
# un nodo se cayo.
# ============================================================

import socket

from config import TAMANO_DATAGRAMA
from protocolo import decodificar, validar_latido


def crear_socket_udp(host, puerto):
    servidor_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)  # SOCK_DGRAM = UDP
    servidor_udp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor_udp.bind((host, puerto))
    return servidor_udp


def atender_latidos(servidor_udp, almacenamiento, evaluador):
    """Trabajo del hilo UDP: recibir un datagrama, procesarlo y volver a esperar."""
    print("[UDP] Escuchando latidos en", servidor_udp.getsockname())
    while True:
        try:
            # recvfrom devuelve DOS cosas: los datos Y quien los envio.
            datos, direccion = servidor_udp.recvfrom(TAMANO_DATAGRAMA)
        except OSError:
            break  # el socket se cerro: el servidor se esta deteniendo

        try:
            procesar_latido(datos, direccion[0], almacenamiento, evaluador)
        except Exception as error:
            # Un latido que provoque un error (p. ej. base de datos ocupada)
            # no debe detener la recepcion de los demas nodos.
            print(f"[UDP] Error al procesar el latido de {direccion[0]}: {error}")


def procesar_latido(datos, ip_origen, almacenamiento, evaluador):
    """Valida un datagrama y, si es correcto, lo guarda. Devuelve True si se acepto."""
    latido = decodificar(datos)
    motivo = validar_latido(latido)

    # Solo se acepta el latido si el token corresponde al nodo registrado.
    if motivo is None and not almacenamiento.verificar_token(latido["nodo_id"], latido["token"]):
        motivo = "token no registrado para el nodo"
        # F10: el intento con token falso tambien se guarda, no solo se imprime.
        almacenamiento.registrar_intento_invalido("UDP", ip_origen, f"{motivo} {latido['nodo_id']}")

    if motivo:
        print(f"[UDP] Latido descartado de {ip_origen}: {motivo}")
        return False

    evaluador.procesar_latido(latido, ip_origen)
    return True
