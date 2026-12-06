"""Ejecuta comprobaciones y genera evidencia local sin usar el broker del docente.
No borra proyecto.db ni datos.csv. Los ensayos usan bases temporales; el CSV de demostracion se guarda en evidencias.
"""
import contextlib
from datetime import datetime, timezone
import io
import json
import logging
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

import requests
from werkzeug.serving import make_server
import api
import db
import proyecto
from ingestor import procesar_mensaje

LAB = Path(__file__).resolve().parent
OUT = LAB / "evidencias"
E = proyecto.EJEMPLO
H = {"X-API-Key": api.API_KEY}


@contextlib.contextmanager
def servidor(base):
    with patch.dict(os.environ, {"PROYECTO_DB": str(base)}):
        servidor = make_server("127.0.0.1", 0, api.app)
        hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
        hilo.start()
        try:
            yield "http://127.0.0.1:%d" % servidor.server_port
        finally:
            servidor.shutdown()
            hilo.join(timeout=5)
            servidor.server_close()


def main():
    OUT.mkdir(exist_ok=True)
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    meta = {"ejecutado_utc": datetime.now(timezone.utc).isoformat(),
            "alcance": "HTTP local real; ingestor invocado sin transporte MQTT; hardware simulado en pruebas_locales.py",
            "fuera_del_alcance_de_este_script": ["MQTT: ver revision_completa.json", "navegador: ver panel_navegador.json", "broker del docente y Wokwi: pendientes"]}
    pruebas = subprocess.run([sys.executable, "-X", "utf8", "pruebas_locales.py"], cwd=LAB, capture_output=True, text=True, encoding="utf-8")
    (OUT / "pruebas_locales.txt").write_text(pruebas.stdout + pruebas.stderr, encoding="utf-8")
    if pruebas.returncode: raise RuntimeError("Fallaron pruebas_locales.py")
    cuenta = re.search(r"Ran (\d+) tests", pruebas.stderr)
    if not cuenta: raise RuntimeError("No se pudo leer la cantidad de pruebas locales")
    meta["cantidad_pruebas_locales"] = int(cuenta[1])
    meta["pruebas_locales"] = "%s pruebas correctas; ver pruebas_locales.txt" % cuenta[1]
    with tempfile.TemporaryDirectory(prefix="lab_", dir=OUT) as temp:
        temp = Path(temp)
        with servidor(temp / "verificador.db") as url:
            prueba = subprocess.run([sys.executable,"-X","utf8","verificar_api.py","--url",url,"--clave",api.API_KEY],
                                   cwd=LAB, capture_output=True, text=True, encoding="utf-8")
            (OUT / "verificar_api.txt").write_text(prueba.stdout + prueba.stderr, encoding="utf-8")
            m = re.search(r"Resultado: (\d+) de (\d+) comprobaciones", prueba.stdout)
            if prueba.returncode or not m or m[1] != m[2]: raise RuntimeError("Fallo el verificador original")
            meta["verificador"] = {"correctas":int(m[1]),"total":int(m[2])}
        # Parte D: mensajes exactos y resultados obtenidos por el procesador real.
        con = db.conectar(temp / "persistencia.db")
        td, te = "utp/ds8/TU_USUARIO/monitoreo-incendios-a3/telemetria", "utp/ds8/TU_USUARIO/monitoreo-incendios-a3/estado"
        sin_campo = {k:v for k,v in E.items() if k != "gas_adc"}
        casos_d = [("Registro valido",td,json.dumps(E)),("Estado online",te,"online"),
                   ("Caida del dispositivo",te,"offline"),("No es JSON",td,"hola"),
                   ("Campo obligatorio faltante",td,json.dumps(sin_campo)),
                   ("Fuera de rango",td,json.dumps(dict(E,gas_adc=4096))),
                   ("Tipo incorrecto",td,json.dumps(dict(E,gas_adc="alta"))),
                   ("Numero no finito",td,json.dumps(dict(E,gas_adc=float("nan")))),
                   ("Inyeccion SQL",td,json.dumps(dict(E,dispositivo_id="x'); DROP TABLE registros; --")))]
        filas_d = []
        for nombre,tema,texto in casos_d:
            antes = db.resumen(con)["total"]
            captura = io.StringIO()
            with contextlib.redirect_stdout(captura): procesar_mensaje(con,tema,texto,td,te)
            despues = db.resumen(con)["total"]
            filas_d.append({"escenario":nombre,"tema":tema,"mensaje":texto,"observado":captura.getvalue().strip(),"filas_nuevas":despues-antes})
        assert db.resumen(con)["total"] == 2
        assert con.execute("SELECT COUNT(*) FROM eventos WHERE tipo='DATO_RECHAZADO'").fetchone()[0] == 5
        meta["parte_d"] = filas_d
        meta["estadisticas_d"] = dict(db.resumen(con))
        con.close()
        # Parte I: peticiones por HTTP a un servidor real, con base independiente.
        base_i = temp / "integracion.db"
        filas_i = []
        with servidor(base_i) as url:
            def registrar(nombre,metodo,ruta,esperado,**kwargs):
                r = requests.request(metodo,url+ruta,timeout=5,**kwargs)
                assert r.status_code == esperado, (nombre,r.status_code,r.text)
                filas_i.append({"escenario":nombre,"peticion":metodo+" "+ruta,"esperado":esperado,"observado":r.status_code,"respuesta":r.json()})
                return r
            registrar("Base vacia","GET","/registros/ultimo",404)
            registrar("Registro valido","POST","/registros",201,json=E,headers=H)
            registrar("Sin clave","POST","/registros",401,json=E)
            registrar("Fuera de rango","POST","/registros",400,json=dict(E,gas_adc=4096),headers=H)
            registrar("Campo obligatorio faltante","POST","/registros",400,json=sin_campo,headers=H)
            registrar("Cuerpo ilegible","POST","/registros",400,data="hola",headers=dict(H,**{"Content-Type":"application/json"}))
            registrar("Parametro malo","GET","/registros?n=500",400)
            registrar("Inyeccion SQL","POST","/registros",201,json=dict(E,dispositivo_id="x'); DROP TABLE registros; --"),headers=H)
            assert requests.get(url+"/resumen",timeout=5).json()["total"] == 2
            con = db.conectar(base_i)
            with contextlib.redirect_stdout(io.StringIO()):
                procesar_mensaje(con,td,json.dumps(dict(E,gas_adc=3202)),td,te)
            con.close()
            r = registrar("Ingestor y API: misma base, sin transporte MQTT","GET","/registros/ultimo",200)
            assert r.json()["gas_adc"] == 3202
        try:
            requests.get(url+"/salud",timeout=0.5)
            raise AssertionError("El servidor deberia estar apagado")
        except requests.ConnectionError:
            filas_i.append({"escenario":"API apagada","observado":"ConnectionError real al consultar /salud; aviso visual del panel pendiente"})
        meta["parte_i"] = filas_i
        # Base y CSV de demostracion: son datos sinteticos, no lecturas de Wokwi.
        con = db.conectar(temp / "demostracion.db")
        for gas,nivel,alarma,silencio in [(801,"NORMAL",0,0),(2402,"ADVERTENCIA",0,0),(3202,"PELIGRO",1,0),(3202,"PELIGRO",1,1),(801,"NORMAL",0,0)]:
            db.insertar(con,dict(E,gas_adc=gas,clasificacion=nivel,alarma_activa=alarma,buzzer_silenciado=silencio))
        db.exportar_csv(con,OUT/"datos_demostracion.csv")
        meta["datos_demostracion_csv"] = {"origen":"5 registros sinteticos de demostracion",**dict(db.resumen(con))}
        con.close()
    (OUT/"resultados.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Verificador: %d de %d" % (meta["verificador"]["correctas"],meta["verificador"]["total"]))
    print("Pruebas locales: %d correctas" % meta["cantidad_pruebas_locales"])
    print("Evidencias:",OUT)


if __name__ == "__main__":
    main()
