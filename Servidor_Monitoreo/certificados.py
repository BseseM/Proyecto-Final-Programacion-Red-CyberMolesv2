# Genera el certificado del servidor automáticamente

import os           # Biblioteca para la busqueda de rutas
import subprocess   # Biblioteca para ejecución de comandos en shell

# Genera un certificado y una llave para SSL
def asegurar_certificado_tls(ruta_certificado, ruta_llave, cn="localhost"):
    if os.path.exists(ruta_certificado) and os.path.exists(ruta_llave):
        return ruta_certificado, ruta_llave

    carpeta = os.path.dirname(os.path.abspath(ruta_certificado))
    if carpeta:
        os.makedirs(carpeta, exist_ok=True)

    comando = [
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-keyout",
        ruta_llave,
        "-out",
        ruta_certificado,
        "-days",
        "365",
        "-nodes",
        "-subj",
        f"/CN={cn}"
    ]
    subprocess.run(comando, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return ruta_certificado, ruta_llave
