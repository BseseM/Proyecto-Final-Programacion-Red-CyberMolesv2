# Levanta los servidores de monitoreo

import os        # Biblioteca para la busqueda de rutas
import sys       # Biblioteca complemento para la ubicación de rutas
import ssl       # Biblioteca para cifrado de http
import threading # Biblioteca para gestión de hilos
import time      # Biblioteca para gestión del tiempo

# Declaracion de la ruta
RAIZ_PROYECTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CARPETA_SERVIDOR = os.path.join(RAIZ_PROYECTO, "Servidor_Monitoreo")
if CARPETA_SERVIDOR not in sys.path:
    sys.path.insert(0, CARPETA_SERVIDOR)

from almacenamiento import Almacenamiento
from control_datos import GestorControl
from seguridad import GestorSeguridad
from config import RUTA_BASE_DATOS
from api_rest import crear_servidor_rest
from rpc_control import crear_servidor_rpc
from certificados import asegurar_certificado_tls

# Variables Globales
HOST_SEGURO = "0.0.0.0"
PUERTO_REST_HTTPS = 8443
PUERTO_RPC_HTTPS = 8444
RUTA_CERT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs", "cert.pem")
RUTA_KEY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "certs", "key.pem")

# Crea el contexto SSL con un certificado y una llave
def crear_contexto_tls(ruta_cert, ruta_key):
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain(certfile=ruta_cert, keyfile=ruta_key)
    return contexto

# Funcion principal que levanta todos los recursos
def main():
    # Contexto SSL
    cert_path, key_path = asegurar_certificado_tls(RUTA_CERT, RUTA_KEY)
    ssl_contexto = crear_contexto_tls(cert_path, key_path)

    # Acceso al resto de los recursos externos
    almacenamiento = Almacenamiento(RUTA_BASE_DATOS)
    seguridad = GestorSeguridad(RUTA_BASE_DATOS)
    control = GestorControl(almacenamiento, seguridad)

    # Levanta ambos servidores
    srv_rest = crear_servidor_rest(HOST_SEGURO, PUERTO_REST_HTTPS, almacenamiento, seguridad, ssl_contexto)
    srv_rpc = crear_servidor_rpc(HOST_SEGURO, PUERTO_RPC_HTTPS, control, ssl_contexto)

    # Genera un hilo por cada servidor
    hilo_rest = threading.Thread(target=srv_rest.serve_forever, daemon=True)
    hilo_rpc = threading.Thread(target=srv_rpc.serve_forever, daemon=True)
    hilo_rest.start()
    hilo_rpc.start()

    print(f"API REST HTTPS en https://{HOST_SEGURO}:{PUERTO_REST_HTTPS}/")
    print(f"Canal XML-RPC HTTPS en https://{HOST_SEGURO}:{PUERTO_RPC_HTTPS}/RPC2")
    print("Admin inicial: admin / admin123 | Token operador inicial: token-operador-dev")
    print("Presione Ctrl+C para detener.")

    # Ciclo perpetuo que puede ser apagado en cualquier momento con Ctrl+C
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nDeteniendo servicios seguros...")
    finally:
        srv_rest.shutdown()
        srv_rpc.shutdown()
        srv_rest.server_close()
        srv_rpc.server_close()


if __name__ == "__main__":
    main()
