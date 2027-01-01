"""El video de YouTube y la lista de resultados que se ven en el navegador.

Se les habla por su control, sin mover el mouse ni traer la ventana adelante: el usuario puede seguir escribiendo en otra. Los botones se
reconocen por su nombre interno, que es igual en todos los idiomas. Las teclas le llegan solo al video, y solo si tiene él el teclado de esa página.
"""

import ctypes
import re
import time

import comtypes.client

from memoria import normal
from windows import controles, ventanas

U = controles.U
_uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
_uia.ConnectionTimeout, _uia.TransactionTimeout = 3000, 6000
_uia.AutoSetFocus = False  # si no, para apretar un botón trae esa ventana adelante
_TODO = _uia.CreateTrueCondition()
_LEIDO = _uia.CreateCacheRequest()  # todo junto: pedir de a una cosa son miles de idas y vueltas
for _p in (U.UIA_ClassNamePropertyId, U.UIA_AutomationIdPropertyId, U.UIA_NamePropertyId):
    _LEIDO.AddProperty(_p)
_Y_MAS = r" (?:y|and|e) (?:mais )?\d+ (?:p[áa]ginas?|more pages?|pesta[ñn]as?|guias?)(?: m[áa]s)?"  # lo agrega Edge si hay otras pestañas
_ATRAS = 1 << 16  # el «atrás» de los teclados multimedia
_TITULOS = {"video-title", "video-title-link"}
_CUANTO_DURA = re.compile(r"(?: \d+ (?:horas?|minutos?|segundos?|hours?|minutes?|seconds?)\b(?:,| y| e| and)?){1,3}$")
_NO_TIENE = re.compile(r"no disponib|unavailable|not available|indisponi")
_ANUNCIOS = {"tads", "tadsb", "bottomads", "taw"}


_NO_HAY = "no veo ningún video de YouTube en esa ventana"


class SinVideo(ValueError):
    pass


def _video(hwnd):
    """El reproductor. Con el segundo intento: el navegador arma la lista de controles recién cuando alguien la pide."""
    condicion = _uia.CreatePropertyCondition(U.UIA_AutomationIdPropertyId, "movie_player")
    for espera in (0.6, 1.5, 0):
        e = _uia.ElementFromHandle(hwnd).FindFirst(U.TreeScope_Descendants, condicion)
        if e:
            return e
        time.sleep(espera)
    raise SinVideo(_NO_HAY)


def _boton(hwnd, clase):
    hay = _video(hwnd).FindAllBuildCache(U.TreeScope_Descendants, _TODO, _LEIDO)
    return next((e for e in map(hay.GetElement, range(hay.Length)) if clase in (e.CachedClassName or "").split()), None)


def _apretar(elemento):
    p = controles._patron(elemento, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
    if not p:
        raise RuntimeError("ese botón no se deja usar desde afuera")
    controles._con_limite(p.Invoke)


def _barra(hwnd):
    """(por dónde va, cuánto dura, si es un anuncio), en segundos. Mientras los controles están escondidos, por dónde va queda viejo."""
    b = _boton(hwnd, "ytp-progress-bar")
    p = b and controles._patron(b, U.UIA_RangeValuePatternId, U.IUIAutomationRangeValuePattern)
    if not p:  # en la lista de resultados puede quedar uno escondido, sin nada adentro
        raise SinVideo(_NO_HAY)
    return p.CurrentValue, p.CurrentMaximum, bool(p.CurrentIsReadOnly)


def _pagina(hwnd):
    """La parte de la ventana que recibe las teclas de la página."""
    halladas = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cada(h, _):
        if ventanas._clase(h) == "Chrome_RenderWidgetHostHWND" and ventanas.user32.IsWindowVisible(ctypes.c_void_p(h)):
            halladas.append(h)
        return True
    ctypes.windll.user32.EnumChildWindows(ctypes.c_void_p(hwnd), cada, None)
    if not halladas:
        raise RuntimeError("ese navegador no deja manejar el video desde afuera")
    return halladas[0]


def _teclas(hwnd, codigo, veces=1):
    """Una tecla suelta, directo al video. Si el teclado de la página está en otro lado, no manda nada: podría escribirse en un comentario."""
    v = _video(hwnd)
    if not v.CurrentHasKeyboardFocus:
        v.SetFocus()
    if not ventanas._hasta(lambda: v.CurrentHasKeyboardFocus, 1):
        raise RuntimeError("el video no tomó el teclado, así que no le mandé nada")
    a, mandar = _pagina(hwnd), ctypes.windll.user32.PostMessageW
    marca = 1 | ctypes.windll.user32.MapVirtualKeyW(codigo, 0) << 16
    for _ in range(veces):
        mandar(ctypes.c_void_p(a), 0x100, codigo, marca)
        mandar(ctypes.c_void_p(a), 0x101, codigo, marca | 0xC0000000)
        time.sleep(0.04)


def _saltar(hwnd, segundos):
    """De a 10 y de a 5, como las teclas del propio YouTube."""
    pasos = round(abs(segundos) / 5)
    if pasos // 2:
        _teclas(hwnd, ord("L" if segundos > 0 else "J"), pasos // 2)
    if pasos % 2:
        _teclas(hwnd, 0x27 if segundos > 0 else 0x25)


def _quieta(hwnd, listo):
    """Por dónde quedó el video, cuando la barra lo muestra. None si no se pudo ver."""
    fin, antes = time.monotonic() + 2.5, -99
    while time.monotonic() < fin:
        time.sleep(0.25)
        va = _barra(hwnd)[0]
        if listo(va) and abs(va - antes) <= 1:  # ya no salta
            return va
        antes = va
    return None


def _sin_anuncio(hwnd):
    va, dura, anuncio = _barra(hwnd)
    if anuncio:
        raise SinVideo("está pasando un anuncio, y hasta que termine YouTube no deja moverse por el video")
    return va, dura


def mover(hwnd, segundos):
    """Adelanta, o vuelve atrás si es negativo. Devuelve por dónde quedó, o None si no se pudo ver."""
    antes, _ = _sin_anuncio(hwnd)
    _saltar(hwnd, segundos)
    return _quieta(hwnd, lambda va: va != antes)


def ir_a(hwnd, segundo):
    """A ese segundo, con 5 de margen: un número lleva a una décima parte del video, y de ahí se corre lo que falta."""
    antes, dura = _sin_anuncio(hwnd)
    if segundo and dura and segundo >= dura:
        raise SinVideo(f"ese video dura {reloj(dura)}")
    decima = min(9, int(segundo * 10 / dura)) if dura else 0
    _teclas(hwnd, ord("0") + decima)
    time.sleep(0.2)
    _saltar(hwnd, segundo - decima * dura / 10)
    return _quieta(hwnd, lambda va: abs(va - segundo) <= 8)


def reloj(s):
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def en_grande(hwnd):
    """Si ocupa toda la pantalla: Windows le saca el título a la ventana."""
    return not ctypes.windll.user32.GetWindowLongW(ctypes.c_void_p(hwnd), -16) & 0xC00000


def pantalla_completa(hwnd, si):
    """Devuelve (si quedó así, si ya estaba así)."""
    if en_grande(hwnd) == si:
        return True, True
    b = _boton(hwnd, "ytp-fullscreen-button")
    if not b:
        raise SinVideo(_NO_HAY)
    _apretar(b)
    return ventanas._hasta(lambda: en_grande(hwnd) == si, 3), False


def _con_subtitulos(hwnd):
    """(cómo cambiarlos, si se ven, si dice que no hay)."""
    b = _boton(hwnd, "ytp-subtitles-button")
    p = b and controles._patron(b, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    return p, bool(p and p.CurrentToggleState == 1), bool(b and _NO_TIENE.search(normal(b.CachedName or "")))


def subtitulos(hwnd, si):
    """Devuelve (si quedó así, si ya estaba así)."""
    _sin_anuncio(hwnd)
    for vez in range(3):
        p, se_ven, no_hay = _con_subtitulos(hwnd)
        if not p or no_hay and vez:
            break
        if se_ven == si and not no_hay:
            return True, not vez
        # Con los controles escondidos puede decir que no hay aunque haya: se sabe recién al tocarlo.
        controles._con_limite(p.Toggle)
        ventanas._hasta(lambda: (e := _con_subtitulos(hwnd))[1] != se_ven and not e[2], 1.5)
    if not p or no_hay:
        raise SinVideo("ese video no tiene subtítulos")
    return False, False


def enlaces(hwnd):
    """[(título, enlace)] de los videos de YouTube o los resultados de Google que muestra la página, en orden y sin los anuncios."""
    for espera in (0.6, 1.5, 0):
        lista = _enlaces(hwnd)
        if lista:
            return lista
        time.sleep(espera)
    return []


def _enlaces(hwnd):
    caminar, videos, paginas, otros = _uia.ControlViewWalker, [], [], []
    condicion = _uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_HyperlinkControlTypeId)
    hay = _uia.ElementFromHandle(hwnd).FindAllBuildCache(U.TreeScope_Descendants, condicion, _LEIDO)
    for e in map(hay.GetElement, range(min(hay.Length, 1500))):
        nombre = " ".join((e.CachedName or "").split())
        if not nombre:
            continue
        if e.CachedAutomationId in _TITULOS or "ytLockupMetadataViewModelTitle" in (e.CachedClassName or "").split():
            videos.append((_CUANTO_DURA.sub("", nombre), e))
            continue
        try:  # un resultado de Google: el enlace que lleva un título adentro. Los que además dicen su dirección son los comunes; los otros, recuadros
            hijo = caminar.GetFirstChildElement(e)
            if hijo and hijo.GetCurrentPropertyValue(U.UIA_AriaRolePropertyId) == "heading" and not _de_un_anuncio(e, caminar):
                (paginas if "://" in nombre else otros).append((" ".join((hijo.CurrentName or "").split()) or nombre, e))
        except controles.Error:
            pass  # la página lo cambió justo ahora
    return videos or paginas or otros


def _de_un_anuncio(e, caminar):
    for _ in range(14):
        e = caminar.GetParentElement(e)
        if not e or e.CurrentControlType == U.UIA_DocumentControlTypeId:
            return False
        if e.CurrentAutomationId in _ANUNCIOS:
            return True
    return False


def seguir(hwnd, enlace):
    """Aprieta uno de esos enlaces. Devuelve cómo se llama la página nueva, o '' si no cambió."""
    antes = ventanas.titulo_de(hwnd)
    _apretar(enlace)
    return _cambio(hwnd, antes)


def _cambio(hwnd, antes, segundos=8):
    """El título nuevo, cuando ya no cambia: mientras carga, pasa por otros."""
    fin, visto, desde = time.monotonic() + segundos, antes, time.monotonic()
    while time.monotonic() < fin:
        ahora = ventanas.titulo_de(hwnd)
        if ahora != visto:
            visto, desde = ahora, time.monotonic()
        if visto != antes and time.monotonic() - desde > 0.5 and sin_navegador(visto) not in ("", "YouTube"):
            break
        time.sleep(0.1)
    return visto if visto != antes else ""


def siguiente(hwnd):
    """El que sigue en la lista o, si no hay una lista, el primero de los recomendados."""
    _barra(hwnd)
    b, antes = _boton(hwnd, "ytp-next-button"), ventanas.titulo_de(hwnd)
    if b:
        _apretar(b)
    else:
        hay = enlaces(hwnd)
        if not hay:
            raise SinVideo("YouTube no muestra cuál es el que sigue")
        _apretar(hay[0][1])
    return _cambio(hwnd, antes)


def volver(hwnd):
    """A la página de antes. Devuelve cómo se llama, o '' si no había."""
    antes = ventanas.titulo_de(hwnd)
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x319, ctypes.c_void_p(hwnd), _ATRAS)
    return _cambio(hwnd, antes, 5)


def sin_navegador(titulo):
    """«Receta de pan», de «Receta de pan - YouTube - Perfil 1: Microsoft Edge»."""
    titulo = re.sub(r"[\u200b\u200e]", "", titulo)
    titulo = re.sub(r"^\(\d+\) ", "", titulo)
    titulo = re.sub(r" [-–—] (?:[^-–—]+: )?(?:Microsoft\s+Edge|Google Chrome|Brave|Opera|Vivaldi|Mozilla Firefox|Chromium)$", "", titulo)
    titulo = re.sub(rf"{_Y_MAS}$", "", titulo)
    return re.sub(r" - YouTube$", "", titulo).strip()


def es_youtube(titulo):
    """Si el título es de una página de YouTube: «Receta de pan - YouTube y 3 páginas más - Microsoft Edge»."""
    return bool(re.search(rf"(?:^|^\(\d+\) | - )YouTube(?:{_Y_MAS})?(?: [-–—] |$)", titulo))
