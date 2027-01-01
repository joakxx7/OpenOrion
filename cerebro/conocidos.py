"""Los sitios y programas de todos los días, sin el modelo: Google, YouTube, Spotify, Word y las páginas más usadas.

«Abrí Brave y buscá gatos en YouTube», «poné una de Queen», «googleá el clima», «creá un documento de Word que diga Hola». Acá solo se entiende qué pidió:
lo hacen las herramientas de siempre, con sus permisos. Con cualquier duda devuelve None, y lo piensa el modelo.
"""

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import parse_qs, quote, quote_plus, unquote, urlsplit

import idiomas
from cerebro import decision, ordenes
from memoria import dato_sensible


@dataclass(frozen=True)
class Sitio:
    nombre: str
    dichos: str             # cómo se lo nombra, sin tildes
    inicio: str
    buscar: str = ""        # con {} donde va lo que se busca
    programa: str = ""      # si además es un programa de la PC: cómo se llama. Sin instalar, se abre el de internet
    cuenta: str = ""        # de quién es la cuenta que pide

    def busqueda(self, que):
        codigo = quote_plus if "={}" in self.buscar else quote
        return self.buscar.replace("{}", codigo(que, safe=""))


_TODOS = [
    Sitio("Google Imágenes", r"google (?:imagenes|images|imagens)|(?:imagenes|fotos) de google", "https://www.google.com/imghp", "https://www.google.com/search?udm=2&q={}"),
    Sitio("Google Maps", r"google ?maps?|google mapas?|maps|(?:los )?mapas de google", "https://www.google.com/maps", "https://www.google.com/maps/search/{}"),
    Sitio("Google Noticias", r"google (?:noticias|news)", "https://news.google.com", "https://news.google.com/search?q={}"),
    Sitio("Google Drive", r"(?:google )?drive", "https://drive.google.com", "https://drive.google.com/drive/search?q={}"),
    Sitio("Google Docs", r"google docs|(?:los )?documentos de google", "https://docs.google.com"),
    Sitio("Google Calendar", r"google calendar|(?:el )?calendario de google", "https://calendar.google.com"),
    Sitio("Google Fotos", r"google (?:fotos|photos)", "https://photos.google.com"),
    Sitio("Google Traductor", r"(?:google )?traductor(?: de google)?|google translate", "https://translate.google.com"),
    Sitio("Google", r"google|gugl|gugel|guguel|gugle", "https://www.google.com", "https://www.google.com/search?q={}"),
    Sitio("YouTube Music", r"you ?tube music", "https://music.youtube.com", "https://music.youtube.com/search?q={}", "YouTube Music"),
    Sitio("tu historial de YouTube", r"(?:el |mi )?historial de you ?tube", "https://www.youtube.com/feed/history"),
    Sitio("tus suscripciones de YouTube", r"(?:las |mis )?suscripciones(?: de you ?tube)?", "https://www.youtube.com/feed/subscriptions"),
    Sitio("tu lista para ver más tarde", r"(?:(?:la |mi )?lista )?(?:de )?ver mas tarde(?: de you ?tube)?|lista (?:de|para) ver mas tarde(?: de you ?tube)?", "https://www.youtube.com/playlist?list=WL"),
    Sitio("YouTube", r"you ?tube|yutub|yutube|yutuv|iutub|yotube|yt", "https://www.youtube.com", "https://www.youtube.com/results?search_query={}"),
    Sitio("Spotify", r"spotify|espotifai|espotify|spotifai|espotifi|spotifi", "https://open.spotify.com", "https://open.spotify.com/search/{}", "Spotify", "Spotify"),
    Sitio("Word", r"(?:microsoft )?word", "https://word.cloud.microsoft", programa="Word", cuenta="Microsoft"),
    Sitio("Excel", r"(?:microsoft )?excel", "https://excel.cloud.microsoft", programa="Excel", cuenta="Microsoft"),
    Sitio("PowerPoint", r"(?:microsoft )?power ?point", "https://powerpoint.cloud.microsoft", programa="PowerPoint", cuenta="Microsoft"),
    Sitio("Gmail", r"gmail|(?:el )?correo de google", "https://mail.google.com"),
    Sitio("WhatsApp", r"whats ?app(?: web)?|wasap|guasap|wpp", "https://web.whatsapp.com", programa="WhatsApp"),
    Sitio("Telegram", r"telegram(?: web)?", "https://web.telegram.org", programa="Telegram"),
    Sitio("Discord", r"discord(?: web)?", "https://discord.com/app", programa="Discord", cuenta="Discord"),
    Sitio("Instagram", r"instagram|insta|ig", "https://www.instagram.com"),
    Sitio("Facebook", r"facebook|feisbuk|face", "https://www.facebook.com", "https://www.facebook.com/search/top?q={}"),
    Sitio("TikTok", r"tik ?tok", "https://www.tiktok.com", "https://www.tiktok.com/search?q={}"),
    Sitio("X", r"twitter|x|equis", "https://x.com", "https://x.com/search?q={}"),
    Sitio("Reddit", r"reddit", "https://www.reddit.com", "https://www.reddit.com/search/?q={}"),
    Sitio("Twitch", r"twitch", "https://www.twitch.tv", "https://www.twitch.tv/search?term={}"),
    Sitio("Kick", r"kick", "https://kick.com"),
    Sitio("Netflix", r"netflix|netflis", "https://www.netflix.com", "https://www.netflix.com/search?q={}", "Netflix"),
    Sitio("Disney+", r"disney(?: ?(?:plus|mas|\+))?", "https://www.disneyplus.com"),
    Sitio("Prime Video", r"(?:amazon )?prime(?: video)?", "https://www.primevideo.com"),
    Sitio("Max", r"hbo(?: max)?", "https://www.max.com"),
    Sitio("Crunchyroll", r"crunchy ?roll?", "https://www.crunchyroll.com", "https://www.crunchyroll.com/search?q={}"),
    Sitio("Wikipedia", r"(?:la )?wikipedia", "https://es.wikipedia.org", "https://es.wikipedia.org/w/index.php?search={}"),
    Sitio("Amazon", r"amazon", "https://www.amazon.com", "https://www.amazon.com/s?k={}"),
    Sitio("Mercado Libre", r"mercado ?libre|meli", "https://www.mercadolibre.com"),
    Sitio("Pinterest", r"pinterest", "https://www.pinterest.com", "https://www.pinterest.com/search/pins/?q={}"),
    Sitio("LinkedIn", r"linked ?in", "https://www.linkedin.com"),
    Sitio("GitHub", r"git ?hub", "https://github.com", "https://github.com/search?q={}"),
    Sitio("Canva", r"canva", "https://www.canva.com", programa="Canva"),
    Sitio("ChatGPT", r"chat ?gpt", "https://chatgpt.com", programa="ChatGPT"),
    Sitio("Gemini", r"gemini", "https://gemini.google.com"),
    Sitio("Outlook", r"outlook|hotmail", "https://outlook.live.com/mail", programa="Outlook"),
    Sitio("OneDrive", r"one ?drive", "https://onedrive.live.com")]
_NOMBRES = "|".join(f"(?:{s.dichos})" for s in _TODOS)
# Son programas y no tienen una página que haga lo mismo: si no están, se dice y listo.
_SOLO_PROGRAMAS = {normal: bonito for bonito, dichos in {
    "Photoshop": "photoshop|adobe photoshop", "Illustrator": "illustrator", "Premiere": "premiere|premiere pro|adobe premiere", "After Effects": "after effects", "Steam": "steam", "Epic Games": "epic|epic games",
    "League of Legends": "lol|league of legends", "Valorant": "valorant", "Fortnite": "fortnite", "Minecraft": "minecraft", "OBS Studio": "obs|obs studio", "VLC": "vlc", "WinRAR": "winrar", "7-Zip": "7zip|7-zip",
    "Zoom": "zoom", "Skype": "skype", "CapCut": "capcut", "Visual Studio Code": "visual studio code|vs code|vscode", "Google Chrome": "chrome|google chrome", "Firefox": "firefox|mozilla firefox", "Opera": "opera|opera gx",
    "Brave": "brave", "LibreOffice": "libreoffice|libre office", "Access": "access|microsoft access", "OneNote": "onenote", "Battle.net": "battle net|battle.net", "GIMP": "gimp", "Audacity": "audacity"}.items() for normal in dichos.split("|")}
_CARPETAS = {"descargas": "Descargas", "documentos": "Documentos", "escritorio": "Escritorio", "imagenes": "Imágenes", "videos": "Videos", "musica": "Música"}

_NAV = r"(?:el )?(?:navegador )?(?:google chrome|chrome|crom|brave|breiv|microsoft edge|edge|mozilla firefox|firefox|opera(?: gx)?|vivaldi)"
_ABRE = rf"(?:{ordenes._ABRIR}|us(?:a|ar)|(?:entres|vayas|metas) a|(?:llevame|quiero (?:ir|entrar)) a)"
_BUSCA = r"busc(?:a|ar|as|ame|arme)|busques(?: me)?"
_PONE = r"pon(?:e|er|eme|erme|me|gas|game)?|reproduc(?:i|e|ir|ime|eme|irme)|reproduzcas?|escuchar?"
_ESCRIBE = r"escrib(?:i|e|ir|ime|eme|irme|as)"
_CREA = r"(?:cre(?:a|ar|ame|arme|es)|hace(?:r|me|rme)?|haz(?:me)?|hagas|arma(?:r|me)?|empez(?:a|ar)|genera(?:r|me)?)"
_EL = r"(?:(?:el|la|los|las|mi|mis|tu|un|una) )?"
# Donde termina una orden y empieza otra: solo si lo que sigue es un verbo, así «rock y pop» no se parte.
_CORTE = re.compile(rf"(?:\s*[,.;]\s*(?:y\s+|e\s+)?|\s+(?:y|e)\s+)(?:(?:luego|despues|ahi|tambien|ahora|entonces|me|que)[\s,]+)*(?=(?:{_ABRE}|agarra|{_BUSCA}|{_PONE}|googlea|{_ESCRIBE}|"
                    r"ponel[oa]|ponl[oa]|ponele|ponle|adelant(?:a|alo)|activa(?:le)?|cerra|cierra|cerrar|minimiza|maximiza|sub[ie]|baja|silencia|pasa)(?:\s|$))|(?<=\S)\s+(?:luego|despues)\s+(?=\w)")

_MUY_LARGO = 160
_SIN_DECIR = re.compile(r"(?:(?:lo|la|los|las|el|un|una|algo|alguna?|algun|eso|esto|ese|esa|esta|este|ahi|aca|cosas?|mismo|misma|otra?|otro|video|videos|cancion|canciones|tema|temas|pagina) ?)+|(?:lo|la|el) que .*")
# Después de buscar quiere algo más, o lo quiere en otro momento: eso lo piensa el modelo.
_PIDE_MAS = re.compile(r"\b(?:y|e|despues|luego)\s+(?:me\s+|lo\s+|la\s+)?(?:deci|dime|digas|dec|conta|cuenta|mostra|muestra|resum|explic|manda|envia|guard|anot|avis|eleg|elig|compar|le[ea]|fija|hace|haz|descarg|baja|copi|pega|mira|traduc|"
                       r"clic|entr|abr|pone|pon)\w*|\b(?:a las? \d|cada (?:dia|hora|lunes|noche|manana)|todos los dias|cuando (?:termin|acab|llegu|vuelv|salg)\w*|en \d+ (?:min|hora|seg)\w*|dentro de)")
_QUE_OIR = re.compile(r"(?:(?:la|una|el|un|alguna?|algun|otra?|otro) )?(?:(?:cancion|canciones|tema|temas|disco|album|playlist|lista|mix|video|videos|videoclip) (?:de |del |con )|(?:cancion|videoclip) )(?P<q>.+)|"
                      r"(?P<m>musica (?:de |del |para |con )?.+)|(?:algo|una|uno) de (?P<a>.+)")
_NO_ES_MUSICA = re.compile(r"\bvolumen\b|\bal? \d|\ben (?:la|el|mi|otro|otra|todos?) |\b(?:fondo|pantalla|inicio|recordatorio|alarma|tarea|que (?:me|te|mas|escuch|quier)\w*)\b")
_UNA_DE_ESAS = re.compile(r"(?:(?:el|la|un|una|alguna?|cualquiera?|otra?)\s?)+(?:primer[oa]?|mejor)?(?: (?:cancion(?:es)?|temas?|videos?|resultados?))?(?: (?:de|entre) (?:sus|las|los|esos|esas|el|ella|ellos)(?: (?:canciones|temas|videos))?)?"
                          r"(?:,? (?:la|el) que (?:mejor |mas )?(?:te|vos|tu|quieras|a ti).*)?")
_DIRECCION = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+(?:com|net|org|ar|es|mx|cl|co|uy|pe|br|io|gg|tv|dev|app|me|edu|gob|gov|info|ai|online|store|xyz)(?:/\S*)?")


def _llano(texto):
    """Sin tildes ni mayúsculas, y del mismo largo: lo que se encuentra acá está en el mismo lugar del original."""
    return "".join((unicodedata.normalize("NFD", c.lower()) or " ")[0] for c in texto)


def _encaja(patron, texto):
    """{grupo: lo que dijo, tal como lo escribió} si el patrón es todo el texto. Si no, None."""
    m = re.fullmatch(patron, _llano(texto))
    return m and {k: texto[m.start(k):m.end(k)].strip(" ,.;:") for k, v in m.groupdict().items() if v is not None}


def _sin_cortesia(texto, final=True):
    t = unicodedata.normalize("NFC", texto).strip()
    t = re.sub(r"\s+", " ", t) if final else t
    t = t.lstrip(" ,.;:¡!¿?")
    if m := re.match(r"(?:orion|jarvis)[\s,:.]+", _llano(t)):
        t = t[m.end():]
    if m := ordenes._ANTES.match(_llano(t) + " "):
        t = t[m.end():]
    if not final:
        return t.strip()
    t = t.strip(" ,.;:¡!¿?")
    if m := re.search(r"(?:[\s,]+(?:por favor|porfa|ya mismo|ahora mismo|gracias|orion|jarvis|che))+$", _llano(t)):
        t = t[:m.start()]
    return t.strip(" ,.;:¡!¿?")


def sitio(nombre):
    """El que se llama así, o None."""
    n = _llano(nombre.strip())
    return next((s for s in _TODOS if re.fullmatch(s.dichos, n)), None)


def _instalado(s, pc):
    return bool(s.programa) and bool(pc.cual(s.programa))


# ---------- Una orden sola ----------

class _Va:
    """Lo que ya se dijo antes en la misma frase: «abrí Brave y buscá…», «buscá a Queen en YouTube y poné una de sus canciones»."""

    def __init__(self):
        self.navegador, self.sitio, self.busco = "", None, ""
        self.falta = None  # lo que se abre si nadie lo usa: (qué es, cómo se hace)


def _limpia(que):
    q = re.sub(r"\s+", " ", que).strip(" ,.;:¿?¡!\"'«»“”")
    return re.sub(r"^(?:a|al) (?=\S)", "", q, flags=re.I) if len(q.split()) > 1 else q


def _web(url, navegador=""):
    return "abrir_web", {"url": url, **({"navegador": navegador} if navegador else {})}


def _navegador(dicho):
    """Brave, de «el navegador brave»."""
    return " ".join(x.capitalize() for x in re.sub(r"^(?:el )?(?:navegador )?", "", _llano(dicho)).replace("crom ", "chrome ").split()) if dicho else ""


def _busqueda(s, que, va, navegador=""):
    que = _limpia(que)
    n = _llano(que)
    if not que or len(que) > 140 or _SIN_DECIR.fullmatch(n) or _PIDE_MAS.search(n):
        return None
    if s.nombre == "Google" and (m := re.fullmatch(r"(?:imagenes|fotos) (?:de |del )(.+)", n)):
        s, que = _TODOS[0], que[m.start(1):]
    if s is _TODOS[0]:
        que = re.sub(r"^(?:de|del) ", "", que, flags=re.I)
    if not s.buscar:
        return None
    if dato_sensible(que):
        return None, f"No envío datos sensibles a {s.nombre}."
    if s.nombre == "Wikipedia" and idiomas.actual() != "es":
        return _web(s.busqueda(que).replace("//es.", f"//{idiomas.actual()}."), navegador or va.navegador)
    va.sitio, va.busco, va.falta = s, que, None
    return _web(s.busqueda(que), navegador or va.navegador)


def _buscar(o, va):
    """«Buscá gatos en YouTube», «buscá en Google, gatos», «googleá gatos»."""
    de = rf"(?: (?:en|con|desde|usando) (?P<nav>{_NAV}))?"
    g = (_encaja(rf"(?:{_BUSCA}) (?:en|por|dentro de) (?:el |la )?(?P<s>{_NOMBRES}){de}[\s,:]+(?P<q>.+)", o)
         or _encaja(rf"en (?:el |la )?(?P<s>{_NOMBRES}){de}[\s,:]+(?:{_BUSCA})[\s,:]+(?P<q>.+)", o)
         or _encaja(rf"(?:{_BUSCA})[\s,:]+(?P<q>.+?),? (?:en|por) (?:el |la )?(?P<s>{_NOMBRES}){de}", o))
    if g:
        return _busqueda(sitio(g["s"]), g["q"], va, _navegador(g.get("nav")))
    google = sitio("google")
    g = _encaja(rf"(?:googlea(?:r|me)?|guglea(?:r|me)?|gugle[ae](?:r|me)?)[\s,:]+(?P<q>.+?){de}", o) or _encaja(rf"(?:{_BUSCA}) en (?P<nav>{_NAV})[\s,:]+(?P<q>.+)", o) or _encaja(
        rf"(?:{_BUSCA})[\s,:]+(?P<q>.+?) en (?P<nav>{_NAV})", o)
    if g:
        return _busqueda(google, g["q"], va, _navegador(g.get("nav")))
    if va.sitio or va.navegador:
        g = _encaja(rf"(?:{_BUSCA})[\s,:]+(?:ahi |alli )?(?P<q>.+)", o)
        if g and not re.search(r" en (?:el|la|los|las|mi|mis|un|una|esa|ese|esta|este|internet|[a-z]+$)", _llano(g["q"])):
            return _busqueda(va.sitio or google, g["q"], va)


def _poner(o, va):
    """«Poné Bohemian Rhapsody en YouTube», «poneme una canción de Queen»."""
    donde = rf"(?P<s>{_NOMBRES})(?: (?:en|con|desde) (?P<nav>{_NAV}))?"
    g = (_encaja(rf"(?:{_PONE}) en (?:el |la )?{donde}[\s,:]+(?P<q>.+)", o) or _encaja(rf"en {donde}[\s,:]+(?:{_PONE})[\s,:]+(?P<q>.+)", o)
         or _encaja(rf"(?:{_PONE}|{_ABRE} (?:(?:el|un) )?video(?:clip)?(?: de)?)[\s,:]+(?P<q>.+?),? (?:en|de|desde|por) {donde}", o))
    if g:
        s, que, navegador = sitio(g["s"]), g["q"], _navegador(g.get("nav")) or va.navegador
        va.navegador = navegador
    else:
        g = _encaja(rf"(?:{_PONE})[\s,:]+(?P<q>.+)", o)
        if not g:
            return None
        s, que, navegador = va.sitio, g["q"], va.navegador
    n = _llano(que)
    if va.busco and _UNA_DE_ESAS.fullmatch(n):
        que = f"{va.busco} {'canción' if re.search(r'cancion|tema', n) else ''}".strip() if va.sitio and va.sitio.nombre == "YouTube" else ""
    elif m := _QUE_OIR.fullmatch(n):
        que = que[m.start(m.lastgroup):m.end(m.lastgroup)]
    elif s is None:
        return None  # «poné Brave en la otra pantalla», «poné la alarma»: no dijo que fuera música
    que = _limpia(re.sub(r"^(?:a|de) ", "", que))
    n = _llano(que)
    if not que or len(que) > 140 or _SIN_DECIR.fullmatch(n) or _PIDE_MAS.search(n) or s is None and _NO_ES_MUSICA.search(n):
        return None
    if s is not None and s.nombre not in ("YouTube", "YouTube Music", "Spotify"):
        return None
    if dato_sensible(que):
        return None, f"No envío datos sensibles a {s.nombre if s else 'YouTube'}."
    if s and s.nombre == "Spotify" and n in ("musica", "la musica", "algo"):
        va.sitio, va.busco, va.falta = s, "", ("sitio", s)
        return ()
    if s and s.nombre != "YouTube":  # en estos no se puede elegir la canción desde afuera: queda la búsqueda a un clic
        return _busqueda(s, que, va, navegador)
    va.falta, va.busco = None, ""
    return "reproducir", {"que": que, **({"navegador": navegador} if navegador else {})}


def _abrir(o, va, pc, hay_mas):
    de = rf"(?: (?:en|con|desde) (?P<nav>{_NAV}))?"
    if g := _encaja(rf"(?:{_ABRE}|agarra)[\s,:]+(?P<nav>{_NAV})|(?P<solo>{_NAV})", o):
        nombre = _navegador(g.get("nav") or g.get("solo"))
        if not hay_mas:  # si está, es un programa como cualquiera y lo abre `ordenes`
            return None if "solo" in g or pc.cual(nombre) else (None, f"No encontré {nombre} instalado en esta PC.")
        va.navegador, va.falta = nombre, ("programa", nombre)
        return ()
    que = r"(?:(?:la |el |una? )?(?:pagina(?: web)?|sitio(?: web)?|web|app|aplicacion|programa)(?: principal)?(?: de)? )?"
    if g := _encaja(rf"{_ABRE}[\s,:]+{que}(?P<url>{_DIRECCION.pattern}){de}", o):
        url = g["url"]
        return _web(url if "//" in url else f"https://{url}", _navegador(g.get("nav")) or va.navegador)
    g = _encaja(rf"(?:{_ABRE}|agarra|pon(?:e|eme|er)?)[\s,:]+{que}{_EL}(?P<s>{_NOMBRES}){de}", o) or hay_mas and _encaja(rf"(?P<s>{_NOMBRES}){de}", o)
    if g:
        s = sitio(g["s"])
        va.navegador = _navegador(g.get("nav")) or va.navegador
        va.sitio, va.busco, va.falta = s, "", ("sitio", s)
        return ()
    if g := _encaja(rf"(?:{_ABRE}|mostra(?:me)?|muestra(?:me)?)[\s,:]+(?:la |mi |mis |el |las |los )?(?P<c>carpeta (?:de )?(?:las |mis |los )?)?(?P<d>{'|'.join(_CARPETAS)})", o):
        if "c" in g or not pc.cual(g["d"]):
            return "abrir_archivo", {"ruta": _CARPETAS[_llano(g["d"])]}
    g = _encaja(rf"{_ABRE}[\s,:]+{_EL}(?P<p>.+)", o)
    if g and (nombre := _SOLO_PROGRAMAS.get(_llano(g["p"]))) and not pc.cual(g["p"]) and not pc.cual(nombre) and not pc.en_un_titulo(nombre):
        return None, f"No encontré {nombre} instalado en esta PC."


def _lo_que_falta(va, pc):
    """Lo que dijo que abriera y no hizo falta para otra cosa."""
    if not va.falta:
        return []
    que, cual = va.falta
    va.falta = None
    if que == "programa":
        nombre = pc.cual(cual)
        return [("abrir_programa", {"nombre": nombre})] if nombre else [(None, f"No encontré {cual} instalado en esta PC.")]
    if _instalado(cual, pc) and not va.navegador:
        return [("abrir_programa", {"nombre": pc.cual(cual.programa)})]
    abre = _web(cual.inicio, va.navegador)
    if not cual.programa or va.navegador:
        return [abre]
    return [abre, (None, f"Como {cual.nombre} no está instalado en esta PC, te abrí el de internet{f', que pide una cuenta de {cual.cuenta}' if cual.cuenta else ''}.")]


# ---------- Word ----------

_LLAMADO = r"(?: (?:llamad[oa]|que se llame|con (?:el )?nombre(?: de)?|titulad[oa]|de nombre)[\s:]+(?P<n>.{1,60}?))?"
_QUE_DIGA = r"(?:que diga|que ponga|con (?:el|este) texto|diciendo|y (?:escrib(?:i|e)|pon(?:e|le)?)(?:le)?(?: que diga| adentro| ahi)?)"
_HAY_QUE_INVENTARLO = re.compile(r"(?:un|una|unos|unas|sobre|acerca|algo|lo|mi|mis|el|la|los|las|todo|eso|esto|otro|otra|que)\b")


def _word(texto, pc):
    """Un documento con lo que dictó, tal cual. «Escribí una carta en Word» hay que redactarla: eso es del modelo."""
    o = _sin_cortesia(texto, final=False)
    if "word" not in _llano(o) or len(o) > 6000:
        return None
    abierto = bool(pc.cual_abierto("Word"))
    en_word = r"(?:en |de )(?:el |un )?(?:documento (?:nuevo )?(?:de |en ))?word"
    todo = r"(?P<t>(?:.|\n)+)"
    nuevo = (_encaja(rf"{ordenes._ABRIR} (?:el |un )?(?:microsoft )?word[\s,]*(?:y )?(?:{_ESCRIBE})(?P<x>(?: (?:ahi|adentro|lo siguiente|que diga|esto(?=\s*:)))*\s*:?)[\s,]+{todo}", o)
             or _encaja(rf"(?:{_CREA}|{ordenes._ABRIR})(?: en word)? (?:(?:un|otro|el) )?(?:nuevo )?(?:(?:documento|archivo|texto|hoja)(?: nuevo| en blanco| vacio)? (?:de |en ))?word(?: nuevo| en blanco| vacio)?"
                        rf"{_LLAMADO}(?:(?P<x>,? {_QUE_DIGA}\s*:?[\s,]+|\s*:\s*){todo})?[\s.!?]*", o))
    if nuevo is not None:
        if "t" not in nuevo and re.fullmatch(rf"{ordenes._ABRIR} (?:el |un )?(?:microsoft )?word", _llano(o).strip(" .!¡?¿,")):
            return None  # abrir el programa, nada más
        escribir, explicito = nuevo.get("t", ""), bool(re.search(r"diga|ponga|texto|siguiente|esto|diciendo|:", _llano(nuevo.get("x", ""))))
        nombre = nuevo.get("n", "")
    else:
        g = (_encaja(rf"(?:{_ESCRIBE}|pon(?:e|eme)?) {en_word}(?P<x>(?: (?:que diga|lo siguiente|esto(?=\s*:)))?\s*:?)[\s,]+{todo}", o)
             or _encaja(rf"{en_word}[\s,]+(?:{_ESCRIBE}|pon(?:e|eme)?)(?P<x>(?: (?:que diga|lo siguiente|esto(?=\s*:)))?\s*:?)[\s,]+{todo}", o)
             or _encaja(rf"(?:{_ESCRIBE})(?P<x>\s*:?)\s+(?P<t>(?:.|\n)+?) {en_word}[\s.!]*", o))
        if not g:
            return None
        escribir, explicito, nombre = g["t"], bool(g.get("x")) or ":" in o[:60], ""
    suyo = escribir.strip()
    entre_comillas = re.fullmatch(r"[\"'«“](.+)[\"'»”][.\s]*", suyo, re.DOTALL)
    suyo = entre_comillas[1] if entre_comillas else suyo
    if suyo and not entre_comillas and (_SIN_DECIR.fullmatch(_llano(suyo)) or not explicito and _HAY_QUE_INVENTARLO.match(_llano(suyo))):
        return None
    suyo = suyo[:1].upper() + suyo[1:]
    if nuevo is None and abierto:
        return [("escribir_texto", {"ventana": pc.cual_abierto("Word"), "texto": suyo})]
    return [("crear_word", {"nombre": nombre.strip(" \"'«»“”.,"), "texto": suyo})]


# ---------- Lo que ya está en pantalla ----------

_N = {n: i for i, n in enumerate("cero un dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve veinte".split())} | {
    "uno": 1, "una": 1, "veinticinco": 25, "treinta": 30, "cuarenta": 40, "cuarenta y cinco": 45, "cincuenta": 50, "sesenta": 60, "medio": 0.5, "media": 0.5}
_CUANTO = rf"(?:\d{{1,4}}|{'|'.join(sorted(_N, key=len, reverse=True))})"
_ORDEN = {**{n: i for i, x in enumerate("primer[oa]? segund[oa] tercer[oa]? cuart[oa] quint[oa] sext[oa] septim[oa] octav[oa] noven[oa] decim[oa]".split(), 1) for n in (x,)}}
_VIDEO = r"(?:(?:el |este |ese |al |del )?(?:video|youtube)|(?:el |este )?video de youtube)"
_PONLO = r"(?:pon(?:e|er|es|gas|elo|erlo|eme|emelo|lo|melo|me|ela|la)?|pas(?:a|ar|alo|arlo)|dej(?:a|ar|alo)|ve(?:r|rlo)|abr(?:i|e|ilo|elo)|activ(?:a|ar|ame)|agrand(?:a|ar|alo|ame)|hace(?:lo)?|haz(?:lo)?|mostr(?:a|ame|amelo)|muestra(?:me)?(?:lo)?)"
_TIEMPO = rf"(?:unos |como )?(?P<n>{_CUANTO}) (?P<u>segundos?|seg|minutos?|min|horas?)(?P<m> y medi[oa])?"
_POCO = r"(?: (?:un (?:poco|poquito|toque|cachito|rato|pedazo)))?"
_IR = r"(?:and(?:a|ate)|ve(?:te)?|ir|salt(?:a|ar|ate)|pas(?:a|alo)|pon(?:e|elo|lo|eme|me|emelo)?|llev(?:a|alo|ame)|adelant(?:a|alo|ame)|avanza|vol(?:ve|ver)|vuelve|empeza|arranca)"
_DE_LA_LISTA = r"(?:resultado|video|videito|enlace|link|sitio|tema|cancion|opcion|pagina)"
_ELEGIR = rf"(?:{_ABRE}|(?:entra|entrar|metete)(?: en)?|pon(?:e|er|es|eme|me)?|reproduc(?:i|e|ir|ime|eme)|mostra(?:me)?|muestra(?:me)?|toca|(?:hace|haz|dale|da)(?: un)? clic(?: en)?|dale|quiero(?: ver)?|ver|eleg(?:i|ir)|elige|anda|ve)"
_EN_PANTALLA = [  # (cómo se dice, qué es). Solo valen si se está viendo YouTube, o una lista para elegir
    (rf"(?:{_PONLO} )?(?:{_VIDEO} )?(?:a |en |la )?pantalla completa(?: (?:en |a )?{_VIDEO})?|agrand(?:a|ar|ame) {_VIDEO}|{_PONLO} {_VIDEO} (?:en|mas) grande", "pantalla completa"),
    (rf"(?:sal(?:i|ir|e|ite|te|gas)?|quit(?:a|ar|ale|ame|alo)|sac(?:a|ar|ale|ame|alo)|cerra|cierra|termina|desactiv(?:a|ar))(?: {_VIDEO})? (?:de )?(?:la )?pantalla completa(?: (?:de(?:l)? )?{_VIDEO})?|achic(?:a|ar|ame) {_VIDEO}|"
     r"(?:volve|vuelve|pasa) a (?:la )?pantalla normal", "salir de pantalla completa"),
    (rf"(?:adelant(?:a|ar|ame|alo|e)|avanz(?:a|ar|alo)|corre(?:lo)?)(?: {_VIDEO})?(?:{_POCO}|(?: {_TIEMPO})?)(?: (?:mas|hacia adelante|para adelante))?(?: (?:en )?{_VIDEO})?", "adelantar"),
    (rf"salt(?:a|ar|ate|ea|ear)(?: {_VIDEO})? {_TIEMPO}(?: (?:hacia|para) adelante)?", "adelantar"),
    (rf"{_TIEMPO} (?:mas )?(?:hacia |para )?adelante", "adelantar"),
    (rf"(?:retroced(?:e|er|elo)|rebobin(?:a|ar|alo)|atras(?:a|ar|alo))(?: {_VIDEO})?(?:{_POCO}|(?: {_TIEMPO})?)(?: (?:hacia |para )?atras)?(?: (?:en )?{_VIDEO})?", "atrasar"),
    (rf"(?:anda|salta|ve)(?: {_VIDEO})? {_TIEMPO} (?:hacia |para )?atras", "atrasar"),
    (rf"(?:volve|vuelve|volver|regresa)(?: {_VIDEO})? {_TIEMPO}(?: (?:hacia |para )?atras)?", "atrasar"),
    (rf"{_TIEMPO} (?:hacia |para )?atras", "atrasar"),
    (rf"(?:{_IR} )(?:{_VIDEO} )?(?:al?|en el|hasta el|desde el) minuto (?P<min>{_CUANTO})(?:(?P<m> y medio)|(?: (?:con|y) |:)(?P<seg>{_CUANTO})(?: segundos)?)?(?: (?:de(?:l)? )?{_VIDEO})?", "ir a"),
    (rf"{_IR} (?:{_VIDEO} )?(?:al?|en el|hasta el|desde el) (?P<reloj>\d{{1,2}}:\d\d(?::\d\d)?)(?: (?:de(?:l)? )?{_VIDEO})?", "ir a"),
    (rf"{_IR} (?:{_VIDEO} )?al? segundo (?P<solo>{_CUANTO})(?: (?:de(?:l)? )?{_VIDEO})?", "ir a"),
    (rf"(?:{_IR}(?: {_VIDEO})? )?(?:al?|desde el) (?:principio|comienzo|inicio)(?: (?:de(?:l)? )?{_VIDEO})?|(?:volve|vuelve) a (?:empezar|poner|arrancar) {_VIDEO}|(?:reinici(?:a|ar)|repeti|repite) {_VIDEO}|(?:empeza|empieza|arranca|pone|pon) (?:de nuevo {_VIDEO}|{_VIDEO} de nuevo)",
     "principio"),
    (r"(?:(?:pon(?:e|er|eme|me)?|pas(?:a|ar|ame)(?: de)?|salt(?:a|ar)|abr(?:i|e)|cambi(?:a|ar|ame)(?: de)?|quiero(?: ver)?|ver|dale|anda|ve) )?(?:(?:el |al |a el |a otro |otro )?(?:(?:siguiente|proximo) )?video(?: siguiente| que sigue)?)(?: (?:de|en) youtube)?", "siguiente"),
    (r"(?:(?:pon(?:e|eme|er|me)?|volve|vuelve|volver|regresa|abr(?:i|e)) )?(?:(?:el |al |a el )?(?:video anterior|anterior video|video de antes))|(?:(?:volve|vuelve|volver|regresa|anda|ve)(?: para atras| atras)? )?a (?:los resultados|la busqueda|la lista(?: de (?:videos|resultados))?|la pagina (?:anterior|de antes))|"
     r"pagina anterior|(?:volve|vuelve|volver|regresa) a la pagina (?:anterior|de antes)", "volver"),
    (rf"(?:{_PONLO}|pon(?:ele|le|emele)|prend(?:e|ele|eme)|agreg(?:a|ale)|quiero(?: ver(?:lo)?)?)(?: {_VIDEO})? (?:con )?(?:los |unos )?subtitulos(?: (?:al?|en|de(?:l)?) ?{_VIDEO})?", "poner subtitulos"),
    (rf"(?:sac(?:a|ar|ale|ame)|quit(?:a|ar|ale|ame)|desactiv(?:a|ar)|apag(?:a|ar)|{_PONLO})(?: {_VIDEO})? (?:los |sin (?:los )?)subtitulos(?: (?:al?|en|de(?:l)?) ?{_VIDEO})?", "sacar subtitulos")]
_CUAL = rf"{_ELEGIR} (?:el |la |al )?(?:(?P<o>{'|'.join(_ORDEN)})(?P<que> {_DE_LA_LISTA})?|(?P<que2>{_DE_LA_LISTA}) (?:numero |n )?(?P<num>\d{{1,2}}|{'|'.join(list(_N)[2:11])}))(?: (?:de (?:la lista|los resultados|la busqueda|(?:la pagina de )?youtube|google)|que (?:aparece|sale|encontraste|buscaste|se ve)))?"


def _valor(n):
    return float(n) if n.isdigit() else _N[n]


def en_pantalla(texto, pc, dije="", busco=None, viene=""):
    """(herramienta, argumentos) para lo que se está viendo: «pantalla completa», «adelantá 30 segundos», «abrí el segundo resultado». None si no es eso, o si no hay con qué.
    busco: lo que se buscó recién en el navegador, o None. viene: «video» o «lista» si eso lo abre la misma frase."""
    o = _sin_cortesia(texto)
    if not o or len(o) > 90 or "?" in texto and not re.match(r"\W*(?:me |pod|pued)", _llano(texto)):
        return None
    if g := _encaja(_CUAL, o):
        if not (g.get("que") or g.get("que2") or busco or viene == "lista") or _HAY_UNA_LISTA.search(dije) or not (viene or pc.con_resultados()):
            return None
        n = g.get("num")
        return "abrir_resultado", {"numero": int(_valor(_llano(n))) if n else next(i for x, i in _ORDEN.items() if re.fullmatch(x, _llano(g["o"])))}
    for patron, que in _EN_PANTALLA:
        g = _encaja(patron, o)
        if g is None:
            continue
        if que == "siguiente" and not re.search(r"siguiente|proximo|sigue|otro|(?:pas|cambi)\w+ de", _llano(o)) or not (viene or pc.con_youtube() or que == "volver" and pc.con_resultados()):
            return None
        return _manejar(que, {k: _llano(v) for k, v in g.items()})
    return None


_HAY_UNA_LISTA = re.compile(r"(?m)^\s*(?:2[.)]|[-*•]) ")  # «el segundo» puede ser de lo que acaba de contestar


def _manejar(que, g):
    args = {}
    if que in ("adelantar", "atrasar"):
        n = _valor(g["n"]) + 0.5 * ("m" in g) if "n" in g else 10
        args["segundos"] = round(n * {"s": 1, "m": 60, "h": 3600}[g.get("u", "s")[0]])
        if not 5 <= args["segundos"] <= 1800:
            return None
    elif que == "ir a":
        partes = [int(x) for x in g["reloj"].split(":")] if "reloj" in g else [0, _valor(g["solo"])] if "solo" in g else [_valor(g["min"]), _valor(g.get("seg", "cero")) + 30 * ("m" in g)]
        args["segundos"] = round(sum(x * 60 ** i for i, x in enumerate(reversed(partes))))
        if args["segundos"] > 36000:
            return None
    elif que == "principio":
        que, args["segundos"] = "ir a", 0
    return "controlar_youtube", {"accion": que, **args}


# ---------- La frase entera ----------

_LE_OFRECI = re.compile(r"¿Quieres que abra (.+), o buscas otra cosa\?\s*$")


def resolver(texto, pc, dije=""):
    """Una lista de (herramienta, argumentos) y de (None, respuesta), o None si hace falta pensar.
    pc: el módulo programas. dije: lo último que contestó ORION."""
    if (m := _LE_OFRECI.search(dije)) and (decision.si_o_no(texto) or re.fullmatch(r"(?:si )?abri(?:lo|la)|(?:si )?abre(?:lo|la)", _llano(_sin_cortesia(texto)))):
        return [("abrir_programa", {"nombre": m[1]})]
    if hecho := _word(texto, pc):
        return hecho
    if len(texto) > _MUY_LARGO:
        return None
    hecho = _frase(texto, pc)
    if hecho:
        return hecho
    # «Qué lindo día. Entrá a Brave y buscá gatos»: lo de antes no pide nada.
    frases = [x for x in re.split(r"(?<=[.!?;])\s+", texto.strip()) if re.search(r"\w", x)]
    if len(frases) < 2 or any("?" in x or ordenes._DEPENDE.search(_llano(x.replace("sí", ""))) or any(decision._VERBO.match(ordenes._limpio(y)) for y in re.split(r"[,;]| y ", x)) for x in frases[:-1]):
        return None
    return _frase(frases[-1], pc)


def _frase(texto, pc):
    o = _sin_cortesia(texto)
    if not o:
        return None
    va, hechas = _Va(), []
    viene = ""  # qué va a haber en la pantalla cuando se haga lo de antes
    partes, desde = [], 0
    for m in _CORTE.finditer(_llano(o)):
        partes.append(o[desde:m.start()])
        desde = m.end()
    partes = [p for p in (_sin_cortesia(x) for x in (*partes, o[desde:])) if p]
    if len(partes) > 5:
        return None
    for n, parte in enumerate(partes):
        hay_mas, antes = n + 1 < len(partes), va.falta
        busco = va.busco
        if hechas and (hecho := en_pantalla(parte, pc, viene=viene)):
            hechas.append(hecho)
            viene = "video" if hecho[0] == "abrir_resultado" else viene
            continue
        hecho = _buscar(parte, va) or _poner(parte, va)
        if hecho is None:
            hecho = _abrir(parte, va, pc, hay_mas)
            if antes and va.falta != antes and not (antes[0] == "programa" and va.falta and va.falta[0] == "sitio"):  # «abrí Brave, agarrá YouTube…» es una cosa sola
                pendiente, va.falta = va.falta, antes
                hechas += _lo_que_falta(va, pc)
                va.falta = pendiente
        if hecho is None:
            if len(partes) == 1:
                return _varios(parte, pc)
            hechas += _lo_que_falta(va, pc)
            hecho = _otra(parte, pc)
            if hecho is None:
                return None
        elif hecho and hecho[0] == "reproducir" and busco and hechas and hechas[-1][0] == "abrir_web":
            hechas.pop()  # «buscá a Queen y poné una»: con el video alcanza, sin abrir también la búsqueda
        if hecho:
            hechas.append(hecho)
            viene = "video" if hecho[0] == "reproducir" else "lista" if hecho[0] == "abrir_web" and va.busco and va.sitio and va.sitio.nombre in ("YouTube", "Google") else viene
    return hechas + _lo_que_falta(va, pc) or None


def _varios(parte, pc):
    """«Abrí Instagram y TikTok»: el mismo verbo para todos. Si uno no se sabe cuál es, no se hace ninguno."""
    g = _encaja(rf"{_ABRE}[\s,:]+(?P<q>.+)", parte)
    cuales = re.split(r"\s*,\s*(?:y\s+)?|\s+[ye]\s+", g["q"]) if g else []
    if not 1 < len(cuales) < 6:
        return None
    hechas = []
    for x in cuales:
        uno = ordenes._una(ordenes._limpio(f"abrí {x}"), pc, "")[0]
        uno = [uno] if uno else _frase(f"abrí {x}", pc)
        if not uno:
            return None
        hechas += uno
    return hechas


def _otra(parte, pc):
    """Una parte que no es de un sitio: «…y cerrá Discord», «…y subí el volumen»."""
    hecho, _ = ordenes._una(ordenes._limpio(parte), pc, "")
    hecho = hecho or decision.rapida(parte)
    return hecho if hecho and hecho[0] in ("abrir_programa", "cerrar_programa", "acomodar_ventana", "control_multimedia", "poner_volumen") else None


def sola(texto, pc):
    """(herramienta, argumentos) si es una sola acción: para los pasos de una rutina."""
    hecho = resolver(texto, pc)
    return hecho[0] if hecho and len(hecho) == 1 and hecho[0][0] else None


# ---------- Contarlo ----------

def busco(url):
    """(el sitio, lo que se buscó) de una dirección de las de acá. («», «») si es otra."""
    for s in _TODOS:
        antes, _, _ = s.buscar.partition("{}")
        if antes and url.startswith(antes):
            resto = url[len(antes):]
            return s.nombre, unquote(resto.replace("+", " ") if "={}" in s.buscar else resto)
    if m := re.match(r"https://\w+\.wikipedia\.org/w/index\.php\?", url):
        return "Wikipedia", parse_qs(urlsplit(url).query).get("search", [""])[0]
    return next((s.nombre for s in _TODOS if url == s.inicio), ""), ""


def contar(herramienta, args):
    """Lo que hizo, para seguir después de «Listo, »."""
    if herramienta == "reproducir":
        return f"puse «{args['que']}»"
    if herramienta == "abrir_web":
        donde, que = busco(args["url"])
        return f"busqué «{que}» en {donde}" if que else f"abrí {donde or urlsplit(args['url']).hostname.removeprefix('www.')}"
    if herramienta == "abrir_resultado":
        return f"abrí el resultado {args['numero']}"
    if herramienta == "controlar_youtube":
        return {"pantalla completa": "lo puse en pantalla completa", "salir de pantalla completa": "salí de la pantalla completa", "adelantar": "adelanté el video", "atrasar": "atrasé el video", "ir a": "fui a ese momento",
                "siguiente": "puse el que sigue", "volver": "volví atrás", "poner subtitulos": "puse los subtítulos", "sacar subtitulos": "saqué los subtítulos"}[args["accion"]]
    if herramienta == "abrir_archivo":
        return f"abrí {args['ruta']}"
    if herramienta == "crear_word":
        return "creé el documento de Word"
    return "lo escribí en Word" if herramienta == "escribir_texto" else ""
