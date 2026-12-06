"""Publica desde la PC el ejemplo, texto de prueba o un estado en el broker del curso."""
import argparse
import json
from pathlib import Path
from paho.mqtt import publish
import proyecto


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", required=True)
    ap.add_argument("--grupo", required=True)
    ap.add_argument("--usuario")
    ap.add_argument("--clave")
    ap.add_argument("--puerto", type=int, default=1883)
    origen = ap.add_mutually_exclusive_group()
    origen.add_argument("--archivo", help="archivo con JSON o texto invalido")
    origen.add_argument("--texto", help="mensaje literal de prueba")
    origen.add_argument("--estado", choices=["online", "offline"])
    args = ap.parse_args()
    texto = args.estado or args.texto
    if args.archivo:
        texto = Path(args.archivo).read_text(encoding="utf-8")
    if texto is None:
        texto = json.dumps(proyecto.EJEMPLO)
    sufijo = "estado" if args.estado else proyecto.TEMA_DATOS
    tema = "utp/ds8/%s/%s/%s" % (args.grupo, proyecto.TEMA, sufijo)
    auth = {"username": args.usuario, "password": args.clave} if args.usuario else None
    publish.single(tema, texto, qos=1, hostname=args.broker, port=args.puerto, auth=auth)
    print("PUBLICADO", tema, texto)


if __name__ == "__main__":
    main()
