# Programa de Paneles de Gestión y Administración

Programa que recolecta métricas, gestiona usuarios y funciona de administrador principal. <b>

El programa principal **servidor_seguro.py** llama a los programas 
auxiliares del directorio, dichos programas cumplen con lo siguiente:

+ **api_rest.py**: Permite hacer consultas a través de curl, las retorna en formato JSON.
+ **rpc_control.py**: Permite tener una gestión del sistema a través de llamadas XML-RFC.
+ **control_datos.py**: Base de datos de métricas e información del sistema.
+ **seguridad.py**: Base de datos de los usuarios del sistema.
+ **certificados.py**: Construye y firma automáticamente los certificados necesarios para hacer funcionar SSL.
+ **servidor_seguro.py**: Une los programas en un ciclo principal.

## Librerias utilizadas
```bash
import json 		# Biblioteca de gestión del formato JSON
import os 			# Biblioteca para la busqueda de rutas
import sys 			# Biblioteca complemento para la ubicación de rutas
import subprocess 	# Biblioteca para ejecución de comandos en shell
import time 		# Biblioteca para gestión del tiempo
import uuid 		# Biblioteca para generar identificadores únicos
import datetime 	# Biblioteca para gestión de formato de fecha
import ssl 			# Biblioteca para cifrado de http
import threading  	# Biblioteca para gestión de hilos
import BaseHTTPRequestHandleR, ThreadingHTTPServer # Biblitecas para levantar servidor http
import parse_qs, urlparse # Bibliotecas para gestión de URL's
import hashlib 		# Biblioteca para gestión de funciones hash criptográficas
import hmac 		# Biblioteca para firmado de hashes
import secrets 		# Biblioteca para generación de numeros aleatorios criptograficamente seguros
import sqlite3 		# Biblioteca para generar bases de datos en código
```
### Ejecucion del programa
El programa servidor_seguro.py es quien importa las funciones de los programas auxiliares, por lo que basta con ejecutar servidor_seguro.py
Pero requiere tener acceso a los archivos del resto del proyecto para su funcionamiento correcto.
```bash
python3 servidor_seguro.py
```
