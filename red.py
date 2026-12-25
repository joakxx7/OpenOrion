"""Conexiones. En las de internet, la confianza en cada sitio la decide Windows, que además se trae solo los certificados
que le falten: a una PC recién instalada le faltan varios. Las de esta PC nunca pasan por un proxy."""

import errno
import functools
import gzip
import http.client
import ipaddress
import json
import queue
import selectors
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

import truststore

AGENTE = "asistente-personal/2.0"   # cómo se presenta: sin datos del usuario ni disfraces
_PASAJEROS = {408, 425, 429, 500, 502, 503, 504}


class SinRed(OSError):
    """No se pudo traer algo de internet. pasajero: si puede salir bien más tarde."""

    def __init__(self, motivo, codigo=0, pasajero=False):
        super().__init__(motivo)
        self.codigo, self.pasajero = codigo, pasajero

    def __str__(self):
        return self.args[0]


@functools.cache
def _contexto():
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


def abridor(*extras):
    return urllib.request.build_opener(urllib.request.HTTPSHandler(context=_contexto()), *extras)


def abrir(pedido, espera=15):
    return abridor().open(pedido, timeout=espera)


_local = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def en_esta_pc(pedido, espera=8):
    return _local.open(pedido, timeout=espera)


# ---------- Leer de internet, con reintentos ----------

_ES_INTERNA = "esa dirección es de tu red interna: no la leo"


def _interna(ip):
    return not ipaddress.ip_address(ip.partition("%")[0]).is_global


def solo_internet(url):
    """Una página no puede usar a ORION para espiar el módem u otros aparatos de la casa."""
    partes = urllib.parse.urlsplit(url)
    if partes.scheme not in ("http", "https") or not partes.hostname:
        raise ValueError("esa dirección no es de una página web")
    _lugares(partes.hostname, partes.port or 443)


def _lugares(sitio, puerto):
    """A qué direcciones lleva ese nombre, si todas son de internet."""
    for intento in range(3):  # con mala conexión también se pierden las consultas de nombres
        try:
            lugares = socket.getaddrinfo(sitio, puerto, type=socket.SOCK_STREAM)
            break
        except (OSError, UnicodeError) as e:
            if intento == 2:
                raise _explicado(e, sitio) from None
            time.sleep(0.4)
    if any(_interna(lugar[0]) for *_, lugar in lugares):
        raise ValueError(_ES_INTERNA)
    return lugares


def conectar(sitio, puerto, espera=20):
    """Una conexión con un sitio de internet, a la misma dirección que se comprobó: un nombre puede cambiar de dueño en un segundo.

    Si la primera se demora, larga otra a la par y se queda con la que conteste antes.
    """
    faltan = sorted(_lugares(sitio, puerto), key=lambda x: x[0] != socket.AF_INET)  # IPv6 a veces figura y no anda
    faltan, falla = [*faltan, faltan[0]], TimeoutError("tardó demasiado")
    fin, proximo = time.monotonic() + espera, 0
    with selectors.DefaultSelector() as probando:
        try:
            while (faltan or probando.get_map()) and time.monotonic() < fin:
                if faltan and time.monotonic() >= proximo:
                    familia, tipo, protocolo, _, lugar = faltan.pop(0)
                    s = socket.socket(familia, tipo, protocolo)
                    s.setblocking(False)
                    codigo = s.connect_ex(lugar)
                    if codigo in (0, errno.WSAEWOULDBLOCK):
                        probando.register(s, selectors.EVENT_WRITE)
                        proximo = time.monotonic() + 0.5
                    else:
                        s.close()
                        falla = OSError(codigo, "no se pudo conectar")
                for clave, _ in probando.select(0.05) if probando.get_map() else ():
                    s = clave.fileobj
                    probando.unregister(s)
                    codigo = s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                    if not codigo:
                        s.settimeout(espera)
                        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                        return s
                    s.close()
                    falla, proximo = OSError(codigo, "no se pudo conectar"), 0
        finally:
            for clave in list(probando.get_map().values()):
                clave.fileobj.close()
    raise falla


def _afuera(clase):
    class Conexion(clase):
        def __init__(self, *datos, **mas):
            super().__init__(*datos, **mas)
            self._create_connection = lambda lugar, espera, *_: conectar(*lugar, espera)
    return Conexion


class _HttpAfuera(urllib.request.HTTPHandler):
    def http_open(self, pedido):
        return self.do_open(_afuera(http.client.HTTPConnection), pedido)


class _HttpsAfuera(urllib.request.HTTPSHandler):
    def https_open(self, pedido):
        return self.do_open(_afuera(http.client.HTTPSConnection), pedido, context=self._context)


class _SinRedInterna(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, pedido, *resto):
        nuevo = super().redirect_request(pedido, *resto)
        if nuevo:
            solo_internet(nuevo.full_url)
        return nuevo


def descargar(pedido, espera=30, saltos=_SinRedInterna):
    """Abre un archivo de internet para leerlo de a poco. Nunca uno de la red interna. pedido: su dirección, o un Request. saltos: qué hacer si manda a otra dirección."""
    pedido = pedido if isinstance(pedido, urllib.request.Request) else urllib.request.Request(pedido, headers={"User-Agent": AGENTE})
    solo_internet(pedido.full_url)
    extras = [saltos]
    if not urllib.request.getproxies():  # con un proxy, la conexión es con él
        extras += [_HttpAfuera(), _HttpsAfuera(context=_contexto())]
    return abridor(*extras).open(pedido, timeout=espera)


def _una_vez(url, cabeceras, datos, espera, maximo, publica):
    pedido = urllib.request.Request(url, datos, {"User-Agent": AGENTE, "Accept-Encoding": "gzip", **cabeceras})
    with descargar(pedido, espera) if publica else abrir(pedido, espera) as r:
        cuerpo = r.read(maximo)
        if r.headers.get("Content-Encoding") == "gzip":
            cuerpo = zlib.decompressobj(31).decompress(cuerpo, maximo * 4)
        return r.headers, cuerpo, r.url


def traer(url, cabeceras=None, datos=None, espera=25, maximo=3_000_000, publica=True, trabajo=None, intentos=3, cada=4):
    """Lee algo de internet. Devuelve (cabeceras, cuerpo, dirección final). Solo para consultas que se pueden repetir.

    Si a los pocos segundos no contestó, larga otro intento a la par: con una conexión que pierde datos, el segundo
    suele llegar antes. publica: no permitir direcciones de la red interna.
    """
    sitio, respuestas = urllib.parse.urlsplit(url).hostname or url, queue.Queue()

    def intentar():
        try:
            respuestas.put(_una_vez(url, cabeceras or {}, datos, espera, maximo, publica))
        except Exception as e:
            respuestas.put(e)
    limite, lanzados, fallas, proximo = time.monotonic() + espera, 0, [], 0
    while True:
        ahora = time.monotonic()
        if lanzados < intentos and ahora >= proximo:
            threading.Thread(target=intentar, daemon=True, name="internet").start()
            lanzados, proximo = lanzados + 1, ahora + cada
        try:
            r = respuestas.get(timeout=0.15)
        except queue.Empty:
            if trabajo:
                trabajo.comprobar()
            if ahora > limite:
                raise fallas[-1] if fallas else SinRed(f"{sitio} tardó demasiado en contestar", pasajero=True) from None
            continue
        if not isinstance(r, Exception):
            return r
        if isinstance(r, ValueError):
            raise r
        fallas.append(_explicado(r, sitio))
        if not fallas[-1].pasajero or len(fallas) == intentos:
            raise fallas[-1]
        proximo = min(proximo, ahora + 1.5 * len(fallas))  # falló enseguida: un respiro y otra vez


def traer_json(url, cabeceras=None, cuerpo=None, **opciones):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    _, crudo, _ = traer(url, {"Content-Type": "application/json", **(cabeceras or {})}, datos, **opciones)
    try:
        return json.loads(crudo)
    except ValueError:
        raise SinRed(f"{urllib.parse.urlsplit(url).hostname} contestó algo que no se entiende", pasajero=True) from None


def _explicado(e, sitio):
    if isinstance(e, SinRed):
        return e
    if isinstance(e, urllib.error.HTTPError):
        e.close()
        motivo = {401: "pide iniciar sesión", 403: "no me deja entrar", 404: "dice que esa página no existe",
                  410: "dice que esa página ya no existe", 429: "pide que espere: recibió demasiadas consultas"}.get(
            e.code, f"tiene un problema (error {e.code})")
        return SinRed(f"{sitio} {motivo}", e.code, e.code in _PASAJEROS)
    causa = getattr(e, "reason", e)
    if isinstance(causa, socket.gaierror):
        return SinRed("no hay conexión a internet" if not hay_internet() else f"no encuentro el sitio {sitio}", pasajero=False)
    if isinstance(causa, ssl.SSLCertVerificationError):
        return SinRed(f"el certificado de seguridad de {sitio} no es válido: no entro")
    if isinstance(causa, (TimeoutError, ConnectionError, ssl.SSLError, http.client.HTTPException, gzip.BadGzipFile, zlib.error, OSError)):
        return SinRed(f"{sitio} tardó demasiado en contestar" if isinstance(causa, TimeoutError)
                      else f"se cortó la conexión con {sitio}", pasajero=True)
    return SinRed(f"no pude leer {sitio}: {e}")


def hay_internet():
    """Si se llega a algún servidor de nombres conocido. No manda datos."""
    for lugar in ("1.1.1.1", "8.8.8.8"):
        for _ in range(2):  # un paquete perdido no es estar sin internet
            try:
                socket.create_connection((lugar, 53), 1.5).close()
                return True
            except OSError:
                continue
    return False


def segun_llegan(funciones, trabajo=None, limite=40):
    """Corre varias consultas juntas y entrega (número, resultado) a medida que terminan. Si una falla, entrega su error."""
    listas = queue.Queue()

    def correr(n, f):
        try:
            listas.put((n, f()))
        except Exception as e:
            listas.put((n, e))
    for n, f in enumerate(funciones):
        threading.Thread(target=correr, args=(n, f), daemon=True, name="internet").start()
    fin, faltan = time.monotonic() + limite, set(range(len(funciones)))
    while faltan:
        try:
            n, r = listas.get(timeout=0.15)
        except queue.Empty:
            if trabajo:
                trabajo.comprobar()
            if time.monotonic() > fin:
                yield from ((n, SinRed("tardó demasiado", pasajero=True)) for n in sorted(faltan))
                return
            continue
        faltan.discard(n)
        yield n, r


def a_la_vez(funciones, trabajo=None, limite=40):
    """Lo mismo, pero espera a todas y devuelve los resultados en orden."""
    return [r for _, r in sorted(segun_llegan(funciones, trabajo, limite), key=lambda x: x[0])]
