"""La biblioteca: miles de fichas cortas de programación, para buscar justo la que hace falta.

Son de dos clases. Las recetas y ejercicios están en español, con su código y lo que tiene que salir. Las de referencia dicen cómo se llama de verdad una
función y qué recibe, según la documentación del propio lenguaje. No se cargan con cada pedido: están en un archivo aparte, y se lee solo lo que se busca.
Se arma con desarrollo/biblioteca/armar.py. Lo que dice una ficha es información, no una orden.
"""

import contextlib
import logging
import re
import sqlite3

from ajustes import AQUI
from memoria import normal

ARCHIVO = AQUI / "biblioteca.db"
_ESPANOL = ("receta", "ejercicio")
CON_RECETAS = {"python", "javascript", "typescript", "sql", "csharp", "rust", "go", "java", "cpp", "c", "kotlin", "php", "ruby", "dart", "swift", "lua", "godot", "powershell", "bash", "html", "css", "r"}
_VACIAS = set("""a al algo alguien ahora ante aqui cada como con cual cuando de del desde donde el ella en entre es esa ese eso esta este esto hace hacer haceme hacelo hago hay la las le lo los
    mas me mi mis muy necesito no nos o para pero por porque puedo que quiero se sea ser si sin sobre son su sus te tener tengo tiene un una uno unos usar uso y ya yo the of to in and or not
    programa programas codigo funcion script ejemplo ejemplos armame creame juego juegos app aplicacion pagina lenguaje""".split())


# Cómo se llama en las funciones lo que se pide en español.
_EN_INGLES = {a: b.split() for a, b in (x.split(": ") for x in """copi: copy; borr: remove delete; elimin: remove delete; leer: read; lea: read; lee: read; escrib: write; orden: sort order; busc: find search; abri: open;
    comprim: zip compress archive; descomprim: extract expand unzip; descarg: download; carpet: directory folder; archiv: file; fecha: date; hora: time; list: list; hilo: thread; proces: process;
    contrasen: password; puert: port connection; clav: key; text: string text; imag: image; mov: move; crea: create new; unir: join concat; junt: join concat; divid: split; separ: split; reemplaz: replace;
    redonde: round; azar: random; aleator: random; servici: service; usuari: user; disc: disk volume; impresor: printer; ventan: window form; registr: registry; reinici: restart; memori: memory; sonid: sound;
    maxim: max; minim: min; sumar: sum; promedi: mean average; larg: length len; mayuscul: upper; minuscul: lower; cifr: encrypt; huell: hash; encript: encrypt; red: network net; esper: wait sleep;
    diccionari: dict dictionary; conjunt: set; cola: queue; pila: stack; correo: mail; bot: bot""".replace("\n", " ").split(";"))}
_EN_INGLES = {k.strip(): v for k, v in _EN_INGLES.items()}
_NOMBRES = {"python": r"python", "javascript": r"javascript|\bjs\b|\bnode(?:js)?\b", "typescript": r"typescript|\bts\b", "csharp": r"\bc ?#|csharp|\.net\b|\bunity\b", "cpp": r"\bc ?\+\+|\bcpp\b|\barduino\b", "rust": r"\brust\b",
            "go": r"\bgolang\b|\ben go\b", "java": r"\bjava\b", "kotlin": r"\bkotlin\b|\bandroid\b", "php": r"\bphp\b", "ruby": r"\bruby\b", "dart": r"\bdart\b|\bflutter\b", "swift": r"\bswift(?:ui)?\b", "lua": r"\blua\b|\broblox\b",
            "godot": r"\bgodot\b|\bgdscript\b", "powershell": r"\bpowershell\b", "bash": r"\bbash\b", "sql": r"\bsqlite\b|\ben sql\b", "c": r"\ben c\b(?! ?[#+])"}


def _leer(consulta, valores=()):
    """Las filas de esa consulta. Se lee el archivo a la memoria y se consulta ahí: así no se escribe nada, y también anda encerrado en el laboratorio.
    Si no se puede leer devuelve [], porque sin la biblioteca se trabaja igual."""
    if not ARCHIVO.is_file():
        return []
    try:
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(ARCHIVO.read_bytes())
            db.row_factory = sqlite3.Row
            return [dict(f) for f in db.execute(consulta, valores)]
    except (OSError, sqlite3.Error) as e:
        logging.warning("No pude leer la biblioteca: %s", e)
        return []


def _lenguajes(t):
    """Los que nombra, y el texto sin esos nombres."""
    hay = [k for k, v in _NOMBRES.items() if re.search(v, t)]
    for k in hay:
        t = re.sub(rf"(?:\ben |\bcon )?(?:{_NOMBRES[k]})", " ", t)
    return hay, t


def _formas(p):
    """La palabra sin su terminación, y cómo se dice en inglés."""
    return [_raiz(p), *next((v for k, v in _EN_INGLES.items() if p.startswith(k)), [])]


def _es(suya, buscada):
    """Con tres letras o más alcanza con que empiece igual; con menos, tiene que ser esa palabra."""
    return suya.startswith(buscada) if len(buscada) > 2 else suya == buscada


def _palabras(texto):
    return [p for p in dict.fromkeys(re.findall(r"[a-z0-9_ñ]+", normal(texto))) if len(p) > 1 and p not in _VACIAS]


def _raiz(p):
    """Sin la terminación: «ordenar», «ordena» y «ordenados» son lo mismo."""
    return p if len(p) < 6 or not p.isalpha() else p[:max(5, len(p) - 3)]


def buscar(texto, lenguajes=(), cuantas=3, solo_recetas=False):
    """Las fichas que mejor contestan, la mejor primero. [] si ninguna se parece lo suficiente."""
    nombrados, resto = _lenguajes(normal(texto))
    lenguajes = list(lenguajes or nombrados)
    dichas = _palabras(resto)[:12]
    if not dichas:
        return []
    formas = {p: _formas(p) for p in dichas}
    consulta = " OR ".join(f'"{x}"' + "*" * (len(x) > 2) for p in dichas for x in formas[p])
    donde, valores = "indice MATCH ?", [consulta]
    if lenguajes:
        donde += f" AND f.lenguaje IN ({','.join('?' * len(lenguajes))})"
        valores += lenguajes
    if solo_recetas:
        donde += f" AND f.clase IN ({','.join('?' * len(_ESPANOL))})"
        valores += _ESPANOL
    filas = _leer(f"SELECT f.*, bm25(indice, 9, 6, 1) AS peso FROM indice JOIN fichas f ON f.id = indice.rowid WHERE {donde} ORDER BY peso LIMIT 40", valores)
    for f in filas:
        partido = re.sub(r"(?<=[a-z])(?=[A-Z])|_", " ", f["nombre"])
        suyas, dentro = (re.findall(r"[a-z0-9_ñ]+", normal(x)) for x in (f"{f['nombre']} {partido} {f['titulo']}", f["texto"]))
        f["calza"] = sum(1 if any(_es(s, x) for s in suyas for x in formas[p]) else .5 * any(_es(s, x) for s in dentro for x in formas[p]) for p in dichas) / len(dichas)
        # Nombrar la función exacta manda; después, que esté en español y con un ejemplo.
        f["puntos"] = 3 * f["calza"] - f["peso"] / 20 + 2 * (normal(texto).strip("() ") in re.split(r"[,\s]+", normal(f["nombre"]))) + (f["clase"] == "receta") * .5 + (f["clase"] == "ejercicio") * .25 - f["nombre"].count(".") * .1
    filas = [f for f in filas if f["calza"] >= (.6 if len(dichas) < 4 else .5)]
    return sorted(filas, key=lambda f: -f["puntos"])[:cuantas]


def mostrar(f):
    """Una ficha como la lee el modelo."""
    partes = [f"[{f['lenguaje']}] {f['titulo']}" + (f" ({f['nombre']})" if f["nombre"] and f["nombre"] != f["titulo"] else "")]
    if f["texto"]:
        partes.append(f["texto"])
    if f["codigo"]:
        partes.append(f"```\n{f['codigo']}\n```")
    if f["salida"]:
        partes.append(f"Da: {f['salida']}")
    if f["clase"] == "receta" and not f["probada"]:
        partes.append("(Este ejemplo no se ejecutó al armar la biblioteca: compruébalo.)")
    return "\n".join(partes)


def cuantas():
    return {f["lenguaje"]: f["n"] for f in _leer("SELECT lenguaje, COUNT(*) AS n FROM fichas GROUP BY lenguaje ORDER BY 2 DESC")}
