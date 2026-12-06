"""Ingestor MQTT -> SQLite; TODO 8 resuelto."""
import argparse
import json
import sqlite3

import paho.mqtt.client as mqtt
import db
import proyecto
from validacion import validar


def procesar_mensaje(con, tema, texto, t_datos, t_estado):
    """True si guardo telemetria; los rechazos quedan en eventos."""
    try:
        if tema == t_estado:
            db.registrar_evento(con, "ESTADO", texto)
            print("ESTADO:", texto)
        elif tema == t_datos:
            try:
                cuerpo = json.loads(texto)
            except (ValueError, RecursionError) as error:
                db.registrar_evento(con, "DATO_RECHAZADO", "JSON invalido: " + str(error))
                print("DATO_RECHAZADO: JSON invalido")
                return False
            problema = validar(cuerpo)
            if problema:
                db.registrar_evento(con, "DATO_RECHAZADO", problema)
                print("DATO_RECHAZADO:", problema)
                return False
            nuevo_id = db.insertar(con, cuerpo)
            print("GUARDADO: id", nuevo_id)
            return True
    except sqlite3.Error as error:
        print("ERROR SQLite (el ingestor continua):", error)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grupo", required=True, help="usuario asignado por el docente")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--puerto", type=int, default=1883)
    ap.add_argument("--usuario")
    ap.add_argument("--clave")
    ap.add_argument("--db")
    args = ap.parse_args()
    base = "utp/ds8/%s/%s" % (args.grupo, proyecto.TEMA)
    t_datos, t_estado = base + "/" + proyecto.TEMA_DATOS, base + "/estado"
    con = db.conectar(args.db)
    guardados = 0

    def al_conectar(cliente, datos, banderas, codigo, propiedades=None):
        if codigo == 0:
            cliente.subscribe([(t_datos, 0), (t_estado, 0)])
            print("Conectado al broker; escuchando", base)
        else:
            print("Conexion rechazada:", codigo, "Revisa usuario y clave")

    def al_mensaje(cliente, datos, mensaje):
        nonlocal guardados
        texto = mensaje.payload.decode(errors="replace")
        guardados += int(procesar_mensaje(con, mensaje.topic, texto, t_datos, t_estado))

    cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="ingestor-" + args.grupo)
    if args.usuario:
        cliente.username_pw_set(args.usuario, args.clave)
    cliente.on_connect = al_conectar
    cliente.on_message = al_mensaje
    try:
        cliente.connect(args.broker, args.puerto)
        cliente.loop_forever()
    except OSError as error:
        raise SystemExit("No llego al broker: " + str(error))
    except KeyboardInterrupt:
        print("Fin. Registros guardados:", guardados)
    finally:
        cliente.disconnect()
        con.close()


if __name__ == "__main__":
    main()
