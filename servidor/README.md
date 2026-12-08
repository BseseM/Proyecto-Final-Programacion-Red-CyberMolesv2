# Servidor central: recepción, alertas y almacenamiento

Integrante 2 (Joshua Caballero Sordo). Funcionalidades F4 a F7 de la Práctica 11, Parte B.

Solo usa la librería estándar de Python 3 (`socket`, `threading`, `concurrent.futures`, `json`, `sqlite3`). No hay que instalar nada.

| Funcionalidad | Proceso DFD | Archivo |
|---|---|---|
| F4. Recepción y validación de latidos UDP | 2.0 | `receptor_udp.py` |
| F5. Recepción concurrente de eventos por TCP (pool de hilos + ACK) | 2.0 | `receptor_tcp.py` |
| F6. Umbrales y nodos sin respuesta | 3.0 | `evaluador.py` |
| F7. Almacenamiento y consulta en SQLite | D1, D2 | `almacenamiento.py` |
| Programa principal (arranca los tres hilos) | | `servidor_central.py` |
| Contrato de mensajes y validación | | `protocolo.py` |
| Constantes (puertos, límites, umbrales) | | `config.py` |

Herramientas de apoyo:

- `registrar_nodo.py`: da de alta un nodo y genera su token, o cambia umbrales. Es provisional hasta que se integre F12 (XML-RPC), que debe llamar a los mismos métodos de `Almacenamiento`.
- `simulador_agente.py`: envía latidos y eventos con el formato del protocolo para probar sin un nodo real.
- `consultar.py`: muestra nodos, métricas, eventos y alertas con filtros.

## Cómo ejecutarlo (desde la carpeta `servidor/`)

```bash
# Terminal 1: servidor (Ctrl+C para detenerlo)
python3 servidor_central.py

# Terminal 2: registrar el nodo y copiar el token que imprime
python3 registrar_nodo.py PC-LAB-01

# Enviar un latido con CPU alta y un evento crítico
python3 simulador_agente.py PC-LAB-01 <TOKEN> latido --cpu 95
python3 simulador_agente.py PC-LAB-01 <TOKEN> evento accesos_fallidos

# Ver lo que quedó guardado
python3 consultar.py nodos
python3 consultar.py alertas --nodo PC-LAB-01 --desde 2026-12-08
```

Para probar contra otra computadora, use `--servidor <IP>` en el simulador. Si ya pasaron `intervalo_latido × latidos_perdidos` segundos (15 s por defecto) sin latidos, el nodo aparece como `sin_respuesta`.

Pruebas automáticas (23 pruebas, incluyen sockets reales y 10 agentes simultáneos):

```bash
python3 -m unittest -v
```

## Protocolo agente ↔ servidor

Todos los mensajes son objetos JSON en UTF-8. `marca_tiempo` está en segundos epoch (`time.time()`).

### Latido: UDP, puerto 5001 (F2 → F4)

Un datagrama por latido, sin delimitador y sin respuesta.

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
- Se descarta, sin avisar, cualquier datagrama que no sea JSON, que no cumpla el formato o cuyo token no corresponda al `nodo_id`.

### Evento crítico: TCP, puerto 5002 (F3 → F5)

Cada evento es una línea JSON terminada en `\n` (framing por delimitador). En una misma conexión se pueden enviar varios eventos; el servidor responde una línea por cada uno.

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

El agente reintenta solo si no recibe respuesta (timeout o conexión rechazada). Un `error` significa que el mensaje está mal y reintentarlo no lo arregla. Si el agente se queda 10 s sin enviar nada, el servidor cierra la conexión.

## Almacenamiento (`monitoreo.db`)

| Tabla | Almacén | Contenido |
|---|---|---|
| `nodos` | D1 (y tokens de D4) | estado (`sin_datos`, `en_linea`, `sin_respuesta`), último latido, IP, servicios, hash SHA-256 del token |
| `metricas` | D2 | historial de CPU, memoria y disco por latido |
| `eventos` | D2 | eventos críticos (clave primaria `evento_id`) |
| `alertas` | D2 | `cpu_alta`, `memoria_alta`, `disco_alta`, `servicio_detenido`, `accesos_fallidos`, `nodo_sin_respuesta`, `nodo_recuperado` |
| `umbrales` | D5 | por nodo o globales (`nodo_id = "*"`); si no hay, los de `config.py` |

Métodos de consulta para la API REST (F9): `listar_nodos()`, `consultar_metricas()`, `consultar_eventos()` y `consultar_alertas()`. Aceptan `nodo_id`, tipo o categoría, `desde` (inclusivo) y `hasta` (exclusivo) en ISO 8601, y `limite`. Devuelven listas de diccionarios listas para `jsonify`.

Reglas de alertas (F6):

- Una métrica genera alerta **cuando cruza** su umbral, no en cada latido. Si baja y vuelve a subir, se alerta otra vez.
- Todo evento crítico genera una alerta de severidad alta.
- Un nodo pasa a `sin_respuesta` si no envía latidos durante más de `intervalo_latido × latidos_perdidos` segundos. Al volver, se registra `nodo_recuperado`.

## Relación con los fascículos del curso

- Fascículo 1, Temas 14 y 16: ciclos de vida TCP (`socket → bind → listen → accept`) y UDP (`socket → bind → recvfrom`).
- Fascículo 1, Tema 15: bloqueo y `settimeout`; framing con delimitador `\n` y buffer. Aquí el buffer acumula bytes en lugar de texto, para no partir caracteres de varios bytes como la ñ.
- Fascículo 1, Tema 8: encode y decode en UTF-8.
- Fascículo 2, Tema 1: `json.dumps` y `json.loads` (serializar no es lo mismo que codificar).
- Fascículo 2, Tema 8: validación de datos de entrada al estilo de la Práctica 12.
- Lo que **no** viene en los fascículos y se agregó porque F5 y F7 lo piden:
  - `ThreadPoolExecutor` (pool de hilos) y `threading.Lock`;
  - SQLite con consultas parametrizadas;
  - hash de tokens con `hashlib` y `hmac.compare_digest`.
