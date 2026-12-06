# Persistencia SQLite. TODO 1 a 6 resueltos.
import csv
import sqlite3
from datetime import datetime, timezone

import proyecto
from proyecto import CAMPOS, TABLA, CAMPO_PRINCIPAL

TIPOS_SQL = {"entero": "INTEGER", "real": "REAL", "texto": "TEXT"}
COLUMNAS = [c["nombre"] for c in CAMPOS]


def literal(v):
    """Valor fijo de proyecto.py (no de un usuario) escrito en una restriccion CHECK."""
    return "'" + v.replace("'", "''") + "'" if isinstance(v, str) else str(v)


def definicion_columna(c):
    """Ej.: humedad INTEGER NOT NULL CHECK (humedad BETWEEN 0 AND 100)"""
    n = c["nombre"]
    partes = [n, TIPOS_SQL[c["tipo"]]]
    if c.get("obligatorio"):
        partes.append("NOT NULL")
    if "minimo" in c and "maximo" in c:
        partes.append("CHECK (%s BETWEEN %s AND %s)" % (n, literal(c["minimo"]), literal(c["maximo"])))
    elif "minimo" in c:
        partes.append("CHECK (%s >= %s)" % (n, literal(c["minimo"])))
    elif "maximo" in c:
        partes.append("CHECK (%s <= %s)" % (n, literal(c["maximo"])))
    if "permitidos" in c:
        partes.append("CHECK (%s IN (%s))" % (n, ", ".join(literal(v) for v in c["permitidos"])))
    return " ".join(partes)


def esquema():
    columnas = ["id INTEGER PRIMARY KEY AUTOINCREMENT", "fecha TEXT NOT NULL"]
    columnas += [definicion_columna(c) for c in CAMPOS]
    return ("CREATE TABLE IF NOT EXISTS %s (\n    %s\n);\n"
            "CREATE INDEX IF NOT EXISTS idx_%s_fecha ON %s (fecha);\n"
            "CREATE TABLE IF NOT EXISTS eventos (\n"
            "    id INTEGER PRIMARY KEY AUTOINCREMENT,\n    fecha TEXT NOT NULL,\n"
            "    tipo TEXT NOT NULL,\n    detalle TEXT\n);\n"
            % (TABLA, ",\n    ".join(columnas), TABLA, TABLA))


def ahora():
    """Fecha y hora UTC en formato ISO 8601 (ej. 2026-11-12T14:30:05Z)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def conectar(ruta=None):
    con = sqlite3.connect(ruta or proyecto.DB)
    con.row_factory = sqlite3.Row
    con.executescript(esquema())
    return con


def insertar(con, d):
    """Guarda un registro y devuelve su id."""
    nombres = ["fecha"] + COLUMNAS
    sql = "INSERT INTO %s (%s) VALUES (%s)" % (TABLA, ", ".join(nombres), ", ".join("?" for _ in nombres))
    with con:
        cursor = con.execute(sql, [ahora()] + [d.get(n) for n in COLUMNAS])
    return cursor.lastrowid


def registrar_evento(con, tipo, detalle=""):
    with con:
        con.execute("INSERT INTO eventos (fecha, tipo, detalle) VALUES (?, ?, ?)", (ahora(), tipo, detalle))


def ultimos(con, n=10):
    return con.execute("SELECT * FROM %s ORDER BY id DESC LIMIT ?" % TABLA, (n,)).fetchall()


def promedio_por_hora(con):
    return con.execute("SELECT substr(fecha, 1, 13) AS hora, ROUND(AVG(%s), 1) AS promedio, "
                       "COUNT(*) AS n FROM %s GROUP BY hora ORDER BY hora" % (CAMPO_PRINCIPAL, TABLA)).fetchall()


def resumen(con):
    return con.execute("SELECT COUNT(*) AS total, MIN(%s) AS minimo, MAX(%s) AS maximo, "
                       "ROUND(AVG(%s), 1) AS promedio FROM %s" %
                       (CAMPO_PRINCIPAL, CAMPO_PRINCIPAL, CAMPO_PRINCIPAL, TABLA)).fetchone()


def exportar_csv(con, ruta):
    nombres = ["fecha"] + COLUMNAS
    filas = con.execute("SELECT %s FROM %s ORDER BY id" % (", ".join(nombres), TABLA))
    cantidad = 0
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(nombres)
        for fila in filas:
            escritor.writerow(fila)
            cantidad += 1
    return cantidad
