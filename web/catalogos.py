"""Los catálogos de modelos que corren en una PC: la biblioteca de Ollama, Hugging Face y los que ya bajaron otros programas.

Acá solo se lee lo que publican, y se elige la versión que mejor le va a esta PC. De bajarlos y probarlos se ocupa modelos.py.
"""

import html
import json
import os
import re
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import red
from memoria import normal

OLLAMA, HF, AQUI_MISMO = "Ollama", "Hugging Face", "esta PC"
_OLLAMA, _HF, _REGISTRO = "https://ollama.com", "https://huggingface.co", "https://registry.ollama.ai/v2"
_SABE = {"vision": "ve imágenes", "tools": "usa herramientas", "thinking": "razona", "audio": "escucha", "embedding": "no conversa: sirve para buscar en textos"}
# Los que hicieron cada modelo, y los que mejor los convierten. Los demás también se pueden instalar, pero salen después.
_CONOCIDOS = set("ggml-org unsloth bartowski lmstudio-community qwen google microsoft mistralai ibm-granite huggingfacetb openai nvidia meta-llama "
                 "deepseek-ai zai-org liquidai allenai coherelabs moonshotai minimaxai bytedance-seed mradermacher".split())
# De la mejor relación entre lo que ocupa y lo bien que contesta, a la peor.
_VERSIONES = ("Q4_K_M", "Q4_K_XL", "Q4_K_L", "Q4_K_S", "IQ4_XS", "IQ4_NL", "Q4_0", "Q5_K_M", "Q5_K_S", "Q3_K_XL", "Q3_K_L", "Q3_K_M", "IQ3_M", "Q6_K", "Q8_0")
_CHICO = 2.5 * 2**30   # si entero ocupa menos que esto, no vale la pena achicarlo: en los chicos se nota
COMODO = 0.65          # qué parte de la placa puede ocupar uno que elija ORION


@dataclass(frozen=True)
class Modelo:
    """Uno que se puede instalar."""
    nombre: str             # «gemma4:12b», «unsloth/Qwen3-8B:Q4_K_M», o el del archivo si ya está en la PC
    sitio: str
    url: str = ""
    bytes: int = 0          # 0 si el catálogo no lo dice
    descargas: int = 0
    sabe: tuple = ()        # lo que dice el catálogo; lo que sabe de verdad se ve al probarlo
    detalle: str = ""
    licencia: str = ""
    fecha: str = ""
    medidas: tuple = ()     # las otras que hay del mismo
    archivos: tuple = ()    # (nombre, dirección, sha256, bytes) de cada parte, si no lo baja Ollama
    mirar: tuple = ()       # y del que le hace falta para ver imágenes

    @property
    def que_sabe(self):
        return ", ".join(v for c, v in _SABE.items() if c in self.sabe)


class NoEsta(ValueError):
    """No hay ningún modelo así. parecidos: los que se llaman parecido."""

    def __init__(self, texto, parecidos=()):
        super().__init__(texto)
        self.parecidos = parecidos


# ---------- Si entra en esta PC ----------

def como_entra(bytes, ficha):
    """placa: entero en la placa. repartido: entre la placa y la memoria. apenas: ni así, hay que leerlo del disco. '' si no se sabe cuánto ocupa."""
    placa = max(0, ficha["vram"] - 2.5) if ficha["vram"] >= 4 else 0  # un giga queda para los demás programas, y lo que va leyendo también ocupa
    gigas = bytes / 2**30
    return "" if not bytes else "placa" if gigas <= placa else "repartido" if gigas <= placa + max(0, ficha["ram"] - 8) * 0.8 else "apenas"


def _comodo(ficha):
    """Lo más grande que ORION elige por su cuenta, en bytes."""
    return (ficha["vram"] * COMODO if ficha["vram"] >= 4 else min(4, ficha["ram"] / 5)) * 2**30


def _la_que_va(medidas, ficha):
    """De {versión: bytes}, la más grande que entre cómoda. Si ninguna, la más chica."""
    entran = [m for m in medidas if medidas[m] <= _comodo(ficha)]
    return max(entran, key=medidas.get) if entran else min(medidas, key=medidas.get)


# ---------- Ollama ----------

def _leer(url, trabajo, **mas):
    return red.traer(url, trabajo=trabajo, **mas)[1].decode("utf-8", "replace")


def _datos(url, trabajo):
    return json.loads(_leer(url, trabajo))


def _plano(parte):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", parte)).split())


def _de_ollama(pagina):
    """Los de una página de resultados. Los que solo corren en la nube quedan afuera."""
    salida = []
    for parte in re.split(r"<li\b", pagina)[1:]:
        lugar = re.search(r'href="/(?:library/)?([\w.-]+(?:/[\w.-]+)?)"[^>]*class="group', parte)
        if not lugar:
            continue
        marcas = [html.unescape(x).strip() for x in re.findall(r"<span[^>]*>([^<]+)</span>", parte)]
        medidas = tuple(x for x in marcas if re.fullmatch(r"[a-z]?[\d.x]+[bm]", x))
        if "cloud" in marcas and not medidas:
            continue
        bajadas, fecha = re.search(r'title="([\d,]+) downloads?"', parte), re.search(r'title="Updated ([A-Z]\w+ \d+, \d{4})"', parte)
        detalle = re.search(r"(?s)<p[^>]*>(.*?)</p>", parte)
        salida.append(Modelo(lugar[1], OLLAMA, _pagina(lugar[1]), descargas=int(bajadas[1].replace(",", "")) if bajadas else 0,
                             sabe=tuple(x for x in _SABE if x in marcas), detalle=_plano(detalle[1])[:300] if detalle else "",
                             fecha=_fecha(fecha[1]) if fecha else "", medidas=medidas))
    return salida


def _fecha(dicha):
    for forma in ("%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(dicha, forma).date().isoformat()
        except ValueError:
            pass
    return ""


def _pagina(modelo):
    return f"{_OLLAMA}/{modelo}" if "/" in modelo else f"{_OLLAMA}/library/{modelo}"


def _etiquetas(modelo, trabajo=None):
    """{etiqueta: bytes} de las que corren en Windows: ni las de Mac ni las de la nube."""
    pagina, salida = _leer(_pagina(modelo) + "/tags", trabajo), {}
    for etiqueta, resto in re.findall(rf'(?s)href="/(?:library/)?{re.escape(modelo)}:([\w.-]+)" class="md:hidden(.*?)</a>', pagina):
        ocupa = re.search(r"([\d.]+)\s?(MB|GB|TB)\b", _plano(resto))
        if ocupa and not re.search(r"\bMLX\b", resto):  # si dice dos tamaños, el segundo es el de Mac
            salida[etiqueta] = round(float(ocupa[1]) * {"MB": 2**20, "GB": 2**30, "TB": 2**40}[ocupa[2]])
    return salida


def _exacto(modelo, etiqueta, trabajo=None):
    """Cuánto ocupa, según el registro de donde se baja."""
    lugar = modelo if "/" in modelo else f"library/{modelo}"
    return sum(c["size"] for c in _datos(f"{_REGISTRO}/{lugar}/manifests/{etiqueta}", trabajo)["layers"])


def _elegido_de_ollama(m, ficha, etiqueta="", trabajo=None):
    """El mismo, con la medida que mejor le va a esta PC o con la que se pidió."""
    hay = _etiquetas(m.nombre, trabajo)
    if not hay:
        raise NoEsta(f"{m.nombre} de Ollama solo corre en la nube o en una Mac")
    if etiqueta and etiqueta not in hay:
        raise NoEsta(f"{m.nombre} no tiene ninguna versión «{etiqueta}». Tiene: {', '.join(list(hay)[:14])}")
    simples = {e: b for e, b in hay.items() if re.fullmatch(r"[a-z]?[\d.x]+[bm]|mini|small|medium|large", e)}
    etiqueta = etiqueta or _la_que_va(simples or hay, ficha)
    return replace(m, nombre=f"{m.nombre}:{etiqueta}", bytes=hay[etiqueta], medidas=tuple(e for e in simples or hay if e != etiqueta)[:12])


# ---------- Hugging Face ----------

def _de_hf(datos):
    salida = []
    for x in datos:
        etiquetas = x.get("tags", [])
        salida.append(Modelo(x["id"], HF, f"{_HF}/{x['id']}", descargas=x.get("downloads", 0), fecha=x.get("createdAt", "")[:10],
                             sabe=("vision",) if x.get("pipeline_tag") == "image-text-to-text" else (),
                             licencia=next((t[8:] for t in etiquetas if t.startswith("license:")), "")))
    return sorted(salida, key=lambda m: (m.nombre.split("/")[0].lower() not in _CONOCIDOS, -m.descargas))


def _version(ruta):
    """«Q4_K_M», de como se llama el archivo."""
    m = re.search(r"(?i)(?:^|[-._/])(?:UD-)?((?:I?Q|TQ)\d\w*?|BF16|F16|F32|MXFP4\w*?)(?:-\d{5}-of-\d{5})?\.gguf$", ruta)
    return m[1].upper() if m else re.sub(r"-\d{5}-of-\d{5}$", "", Path(ruta).stem)


# Lo que acompaña a un modelo y no sirve solo: el que lo apura adivinando lo que sigue, los que le cambian el carácter y las medidas para achicarlo.
_AUXILIAR = re.compile(r"(?i)^(?:imatrix|mtp|draft|dflash|dspark|eagle|medusa|lora|ngram|vocab)\d*[-_.]|[-_.](?:lora|draft|mtp|imatrix|ngram|dflash|dspark|eagle)\d*(?=[-_.])")


def _detalle(version):
    """Con cuántos bits guarda cada número: 4 en «Q4_K_M», 16 en «BF16». 0 si no lo dice."""
    m = re.search(r"\d+", version) if re.match(r"(?i)I?Q\d|TQ\d|B?F\d|MXFP\d", version) else None
    return int(m[0]) if m else 0


def _versiones(repo, trabajo=None):
    """({versión: [(nombre, dirección, sha256, bytes) de cada parte]}, el archivo para ver imágenes)."""
    grupos, mirar = {}, []
    for x in _datos(f"{_HF}/api/models/{quote(repo)}/tree/main?recursive=1", trabajo):
        ruta = x["path"]
        if not ruta.lower().endswith(".gguf") or not x.get("lfs"):
            continue
        archivo = Path(ruta).name, f"{_HF}/{repo}/resolve/main/{quote(ruta)}", x["lfs"]["oid"], x["size"]
        if archivo[0].lower().startswith("mmproj"):
            mirar.append(archivo)
        elif not _AUXILIAR.search(archivo[0]) and not re.match(r"(?i)(?:ngram|draft|mtp|lora)s?/", ruta):
            tronco = re.sub(r"-\d{5}-of-\d{5}(?=\.gguf$)", "", ruta)
            grupos.setdefault(_version(ruta), {}).setdefault(tronco, []).append(archivo)
    # Si hay varios de la misma versión, el de nombre más corto es el modelo sin agregados.
    versiones = {v: sorted(troncos[min(troncos, key=len)]) for v, troncos in grupos.items()}
    ocupan = {v: sum(a[3] for a in partes) for v, partes in versiones.items()}
    # Uno con más detalle no puede pesar mucho menos que otro con menos: si pasa, no es el modelo, sino una pieza que lo acompaña.
    versiones = {v: partes for v, partes in versiones.items() if not any(_detalle(o) and _detalle(o) <= _detalle(v) and ocupan[v] < ocupan[o] * 0.4 for o in ocupan)}
    return versiones, min(mirar, key=lambda a: (_version(a[0]) not in ("F16", "Q8_0"), a[3]), default=())


def _esta_entero(partes):
    """Si están todas las partes: «-00001-of-00002» y también la 2."""
    son = re.search(r"-\d{5}-of-(\d{5})\.gguf$", partes[0][0])
    return not son or len(partes) == int(son[1])


def _elegido_de_hf(m, ficha, version="", trabajo=None):
    versiones, mirar = _versiones(m.nombre, trabajo)
    enteras = {v: p for v, p in versiones.items() if _esta_entero(p)}
    if versiones and not enteras:
        raise NoEsta(f"a {m.nombre} le faltan partes en {_HF}/{m.nombre}: así no se puede abrir. Busca el mismo modelo publicado por otro")
    versiones = enteras
    if not versiones:
        return _elegido_de_hf(_convertido(m, trabajo), ficha, version, trabajo)
    ocupan = {v: sum(a[3] for a in partes) for v, partes in versiones.items()}
    if version:
        cual = next((v for v in versiones if v.lower() == version.lower().removesuffix(".gguf") or versiones[v][0][0].lower() == version.lower()), None)
        if not cual:
            raise NoEsta(f"{m.nombre} no tiene ninguna versión «{version}». Tiene: {', '.join(sorted(versiones, key=ocupan.get)[:20])}")
    elif ocupan.get("Q8_0", _CHICO) < _CHICO:
        cual = "Q8_0"
    else:
        orden = sorted(versiones, key=lambda v: (_VERSIONES.index(v) if v in _VERSIONES else 99, ocupan[v]))
        entra = {v: como_entra(ocupan[v] + (mirar[3] if mirar else 0), ficha) for v in orden}
        cual = next((v for lugar in ("placa", "repartido") for v in orden if v in _VERSIONES and entra[v] == lugar), None) or max(
            (v for v in orden if entra[v] in ("placa", "repartido")), key=ocupan.get, default=orden[0])  # si no, el más completo que esta PC pueda abrir
    return replace(m, nombre=f"{re.sub(r'(?i)[-_.]gguf$', '', m.nombre)}:{cual}", bytes=ocupan[cual] + (mirar[3] if mirar else 0), archivos=tuple(versiones[cual]), mirar=mirar,
                   sabe=("vision",) if mirar else (), medidas=tuple(v for v in sorted(versiones, key=ocupan.get) if v != cual)[:16])


def _convertido(m, trabajo=None):
    """El que hizo ese modelo no lo publicó listo para una PC: casi siempre lo convirtió otro."""
    filtro = quote(f"base_model:quantized:{m.nombre}", safe="")
    hay = _de_hf(_datos(f"{_HF}/api/models?filter=gguf&filter={filtro}&sort=downloads&direction=-1&limit=10", trabajo))
    if not hay:
        raise NoEsta(f"nadie publicó todavía una versión de {m.nombre} que se pueda abrir en una PC (en formato GGUF)")
    return hay[0]


# ---------- Los que ya están en el disco ----------

def en_el_disco():
    """Los archivos que bajaron LM Studio, Jan, GPT4All, llama.cpp o las herramientas de Hugging Face: se usan sin copiarlos."""
    casa, local, roaming = Path.home(), Path(os.environ.get("LOCALAPPDATA", "")), Path(os.environ.get("APPDATA", ""))
    lugares = [casa / ".lmstudio/models", casa / ".cache/lm-studio/models", casa / ".cache/huggingface/hub", casa / "jan/models", roaming / "Jan/data/llamacpp/models",
               local / "nomic.ai/GPT4All", local / "llama.cpp"]
    vistos = {}
    for lugar in lugares:
        for p in sorted(lugar.rglob("*.gguf")) if lugar.is_dir() else ():
            if not re.match(r"(?i)mmproj|imatrix", p.name) and not re.search(r"-000(?!01)\d\d-of-", p.name):
                vistos.setdefault(p.name, p)
    return [del_disco(p) for p in vistos.values()]


def del_disco(archivo):
    archivo = Path(archivo)
    if archivo.suffix.lower() != ".gguf" or not archivo.is_file():
        raise NoEsta("ese archivo no es un modelo GGUF, que son los que puedo abrir")
    with open(archivo, "rb") as f:
        if f.read(4) != b"GGUF":
            raise NoEsta(f"{archivo.name} se llama como un modelo, pero por dentro no lo es")
    partes = sorted(archivo.parent.glob(re.sub(r"-\d{5}-of-(\d{5})\.gguf$", r"-*-of-\1.gguf", archivo.name))) if re.search(r"-\d{5}-of-\d{5}\.gguf$", archivo.name) else [archivo]
    mirar = next(iter(sorted(archivo.parent.glob("mmproj*.gguf"))), None)
    return Modelo(re.sub(r"-\d{5}-of-\d{5}$", "", archivo.stem), AQUI_MISMO, bytes=sum(p.stat().st_size for p in partes), sabe=("vision",) if mirar else (),
                  archivos=tuple((p.name, str(p), "", p.stat().st_size) for p in partes), mirar=(mirar.name, str(mirar), "", mirar.stat().st_size) if mirar else ())


# ---------- Buscar y elegir ----------

def buscar(que, ficha, trabajo=None, cuantos=5):
    """Los que mejor le van a esta PC, de cada catálogo. Cada uno ya con la versión que conviene. Devuelve (modelos, qué sitio no contestó)."""
    fallan, encontrados = [], [m for m in en_el_disco() if all(p in normal(m.nombre) for p in normal(que).split())][:cuantos]

    def de(sitio, traer):
        try:
            return traer()
        except (OSError, ValueError, KeyError):
            fallan.append(sitio)
            return []

    listas = red.a_la_vez([
        lambda: de(OLLAMA, lambda: _de_ollama(_leer(f"{_OLLAMA}/search?q={quote(que)}", trabajo))),
        lambda: de(HF, lambda: _de_hf(_datos(f"{_HF}/api/models?search={quote(que)}&filter=gguf&sort=downloads&direction=-1&limit=20", trabajo)))], trabajo, 30)
    return encontrados + _con_sus_medidas([m for l in listas if isinstance(l, list) for m in l[:cuantos]], ficha, trabajo), fallan


def con_su_medida(m, ficha, trabajo=None):
    """El mismo, con la versión que mejor le va a esta PC. None si no hay ninguna, o si el sitio no llegó a contestar."""
    try:
        return (_elegido_de_ollama if m.sitio == OLLAMA else _elegido_de_hf)(m, ficha, trabajo=trabajo)
    except (NoEsta, OSError, ValueError, KeyError):
        return None


def _con_sus_medidas(modelos, ficha, trabajo):
    listos = red.a_la_vez([lambda m=m: con_su_medida(m, ficha, trabajo) for m in modelos], trabajo, 30) if modelos else []
    return [m for m in listos if isinstance(m, Modelo)]


def sugeridos(ficha, orden, trabajo=None, cuantos=8):
    """De los destacados, los que entran enteros en esta PC. orden: función que dice cuánto vale cada uno."""
    hay = _con_sus_medidas(sorted(destacados(trabajo), key=orden, reverse=True)[:cuantos + 4], ficha, trabajo)
    return [m for m in hay if como_entra(m.bytes, ficha) == "placa" or m.bytes <= _comodo(ficha)][:cuantos]


def destacados(trabajo=None):
    """Los de Ollama que usan herramientas: los más bajados y los últimos que salieron."""
    paginas = red.a_la_vez([lambda o=o: _leer(f"{_OLLAMA}/search?c=tools{o}", trabajo) for o in ("", "&o=newest")], trabajo, 40)
    return list({m.nombre: m for p in paginas if isinstance(p, str) for m in _de_ollama(p)}.values())


def resolver(texto, ficha, trabajo=None):
    """Cuál es exactamente: «gemma4», «gemma4:12b», un enlace de cualquiera de los dos sitios, «usuario/modelo:versión», o un .gguf de esta PC."""
    dicho = texto.strip().strip("«»\"'")
    dicho = re.sub(r"(?i)^(?:ollama\s+(?:run|pull)\s+)", "", dicho)
    if re.match(r"(?i)[a-z]:[\\/]", dicho):
        return del_disco(dicho)
    url = urlsplit(dicho if "://" in dicho else "https://" + dicho)
    sitio, partes = (url.hostname or "").removeprefix("www."), [unquote(p) for p in url.path.strip("/").split("/") if p]
    if sitio in ("huggingface.co", "hf.co") and len(partes) >= 2:
        archivo = partes[-1] if partes[-1].lower().endswith(".gguf") else ""
        repo, _, version = "/".join(partes[:2]).partition(":")
        return _de_ese_repo(repo, _version(archivo) if archivo else version, ficha, trabajo)
    if sitio == "ollama.com" and partes:
        partes = partes[1:] if partes[0] in ("library", "search") else partes[:2]
        nombre, _, etiqueta = "/".join(p for p in partes if p != "tags").partition(":")
        return _de_esa_biblioteca(nombre, etiqueta, ficha, trabajo)
    nombre, _, etiqueta = dicho.replace(" ", "-").partition(":")
    es_nombre = re.fullmatch(r"[\w.-]+(?:/[\w.-]+)?", nombre, re.ASCII)
    caminos = [] if not es_nombre else [(_de_esa_biblioteca, nombre)]
    if caminos and "/" in nombre:  # así los muestra ORION: en el sitio terminan en «-GGUF»
        caminos = [(_de_ese_repo, f"{nombre}-GGUF"), (_de_ese_repo, nombre), *caminos]
    for camino, cual in caminos:
        try:
            return camino(cual, etiqueta, ficha, trabajo)
        except red.SinRed as e:
            if e.codigo not in (401, 403, 404):
                raise
    hay, _ = buscar(dicho.replace(":", " "), ficha, trabajo)
    igual = next((m for m in hay if normal(nombre) == normal(re.split(r"[:/]", m.nombre.rpartition("/")[2])[0])), None)
    if igual and not etiqueta:
        return igual
    raise NoEsta(f"no encontré ningún modelo que se llame «{dicho}»" + (f". Parecidos: {', '.join(m.nombre for m in hay[:6])}" if hay else ""), hay)


_NO_CONVERSAN = {"text-to-speech": "hablar", "automatic-speech-recognition": "pasar voz a texto", "text-to-image": "hacer imágenes", "image-to-image": "cambiar imágenes", "text-to-video": "hacer videos",
                 "image-to-video": "hacer videos", "text-to-audio": "hacer sonidos", "feature-extraction": "buscar en textos", "sentence-similarity": "buscar en textos", "text-ranking": "ordenar resultados"}


def _de_ese_repo(repo, version, ficha, trabajo):
    datos = _datos(f"{_HF}/api/models/{quote(repo)}", trabajo)
    if datos.get("pipeline_tag") in _NO_CONVERSAN:
        raise NoEsta(f"{repo} no es un modelo para conversar: sirve para {_NO_CONVERSAN[datos['pipeline_tag']]}")
    if datos.get("gated"):
        raise NoEsta(f"para bajar {repo} hay que aceptar sus condiciones en {_HF}/{repo} con una cuenta. Busca otra versión del mismo: casi siempre hay una libre")
    return _elegido_de_hf(_de_hf([datos])[0], ficha, version, trabajo)


def _de_esa_biblioteca(nombre, etiqueta, ficha, trabajo):
    m = _elegido_de_ollama(Modelo(nombre, OLLAMA, _pagina(nombre)), ficha, etiqueta if etiqueta != "latest" else "", trabajo)
    try:
        return replace(m, bytes=_exacto(nombre, m.nombre.partition(":")[2], trabajo))
    except (OSError, ValueError, KeyError):
        return m
