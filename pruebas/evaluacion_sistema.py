# ============================================================
# CASOS DE PRUEBA DEL SISTEMA COMPLETO (seccion Evaluacion)
# ------------------------------------------------------------
# Antes de ejecutarlo deben estar corriendo los dos servidores:
#   terminal 1:  cd servidor && python3 servidor_central.py
#   terminal 2:  cd Servidor_Monitoreo && python3 servidor_seguro.py
# Despues, desde la raiz del proyecto:
#   python3 pruebas/evaluacion_sistema.py
#
# Hace de agente y de operador: manda latidos y eventos por sockets
# con el formato del protocolo, consulta la API REST y usa XML-RPC.
# Cada corrida registra un nodo nuevo, asi que se puede repetir.
# ============================================================

import json
import os
import socket
import sqlite3
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request
import uuid
import xmlrpc.client

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_DATOS = os.path.join(RAIZ, "servidor", "monitoreo.db")
HOST = "127.0.0.1"
PUERTO_UDP = 5001
PUERTO_TCP = 5002
PUERTO_REST = 8443
PUERTO_RPC = 8444
ADMIN = ("admin", "admin123")
TOKEN_OPERADOR = "token-operador-dev"
NODO = "nodo-eval-" + uuid.uuid4().hex[:6]

# Certificado autofirmado: el cliente de prueba no lo verifica.
CONTEXTO = ssl._create_unverified_context()
rpc = xmlrpc.client.ServerProxy(f"https://{HOST}:{PUERTO_RPC}/RPC2", context=CONTEXTO, allow_none=True)
resultados = []


# ---------------- funciones de apoyo ----------------

def rest(ruta, token=TOKEN_OPERADOR):
    """GET a la API REST. Devuelve (codigo HTTP, datos JSON o None)."""
    solicitud = urllib.request.Request(f"https://{HOST}:{PUERTO_REST}{ruta}")
    if token:
        solicitud.add_header("X-Operator-Token", token)
    try:
        with urllib.request.urlopen(solicitud, context=CONTEXTO, timeout=5) as respuesta:
            return respuesta.status, json.loads(respuesta.read())
    except urllib.error.HTTPError as error:
        return error.code, None


def enviar_latido(token):
    latido = {"tipo": "latido", "nodo_id": NODO, "token": token, "marca_tiempo": time.time(),
              "metricas": {"cpu": 10.0, "memoria": 20.0, "disco": 30.0}, "servicios": {"ssh": True}}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cliente:
        cliente.sendto(json.dumps(latido).encode("utf-8"), (HOST, PUERTO_UDP))


def linea_evento(token, evento_id):
    evento = {"tipo": "evento", "evento_id": evento_id, "nodo_id": NODO, "token": token,
              "marca_tiempo": time.time(), "categoria": "accesos_fallidos",
              "detalle": {"intentos": 5, "usuario": "root"}}
    return (json.dumps(evento) + "\n").encode("utf-8")


def enviar_evento(token, evento_id):
    """Envia un evento por TCP y devuelve la respuesta del servidor (ack o error)."""
    with socket.create_connection((HOST, PUERTO_TCP), timeout=5) as cliente:
        cliente.sendall(linea_evento(token, evento_id))
        return json.loads(cliente.recv(1024).decode("utf-8"))


def esperar(condicion, maximo=10.0):
    """Repite la condicion hasta que se cumpla. Devuelve los segundos que tardo o None."""
    inicio = time.time()
    while time.time() - inicio < maximo:
        if condicion():
            return time.time() - inicio
        time.sleep(0.1)
    return None


def estado_nodo():
    _, nodos = rest("/api/nodos")
    for nodo in nodos:
        if nodo["nodo_id"] == NODO:
            return nodo["estado"]
    return None


def contar_alertas(tipo):
    return len(rest(f"/api/alertas?nodo={NODO}&tipo={tipo}")[1])


def eventos_guardados():
    return {e["evento_id"] for e in rest(f"/api/eventos?nodo={NODO}&limite=500")[1]}


def contar_intentos(canal):
    conexion = sqlite3.connect(BASE_DATOS)
    total = conexion.execute("SELECT COUNT(*) FROM intentos_invalidos WHERE canal = ?", (canal,)).fetchone()[0]
    conexion.close()
    return total


def puerto_abierto(puerto):
    try:
        socket.create_connection((HOST, puerto), timeout=2).close()
        return True
    except OSError:
        return False


def reportar(numero, componente, correcto, detalle):
    resultados.append(correcto)
    print(f"[{'PASA' if correcto else 'FALLA'}] {numero}. {componente}\n         {detalle}")


# ---------------- preparacion: alta del nodo por XML-RPC (F12) ----------------
# Umbrales cortos para no esperar mucho en el caso 3: 1 s x 2 latidos = 2 s.
TOKEN = rpc.registrar_nodo(*ADMIN, NODO)["token"]
rpc.actualizar_configuracion(*ADMIN, NODO, {"intervalo_latido": 1, "latidos_perdidos": 2})
print(f"Nodo de prueba registrado: {NODO}\n")

# ---------------- 1. F4: latidos UDP ----------------
intentos_udp = contar_intentos("UDP")
enviar_latido(TOKEN)
tiempo_en_linea = esperar(lambda: estado_nodo() == "en_linea")
metricas_antes = len(rest(f"/api/metricas?nodo={NODO}")[1])
enviar_latido("token-falso")
time.sleep(0.5)
metricas_despues = len(rest(f"/api/metricas?nodo={NODO}")[1])
nuevos_udp = contar_intentos("UDP") - intentos_udp
reportar(1, "F4 latidos UDP",
         tiempo_en_linea is not None and metricas_antes == 1 and metricas_despues == 1 and nuevos_udp == 1,
         f"latido valido: en_linea en {tiempo_en_linea:.2f} s con {metricas_antes} metrica; "
         f"token falso: metricas siguen en {metricas_despues}, intentos UDP registrados = {nuevos_udp}")

# ---------------- 2. F5: eventos TCP con ACK ----------------
intentos_tcp = contar_intentos("TCP")
evento_id = str(uuid.uuid4())
primero = enviar_evento(TOKEN, evento_id)
reintento = enviar_evento(TOKEN, evento_id)  # el agente reenvia el mismo evento_id
falso = enviar_evento("token-falso", str(uuid.uuid4()))
veces_guardado = 1 if evento_id in eventos_guardados() else 0
alertas_evento = contar_alertas("accesos_fallidos")
nuevos_tcp = contar_intentos("TCP") - intentos_tcp
reportar(2, "F5 eventos TCP con ACK",
         primero == {"tipo": "ack", "evento_id": evento_id} and reintento == primero
         and veces_guardado == 1 and alertas_evento == 1 and falso["tipo"] == "error" and nuevos_tcp == 1,
         f"primer envio = {primero['tipo']}, reintento = {reintento['tipo']}, evento guardado {veces_guardado} vez, "
         f"alertas = {alertas_evento}; token falso = {falso['tipo']}, intentos TCP registrados = {nuevos_tcp}")

# ---------------- 3. F6: nodo sin respuesta ----------------
enviar_latido(TOKEN)
tiempo_caida = esperar(lambda: estado_nodo() == "sin_respuesta", 10)
alertas_caida = contar_alertas("nodo_sin_respuesta")
enviar_latido(TOKEN)
tiempo_vuelta = esperar(lambda: estado_nodo() == "en_linea" and contar_alertas("nodo_recuperado") == 1, 5)
reportar(3, "F6 nodo sin respuesta",
         tiempo_caida is not None and alertas_caida == 1 and tiempo_vuelta is not None,
         f"limite 2 s (el servidor revisa cada 2 s): sin_respuesta a los {tiempo_caida:.1f} s, "
         f"alertas nodo_sin_respuesta = {alertas_caida}; nodo_recuperado en {tiempo_vuelta:.2f} s")

# ---------------- 4. F8 y F10: API REST sobre HTTPS con tokens ----------------
intentos_rest = contar_intentos("REST")
with socket.create_connection((HOST, PUERTO_REST), timeout=5) as crudo:
    with CONTEXTO.wrap_socket(crudo, server_hostname="localhost") as cifrado:
        version_tls = cifrado.version()
        # Se manda una peticion completa y se lee la respuesta antes de cerrar;
        # si se cierra sin pedir nada, el servidor seguro imprime un BrokenPipeError
        cifrado.sendall(f"GET /api/nodos HTTP/1.0\r\nX-Operator-Token: {TOKEN_OPERADOR}\r\n\r\n".encode("utf-8"))
        while cifrado.recv(4096):
            pass
try:
    urllib.request.urlopen(f"http://{HOST}:{PUERTO_REST}/api/nodos", timeout=3)
    http_plano_rechazado = False
except Exception:
    http_plano_rechazado = True
con_token = rest("/api/nodos")[0]
sin_token = rest("/api/nodos", None)[0]
token_falso = rest("/api/nodos", "token-falso")[0]
nuevos_rest = contar_intentos("REST") - intentos_rest
reportar(4, "F8/F10 API REST sobre HTTPS",
         version_tls in ("TLSv1.2", "TLSv1.3") and http_plano_rechazado
         and (con_token, sin_token, token_falso) == (200, 401, 401) and nuevos_rest == 2,
         f"{version_tls}, HTTP sin cifrar rechazado; con token = {con_token}, sin token = {sin_token}, "
         f"token falso = {token_falso}, intentos REST registrados = {nuevos_rest}")

# ---------------- 5. Concurrencia ----------------
# Un cliente lento ocupa una conexion sin enviar nada mientras los demas trabajan.
cliente_lento = socket.create_connection((HOST, PUERTO_TCP), timeout=5)
AGENTES, CONSULTAS = 10, 5
barrera = threading.Barrier(AGENTES + CONSULTAS)  # todos arrancan al mismo tiempo
ids = [str(uuid.uuid4()) for _ in range(AGENTES)]
respuestas_tcp = []
respuestas_rest = []


def agente(evento_id):
    barrera.wait()
    respuestas_tcp.append(enviar_evento(TOKEN, evento_id))


def operador():
    barrera.wait()
    respuestas_rest.append(rest("/api/nodos")[0])


hilos = [threading.Thread(target=agente, args=(i,)) for i in ids]
hilos += [threading.Thread(target=operador) for _ in range(CONSULTAS)]
inicio = time.time()
for hilo in hilos:
    hilo.start()
for hilo in hilos:
    hilo.join()
duracion = time.time() - inicio
cliente_lento.close()
acks = sorted(r["evento_id"] for r in respuestas_tcp if r["tipo"] == "ack")
guardados = len(set(ids) & eventos_guardados())
reportar(5, "Concurrencia",
         acks == sorted(ids) and guardados == AGENTES and respuestas_rest.count(200) == CONSULTAS,
         f"{AGENTES} agentes TCP y {CONSULTAS} consultas REST a la vez, con 1 cliente lento conectado: "
         f"{len(acks)}/{AGENTES} ACK, {guardados} eventos guardados, "
         f"{respuestas_rest.count(200)}/{CONSULTAS} respuestas 200, en {duracion:.2f} s")

# ---------------- 6. Tolerancia a fallos ----------------
evento_cortado = str(uuid.uuid4())
mitad = linea_evento(TOKEN, evento_cortado)[:60]
# a) medio evento y desconexion abrupta (RST en lugar de cierre normal)
cliente = socket.create_connection((HOST, PUERTO_TCP))
cliente.sendall(mitad)
cliente.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
cliente.close()
# b) medio evento y cierre normal
cliente = socket.create_connection((HOST, PUERTO_TCP))
cliente.sendall(mitad)
cliente.close()
# c) datos que no son JSON, por TCP y por UDP
with socket.create_connection((HOST, PUERTO_TCP), timeout=5) as cliente:
    cliente.sendall(b"esto no es json\n")
    respuesta_basura = json.loads(cliente.recv(1024).decode("utf-8"))
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cliente:
    cliente.sendto(b"\xff\xfe basura", (HOST, PUERTO_UDP))
# d) handshake TLS cortado a la mitad
cliente = socket.create_connection((HOST, PUERTO_REST))
cliente.sendall(b"\x16\x03\x01\x00")
cliente.close()
time.sleep(1)
servidores_vivos = all(puerto_abierto(p) for p in (PUERTO_TCP, PUERTO_REST, PUERTO_RPC))
siguiente = enviar_evento(TOKEN, str(uuid.uuid4()))
rest_despues = rest("/api/nodos")[0]
cortado_descartado = evento_cortado not in eventos_guardados()
reportar(6, "Tolerancia a fallos",
         servidores_vivos and respuesta_basura["tipo"] == "error" and siguiente["tipo"] == "ack"
         and rest_despues == 200 and cortado_descartado,
         f"servidores activos = {servidores_vivos}, basura TCP = {respuesta_basura['tipo']}, "
         f"evento incompleto descartado = {cortado_descartado}, siguiente evento = {siguiente['tipo']}, "
         f"REST = {rest_despues}")

print(f"\nTotal: {sum(resultados)} de {len(resultados)} casos pasan")
