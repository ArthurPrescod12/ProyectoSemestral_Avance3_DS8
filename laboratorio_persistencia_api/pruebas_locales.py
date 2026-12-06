"""Pruebas reproducibles de SQLite, validacion, API e interfaces del firmware.
Las pruebas de firmware usan dobles de MicroPython: no reemplazan Wokwi.
"""
import contextlib
import csv
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import Mock, patch

import db
import proyecto
from validacion import validar
from ingestor import procesar_mensaje
import api

E = proyecto.EJEMPLO
H = {"X-API-Key": api.API_KEY}


class Persistencia(unittest.TestCase):
    def setUp(self):
        self.con = db.conectar(":memory:")
        self.addCleanup(self.con.close)

    def test_resumen_vacio(self):
        self.assertEqual(dict(db.resumen(self.con)), dict(total=0, minimo=None, maximo=None, promedio=None))
        self.assertEqual(db.ultimos(self.con), [])

    def test_estadisticas_orden_y_horas(self):
        for valor, fecha in [(800, "2026-11-28T10:01:00Z"), (1200, "2026-11-28T10:02:00Z"), (3000, "2026-11-28T11:00:00Z")]:
            with patch("db.ahora", return_value=fecha):
                db.insertar(self.con, dict(E, gas_adc=valor))
        self.assertEqual([f["gas_adc"] for f in db.ultimos(self.con, 2)], [3000, 1200])
        self.assertEqual(dict(db.resumen(self.con)), dict(total=3, minimo=800, maximo=3000, promedio=1666.7))
        self.assertEqual([dict(f) for f in db.promedio_por_hora(self.con)], [
            dict(hora="2026-11-28T10", promedio=1000.0, n=2), dict(hora="2026-11-28T11", promedio=3000.0, n=1)])

    def test_check_sql_directo_y_recuperacion(self):
        with self.assertRaises(sqlite3.IntegrityError):
            db.insertar(self.con, dict(E, gas_adc=4096))
        self.assertEqual(db.insertar(self.con, E), 1)
        self.assertIn("CHECK", db.esquema())
        self.assertIn("NOT NULL", db.esquema())
        self.assertIn("CREATE INDEX", db.esquema())

    def test_opcional_csv_y_comillas(self):
        d = dict(E)
        del d["umbral_gas"]
        db.insertar(self.con, d)
        self.assertIsNone(db.ultimos(self.con, 1)[0]["umbral_gas"])
        with tempfile.TemporaryDirectory() as ruta:
            csv_path = Path(ruta) / "datos.csv"
            self.assertEqual(db.exportar_csv(self.con, csv_path), 1)
            with csv_path.open(newline="", encoding="utf-8") as archivo:
                filas = list(csv.reader(archivo))
            self.assertEqual(filas[0], ["fecha"] + db.COLUMNAS)
            self.assertEqual(len(filas), 2)
        columna = db.definicion_columna(dict(nombre="modo", tipo="texto", permitidos=["O'NEIL"]))
        self.con.execute("CREATE TABLE prueba (%s)" % columna)
        self.con.execute("INSERT INTO prueba VALUES (?)", ("O'NEIL",))


class Validacion(unittest.TestCase):
    def test_ejemplo_limites_y_opcional(self):
        self.assertIsNone(validar(E))
        self.assertIsNone(validar({k:v for k,v in E.items() if k != "umbral_gas"}))
        for c in proyecto.CAMPOS:
            for limite in ("minimo", "maximo"):
                if limite in c:
                    with self.subTest(campo=c["nombre"], limite=limite):
                        self.assertIsNone(validar(dict(E, **{c["nombre"]: c[limite]})))

    def test_tipos_faltantes_rangos_y_no_finitos(self):
        malos = [[], None, 42, dict(E, gas_adc=True), dict(E, gas_adc=1.5), dict(E, dispositivo_id=" "),
                 dict(E, gas_adc=-1), dict(E, gas_adc=4096), dict(E, clasificacion="OTRO"),
                 dict(E, temperatura_c=float("nan")), dict(E, temperatura_c=float("inf")),
                 dict(E, humedad_pct=False), dict(E, alarma_activa=2), dict(E, gas_adc=10**1000)]
        malos += [{k:v for k,v in E.items() if k != c["nombre"]} for c in proyecto.CAMPOS if c.get("obligatorio")]
        for i, dato in enumerate(malos):
            with self.subTest(caso=i): self.assertIsInstance(validar(dato), str)


class Ingestor(unittest.TestCase):
    def test_escenarios_de_persistencia(self):
        con = db.conectar(":memory:")
        self.addCleanup(con.close)
        td, te = "base/telemetria", "base/estado"
        casos = [(te, "online"), (te, "offline"), (td, "hola"),
                 (td, json.dumps({k:v for k,v in E.items() if k != "gas_adc"})),
                 (td, json.dumps(dict(E, gas_adc=4096))), (td, json.dumps(dict(E, gas_adc="alta"))),
                 (td, json.dumps(dict(E, temperatura_c=float("nan")))),
                 (td, json.dumps(E)), (td, json.dumps(dict(E, dispositivo_id="x'); DROP TABLE registros; --")))]
        with contextlib.redirect_stdout(io.StringIO()):
            for tema, texto in casos: procesar_mensaje(con, tema, texto, td, te)
        self.assertEqual(db.resumen(con)["total"], 2)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM eventos WHERE tipo='DATO_RECHAZADO'").fetchone()[0], 5)
        self.assertEqual([r[0] for r in con.execute("SELECT detalle FROM eventos WHERE tipo='ESTADO'")], ["online", "offline"])
        self.assertEqual(db.ultimos(con, 1)[0]["dispositivo_id"], "x'); DROP TABLE registros; --")

    def test_error_sqlite_no_detiene(self):
        con = db.conectar(":memory:")
        self.addCleanup(con.close)
        with patch("ingestor.db.insertar", side_effect=sqlite3.OperationalError("prueba")):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(procesar_mensaje(con, "datos", json.dumps(E), "datos", "estado"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(procesar_mensaje(con, "datos", json.dumps(E), "datos", "estado"))


class API(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        entorno = patch.dict(os.environ, {"PROYECTO_DB": str(Path(tmp.name) / "prueba.db")})
        entorno.start()
        self.addCleanup(entorno.stop)
        self.cliente = api.app.test_client()

    def test_vacia_y_parametros(self):
        self.assertEqual(self.cliente.get("/registros/ultimo").status_code, 404)
        self.assertEqual(self.cliente.get("/registros").json, [])
        self.assertEqual(self.cliente.get("/resumen").json["total"], 0)
        self.assertEqual(self.cliente.get("/horas").json, [])
        for valor in ["0", "500", "abc", "1.5", ""]:
            self.assertEqual(self.cliente.get("/registros?n=" + valor).status_code, 400)

    def test_claves_json_y_tipos(self):
        self.assertEqual(self.cliente.post("/registros", json=E).status_code, 401)
        self.assertEqual(self.cliente.post("/registros", json=E, headers={"X-API-Key":"mala"}).status_code, 401)
        for cuerpo in [dict(E, gas_adc=4096), dict(E, gas_adc=True), [], {"gas_adc":100}]:
            self.assertEqual(self.cliente.post("/registros", json=cuerpo, headers=H).status_code, 400)
        self.assertEqual(self.cliente.post("/registros", data="hola", content_type="application/json", headers=H).status_code, 400)

    def test_inyeccion_sql_y_panel(self):
        texto = "x'); DROP TABLE registros; --"
        self.assertEqual(self.cliente.post("/registros", json=dict(E, dispositivo_id=texto), headers=H).status_code, 201)
        self.assertEqual(self.cliente.get("/registros/ultimo").json["dispositivo_id"], texto)
        self.assertEqual(self.cliente.get("/resumen").json["total"], 1)
        self.assertEqual(self.cliente.get("/salud").json["estado"], "ok")
        self.assertEqual(self.cliente.get("/proyecto").json["principal"], "gas_adc")
        self.assertIn(b"textContent", self.cliente.get("/").data)

    def test_error_de_base_responde_500(self):
        with patch("api.db.insertar", side_effect=sqlite3.OperationalError("prueba")), patch.object(api.app.logger, "exception"):
            self.assertEqual(self.cliente.post("/registros", json=E, headers=H).status_code, 500)

    def test_ingestor_y_api_comparten_base(self):
        con = db.conectar(os.environ["PROYECTO_DB"])
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                procesar_mensaje(con, "datos", json.dumps(dict(E, gas_adc=3202)), "datos", "estado")
            self.assertEqual(self.cliente.get("/registros/ultimo").json["gas_adc"], 3202)
        finally: con.close()


class Firmware(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.reloj = 0
        class Pin:
            OUT, IN, PULL_UP = 1, 2, 3
            def __init__(self, numero, modo=None, pull=None): self.nivel = 1 if modo == self.IN else 0
            def value(self, nivel=None):
                if nivel is not None: self.nivel = nivel
                return self.nivel
        class ADC:
            ATTN_11DB = 1
            valor = 3202
            def __init__(self, pin): pass
            def atten(self, valor): pass
            def read(self): return self.valor
        class PWM:
            def __init__(self, pin, **kwargs): self.actual = 0
            def duty(self, valor): self.actual = valor
        class DHT22:
            def __init__(self, pin): pass
            def measure(self): pass
            def temperature(self): return 27.0
            def humidity(self): return 42.5
        machine = types.ModuleType("machine")
        machine.Pin, machine.ADC, machine.PWM = Pin, ADC, PWM
        dht = types.ModuleType("dht")
        dht.DHT22 = DHT22
        red = types.ModuleType("red")
        red.conectar_wifi = lambda: True
        for nombre, funcion in {"ticks_ms": lambda:self.reloj, "ticks_add":lambda a,b:a+b,
                                "ticks_diff":lambda a,b:a-b, "sleep_ms":lambda ms:None}.items():
            self.stack.enter_context(patch.object(time, nombre, funcion, create=True))
        self.stack.enter_context(patch.dict(sys.modules, {"machine":machine,"dht":dht,"red":red}))
        spec = importlib.util.spec_from_file_location("estacion", Path(__file__).with_name("estacion.py"))
        estacion = importlib.util.module_from_spec(spec)
        self.stack.enter_context(patch.dict(sys.modules, {"estacion":estacion}))
        spec.loader.exec_module(estacion)
        spec = importlib.util.spec_from_file_location("firmware_http_prueba", Path(__file__).with_name("main_wokwi.py"))
        self.fw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.fw)
        self.fw.estacion = estacion.Estacion()
        self.fw.led_envio = Pin(5, Pin.OUT)

    def test_respuesta_cerrada_y_errores_http(self):
        for codigo in [200,201,400,500]:
            respuesta = Mock(status_code=codigo)
            with patch.object(self.fw.requests, "post", return_value=respuesta):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.fw.enviar(E), codigo in [200,201])
            respuesta.close.assert_called_once()
        with patch.object(self.fw.requests, "post", side_effect=OSError("sin red")):
            with contextlib.redirect_stdout(io.StringIO()): self.assertFalse(self.fw.enviar(E))

    def test_lectura_invalida_no_se_publica(self):
        estacion = self.fw.estacion
        estacion.sensor.temperature = lambda: float("nan")
        with patch.object(self.fw, "Estacion", return_value=estacion), \
             patch.object(self.fw, "sleep_ms", side_effect=KeyboardInterrupt), \
             patch.object(self.fw.requests, "post") as post:
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
                self.fw.main()
        post.assert_not_called()
        self.assertFalse(estacion.muestra_valida)
        self.assertEqual(estacion.buzzer.actual, 0)

    def test_tres_fallos_y_reinicio_de_contador(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            for _ in range(3): self.fw.registrar_envio(False)
        self.assertIn("3 fallos", salida.getvalue())
        self.assertEqual(self.fw.led_envio.value(), 0)
        self.fw.registrar_envio(True)
        self.assertEqual(self.fw.fallos, 0)
        self.assertEqual(self.fw.led_envio.value(), 1)

    def test_boton_silencio_y_json_enteros(self):
        e = self.fw.estacion
        with contextlib.redirect_stdout(io.StringIO()):
            e.actualizar(self.reloj)
            e.boton_silencio.value(0)
            self.reloj = 40
            e.actualizar(self.reloj)
            self.reloj = 80
            e.actualizar(self.reloj)
            self.assertIsNotNone(e.fin_silencio)
            self.assertEqual(e.buzzer.actual, 0)
            cuerpo = self.fw.armar_cuerpo()
            self.assertEqual(cuerpo["alarma_activa"], 1)
            self.assertEqual(cuerpo["buzzer_silenciado"], 1)
            self.assertIsNone(validar(cuerpo))
            self.reloj = 15100
            e.actualizar(self.reloj)
            self.assertIsNone(e.fin_silencio)
            self.assertTrue(e.silencio_usado)
            e.gas.valor = 801
            self.reloj = 18000
            e.actualizar(self.reloj)
            self.assertFalse(e.silencio_usado)
            self.assertEqual(e.clasificacion, "NORMAL")


if __name__ == "__main__":
    unittest.main(verbosity=2)
