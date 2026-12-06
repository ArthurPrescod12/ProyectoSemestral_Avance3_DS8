"""ESP32 HTTP: sensores reales del proyecto y boton de silencio. TODO 15 y 16."""
import json
from machine import Pin
from time import sleep_ms, ticks_ms, ticks_diff, ticks_add
from estacion import Estacion
from red import conectar_wifi
try:
    import urequests as requests
except ImportError:
    import requests

URL = "https://httpbin.org/post"
API_KEY = "clave-curso"
INTERVALO = 10000
estacion = None
led_envio = None
fallos = 0


def armar_cuerpo():
    """Mismos campos que proyecto.py; los estados binarios son enteros."""
    return json.loads(estacion.telemetria().decode())


def enviar(cuerpo):
    respuesta = None
    try:
        respuesta = requests.post(URL, json=cuerpo, headers={"X-API-Key": API_KEY}, timeout=5)
        print("HTTP", respuesta.status_code)
        return respuesta.status_code in (200, 201)
    except OSError as error:
        print("Error de red:", error)
        return False
    finally:
        if respuesta is not None:
            try:
                respuesta.close()
            except OSError as error:
                print("Error al cerrar respuesta:", error)


def registrar_envio(correcto):
    """Un envio correcto reinicia la cuenta de fallos consecutivos."""
    global fallos
    led_envio.value(1 if correcto else 0)
    if correcto:
        fallos = 0
    else:
        fallos += 1
        if fallos == 3:
            print("AVISO: 3 fallos consecutivos de envio")


def main():
    global estacion, led_envio
    estacion = Estacion()
    led_envio = Pin(5, Pin.OUT)
    if not conectar_wifi():
        print("Sin Wi-Fi: reinicia la simulacion")
        return
    ultimo = ticks_add(ticks_ms(), -INTERVALO)
    try:
        while True:
            ahora = ticks_ms()
            estacion.actualizar(ahora)
            if ticks_diff(ahora, ultimo) >= INTERVALO:
                ultimo = ahora
                if estacion.muestra_valida:
                    cuerpo = armar_cuerpo()
                    print("Enviando", cuerpo)
                    registrar_envio(enviar(cuerpo))
                else:
                    print("Lectura de sensor invalida; no se envia")
            sleep_ms(40)
    finally:
        estacion.buzzer.duty(0)
        led_envio.value(0)


if __name__ == "__main__":
    main()
