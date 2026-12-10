# ============================================================
# F5. RECEPCION CONCURRENTE DE EVENTOS CRITICOS POR TCP
# ------------------------------------------------------------
# Ciclo de vida del servidor TCP (fasciculo 1):
#     socket() -> bind() -> listen() -> accept() -> recv/send -> close()
#
# accept() devuelve un socket NUEVO por cada agente. Ese socket se
# entrega a un pool de hilos (ThreadPoolExecutor) para atender a
# varios agentes al mismo tiempo: si uno es lento, los demas no
# tienen que esperarlo.
#
# Framing con delimitador (fasciculo 1): cada evento es una linea
# JSON que termina en "\n". Lo recibido se acumula en un buffer
# hasta tener la linea completa. A cada evento se responde con un
# ACK o con un error, tambien en una linea JSON.
# ============================================================

import socket
from concurrent.futures import ThreadPoolExecutor

from config import CONEXIONES_EN_ESPERA, HILOS_POOL, TAMANO_BLOQUE, TAMANO_MAXIMO_MENSAJE, TIEMPO_ESPERA_CONEXION
from protocolo import DELIMITADOR, codificar, decodificar, validar_evento


def crear_socket_tcp(host, puerto):
    servidor_tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)  # SOCK_STREAM = TCP
    servidor_tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    servidor_tcp.bind((host, puerto))
    servidor_tcp.listen(CONEXIONES_EN_ESPERA)
    return servidor_tcp


def atender_eventos(servidor_tcp, almacenamiento, evaluador):
    """Trabajo del hilo TCP: aceptar conexiones y pasarlas al pool de hilos."""
    print("[TCP] Escuchando eventos en", servidor_tcp.getsockname())
    with ThreadPoolExecutor(max_workers=HILOS_POOL) as pool:
        while True:
            try:
                conexion, direccion = servidor_tcp.accept()
            except OSError:
                break  # el socket se cerro: el servidor se esta deteniendo
            # submit() no espera a que termine: este hilo vuelve de
            # inmediato a accept() mientras un hilo del pool atiende al agente.
            pool.submit(atender_conexion, conexion, direccion[0], almacenamiento, evaluador)


def atender_conexion(conexion, ip_origen, almacenamiento, evaluador):
    """Corre en un hilo del pool: recibe los eventos de UN agente hasta que cierre."""
    conexion.settimeout(TIEMPO_ESPERA_CONEXION)
    # El buffer guarda bytes y no texto: si un recv() corta a la mitad una
    # letra de 2 bytes (como la n con tilde), decodificar ese pedazo fallaria.
    # Por eso se decodifica hasta tener la linea completa.
    buffer = b""
    try:
        while True:
            datos = conexion.recv(TAMANO_BLOQUE)
            if not datos:  # el agente cerro la conexion
                break
            buffer += datos

            # Mientras haya un delimitador en el buffer, hay un mensaje COMPLETO.
            while DELIMITADOR in buffer:
                linea, buffer = buffer.split(DELIMITADOR, 1)
                respuesta = procesar_evento(linea, ip_origen, almacenamiento, evaluador)
                conexion.sendall(codificar(respuesta))

            if len(buffer) > TAMANO_MAXIMO_MENSAJE:
                conexion.sendall(codificar({"tipo": "error", "motivo": "mensaje demasiado largo"}))
                break
    except socket.timeout:
        print(f"[TCP] Conexion de {ip_origen} cerrada por inactividad")
    except Exception as error:
        # Sin este except, el error quedaria escondido dentro del pool
        # y nunca se veria en la terminal.
        print(f"[TCP] Error con {ip_origen}: {error}")
    finally:
        conexion.close()


def procesar_evento(linea, ip_origen, almacenamiento, evaluador):
    """Valida y guarda un evento. Devuelve la respuesta para el agente (ACK o error)."""
    evento = decodificar(linea)
    motivo = validar_evento(evento)

    if motivo is None and not almacenamiento.verificar_token(evento["nodo_id"], evento["token"]):
        motivo = "token no valido para el nodo"
        # F10: el intento con token falso tambien se guarda, no solo se imprime.
        almacenamiento.registrar_intento_invalido("TCP", ip_origen, f"{motivo} {evento['nodo_id']}")

    if motivo:
        print(f"[TCP] Evento rechazado de {ip_origen}: {motivo}")
        return {"tipo": "error", "motivo": motivo}

    if almacenamiento.guardar_evento(evento, ip_origen):
        evaluador.procesar_evento(evento)
    else:
        # El agente reenvio un evento que ya teniamos (se le perdio el ACK).
        # Se confirma otra vez, pero sin guardarlo ni alertar dos veces.
        print(f"[TCP] Evento repetido {evento['evento_id']} de {evento['nodo_id']}")

    return {"tipo": "ack", "evento_id": evento["evento_id"]}
