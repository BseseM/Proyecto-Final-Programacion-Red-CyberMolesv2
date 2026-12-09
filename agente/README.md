# Programa Agente

Programa agente que se ejecuta en cada nodo monitoreado. <b>

El programa principal **agente.py** llama a los programas 
auxiliares del directorio, dichos programas cumplen con lo siguiente:

+ **configuracion.py**: carga/crea la configuracion y genera/recupera el id_nodo unico.
+ **recolector.py**: mide CPU, memoria, disco y revisa los servicios vigilados con psutil (F1)
+ **eventos.py**: detecta cambios en servicios y revisa el log de autenticacion para fallos de acceso (F3)
+ **comunicacion.py** envia latidos por UDP y eventos criticos por TCP con reintentos y espera un ACK del servidor
+ **agente.py**: une los programas en un ciclo principal

## Librerias utilizadas
```bash
import json # para envio de paqueten en formato JSON
import os 	# para interactuar con las rutas de archivos del sistema
import re   # para trabajar con expresiones regulares
import socket	# para la creacion de sockets UDP y TCP, asi como obtener el hostname
import time # para tiempos de espera en ejecucion de algunas funciones
import uuid 	# para generar los id de los nodos y de los eventos criticos
from datetime import datetime, timezone 	# para las marcas de tiempo al crear los JSON
import psutil 	# para recolectar las metricas (CPU, memoria, disco y servicios)
```
### Ejecucion del programa
El programa agente.py es quien importa las funciones de los programas auxiliares, por lo que basta con ejecutar agente.py
```bash
python3 agente.py
```
