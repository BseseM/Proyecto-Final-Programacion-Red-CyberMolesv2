#!/usr/bin/env python3
# ============================================================
# ALTA DE NODOS Y UMBRALES DESDE LA TERMINAL
# ------------------------------------------------------------
# Herramienta provisional para probar F4 a F7 mientras se integra
# F12 (alta por XML-RPC, Integrante 3), que debe llamar a los mismos
# metodos: Almacenamiento.registrar_nodo y configurar_umbrales.
#
# Uso:
#   python registrar_nodo.py PC-LAB-01
#   python registrar_nodo.py --umbrales cpu_max=80 intervalo_latido=5
#   python registrar_nodo.py --umbrales cpu_max=95 --nodo PC-LAB-01
# ============================================================

import argparse
import secrets

from almacenamiento import UMBRALES_GLOBALES, Almacenamiento
from config import RUTA_BASE_DATOS, UMBRALES_PREDETERMINADOS

BYTES_TOKEN = 16


def leer_argumentos():
    analizador = argparse.ArgumentParser(description="Alta de nodos y umbrales del servidor central")
    analizador.add_argument("nodo_id", nargs="?", help="identificador del nodo a registrar")
    analizador.add_argument(
        "--umbrales", nargs="+", metavar="CLAVE=VALOR",
        help=f"umbrales a cambiar: {', '.join(UMBRALES_PREDETERMINADOS)}",
    )
    analizador.add_argument(
        "--nodo", default=UMBRALES_GLOBALES,
        help="nodo al que aplican los umbrales (por defecto, todos)",
    )
    argumentos = analizador.parse_args()
    if argumentos.nodo_id is None and argumentos.umbrales is None:
        analizador.error("indique un nodo_id o --umbrales")
    return argumentos


def convertir_umbrales(pares):
    umbrales = {}
    for par in pares:
        clave, _, valor = par.partition("=")
        if clave not in UMBRALES_PREDETERMINADOS:
            raise SystemExit(f"Umbral desconocido: {clave}")
        # Se convierte al mismo tipo que el valor predeterminado (float o int).
        umbrales[clave] = type(UMBRALES_PREDETERMINADOS[clave])(valor)
    return umbrales


def main():
    argumentos = leer_argumentos()
    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)

    if argumentos.nodo_id is not None:
        # secrets (y no random) porque el token es una credencial.
        token = secrets.token_hex(BYTES_TOKEN)
        try:
            almacenamiento.registrar_nodo(argumentos.nodo_id, token)
        except ValueError as error:
            raise SystemExit(f"Error: {error}")
        print(f"Nodo '{argumentos.nodo_id}' registrado.")
        print(f"Token (solo se muestra esta vez, configurarlo en el agente): {token}")

    if argumentos.umbrales is not None:
        umbrales = almacenamiento.configurar_umbrales(
            argumentos.nodo, **convertir_umbrales(argumentos.umbrales)
        )
        print("Umbrales guardados:", umbrales)


if __name__ == "__main__":
    main()
