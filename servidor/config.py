# ============================================================
# CONFIGURACION DEL SERVIDOR CENTRAL
# Integrante 2: recepcion, alertas y almacenamiento (F4 a F7)
# ------------------------------------------------------------
# Todas las constantes viven aqui para no tener numeros
# "magicos" repartidos en los modulos (norma de codigo limpio).
# ============================================================

import os

DIRECTORIO_SERVIDOR = os.path.dirname(os.path.abspath(__file__))

# "0.0.0.0" = escuchar en todas las interfaces de esta maquina,
# porque los agentes llegan desde otras computadoras de la red.
HOST_ESCUCHA = "0.0.0.0"

# El agente de nodo ya envia sus latidos al puerto 5001.
PUERTO_UDP_LATIDOS = 5001
PUERTO_TCP_EVENTOS = 5002

# Un latido cabe de sobra en 4 KB; si un datagrama es mas grande,
# llega truncado, no es JSON valido y se descarta.
TAMANO_MAXIMO_DATAGRAMA = 4096

TAMANO_BLOQUE_TCP = 1024
# Limite para que un cliente no pueda llenar la memoria del servidor
# enviando bytes sin el delimitador de fin de mensaje.
TAMANO_MAXIMO_MENSAJE_TCP = 16384

# Si un agente abre la conexion TCP y se queda callado, recv() bloquearia
# el hilo para siempre; con este limite el hilo se libera.
TIEMPO_ESPERA_CONEXION = 10

# accept() y recvfrom() despiertan cada segundo para revisar si se pidio
# detener el servidor (Ctrl+C) en lugar de quedarse bloqueados.
TIEMPO_ESPERA_ESCUCHA = 1

BACKLOG_TCP = 16
HILOS_POOL_TCP = 8

# Cada cuantos segundos se revisa si algun nodo dejo de enviar latidos.
PERIODO_REVISION_NODOS = 2

RUTA_BASE_DATOS = os.path.join(DIRECTORIO_SERVIDOR, "monitoreo.db")

# Valores que se usan si nadie ha configurado umbrales (F12 los cambia).
# intervalo_latido: segundos entre latidos del agente.
# latidos_perdidos: cuantos intervalos sin latido marcan al nodo sin respuesta.
UMBRALES_PREDETERMINADOS = {
    "cpu_max": 90.0,
    "memoria_max": 90.0,
    "disco_max": 90.0,
    "intervalo_latido": 5.0,
    "latidos_perdidos": 3,
}
