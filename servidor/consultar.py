#!/usr/bin/env python3
# ============================================================
# CONSULTA DEL ALMACENAMIENTO (F7) DESDE LA TERMINAL
# ------------------------------------------------------------
# Muestra lo guardado en SQLite con los mismos filtros que usara
# la API REST (F9): nodo, tipo/categoria y rango de fechas.
#
# Uso:
#   python consultar.py nodos
#   python consultar.py alertas --nodo PC-LAB-01 --desde 2026-12-08
#   python consultar.py eventos --tipo accesos_fallidos
#   python consultar.py metricas --nodo PC-LAB-01 --limite 10
# ============================================================

import argparse
import json

from almacenamiento import LIMITE_CONSULTA, Almacenamiento
from config import RUTA_BASE_DATOS


def leer_argumentos():
    analizador = argparse.ArgumentParser(description="Consultar la base de datos del servidor central")
    analizador.add_argument("tabla", choices=["nodos", "metricas", "eventos", "alertas"])
    analizador.add_argument("--nodo", help="identificador del nodo")
    analizador.add_argument("--tipo", help="tipo de alerta o categoria de evento")
    analizador.add_argument("--desde", help="fecha inicial, incluida (2026-12-08)")
    analizador.add_argument("--hasta", help="fecha final, no incluida (2026-12-09)")
    analizador.add_argument("--limite", type=int, default=LIMITE_CONSULTA)
    return analizador.parse_args()


def main():
    argumentos = leer_argumentos()
    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    nodo, tipo = argumentos.nodo, argumentos.tipo
    desde, hasta, limite = argumentos.desde, argumentos.hasta, argumentos.limite

    if argumentos.tabla == "nodos":
        resultado = almacenamiento.listar_nodos()
    elif argumentos.tabla == "metricas":
        resultado = almacenamiento.consultar_metricas(nodo, desde, hasta, limite)
    elif argumentos.tabla == "eventos":
        resultado = almacenamiento.consultar_eventos(nodo, tipo, desde, hasta, limite)
    else:
        resultado = almacenamiento.consultar_alertas(nodo, tipo, desde, hasta, limite)

    # indent=2 para que se lea comodo en la terminal.
    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
