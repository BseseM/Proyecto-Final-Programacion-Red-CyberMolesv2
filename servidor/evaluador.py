# ============================================================
# F6. EVALUACION DE UMBRALES Y DETECCION DE NODOS SIN RESPUESTA
# ------------------------------------------------------------
# Entradas: metricas y eventos validados, umbrales (D5) y
#           ultimo latido por nodo (D1).
# Salidas:  alertas en D2 y estado del nodo en D1.
# ============================================================

import logging
import threading
import time

from almacenamiento import ESTADO_SIN_RESPUESTA
from protocolo import METRICAS

registro = logging.getLogger("evaluador")

SEVERIDAD_BAJA = "baja"
SEVERIDAD_MEDIA = "media"
SEVERIDAD_ALTA = "alta"

SEVERIDAD_POR_CATEGORIA = {
    "servicio_detenido": SEVERIDAD_ALTA,
    "accesos_fallidos": SEVERIDAD_ALTA,
}


class EvaluadorAlertas:

    def __init__(self, almacenamiento):
        self.almacenamiento = almacenamiento
        # Pares (nodo, metrica) que ya estan por encima del umbral. Sirve para
        # alertar solo cuando se CRUZA el umbral y no en cada latido (cada 5 s).
        self._metricas_excedidas = set()
        # El hilo UDP y el hilo vigilante cambian el estado de los nodos;
        # el candado evita que se pisen (p. ej. marcar "sin respuesta" a un
        # nodo justo cuando llega su latido).
        self._candado = threading.Lock()

    def procesar_latido(self, latido, ip_origen):
        """Guarda el latido y devuelve las alertas que haya provocado."""
        nodo_id = latido["nodo_id"]
        alertas = []
        with self._candado:
            estado_anterior = self.almacenamiento.guardar_latido(latido, ip_origen)
            if estado_anterior == ESTADO_SIN_RESPUESTA:
                alertas.append(self._alertar(
                    nodo_id, "nodo_recuperado", SEVERIDAD_BAJA,
                    "El nodo volvio a enviar latidos",
                ))
            alertas.extend(self._evaluar_metricas(nodo_id, latido["metricas"]))
        return alertas

    def procesar_evento(self, evento):
        """Todo evento critico reportado por un agente se convierte en alerta."""
        categoria = evento["categoria"]
        detalle = evento.get("detalle", {})
        mensaje = f"Evento '{categoria}' reportado por el agente"
        if detalle:
            mensaje += f": {detalle}"
        return self._alertar(
            evento["nodo_id"], categoria, SEVERIDAD_POR_CATEGORIA[categoria], mensaje
        )

    def revisar_nodos_sin_respuesta(self, ahora=None):
        """Marca sin respuesta a los nodos que faltaron N intervalos seguidos."""
        ahora = time.time() if ahora is None else ahora
        alertas = []
        with self._candado:
            for nodo in self.almacenamiento.nodos_en_linea():
                nodo_id = nodo["nodo_id"]
                umbrales = self.almacenamiento.obtener_umbrales(nodo_id)
                limite_silencio = umbrales["intervalo_latido"] * umbrales["latidos_perdidos"]
                silencio = ahora - nodo["ultimo_latido"]
                if silencio > limite_silencio:
                    self.almacenamiento.marcar_sin_respuesta(nodo_id)
                    alertas.append(self._alertar(
                        nodo_id, "nodo_sin_respuesta", SEVERIDAD_ALTA,
                        f"Sin latidos desde hace {silencio:.0f} s "
                        f"(limite: {limite_silencio:.0f} s)",
                    ))
        return alertas

    def _evaluar_metricas(self, nodo_id, metricas):
        umbrales = self.almacenamiento.obtener_umbrales(nodo_id)
        alertas = []
        for nombre in METRICAS:
            valor = metricas[nombre]
            limite = umbrales[f"{nombre}_max"]
            clave = (nodo_id, nombre)
            if valor > limite and clave not in self._metricas_excedidas:
                self._metricas_excedidas.add(clave)
                alertas.append(self._alertar(
                    nodo_id, f"{nombre}_alta", SEVERIDAD_MEDIA,
                    f"Uso de {nombre} en {valor:.1f} % supera el umbral de {limite:.1f} %",
                ))
            elif valor <= limite:
                # Volvio a la normalidad: si sube otra vez, se vuelve a alertar.
                self._metricas_excedidas.discard(clave)
        return alertas

    def _alertar(self, nodo_id, tipo, severidad, mensaje):
        alerta = self.almacenamiento.guardar_alerta(nodo_id, tipo, severidad, mensaje)
        registro.warning("ALERTA [%s] %s / %s: %s", severidad, nodo_id, tipo, mensaje)
        return alerta


def vigilar_nodos(evaluador, detener, periodo):
    """Hilo que revisa periodicamente los nodos hasta que se pida detener."""
    # detener.wait() duerme el periodo, pero despierta en cuanto se pide detener.
    while not detener.wait(periodo):
        try:
            evaluador.revisar_nodos_sin_respuesta()
        except Exception:
            # Un error de base de datos no debe matar al hilo vigilante.
            registro.exception("Error al revisar nodos sin respuesta")
