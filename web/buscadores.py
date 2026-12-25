"""Buscar en internet, sin pasar por buscadores que no quieren programas.

Cada buscador es una función que devuelve Hallazgos. Los generales se prueban en orden hasta que uno contesta: primero
los que tengan clave del usuario, después los que ofrecen un uso gratuito sin clave. Los específicos usan la búsqueda
oficial de cada sitio. Al buscador viaja solo la consulta, nunca datos del usuario.
"""

import html
import json
import os
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import red
from ajustes import clave
from memoria import dato_sensible
from red import SinRed
from web.paginas import en_json, sitio

DONDE = ["general", "microsoft", "programacion", "github", "wikipedia", "videos"]
_OFICIAL = re.compile(r"(^|\.)(learn|support|docs|developer|devdocs|help|wiki|man)\.|(^|\.)(gob|gov|edu)(\.|$)|"
                      r"^(github\.com|python\.org|nodejs\.org|developer\.mozilla\.org|microsoft\.com|obsproject\.com|nvidia\.com)")

_FOROS = re.compile(r"(^|\.)(reddit|quora|stackoverflow|stackexchange|superuser|serverfault|askubuntu)\.com$|^(answers|techcommunity)\.|"
                    r"(^|[.-])(foros?|forums?|community|comunidad)([.-]|$)")


@dataclass
class Hallazgo:
    titulo: str
    url: str
    resumen: str = ""
    fecha: str = ""
    tipo: str = "página"   # página, foro, código, enciclopedia o video
    buscador: str = ""
    extracto: str = ""     # si el buscador ya trae un buen pedazo de la página

    @property
    def sitio(self):
        return sitio(self.url)

    def __post_init__(self):
        if self.tipo == "página":
            s = self.sitio
            self.tipo = "video" if s in ("youtube.com", "youtu.be") else "foro" if _FOROS.search(s) else self.tipo

    @property
    def oficial(self):
        return self.tipo not in ("foro", "video") and bool(_OFICIAL.search(self.sitio))


def _limpio(x, largo=400):
    return " ".join(html.unescape(re.sub(r"<[^>]+>|\*\*", "", x or "")).split())[:largo]


# ---------- Generales ----------

def _ollama(q, n, pedir):
    d = pedir("https://ollama.com/api/web_search", {"Authorization": f"Bearer {clave('OLLAMA_API_KEY')}"},
              {"query": q, "max_results": min(n, 10)})
    return [Hallazgo(_limpio(r.get("title")), r["url"], _limpio(r.get("content")), extracto=r.get("content") or "") for r in d.get("results", [])]


def _brave(q, n, pedir):
    d = pedir(f"https://api.search.brave.com/res/v1/web/search?{urllib.parse.urlencode({'q': q, 'count': n})}",
              {"X-Subscription-Token": clave("BRAVE_API_KEY")})
    return [Hallazgo(_limpio(r["title"]), r["url"], _limpio(r.get("description")), (r.get("page_age") or "")[:10])
            for r in d.get("web", {}).get("results", [])]


def _parallel(q, n, pedir):
    """Su servidor para asistentes, que es de uso libre sin clave: https://docs.parallel.ai/integrations/mcp"""
    r = pedir("https://mcp.parallel.ai/mcp", {"Accept": "application/json, text/event-stream"}, {
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "web_search", "arguments": {"objective": q, "search_queries": [q[:200]]}}})
    if "error" in r or r["result"].get("isError"):
        raise SinRed("el buscador no pudo con esa consulta", pasajero=True)
    d = r["result"].get("structuredContent") or json.loads(r["result"]["content"][0]["text"])
    return [Hallazgo(_limpio(x.get("title")) or sitio(x["url"]), x["url"], _limpio(" ".join(x.get("excerpts") or []), 600),
                     (x.get("publish_date") or "")[:10], extracto="\n".join(x.get("excerpts") or [])) for x in d.get("results", [])][:n]


def _firecrawl(q, n, pedir):
    """Uso gratuito sin clave, con un tope por día: https://docs.firecrawl.dev/rate-limits"""
    suya = clave("FIRECRAWL_API_KEY")
    d = pedir("https://api.firecrawl.dev/v2/search", {"Authorization": f"Bearer {suya}"} if suya else {}, {"query": q, "limit": n})
    return [Hallazgo(_limpio(r.get("title")) or sitio(r["url"]), r["url"], _limpio(r.get("description")))
            for r in (d.get("data") or {}).get("web") or []]


# nombre: (función, clave que necesita o "")
GENERALES = {"Ollama": (_ollama, "OLLAMA_API_KEY"), "Brave": (_brave, "BRAVE_API_KEY"),
             "Parallel": (_parallel, ""), "Firecrawl": (_firecrawl, "")}


# ---------- De un sitio ----------

def _microsoft(q, n, pedir):
    d = pedir(f"https://learn.microsoft.com/api/search?{urllib.parse.urlencode({'search': q, 'locale': 'es-es', '$top': n})}")
    return [Hallazgo(_limpio(r["title"]), r["url"], _limpio(r.get("description")), (r.get("lastUpdatedDate") or "")[:10])
            for r in d["results"]]


def _programacion(q, n, pedir):
    d = pedir("https://api.stackexchange.com/2.3/search/excerpts?" + urllib.parse.urlencode(
        {"order": "desc", "sort": "relevance", "q": q, "site": "stackoverflow", "pagesize": n}))
    salida = {}
    for r in d["items"]:
        salida.setdefault(r["question_id"], Hallazgo(
            _limpio(r["title"]), f"https://stackoverflow.com/questions/{r['question_id']}", _limpio(r.get("excerpt")),
            time.strftime("%Y-%m-%d", time.gmtime(r.get("last_activity_date", 0))), "foro"))
    return list(salida.values())


def _github(q, n, pedir):
    d = pedir("https://api.github.com/search/issues?" + urllib.parse.urlencode({"q": f"{q} in:title,body", "per_page": n}))
    repos = pedir("https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "per_page": 3}))
    return [Hallazgo(r["full_name"], r["html_url"], _limpio(r.get("description")), (r.get("pushed_at") or "")[:10], "código")
            for r in repos["items"]] + [
        Hallazgo(_limpio(r["title"]), r["html_url"], _limpio(r.get("body")), r["updated_at"][:10], "foro") for r in d["items"]]


def _wikipedia(q, n, pedir):
    d = pedir("https://es.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrlimit": min(n, 5),
        "prop": "extracts|info", "inprop": "url", "exintro": 1, "explaintext": 1, "exlimit": "max", "exchars": 1000}))
    paginas = sorted((d.get("query") or {}).get("pages", {}).values(), key=lambda p: p["index"])
    return [Hallazgo(p["title"], p["fullurl"], _limpio(p.get("extract"), 1000), p.get("touched", "")[:10], "enciclopedia")
            for p in paginas]


def _videos(q, n, pedir):
    _, crudo, _ = red.traer("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": q, "hl": "es"}),
                            {"Accept-Language": "es"}, espera=40)
    datos = en_json(crudo.decode("utf-8", "replace"), "ytInitialData")
    if not datos:
        raise SinRed("YouTube no devolvió la lista de videos", pasajero=True)
    return [Hallazgo(v["titulo"], v["url"], f"{v['canal']}, {v['dura']}, {v['cuando']}, {v['vistas']}. {v['resumen']}", tipo="video")
            for v in _lista_de_videos(datos)][:n]


def _lista_de_videos(x):
    """Los videos comunes, sin publicidad ni cortos, en el orden en que los muestra."""
    if isinstance(x, list):
        return [v for y in x for v in _lista_de_videos(y)]
    if not isinstance(x, dict):
        return []
    v = x.get("videoRenderer")
    if not v or "videoId" not in v:
        return [v for k, y in x.items() if k != "adSlotRenderer" for v in _lista_de_videos(y)]

    def dicho(campo):
        c = v.get(campo) or {}
        return c.get("simpleText") or "".join(r.get("text", "") for r in c.get("runs", []))
    resumen = "".join(r.get("text", "") for s in v.get("detailedMetadataSnippets", []) for r in s["snippetText"]["runs"])
    return [{"url": f"https://www.youtube.com/watch?v={v['videoId']}", "titulo": dicho("title"), "canal": dicho("ownerText"),
             "dura": dicho("lengthText"), "cuando": dicho("publishedTimeText"), "vistas": dicho("viewCountText"), "resumen": resumen}]


_DE_UN_SITIO = {"microsoft": _microsoft, "programacion": _programacion, "github": _github, "wikipedia": _wikipedia,
                "videos": _videos}


# ---------- Buscar ----------

class Buscador:
    def __init__(self, ajustes):
        self._ajustes = ajustes
        self._en_pausa = {}   # buscador: hasta cuándo no molestarlo
        self.privadas = lambda: []   # palabras que no salen de esta PC, como los nombres de los proyectos
        self._candado = threading.Lock()

    def disponibles(self):
        """Los generales que se pueden usar ahora, en orden de preferencia."""
        elegido, hoy = self._ajustes["buscador"], time.monotonic()
        return [n for n, (_, cual) in GENERALES.items()
                if (not cual or clave(cual)) and elegido in ("auto", n) and self._en_pausa.get(n, 0) < hoy]

    def buscar(self, consulta, donde="general", cuantos=8, trabajo=None):
        """Lista de Hallazgos. SinRed si ninguno contestó; vacía si contestaron y no hay nada."""
        consulta = self._sin_datos(consulta)
        motivo = dato_sensible(consulta)
        if motivo:
            raise ValueError(f"no busco eso en internet porque {motivo}")

        def pedir(url, cabeceras=None, cuerpo=None):
            return _json(url, cabeceras, cuerpo, trabajo)
        if donde != "general":
            return self._con_nombre(_DE_UN_SITIO[donde](consulta, cuantos, pedir), donde)
        fallas = []
        for nombre in self.disponibles():
            try:
                hallados = GENERALES[nombre][0](consulta, cuantos, pedir)
            except (SinRed, KeyError, ValueError, TypeError) as e:
                fallas.append(e)
                if getattr(e, "codigo", 0) in (401, 402, 403, 429):  # sin cupo: que descanse un rato
                    with self._candado:
                        self._en_pausa[nombre] = time.monotonic() + 1800
                continue
            if hallados:
                return self._con_nombre(hallados, nombre)
        if fallas:
            raise SinRed(f"ningún buscador contestó: {fallas[-1]}", pasajero=True)
        if not self.disponibles():
            raise SinRed("los buscadores gratuitos llegaron a su límite por ahora", pasajero=True)
        return []

    def _sin_datos(self, consulta):
        """Le saca rutas, correos y nombres propios de esta PC: no ayudan a encontrar nada y son del usuario."""
        consulta = re.sub(r"[A-Za-z]:\\[^\s\"']*|\\\\\S+|\S+@\S+\.\S+", " ", consulta)
        propias = [Path.home().name, os.environ.get("COMPUTERNAME", ""), self._ajustes["nombre"], *self.privadas()]
        for p in propias:
            if len(p) > 2:
                consulta = re.sub(rf"(?<!\w){re.escape(p)}(?!\w)", " ", consulta, flags=re.IGNORECASE)
        consulta = " ".join(consulta.split())[:300]
        if len(consulta) < 2:
            raise ValueError("esa búsqueda tenía solo datos personales")
        return consulta

    @staticmethod
    def _con_nombre(hallados, nombre):
        for h in hallados:
            h.buscador = nombre
        return hallados


def _json(url, cabeceras, cuerpo, trabajo):
    """Algunos contestan el JSON suelto y otros como un flujo de eventos."""
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    _, crudo, _ = red.traer(url, {"Content-Type": "application/json", **(cabeceras or {})}, datos, trabajo=trabajo)
    texto = crudo.decode("utf-8", "replace")
    if texto.lstrip().startswith(("event:", "data:")):
        texto = next(l[5:] for l in reversed(texto.splitlines()) if l.startswith("data:"))
    return json.loads(texto)


def juntar(listas, cuantos=10):
    """Une varias búsquedas: sube lo que aparece en más de una y lo oficial, y no repite mucho un mismo sitio."""
    puntos, por_url = {}, {}
    for lista in listas:
        for n, h in enumerate(lista):
            clave = re.sub(r"^https?://(www\.)?|[/#?]+$|#.*$", "", h.url)
            por_url.setdefault(clave, h)
            puntos[clave] = puntos.get(clave, 0) + 1 / (n + 4) + 0.12 * h.oficial * (clave not in puntos)
    salida, veces = [], {}
    for clave in sorted(puntos, key=puntos.get, reverse=True):
        h = por_url[clave]
        if veces.get(h.sitio, 0) < 2:
            veces[h.sitio] = veces.get(h.sitio, 0) + 1
            salida.append(h)
    return salida[:cuantos]
