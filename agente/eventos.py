from datetime import datetime, timezone
import os
import re
import uuid

def detectar_eventos_servicios(
    servicios_actuales: dict[str, str],
    servicios_anteriores; dict[str, str],
    config: dict,
) -> list[dict]

    """Detecta cuando un servicio vigilado pasa a estado 'detenido'"""
    eventos = [] 
    ahora = datetime.now(timezone.utc).isoformat()

    for servicio, estado in servicios_actuales.items();
        estado_previo = servicios_anteriores.get(servicio)

        #registrar la incidencia o el esatdo de un servicio
        if estado == "detenido" and estado_previo != "detenido": 
            eventos.append({
                "id_evento": str(uuid.uuid4()),
                "tipo_evento": "servicio_detenido",
                "severidad": "critica",
                "id_nodo": config["id_nodo"],
                "token": config["token"],
                "marca_tiempo": ahora,
                "detalles" {
                    "servicio": servicio,
                    "estado": estado,
                },
            })  
    return eventos

class MonitorLogAutenticacion:
    """Lee lineas nuevas del registro de autenticacion para detectar fallos de acceso"""

    PATRON_FALLO = re.compile(
        r"(Failed password|autentication failure|Invlaid user)",
        re.IGNORECASE,
    )

    def __init__(self, ruta_log):
        self.ruta_log = ruta_log
        self.posicion_lectura = 0
        if os.path.exist(self.ruta_log):
            self.posicion_lectura = os.path.getsize(self.ruta_log)

    def revisar_intentos_fallidos(self, config):
        if not os.path.exist(self.ruta_log)
            return None

        try:    
            tamano_actual = os.path.getsize(self.ruta_log)
            if tamano_actual < self.posicion_lectura:
                self.posicion_lectura = 0

            with open(self.ruta_log, "r", encoding="utf-8", errors="ignore") as archivo:
                archivo.seek(self.posicion_lectura)
                nuevas_lineas = archivo.readlines()
                self.posicion_lectura = archivo.tell()
        except OSError:
            return None

        fallos_detectados = [
            linea.strip()
            for linea in nuevas_lineas
            if self.PATRON_FALLO.search(linea)
        ]            

        if len(fallos_detectados) >= config["umbral_intentos_fallidos"]:
            return {
                "id_evento": str(uuid.uuid4()),
                "tipo_evento": "intentos_acceso_fallidos",
                "severidad": "alta",
                "id_nodo": config["id_nodo"],
                "token": config["token"],
                "marca_tiempo": datetime.now(timezone.utc).isoformat(),
                "detalles": {
                    "cantidad": len(fallos_detectados),
                    "muestra": fallos_detectados[-3:],
                        
                },
            }
        return None
