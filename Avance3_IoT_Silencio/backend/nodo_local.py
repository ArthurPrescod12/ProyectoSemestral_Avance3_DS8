"""Envía al profesor las lecturas de Wokwi registradas por el backend."""

import csv
import json
import os
from getpass import getpass
import time
from datetime import datetime
from io import StringIO
from ipaddress import IPv4Address
from pathlib import Path
from queue import Empty, Full, Queue

import paho.mqtt.client as mqtt

from enviar import publicar
from receptor import CAMPOS, HOST, PREFIJO, leer_objeto, validar_telemetria

MQTT_BROKER = os.getenv("MQTT_BROKER", "")
MQTT_PORT = 1883
MQTT_USER = "g2"
NODO_ID = "g2"

TOPIC_TELEMETRIA = os.getenv("MQTT_TEMA_TELEMETRIA", f"utp/ds8/{NODO_ID}/telemetria")
TOPIC_ESTADO = f"utp/ds8/{NODO_ID}/estado"
TOPIC_ORDENES = f"utp/ds8/{NODO_ID}/ordenes"

BACKEND = Path(__file__).resolve().parents[1]
REGISTROS = BACKEND / "registros"
INTERVALO_ENVIO = 2.0
MAX_EDAD_LECTURA = 15
ordenes_pendientes = Queue(maxsize=10)


def leer_lectura_backend():
    archivos = [p for p in REGISTROS.glob("historial_lecturas*.csv") if p.is_file()]
    if not archivos:
        return None
    archivo = max(archivos, key=lambda p: p.stat().st_mtime_ns)
    contenido = archivo.read_bytes()
    # Una fila sin salto de línea puede estar siendo escrita por el receptor.
    fin = contenido.rfind(b"\n") + 1
    ultima = None
    for fila in csv.DictReader(StringIO(contenido[:fin].decode("utf-8-sig"))):
        ultima = fila
    if ultima is None:
        return None

    datos = {campo: ultima[campo] for campo in CAMPOS}
    for campo in ("gas_adc", "umbral_gas"):
        datos[campo] = int(datos[campo])
    for campo in ("temperatura_c", "humedad_pct"):
        datos[campo] = float(datos[campo])
    booleanos = {"true": True, "false": False, "1": True, "0": False}
    datos["alarma_activa"] = booleanos[datos["alarma_activa"].strip().lower()]
    if ultima.get("buzzer_silenciado"):
        datos["buzzer_silenciado"] = booleanos[ultima["buzzer_silenciado"].strip().lower()]
    validar_telemetria(datos)
    fecha = datetime.fromisoformat(ultima["fecha_recepcion"])
    edad = datetime.now().timestamp() - fecha.timestamp()
    if not -5 <= edad <= MAX_EDAD_LECTURA:
        return None
    datos["fecha_recepcion"] = ultima["fecha_recepcion"]
    return datos


def preparar_telemetria(datos):
    telemetria = dict(datos)
    estado_actuador = "ON" if datos["alarma_activa"] else "OFF"
    nivel = {"NORMAL": "SEGURO", "ADVERTENCIA": "ADVERTENCIA", "PELIGRO": "CRITICO"}
    telemetria.update(
        nodo=NODO_ID,
        gas=datos["gas_adc"],
        temperatura=datos["temperatura_c"],
        humedad=datos["humedad_pct"],
        estado_actuador=estado_actuador,
        actuador=estado_actuador,
        nivel=nivel[datos["clasificacion"]],
    )
    return json.dumps(telemetria, allow_nan=False)


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print("[ERROR CONEXIÓN]", reason_code, flush=True)
        return
    print(f"[NODO {NODO_ID.upper()}] Conectado al broker del profesor.", flush=True)
    client.publish(
        TOPIC_ESTADO,
        json.dumps({"nodo": NODO_ID, "estado": "ONLINE"}),
        qos=1, retain=True,
    )
    resultado, _ = client.subscribe(TOPIC_ORDENES, qos=1)
    if resultado != mqtt.MQTT_ERR_SUCCESS:
        print("[ERROR] No se pudo solicitar la suscripción de órdenes.", flush=True)


def on_subscribe(client, userdata, mid, reason_codes, properties):
    if any(reason.is_failure for reason in reason_codes):
        print("[ERROR] El broker rechazó la suscripción de órdenes.", flush=True)
    else:
        print("[ÓRDENES]", TOPIC_ORDENES, flush=True)


def on_message(client, userdata, msg):
    if msg.topic != TOPIC_ORDENES or msg.retain:
        return
    try:
        if len(msg.payload) > 256:
            raise ValueError("orden demasiado larga")
        data = leer_objeto(msg.payload)
        if set(data) == {"umbral_gas"}:
            data = {"accion": "umbral_gas", "valor": data["umbral_gas"]}
        if set(data) != {"accion", "valor"}:
            raise ValueError("se requiere accion y valor, o solamente umbral_gas")
        accion, valor = data["accion"], data["valor"]
        umbral_valido = accion == "umbral_gas" and type(valor) is int and 1501 <= valor <= 4095
        publicar_valido = accion == "publicar" and type(valor) is bool
        if not (umbral_valido or publicar_valido):
            raise ValueError("acción, tipo o rango inválido")
        ordenes_pendientes.put_nowait(data)
        print("[ORDEN RECIBIDA]", data, flush=True)
    except (ValueError, RecursionError, Full) as error:
        print("[ERROR ORDEN]", error, flush=True)


def procesar_orden():
    try:
        data = ordenes_pendientes.get_nowait()
    except Empty:
        return
    try:
        config = BACKEND / "prefijo-local.txt"
        prefijo = config.read_text(encoding="utf-8-sig").strip() if config.exists() else PREFIJO
        publicar(HOST, 1883, prefijo + "/orden", json.dumps(data))
        print("[ORDEN ENVIADA] Comprueba [ORDEN APLICADA] en Wokwi.", flush=True)
    except (OSError, RuntimeError, ValueError) as error:
        print("[ERROR ORDEN]", error, flush=True)


def on_disconnect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print("[MQTT] Conexión perdida. Reintentando...", reason_code, flush=True)


def main():
    broker = MQTT_BROKER.strip()
    try:
        if not broker:
            broker = input("IP del broker del profesor: ").strip()
        while True:
            try:
                IPv4Address(broker)
                break
            except ValueError:
                print(f"[CONFIG] La IPv4 '{broker}' está incompleta o es inválida.", flush=True)
                broker = input("IP completa del broker del profesor: ").strip()

        cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        cliente.username_pw_set(MQTT_USER, os.getenv("MQTT_PASS") or getpass("Contraseña MQTT del profesor: "))
        cliente.will_set(
            TOPIC_ESTADO,
            json.dumps({"nodo": NODO_ID, "estado": "OFFLINE"}),
            qos=1, retain=True,
        )
        cliente.on_connect = on_connect
        cliente.on_subscribe = on_subscribe
        cliente.on_message = on_message
        cliente.on_disconnect = on_disconnect
        cliente.on_connect_fail = lambda client: print(
            "[RED] Broker inaccesible. Revisa IP, puerto y red.", flush=True
        )
        cliente.reconnect_delay_set(min_delay=2, max_delay=30)
        cliente.max_queued_messages_set(10)
        print(f"[CONFIG] Broker: {broker}:{MQTT_PORT} | usuario: {MQTT_USER}", flush=True)
        print("[CONFIG] Telemetría:", TOPIC_TELEMETRIA, flush=True)
        print("[CONFIG] CSV:", REGISTROS, flush=True)
        cliente.connect_async(broker, MQTT_PORT, keepalive=6)
        cliente.loop_start()

        proximo_aviso = 0
        try:
            while True:
                procesar_orden()
                try:
                    datos = leer_lectura_backend()
                    if datos is None:
                        if time.monotonic() >= proximo_aviso:
                            print("[SIN DATOS RECIENTES] Inicia Wokwi y el receptor Python.", flush=True)
                            proximo_aviso = time.monotonic() + 15
                    elif cliente.is_connected():
                        payload = preparar_telemetria(datos)
                        envio = cliente.publish(TOPIC_TELEMETRIA, payload, qos=1, retain=False)
                        if envio.rc == mqtt.MQTT_ERR_SUCCESS:
                            envio.wait_for_publish(timeout=5)
                            if envio.is_published():
                                print("[TELEMETRÍA CONFIRMADA]", payload, flush=True)
                            else:
                                print("[ENVÍO] El broker todavía no confirmó la lectura.", flush=True)
                        else:
                            print("[ERROR ENVÍO]", mqtt.error_string(envio.rc), flush=True)
                except (OSError, ValueError, KeyError, RuntimeError, csv.Error) as error:
                    if time.monotonic() >= proximo_aviso:
                        print("[ERROR LECTURA O ENVÍO]", error, flush=True)
                        proximo_aviso = time.monotonic() + 15
                time.sleep(INTERVALO_ENVIO)
        finally:
            try:
                if cliente.is_connected():
                    aviso = cliente.publish(
                        TOPIC_ESTADO,
                        json.dumps({"nodo": NODO_ID, "estado": "OFFLINE"}),
                        qos=1, retain=True,
                    )
                    if aviso.rc == mqtt.MQTT_ERR_SUCCESS:
                        aviso.wait_for_publish(timeout=2)
            except (RuntimeError, ValueError) as error:
                print("[CIERRE]", error, flush=True)
            finally:
                cliente.disconnect()
                cliente.loop_stop()
    except (KeyboardInterrupt, EOFError):
        print("\nNodo detenido.", flush=True)
    except OSError as error:
        print("[ERROR DE RED]", error, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
