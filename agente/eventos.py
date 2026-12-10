# DETECCION DE EVENTOS CRITICOS (SERVICIO DETENIDO E INTENTOS DE ACCESO FALLIDOS)

import os
import re
import time
import uuid


def detectar_eventos_servicios(
    servicios_actuales: dict[str, bool],
    servicios_anteriores: dict[str, bool],
    config: dict,
) -> list[dict]:
    """Detecta cuando un servicio vigilado pasa de activo (True) a detenido (False)."""
    eventos = []
    ahora = time.time()

    for servicio, activo in servicios_actuales.items():
        estaba_activo = servicios_anteriores.get(servicio, True)
        if (not activo) and estaba_activo:
            eventos.append({
                "tipo": "evento",
                "evento_id": str(uuid.uuid4()),
                "nodo_id": config["nodo_id"],
                "token": config["token"],
                "marca_tiempo": ahora,
                "categoria": "servicio_detenido",
                "detalle": {
                    "servicio": servicio,
                    "estado": "detenido",
                },
            })

    return eventos


class MonitorLogAutenticacion:
    """Lee lineas nuevas del registro de autenticacion para detectar fallos de acceso."""

    PATRON_FALLO = re.compile(
        r"(Failed password|authentication failure|Invalid user)",
        re.IGNORECASE,
    )

    def __init__(self, ruta_log: str):
        self.ruta_log = ruta_log
        self.posicion_lectura = 0
        if os.path.exists(self.ruta_log):
            self.posicion_lectura = os.path.getsize(self.ruta_log)

    def revisar_intentos_fallidos(self, config: dict) -> dict | None:
        if not os.path.exists(self.ruta_log):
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
                "tipo": "evento",
                "evento_id": str(uuid.uuid4()),
                "nodo_id": config["nodo_id"],
                "token": config["token"],
                "marca_tiempo": time.time(),
                "categoria": "accesos_fallidos",
                "detalle": {
                    "intentos": len(fallos_detectados),
                    "muestra": fallos_detectados[-3:],
                },
            }

        return None
