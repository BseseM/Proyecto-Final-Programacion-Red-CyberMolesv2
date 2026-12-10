# Guía de integración con el servidor central (F4–F7)

Autor: Joshua Caballero Sordo (Integrante 2). Rama: `servidor-central`.

Este documento explica qué deben tomar en cuenta **Brayan (agente, F1–F3)** y **Javier (HTTPS, REST, tokens y XML-RPC, F8–F12)** para conectar sus partes con el servidor central. El detalle técnico completo está en [`README.md`](README.md).

## Resumen de lo que ofrece el servidor central

| Qué | Valor |
|---|---|
| Latidos | UDP, puerto **5001**, un objeto JSON por datagrama, sin respuesta |
| Eventos críticos | TCP, puerto **5002**, una línea JSON terminada en `\n` por evento; responde `ack` o `error` |
| Base de datos | SQLite en `servidor/monitoreo.db` (se crea sola) |
| Acceso a los datos | clase `Almacenamiento` de `servidor/almacenamiento.py` |
| Constantes | `servidor/config.py` (puertos, umbrales predeterminados) |
| Para probar sin el otro | `simulador_agente.py` (hace de agente), `registrar_nodo.py` (hace de F12), `consultar.py` (hace de F9) |

Puertos ocupados: **5001/udp y 5002/tcp**. El servidor HTTPS de Javier debe usar otro (por ejemplo, 8443).

---

## Para Brayan: agente de nodo (F1, F2, F3)

### Estado actual de `agente/agente.py` (rama `agente-nodo`)

Hay que corregir esto para que el servidor acepte los latidos:

1. `metricas.encode*("utf-8")` es un error de sintaxis (sobra el `*`). Además, `metricas` es una **tupla** y las tuplas no tienen `.encode()`. Hay que armar un **diccionario** y serializarlo con `json.dumps` antes de codificarlo.
2. La tupla va en orden `(memoria, disco, cpu)`. El servidor espera un objeto con **nombres**: `{"cpu": ..., "memoria": ..., "disco": ...}`, así que el orden deja de importar.
3. Falta enviar `tipo`, `nodo_id`, `token` y `marca_tiempo`. Sin ellos el servidor **descarta** el latido. El motivo aparece en la terminal del servidor.

### Latido UDP (F2 → F4)

```python
import json, socket, time
import psutil

SERVIDOR = ("192.168.1.10", 5001)      # IP del servidor central
NODO_ID = "PC-LAB-01"                   # debe ser el MISMO con el que se registro el nodo
TOKEN = "el token que dio registrar_nodo.py"
INTERVALO_LATIDO = 5                    # debe coincidir con intervalo_latido del servidor

latido = {
    "tipo": "latido",
    "nodo_id": NODO_ID,
    "token": TOKEN,
    "marca_tiempo": time.time(),
    "metricas": {
        "cpu": psutil.cpu_percent(interval=1),
        "memoria": psutil.virtual_memory().percent,
        "disco": psutil.disk_usage("/").percent,
    },
    "servicios": {"ssh": True, "nginx": False},   # opcional: True = activo
}
cliente = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
cliente.sendto(json.dumps(latido).encode("utf-8"), SERVIDOR)   # dict -> texto -> bytes
```

Reglas que revisa el servidor:

- `cpu`, `memoria` y `disco` son **números del 0 al 100**. Lo que devuelve `psutil` ya cumple.
- `nodo_id` y `token` deben coincidir con un nodo **registrado**. Si no, se descarta.
- `servicios` es opcional. Si se envía, debe ser un objeto `{"nombre": true/false}`.
- **El intervalo importa:** si pasan más de `intervalo_latido × latidos_perdidos` segundos sin latidos (5 × 3 = 15 s por defecto), el servidor marca el nodo como `sin_respuesta` y genera una alerta. Si el agente manda latidos cada 20 s, el nodo saldría caído todo el tiempo. Usen el mismo intervalo que el servidor; cuando F12 esté listo, ese valor saldrá de D5.
- En Windows, `psutil.disk_usage("/")` mide la unidad actual. Si hace falta, usen `"C:\\"`.

### Evento crítico TCP (F3 → F5)

```python
import json, socket, time, uuid

evento = {
    "tipo": "evento",
    "evento_id": str(uuid.uuid4()),      # se genera UNA vez y se reusa en cada reintento
    "nodo_id": NODO_ID,
    "token": TOKEN,
    "marca_tiempo": time.time(),
    "categoria": "accesos_fallidos",     # o "servicio_detenido"
    "detalle": {"intentos": 5, "usuario": "root"},   # opcional, objeto libre
}

cliente = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
cliente.settimeout(5)
cliente.connect(("192.168.1.10", 5002))
cliente.sendall((json.dumps(evento) + "\n").encode("utf-8"))   # el "\n" es obligatorio

buffer = b""
while b"\n" not in buffer:                 # framing: leer hasta el delimitador
    datos = cliente.recv(1024)
    if not datos:
        break
    buffer += datos
respuesta = json.loads(buffer.split(b"\n", 1)[0].decode("utf-8"))
cliente.close()
```

Respuestas posibles:

| Respuesta | Qué hacer |
|---|---|
| `{"tipo": "ack", "evento_id": "..."}` | Evento guardado. Ya no reintentar. |
| `{"tipo": "error", "motivo": "..."}` | El mensaje está mal (formato o token). **No reintentar**: hay que corregir el agente. |
| `socket.timeout`, `ConnectionRefusedError` u otro `OSError` | No llegó confirmación. **Reintentar con el mismo `evento_id`**. |

- El `evento_id` debe ser el mismo en todos los reintentos. Así el servidor reconoce el repetido: responde `ack` otra vez sin guardarlo dos veces ni duplicar la alerta.
- Solo existen dos categorías: `servicio_detenido` y `accesos_fallidos`. Cualquier otra recibe `error`.
- Si la conexión se queda 10 s sin enviar nada, el servidor la cierra. Lo mejor es abrir la conexión, enviar, leer el ACK y cerrarla.
- Se pueden mandar varios eventos en una misma conexión, cada uno con su `\n`. Llega una respuesta por evento, en el mismo orden.

### Cómo probar el agente contra el servidor

```bash
cd servidor
python3 servidor_central.py                         # terminal 1
python3 registrar_nodo.py alta PC-LAB-01            # terminal 2: copiar el token al agente
python3 ../agente/agente.py                         # ejecutar el agente
python3 consultar.py nodos                          # debe aparecer en_linea
python3 consultar.py alertas --nodo PC-LAB-01
```

`simulador_agente.py` es un ejemplo completo y funcional de ambos envíos.

---

## Para Javier: HTTPS, API REST, tokens y XML-RPC (F8–F12)

### Cómo usar los datos del servidor central

Todo se lee y se escribe con la clase `Almacenamiento`. **No escriban SQL directo sobre mis tablas**: si cambia el esquema, solo hay que actualizar esa clase.

```python
import os, sys

# Mis modulos se importan entre si como "from config import ...",
# por eso la carpeta servidor/ debe estar en el path de Python.
CARPETA_SERVIDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "servidor")
sys.path.insert(0, CARPETA_SERVIDOR)

from almacenamiento import Almacenamiento
from config import RUTA_BASE_DATOS

almacenamiento = Almacenamiento(RUTA_BASE_DATOS)   # misma base que usa el servidor central
```

(Si sus archivos quedan dentro de `servidor/`, no necesitan el `sys.path`.)

- **Pueden correr en otro proceso.** Flask/HTTPS y `servidor_central.py` pueden ser programas separados en la misma máquina, compartiendo `monitoreo.db`. SQLite maneja el acceso de los dos, y cada escritura espera hasta 10 s si la base está ocupada.
- **Es seguro con hilos.** Cada método abre y cierra su propia conexión, así que un mismo objeto `Almacenamiento` sirve para todas las peticiones de Flask.

### F9: API REST de consulta (proceso 4.0)

| Método | Filtros | Cada elemento devuelto |
|---|---|---|
| `listar_nodos()` | — | `nodo_id`, `estado`, `ultimo_latido` (fecha ISO o `None`), `ultima_ip`, `servicios` (dict) |
| `consultar_metricas(nodo_id, desde, hasta, limite)` | todos opcionales | `id`, `nodo_id`, `registrado_en`, `cpu`, `memoria`, `disco` |
| `consultar_eventos(nodo_id, categoria, desde, hasta, limite)` | todos opcionales | `evento_id`, `nodo_id`, `registrado_en`, `categoria`, `detalle` (dict), `ip_origen` |
| `consultar_alertas(nodo_id, tipo, desde, hasta, limite)` | todos opcionales | `id`, `nodo_id`, `registrado_en`, `tipo`, `severidad`, `mensaje` |

- Devuelven **listas de diccionarios**: van directo a `jsonify(...)`.
- Vienen ordenadas de la más reciente a la más antigua. `limite` vale 100 por defecto.
- `desde` (incluida) y `hasta` (no incluida) son texto ISO: `"2026-12-08"` o `"2026-12-08T15:00:00"`. Validen el formato en la API antes de pasarlo, por ejemplo con `datetime.fromisoformat()`.
- Un filtro en `None` no se aplica. Ejemplo de ruta: `request.args.get("nodo")` → `consultar_alertas(nodo_id=..., tipo=request.args.get("tipo"), ...)`.
- `limite` debe ser `int`. Conviertan `request.args.get("limite", type=int)` y pongan un máximo.

Valores fijos, útiles para el tablero:

- Estados de nodo: `sin_datos` (registrado pero sin latidos todavía), `en_linea`, `sin_respuesta`.
- Tipos de alerta: `cpu_alta`, `memoria_alta`, `disco_alta`, `servicio_detenido`, `accesos_fallidos`, `nodo_sin_respuesta`, `nodo_recuperado`.
- Severidades: `baja`, `media`, `alta`.

### F12: alta de nodos y umbrales (proceso 5.0)

`registrar_nodo.py` es provisional. Su XML-RPC debe llamar a estos dos métodos:

```python
import secrets
from xmlrpc.server import Fault

token = secrets.token_hex(16)            # secrets, no random: es una credencial
try:
    almacenamiento.registrar_nodo(nodo_id, token)
except ValueError as error:              # el nodo ya existe
    raise Fault(1, str(error))
# Devolver el token al administrador UNA vez: solo se guarda su hash.

try:
    almacenamiento.configurar_umbrales(nodo_id, {"cpu_max": 80, "intervalo_latido": 10})
except ValueError as error:              # clave desconocida
    raise Fault(2, str(error))
```

- Claves válidas para umbrales: `cpu_max`, `memoria_max`, `disco_max` (porcentajes), `intervalo_latido` (segundos) y `latidos_perdidos` (entero). Se pueden mandar solo las que cambian; las demás se conservan.
- Validen los valores en XML-RPC antes de guardarlos (porcentajes de 0 a 100, intervalo > 0, `latidos_perdidos` ≥ 1). `configurar_umbrales()` solo rechaza claves desconocidas.
- Si cambian `intervalo_latido`, el agente debe recibir el mismo valor (D5 → 1.0 en el DFD). Si no, el servidor marcaría el nodo como caído o tardaría en detectarlo.
- **Servicios vigilados** (también D5 según F12) no están en mis tablas, porque yo no los uso. Pueden agregar su propia tabla en la misma base, por ejemplo `servicios_vigilados`, con `CREATE TABLE IF NOT EXISTS`.

### F10: tokens y credenciales (D4)

- El token de cada nodo se guarda como **hash SHA-256** en la columna `nodos.hash_token`, nunca en claro. La comparación la hace `Almacenamiento.verificar_token(nodo_id, token)`.
- En el DFD, D4 es "Credenciales y tokens" y le pertenece a usted. Si deciden guardar los tokens de nodo en su propia tabla de D4, **solo hay que cambiar `verificar_token()` y `registrar_nodo()`**. Los receptores UDP y TCP no se tocan. Avísenme para cambiarlo juntos.
- Las credenciales de operadores y administradores pueden ir en sus propias tablas en la misma base.
- **Registro de intentos inválidos (F10):** los latidos y eventos con token falso se guardan en su tabla `intentos_invalidos` con `Almacenamiento.registrar_intento_invalido(canal, origen, motivo)`, con `canal` igual a `"UDP"` o `"TCP"`. Mi esquema crea la tabla con las mismas columnas que `seguridad.py` (`CREATE TABLE IF NOT EXISTS`), así que da igual qué servidor arranque primero. Los mensajes mal formados (JSON roto o campos faltantes) no se guardan ahí, solo se muestran en la terminal.

### F8 y F11

- No dependen directamente de mi parte. Solo cuiden no usar los puertos 5001 y 5002.
- `llave.pem` y los certificados ya están en `.gitignore` (`*.pem`, `*.key`).
- Las órdenes de control (D3) no tocan mis tablas. Si "aislar nodo" debe reflejarse en el tablero, coordinemos un estado nuevo antes de agregarlo.

---

## Lo que no hay que cambiar sin avisar

Estos son los "contratos" entre las tres partes. Si alguien necesita cambiarlos, hay que avisar al equipo:

- Los **campos** de los mensajes de latido y evento, y sus nombres.
- Los **puertos** 5001/udp y 5002/tcp.
- Los **nombres y parámetros** de los métodos públicos de `Almacenamiento`.
- Las **tablas** `nodos`, `metricas`, `eventos`, `alertas` y `umbrales`. Pueden agregar tablas nuevas, pero no modificar estas.
- Las **columnas** de `intentos_invalidos` (`registrado_en`, `canal`, `origen`, `motivo`): la usamos los dos.

## Lista para la prueba conjunta

- [ ] El agente de Brayan envía JSON con el formato de este documento, y el servidor no muestra "Latido descartado".
- [ ] El intervalo del agente coincide con `intervalo_latido`.
- [ ] Un evento del agente recibe `ack`, y al reintentarlo no se duplica en `consultar.py eventos`.
- [ ] Al detener el agente, después de unos 15 s aparece la alerta `nodo_sin_respuesta`; al encenderlo de nuevo, `nodo_recuperado`.
- [ ] La API de Javier muestra los mismos nodos y alertas que `consultar.py`.
- [ ] Un nodo dado de alta por XML-RPC (F12) puede enviar latidos con el token que recibió.
- [ ] Un cambio de umbral por XML-RPC (por ejemplo `cpu_max=50`) genera `cpu_alta` en el siguiente latido que lo supere.
