# PROGRAMA QUE VERIFICA EL ESTADO DE LOS SERVICIOS VIGILADOS Y RECOLECTA LAS METRICAS DEL NODO

import time
import psutil


def verificar_servicios(servicios_vigilados: list[str]) -> dict[str, bool]:
    """Revisa si cada servicio vigilado tiene algun proceso activo (True/False)."""
    servicios_activos = set()

    for proceso in psutil.process_iter(["name", "cmdline"]):
        try:
            nombre = (proceso.info.get("name") or "").lower()
            linea_comandos = " ".join(proceso.info.get("cmdline") or []).lower()

            for servicio in servicios_vigilados:
                s = servicio.lower()
                if s == nombre or f"/{s}" in linea_comandos or linea_comandos.endswith(s):
                    servicios_activos.add(servicio)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return {
        servicio: (servicio in servicios_activos)
        for servicio in servicios_vigilados
    }


def recolectar_metricas(config: dict) -> dict:
    """F1: Recoleccion de uso de CPU, memoria, disco y estado de servicios."""
    uso_cpu = float(psutil.cpu_percent(interval=1))
    uso_memoria = float(psutil.virtual_memory().percent)
    uso_disco = float(psutil.disk_usage("/").percent)
    estado_servicios = verificar_servicios(config["servicios_vigilados"])

    return {
        "nodo_id": config["nodo_id"],
        "marca_tiempo": time.time(),
        "metricas": {
            "cpu": uso_cpu,
            "memoria": uso_memoria,
            "disco": uso_disco,
        },
        "servicios": estado_servicios,
    }
