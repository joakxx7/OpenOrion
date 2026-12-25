"""Ver un video de YouTube: sus datos, la transcripción que ofrece la página y algunos cuadros.

Siempre dice qué se pudo ver de verdad: la transcripción completa, solo unos cuadros o nada más que el título.
"""

import base64
import re
import time
from dataclasses import dataclass, field

import red
from red import SinRed
from web.navegador import PESADO
from web.paginas import en_json

_TRABADA = 12  # segundos sin recibir nada para dar por trabada una página
_ID = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/))([\w-]{11})")
_PARTES = "[...document.querySelectorAll('ytd-transcript-segment-renderer, transcript-segment-view-model')]"
_LISTO = ("(() => { const v = document.querySelector('video'); return v && !v.seeking && v.readyState >= 2 && v.videoWidth > 0 && "
          "!document.querySelector('.ad-showing')%s })()")
# La imagen se copia del reproductor, tal como la dibuja.
_COPIAR = ("(() => { const v = document.querySelector('video'), c = document.createElement('canvas'); c.width = v.videoWidth; "
           "c.height = v.videoHeight; c.getContext('2d').drawImage(v, 0, 0); return c.toDataURL('image/jpeg', 0.85) })()")


@dataclass
class Video:
    url: str
    titulo: str
    canal: str = ""
    fecha: str = ""
    segundos: int = 0
    descripcion: str = ""
    capitulos: list = field(default_factory=list)      # [(segundo, título)]
    transcripcion: list = field(default_factory=list)  # [(segundo, texto)]
    cuadros: list = field(default_factory=list)        # [(segundos que muestra, imagen)]
    calidad: str = ""                                  # de los cuadros: del video o miniaturas
    muestrario: str = ""                               # de dónde salen las miniaturas

    @property
    def visto(self):
        """Lo que realmente se pudo ver."""
        partes = []
        if self.transcripcion:
            partes.append("transcripción completa")
        if self.cuadros:
            partes.append(f"{sum(len(s) for s, _ in self.cuadros)} cuadros {self.calidad}")
        return " y ".join(partes) or "solo título y descripción"

    def en_texto(self):
        return "\n".join(f"[{reloj(s)}] {t}" for s, t in self.transcripcion)


def es_video(url):
    return bool(_ID.search(url))


def reloj(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def segundos(texto):
    n = 0
    for x in texto.split(":"):
        n = n * 60 + int(x)
    return n


def _ficha(crudo, url):
    """Lo que la página cuenta del video, sin reproducirlo."""
    datos = en_json(crudo, "ytInitialPlayerResponse") or {}
    d, m = datos.get("videoDetails") or {}, (datos.get("microformat") or {}).get("playerMicroformatRenderer") or {}
    estado = datos.get("playabilityStatus") or {}
    if not d:
        raise SinRed(f"YouTube no muestra ese video: {estado.get('reason') or 'no existe o es privado'}")
    descripcion = d.get("shortDescription", "")
    capitulos = [(segundos(h), t.strip(" -–—:|")) for h, t in re.findall(r"(?m)^\W{0,3}((?:\d+:)?\d{1,2}:\d{2})\s*(.+)$", descripcion)]
    return Video(url, d.get("title", ""), d.get("author", ""), (m.get("publishDate") or "")[:10], int(d.get("lengthSeconds") or 0),
                 descripcion, capitulos,
                 muestrario=(datos.get("storyboards") or {}).get("playerStoryboardSpecRenderer", {}).get("spec", ""))


def ver(url, navegador, trabajo=None, limite=100):
    """Sus datos y lo que se dice. Las imágenes se suman aparte, con mirar()."""
    m = _ID.search(url)
    if not m:
        raise ValueError("esa dirección no es de un video de YouTube")
    url = f"https://www.youtube.com/watch?v={m[1]}"
    _, crudo, _ = red.traer(url + "&hl=es", {"Accept-Language": "es"}, espera=45, trabajo=trabajo)
    v = _ficha(crudo.decode("utf-8", "replace"), url)
    try:  # para leer lo que se dice no hace falta bajar el video
        with navegador.pagina(url, trabajo, sin=[*PESADO, "*googlevideo.com/*"]) as p:
            _leer_transcripcion(v, p, time.monotonic() + limite)
    except SinRed:
        pass  # queda lo que se haya podido leer, y «visto» lo dice
    return v


def mirar(v, navegador, trabajo=None, momentos=(), limite=45):
    """Suma imágenes: los momentos pedidos, en grande; si no se piden, miniaturas de todo el video."""
    try:
        if momentos or not v.muestrario:
            with navegador.pagina(v.url, trabajo) as p:
                _sacar_cuadros(v, p, momentos or _momentos(v, 6), time.monotonic() + limite)
        if not v.cuadros and v.muestrario:
            with navegador.pagina("https://www.youtube.com/robots.txt", trabajo) as p:  # una página liviana del mismo sitio
                _miniaturas(v, p, list(momentos) or _momentos(v, 9))
    except SinRed:
        pass
    return v


def _cargar(p, codigo, fin):
    """Espera a que la página muestre eso. Si con mala conexión se traba a mitad de camino, la carga de nuevo en vez de rendirse."""
    for _ in range(3):
        while time.monotonic() < fin and p.quieta() < _TRABADA:
            if p.hasta(codigo, min(2, max(0.3, fin - time.monotonic()))):
                return True
        if time.monotonic() >= fin:
            break
        p.recargar()
    return False


def _leer_transcripcion(v, p, fin):
    """La que muestra la página con el botón «Mostrar transcripción». Si el video no la tiene, no hay."""
    if not _cargar(p, "document.querySelector('ytd-watch-metadata h1')?.innerText || document.querySelector("
                      "'ytd-video-description-transcript-section-renderer')", fin):
        return
    p.js("document.querySelector('#description #expand, tp-yt-paper-button#expand')?.click()")
    if not p.hasta("(() => { const b = document.querySelector('ytd-video-description-transcript-section-renderer button'); "
                   "b?.click(); return Boolean(b) })()", 10):
        return
    if not p.hasta(f"{_PARTES}.length", max(5, min(30, fin - time.monotonic()))):
        return
    p.dormir(0.5)
    for x in p.js(f"{_PARTES}.map(x => x.innerText)") or []:
        m = re.match(r"\s*((?:\d+:)?\d{1,2}:\d{2})\s*\n(.*)", x, re.DOTALL)
        if m:  # la página repite la hora en palabras para los lectores de pantalla
            texto = re.sub(r"^(\d+ (horas?|minutos?|segundos?|hours?|minutes?|seconds?)[ ,y]*(and )?)+\n?", "", " ".join(m[2].split("\n")).strip())
            v.transcripcion.append((segundos(m[1]), " ".join(texto.split())))


def _momentos(v, cuantos):
    """Cuándo mirar: al empezar cada capítulo o, si no tiene, repartidos."""
    if not cuantos or not v.segundos:
        return []
    if len(v.capitulos) >= cuantos:
        salto = len(v.capitulos) / cuantos
        return [min(v.capitulos[int(i * salto)][0] + 6, v.segundos - 2) for i in range(cuantos)]
    return [int(v.segundos * (i + 0.5) / cuantos) for i in range(cuantos)]


def _sacar_cuadros(v, p, momentos, fin):
    p.hasta("document.querySelector('video')", fin - time.monotonic())
    p.js("(() => { const v = document.querySelector('video'); if (v) { v.muted = true; v.play().catch(() => 0) } "
         "document.querySelector('#movie_player')?.setPlaybackQualityRange?.('hd720', 'hd720') })()")
    nitidos = []
    for s in momentos:  # si hay publicidad, espera a que termine: no se saltea
        if not p.hasta(_LISTO % "", fin - time.monotonic()):
            break
        p.js(f"document.querySelector('video').currentTime = {s}")
        if p.hasta(_LISTO % f" && Math.abs(v.currentTime - {s}) < 15", min(12, fin - time.monotonic())):
            nitidos.append(([s], base64.b64decode(p.js(_COPIAR).partition(",")[2])))
    if nitidos:
        v.cuadros, v.calidad = nitidos, "del video"


def _miniaturas(v, p, momentos):
    """Las imágenes chicas que YouTube muestra al pasar por la barra de tiempo, agrandadas y con su minuto."""
    base, *niveles = v.muestrario.split("|")
    n = len(niveles) - 1
    ancho, alto, total, columnas, filas, cada, nombre, firma = niveles[n].split("#")[:8]
    ancho, alto, total, columnas, filas, cada = map(int, (ancho, alto, total, columnas, filas, cada))
    paso = cada / 1000 or v.segundos / max(total, 1)
    celdas = []
    for s in momentos[:9]:
        i = min(int(s / paso), total - 1)
        hoja, lugar = divmod(i, columnas * filas)
        direccion = (base.replace("$L", str(n)).replace("$N", nombre.replace("$M", str(hoja)))
                     + ("&" if "?" in base else "?") + "sigh=" + firma)
        celdas.append((s, direccion, lugar % columnas * ancho, lugar // columnas * alto))
    escala = 400 / ancho
    dibujo = "".join(
        f"<div style='width:400px;height:{alto * escala:.0f}px;position:relative;overflow:hidden'><img src='{u}' style='position:absolute;"
        f"left:{-x * escala:.0f}px;top:{-y * escala:.0f}px;width:{ancho * columnas * escala:.0f}px'><b style='position:absolute;left:6px;"
        f"top:4px;font:700 22px sans-serif;color:#fff;background:#000;padding:2px 8px'>{reloj(s)}</b></div>" for s, u, x, y in celdas)
    p.hasta("document.readyState === 'complete' && location.pathname === '/robots.txt'", 10)
    p.js(f"document.documentElement.innerHTML = {('<body style=margin:0;display:grid;gap:6px;grid-template-columns:repeat(3,400px)>' + dibujo)!r}")
    if p.hasta("document.images.length && [...document.images].every(i => i.complete && i.naturalWidth)", 15):
        v.cuadros.append(([s for s, *_ in celdas], p.foto((0, 0, 1212, -(-len(celdas) // 3) * (alto * escala + 6)))))
        v.calidad = "en miniatura"
