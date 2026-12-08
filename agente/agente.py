import psutil
import socket

PUERTO = 5001
HOST = input("Ingresa la IP del Servidor: ")

def obtener_metricas():
    memoria = psutil.virtual_memory().percent
    disco = psutil.disk_usage('/').percent
    cpu =  psutil.cpu_percent(interval=1)

    return (memoria, disco,cpu)


def enviar_latido_udp():
    metricas = obtener_metricas()
    cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    cliente.sendto(metricas.encode*("utf-8"), (HOST, PUERTO))
    
    return
    
def reportes_tcp():
    return


if __name__ == '__main__':
    print(obtener_metricas())
    print(socket.gethostname())


