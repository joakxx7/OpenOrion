"""Probar una página o un juego recién escrito: se abre en el navegador oculto, se aprietan sus botones y se juntan sus errores.

Corre código que nadie revisó, así que va encerrado: solo ve su carpeta, no sale a internet, no abre otras ventanas ni descarga nada.
"""

import base64
import re
from dataclasses import dataclass, field
from urllib.parse import quote, unquote, urlsplit

from red import SinRed
from windows import carpetas

SITIO = "http://pagina.orion"
_MAXIMO = 50 * 2**20
_TIPOS = {".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
          ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".ico": "image/x-icon",
          ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".mp4": "video/mp4", ".webm": "video/webm", ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf",
          ".wasm": "application/wasm", ".txt": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8", ".xml": "text/xml"}
# Lo que no sea de su carpeta no carga, y no puede abrir ventanas.
_ENCERRADA = ("default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; frame-src 'self' data: blob:; form-action 'none'; "
              "sandbox allow-scripts allow-same-origin allow-forms allow-modals allow-pointer-lock")
_ANTES = """addEventListener("securitypolicyviolation", e => (window.__fuera ??= []).push(e.blockedURI));
{ const p = CanvasRenderingContext2D.prototype, f = p.fillText; p.fillText = function (t, ...r) { (window.__escrito ??= new Set()).add(String(t)); return f.call(this, t, ...r); }; }"""
_APRIETA = """(() => {
  const n = %d, b = [...document.querySelectorAll("button, [role=button], input[type=button], input[type=submit], .btn")].filter(x => x.checkVisibility?.() && !x.disabled)[n];
  if (!b) return "";
  const como = (b.innerText || b.value || b.id || "").trim().slice(0, 40) || "sin texto";
  b.click();
  return como;
})()"""
_VACIA = """!document.body || !document.body.innerText.trim() && ![...document.querySelectorAll("canvas, img, svg, video, input, button, iframe")].some(x => x.getBoundingClientRect().width > 0)"""
_TECLAS = (("Enter", 13), (" ", 32), ("ArrowRight", 39), ("ArrowDown", 40), ("ArrowLeft", 37), ("ArrowUp", 38))
_EMPIEZA = re.compile(r"\b(?:jugar|empezar|comenzar|iniciar|play|start)\b|[▶►]", re.IGNORECASE)
_PERDIO = r"""/perdiste|has perdido|game over|fin del juego|juego terminado/i.test((document.body?.innerText || "") + " " + [...(window.__escrito || [])].join(" "))"""
_BOTONES = 4
_ESPERA = 10  # segundos sin contestar, antes de darla por colgada


@dataclass
class Prueba:
    errores: list = field(default_factory=list)
    faltan: list = field(default_factory=list)    # archivos de su carpeta que pide y no están
    fuera: list = field(default_factory=list)     # sitios de internet de los que carga algo
    botones: list = field(default_factory=list)   # los que se apretaron
    vacia: bool = False
    colgada: bool = False
    fugaz: bool = False                          # el juego termina apenas empieza, sin que nadie toque nada
    con_modulos: bool = False                     # con doble clic, el navegador no le deja cargar su propio código

    @property
    def bien(self):
        return not (self.errores or self.faltan or self.vacia or self.colgada or self.fugaz or self.con_modulos)


def _donde(d):
    """«línea 12 de juego.js», o nada si no se sabe."""
    url, linea = d.get("url") or "", d.get("lineNumber")
    if not url.startswith(SITIO) or linea is None:
        marcos = (d.get("stackTrace") or {}).get("callFrames") or []
        marco = next((m for m in marcos if m["url"].startswith(SITIO)), None)
        if not marco:
            return ""
        url, linea = marco["url"], marco["lineNumber"]
    return f"línea {linea + 1} de {unquote(urlsplit(url).path).rpartition('/')[2]}: "


def _que_dice(x):
    return str(x.get("value") if x.get("value") is not None else x.get("description") or x.get("type") or "")


class _Sirve:
    """Le da a la página los archivos de su carpeta, y anota lo que pide y lo que falla."""

    def __init__(self, base):
        self._base, self.visto = base, Prueba()

    def oir(self, metodo, d, pagina):
        if metodo == "Fetch.requestPaused":
            self._contestar(d, pagina)
        elif metodo == "Runtime.exceptionThrown":
            d = d["exceptionDetails"]
            que = _que_dice(d.get("exception") or {}) or d.get("text", "")
            self._anotar(_donde(d) + que.split("\n")[0])
        elif metodo == "Runtime.consoleAPICalled" and d["type"] in ("error", "assert"):
            self._anotar(_donde(d) + " ".join(map(_que_dice, d["args"])).split("\n")[0])

    def _anotar(self, que):
        que = " ".join(que.split())[:300]
        if que and que not in self.visto.errores and len(self.visto.errores) < 12:
            self.visto.errores.append(que)

    def _contestar(self, d, pagina):
        url, id = d["request"]["url"], d["requestId"]
        partes = urlsplit(url)
        try:
            if f"{partes.scheme}://{partes.netloc}" != SITIO:
                pagina.mandar("Fetch.failRequest", {"requestId": id, "errorReason": "BlockedByClient"})
                return
            p = (self._base / unquote(partes.path).lstrip("/")).resolve()
            suyo = self._base in p.parents and not carpetas.reservada(p.relative_to(self._base))
            p = p / "index.html" if suyo and p.is_dir() else p
            if not suyo or not p.is_file() or p.stat().st_size > _MAXIMO:
                nombre = unquote(partes.path).lstrip("/")
                if nombre != "favicon.ico" and nombre not in self.visto.faltan:
                    self.visto.faltan.append(nombre)
                pagina.mandar("Fetch.fulfillRequest", {"requestId": id, "responseCode": 404, "responseHeaders": [{"name": "Content-Security-Policy", "value": _ENCERRADA}]})
                return
            pagina.mandar("Fetch.fulfillRequest", {
                "requestId": id, "responseCode": 200, "body": base64.b64encode(p.read_bytes()).decode(),
                "responseHeaders": [{"name": "Content-Type", "value": _TIPOS.get(p.suffix.lower(), "application/octet-stream")}, {"name": "Content-Security-Policy", "value": _ENCERRADA}]})
        except (SinRed, OSError, ValueError):
            pass  # se cerró en el medio


def _sus_modulos(escrito):
    return bool(re.search(r"<script(?=[^>]*\btype\s*=\s*[\"']?module)(?=[^>]*\bsrc\s*=\s*[\"']?(?!https?:|//))", escrito, re.IGNORECASE))


def probar(navegador, base, ruta, trabajo=None):
    """Abre esa página de esa carpeta, la usa un momento y cuenta cómo le fue. SinRed si no se pudo abrir el navegador."""
    base, ruta = base.resolve(), ruta.resolve()
    sirve = _Sirve(base)
    visto = sirve.visto
    visto.con_modulos = _sus_modulos(ruta.read_text("utf-8", "replace"))
    with navegador.encerrada(sirve.oir, _ANTES, trabajo) as p:
        p.ir(f"{SITIO}/{quote(ruta.relative_to(base).as_posix())}")
        try:
            if not p.hasta("document.readyState == 'complete'", _ESPERA, _ESPERA):
                visto.colgada = True
                return visto
            p.dormir(1)
            visto.vacia = bool(p.js(_VACIA, _ESPERA))
            antes = p.js(_PERDIO, _ESPERA)
            for n in range(_BOTONES):
                if not (como := p.js(_APRIETA % n, _ESPERA)):
                    break
                visto.botones.append(como)
                if not antes and _EMPIEZA.search(como):
                    p.dormir(.6)  # al más rápido de los que andan bien le lleva más de un segundo llegar a un borde
                    visto.fugaz = visto.fugaz or bool(p.js(_PERDIO, _ESPERA))
                else:
                    p.dormir(.25)
            for tecla, codigo in _TECLAS:
                for tipo in ("keyDown", "keyUp"):
                    p.mandar("Input.dispatchKeyEvent", {"type": tipo, "key": tecla, "code": "Space" if tecla == " " else tecla, "windowsVirtualKeyCode": codigo}, _ESPERA)
            p.dormir(1)
            visto.fuera = sorted({urlsplit(x).netloc or x for x in p.js("window.__fuera || []", _ESPERA) or []})[:5]
        except SinRed as e:
            if "tardó" not in str(e):
                raise
            visto.colgada = True
    return visto
