# Servidor XML-RPC para administración y control remoto

# Biblioteca para gestión de servidor
from xmlrpc.server import Fault, SimpleXMLRPCRequestHandler, SimpleXMLRPCServer

# Instancia del servidor
class ManejadorXMLRPC(SimpleXMLRPCRequestHandler):
    rpc_paths = ("/RPC2",)

    def log_message(self, formato, *args):
        pass

    # Guarda la IP del cliente antes de atender la peticion, para registrarla
    # si las credenciales son invalidas (el servidor atiende de una en una)
    def do_POST(self):
        self.server.ip_cliente = self.client_address[0]
        super().do_POST()


# Revisa umbrales
def validar_umbrales(umbrales):
    if not isinstance(umbrales, dict):
        raise ValueError("umbrales debe ser un diccionario")
    limpios = {}
    for clave, valor in umbrales.items():
        if clave in ("cpu_max", "memoria_max", "disco_max"):
            num = float(valor)
            if not 0 <= num <= 100:
                raise ValueError(f"{clave} debe estar entre 0 y 100")
            limpios[clave] = num
        elif clave == "intervalo_latido":
            num = float(valor)
            if num <= 0:
                raise ValueError("intervalo_latido debe ser mayor que 0")
            limpios[clave] = num
        elif clave == "latidos_perdidos":
            entero = int(valor)
            if entero < 1:
                raise ValueError("latidos_perdidos debe ser >= 1")
            limpios[clave] = entero
        else:
            raise ValueError(f"umbral desconocido: {clave}")
    return limpios

# Levanta el servidor RPC
def crear_servidor_rpc(host, puerto, control, ssl_context):
    servidor = SimpleXMLRPCServer((host, puerto), requestHandler=ManejadorXMLRPC, allow_none=True)
    servidor.socket = ssl_context.wrap_socket(servidor.socket, server_side=True)

    def exigir_admin(usuario, password):
        if not control.seguridad.autenticar_admin(usuario, password):
            origen = getattr(servidor, "ip_cliente", "-")
            control.seguridad.registrar_intento_invalido("XML-RPC", origen, f"credenciales invalidas ({usuario})")
            raise Fault(401, "Credenciales de administrador invalidas")

    def registrar_nodo(usuario, password, nodo_id):
        exigir_admin(usuario, password)
        try:
            return control.alta_nodo(nodo_id)
        except ValueError as exc:
            raise Fault(1, str(exc))

    def actualizar_configuracion(usuario, password, nodo_id, umbrales=None, servicios=None):
        exigir_admin(usuario, password)
        try:
            umbrales_validados = validar_umbrales(umbrales) if umbrales else None
            return control.configurar_nodo(nodo_id, umbrales=umbrales_validados, servicios=servicios)
        except ValueError as exc:
            raise Fault(2, str(exc))

    def enviar_orden(usuario, password, nodo_id, accion, parametros=None):
        exigir_admin(usuario, password)
        try:
            return control.crear_orden(nodo_id, accion, parametros)
        except ValueError as exc:
            raise Fault(3, str(exc))

    def consultar_ordenes(usuario, password, nodo_id=None):
        exigir_admin(usuario, password)
        return control.listar_ordenes(nodo_id)

    def recoger_ordenes_pendientes(nodo_id):
        return control.obtener_ordenes_pendientes(nodo_id)

    def reportar_resultado(orden_id, exitoso, detalle):
        return control.reportar_resultado_orden(orden_id, bool(exitoso), str(detalle))

    servidor.register_function(registrar_nodo, "registrar_nodo")
    servidor.register_function(actualizar_configuracion, "actualizar_configuracion")
    servidor.register_function(enviar_orden, "enviar_orden")
    servidor.register_function(consultar_ordenes, "consultar_ordenes")
    servidor.register_function(recoger_ordenes_pendientes, "recoger_ordenes_pendientes")
    servidor.register_function(reportar_resultado, "reportar_resultado")
    return servidor
