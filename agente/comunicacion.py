# ENVIO DE LATIDOS UDP (F2) Y EVENTOS CRITICOS TCP CON REINTENTOS Y ACK (F3)

import json
import socket
import time


def enviar_latido_udp(registro: dict, config: dict) -> None:
    """Envia un datagrama UDP liviano sin esperar respuesta."""
    latido = {
        "tipo": "latido",
        "nodo_id": config["nodo_id"],
        "token": config["token"],
        "marca_tiempo": registro["marca_tiempo"],
        "metricas": registro["metricas"],
        "servicios": registro["servicios"],
    }
    datos = json.dumps(latido, ensure_ascii=False).encode("utf-8")

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock_udp:
        sock_udp.sendto(datos, (config["servidor_host"], config["puerto_udp"]))


def _enviar_una_vez_tcp(evento: dict, config: dict) -> dict | None:
    """Abre conexion TCP, envia un evento terminado en '\\n' y lee la respuesta JSON."""
    payload = (json.dumps(evento, ensure_ascii=False) + "\n").encode("utf-8")
    timeout = config["timeout_ack_segundos"]

    with socket.create_connection(
        (config["servidor_host"], config["puerto_tcp"]),
        timeout=timeout,
    ) as sock_tcp:
        sock_tcp.settimeout(timeout)
        sock_tcp.sendall(payload)

        buffer = b""
        while b"\n" not in buffer:
            fragmento = sock_tcp.recv(1024)
            if not fragmento:
                break
            buffer += fragmento

        if not buffer:
            return None

        linea = buffer.split(b"\n", 1)[0]
        return json.loads(linea.decode("utf-8"))


def enviar_evento_tcp_ack(evento: dict, config: dict) -> bool:
    """Envia un evento critico por TCP reintentando con el mismo evento_id hasta recibir ack."""
    for intento in range(1, config["reintentos_tcp"] + 1):
        try:
            respuesta = _enviar_una_vez_tcp(evento, config)
            if isinstance(respuesta, dict):
                tipo_resp = respuesta.get("tipo")
                if tipo_resp == "ack" and respuesta.get("evento_id") == evento["evento_id"]:
                    return True
                if tipo_resp == "error":
                    print(
                        f"[TCP] Evento {evento['evento_id']} rechazado por servidor: "
                        f"{respuesta.get('motivo')} (no se reintenta)"
                    )
                    return False
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            print(
                f"[TCP] Intento {intento} fallido para evento {evento['evento_id']}: {error}"
            )

        if intento < config["reintentos_tcp"]:
            time.sleep(config["espera_reintento_segundos"])

    print(
        f"[TCP] No se recibio ack tras {config['reintentos_tcp']} intentos "
        f"(evento {evento['evento_id']})"
    )
    return False
