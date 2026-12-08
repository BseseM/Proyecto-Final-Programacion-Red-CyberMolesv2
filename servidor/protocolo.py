# ============================================================
# PROTOCOLO ENTRE AGENTE Y SERVIDOR CENTRAL
# ------------------------------------------------------------
# Define la sintaxis (formato JSON), la semantica (tipos de mensaje)
# y las reglas de validacion. El agente y el servidor deben usar
# exactamente este contrato; el detalle esta en servidor/README.md.
#
# Recordatorio del curso: serializar (json.dumps) NO es codificar
# (encode). Primero dict -> texto JSON; despues texto -> bytes UTF-8.
# ============================================================

import json

TIPO_LATIDO = "latido"
TIPO_EVENTO = "evento"
TIPO_ACK = "ack"
TIPO_ERROR = "error"

# Framing por delimitador: cada mensaje TCP termina con "\n" (byte 10).
DELIMITADOR = b"\n"

METRICAS = ("cpu", "memoria", "disco")
CATEGORIAS_EVENTO = {"servicio_detenido", "accesos_fallidos"}


class MensajeInvalido(ValueError):
    """El mensaje no cumple el contrato y debe descartarse."""


def decodificar_json(datos):
    """bytes -> dict. Lanza MensajeInvalido si no es un objeto JSON en UTF-8."""
    try:
        mensaje = json.loads(datos.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise MensajeInvalido("no es JSON valido en UTF-8") from error

    if not isinstance(mensaje, dict):
        raise MensajeInvalido("se esperaba un objeto JSON")
    return mensaje


def codificar_linea(mensaje):
    """dict -> bytes listos para sendall(), con el delimitador al final."""
    texto = json.dumps(mensaje, ensure_ascii=False)
    return texto.encode("utf-8") + DELIMITADOR


def crear_ack(evento_id):
    return {"tipo": TIPO_ACK, "evento_id": evento_id}


def crear_error(motivo):
    return {"tipo": TIPO_ERROR, "motivo": motivo}


def validar_latido(mensaje):
    """Comprueba un latido UDP. Lanza MensajeInvalido con el motivo."""
    _validar_tipo(mensaje, TIPO_LATIDO)
    _validar_texto(mensaje, "nodo_id")
    _validar_texto(mensaje, "token")
    _validar_marca_tiempo(mensaje)

    metricas = mensaje.get("metricas")
    if not isinstance(metricas, dict):
        raise MensajeInvalido("el campo 'metricas' debe ser un objeto")
    for nombre in METRICAS:
        valor = metricas.get(nombre)
        # La comparacion de rango tambien rechaza NaN, que json.loads acepta.
        if not _es_numero(valor) or not 0 <= valor <= 100:
            raise MensajeInvalido(f"la metrica '{nombre}' debe ser un porcentaje de 0 a 100")

    servicios = mensaje.get("servicios", {})
    if not isinstance(servicios, dict):
        raise MensajeInvalido("el campo 'servicios' debe ser un objeto")
    for nombre, activo in servicios.items():
        if not isinstance(activo, bool):
            raise MensajeInvalido(f"el estado del servicio '{nombre}' debe ser true o false")


def validar_evento(mensaje):
    """Comprueba un evento critico TCP. Lanza MensajeInvalido con el motivo."""
    _validar_tipo(mensaje, TIPO_EVENTO)
    _validar_texto(mensaje, "evento_id")
    _validar_texto(mensaje, "nodo_id")
    _validar_texto(mensaje, "token")
    _validar_marca_tiempo(mensaje)

    if mensaje.get("categoria") not in CATEGORIAS_EVENTO:
        permitidas = ", ".join(sorted(CATEGORIAS_EVENTO))
        raise MensajeInvalido(f"'categoria' debe ser una de: {permitidas}")

    if not isinstance(mensaje.get("detalle", {}), dict):
        raise MensajeInvalido("el campo 'detalle' debe ser un objeto")


def _validar_tipo(mensaje, tipo_esperado):
    if mensaje.get("tipo") != tipo_esperado:
        raise MensajeInvalido(f"se esperaba un mensaje de tipo '{tipo_esperado}'")


def _validar_texto(mensaje, campo):
    valor = mensaje.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        raise MensajeInvalido(f"el campo '{campo}' es obligatorio y debe ser texto")


def _validar_marca_tiempo(mensaje):
    if not _es_numero(mensaje.get("marca_tiempo")):
        raise MensajeInvalido("el campo 'marca_tiempo' debe ser un numero (segundos epoch)")


def _es_numero(valor):
    # bool es subclase de int en Python: True no debe contar como 100 %.
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)
