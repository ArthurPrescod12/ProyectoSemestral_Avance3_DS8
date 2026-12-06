# API REST. TODO 9 a 14 resueltos. Clave de escritura: variable de entorno API_KEY.
import os
import sqlite3

from flask import Flask, g, jsonify, request, Response

import db
import proyecto
from validacion import validar

API_KEY = os.environ.get("API_KEY", "clave-curso")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel.html"), encoding="utf-8") as archivo:
    HTML = archivo.read()

app = Flask(__name__)


def conexion():
    """Una conexion por peticion (SQLite no se comparte entre hilos)."""
    if "con" not in g:
        g.con = db.conectar(os.environ.get("PROYECTO_DB"))
    return g.con


@app.teardown_appcontext
def cerrar(_exc):
    con = g.pop("con", None)
    if con is not None:
        con.close()


def fila_a_dict(f):
    return {k: f[k] for k in f.keys()}


def clave_valida():
    return request.headers.get("X-API-Key") == API_KEY


@app.get("/salud")
def salud():
    return jsonify(estado="ok", registros=db.resumen(conexion())["total"])


@app.get("/proyecto")
def ver_proyecto():
    return jsonify(nombre=proyecto.NOMBRE, principal=proyecto.CAMPO_PRINCIPAL,
                   campos=[c["nombre"] for c in proyecto.CAMPOS])


@app.post("/registros")
def crear_registro():
    if not clave_valida():
        return jsonify(error="clave de API invalida"), 401
    cuerpo = request.get_json(silent=True)
    problema = validar(cuerpo)
    if problema:
        return jsonify(error=problema), 400
    try:
        nuevo_id = db.insertar(conexion(), cuerpo)
    except sqlite3.Error:
        app.logger.exception("No se pudo guardar el registro")
        return jsonify(error="no se pudo guardar el registro"), 500
    return jsonify(id=nuevo_id), 201


@app.get("/registros")
def listar_registros():
    try:
        n = int(request.args.get("n", "10"))
    except ValueError:
        return jsonify(error="n debe ser entero"), 400
    if not 1 <= n <= 100:
        return jsonify(error="n debe estar entre 1 y 100"), 400
    return jsonify([fila_a_dict(f) for f in db.ultimos(conexion(), n)])


@app.get("/registros/ultimo")
def ultimo_registro():
    filas = db.ultimos(conexion(), 1)
    if not filas:
        return jsonify(error="no hay registros"), 404
    return jsonify(fila_a_dict(filas[0]))


@app.get("/resumen")
def ver_resumen():
    return jsonify(fila_a_dict(db.resumen(conexion())))


@app.get("/horas")
def ver_horas():
    return jsonify([fila_a_dict(f) for f in db.promedio_por_hora(conexion())])


@app.get("/")
def panel():
    return Response(HTML, mimetype="text/html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
