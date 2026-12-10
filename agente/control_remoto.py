# RECOGER ORDENES POR HTTPS/XML-RPC, EJECUTARLAS Y REPORTAR RESULTADO

import re
import shutil
import ssl
import subprocess
import xmlrpc.client


PATRON_NOMBRE_SERVICIO = re.compile(r"^[a-zA-Z0-9_.-]+$")


def _crear_proxy_rpc(config: dict) -> xmlrpc.client.ServerProxy:
    """Crea un cliente XML-RPC sobre HTTPS."""
    url_rpc = config.get("url_rpc_https")
    if not url_rpc:
        host = config["servidor_host"]
        puerto_rpc = config.get("puerto_rpc_https", 8444)
        url_rpc = f"https://{host}:{puerto_rpc}/RPC2"

    verificar_tls = bool(config.get("verificar_tls", False))
    ruta_ca = config.get("ruta_cert_servidor")

    if verificar_tls:
        contexto = ssl.create_default_context(cafile=ruta_ca if ruta_ca else None)
    else:
        contexto = ssl._create_unverified_context()

    return xmlrpc.client.ServerProxy(url_rpc, context=contexto, allow_none=True)


def _reiniciar_servicio(servicio: str, simular: bool = False) -> tuple[bool, str]:
    """Reinicia un servicio del sistema de forma segura."""
    if not servicio or not PATRON_NOMBRE_SERVICIO.match(servicio):
        return False, f"Nombre de servicio no válido: '{servicio}'"

    if simular:
        return True, f"[SIMULADO] Servicio '{servicio}' reiniciado correctamente"

    if shutil.which("systemctl"):
        cmd = ["systemctl", "restart", servicio]
    elif shutil.which("service"):
        cmd = ["service", servicio, "restart"]
    else:
        return False, "No se encontró 'systemctl' ni 'service' en el sistema"

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if proc.returncode == 0:
            return True, f"Servicio '{servicio}' reiniciado con éxito"
        error_msg = (proc.stderr or proc.stdout or "error desconocido").strip()
        return False, f"Falló reiniciar '{servicio}': {error_msg}"
    except OSError as exc:
        return False, f"Error al ejecutar reinicio de '{servicio}': {exc}"


def _aislar_nodo(parametros: dict, simular: bool = True) -> tuple[bool, str]:
    """Aisla el nodo de la red (por defecto en modo seguro/simulado para no cortar SSH en pruebas)."""
    if simular:
        return True, f"[SIMULADO] Nodo aislado según parámetros: {parametros}"

    # Ejemplo real con iptables (requiere privilegios de root):
    # Bloquea tráfico nuevo salvo SSH (puerto 22) si se desea conservar administración
    puerto_seguro = parametros.get("puerto_administracion")
    try:
        subprocess.run(["iptables", "-P", "INPUT", "DROP"], check=True, timeout=10)
        subprocess.run(["iptables", "-P", "FORWARD", "DROP"], check=True, timeout=10)
        if puerto_seguro:
            subprocess.run(
                ["iptables", "-A", "INPUT", "-p", "tcp", "--dport", str(puerto_seguro), "-j", "ACCEPT"],
                check=True,
                timeout=10,
            )
        return True, "Nodo aislado mediante reglas iptables"
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"Error al aislar el nodo: {exc}"


def ejecutar_orden_local(orden: dict, config: dict) -> tuple[bool, str]:
    """Despacha la acción solicitada en la orden."""
    accion = orden.get("accion")
    parametros = orden.get("parametros") or {}
    simular = bool(config.get("simular_ordenes_remotas", True))

    if accion == "reiniciar_servicio":
        servicio = parametros.get("servicio", "")
        return _reiniciar_servicio(servicio, simular=simular)

    if accion == "aislar_nodo":
        return _aislar_nodo(parametros, simular=simular)

    return False, f"Acción remota no soportada por el agente: '{accion}'"


def procesar_ordenes_remotas(config: dict) -> None:
    """Consulta órdenes pendientes por HTTPS/XML-RPC, las ejecuta y reporta el resultado."""
    try:
        proxy = _crear_proxy_rpc(config)
        ordenes = proxy.recoger_ordenes_pendientes(config["nodo_id"])
    except Exception as exc:
        print(f"No se pudieron recoger órdenes pendientes: {exc}")
        return

    if not ordenes:
        return

    for orden in ordenes:
        orden_id = orden.get("orden_id")
        if not orden_id:
            continue

        exito, detalle = ejecutar_orden_local(orden, config)
        print(f"Orden {orden_id} ({orden.get('accion')}): {detalle}")

        try:
            proxy.reportar_resultado(orden_id, exito, detalle)
        except Exception as exc:
            print(f"Error al reportar resultado de orden {orden_id}: {exc}")
