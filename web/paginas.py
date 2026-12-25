"""Leer una página: el texto que importa, su fecha y de qué forma se pudo leer."""

import html
import html.parser
import json
import math
import re
import tempfile
import urllib.parse
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import red
from memoria import ahora, normal
from red import SinRed
from web.navegador import PESADO

_ESQUEMA = """CREATE TABLE IF NOT EXISTS paginas (
  url TEXT PRIMARY KEY, momento TEXT NOT NULL, titulo TEXT NOT NULL, fecha TEXT NOT NULL, texto TEXT NOT NULL,
  como TEXT NOT NULL, enlaces TEXT NOT NULL DEFAULT '[]')"""
_ROBOT = re.compile(r"captcha|no eres un robot|no sos un robot|not a robot|verify you are (a )?human|verificar que eres humano|"
                    r"unusual traffic|trafico inusual|checking your browser|bots use|complete the following challenge|"
                    r"habilita javascript y las cookies|enable javascript and cookies")
_ESPACIO = "\ue000"
_FECHAS = [
    r'"dateModified"\s*:\s*"([^"]+)"', r'(?:article:modified_time|og:updated_time|last-modified|updated_at|ms\.date|dcterms\.modified)'
    r'"\s+content="([^"]+)"', r'content="([^"]+)"\s+(?:property|name)="(?:article:modified_time|og:updated_time)"',
    r'"datePublished"\s*:\s*"([^"]+)"', r'(?:article:published_time|datePublished|publish-?date|date)"\s+content="([^"]+)"',
    r'<time[^>]+datetime="([^"]+)"']


@dataclass
class Leida:
    url: str
    titulo: str
    texto: str
    fecha: str = ""        # AAAA-MM-DD de la última actualización, si la página la dice
    como: str = "directo"  # directo, con el navegador propio o guardada de antes
    enlaces: list = field(default_factory=list)

    @property
    def sitio(self):
        return sitio(self.url)


def sitio(url):
    return (urllib.parse.urlsplit(url).hostname or url).removeprefix("www.")


def direccion(url):
    """La dirección lista para pedir, o explica qué tiene de malo."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname or "." not in partes.hostname:
        raise ValueError("la dirección debe ser de una página web, con https://")
    if partes.username or partes.password:
        raise ValueError("no abro direcciones con usuario o contraseña adentro")
    # Los espacios y tildes se escriben como los entiende internet.
    return urllib.parse.urlunsplit(partes._replace(
        path=urllib.parse.quote(partes.path, safe="/%:@!$&'()*+,;=~-._"),
        query=urllib.parse.quote(partes.query, safe="/%:@!$&'()*+,;=?~-._")))


# ---------- Del HTML al texto ----------

class _Lector(html.parser.HTMLParser):
    _NUNCA = {"script", "style", "noscript", "svg", "template", "iframe"}
    _SALTA = _NUNCA | {"nav", "footer", "form", "aside", "button", "select", "dialog"}
    _SOLA = {"br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "track", "base"}
    _ADORNO = re.compile(r"(^|[\s_-])(nav|navbar|menu|sidebar|breadcrumbs?|cookies?|related|share|social|advert\w*|ads|promo|banner|"
                         r"newsletter|toc|langs?|languages?|skip|pagination|vector-menu\w*)([\s_-]|$)", re.IGNORECASE)
    _BLOQUE = {"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "section", "article", "td", "th", "blockquote", "pre",
               "dt", "dd", "figure", "main", "ul", "ol", "table"}
    _CUERPO = {"main", "article"}

    def __init__(self, estricto=True):
        super().__init__(convert_charrefs=True)
        self.titulo, self.partes, self.cuerpo, self.enlaces, self._estricto = "", [], [], [], estricto
        self._salta, self._adentro, self._codigo, self._en_titulo = [], 0, 0, False

    def _sobra(self, etiqueta, atributos):
        """Menús, avisos y demás adornos que no son el contenido."""
        if not self._estricto:
            return etiqueta in self._NUNCA
        a = dict(atributos)
        return (etiqueta in self._SALTA or a.get("role") in ("navigation", "banner", "contentinfo", "search", "dialog")
                or a.get("aria-hidden") == "true" and etiqueta != "div"
                or etiqueta in ("div", "ul", "section", "header") and bool(self._ADORNO.search(f"{a.get('class') or ''} {a.get('id') or ''}")))

    def _sumar(self, x):
        self.partes.append(x)
        if self._adentro:
            self.cuerpo.append(x)

    def handle_starttag(self, etiqueta, atributos):
        self._en_titulo = etiqueta == "title" and not self.titulo
        if etiqueta not in self._SOLA and (self._salta or self._sobra(etiqueta, atributos)):
            self._salta.append(etiqueta)
        if self._salta:
            return
        if etiqueta == "a":
            self.enlaces.append(dict(atributos).get("href") or "")
        self._adentro += etiqueta in self._CUERPO
        if etiqueta in self._BLOQUE:
            self._sumar("\n")
        if etiqueta in ("h1", "h2", "h3", "h4"):
            self._sumar("## ")
        elif etiqueta == "li":
            self._sumar("- ")
        elif etiqueta == "pre":
            self._codigo += 1
            self._sumar("```\n")
        elif etiqueta in ("td", "th"):
            self._sumar(" | ")

    def handle_endtag(self, etiqueta):
        self._en_titulo = False
        if self._salta:
            if etiqueta in self._salta:  # cierra también lo que haya quedado abierto adentro
                del self._salta[len(self._salta) - 1 - self._salta[::-1].index(etiqueta):]
            return
        if etiqueta == "pre" and self._codigo:
            self._codigo -= 1
            self._sumar("\n```\n")
        if etiqueta in self._CUERPO and self._adentro:
            self._adentro -= 1

    def handle_data(self, dato):
        if self._en_titulo:
            self.titulo += dato
        elif not self._salta:
            # En el código los espacios importan: se guardan aparte hasta el final de la limpieza.
            self._sumar(dato.expandtabs(4).replace(" ", _ESPACIO) if self._codigo else re.sub(r"\s+", " ", dato))

    def texto(self):
        cuerpo, todo = _limpio(self.cuerpo), _limpio(self.partes)
        return cuerpo if len(cuerpo) > max(500, len(todo) * 0.25) else todo


def _limpio(partes):
    crudo = re.sub(r"[ \t\r\f\v\xa0​]+", " ", "".join(partes))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r" *\n *", "\n", crudo)).strip().replace(_ESPACIO, " ")


def _fecha(crudo):
    """La más confiable que diga la página: la de actualización antes que la de publicación."""
    for patron in _FECHAS:
        for m in re.finditer(patron, crudo[:600_000], re.IGNORECASE):
            f = re.search(r"(20\d\d)-(\d\d)-(\d\d)", m[1]) or re.search(r"()(\d\d)/(\d\d)/(20\d\d)", m[1])
            if not f:
                continue
            try:
                d = date(int(f[1]), int(f[2]), int(f[3])) if f[1] else date(int(f[4]), int(f[2]), int(f[3]))
            except ValueError:
                continue
            if d <= date.today() + timedelta(days=1):
                return d.isoformat()
    return ""


def de_html(crudo, url, como="directo"):
    lector = _Lector()
    lector.feed(crudo)
    texto = lector.texto()
    if len(texto) < 600:  # una página mal armada, o que pone todo adentro de un menú
        entero = _Lector(estricto=False)
        entero.feed(crudo)
        texto = max(texto, entero.texto(), key=len)
    return Leida(url, " ".join(lector.titulo.split())[:200] or sitio(url), texto, _fecha(crudo), como, _absolutos(lector.enlaces, url))


def _absolutos(enlaces, url):
    salida = []
    for e in enlaces:
        try:
            salida.append(direccion(urllib.parse.urljoin(url, e).partition("#")[0]))
        except ValueError:
            pass  # un correo, un teléfono o algo mal escrito
    return list(dict.fromkeys(salida))[:300]


def _de_pdf(cuerpo, url):
    from windows import documentos
    with tempfile.TemporaryDirectory() as c:
        p = Path(c) / "pagina.pdf"
        p.write_bytes(cuerpo)
        texto = documentos.leer(p)
    return Leida(url, urllib.parse.unquote(url.rsplit("/", 1)[-1])[:120], texto)


def pide_robot(texto):
    return len(texto) < 2500 and bool(_ROBOT.search(normal(texto)))


# ---------- Traerla ----------

class Lector:
    """Primero la pide directo; si hace falta un navegador, usa el propio. Guarda lo leído por un día."""

    def __init__(self, memoria, navegador, publica=True):
        self._memoria, self._navegador, self._publica = memoria, navegador, publica
        memoria.ejecutar(_ESQUEMA)
        memoria.ejecutar("DELETE FROM paginas WHERE momento < ?", (datetime.now() - timedelta(days=7)).isoformat())

    def leer(self, url, trabajo=None):
        url = direccion(url) if self._publica else url
        antes = self._memoria.filas("SELECT * FROM paginas WHERE url = ? AND momento > ?", url,
                                    (datetime.now() - timedelta(days=1)).isoformat())
        if antes:
            a = antes[0]
            return Leida(url, a["titulo"], a["texto"], a["fecha"], "guardada", json.loads(a["enlaces"]))
        p = self._traer(url, trabajo)
        if self._memoria.guarda():
            self._memoria.ejecutar("INSERT OR REPLACE INTO paginas VALUES (?, ?, ?, ?, ?, ?, ?)", url, ahora(), p.titulo, p.fecha,
                                   p.texto[:300_000], p.como, json.dumps(p.enlaces))
        return p

    def _oficial(self, url, trabajo):
        """Los sitios que ofrecen su contenido a los programas se leen por ahí. None si no es uno de esos."""
        m = re.match(r"https?://(\w+)\.(?:m\.)?wikipedia\.org/wiki/([^?#]+)", url)
        if m:
            d = red.traer_json(f"https://{m[1]}.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
                "action": "query", "format": "json", "prop": "extracts|revisions", "rvprop": "timestamp", "explaintext": 1,
                "redirects": 1, "titles": urllib.parse.unquote(m[2])}), trabajo=trabajo)
            p = next(iter(d["query"]["pages"].values()))
            if "extract" not in p:
                raise SinRed("Wikipedia no tiene esa página", 404)
            return Leida(url, f"{p['title']} - Wikipedia", re.sub(r"(?m)^=+ (.*?) =+$", r"## \1", p["extract"]),
                         p["revisions"][0]["timestamp"][:10])
        m = re.match(r"https?://(?:www\.)?((?:\w+\.)*(?:stackoverflow|superuser|serverfault|askubuntu|stackexchange))\.com/(?:questions|q)/(\d+)", url)
        if not m:
            return None
        base, lugar = f"https://api.stackexchange.com/2.3/questions/{m[2]}", {"site": m[1].removesuffix(".stackexchange"), "filter": "withbody"}
        pregunta, respuestas = red.a_la_vez([
            lambda: red.traer_json(f"{base}?{urllib.parse.urlencode(lugar)}", trabajo=trabajo)["items"],
            lambda: red.traer_json(f"{base}/answers?" + urllib.parse.urlencode({**lugar, "order": "desc", "sort": "votes", "pagesize": 4}),
                                   trabajo=trabajo)["items"]], trabajo)
        for r in (pregunta, respuestas):
            if isinstance(r, Exception):
                raise r
        if not pregunta:
            raise SinRed("esa pregunta ya no existe", 404)

        def dia(x):
            return datetime.fromtimestamp(x.get("last_edit_date") or x["creation_date"]).date().isoformat()
        partes = [f"## Pregunta: {html.unescape(pregunta[0]['title'])}\n{de_html(pregunta[0]['body'], url).texto}"]
        partes += [f"## Respuesta con {r['score']} votos{', aceptada' * r['is_accepted']}, del {dia(r)}\n{de_html(r['body'], url).texto}"
                   for r in respuestas]
        return Leida(url, html.unescape(pregunta[0]["title"]), "\n".join(partes), max(map(dia, respuestas or pregunta)))

    def _traer(self, url, trabajo):
        problema, corta = "", None
        try:
            oficial = self._oficial(url, trabajo)
            if oficial:
                return oficial
            cabeceras, cuerpo, final = red.traer(url, {"Accept-Language": "es,en;q=0.6", "Accept": "text/html,*/*;q=0.5"},
                                                 publica=self._publica, trabajo=trabajo)
            tipo = cabeceras.get_content_type()
            if tipo == "application/pdf":
                return _de_pdf(cuerpo, final)
            if tipo not in ("text/html", "text/plain", "text/markdown", "application/xhtml+xml", "application/json"):
                raise ValueError(f"eso no es una página de texto ({tipo})")
            crudo = cuerpo.decode(cabeceras.get_content_charset() or "utf-8", "replace")
            if tipo not in ("text/html", "application/xhtml+xml"):
                return Leida(final, sitio(final), crudo)
            p = de_html(crudo, final)
            if not pide_robot(p.texto):
                if len(p.texto) > 400:
                    return p
                corta = p if len(p.texto) >= 80 else None  # puede ser todo lo que hay, o una página que se termina de armar en el navegador
        except SinRed as e:
            if e.codigo not in (401, 403, 406, 429, 503):  # no existe o no hay conexión: el navegador tampoco va a poder
                raise
            problema = str(e)
        try:
            return self._con_navegador(url, trabajo, problema)
        except (OSError, RuntimeError):
            if corta:
                return corta
            raise

    def _con_navegador(self, url, trabajo, problema):
        if not self._navegador:
            raise SinRed(problema or "esa página necesita un navegador")
        with self._navegador.pagina(url, trabajo, sin=PESADO) as p:  # solo interesa el texto
            p.hasta("document.readyState === 'complete' && document.body?.innerText.length > 400", 12)
            final = p.js("location.href")
            leida = de_html(p.js("document.documentElement.outerHTML") or "", final, "con el navegador propio")
            visible = p.js("document.body?.innerText") or ""
        if len(visible) > len(leida.texto) * 1.5:
            leida.texto = visible
        if pide_robot(leida.texto):
            raise SinRed(f"{sitio(url)} pide comprobar que no soy un robot, y eso no lo salteo", 403)
        if len(leida.texto) < 80:
            raise SinRed(problema or f"{sitio(url)} no muestra texto")
        return leida


# ---------- Lo que importa de una página larga ----------

def _palabras(texto):
    return [p[:6] for p in re.findall(r"\w{3,}", normal(texto))]


def pasajes(texto, buscado, letras=9000):
    """Los trozos que hablan de lo buscado, en su orden. Una página corta va entera."""
    if len(texto) <= letras:
        return texto
    trozos, actual = [], ""
    for linea in texto.split("\n"):
        if len(actual) + len(linea) > 900 or (linea.startswith("## ") and len(actual) > 200):
            trozos.append(actual)
            actual = ""
        actual += linea[:2000] + "\n"
    trozos.append(actual)
    cuentas = [Counter(_palabras(t)) for t in trozos]
    raras = {p: math.log(1 + len(trozos) / (1 + sum(p in c for c in cuentas))) for p in set(_palabras(buscado))}
    puntos = [sum(peso * min(c[p], 4) ** 0.5 for p, peso in raras.items()) / (1 + len(t) / 4000) for t, c in zip(trozos, cuentas)]
    elegidos, lugar = {0}, letras - len(trozos[0])
    for i in sorted(range(len(trozos)), key=lambda i: -puntos[i]):
        if i not in elegidos and puntos[i] > 0 and len(trozos[i]) <= lugar:
            elegidos.add(i)
            lugar -= len(trozos[i])
    salida, antes = [], -1
    for i in sorted(elegidos):
        salida.append(("[…]\n" if i != antes + 1 else "") + trozos[i])
        antes = i
    return "".join(salida).strip()


def en_json(texto, clave):
    """El objeto de JavaScript que una página deja escrito como «clave = {…}», o None."""
    for m in re.finditer(re.escape(clave) + r"\s*=\s*(?=\{)", texto):
        try:
            return json.JSONDecoder().raw_decode(texto, m.end())[0]
        except ValueError:
            continue
    return None
