# Servidor central: recepción, alertas y almacenamiento

Integrante 2 (Joshua Caballero Sordo). Funcionalidades F4 a F7 de la Práctica 11, Parte B.

Solo usa la librería estándar de Python 3 (`socket`, `threading`, `concurrent.futures`, `json`, `sqlite3`, `hashlib`). No hay que instalar nada.

| Funcionalidad | Proceso DFD | Archivo |
|---|---|---|
| F4. Recepción y validación de latidos UDP | 2.0 | `receptor_udp.py` |
| F5. Recepción concurrente de eventos por TCP (pool de hilos + ACK) | 2.0 | `receptor_tcp.py` |
| F6. Umbrales y nodos sin respuesta | 3.0 | `evaluador.py` |
| F7. Almacenamiento y consulta en SQLite | D1, D2 | `almacenamiento.py` |
| Programa principal (arranca los tres hilos) | | `servidor_central.py` |
| Formato de los mensajes y su validación | | `protocolo.py` |
| Constantes (puertos, límites, umbrales) | | `config.py` |

**Integrantes 1 y 3:** lo que deben considerar para conectar el agente, la API REST y XML-RPC con este servidor está en [`INTEGRACION.md`](INTEGRACION.md).

Herramientas de apoyo:

- `registrar_nodo.py`: da de alta un nodo y genera su token, o cambia sus umbrales. Es provisional hasta que se integre F12 (XML-RPC), que debe llamar a los mismos métodos de `Almacenamiento`.
- `simulador_agente.py`: envía un latido o un evento con el formato del protocolo, para probar sin un nodo real.
- `consultar.py`: muestra nodos, métricas, eventos y alertas con filtros.

## Cómo funciona

```
agente ──latido UDP:5001──▶ receptor_udp ─┐
                                          ├─▶ evaluador (umbrales) ─▶ almacenamiento (SQLite)
agente ──evento TCP:5002──▶ receptor_tcp ─┘          ▲
        ◀──── ACK ────────  (pool de 8 hilos)        │
                                       hilo vigilante (cada 2 s busca nodos callados)
```

`servidor_central.py` arranca tres hilos: el receptor UDP, el receptor TCP y el vigilante. El hilo principal solo espera el Ctrl+C.

## Cómo ejecutarlo (desde la carpeta `servidor/`)

```bash
# Terminal 1: servidor (Ctrl+C para detenerlo)
python3 servidor_central.py

# Terminal 2: registrar el nodo y copiar el token que imprime
python3 registrar_nodo.py alta PC-LAB-01

# (Opcional) cambiar umbrales de ese nodo
python3 registrar_nodo.py umbrales PC-LAB-01 cpu_max=80 latidos_perdidos=4

# Enviar un latido con CPU al 95 % y un evento crítico
python3 simulador_agente.py latido PC-LAB-01 <TOKEN> 95
python3 simulador_agente.py evento PC-LAB-01 <TOKEN> accesos_fallidos

# Ver lo que quedó guardado
python3 consultar.py nodos
python3 consultar.py alertas --nodo PC-LAB-01 --desde 2026-12-08
```

Para probar desde otra computadora, cambie la constante `SERVIDOR` de `simulador_agente.py` por la IP del servidor. Si pasan más de `intervalo_latido × latidos_perdidos` segundos sin latidos (15 s por defecto), el nodo pasa a `sin_respuesta`.

Pruebas automáticas (24 pruebas, incluyen sockets reales y 10 agentes simultáneos):

```bash
python3 -m unittest -v
```

## Protocolo agente ↔ servidor

Todos los mensajes son objetos JSON en UTF-8. `marca_tiempo` está en segundos (`time.time()`).

### Latido: UDP, puerto 5001 (F2 → F4)

Un datagrama por latido. No lleva delimitador y no recibe respuesta.

```json
{
  "tipo": "latido",
  "nodo_id": "PC-LAB-01",
  "token": "<token del nodo>",
  "marca_tiempo": 1765230000.5,
  "metricas": {"cpu": 12.5, "memoria": 41.0, "disco": 63.2},
  "servicios": {"ssh": true, "nginx": false}
}
```

- `cpu`, `memoria` y `disco` son porcentajes de 0 a 100 (lo que da `psutil`).
- `servicios` es opcional.
- Se descarta cualquier datagrama que no sea JSON, que no cumpla el formato o cuyo token no corresponda al `nodo_id`. El motivo aparece en la terminal del servidor, y si fue por token falso también se guarda en la tabla `intentos_invalidos` (F10).

### Evento crítico: TCP, puerto 5002 (F3 → F5)

Cada evento es una línea JSON terminada en `\n` (framing por delimitador). En una misma conexión se pueden enviar varios eventos, y el servidor responde una línea por cada uno.

```json
{"tipo": "evento", "evento_id": "6f1c…", "nodo_id": "PC-LAB-01", "token": "<token>",
 "marca_tiempo": 1765230000.5, "categoria": "accesos_fallidos",
 "detalle": {"intentos": 5, "usuario": "root"}}
```

- `categoria`: `servicio_detenido` o `accesos_fallidos`.
- `detalle`: objeto libre y opcional.
- `evento_id`: debe ser único (por ejemplo `str(uuid.uuid4())`) y **mantenerse igual en cada reintento**. Así el servidor reconoce el reintento, no guarda el evento dos veces y vuelve a enviar el ACK.

Respuestas:

```json
{"tipo": "ack", "evento_id": "6f1c…"}
{"tipo": "error", "motivo": "token no valido para el nodo"}
```

El agente reintenta solo si no recibe respuesta (timeout o conexión rechazada). Un `error` significa que el mensaje está mal, y reintentarlo no lo arregla. Si el agente se queda 10 s sin enviar nada, el servidor cierra la conexión.

## Almacenamiento (`monitoreo.db`)

| Tabla | Almacén | Contenido |
|---|---|---|
| `nodos` | D1 "Nodos y métricas" | estado (`sin_datos`, `en_linea`, `sin_respuesta`), último latido, IP, servicios y hash SHA-256 del token (el token es dato de D4, ver nota) |
| `metricas` | D1 "Nodos y métricas" | historial de CPU, memoria y disco de cada latido |
| `eventos` | D2 "Eventos y alertas" | eventos críticos (la clave primaria es `evento_id`) |
| `alertas` | D2 "Eventos y alertas" | nodo, tipo, severidad, mensaje y hora (`registrado_en`). Tipos: `cpu_alta`, `memoria_alta`, `disco_alta`, `servicio_detenido`, `accesos_fallidos`, `nodo_sin_respuesta`, `nodo_recuperado` |
| `umbrales` | D5 "Configuración y umbrales" | umbrales propios de cada nodo; si un nodo no tiene, se usan los de `config.py` |
| `intentos_invalidos` | D4 "Credenciales y tokens" | latidos (`canal` UDP) y eventos (`canal` TCP) con token falso: hora, canal, IP de origen y motivo. Es la misma tabla que usa `seguridad.py` de Javier para REST y XML-RPC |

Nota: en el DFD, el proceso 2.0 lee los "Tokens de nodos" de D4 (Credenciales y tokens), que administra el Integrante 3 (F10 y F12). Mientras se integra, el hash del token vive en la tabla `nodos`, y todo pasa por `Almacenamiento.verificar_token()`. Si D4 se mueve a otra tabla, solo cambia ese método.

Métodos de consulta para la API REST (F9): `listar_nodos()`, `consultar_metricas()`, `consultar_eventos()` y `consultar_alertas()`. Aceptan `nodo_id`, tipo o categoría, `desde` (incluida) y `hasta` (no incluida) como fechas ISO (`2026-12-08` o `2026-12-08T15:00:00`), y `limite`. Devuelven listas de diccionarios, listas para `jsonify`.

Métodos para F12: `registrar_nodo(nodo_id, token)` y `configurar_umbrales(nodo_id, {"cpu_max": 80, ...})`.

Reglas de alertas (F6):

- Una métrica genera alerta **cuando cruza** su umbral, no en cada latido. Si baja y vuelve a subir, se alerta otra vez.
- Todo evento crítico genera una alerta de severidad alta.
- Un nodo pasa a `sin_respuesta` si no envía latidos durante más de `intervalo_latido × latidos_perdidos` segundos. Cuando vuelve, se registra `nodo_recuperado`.

## Cumplimiento de la Práctica 11, Parte B

| Requisito | Dónde se cumple |
|---|---|
| F4: escuchar en un puerto UDP | `receptor_udp.crear_socket_udp()`, puerto 5001 |
| F4: descartar datagramas mal formados | `protocolo.decodificar()` + `validar_latido()` |
| F4: descartar token no registrado (D4 → 2.0) | `Almacenamiento.verificar_token()` en `receptor_udp.procesar_latido()` |
| F4: actualizar el último latido por nodo en D1 | `Almacenamiento.guardar_latido()` (tablas `nodos` y `metricas`) |
| F5: aceptar conexiones TCP y entregarlas a un pool de hilos | `receptor_tcp.atender_eventos()` con `ThreadPoolExecutor` |
| F5: validar el evento, guardarlo en D2 y responder ACK | `receptor_tcp.procesar_evento()` |
| F3/F5: identificador único y reintentos hasta recibir ACK | `INSERT OR IGNORE` por `evento_id`: el reintento recibe ACK sin duplicarse |
| F6: comparar métricas con los umbrales (D5) | `EvaluadorAlertas.revisar_umbrales()` |
| F6: revisar la antigüedad del último latido (D1), con un número configurable de intervalos | `EvaluadorAlertas.revisar_nodos_sin_respuesta()` con `intervalo_latido × latidos_perdidos` |
| F6: marcar el nodo sin respuesta y generar la alerta | estado `sin_respuesta` en D1 + alerta `nodo_sin_respuesta` en D2 |
| F6: alertas con nodo, tipo, severidad y hora, en D2 | `Almacenamiento.guardar_alerta()` |
| F7: SQLite con estado de nodos, historial de métricas, eventos y alertas | `almacenamiento.py` |
| F7: consulta por nodo, tipo y rango de fechas | `consultar_metricas()`, `consultar_eventos()`, `consultar_alertas()` |
| F10 (parte del 2.0): registrar los latidos y eventos con token inválido | `Almacenamiento.registrar_intento_invalido()` en `procesar_latido()` y `procesar_evento()` |

Sustento en los artículos (sección 5 de la Parte B): Yahya et al. (2017) y Zhang (2026) para el servidor UDP con JSON y SQLite; Delos Santos et al. (2025) para atender varios clientes a la vez; Adeyefa (2026) para los umbrales configurables y la detección de nodos fuera de línea. El pool de hilos es aporte del equipo.

## Relación con los fascículos del curso

- Fascículo 1: ciclos de vida del servidor TCP (`socket → bind → listen → accept`) y UDP (`socket → bind → recvfrom`), `SO_REUSEADDR` y `settimeout`.
- Fascículo 1: framing con delimitador `\n` y buffer (`while "\n" in buffer: ... split("\n", 1)`). Aquí el buffer acumula bytes en lugar de texto, para no partir letras de varios bytes como la ñ.
- Fascículo 1: ENVIAR = ENCODE, RECIBIR = DECODE, en UTF-8.
- Fascículo 2: `json.dumps` / `json.loads` y validación de datos con `isinstance` y `.get()`, devolviendo el motivo del error como en la API de incidentes.
- Lo que **no** viene en los fascículos y se agregó porque F5 y F7 lo piden:
  - `ThreadPoolExecutor` (pool de hilos), `threading.Thread` y `threading.Lock`;
  - SQLite con consultas parametrizadas (`?`);
  - hash de tokens con `hashlib.sha256`.
