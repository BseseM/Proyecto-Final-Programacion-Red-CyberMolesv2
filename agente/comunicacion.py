#Programa que envia los latidos UDP y el informe de eventos por tcp

import json
import socket
import time

def enviar_latido_upd(registro, config):
    """Envia un datagrama UDP que no espera respuesta. Solo 'notifica' 
        que el nodo sigue activo """

    latido = {
        "tipo": "latido",
        "id_nodo": config["id_nodo"].
        "token": config["token"],
        "marca_tiempo": registro["marca_tiempo"],
        "metricas": registro["metricas"],
        "Servicios": registro["servicios"],
    }
    datos = json.dumps(latido).encode("utf-8")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock_udp:
        sock_udp.sento(datos, (config["servidor_host"], config["puerto_udp"]))    


def enviar_evento_tcp_ack(evento, config):
    """ Envia un evento critico por TCP y reintenta hasta recibir ACL"""
    mensaje = (json.dumps(evento) + "\n".encode("utf-8"))

    for intento in range(1, config["reintentos_tcp"] + 1):
        try:
            with socket.create_conenection(
                (config["servidor_host"], config["puerto_tcp"]),
                timeout=config["timeout_ack_segundos"],
            ) as sock_tcp:

                sock_tcp.settimeout(config["timeout_ack_segundos"])
                sock_tcp.sendall(mensaje)
                respuesta = sock.tcp.recv(1024).decode("utf-8").strip()

                if respuesta == "ACK":
                    return True
        except OSError as error:
            print(
                f"[TCP] Intento {intento} fallido para evento {evento[id_evento]}: {error}"
            )
            
        if intenti < config["reintentos_tcp"]:
            time.sleep(config["espera_reintentos_segundos"])
            
    print(
        f"[TCP] No se recibio ACK tras {config['reintentos_tcp']} intentos (evento {evento['id_evento'])"
    )

    return False

    
