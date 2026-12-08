# ============================================================
# F5. RECEPCION CONCURRENTE DE EVENTOS CRITICOS POR TCP
# ------------------------------------------------------------
# Ciclo de vida del servidor TCP (fasciculo 1, Tema 14):
#    socket() -> bind() -> listen() -> accept() -> recv/send -> close()
# accept() devuelve un socket NUEVO por cliente; ese socket se entrega
# a un pool de hilos para que un agente lento no bloquee a los demas.
#
# Framing por delimitador (fasciculo 1, Tema 15): cada evento es una
# linea JSON terminada en "\n"; se acumula en un buffer hasta tenerla.
# Por cada evento aceptado el servidor responde {"tipo": "ack", ...}.
# ============================================================

import logging
import socket
from concurrent.futures import ThreadPoolExecutor

from config import (
    TAMANO_BLOQUE_TCP,
    TAMANO_MAXIMO_MENSAJE_TCP,
    TIEMPO_ESPERA_CONEXION,
    TIEMPO_ESPERA_ESCUCHA,
)
from protocolo import (
    DELIMITADOR,
    MensajeInvalido,
    codificar_linea,
    crear_ack,
    crear_error,
    decodificar_json,
    validar_evento,
)

registro = logging.getLogger("receptor_tcp")


class MensajeDemasiadoLargo(MensajeInvalido):
    """Llegaron demasiados bytes sin delimitador; se corta la conexion."""


def crear_socket_tcp(host, puerto, backlog):
    servidor_tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    servidor_tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor_tcp.bind((host, puerto))
    servidor_tcp.listen(backlog)
    # accept() deja de bloquear cada segundo para poder revisar si hay que detenerse.
    servidor_tcp.settimeout(TIEMPO_ESPERA_ESCUCHA)
    return servidor_tcp


def atender_eventos(servidor_tcp, almacenamiento, evaluador, detener, hilos):
    registro.info("Escuchando eventos TCP en %s con %d hilos", servidor_tcp.getsockname(), hilos)
    # Al salir del with, el pool espera a que terminen las conexiones en curso.
    with ThreadPoolExecutor(max_workers=hilos, thread_name_prefix="evento") as pool:
        while not detener.is_set():
            try:
                conexion, direccion = servidor_tcp.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            pool.submit(atender_conexion, conexion, direccion, almacenamiento, evaluador)


def atender_conexion(conexion, direccion, almacenamiento, evaluador):
    """Se ejecuta en un hilo del pool: conversa con UN agente."""
    ip_origen = direccion[0]
    with conexion:
        conexion.settimeout(TIEMPO_ESPERA_CONEXION)
        try:
            for linea in leer_lineas(conexion):
                respuesta = procesar_evento(linea, ip_origen, almacenamiento, evaluador)
                conexion.sendall(codificar_linea(respuesta))
        except MensajeDemasiadoLargo as error:
            registro.warning("Conexion de %s cerrada: %s", ip_origen, error)
            conexion.sendall(codificar_linea(crear_error(str(error))))
        except socket.timeout:
            registro.info("Conexion de %s cerrada por inactividad", ip_origen)
        except OSError as error:
            registro.warning("Error de red con %s: %s", ip_origen, error)
        except Exception:
            # Sin este except, el error quedaria oculto dentro del Future del pool.
            registro.exception("Error inesperado atendiendo a %s", ip_origen)


def leer_lineas(conexion):
    """Genera cada mensaje completo (sin el delimitador) hasta que el cliente cierre."""
    # El buffer guarda BYTES, no texto: si un recv() corta a la mitad un
    # caracter de 2 bytes (como la n con tilde), decodificar ese pedazo fallaria.
    buffer = b""
    while True:
        datos = conexion.recv(TAMANO_BLOQUE_TCP)
        if not datos:  # b'' = el cliente cerro la conexion
            return
        buffer += datos
        # Mientras haya un delimitador en el buffer, hay un mensaje COMPLETO.
        while DELIMITADOR in buffer:
            linea, buffer = buffer.split(DELIMITADOR, 1)
            if linea.strip():
                yield linea
        if len(buffer) > TAMANO_MAXIMO_MENSAJE_TCP:
            raise MensajeDemasiadoLargo(
                f"mensaje de mas de {TAMANO_MAXIMO_MENSAJE_TCP} bytes sin delimitador"
            )


def procesar_evento(linea, ip_origen, almacenamiento, evaluador):
    """Valida, guarda y confirma un evento. Devuelve el dict de respuesta."""
    try:
        evento = decodificar_json(linea)
        validar_evento(evento)
    except MensajeInvalido as error:
        registro.warning("Evento rechazado de %s: %s", ip_origen, error)
        return crear_error(str(error))

    if not almacenamiento.verificar_token(evento["nodo_id"], evento["token"]):
        registro.warning(
            "Evento rechazado de %s: token no registrado para '%s'", ip_origen, evento["nodo_id"]
        )
        return crear_error("token no valido para el nodo")

    if almacenamiento.guardar_evento(evento, ip_origen):
        evaluador.procesar_evento(evento)
    else:
        # Es un reintento del agente (se perdio nuestro ACK): ya esta guardado,
        # se confirma otra vez pero sin duplicar la alerta.
        registro.info("Evento repetido %s de %s", evento["evento_id"], evento["nodo_id"])

    return crear_ack(evento["evento_id"])
