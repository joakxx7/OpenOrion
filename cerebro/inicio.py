"""Atajos del inicio. Un espacio es una rutina de ventanas, sin permisos guardados."""

from collections import Counter

from cerebro import rutinas
from cerebro.habilidades import asdict_corto
from cerebro.planificacion import revisar_pasos
from herramientas import archivos
from windows import ventanas

PREFIJO = "Espacio · "
POSICIONES = ("mover", "maximizar", "izquierda", "derecha")


def escritorio():
    visibles = [v for v in ventanas.ventanas() if v.id not in ventanas.propias and v.programa
                and not set("{}\r\n").intersection(v.programa)]
    veces = Counter(v.programa for v in visibles)
    return {"monitores": [{"numero": m.numero, "principal": m.principal} for m in ventanas.monitores()],
            "repetidas": [p for p, n in veces.items() if n > 1],
            "ventanas": [{"programa": v.programa, "monitor": v.monitor,
                          "accion": "maximizar" if v.estado == "maximizada" else "mover"}
                         for v in visibles if veces[v.programa] == 1]}


def pasos(filas):
    if not 1 <= len(filas) <= 12 or len({f["programa"] for f in filas}) != len(filas):
        raise ValueError("elige de 1 a 12 programas distintos")
    if any(f["accion"] not in POSICIONES or type(f["monitor"]) is not int or not 1 <= f["monitor"] <= 16
           or not f["programa"] or set("{}\r\n").intersection(f["programa"]) for f in filas):
        raise ValueError("revisa las posiciones del espacio")
    return [rutinas._hace("acomodar_ventana", ventana=ventanas.EXACTA + f["programa"],
                          monitor=f["monitor"], accion=f["accion"]) for f in filas]


def espacio(r):
    """Si se amplió en el editor de rutinas, que solo se ejecute y se edite allí."""
    if not r["nombre"].startswith(PREFIJO) or r["cuando"] or r["permisos"] or len(r["frases"]) > 1:
        return None
    try:
        filas = [{"programa": a["ventana"].removeprefix(ventanas.EXACTA), "monitor": a["monitor"], "accion": a["accion"]}
                 for a in (p["argumentos"] for p in r["pasos"])]
        if [asdict_corto(p) for p in revisar_pasos(pasos(filas))] == r["pasos"]:
            return {"id": r["id"], "nombre": r["nombre"][len(PREFIJO):], "frase": next(iter(r["frases"]), ""),
                    "activa": bool(r["activa"]), "ventanas": filas}
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


def guardar(motor, nombre, frase, filas, id=None):
    anterior = espacio(motor.una(id)) if id else None
    if id and not anterior:
        raise ValueError("esa rutina se edita desde Rutinas")
    nombre, frase = nombre.strip(), frase.strip()
    if not 1 <= len(nombre) <= 50 or len(frase) > 80 or set("{}").intersection(frase):
        raise ValueError("revisa el nombre y la frase del espacio")
    if not anterior or anterior["ventanas"] != filas:
        validar(filas)
    return motor.guardar({"nombre": PREFIJO + nombre, "frases": [frase], "pasos": pasos(filas)}, id)


def validar(filas):
    actual = escritorio()
    for f in filas:
        if f["monitor"] not in {m["numero"] for m in actual["monitores"]}:
            raise ValueError(f"falta el monitor {f['monitor']}")
        if f["programa"] not in {v["programa"] for v in actual["ventanas"]}:
            raise ValueError(f"necesito una sola ventana abierta de {f['programa']}")


def ordenar(trabajos, seleccion):
    vista = {f["marca"]: f for f in archivos.vista_descargas()}
    if not 1 <= len(seleccion) <= 30 or len(set(seleccion)) != len(seleccion) or not set(seleccion) <= vista.keys():
        raise ValueError("la selección ya no coincide, vuelve a revisar Descargas")
    grupos = {}
    for marca in seleccion:
        f = vista[marca]
        grupos.setdefault(f["destino"], []).append(f["nombre"])
    acciones = [rutinas._hace("organizar_archivos", accion="mover", archivos=["Descargas/" + n for n in nombres],
                              destino="Descargas/" + destino) for destino, nombres in grupos.items()]
    nombre = "Ordenar la selección de Descargas"
    return trabajos.lanzar(nombre, "rutina", plan=rutinas._como_plan(nombre, acciones), seleccion_descargas=",".join(seleccion))
