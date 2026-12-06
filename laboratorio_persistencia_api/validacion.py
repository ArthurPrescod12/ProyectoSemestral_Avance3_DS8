import math

from proyecto import CAMPOS


def validar(d):
    """Devuelve un texto con el problema, o None si el mensaje es valido."""
    # TODO 7: recorre CAMPOS y comprueba, en este orden:
    #   - d es un diccionario (si no: "no es un objeto JSON");
    #   - cada campo obligatorio existe y no es None (si no: "falta el campo X"); un campo opcional ausente se omite;
    #   - tipo "texto": es str no vacio; tipo "entero": int (NO bool); tipo "real": int o float (NO bool);
    #     un numero debe ser finito (math.isfinite: json.loads acepta NaN e Infinity);
    #   - minimo, maximo y permitidos si el campo los define.
    if not isinstance(d, dict):
        return "no es un objeto JSON"
    for c in CAMPOS:
        n = c["nombre"]
        v = d.get(n)
        if v is None:
            if c.get("obligatorio"):
                return "falta el campo " + n
            continue
        tipo = c["tipo"]
        if tipo == "texto":
            if not isinstance(v, str) or not v.strip():
                return n + " debe ser texto no vacio"
        else:
            correcto = type(v) is int if tipo == "entero" else type(v) in (int, float)
            if not correcto:
                return n + " debe ser " + tipo
            # Un int de Python es finito; isfinite sobre un int enorme puede desbordarse.
            if isinstance(v, float) and not math.isfinite(v):
                return n + " debe ser finito"
        if "minimo" in c and v < c["minimo"]:
            return n + " esta bajo el minimo"
        if "maximo" in c and v > c["maximo"]:
            return n + " supera el maximo"
        if "permitidos" in c and v not in c["permitidos"]:
            return n + " no esta entre los valores permitidos"
    return None
