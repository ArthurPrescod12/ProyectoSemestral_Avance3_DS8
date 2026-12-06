"""Inicia el receptor MQTT y el dashboard del proyecto."""
import hashlib
import re
import subprocess
import sys
import venv
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode

PROYECTO = Path(__file__).resolve().parent
BACKEND = PROYECTO / "Avance3_IoT_Silencio"
CONFIG = BACKEND / "prefijo-local.txt"
ENTORNO = BACKEND / ".venv"
WOKWI = "https://wokwi.com/projects/480352064884833281"
HOST = "127.0.0.1"
PUERTO = 8000
FORMATO_PREFIJO = re.compile(r"utp/ds8/[a-zA-Z0-9_-]+/[a-zA-Z0-9_-]+")


class ServidorDashboard(ThreadingHTTPServer):
    allow_reuse_address = False


def leer_prefijo():
    guardado = CONFIG.read_text(encoding="utf-8-sig").strip() if CONFIG.exists() else ""
    if len(guardado) <= 120 and FORMATO_PREFIJO.fullmatch(guardado):
        return guardado

    print("Copia el valor de PREFIJO que usas en main.py de Wokwi.")
    print("Ejemplo: utp/ds8/g01/monitoreo-incendios-a3")
    while True:
        prefijo = input("Prefijo MQTT: ").strip()
        if len(prefijo) <= 120 and FORMATO_PREFIJO.fullmatch(prefijo):
            CONFIG.write_text(prefijo + "\n", encoding="utf-8")
            return prefijo
        print("Usa el formato utp/ds8/GRUPO/PROYECTO.")


def preparar_python():
    python = ENTORNO / "Scripts" / "python.exe"
    if not python.is_file():
        print("Preparando el entorno de Python...")
        venv.create(ENTORNO, with_pip=True)

    requisitos = BACKEND / "requirements.txt"
    huella = hashlib.sha256(requisitos.read_bytes()).hexdigest()
    marca = ENTORNO / "requisitos-instalados.txt"
    if not marca.is_file() or marca.read_text(encoding="ascii").strip() != huella:
        print("Comprobando las dependencias...")
        subprocess.run(
            [str(python), "-m", "pip", "--disable-pip-version-check", "install", "-r", str(requisitos)],
            cwd=BACKEND,
            check=True,
        )
        marca.write_text(huella + "\n", encoding="ascii")
    return python


def main():
    print("Inicio del proyecto IoT")
    try:
        handler = partial(SimpleHTTPRequestHandler, directory=str(PROYECTO / "dist"))
        try:
            servidor = ServidorDashboard((HOST, PUERTO), handler)
        except OSError as error:
            print(f"No se pudo abrir el dashboard en {HOST}:{PUERTO}. {error}")
            print("Si ya tienes el dashboard abierto desde otra terminal, detén ese servidor o usa esa sesión.")
            return 1

        with servidor:
            prefijo = leer_prefijo()
            python = preparar_python()
            receptor = subprocess.Popen(
                [str(python), "-u", "backend/receptor.py", "--prefijo", prefijo],
                cwd=BACKEND,
            )
            try:
                panel = f"http://{HOST}:{PUERTO}/?{urlencode({'prefijo': prefijo})}"
                print(f"Prefijo MQTT: {prefijo}")
                print(f"Dashboard: {panel}")
                print(f"Wokwi: {WOKWI}")
                print("Pulsa Start en Wokwi. Para detener el receptor y el panel, pulsa Ctrl+C aquí.")
                webbrowser.open(WOKWI)
                webbrowser.open(panel)
                servidor.timeout = 0.25
                while receptor.poll() is None:
                    servidor.handle_request()
                print(f"El receptor se detuvo con código {receptor.returncode}. Revisa el mensaje anterior.")
                return 1
            except KeyboardInterrupt:
                try:
                    receptor.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
                raise
            finally:
                if receptor.poll() is None:
                    receptor.terminate()
                    receptor.wait()
    except (KeyboardInterrupt, EOFError):
        print("\nProyecto detenido.")
        return 0
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"No se pudo iniciar el proyecto. {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
