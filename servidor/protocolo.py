# ============================================================
# PROTOCOLO ENTRE AGENTE Y SERVIDOR CENTRAL
# ------------------------------------------------------------
# Define como se ven los mensajes (JSON) y como se validan.
# El agente (Integrante 1) debe enviar exactamente este formato;
# los ejemplos completos estan en servidor/README.md.
#
# Recordatorio del curso:
#   ENVIAR  = dict -> json.dumps -> texto -> encode -> bytes
#   RECIBIR = bytes -> decode -> texto -> json.loads -> dict
# ============================================================

import json

# Cada mensaje TCP termina con "\n" para saber donde acaba (framing).
DELIMITADOR = b"\n"

METRICAS = ("cpu", "memoria", "disco")
CATEGORIAS_EVENTO = ("servicio_detenido", "accesos_fallidos")


def decodificar(datos):
    """Convierte bytes recibidos en un dict. Devuelve None si no es JSON valido."""
    try:
        mensaje = json.loads(datos.decode("utf-8"))  # RECIBIR = DECODE
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    return mensaje


def codificar(mensaje):
    """Convierte un dict en bytes listos para enviar, con el delimitador al final."""
    texto = json.dumps(mensaje, ensure_ascii=False)
    return texto.encode("utf-8") + DELIMITADOR  # ENVIAR = ENCODE


def es_texto(valor):
    return isinstance(valor, str) and valor.strip() != ""


def es_numero(valor):
    # Se usa type() y no isinstance() porque en Python True es un int,
    # y un "cpu": true no debe aceptarse como 1 %.
    return type(valor) in (int, float)


def validar_campos_comunes(mensaje, tipo_esperado):
    """Revisa lo que llevan tanto latidos como eventos. Devuelve el motivo del error o None."""
    if not isinstance(mensaje, dict):
        return "se esperaba un objeto JSON"
    if mensaje.get("tipo") != tipo_esperado:
        return f"el campo 'tipo' debe ser '{tipo_esperado}'"
    for campo in ("nodo_id", "token"):
        if not es_texto(mensaje.get(campo)):
            return f"falta el campo '{campo}'"
    if not es_numero(mensaje.get("marca_tiempo")):
        return "el campo 'marca_tiempo' debe ser un numero (segundos)"
    return None


def validar_latido(latido):
    """Devuelve None si el latido es valido, o un texto con el motivo del rechazo."""
    motivo = validar_campos_comunes(latido, "latido")
    if motivo:
        return motivo

    metricas = latido.get("metricas")
    if not isinstance(metricas, dict):
        return "el campo 'metricas' debe ser un objeto"
    for nombre in METRICAS:
        valor = metricas.get(nombre)
        if not es_numero(valor) or not 0 <= valor <= 100:
            return f"la metrica '{nombre}' debe ser un porcentaje de 0 a 100"

    # "servicios" es opcional; si viene, debe ser un objeto {"ssh": true, ...}.
    if not isinstance(latido.get("servicios", {}), dict):
        return "el campo 'servicios' debe ser un objeto"
    return None


def validar_evento(evento):
    """Devuelve None si el evento es valido, o un texto con el motivo del rechazo."""
    motivo = validar_campos_comunes(evento, "evento")
    if motivo:
        return motivo

    if not es_texto(evento.get("evento_id")):
        return "falta el campo 'evento_id'"
    if evento.get("categoria") not in CATEGORIAS_EVENTO:
        return "'categoria' debe ser: " + " o ".join(CATEGORIAS_EVENTO)
    # "detalle" es opcional; si viene, debe ser un objeto.
    if not isinstance(evento.get("detalle", {}), dict):
        return "el campo 'detalle' debe ser un objeto"
    return None
