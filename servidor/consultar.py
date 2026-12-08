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
    analizador = argparse.ArgumentParser(description="Consultar el almacenamiento del servidor central")
    analizador.add_argument("tabla", choices=["nodos", "metricas", "eventos", "alertas"])
    analizador.add_argument("--nodo")
    analizador.add_argument("--tipo", help="tipo de alerta o categoria de evento")
    analizador.add_argument("--desde", help="fecha ISO inicial, inclusiva (2026-12-08)")
    analizador.add_argument("--hasta", help="fecha ISO final, exclusiva (2026-12-09)")
    analizador.add_argument("--limite", type=int, default=LIMITE_CONSULTA)
    return analizador.parse_args()


def main():
    argumentos = leer_argumentos()
    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    rango = {"desde": argumentos.desde, "hasta": argumentos.hasta, "limite": argumentos.limite}

    if argumentos.tabla == "nodos":
        resultado = almacenamiento.listar_nodos()
    elif argumentos.tabla == "metricas":
        resultado = almacenamiento.consultar_metricas(argumentos.nodo, **rango)
    elif argumentos.tabla == "eventos":
        resultado = almacenamiento.consultar_eventos(argumentos.nodo, argumentos.tipo, **rango)
    else:
        resultado = almacenamiento.consultar_alertas(argumentos.nodo, argumentos.tipo, **rango)

    print(json.dumps(resultado, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
