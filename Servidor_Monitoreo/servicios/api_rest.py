# Servidor de Consultas en Json

import json                     # Biblioteca de gestión del formato JSON
from datetime import datetime   # Biblioteca para gestión de formato de fecha
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer    # Biblioteca para levantar servidor
from urllib.parse import parse_qs, urlparse  # Bibliotecas para gestión de URL's

RUTAS_CONSULTA = ("/api/nodos", "/api/metricas", "/api/eventos", "/api/alertas")

# Revisa si el valor es afin al formato
def validar_fecha(valor):
    if not valor:
        return None
    try:
        datetime.fromisoformat(valor)
        return valor
    except:
        return None

# Crea una instancia del servidor REST
def crear_manejador_rest(almacenamiento, seguridad):
    class ManejadorREST(BaseHTTPRequestHandler):
        def enviar_json(self, codigo, datos=None):
            cuerpo = b"" if datos is None else json.dumps(datos, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def extraer_token(self, query_params):
            header_token = self.headers.get("X-Operator-Token")
            if header_token:
                return header_token.strip()
            auth_header = self.headers.get("Authorization", "")
            if auth_header.lower().startswith("bearer "):
                return auth_header[7:].strip()
            q_token = query_params.get("token", [None])[0]
            return q_token.strip() if q_token else None

        def autorizado(self, ruta, params):
            token = self.extraer_token(params)
            origen = self.client_address[0] if self.client_address else "desconocido"
            if not seguridad.autenticar_operador(token):
                seguridad.registrar_intento_invalido("REST", origen, f"token invalido en {ruta}")
                self.enviar_json(401, {"error": "no autorizado"})
                return False
            return True

        def do_HEAD(self):
            url = urlparse(self.path)
            if url.path == "/" or url.path in RUTAS_CONSULTA:
                params = parse_qs(url.query)
                if url.path != "/" and not self.autorizado(url.path, params):
                    return
                self.enviar_json(200)
            else:
                self.enviar_json(404)

        def do_GET(self):
            url = urlparse(self.path)
            ruta = url.path
            params = parse_qs(url.query)

            if ruta == "/":
                self.enviar_json(200, {
                    "servicio": "API REST de Monitoreo y Seguridad",
                    "autenticacion": "Header X-Operator-Token o Bearer <token>",
                    "rutas": [
                        "GET /api/nodos",
                        "GET /api/metricas?nodo=...&desde=...&hasta=...&limite=...",
                        "GET /api/eventos?nodo=...&categoria=...&desde=...&hasta=...&limite=...",
                        "GET /api/alertas?nodo=...&tipo=...&desde=...&hasta=...&limite=...",
                    ],
                })
                return

            if ruta not in RUTAS_CONSULTA:
                self.enviar_json(404, {"error": f"ruta no conocida: {ruta}"})
                return

            if not self.autorizado(ruta, params):
                return

            try:
                nodo_id = params.get("nodo", [None])[0]
                desde = validar_fecha(params.get("desde", [None])[0])
                hasta = validar_fecha(params.get("hasta", [None])[0])
                limite_raw = params.get("limite", [None])[0]
                limite = min(max(int(limite_raw), 1), 500) if limite_raw is not None else 100

                if ruta == "/api/nodos":
                    self.enviar_json(200, almacenamiento.listar_nodos())
                elif ruta == "/api/metricas":
                    self.enviar_json(200, almacenamiento.consultar_metricas(nodo_id, desde, hasta, limite))
                elif ruta == "/api/eventos":
                    categoria = params.get("categoria", params.get("tipo", [None]))[0]
                    self.enviar_json(200, almacenamiento.consultar_eventos(nodo_id, categoria, desde, hasta, limite))
                elif ruta == "/api/alertas":
                    tipo = params.get("tipo", [None])[0]
                    self.enviar_json(200, almacenamiento.consultar_alertas(nodo_id, tipo, desde, hasta, limite))
            except ValueError as exc:
                self.enviar_json(400, {"error": f"parametro invalido: {exc}"})

        def log_message(self, formato, *args):
            pass

    return ManejadorREST

# Levanta el servidor REST
def crear_servidor_rest(host, puerto, almacenamiento, seguridad, ssl_contexto):
    manejador = crear_manejador_rest(almacenamiento, seguridad)
    servidor = ThreadingHTTPServer((host, puerto), manejador)
    servidor.socket = ssl_contexto.wrap_socket(servidor.socket, server_side=True)
    return servidor
