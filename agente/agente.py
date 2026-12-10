# PROGRAMA PRINCIPAL QUE EJECUTA AL AGENTE, LLAMANDO A FUNCIONES DE LOS PROGRAMAS AUXILIARES

import time

from comunicacion import enviar_evento_tcp_ack, enviar_latido_udp
from configuracion import cargar_configuracion
from control_remoto import procesar_ordenes_remotas
from eventos import MonitorLogAutenticacion, detectar_eventos_servicios
from recolector import recolectar_metricas


def ejecutar_agente() -> None:
    config = cargar_configuracion()
    monitor_auth = MonitorLogAutenticacion(config["ruta_log_auth"])
    servicios_anteriores: dict[str, bool] = {}

    print(
        f"Agente iniciado | Nodo: {config['nodo_id']} | Destino: {config['servidor_host']} "
        f"(UDP:{config['puerto_udp']}, TCP:{config['puerto_tcp']})"
    )

    while True:
        registro = recolectar_metricas(config)
        enviar_latido_udp(registro, config)

        eventos_criticos = detectar_eventos_servicios(
            registro["servicios"],
            servicios_anteriores,
            config,
        )

        evento_auth = monitor_auth.revisar_intentos_fallidos(config)
        if evento_auth:
            eventos_criticos.append(evento_auth)

        for evento in eventos_criticos:
            enviar_evento_tcp_ack(evento, config)

        servicios_anteriores = registro["servicios"]

        espera = max(0.0, config["intervalo_segundos"] - 1)
        time.sleep(espera)

        procesar_ordenes_remotas(config)
        
if __name__ == "__main__":
    ejecutar_agente()
