"""Sensores y alarma del Avance 3, con estados enteros para el laboratorio."""
import dht
import json
from machine import ADC, PWM, Pin
from time import ticks_ms, ticks_add, ticks_diff

DISPOSITIVO = "ESP32_ESTACION_01"
UMBRAL_INICIAL = 2800
SILENCIO_BUZZER_MS = 15000
ANTIRREBOTE_MS = 30
ORDEN = b"sin-ordenes-http"

def clasificar(gas, temperatura, umbral):
    if gas >= umbral or temperatura >= 40:
        return "PELIGRO"
    if gas >= 1500 or temperatura >= 32:
        return "ADVERTENCIA"
    return "NORMAL"


class Estacion:
    def __init__(self):
        self.sensor = dht.DHT22(Pin(15))
        self.gas = ADC(Pin(34))
        self.gas.atten(ADC.ATTN_11DB)
        self.rojo = Pin(4, Pin.OUT)
        self.verde = Pin(2, Pin.OUT)
        self.buzzer = PWM(Pin(18), freq=1000, duty=0)
        self.boton_silencio = Pin(23, Pin.IN, Pin.PULL_UP)
        self.nivel_boton = self.boton_silencio.value()
        self.nivel_estable_boton = self.nivel_boton
        self.cambio_boton_en = ticks_ms()
        self.umbral = UMBRAL_INICIAL
        self.publicar = True
        self.temperatura = 0
        self.humedad = 0
        self.gas_adc = 0
        self.muestra_valida = False
        self.clasificacion = "NORMAL"
        self.inicio_alarma = None
        self.fin_silencio = None
        self.silencio_usado = False
        self.proxima_lectura = ticks_ms()

    def ordenar(self, tema, mensaje):
        if tema != ORDEN:
            return
        try:
            if len(mensaje) > 256:
                raise ValueError("mensaje demasiado largo")
            datos = json.loads(mensaje.decode())
            if type(datos) is not dict or set(datos) != {"accion", "valor"}:
                raise ValueError("se requieren accion y valor")
            accion = datos["accion"]
            valor = datos["valor"]
            if accion == "umbral_gas" and type(valor) is int and 1501 <= valor <= 4095:
                self.umbral = valor
                # La telemetría puede publicarse en el mismo ciclo que la orden.
                self.actualizar(ticks_ms())
            elif accion == "publicar" and type(valor) is bool:
                self.publicar = valor
            else:
                raise ValueError("acción, tipo o rango inválido")
            print("[ORDEN APLICADA]", accion, valor)
        except (ValueError, RuntimeError) as error:
            print("[ORDEN RECHAZADA]", error)

    def detectar_pulsacion(self, ahora):
        nivel = self.boton_silencio.value()
        if nivel != self.nivel_boton:
            self.nivel_boton = nivel
            self.cambio_boton_en = ahora
        if nivel != self.nivel_estable_boton and ticks_diff(ahora, self.cambio_boton_en) >= ANTIRREBOTE_MS:
            self.nivel_estable_boton = nivel
            return nivel == 0
        return False

    def actualizar(self, ahora):
        if ticks_diff(ahora, self.proxima_lectura) >= 0:
            self.proxima_lectura = ticks_add(ahora, 2200)
            self.muestra_valida = False
            try:
                gas = self.gas.read()
                self.sensor.measure()
                temperatura = self.sensor.temperature()
                humedad = self.sensor.humidity()
                # Las comparaciones tambien rechazan NaN e infinitos.
                if not (0 <= gas <= 4095 and -40 <= temperatura <= 80 and 0 <= humedad <= 100):
                    raise ValueError("lectura de sensor fuera de los limites del proyecto")
                self.gas_adc = gas
                self.temperatura = temperatura
                self.humedad = humedad
                self.muestra_valida = True
            except (OSError, ValueError) as error:
                print("[SENSOR]", error)

        self.clasificacion = clasificar(self.gas_adc, self.temperatura, self.umbral)
        peligro = self.clasificacion == "PELIGRO"
        pulsado = self.detectar_pulsacion(ahora)
        if peligro and self.inicio_alarma is None:
            self.inicio_alarma = ahora
        elif not peligro:
            self.inicio_alarma = None
            self.fin_silencio = None
            self.silencio_usado = False

        if peligro and pulsado and not self.silencio_usado:
            self.fin_silencio = ticks_add(ahora, SILENCIO_BUZZER_MS)
            self.silencio_usado = True
            print("[ALARMA] Buzzer silenciado por", SILENCIO_BUZZER_MS // 1000, "s")
        if self.fin_silencio is not None and ticks_diff(ahora, self.fin_silencio) >= 0:
            self.fin_silencio = None
            self.inicio_alarma = ahora
            print("[ALARMA] Buzzer reactivado: persiste el peligro")

        tono = False
        silenciado = self.fin_silencio is not None
        if peligro and not silenciado:
            fase = ticks_diff(ahora, self.inicio_alarma) % 1250
            tono = fase < 900 and fase % 350 < 200
        self.buzzer.duty(512 if tono else 0)
        advertencia = self.clasificacion == "ADVERTENCIA"
        self.rojo.value(tono or advertencia or silenciado)
        self.verde.value(not peligro)

    def telemetria(self):
        return json.dumps({
            "dispositivo_id": DISPOSITIVO,
            "gas_adc": self.gas_adc,
            "temperatura_c": self.temperatura,
            "humedad_pct": self.humedad,
            "clasificacion": self.clasificacion,
            "alarma_activa": int(self.clasificacion == "PELIGRO"),
            "buzzer_silenciado": int(self.fin_silencio is not None),
            "umbral_gas": self.umbral,
        }).encode()

