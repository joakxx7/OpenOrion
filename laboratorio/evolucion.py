"""Cómo viene andando ORION, con lo que pasó de verdad: qué salió bien, qué falló y por qué, y en qué se le va el tiempo.

Todo se cuenta de lo que quedó guardado. Nada se estima: cada número va con de cuántos casos salió, y donde no hay datos no hay número.
"""

import json
import re
import statistics
import unicodedata
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

import diagnostico
from ajustes import VERSION
from cerebro.habilidades import ESTADOS, sin_personales
from cerebro.trabajos import DE_FONDO
from herramientas import base, titulo
from laboratorio import CATEGORIAS, MAL
from memoria import normal
from windows import equipo

# Los que dicen algo de cómo trabaja ORION. Lo que cortó el usuario no es un éxito ni una falla.
TERMINADOS = ("hecho", "parcial", "bloqueado", "falló")
ETAPAS = {"escuchar": "Escuchar", "comprender": "Comprender", "planificar": "Planificar", "investigar": "Investigar", "razonar": "Razonar",
          "actuar": "Actuar", "responder": "Responder"}
CLASES = {"temporal": "Pasajera: puede salir si se repite", "configuracion": "Falta instalar, cambiar o autorizar algo",
          "permanente": "Va a fallar igual mientras se pida así", "": "Sin clasificar"}
_MINIMO = 10  # con menos pedidos, decir cuál es el cuello de botella sería adivinar
# Se mira en este orden, y vale la primera. Son palabras enteras y sin nada propio del momento: van tal cual al informe técnico.
_CLASIFICAN = [(clase, re.compile(rf"\b(?:{patron})\b")) for clase, patron in (
    ("temporal", r"en (?:este |ese )?momento|mientras (?:juegas|esperaba)|modo gaming|estas (?:jugando|usando)|por ahora"),
    ("permanente", r"ya no contesta como antes"),
    ("configuracion",
     r"falta descargar|falta completar|faltan partes|no (?:esta|estaba) (?:instalad|descargad|configurad|autorizad)[ao]s?|instalado y abierto"
     r"|se descarga gratis|fuera de las? carpetas?|home assistant|deshabilitad[ao]|protegido|como administrador|no (?:queda|hay) lugar|hacen falta"
     r"|repar(?:ar|a)|por seguridad|no lo permitio|no (?:uso|ejecuto|escribo|cierro|abro|autorizo)|no se (?:autoriza|toca)|otro atajo|en ajustes"),
    ("temporal",
     r"se corto|(?:no|ningun \w+) contest\w+|no respond\w+|no devolvio|tardo (?:mas|demasiado)|demasiado tiempo|sin internet|no hay internet|conectarme"
     r"|puede estar en uso|en marcha|espera a que termine|dejo de estar adelante|hay otra ventana|se cerro|al frente|contesto (?:vacio|algo)"
     r"|llegaron a su limite|vuelve a intentar|429|5\d\d"),
    ("permanente",
     r"no existe|no encontr\w+|no hay|ya no estan?|no esta|no es (?:una?|de|el)|ya (?:existe|hay|estaba|paso)|demasiado (?:grande|larg[ao]|corta|lejos)"
     r"|no se puede|no puedo|no se (?:leer|comprobar|dejo)|danad[ao]|contrasena|esta vacio|no conozco|solo cambio|no tiene|no aparece|no veo"
     r"|no entendi|no coinciden|no sirve|no permite"))]


def panorama(j, dias=30):
    """Todo lo que muestra el panel de evolución."""
    if type(dias) is not int or not 1 <= dias <= 365:
        raise ValueError("los días van de 1 a 365")
    e = j.evaluaciones
    return {
        "dias": dias, "uso": uso(j.memoria, dias), "fallas": fallas(j.memoria, dias), "soluciones": soluciones(j.memoria),
        "habilidades": habilidades(j.habilidades), "pendientes": pendientes(j.trabajos),
        "falta": [f for f in diagnostico.revisar(j) if f["bien"] is False],
        "evaluaciones": e.lista(), "en_marcha": e.en_marcha(), "modelos": e.modelos(), "versiones": e.versiones.lista(20),
        "etapas": ETAPAS, "clases": CLASES, "categorias": CATEGORIAS, "automatico": j.ajustes["laboratorio.automatico"]}


# ---------- El uso de todos los días ----------

def uso(memoria, dias=30):
    """Los pedidos de verdad: ni simulados, ni los del propio ORION, ni los del laboratorio, que tiene su propia memoria."""
    desde = date.today() - timedelta(days=dias - 1)
    filas = memoria.filas("SELECT estado, valor, creado, tiempos, velocidad FROM trabajos WHERE simulado = 0 AND origen != 'interno' AND creado >= ?",
                          desde.isoformat())
    estados = Counter(f["estado"] for f in filas)
    terminados = [f for f in filas if f["estado"] in TERMINADOS]
    por_dia = {(desde + timedelta(days=n)).isoformat(): {"bien": 0, "resto": 0} for n in range(dias)}
    for f in terminados:
        if f["creado"][:10] in por_dia:  # con el reloj cambiado, puede haber algo con fecha de mañana
            por_dia[f["creado"][:10]]["bien" if f["estado"] == "hecho" else "resto"] += 1
    tiempos = [json.loads(f["tiempos"] or "{}") for f in terminados]
    return {
        "total": len(terminados), "bien": estados["hecho"], "estados": dict(estados.most_common()),
        "opiniones": {"bien": sum(f["valor"] == 1 for f in filas), "mal": sum(f["valor"] == -1 for f in filas)},
        "por_dia": [{"dia": d, **v} for d, v in por_dia.items()], **_etapas(tiempos),
        "hasta_hablar": _reparto([t["hasta_hablar"] for t in tiempos if "hasta_hablar" in t]),
        "velocidad": _reparto([f["velocidad"] for f in terminados if f["velocidad"]])}


def _etapas(tiempos):
    """Cuántos segundos se lleva cada etapa en un pedido promedio, y cuál es la que más demora."""
    con = [t for t in tiempos if any(t.get(e) for e in ETAPAS)]
    suma = {e: sum(t.get(e, 0) for t in con) for e in ETAPAS}
    todo = sum(suma.values())
    etapas = [{"etapa": e, "segundos": round(s / len(con), 2), "parte": round(100 * s / todo)} for e, s in suma.items() if s] if todo else []
    peor = max(etapas, key=lambda x: x["parte"], default=None)
    return {"por_etapa": etapas, "medidos": len(con), "cuello": peor["etapa"] if peor and len(con) >= _MINIMO and peor["parte"] >= 40 else None}


def _reparto(valores):
    """Lo normal y lo peor de cada diez: un promedio esconde los que tardaron mucho."""
    if not valores:
        return None
    ordenados = sorted(valores)
    return {"mediana": round(statistics.median(ordenados), 1), "peor": round(ordenados[min(len(ordenados) - 1, int(len(ordenados) * 0.9))], 1), "de": len(ordenados)}


# ---------- Lo que falla ----------

def _por_que(motivo):
    """(clase, las palabras del motivo que la dicen)."""
    t, limpio = normal(motivo), unicodedata.normalize("NFC", motivo).strip()
    for c, patron in _CLASIFICAN:
        m = patron.search(t)
        if m:
            return c, (limpio if len(limpio) == len(t) else t)[m.start():m.end()].lower()
    return "", ""


def clase(motivo):
    """Si conviene repetirlo, si hay algo para arreglar, o si así no va a salir nunca. «» si no se puede saber."""
    return _por_que(motivo)[0]


def fallas(memoria, dias=30, limite=12):
    """Las acciones que más fallan, con sus motivos. Lo que el modelo pidió mal se cuenta aparte: no es un problema de la PC."""
    desde = (datetime.now() - timedelta(days=dias)).isoformat(timespec="seconds")
    salieron = Counter(n for f in memoria.filas("SELECT herramientas FROM trabajos WHERE simulado = 0 AND creado >= ? AND herramientas != ''", desde)
                       for n in f["herramientas"].split())
    grupos, mal_pedidas, veces = defaultdict(list), Counter(), Counter()
    for f in memoria.filas("SELECT herramienta, resultado, momento FROM acciones WHERE estado = 'falló' AND momento >= ? ORDER BY id", desde):
        veces[f["herramienta"]] += 1
        if f["resultado"].startswith("la pedí mal: "):
            mal_pedidas[f["herramienta"]] += 1
        else:
            c, dicho = _por_que(f["resultado"])
            grupos[f["herramienta"], c, dicho or re.sub(r"«[^»]*»|\d+", "…", f["resultado"])[:60]].append(f)
    filas = [{"herramienta": h, "accion": _accion(h), "motivo": base.para_el_usuario(casos[-1]["resultado"])[:300], "corto": dicho if c else "otro motivo",
              "clase": c, "veces": len(casos), "ultima": casos[-1]["momento"], "usos": salieron[h] + veces[h]}
             for (h, c, dicho), casos in grupos.items()]
    return {"frecuentes": sorted(filas, key=lambda x: (-x["veces"], x["ultima"]))[:limite], "distintas": len(filas), "total": sum(veces.values()),
            "mal_pedidas": [{"herramienta": h, "accion": _accion(h), "veces": n, "usos": salieron[h] + veces[h]} for h, n in mal_pedidas.most_common(limite)]}


def _accion(herramienta):
    h = base.todas.get(herramienta)
    return titulo(h) if h else herramienta


def soluciones(memoria, limite=12):
    """Lo que se aprendió de una falla, y lo que se averiguó para resolver algo."""
    lecciones = memoria.filas("SELECT texto, cambiado momento, confirmado FROM recuerdos WHERE tipo = 'leccion' ORDER BY cambiado DESC LIMIT ?", limite)
    averiguadas = memoria.filas("SELECT id, nombre texto, cambiada momento, estado, bien, mal FROM habilidades WHERE origen = 'investigación' "
                                "ORDER BY cambiada DESC LIMIT ?", limite)
    return sorted([{**f, "de": "error"} for f in lecciones] + [{**f, "de": "investigación"} for f in averiguadas], key=lambda x: x["momento"], reverse=True)[:limite]


# ---------- Lo que sabe y lo que quedó a medias ----------

def habilidades(h):
    todas = h.lista(limite=1000)
    return {"total": len(todas), "estados": {e: sum(x["estado"] == e for x in todas) for e in ESTADOS},
            "categorias": dict(Counter(x["categoria"] for x in todas).most_common()), "revisar": h.para_revisar()}


def pendientes(trabajos):
    """Lo que iba por su cuenta y no terminó, con lo que lo frena."""
    return [{c: t[c] for c in ("id", "pedido", "origen", "estado", "motivo", "creado", "se_puede_seguir")}
            for t in trabajos.historial(60, *DE_FONDO, "rutina", "programada")
            if not t["simulado"] and t["estado"] in ("en cola", "en pausa", "parcial", "bloqueado", "falló", "interrumpido")]


# ---------- Informe técnico ----------

def informe(j, dias=30):
    """En Markdown, para guardar o pedir ayuda. No lleva nada personal: ni pedidos, ni nombres, ni rutas, ni direcciones."""
    p, e = panorama(j, dias), j.evaluaciones
    ultima = next((x for x in p["evaluaciones"] if x["estado"] == "lista" and not x["cambios"]), None)
    detalle = e.una(ultima["id"]) if ultima else None
    version = (detalle or {}).get("version") or next(iter(p["versiones"]), None)
    u, partes = p["uso"], [f"# Informe técnico de ORION {VERSION}", f"Hecho el {datetime.now():%d/%m/%Y a las %H:%M}. No incluye pedidos ni datos personales.",
                           "## Equipo", equipo.resumen()]
    if version:
        partes += ["## Versiones", _tabla(("Pieza", "Versión"), version["datos"].items())]
    partes.append("## Pruebas del laboratorio")
    if detalle:
        r = detalle["resumen"]
        partes += [f"Evaluación {detalle['id']} del {detalle['momento'][:10]}, con {detalle['modelo'] or 'el modelo local'} y {detalle['vueltas']} vuelta{'s' * (detalle['vueltas'] > 1)}.",
                   _tabla(("Categoría", "Bien", "A veces", "Mal", "Sin probar"), [
                       *((CATEGORIAS[c], *(x[k] for k in ("bien", "a_veces", "mal", "sin_probar"))) for c, x in sorted(r["categorias"].items())),
                       ("**Total**", r["bien"], r["a_veces"], r["mal"], r["sin_probar"])])]
        malas = [x for x in detalle["resultados"] if x["resultado"] == MAL]
        if malas:
            partes += ["### Las que salieron mal", _tabla(("Prueba", "Vuelta", "Motivo"), [(x["caso"], x["vuelta"] + 1, x["motivo"]) for x in malas])]
        if detalle["comparada"]:
            c = detalle["comparada"]
            partes += ["### Contra la anterior", f"{c['pares']} pruebas en común: {c['bien_antes']} bien antes y {c['bien_despues']} ahora. Resultado: {c['veredicto']}.",
                       *(["Qué cambió:\n" + "\n".join(f"- {x}" for x in c["cambios"])] if c["cambios"] else [])]
    else:
        partes.append("Todavía no se hizo ninguna.")
    if len(p["modelos"]["modelos"]) > 1:
        partes += ["### Modelos", f"Con las {p['modelos']['pruebas']} pruebas que tienen en común.", _tabla(
            ("Modelo", "Bien", "Segundos por prueba", "Palabras por segundo", "Memoria"),
            [(m["modelo"], f"{m['bien']} de {m['probadas']}", m["segundos"], m["velocidad"] and round(m["velocidad"], 1), f"{(m['memoria'] or 0) / 2**30:.1f} GB")
             for m in p["modelos"]["modelos"]])]
    partes += [f"## Uso de los últimos {dias} días", f"{u['total']} pedidos terminados, {u['bien']} con todo hecho." if u["total"] else "Sin pedidos en ese tiempo."]
    if u["total"]:
        partes.append(_tabla(("Cómo terminó", "Pedidos"), u["estados"].items()))
    if u["por_etapa"]:
        partes += [f"Tiempo de cada etapa, promedio de {u['medidos']} pedidos:",
                   _tabla(("Etapa", "Segundos", "Parte"), [(ETAPAS[x["etapa"]], x["segundos"], f"{x['parte']} %") for x in u["por_etapa"]])]
    for nombre, dato, unidad in (("Hasta empezar a contestar", u["hasta_hablar"], "s"), ("Velocidad del modelo", u["velocidad"], "palabras por segundo")):
        if dato:
            partes.append(f"{nombre}: {dato['mediana']} {unidad} en el pedido del medio (de {dato['de']}).")
    if p["fallas"]["total"]:
        partes += ["## Acciones que fallaron", _tabla(("Acción", "Motivo", "Clase", "Veces", "Usos"), [
            (x["herramienta"], x["corto"], CLASES[x["clase"]], x["veces"], x["usos"]) for x in p["fallas"]["frecuentes"]]
            + [(x["herramienta"], "el modelo la pidió mal", "", x["veces"], x["usos"]) for x in p["fallas"]["mal_pedidas"]])]
    h = p["habilidades"]
    partes += ["## Habilidades", ", ".join(f"{n} {e}" for e, n in h["estados"].items() if n) or "Todavía ninguna.",
               *([f"Para revisar: {len(h['revisar'])}."] if h["revisar"] else [])]
    if p["falta"]:
        partes += ["## Le falta", "\n".join(f"- {f['titulo']}: {f['detalle']}" for f in p["falta"])]
    return sin_personales("\n\n".join(partes)) + "\n"


def _tabla(titulos, filas):
    def celda(x):
        return "" if x is None else str(x).replace("|", "/").replace("\n", " ")
    return "\n".join("| " + " | ".join(map(celda, f)) + " |" for f in (titulos, ["---"] * len(titulos), *filas))
