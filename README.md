# Sistema centralizado de monitoreo de seguridad y telemetría para infraestructura de servidores locales

Proyecto final de la EE Programación en Red, Universidad Veracruzana. Equipo **CyberMoles v2**.

| Integrante | Parte | Funcionalidades | Carpeta |
|---|---|---|---|
| Brayan Usciel Seseña Hidalgo | Agente de nodo | F1 a F3 | [`agente/`](agente/README.md) |
| Joshua Caballero Sordo | Servidor central: recepción, alertas y almacenamiento | F4 a F7 | [`servidor/`](servidor/README.md) |
| Javier Patiño González | Servicios seguros: HTTPS, API REST, tokens y XML-RPC | F8 a F12 | [`Servidor_Monitoreo/`](Servidor_Monitoreo/README.md) |

## Descripción

Un agente ligero corre en cada servidor de la red local. Mide CPU, memoria y disco, revisa que los servicios vigilados sigan activos y lee el registro de autenticación para detectar intentos de acceso fallidos. Cada pocos segundos envía un latido por UDP; cuando detecta algo grave (un servicio detenido o varios accesos fallidos) lo reporta por TCP y reintenta hasta recibir la confirmación (ACK).

El servidor central recibe esos mensajes, valida el token de cada nodo, compara las métricas con los umbrales configurados, marca como "sin respuesta" a los nodos que dejan de enviar latidos y guarda todo en SQLite. Sobre la misma base de datos, el servidor seguro ofrece una API REST de consulta para los operadores y un canal XML-RPC para que el administrador dé de alta nodos, cambie umbrales y envíe órdenes remotas (reiniciar un servicio o aislar un nodo), todo sobre HTTPS con un certificado autofirmado.

Todo está escrito con la librería estándar de Python (`socket`, `threading`, `ssl`, `sqlite3`, `xmlrpc`, `http.server`); solo el agente necesita `psutil`.

## Arquitectura

```
           latido UDP :5001
 agente ───────────────────▶ servidor central ──▶ monitoreo.db (SQLite)
 (cada     evento TCP :5002   (F4 a F7)                  ▲
  nodo)  ◀────── ACK ───────                             │
   │                                                     │
   │  recoge órdenes y reporta              servidor seguro (F8 a F12)
   └──── resultado (XML-RPC :8444) ───────▶  API REST HTTPS :8443  ◀── operador
                                             XML-RPC HTTPS  :8444  ◀── administrador
```

Los dos servidores comparten la base de datos `servidor/monitoreo.db`: el servidor seguro la lee y escribe con la misma clase `Almacenamiento` del servidor central.

## Estructura del repositorio

```
agente/                agente de nodo (F1 a F3, y el lado del agente de F11)
servidor/              servidor central (F4 a F7) y sus pruebas unitarias
Servidor_Monitoreo/    servidor seguro: HTTPS, API REST, tokens y XML-RPC (F8 a F12)
pruebas/               prueba del sistema completo (sección de Evaluación)
```

## Requisitos

- Python 3.10 o más reciente.
- `psutil` en cada nodo donde corra el agente: `pip install psutil`.
- `openssl` en el equipo del servidor seguro: lo usa para generar su certificado la primera vez.
- `curl` (opcional) para consultar la API REST desde la terminal.

| Puerto | Protocolo | Uso |
|---|---|---|
| 5001 | UDP | latidos de los agentes |
| 5002 | TCP | eventos críticos y ACK |
| 8443 | HTTPS | API REST de consulta |
| 8444 | HTTPS | XML-RPC de administración y órdenes remotas |

## Cómo ejecutarlo

Los comandos son para Linux, desde la raíz del repositorio.

**1. Arrancar los dos servidores**, cada uno en su propia terminal:

```bash
# Terminal 1: servidor central
cd servidor
python3 servidor_central.py

# Terminal 2: servidor seguro (la primera vez crea certs/cert.pem y certs/key.pem)
cd Servidor_Monitoreo
python3 servidor_seguro.py
```

**2. Dar de alta un nodo por XML-RPC.** El servidor responde con el token del nodo; solo se muestra esta vez, porque en la base se guarda su hash:

```bash
python3 - <<'EOF'
import ssl, xmlrpc.client
ctx = ssl._create_unverified_context()
rpc = xmlrpc.client.ServerProxy("https://localhost:8444/RPC2", context=ctx)
print(rpc.registrar_nodo("admin", "admin123", "PC-LAB-01"))
EOF
```

Con el mismo `rpc` se pueden cambiar los umbrales y los servicios vigilados, y enviar órdenes al nodo:

```python
rpc.actualizar_configuracion("admin", "admin123", "PC-LAB-01",
                             {"cpu_max": 80, "intervalo_latido": 5, "latidos_perdidos": 3},
                             ["ssh", "docker"])
rpc.enviar_orden("admin", "admin123", "PC-LAB-01", "reiniciar_servicio", {"servicio": "ssh"})
rpc.consultar_ordenes("admin", "admin123", "PC-LAB-01")
```

**3. Configurar y arrancar el agente** en el nodo. La primera vez que se ejecuta crea `config_agente.json` y se detiene con el aviso `Se creo 'config_agente.json'. Configura ahi 'nodo_id', 'token' y 'servidor_host' antes de ejecutar.`:

```bash
cd agente
python3 agente.py          # crea config_agente.json
```

```json
{
    "nodo_id": "PC-LAB-01",
    "token": "<token que devolvió registrar_nodo>",
    "servidor_host": "<IP del servidor>",
    "intervalo_segundos": 5,
    "servicios_vigilados": ["ssh", "docker"],
    "ruta_log_auth": "/var/log/auth.log",
    "simular_ordenes_remotas": true
}
```

```bash
python3 agente.py          # ahora sí empieza a enviar latidos
```

Para leer `/var/log/auth.log` el agente necesita permisos (root o el grupo `adm`). Con `"simular_ordenes_remotas": true` las órdenes remotas solo se simulan; en `false` reinicia servicios con `systemctl` y aísla el nodo con `iptables`, lo que requiere root.

**4. Consultar el estado** como operador. El token inicial de operador es `token-operador-dev`:

```bash
curl -k -H "X-Operator-Token: token-operador-dev" https://localhost:8443/api/nodos
curl -k -H "X-Operator-Token: token-operador-dev" "https://localhost:8443/api/alertas?nodo=PC-LAB-01"
```

| Ruta | Filtros |
|---|---|
| `GET /api/nodos` | |
| `GET /api/metricas` | `nodo`, `desde`, `hasta`, `limite` |
| `GET /api/eventos` | `nodo`, `categoria`, `desde`, `hasta`, `limite` |
| `GET /api/alertas` | `nodo`, `tipo`, `desde`, `hasta`, `limite` |

Las fechas van en formato ISO, por ejemplo `desde=2026-12-08`. `-k` le indica a `curl` que acepte el certificado autofirmado.

Sin el servidor seguro también se puede consultar la base directamente desde `servidor/` con `python3 consultar.py nodos` (o `metricas`, `eventos`, `alertas`).

## Credenciales iniciales

El servidor seguro crea estas credenciales la primera vez que arranca:

- Administrador (XML-RPC): usuario `admin`, contraseña `admin123`.
- Operador (API REST): token `token-operador-dev`.

Son para el laboratorio; en una red real deben cambiarse. Las contraseñas se guardan con hash y sal, y los tokens de los nodos como hash SHA-256. Los intentos con credenciales o tokens inválidos, por cualquier canal (UDP, TCP, REST o XML-RPC), quedan registrados en la tabla `intentos_invalidos`.

## Pruebas

Pruebas unitarias del servidor central (no necesitan nada corriendo):

```bash
cd servidor
python3 -m unittest -v
```

Prueba del sistema completo, con los dos servidores arrancados como en el paso 1:

```bash
python3 pruebas/evaluacion_sistema.py
```

Comprueba seis casos: latidos UDP, eventos TCP con ACK y reintentos, detección de nodos sin respuesta, API REST sobre HTTPS con tokens, concurrencia (10 agentes y 5 consultas a la vez) y tolerancia a fallos (desconexiones a mitad de un mensaje y datos inválidos). Al final debe mostrar `Total: 6 de 6 casos pasan`.

## Documentación de cada parte

- [`agente/README.md`](agente/README.md): módulos del agente y librerías.
- [`servidor/README.md`](servidor/README.md): protocolo de los mensajes, tablas de la base de datos, reglas de alertas y cumplimiento de la Parte B.
- [`Servidor_Monitoreo/README.md`](Servidor_Monitoreo/README.md): módulos del servidor seguro y librerías.
