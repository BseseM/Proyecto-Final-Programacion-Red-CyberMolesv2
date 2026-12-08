# PROGRAMA QUE VERIFICAR EL ESTADO DE LOS SERVICIOS VIGILADOS Y RECOLECTA LAS METRICAS DEL NODO
# Metricas: cpu, memoria, disco + servicios vigilados

from datetime import datetime, timezone
import psutil

def verificar_servicios(servicios_vigilados):
    """Revisa si cada servicio vigilado tiene algun proceso activo"""
    servicios_activos = set()

    for proceso in psutil.process_inter(["name", "cmdline"]):
        try:
            nombre = (proceso.info.get("name") or "").lower()
            linea_comandos  = " ".join(proceso.info.get("cmdline") or []).lower()

            for servicio in servicios_vigilados:
                s = servicio.lower()
                if s == nombre or f"/{s}" in linea_comandos or linea_comandos.endswith(s):
                    servicios_activos.add(servicio)
        except (psutil.NosuchProccess, psutil.AccessDenied):
            continue

    return {
                servicio: ("activo" if servicio in servicios_activos else "detenido")
                for servicio in servicios_vigilados
            }


def recolectar_metricas(config):
    """Recolección de uso de CPU, memoria, disco y estado de servicios"""
    uso_cpu = psutil.cpu_percent(interval=1)
    uso_memoria = psutil.virtual_memory().percent
    uso_disco = psutil.disk_usage("/").percent
    estado_servicios = verificar_servicios(config["servicios_vigilados"])

    # Devolver un JSON con las metricas recolectadas
    return {
        "id_nodo": config["id_nodo"],
        "marca_tiempo": datetime.now(timezone.utc).isoformat(),
        "metricas": {
            "cpu_porcentaje": uso_cpu,
            "memoria_porcentaje": uso_memoria,
            "disco_porcentaje" uso_disco,   
        },
        "servicios": estado_servicios,
    }    
