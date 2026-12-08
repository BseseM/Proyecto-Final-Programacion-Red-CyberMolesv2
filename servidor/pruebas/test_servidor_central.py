# ============================================================
# PRUEBAS DEL SERVIDOR CENTRAL (F4 a F7)
# Ejecutar desde la carpeta servidor/:   python -m unittest -v
# ============================================================

import json
import logging
import os
import socket
import tempfile
import threading
import time
import unittest

from almacenamiento import ESTADO_EN_LINEA, ESTADO_SIN_RESPUESTA, Almacenamiento
from evaluador import EvaluadorAlertas
from protocolo import (
    DELIMITADOR,
    MensajeInvalido,
    codificar_linea,
    decodificar_json,
    validar_evento,
    validar_latido,
)
from receptor_tcp import atender_eventos, crear_socket_tcp
from receptor_udp import atender_latidos, crear_socket_udp, procesar_datagrama

NODO = "PC-LAB-01"
TOKEN = "token-de-prueba"
HOST_PRUEBA = "127.0.0.1"
TIEMPO_MAXIMO_ESPERA = 3

# Las alertas y descartes se registran con logging; en las pruebas solo ensucian la salida.
logging.disable(logging.CRITICAL)


def crear_latido(cpu=10.0, memoria=20.0, disco=30.0, token=TOKEN):
    return {
        "tipo": "latido",
        "nodo_id": NODO,
        "token": token,
        "marca_tiempo": time.time(),
        "metricas": {"cpu": cpu, "memoria": memoria, "disco": disco},
        "servicios": {"ssh": True},
    }


def crear_evento(evento_id="evt-1", categoria="accesos_fallidos", token=TOKEN):
    return {
        "tipo": "evento",
        "evento_id": evento_id,
        "nodo_id": NODO,
        "token": token,
        "marca_tiempo": time.time(),
        "categoria": categoria,
        "detalle": {"intentos": 5, "usuario": "raíz"},
    }


class PruebaConBaseDeDatos(unittest.TestCase):
    """Cada prueba usa su propia base de datos temporal."""

    def setUp(self):
        directorio = tempfile.TemporaryDirectory()
        self.addCleanup(directorio.cleanup)
        self.almacenamiento = Almacenamiento(os.path.join(directorio.name, "prueba.db"))
        self.almacenamiento.registrar_nodo(NODO, TOKEN)
        self.evaluador = EvaluadorAlertas(self.almacenamiento)


class PruebasProtocolo(unittest.TestCase):

    def test_latido_valido(self):
        validar_latido(crear_latido())

    def test_latido_con_metrica_fuera_de_rango(self):
        with self.assertRaises(MensajeInvalido):
            validar_latido(crear_latido(cpu=150))

    def test_latido_con_metrica_booleana(self):
        with self.assertRaises(MensajeInvalido):
            validar_latido(crear_latido(cpu=True))

    def test_latido_sin_token(self):
        latido = crear_latido()
        del latido["token"]
        with self.assertRaises(MensajeInvalido):
            validar_latido(latido)

    def test_evento_con_categoria_desconocida(self):
        with self.assertRaises(MensajeInvalido):
            validar_evento(crear_evento(categoria="otra"))

    def test_json_invalido(self):
        with self.assertRaises(MensajeInvalido):
            decodificar_json(b"esto no es json")
        with self.assertRaises(MensajeInvalido):
            decodificar_json(b"[1, 2, 3]")

    def test_codificar_linea_termina_en_delimitador(self):
        linea = codificar_linea({"texto": "año"})
        self.assertTrue(linea.endswith(DELIMITADOR))
        self.assertEqual(decodificar_json(linea.rstrip(DELIMITADOR)), {"texto": "año"})


class PruebasAlmacenamiento(PruebaConBaseDeDatos):

    def test_token(self):
        self.assertTrue(self.almacenamiento.verificar_token(NODO, TOKEN))
        self.assertFalse(self.almacenamiento.verificar_token(NODO, "otro"))
        self.assertFalse(self.almacenamiento.verificar_token("NO-EXISTE", TOKEN))

    def test_no_guarda_el_token_en_claro(self):
        with self.almacenamiento._transaccion() as conexion:
            fila = conexion.execute("SELECT hash_token FROM nodos").fetchone()
        self.assertNotEqual(fila["hash_token"], TOKEN)

    def test_nodo_duplicado(self):
        with self.assertRaises(ValueError):
            self.almacenamiento.registrar_nodo(NODO, "otro")

    def test_evento_repetido_se_guarda_una_vez(self):
        self.assertTrue(self.almacenamiento.guardar_evento(crear_evento(), "10.0.0.5"))
        self.assertFalse(self.almacenamiento.guardar_evento(crear_evento(), "10.0.0.5"))
        eventos = self.almacenamiento.consultar_eventos(NODO)
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["detalle"]["usuario"], "raíz")

    def test_consultas_con_filtros(self):
        self.almacenamiento.guardar_alerta(NODO, "cpu_alta", "media", "prueba")
        self.almacenamiento.guardar_alerta(NODO, "accesos_fallidos", "alta", "prueba")
        self.assertEqual(len(self.almacenamiento.consultar_alertas(NODO)), 2)
        self.assertEqual(len(self.almacenamiento.consultar_alertas(tipo="cpu_alta")), 1)
        self.assertEqual(len(self.almacenamiento.consultar_alertas(desde="2999-01-01")), 0)
        self.assertEqual(len(self.almacenamiento.consultar_alertas(hasta="2000-01-01")), 0)
        self.assertEqual(len(self.almacenamiento.consultar_alertas(nodo_id="OTRO")), 0)

    def test_umbrales_por_nodo_tienen_prioridad(self):
        self.almacenamiento.configurar_umbrales(cpu_max=80)
        self.assertEqual(self.almacenamiento.obtener_umbrales(NODO)["cpu_max"], 80)
        self.almacenamiento.configurar_umbrales(NODO, cpu_max=95)
        self.assertEqual(self.almacenamiento.obtener_umbrales(NODO)["cpu_max"], 95)
        self.assertEqual(self.almacenamiento.obtener_umbrales("OTRO")["cpu_max"], 80)

    def test_umbral_desconocido(self):
        with self.assertRaises(ValueError):
            self.almacenamiento.configurar_umbrales(temperatura_max=70)


class PruebasEvaluador(PruebaConBaseDeDatos):

    def test_alerta_solo_al_cruzar_el_umbral(self):
        self.assertEqual(self.evaluador.procesar_latido(crear_latido(cpu=95), "10.0.0.5")[0]["tipo"], "cpu_alta")
        # Sigue alta: no se repite la alerta en cada latido.
        self.assertEqual(self.evaluador.procesar_latido(crear_latido(cpu=97), "10.0.0.5"), [])
        # Baja y vuelve a subir: se alerta de nuevo.
        self.evaluador.procesar_latido(crear_latido(cpu=20), "10.0.0.5")
        self.assertEqual(len(self.evaluador.procesar_latido(crear_latido(cpu=99), "10.0.0.5")), 1)

    def test_nodo_sin_respuesta_y_recuperado(self):
        self.almacenamiento.configurar_umbrales(intervalo_latido=5, latidos_perdidos=3)
        self.evaluador.procesar_latido(crear_latido(), "10.0.0.5")
        ultimo_latido = self.almacenamiento.nodos_en_linea()[0]["ultimo_latido"]

        # 10 s de silencio < 15 s permitidos: sigue en linea.
        self.assertEqual(self.evaluador.revisar_nodos_sin_respuesta(ultimo_latido + 10), [])

        alertas = self.evaluador.revisar_nodos_sin_respuesta(ultimo_latido + 16)
        self.assertEqual(alertas[0]["tipo"], "nodo_sin_respuesta")
        self.assertEqual(self.almacenamiento.listar_nodos()[0]["estado"], ESTADO_SIN_RESPUESTA)
        # Ya estaba marcado: no se vuelve a alertar.
        self.assertEqual(self.evaluador.revisar_nodos_sin_respuesta(ultimo_latido + 30), [])

        alertas = self.evaluador.procesar_latido(crear_latido(), "10.0.0.5")
        self.assertEqual(alertas[0]["tipo"], "nodo_recuperado")
        self.assertEqual(self.almacenamiento.listar_nodos()[0]["estado"], ESTADO_EN_LINEA)

    def test_evento_genera_alerta_alta(self):
        alerta = self.evaluador.procesar_evento(crear_evento(categoria="servicio_detenido"))
        self.assertEqual(alerta["severidad"], "alta")

    def test_latido_con_token_invalido_se_descarta(self):
        datos = json.dumps(crear_latido(token="falso")).encode("utf-8")
        self.assertFalse(procesar_datagrama(datos, ("10.0.0.9", 40000), self.almacenamiento, self.evaluador))
        self.assertEqual(self.almacenamiento.consultar_metricas(), [])


class PruebasRed(PruebaConBaseDeDatos):
    """Levanta los receptores reales en puertos libres y les habla por sockets."""

    def setUp(self):
        super().setUp()
        self.detener = threading.Event()
        # Puerto 0: el sistema operativo asigna uno libre.
        self.servidor_udp = crear_socket_udp(HOST_PRUEBA, 0)
        self.servidor_tcp = crear_socket_tcp(HOST_PRUEBA, 0, backlog=5)
        self.hilos = [
            threading.Thread(target=atender_latidos, args=(
                self.servidor_udp, self.almacenamiento, self.evaluador, self.detener)),
            threading.Thread(target=atender_eventos, args=(
                self.servidor_tcp, self.almacenamiento, self.evaluador, self.detener, 4)),
        ]
        for hilo in self.hilos:
            hilo.start()
        self.addCleanup(self._detener_servidor)

    def _detener_servidor(self):
        self.detener.set()
        for hilo in self.hilos:
            hilo.join()
        self.servidor_udp.close()
        self.servidor_tcp.close()

    def _esperar(self, condicion):
        limite = time.time() + TIEMPO_MAXIMO_ESPERA
        while time.time() < limite:
            if condicion():
                return True
            time.sleep(0.05)
        return False

    def _conversar_tcp(self, *mensajes_en_bytes):
        """Envia todo en un solo sendall y devuelve las respuestas recibidas."""
        with socket.create_connection(self.servidor_tcp.getsockname(), timeout=TIEMPO_MAXIMO_ESPERA) as cliente:
            cliente.sendall(b"".join(mensajes_en_bytes))
            cliente.shutdown(socket.SHUT_WR)  # avisa que ya no enviara mas
            buffer = b""
            while True:
                datos = cliente.recv(1024)
                if not datos:
                    break
                buffer += datos
        return [decodificar_json(linea) for linea in buffer.split(DELIMITADOR) if linea]

    def test_latido_udp_llega_a_la_base(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as cliente:
            cliente.sendto(json.dumps(crear_latido(cpu=96)).encode("utf-8"), self.servidor_udp.getsockname())
        self.assertTrue(self._esperar(lambda: self.almacenamiento.consultar_metricas(NODO)))
        self.assertTrue(self._esperar(lambda: self.almacenamiento.consultar_alertas(NODO, "cpu_alta")))

    def test_eventos_pegados_en_un_solo_envio_reciben_un_ack_cada_uno(self):
        respuestas = self._conversar_tcp(
            codificar_linea(crear_evento("evt-a")),
            codificar_linea(crear_evento("evt-b")),
            codificar_linea(crear_evento("evt-a")),  # reintento del primero
        )
        self.assertEqual([r["tipo"] for r in respuestas], ["ack", "ack", "ack"])
        self.assertEqual([r["evento_id"] for r in respuestas], ["evt-a", "evt-b", "evt-a"])
        self.assertEqual(len(self.almacenamiento.consultar_eventos(NODO)), 2)
        self.assertEqual(len(self.almacenamiento.consultar_alertas(NODO)), 2)

    def test_evento_partido_en_varios_envios(self):
        linea = codificar_linea(crear_evento("evt-partido"))
        with socket.create_connection(self.servidor_tcp.getsockname(), timeout=TIEMPO_MAXIMO_ESPERA) as cliente:
            for indice in range(0, len(linea), 7):
                cliente.sendall(linea[indice:indice + 7])
                time.sleep(0.01)
            respuesta = decodificar_json(cliente.recv(1024).rstrip(DELIMITADOR))
        self.assertEqual(respuesta, {"tipo": "ack", "evento_id": "evt-partido"})

    def test_evento_invalido_y_token_falso_reciben_error(self):
        respuestas = self._conversar_tcp(
            b"no es json\n",
            codificar_linea(crear_evento(token="falso")),
        )
        self.assertEqual([r["tipo"] for r in respuestas], ["error", "error"])
        self.assertEqual(self.almacenamiento.consultar_eventos(), [])

    def test_varios_agentes_a_la_vez(self):
        respuestas = []

        def agente(numero):
            respuestas.extend(self._conversar_tcp(codificar_linea(crear_evento(f"evt-{numero}"))))

        agentes = [threading.Thread(target=agente, args=(numero,)) for numero in range(10)]
        for hilo in agentes:
            hilo.start()
        for hilo in agentes:
            hilo.join()
        self.assertEqual(len(respuestas), 10)
        self.assertTrue(all(r["tipo"] == "ack" for r in respuestas))
        self.assertEqual(len(self.almacenamiento.consultar_eventos(NODO)), 10)


if __name__ == "__main__":
    unittest.main()
