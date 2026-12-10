#!/usr/bin/env python3
# ============================================================
# ALTA DE NODOS Y UMBRALES DESDE LA TERMINAL (provisional)
# ------------------------------------------------------------
# Sirve para probar F4 a F7 mientras se integra F12 (alta por
# XML-RPC, Integrante 3), que debe llamar a los mismos metodos:
# Almacenamiento.registrar_nodo y Almacenamiento.configurar_umbrales.
#
# Uso:
#   python registrar_nodo.py alta PC-LAB-01
#   python registrar_nodo.py umbrales PC-LAB-01 cpu_max=80 latidos_perdidos=4
# ============================================================

import secrets
import sys

from almacenamiento import Almacenamiento
from config import RUTA_BASE_DATOS, UMBRALES_PREDETERMINADOS

BYTES_TOKEN = 16  # 16 bytes = 32 caracteres hexadecimales
USO = (
    "Uso:\n"
    "  python registrar_nodo.py alta NODO\n"
    "  python registrar_nodo.py umbrales NODO clave=valor [clave=valor ...]\n"
    "Umbrales: " + ", ".join(UMBRALES_PREDETERMINADOS)
)


def dar_de_alta(almacenamiento, nodo_id):
    # secrets (y no random) porque el token es una contrasena y no debe poder adivinarse.
    token = secrets.token_hex(BYTES_TOKEN)
    almacenamiento.registrar_nodo(nodo_id, token)
    print(f"Nodo '{nodo_id}' registrado.")
    # Solo se guarda el hash del token, asi que esta es la unica vez que se ve.
    print(f"Token (copielo en la configuracion del agente): {token}")


def cambiar_umbrales(almacenamiento, nodo_id, pares):
    cambios = {}
    for par in pares:
        clave, _, valor = par.partition("=")  # "cpu_max=80" -> "cpu_max", "80"
        if clave not in UMBRALES_PREDETERMINADOS:
            raise ValueError(f"umbral desconocido: {clave}")
        # Se convierte al mismo tipo que el valor predeterminado (float o int).
        tipo = type(UMBRALES_PREDETERMINADOS[clave])
        cambios[clave] = tipo(valor)
    umbrales = almacenamiento.configurar_umbrales(nodo_id, cambios)
    print(f"Umbrales de '{nodo_id}':", umbrales)


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("alta", "umbrales"):
        sys.exit(USO)
    accion, nodo_id, pares = sys.argv[1], sys.argv[2], sys.argv[3:]

    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    try:
        if accion == "alta":
            dar_de_alta(almacenamiento, nodo_id)
        elif pares:
            cambiar_umbrales(almacenamiento, nodo_id, pares)
        else:
            sys.exit(USO)
    except ValueError as error:
        sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
