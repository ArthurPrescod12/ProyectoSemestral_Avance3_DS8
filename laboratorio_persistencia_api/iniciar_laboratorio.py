"""Inicio local del panel y la API, con la base siempre en esta carpeta."""
import os
from pathlib import Path
import threading
import webbrowser


def main():
    os.chdir(Path(__file__).resolve().parent)
    import api
    print("Panel: http://127.0.0.1:5000/")
    print("Base: proyecto.db (o la ruta PROYECTO_DB si la configuraste)")
    print("En otra terminal: python cliente.py --cantidad 20 --pausa 1")
    print("Ctrl+C para detener la API.")
    abrir = threading.Timer(1.5, lambda:webbrowser.open("http://127.0.0.1:5000/"))
    abrir.daemon = True
    abrir.start()
    api.app.run(host="127.0.0.1", port=5000)


if __name__ == "__main__":
    main()
