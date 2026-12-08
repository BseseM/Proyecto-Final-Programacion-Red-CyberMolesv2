# ============================================================
# CONFIGURACION DEL SERVIDOR CENTRAL (Integrante 2, F4 a F7)
# ------------------------------------------------------------
# Todas las constantes estan aqui para no repetir numeros sueltos
# en el codigo: si hay que cambiar un puerto o un limite, solo se
# edita este archivo.
# ============================================================

import os

# "0.0.0.0" = escuchar en todas las tarjetas de red de esta maquina,
# porque los agentes se conectan desde otras computadoras.
HOST = "0.0.0.0"
PUERTO_UDP_LATIDOS = 5001
PUERTO_TCP_EVENTOS = 5002

# Un latido en JSON mide unos 200 bytes; 4096 alcanza de sobra.
TAMANO_DATAGRAMA = 4096

# Bytes que se piden en cada recv() de TCP.
TAMANO_BLOQUE = 1024

# Si un cliente manda mas de esto sin el "\n" final, se le corta la
# conexion: asi nadie puede llenar la memoria del servidor.
TAMANO_MAXIMO_MENSAJE = 16384

# Segundos que se espera a un agente callado antes de cerrar su conexion;
# sin este limite, recv() dejaria ocupado un hilo del pool para siempre.
TIEMPO_ESPERA_CONEXION = 10

# Conexiones que pueden esperar en la fila de listen().
CONEXIONES_EN_ESPERA = 16

# Cuantos agentes se atienden al mismo tiempo por TCP.
HILOS_POOL = 8

# Cada cuantos segundos se revisa si algun nodo dejo de enviar latidos.
PERIODO_REVISION = 2

# La base de datos se crea junto a este archivo.
RUTA_BASE_DATOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitoreo.db")

# Umbrales que se usan cuando un nodo no tiene los suyos configurados.
#   cpu_max, memoria_max, disco_max: porcentaje a partir del cual se alerta.
#   intervalo_latido: segundos entre un latido y otro del agente.
#   latidos_perdidos: cuantos latidos seguidos pueden faltar antes de
#                     marcar el nodo como "sin respuesta".
UMBRALES_PREDETERMINADOS = {
    "cpu_max": 90.0,
    "memoria_max": 90.0,
    "disco_max": 90.0,
    "intervalo_latido": 5.0,
    "latidos_perdidos": 3,
}
