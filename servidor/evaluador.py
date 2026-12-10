# ============================================================
# F6. EVALUACION DE UMBRALES Y DETECCION DE NODOS SIN RESPUESTA
# ------------------------------------------------------------
# Entradas: metricas y eventos ya validados, umbrales (D5) y
#           ultimo latido de cada nodo (D1).
# Salidas:  alertas guardadas en D2 y estado del nodo en D1
#           ("en_linea" o "sin_respuesta").
# ============================================================

import threading
import time

from almacenamiento import ESTADO_SIN_RESPUESTA
from config import PERIODO_REVISION
from protocolo import METRICAS

SEVERIDAD_BAJA = "baja"
SEVERIDAD_MEDIA = "media"
SEVERIDAD_ALTA = "alta"


class EvaluadorAlertas:

    def __init__(self, almacenamiento):
        self.almacenamiento = almacenamiento
        # Metricas que ya estan por encima de su umbral, como pares (nodo, metrica).
        # Sirve para alertar solo cuando la metrica CRUZA el umbral y no en
        # cada latido (cada 5 s), que llenaria la tabla de alertas repetidas.
        self.metricas_excedidas = set()
        # El hilo UDP y el hilo vigilante cambian el estado de los nodos.
        # El candado hace que solo uno lo haga a la vez; si no, el vigilante
        # podria marcar "sin respuesta" a un nodo justo cuando llega su latido.
        self.candado = threading.Lock()

    def procesar_latido(self, latido, ip_origen):
        """Guarda el latido y revisa sus metricas. Devuelve la lista de alertas generadas."""
        nodo_id = latido["nodo_id"]
        alertas = []
        with self.candado:
            estado_anterior = self.almacenamiento.obtener_estado(nodo_id)
            self.almacenamiento.guardar_latido(latido, ip_origen)
            if estado_anterior == ESTADO_SIN_RESPUESTA:
                alertas.append(self.generar_alerta(
                    nodo_id, "nodo_recuperado", SEVERIDAD_BAJA, "El nodo volvio a enviar latidos"
                ))
            alertas += self.revisar_umbrales(nodo_id, latido["metricas"])
        return alertas

    def revisar_umbrales(self, nodo_id, metricas):
        """Compara CPU, memoria y disco contra los umbrales del nodo."""
        umbrales = self.almacenamiento.obtener_umbrales(nodo_id)
        alertas = []
        for nombre in METRICAS:
            valor = metricas[nombre]
            limite = umbrales[nombre + "_max"]  # p. ej. "cpu" -> "cpu_max"
            clave = (nodo_id, nombre)

            if valor > limite and clave not in self.metricas_excedidas:
                # Acaba de cruzar el umbral: se alerta una sola vez.
                self.metricas_excedidas.add(clave)
                alertas.append(self.generar_alerta(
                    nodo_id, nombre + "_alta", SEVERIDAD_MEDIA,
                    f"Uso de {nombre} en {valor:.1f} % (umbral: {limite:.1f} %)",
                ))
            elif valor <= limite:
                # Volvio a la normalidad: si sube otra vez, se vuelve a alertar.
                self.metricas_excedidas.discard(clave)
        return alertas

    def procesar_evento(self, evento):
        """Todo evento critico que reporta un agente se convierte en una alerta alta."""
        mensaje = f"Evento '{evento['categoria']}' reportado por el agente"
        if evento.get("detalle"):
            mensaje += f": {evento['detalle']}"
        return self.generar_alerta(evento["nodo_id"], evento["categoria"], SEVERIDAD_ALTA, mensaje)

    def revisar_nodos_sin_respuesta(self, ahora=None):
        """Marca "sin respuesta" a los nodos que llevan demasiado tiempo sin latidos.

        ahora se puede indicar en las pruebas para simular que paso el tiempo.
        """
        if ahora is None:
            ahora = time.time()
        alertas = []
        with self.candado:
            for nodo in self.almacenamiento.nodos_en_linea():
                nodo_id = nodo["nodo_id"]
                umbrales = self.almacenamiento.obtener_umbrales(nodo_id)
                # Ejemplo: latido cada 5 s y 3 perdidos permitidos -> 15 s de silencio maximo.
                silencio_maximo = umbrales["intervalo_latido"] * umbrales["latidos_perdidos"]
                silencio = ahora - nodo["ultimo_latido"]

                if silencio > silencio_maximo:
                    self.almacenamiento.marcar_sin_respuesta(nodo_id)
                    alertas.append(self.generar_alerta(
                        nodo_id, "nodo_sin_respuesta", SEVERIDAD_ALTA,
                        f"Sin latidos desde hace {silencio:.0f} s (maximo: {silencio_maximo:.0f} s)",
                    ))
        return alertas

    def generar_alerta(self, nodo_id, tipo, severidad, mensaje):
        """Guarda la alerta en D2 y la muestra en la terminal del servidor."""
        print(f"[ALERTA {severidad}] {nodo_id} / {tipo}: {mensaje}")
        return self.almacenamiento.guardar_alerta(nodo_id, tipo, severidad, mensaje)


def vigilar_nodos(evaluador):
    """Trabajo del hilo vigilante: cada pocos segundos busca nodos sin respuesta."""
    while True:
        time.sleep(PERIODO_REVISION)
        try:
            evaluador.revisar_nodos_sin_respuesta()
        except Exception as error:
            # Un error de la base de datos no debe detener al vigilante para siempre.
            print(f"[VIGILANTE] Error al revisar nodos: {error}")
