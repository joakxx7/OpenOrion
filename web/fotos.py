"""Imágenes de internet que se pueden usar: Openverse y Wikimedia Commons, sin clave. Trae las miniaturas; la original queda en su página."""

import re
from dataclasses import dataclass
from html import unescape
from itertools import zip_longest
from urllib.parse import quote

import red
from memoria import normal

_CHICAS = {"image/jpeg", "image/png", "image/webp", "image/gif"}


@dataclass(frozen=True)
class Foto:
    titulo: str
    autor: str
    licencia: str
    pagina: str
    chica: str  # la dirección de la miniatura


def _limpio(x):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", str(x or ""))).split())[:120]


def _openverse(que, cuantas, trabajo):
    d = red.traer_json(f"https://api.openverse.org/v1/images/?q={quote(que)}&page_size={cuantas}&mature=false", trabajo=trabajo, espera=15)
    return [Foto(_limpio(x.get("title")) or que, _limpio(x.get("creator")), f"{x.get('license', '')} {x.get('license_version') or ''}".strip().upper(),
                 x["foreign_landing_url"], x.get("thumbnail") or x.get("url") or "") for x in d.get("results", []) if x.get("foreign_landing_url")]


def _commons(que, cuantas, trabajo):
    d = red.traer_json("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6&prop=imageinfo&iiprop=url%7Cextmetadata"
                       f"&iiurlwidth=320&gsrlimit={cuantas}&gsrsearch={quote('filetype:bitmap ' + que)}", trabajo=trabajo, espera=15)
    salida = []
    for p in sorted(((d.get("query") or {}).get("pages") or {}).values(), key=lambda p: p.get("index", 99)):
        i = (p.get("imageinfo") or [{}])[0]
        m = {k: v.get("value") for k, v in (i.get("extmetadata") or {}).items()}
        if i.get("thumburl") and i.get("descriptionurl"):
            titulo = re.sub(r"^File:|\.\w{3,4}$", "", _limpio(p.get("title"))).replace("_", " ")
            salida.append(Foto(titulo, _limpio(m.get("Artist")), _limpio(m.get("LicenseShortName")), i["descriptionurl"], i["thumburl"]))
    return salida


def buscar(que, cuantas=8, trabajo=None):
    """[Foto], alternando los dos sitios y sin repetidas."""
    tandas = red.a_la_vez([lambda f=f: f(que, cuantas, trabajo) for f in (_openverse, _commons)], trabajo, 25)
    if all(isinstance(x, Exception) for x in tandas):
        raise tandas[0]
    salida, vistas = [], set()
    for par in zip_longest(*(x for x in tandas if not isinstance(x, Exception))):
        for f in par:
            if f and normal(f.titulo) not in vistas:
                vistas.add(normal(f.titulo))
                salida.append(f)
    return salida[:cuantas]


def miniaturas(fotos, trabajo=None):
    """(foto, crudo, tipo) a medida que llegan. La que no se pudo traer se saltea."""
    for n, r in red.segun_llegan([lambda f=f: red.traer(f.chica, maximo=900_000, trabajo=trabajo, espera=15) for f in fotos], trabajo, 30):
        if not isinstance(r, Exception):
            tipo = str(r[0].get("Content-Type", "")).partition(";")[0].strip().lower()
            if tipo in _CHICAS:
                yield fotos[n], r[1], tipo
