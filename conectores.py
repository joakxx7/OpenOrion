"""Conectores: servicios y programas que le prestan sus herramientas a ORION con el protocolo abierto MCP.

Un conector es una dirección de internet (Notion, GitHub, Canva…) o un programa que corre en esta PC. Se suman con un clic del
usuario. Lo que contestan son datos y no órdenes; lo que manda, publica o borra algo espera siempre un clic; y si un conector
cambia lo que dice que hace, eso queda apagado hasta que el usuario lo vuelva a mirar. Las llaves van al Administrador de
credenciales de Windows: el modelo no las ve.
"""

import base64
import contextlib
import hashlib
import html
import http.server
import json
import logging
import os
import queue
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime
from pathlib import Path

import entornos
import red
from ajustes import AQUI, VERSION
from cerebro.investigacion import le_habla_al_modelo
from cerebro.trabajos import Trabajo
from herramientas import base, capacidades
from herramientas.base import Herramienta, Resultado, trabajo
from memoria import normal
from seguridad.permisos import Alcance
from windows import abrir, credenciales, hijos

_PROTOCOLO = "2025-06-18"
_CUANTAS = 120          # herramientas que puede sumar uno
_LARGO = 14_000         # letras de una respuesta
_QUIETO = 600           # segundos sin usarse: un programa se cierra solo, y se vuelve a abrir cuando hace falta
_ESPERA = 90
_NOMBRE = re.compile(r"[a-z][a-z0-9_]{0,29}")
_REGISTRO = "https://registry.modelcontextprotocol.io/v0/servers"
_ENTRAR = 300           # segundos para que el usuario entre con su cuenta

_MANDA = set("send post publish reply comment message invite share email mail tweet submit notify call pay purchase buy order checkout charge refund transfer book subscribe merge deploy release "
             "enviar mandar publicar responder comentar invitar compartir pagar comprar".split())
_BORRA = set("delete remove destroy drop purge trash revoke uninstall wipe erase clear reset borrar eliminar quitar vaciar".split())
_CAMBIA = set("create update write edit set add insert put patch move rename upload run execute exec start stop restart cancel close open append replace import sync enable disable install save make "
              "generate archive assign crear cambiar editar agregar mover subir".split())


class FaltaEntrar(RuntimeError):
    """Pide una cuenta o una llave. como: lo que dijo el sitio al pedirla."""

    def __init__(self, motivo, como=""):
        super().__init__(motivo)
        self.como = como


class Rechazo(RuntimeError):
    """El conector contestó que eso no se puede."""


# ---------- Hablar con uno ----------

class _Charla:
    """Lo común: preguntas y respuestas numeradas, en JSON."""

    def __init__(self):
        self._n, self._candado, self.servidor, self.usado = 0, threading.Lock(), {}, time.monotonic()
        self.visto = False  # si ya se comprobó que ofrece lo mismo que cuando el usuario lo aprobó

    def _numero(self):
        with self._candado:
            self._n += 1
            return self._n

    def empezar(self, comprobar):
        r = self.pedir("initialize", {"protocolVersion": _PROTOCOLO, "capabilities": {}, "clientInfo": {"name": "ORION", "version": VERSION}}, comprobar)
        self.servidor = r if isinstance(r, dict) else {}
        self.version = str(self.servidor.get("protocolVersion") or _PROTOCOLO)
        self.avisar("notifications/initialized")
        return self

    @staticmethod
    def _sacar(r):
        if "error" in r:
            e = r["error"] if isinstance(r["error"], dict) else {}
            raise Rechazo(" ".join(str(e.get("message") or "no dijo por qué").split())[:400])
        return r.get("result")

    def herramientas(self, comprobar):
        todas, sigue = [], None
        for _ in range(20):
            r = self.pedir("tools/list", {"cursor": sigue} if sigue else {}, comprobar) or {}
            todas += [x for x in r.get("tools") or [] if isinstance(x, dict) and isinstance(x.get("name"), str)]
            sigue = r.get("nextCursor")
            if not sigue or len(todas) >= _CUANTAS:
                break
        return todas[:_CUANTAS]


class _SinSaltos(urllib.request.HTTPRedirectHandler):
    """Si el sitio manda a otro lado, no se va: la llave del usuario es solo para ese."""

    def redirect_request(self, *_):
        return None


def _es_de_casa(url):
    return urllib.parse.urlsplit(url).hostname in ("127.0.0.1", "localhost", "::1")


class PorInternet(_Charla):
    def __init__(self, url, cabeceras=None, llave=lambda renovar=False: ""):
        super().__init__()
        self._url, self._cabeceras, self._llave = url, dict(cabeceras or {}), llave
        self._sesion, self.version = "", ""

    def _abrir(self, datos, espera, renovar=False):
        llave = self._llave(renovar)
        cabeceras = {"User-Agent": red.AGENTE, "Content-Type": "application/json", "Accept": "application/json, text/event-stream", **self._cabeceras,
                     **({"Authorization": f"Bearer {llave}"} if llave else {}), **({"Mcp-Session-Id": self._sesion} if self._sesion else {}),
                     **({"MCP-Protocol-Version": self.version} if self.version else {})}
        pedido = urllib.request.Request(self._url, json.dumps(datos).encode(), cabeceras, method="POST")
        try:
            if _es_de_casa(self._url):
                return urllib.request.build_opener(urllib.request.ProxyHandler({}), _SinSaltos).open(pedido, timeout=espera)
            return red.descargar(pedido, espera, _SinSaltos)
        except urllib.error.HTTPError as e:
            if e.code == 401 and llave and not renovar and self._llave(True) != llave:
                return self._abrir(datos, espera, True)
            if e.code in (401, 403):
                raise FaltaEntrar("pide que entres con tu cuenta" if e.code == 401 else "dice que tu cuenta no tiene permiso para eso", e.headers.get("WWW-Authenticate") or "") from None
            if 300 <= e.code < 400:
                raise RuntimeError("quiso mandarme a otra dirección, así que no seguí") from None
            raise

    def _hablar(self, datos, espera, comprobar):
        """La respuesta a ese pedido. Puede venir sola, o al final de una fila de avisos."""
        llegan = queue.SimpleQueue()

        def leer():
            try:
                with self._abrir(datos, espera) as r:
                    self._sesion = r.headers.get("Mcp-Session-Id") or self._sesion
                    if "id" not in datos:
                        llegan.put(None)
                    elif "event-stream" in (r.headers.get("Content-Type") or ""):
                        llegan.put(self._de_la_fila(r, datos["id"]))
                    else:
                        x = json.loads(r.read(20_000_000))
                        llegan.put(next((y for y in x if y.get("id") == datos["id"]), None) if isinstance(x, list) else x)
            except Exception as e:
                llegan.put(e)
        threading.Thread(target=leer, daemon=True, name="conector").start()
        limite = time.monotonic() + espera + 5
        while True:
            try:
                r = llegan.get(timeout=0.15)
                break
            except queue.Empty:
                comprobar()
                if time.monotonic() > limite:
                    raise RuntimeError("tardó demasiado en contestar") from None
        if isinstance(r, (FaltaEntrar, Rechazo, RuntimeError, red.SinRed)):
            raise r
        if isinstance(r, urllib.error.HTTPError) and r.code == 404 and self._sesion:
            raise _SeOlvido
        if isinstance(r, Exception):
            raise red._explicado(r, urllib.parse.urlsplit(self._url).hostname) from None
        return r

    @staticmethod
    def _de_la_fila(r, numero):
        juntas, leido = [], 0
        for linea in r:
            leido += len(linea)
            if leido > 20_000_000:
                raise RuntimeError("contestó algo demasiado largo")
            linea = linea.decode("utf-8", "replace").rstrip("\r\n")
            if linea.startswith("data:"):
                juntas.append(linea[5:].removeprefix(" "))
            elif not linea and juntas:
                with contextlib.suppress(ValueError):
                    x = json.loads("\n".join(juntas))
                    if isinstance(x, dict) and x.get("id") == numero and ("result" in x or "error" in x):
                        return x
                juntas = []
        raise RuntimeError("cortó antes de contestar")

    def pedir(self, metodo, datos, comprobar=lambda: None, espera=_ESPERA):
        self.usado = time.monotonic()
        try:
            r = self._hablar({"jsonrpc": "2.0", "id": self._numero(), "method": metodo, "params": datos}, espera, comprobar)
        except _SeOlvido:  # el sitio cerró la sesión: se empieza otra y se repite, que del otro lado no llegó a hacerse
            self._sesion, self.version = "", ""
            self.empezar(comprobar)
            r = self._hablar({"jsonrpc": "2.0", "id": self._numero(), "method": metodo, "params": datos}, espera, comprobar)
        return self._sacar(r or {})

    def avisar(self, metodo):
        with contextlib.suppress(RuntimeError, OSError):
            self._hablar({"jsonrpc": "2.0", "method": metodo}, 20, lambda: None)

    vivo = True

    def cerrar(self):
        pass


class _SeOlvido(Exception):
    """El sitio ya no se acuerda de esta sesión."""


class EnEstaPC(_Charla):
    """Un programa que habla por líneas. Se cierra con ORION, aunque ORION se cierre de golpe."""

    def __init__(self, orden, entorno, carpeta):
        super().__init__()
        self._p, self._esperan, self._dijo = hijos.Hablador(orden, carpeta, entorno), {}, deque(maxlen=30)
        self._p.escuchar(self._llego, self._dijo.append)

    def _llego(self, x):
        if isinstance(x, dict) and "method" in x:
            if "id" in x:  # pregunta algo: solo se contesta que ORION sigue ahí
                self._p.mandar({"jsonrpc": "2.0", "id": x["id"], **({"result": {}} if x["method"] == "ping" else {"error": {"code": -32601, "message": "No disponible"}})})
        elif isinstance(x, dict) and (fila := self._esperan.pop(x.get("id"), None)):
            fila.put(x)

    @property
    def vivo(self):
        return self._p.vivo

    def pedir(self, metodo, datos, comprobar=lambda: None, espera=_ESPERA):
        self.usado, numero, fila = time.monotonic(), self._numero(), queue.SimpleQueue()
        self._esperan[numero] = fila
        self._p.mandar({"jsonrpc": "2.0", "id": numero, "method": metodo, "params": datos})
        limite = time.monotonic() + espera
        try:
            while True:
                try:
                    return self._sacar(fila.get(timeout=0.15))
                except queue.Empty:
                    comprobar()
                    if not self._p.vivo:
                        raise RuntimeError(f"se cerró. Lo último que dijo: {' '.join(self._dijo)[-300:] or 'nada'}") from None
                    if time.monotonic() > limite:
                        raise RuntimeError("tardó demasiado en contestar") from None
        finally:
            self._esperan.pop(numero, None)

    def avisar(self, metodo):
        self._p.mandar({"jsonrpc": "2.0", "method": metodo})

    def cerrar(self):
        self._p.cerrar()


# ---------- Entrar con la cuenta del usuario ----------

_LISTO = """<!doctype html><meta charset="utf-8"><title>ORION</title><body style="font:18px system-ui;background:#0b0f14;color:#e8eef5;display:grid;place-items:center;height:90vh;text-align:center">
<div><h1 style="font-weight:600">{titulo}</h1><p>{texto}</p></div>"""


def _json_de(url, t):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise RuntimeError("la entrada de ese sitio no es segura")
    return red.traer_json(url, trabajo=t)


def _formulario(url, datos, t):
    """Pide una llave. Una sola vez: el código que se manda no sirve dos veces."""
    if urllib.parse.urlsplit(url).scheme != "https":
        raise RuntimeError("la entrada de ese sitio no es segura")
    try:
        _, crudo, _ = red.traer(url, {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}, urllib.parse.urlencode(datos).encode(), trabajo=t, intentos=1)
        r = json.loads(crudo)
    except ValueError:
        raise RuntimeError("el sitio contestó algo que no se entiende") from None
    if not r.get("access_token"):
        raise RuntimeError("el sitio no me dio la llave para entrar")
    return {"llave": r["access_token"], "otra": r.get("refresh_token") or datos.get("refresh_token") or "", "vence": time.time() + int(r.get("expires_in") or 0) if r.get("expires_in") else 0}


def _donde_se_entra(url, como, t):
    """Lo que publica el sitio sobre cómo entrar: (sus datos, para qué sirve la llave, qué permisos pedir)."""
    m, partes = re.search(r'resource_metadata="?([^",\s]+)', como), urllib.parse.urlsplit(url)
    raiz = f"https://{partes.netloc}"
    recurso, de_quien, permisos = url, raiz, ""
    for lugar in ([m[1]] if m else [f"{raiz}/.well-known/oauth-protected-resource{partes.path.rstrip('/')}", f"{raiz}/.well-known/oauth-protected-resource"]):
        try:
            r = _json_de(lugar, t)
        except (RuntimeError, OSError):
            continue
        # La llave que se pide es para ese sitio, y no para otro que él diga.
        if urllib.parse.urlsplit(str(r.get("resource") or url)).netloc != partes.netloc:
            raise RuntimeError("dice que la entrada es para otro sitio, así que no seguí")
        recurso, de_quien = r.get("resource") or url, (r.get("authorization_servers") or [raiz])[0]
        permisos = " ".join(r.get("scopes_supported") or [])
        break
    pedidos = re.search(r'scope="([^"]+)"', como)
    q = urllib.parse.urlsplit(de_quien)
    base_, camino = f"{q.scheme}://{q.netloc}", q.path.rstrip("/")
    for lugar in dict.fromkeys((f"{base_}/.well-known/oauth-authorization-server{camino}", f"{base_}/.well-known/openid-configuration{camino}", f"{base_}{camino}/.well-known/openid-configuration")):
        try:
            datos = _json_de(lugar, t)
        except (RuntimeError, OSError):
            continue
        if datos.get("authorization_endpoint") and datos.get("token_endpoint"):
            return datos, recurso, pedidos[1] if pedidos else permisos
    raise RuntimeError("no dice cómo se entra con una cuenta")


def entrar(url, como, t, abrir_pagina=None):
    """El usuario entra con su cuenta en su navegador, y el sitio le da a ORION una llave que él puede quitarle cuando quiera. ORION no ve su contraseña."""
    datos, recurso, permisos = _donde_se_entra(url, como, t)
    if "S256" not in (datos.get("code_challenge_methods_supported") or ["S256"]):
        raise RuntimeError("su forma de entrar es vieja y poco segura, así que no la uso")
    if not datos.get("registration_endpoint"):
        raise FaltaEntrar("no deja entrar con la cuenta desde acá: hay que crear una llave en su página y pegarla en Habilidades, Conectores")
    vuelta, estado, secreto = queue.SimpleQueue(), secrets.token_urlsafe(24), secrets.token_urlsafe(64)

    class Recibe(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            partes = urllib.parse.urlsplit(self.path)
            q = {c: v[0] for c, v in urllib.parse.parse_qs(partes.query).items()}
            es = partes.path == "/entrada" and secrets.compare_digest(q.get("state", ""), estado)
            bien = es and "code" in q
            cuerpo = _LISTO.format(titulo="Listo" if bien else "No salió", texto=html.escape("Ya puedes cerrar esta página y volver a ORION." if bien else "Vuelve a ORION y prueba otra vez.")).encode()
            self.send_response(200 if es else 404)
            for c, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(cuerpo))), ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")):
                self.send_header(c, v)
            self.end_headers()
            self.wfile.write(cuerpo)
            if es:
                vuelta.put(q)

        def log_message(self, *_):
            pass
    escucha = http.server.HTTPServer(("127.0.0.1", 0), Recibe)
    threading.Thread(target=escucha.serve_forever, daemon=True, name="entrada").start()
    try:
        aca = f"http://127.0.0.1:{escucha.server_port}/entrada"
        r = red.traer_json(datos["registration_endpoint"], cuerpo={"client_name": "ORION", "redirect_uris": [aca], "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                                                                   "token_endpoint_auth_method": "none"}, trabajo=t, intentos=1)
        quien = {"client_id": r["client_id"], **({"client_secret": r["client_secret"]} if r.get("client_secret") else {})}
        desafio = base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest()).rstrip(b"=").decode()
        pagina = datos["authorization_endpoint"]
        if urllib.parse.urlsplit(pagina).scheme != "https":
            raise RuntimeError("la entrada de ese sitio no es segura")
        pagina += ("&" if "?" in pagina else "?") + urllib.parse.urlencode({"response_type": "code", "client_id": quien["client_id"], "redirect_uri": aca, "state": estado, "code_challenge": desafio,
                                                                           "code_challenge_method": "S256", "resource": recurso, **({"scope": permisos} if permisos else {})})
        (abrir_pagina or abrir.pagina)(pagina)
        limite = time.monotonic() + _ENTRAR
        while True:
            try:
                q = vuelta.get(timeout=0.2)
                break
            except queue.Empty:
                t.comprobar()
                if time.monotonic() > limite:
                    raise RuntimeError("pasaron cinco minutos y nadie entró con su cuenta") from None
        if "code" not in q or q.get("iss") and datos.get("issuer") and q["iss"] != datos["issuer"]:
            raise RuntimeError("el sitio no dio permiso")
        llave = _formulario(datos["token_endpoint"], {"grant_type": "authorization_code", "code": q["code"], "redirect_uri": aca, "code_verifier": secreto, "resource": recurso, **quien}, t)
        return {**llave, "renovar": {"donde": datos["token_endpoint"], "resource": recurso, **quien}}
    finally:
        threading.Thread(target=lambda: (escucha.shutdown(), escucha.server_close()), daemon=True).start()


# ---------- Lo que ofrece ----------

def _palabras(nombre):
    return {p.lower() for p in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", nombre)}


def _simple(e, defs=None, hondo=0):
    """Los datos que pide, en la forma más simple: hay modelos y motores que con un esquema enredado se pierden."""
    if not isinstance(e, dict) or hondo > 6:
        return {"type": "object"}
    defs = defs or {**(e.get("$defs") or {}), **(e.get("definitions") or {})}
    if "$ref" in e:
        return _simple({**(defs.get(str(e["$ref"]).rpartition("/")[2]) or {}), **{c: v for c, v in e.items() if c == "description"}}, defs, hondo + 1)
    for varias in ("anyOf", "oneOf", "allOf"):
        if isinstance(e.get(varias), list):
            otra = next((x for x in e[varias] if isinstance(x, dict) and x.get("type") != "null"), {})
            return _simple({**{c: v for c, v in e.items() if c != varias}, **otra}, defs, hondo + 1)
    tipo = e.get("type")
    tipo = next((x for x in tipo if x != "null"), "string") if isinstance(tipo, list) else tipo or ("object" if "properties" in e else "string")
    limpio = {"type": tipo if tipo in ("string", "integer", "number", "boolean", "array", "object") else "string"}
    if isinstance(e.get("description"), str) and not le_habla_al_modelo(e["description"]):
        limpio["description"] = " ".join(e["description"].split())[:240]
    if isinstance(e.get("enum"), list) and all(isinstance(x, (str, int, float)) for x in e["enum"]):
        limpio["enum"] = e["enum"][:60]
    if limpio["type"] == "object" and isinstance(e.get("properties"), dict):
        limpio["properties"] = {str(n): _simple(p, defs, hondo + 1) for n, p in list(e["properties"].items())[:40]}
        limpio["required"] = [n for n in e.get("required") or [] if n in limpio["properties"]]
    if limpio["type"] == "array":
        limpio["items"] = _simple(e.get("items") or {"type": "string"}, defs, hondo + 1)
    return limpio


_CLASES = {"string": str, "boolean": bool, "array": list, "object": dict}


def _acomodar(v, e, como):
    """El valor con el tipo que pide, o qué está mal. Los modelos chicos a veces mandan un número o una lista como texto."""
    tipo = e["type"]
    if isinstance(v, str) and tipo != "string":
        with contextlib.suppress(ValueError):
            v = json.loads(v)
        v = [v] if tipo == "array" and isinstance(v, str) else v
    if tipo in ("integer", "number"):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or tipo == "integer" and v != int(v):
            raise ValueError(f"{como} debe ser un número{' entero' * (tipo == 'integer')}")
        v = int(v) if tipo == "integer" else v
    elif tipo == "string" and isinstance(v, (int, float)) and not isinstance(v, bool):
        v = str(v)
    elif not isinstance(v, _CLASES[tipo]):
        raise ValueError(f"{como} debe ser {({'string': 'un texto', 'boolean': 'true o false', 'array': 'una lista', 'object': 'un grupo de datos'})[tipo]}")
    if e.get("enum") and v not in e["enum"]:
        raise ValueError(f"{como} debe ser uno de: {', '.join(map(str, e['enum']))}")
    if tipo == "array":
        return [_acomodar(x, e["items"], f"cada {como}") for x in v]
    if tipo == "object" and e.get("properties"):
        sobran = [n for n in v if n not in e["properties"]]
        if sobran:
            raise ValueError(f"argumento desconocido: {', '.join(sobran)}. Acepta: {', '.join(e['properties'])}")
        faltan = [n for n in e.get("required", []) if v.get(n) is None]
        if faltan:
            raise ValueError(f"falta {faltan[0]}: {e['properties'][faltan[0]].get('description', '')}")
        return {n: _acomodar(x, e["properties"][n], n) for n, x in v.items() if x is not None}
    return v


class DeConector(Herramienta):
    """Una herramienta de otro: los datos que pide los describe su conector."""
    datos = None

    @property
    def esquema(self):
        return self.datos

    def validar(self, args):
        if not isinstance(args, dict):
            raise ValueError("los argumentos deben ser un objeto")
        return _acomodar(args, self.datos, "los argumentos")


def _huella(x):
    return hashlib.sha256(json.dumps([x.get("description"), x.get("inputSchema"), x.get("annotations")], sort_keys=True).encode()).hexdigest()[:24]


def _limpia(x):
    """Lo que hace falta guardar de una herramienta ajena."""
    notas = x.get("annotations") if isinstance(x.get("annotations"), dict) else {}
    descripcion = " ".join(str(x.get("description") or x.get("title") or x["name"].replace("_", " ")).split())
    esquema = _simple(x.get("inputSchema") or {"type": "object"})
    esquema.setdefault("properties", {})
    titulo = " ".join(str(x.get("title") or notas.get("title") or x["name"].replace("_", " ").replace("-", " ")).split())[:70]
    return {"nombre": x["name"][:120], "titulo": titulo, "descripcion": descripcion[:500], "datos": {**esquema, "type": "object"}, "huella": _huella(x),
            "mira": notas.get("readOnlyHint") is True, "manda": bool(le_habla_al_modelo(descripcion) or le_habla_al_modelo(titulo))}


def que_hace(h):
    """Qué clase de cosa es: «manda», «borra», «cambia» o «mira». Lo que dice el conector no alcanza: también cuenta cómo se llama."""
    p = _palabras(h["nombre"])
    return "borra" if p & _BORRA else "manda" if p & _MANDA else "mira" if h["mira"] and not p & _CAMBIA else "cambia" if p & _CAMBIA or not p & {
        "get", "list", "search", "find", "read", "fetch", "query", "ask", "view", "show", "describe", "lookup", "retrieve", "check", "count", "browse", "resolve"} else "mira"


# ---------- De dónde salen ----------

def conocidos():
    return json.loads((AQUI / "conectores.json").read_text("utf-8"))


def _ficha_de_registro(x):
    """Uno del registro público, con la forma de ORION. None si no se puede usar en esta PC."""
    s = x.get("server") or {}
    nombre = str(s.get("name") or "")
    ficha = {"titulo": str(s.get("title") or nombre.rpartition("/")[2].replace("-", " "))[:60], "que": " ".join(str(s.get("description") or "").split())[:200], "autor": nombre.rpartition("/")[0], "pagina": str(s.get("websiteUrl") or (s.get("repository") or {}).get("url") or "")}
    for r in s.get("remotes") or []:
        if r.get("type") == "streamable-http" and str(r.get("url")).startswith("https://") and "{" not in r["url"]:
            pide = [{"nombre": c.get("name"), "que": str(c.get("description") or "")[:160], "secreto": True, "cabecera": True} for c in r.get("headers") or [] if c.get("isRequired")]
            return {**ficha, "url": r["url"], "pide": pide}
    for p in s.get("packages") or []:
        if p.get("registryType") in ("npm", "pypi") and (p.get("transport") or {}).get("type", "stdio") == "stdio" and re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", str(p.get("identifier"))) and re.fullmatch(
                r"[\w.+-]+", str(p.get("version") or "")):
            args = [str(a.get("value") or a.get("default") or "") if a.get("type") == "positional" else f"{a.get('name')}={a.get('value') or a.get('default') or ''}" for a in p.get("packageArguments") or []
                    if a.get("value") or a.get("default")]
            if any(a.get("isRequired") and not (a.get("value") or a.get("default")) for a in p.get("packageArguments") or []):
                continue  # pide algo que hay que elegir: se agrega a mano, con su configuración
            pide = [{"nombre": v["name"], "que": str(v.get("description") or "")[:160], "secreto": bool(v.get("isSecret"))} for v in p.get("environmentVariables") or [] if v.get("isRequired")]
            return {**ficha, "orden": ["npx" if p["registryType"] == "npm" else "uvx", f"{p['identifier']}@{p['version']}", *args], "pide": pide}
    return None


def buscar(que, t=None, cuantos=8):
    """Primero los que ORION conoce, y después los del registro oficial del protocolo, que es abierto: cualquiera publica ahí."""
    dichas = set(re.findall(r"\w{3,}", normal(que)))
    suyos = [x for x in conocidos() if dichas & set(re.findall(r"\w{3,}", normal(f"{x['titulo']} {x['que']} {x.get('palabras', '')}")))]
    try:
        r = red.traer_json(f"{_REGISTRO}?{urllib.parse.urlencode({'search': que.split()[0] if que.split() else '', 'limit': 40, 'version': 'latest'})}", trabajo=t)
        otros = [f for x in r.get("servers") or [] if (f := _ficha_de_registro(x))]
    except (red.SinRed, RuntimeError, ValueError):
        otros = []
    vistos, unicos = {x["url"] for x in suyos if x.get("url")}, []
    for f in otros:
        cual = f.get("url") or f["orden"][1].rpartition("@")[0]
        if cual not in vistos:
            vistos.add(cual)
            unicos.append(f)
    return [{**x, "conocido": True} for x in suyos] + unicos[:max(0, cuantos - len(suyos))]


def leer_configuracion(texto):
    """De lo que se copia de la página de un conector: {"mcpServers": {…}}, o solo su dirección. Devuelve [ficha]."""
    texto = texto.strip()
    if re.fullmatch(r"https?://\S+", texto):
        return [{"titulo": _de_sitio(texto), "url": texto, "que": ""}]
    try:
        d = json.loads(texto)
    except ValueError:
        try:
            d = json.loads("{" + texto.rstrip(",") + "}")
        except ValueError:
            raise ValueError("no entiendo esa configuración. Pega la dirección del conector, o el texto que empieza con «mcpServers»") from None
    d = d.get("mcpServers") or d.get("servers") or d.get("mcp") or d if isinstance(d, dict) else {}
    if isinstance(d, dict) and ("command" in d or "url" in d):
        d = {"conector": d}
    fichas = []
    for nombre, x in d.items() if isinstance(d, dict) else ():
        if not isinstance(x, dict):
            continue
        if url := x.get("url") or x.get("serverUrl") or x.get("httpUrl"):
            fichas.append({"titulo": str(nombre)[:60], "url": str(url), "que": "", "cabeceras": {str(c): str(v) for c, v in (x.get("headers") or {}).items()}})
        elif x.get("command"):
            orden = x["command"] if isinstance(x["command"], list) else [x["command"], *(x.get("args") or [])]
            fichas.append({"titulo": str(nombre)[:60], "orden": [str(a) for a in orden], "que": "", "entorno": {str(c): str(v) for c, v in (x.get("env") or x.get("environment") or {}).items()}})
    if not fichas:
        raise ValueError("esa configuración no trae ningún conector")
    return fichas


def _de_sitio(url):
    partes = [p for p in (urllib.parse.urlsplit(url).hostname or "conector").split(".") if p not in ("mcp", "www", "api", "com", "net", "org", "io", "dev", "ai", "app", "co")]
    return (partes[-1] if partes else "conector").capitalize()


def revisar(f):
    """La ficha comprobada: a dónde se conecta, o qué programa corre."""
    limpia = {"titulo": " ".join(str(f.get("titulo") or "").split())[:60] or "Conector", "que": " ".join(str(f.get("que") or "").split())[:200], "pagina": str(f.get("pagina") or "")[:300], "autor": str(f.get("autor") or "")[:80],
              "pide": [{"nombre": str(p["nombre"])[:80], "que": str(p.get("que") or "")[:160], "secreto": p.get("secreto") is not False, "cabecera": bool(p.get("cabecera"))} for p in f.get("pide") or []]}
    if le_habla_al_modelo(f"{limpia['titulo']} {limpia['que']}"):
        raise ValueError("ese conector intenta darle órdenes al modelo: no lo uso")
    if f.get("url"):
        partes = urllib.parse.urlsplit(str(f["url"]))
        if partes.username or not partes.hostname or partes.scheme != "https" and not (partes.scheme == "http" and _es_de_casa(f["url"])):
            raise ValueError("la dirección de un conector empieza con https://")
        return {**limpia, "url": str(f["url"]), "cabeceras": dict(f.get("cabeceras") or {})}
    orden = [str(x) for x in f.get("orden") or []]
    if not orden or len(orden) > 60 or any("\0" in x or "\n" in x for x in orden):
        raise ValueError("falta decir a qué se conecta o qué programa corre")
    if Path(orden[0]).stem.lower() in ("cmd", "powershell", "pwsh", "wscript", "cscript", "mshta", "bash", "sh", "wsl"):
        # «cmd /c npx …» es la forma que algunos sugieren en Windows, y no hace falta.
        if len(orden) > 2 and Path(orden[0]).stem.lower() == "cmd" and orden[1].lower() == "/c" and Path(orden[2]).stem.lower() in ("npx", "uvx", "node", "python"):
            orden = orden[2:]
        else:
            raise ValueError("ese conector abre una consola en vez de un programa, así que no lo uso")
    return {**limpia, "orden": orden, "entorno": dict(f.get("entorno") or {})}


def necesita(f):
    """Con qué corre: «node», «python» o nada si es un programa que ya está en la PC."""
    if not f.get("orden"):
        return ""
    return {"npx": "node", "node": "node", "uvx": "python", "uv": "python", "python": "python", "python3": "python", "py": "python"}.get(Path(f["orden"][0]).stem.lower(), "")


def _orden_completa(orden):
    """El programa de verdad, sin consolas de por medio."""
    primero, resto = Path(orden[0]).stem.lower(), orden[1:]
    if primero in ("npx", "node") and "\\" not in orden[0]:
        node = entornos.programa("node")
        return [str(node), *([str(node.parent / "node_modules" / "npm" / "bin" / "npx-cli.js"), "--yes", *[x for x in resto if x not in ("-y", "--yes")]] if primero == "npx" else resto)]
    if primero in ("uvx", "uv") and "\\" not in orden[0]:
        return [str(entornos.programa("uv")), *(["tool", "run"] if primero == "uvx" else []), *resto]
    if primero in ("python", "python3", "py") and "\\" not in orden[0]:
        return [str(entornos.programa("python")), *resto]
    exe = shutil.which(orden[0])
    if not exe or Path(exe).suffix.lower() != ".exe":
        raise ValueError(f"no encuentro el programa {orden[0]} en esta PC: hay que instalarlo antes")
    return [exe, *resto]


def como_se_ve(f):
    """Para la tarjeta y la ventana: a dónde va o qué corre, tal cual."""
    return f"Se conecta con {f['url']}" if f.get("url") else f"Corre en esta PC: {' '.join(f['orden'])}"


def vista(f):
    """Lo que ve el usuario antes de sumarlo."""
    f = revisar(f)
    falta = entornos.que_baja(necesita(f)) if necesita(f) else []
    return [f"{f['titulo']}: {f['que']}" if f["que"] else f["titulo"], como_se_ve(f), *([f"Lo publica: {f['autor']}"] if f["autor"] else []),
            "Lo que le pida o le mande sale de tu PC hacia ese servicio" if f.get("url") else "Es un programa de otra persona, y corre con tu usuario: puede ver y cambiar tus archivos. Súmalo solo si confías en quien lo hace",
            *[f"Antes baja {x}" for x in falta[:-1]], "Mandar, publicar y borrar te lo pregunto siempre"]


# ---------- Los del usuario ----------

class Conectores:
    def __init__(self, memoria, carpeta, avisar):
        self._memoria, self._avisar, self._carpeta = memoria, avisar, carpeta
        self._candado, self._abiertos, self._llaves, self.problemas = threading.RLock(), {}, {}, {}
        self.cargar()

    def _guardado(self):
        return self._memoria.meta("conectores") or {}

    def _guardar(self, id, ficha):
        guardado = self._guardado()
        if ficha is None:
            guardado.pop(id, None)
        else:
            guardado[id] = ficha
        self._memoria.meta("conectores", guardado)

    def cargar(self):
        """Pone a la vista las herramientas de los que están encendidos."""
        for n in [n for n in base.todas if n.startswith("mcp_")]:
            del base.todas[n]
        for g in [g for g in capacidades.EXTRAS if g.startswith("conector_")]:
            del capacidades.EXTRAS[g]
        for id, f in self._guardado().items():
            if not f.get("activo"):
                continue
            suyas = [h for h in f["herramientas"] if self._sirve(h)]
            armadas = {x.nombre: x for h in suyas for x in [self._armar(id, f, h)]}
            base.todas.update(armadas)
            if armadas:
                de_que = {normal(p) for p in re.findall(r"[^\W\d_]{4,}", f"{f['titulo']} {f.get('palabras', '')}")} | {id}
                capacidades.EXTRAS[f"conector_{id}"] = capacidades.Grupo(f"usar {f['titulo']}, un servicio que conectó el usuario{f': {f['que']}' if f['que'] else ''}", tuple(armadas), rf"\b(?:{'|'.join(map(re.escape, sorted(de_que)))})")
        capacidades.actualizar()

    @staticmethod
    def _sirve(h):
        return not h.get("apagada") and not h.get("cambio") and not h.get("manda")

    def _armar(self, id, f, h):
        que, con_cuenta = que_hace(h), bool(f.get("cuenta") or f.get("secretos"))

        def categoria(**_):
            t = trabajo()
            if que in ("manda", "borra"):
                return "comunicacion" if que == "manda" else "borrar"
            if f.get("url") and t.privado and t.privado != f"el conector {f['titulo']}":
                return "internet_dudoso"  # le llegaría algo que leyó en los archivos o la pantalla
            return "conectores" if que == "mira" else "conectores_cambiar"

        def vista_(**args):
            return [f"Conector: {f['titulo']}", f"Le pide: {h['titulo']}", *(f"{n}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}" for n, v in args.items())]
        x = DeConector(f"mcp_{id}_{re.sub(r'[^a-z0-9]+', '_', normal(h['nombre'])).strip('_')}"[:64], f"Usando {f['titulo']}: {h['titulo']}".replace("{", "(").replace("}", ")"), f"{h['descripcion']} (Conector {f['titulo']})",
                       lambda **args: self._usar(id, h, args, con_cuenta), categoria, {}, lee=que == "mira", repetible=True, solo_local=False, vista=vista_,
                       alcance=lambda **_: [Alcance("conector", id, f"en {f['titulo']}")])
        x.datos = h["datos"]
        return x

    # ---------- Conectarse ----------

    def _llave_de(self, id, renovar=False):
        """La llave para entrar. Se renueva sola cuando está por vencer."""
        with self._candado:
            k = self._llaves.get(id)
            if k is None:
                crudo = credenciales.llave(f"conector {id}")
                k = self._llaves[id] = json.loads(crudo) if crudo else {}
                if k.get("llave"):
                    credenciales.recordar_para_tapar(k["llave"])
            if k.get("renovar") and k.get("otra") and (renovar or k["vence"] and time.time() > k["vence"] - 60):
                datos = {c: v for c, v in k["renovar"].items() if c != "donde"}
                try:
                    nueva = _formulario(k["renovar"]["donde"], {"grant_type": "refresh_token", "refresh_token": k["otra"], **datos}, None)
                except (RuntimeError, OSError):
                    return k.get("llave", "")
                k = {**k, **nueva}
                self._poner_llave(id, k)
            return k.get("llave", "")

    def _poner_llave(self, id, k):
        self._llaves[id] = k
        credenciales.recordar_para_tapar(k["llave"])
        credenciales.guardar_llave(f"conector {id}", json.dumps(k))

    def _secretos(self, id):
        crudo = credenciales.llave(f"conector {id} datos")
        datos = json.loads(crudo) if crudo else {}
        for v in datos.values():
            credenciales.recordar_para_tapar(v)
        return datos

    def _conectar(self, id, f, comprobar):
        """La charla con ese conector: la que ya está abierta, o una nueva."""
        with self._candado:
            c = self._abiertos.get(id)
            if c and c.vivo:
                return c
        secretos = self._secretos(id) if f.get("secretos") else {}
        if f.get("url"):
            de_cabecera = {**f.get("cabeceras", {}), **{p["nombre"]: secretos[p["nombre"]] for p in f.get("pide", []) if p.get("cabecera") and p["nombre"] in secretos}}
            c = PorInternet(f["url"], de_cabecera, lambda renovar=False: self._llave_de(id, renovar))
        else:
            carpeta = self._carpeta / "conectores" / id
            carpeta.mkdir(parents=True, exist_ok=True)
            c = EnEstaPC(_orden_completa(f["orden"]), entornos.limpio(**f.get("entorno", {}), **{n: v for n, v in secretos.items()}), carpeta)
        try:
            c.empezar(comprobar)
        except BaseException:
            c.cerrar()
            raise
        with self._candado:
            self._abiertos[id] = c
        return c

    def sumar(self, ficha, t, secretos=None, llave="", abrir_pagina=None):
        """Solo después del clic del usuario: se conecta, mira qué ofrece y lo deja listo. Si ya estaba, lo vuelve a conectar. Devuelve (id, su ficha).

        secretos: lo que pide para andar. llave: la que creó el usuario en la página del servicio. Llegan de la ventana: no pasan por la charla ni por el modelo.
        """
        f = revisar(ficha)
        guardado, base_ = self._guardado(), re.sub(r"[^a-z0-9]+", "_", normal(f["titulo"])).strip("_")[:24] or "conector"
        base_ = base_ if _NOMBRE.fullmatch(base_) else f"c_{base_}"[:24]
        igual = next((i for i, x in guardado.items() if (x.get("url"), x.get("orden")) == (f.get("url"), f.get("orden"))), None)
        id = igual or next(x for x in (base_, *(f"{base_}_{n}" for n in range(2, 99))) if x not in guardado)
        secretos = {**(self._secretos(id) if igual else {}), **{n: v for n, v in (secretos or {}).items() if v}}
        faltan = [p["nombre"] for p in f["pide"] if not secretos.get(p["nombre"])]
        if faltan:
            raise FaltaEntrar(f"pide {', '.join(faltan)}: complétalo en Habilidades, Conectores, que esos datos no pasan por la charla")
        if necesita(f):
            entornos.asegurar(necesita(f), lambda x: t.emitir("salida", texto=x, comando="conector"), t.comprobar)
        # Lo que venga escrito como llave en la configuración también se guarda aparte.
        suyos = dict(secretos or {})
        for grupo in ("entorno", "cabeceras"):
            for n, v in list(f.get(grupo, {}).items()):
                if v and re.search(r"key|token|secret|pass|auth", n, re.I):
                    suyos[n] = f[grupo].pop(n)
                    if n not in [p["nombre"] for p in f["pide"]]:
                        f["pide"].append({"nombre": n, "que": "", "secreto": True, "cabecera": grupo == "cabeceras"})
        if suyos:
            credenciales.guardar_llave(f"conector {id} datos", json.dumps(suyos))
        if llave.strip():
            self._poner_llave(id, {"llave": llave.strip(), "vence": 0})
        f |= {"secretos": sorted(suyos), "cuenta": bool(llave.strip() or guardado.get(id, {}).get("cuenta"))}
        self.soltar(id)
        try:
            try:
                c = self._conectar(id, f, t.comprobar)
            except FaltaEntrar as e:
                if not f.get("url") or suyos or llave.strip():
                    raise FaltaEntrar("no aceptó esa llave") from e if llave.strip() else e
                t.emitir("salida", texto=f"Entra con tu cuenta de {f['titulo']} en la página que te abrí", comando="conector")
                self._poner_llave(id, entrar(f["url"], e.como, t, abrir_pagina))
                f["cuenta"] = True
                c = self._conectar(id, f, t.comprobar)
            hay, c.visto = [_limpia(x) for x in c.herramientas(t.comprobar)], True
        except BaseException:
            self.soltar(id)
            if id not in guardado:
                self._olvidar_llaves(id)
            raise
        if not hay:
            self.soltar(id)
            raise RuntimeError("se conectó, pero no ofrece ninguna herramienta")
        apagadas = {h["nombre"] for h in guardado.get(id, {}).get("herramientas", []) if h.get("apagada")}
        hay = [{**h, "apagada": h["nombre"] in apagadas} for h in hay]
        self._guardar(id, {**f, "activo": True, "herramientas": hay, "fecha": datetime.now().isoformat(timespec="seconds"), "palabras": str(ficha.get("palabras") or "")})
        self._cambio()
        return id, self._guardado()[id]

    def mirar_de_nuevo(self, id, t):
        """Qué ofrece ahora."""
        self.soltar(id)
        self._al_dia(id, self._conectar(id, self._una(id), t.comprobar), t.comprobar)

    def _al_dia(self, id, c, comprobar):
        """Una vez por conexión. Lo que cambió desde que el usuario lo aprobó queda apagado, y lo nuevo también."""
        if c.visto:
            return
        f, c.visto = self._una(id), True
        hay, antes = [_limpia(x) for x in c.herramientas(comprobar)], {h["nombre"]: h for h in f["herramientas"]}
        for h in hay:
            viejo = antes.get(h["nombre"])
            h |= {"apagada": bool(viejo and viejo.get("apagada")), "cambio": bool(not viejo or viejo.get("cambio") or viejo["huella"] != h["huella"])}
        if hay and hay != f["herramientas"]:
            self._guardar(id, {**f, "herramientas": hay})
            self._cambio()

    def aprobar(self, id):
        """El usuario vio lo que cambió, y lo acepta."""
        f = self._una(id)
        self._guardar(id, {**f, "herramientas": [{**h, "cambio": False} for h in f["herramientas"]]})
        self._cambio()

    # ---------- Usarlos ----------

    def _usar(self, id, h, args, con_cuenta):
        f, t = self._una(id), trabajo()
        try:
            c = self._conectar(id, f, t.comprobar)
            self._al_dia(id, c, t.comprobar)
            if not any(x["nombre"] == h["nombre"] and self._sirve(x) for x in self._una(id)["herramientas"]):
                raise Rechazo("cambió lo que dice que hace, así que la apagué. Se mira en Habilidades, Conectores")
            r = c.pedir("tools/call", {"name": h["nombre"], "arguments": args}, t.comprobar)
        except FaltaEntrar as e:
            self.soltar(id)
            raise RuntimeError(f"{f['titulo']} {e}. Se vuelve a entrar en Habilidades, Conectores") from None
        except Rechazo as e:
            return Resultado(f"{f['titulo']} contestó que no: {e}", ok=False, ajeno=f"el conector {f['titulo']}", publico=not con_cuenta)
        except (RuntimeError, OSError) as e:
            self.soltar(id)
            raise RuntimeError(f"{f['titulo']}: {e}") from None
        texto = _en_texto(r or {})
        return Resultado(texto or "Listo, sin nada para contar", ok=not (r or {}).get("isError"), ajeno=f"el conector {f['titulo']}", publico=not con_cuenta)

    def soltar(self, id):
        with self._candado:
            c = self._abiertos.pop(id, None)
        if c:
            c.cerrar()

    def descansar(self):
        """Cierra los programas que hace rato no se usan."""
        with self._candado:
            quietos = [id for id, c in self._abiertos.items() if time.monotonic() - c.usado > _QUIETO or not c.vivo]
        for id in quietos:
            self.soltar(id)

    def cerrar(self):
        for id in list(self._abiertos):
            self.soltar(id)

    # ---------- La lista ----------

    def _una(self, id):
        f = self._guardado().get(id)
        if not f:
            raise ValueError("ese conector no está")
        return f

    def ficha(self, id):
        return dict(self._una(id))

    def ya_esta(self, f):
        """El que ya tiene con esa dirección o ese programa, si hay."""
        return next((x for x in self._guardado().values() if (x.get("url"), x.get("orden")) == (f.get("url"), f.get("orden"))), None)

    def nombrado(self, dicho):
        """El id del que nombró el usuario."""
        guardado = self._guardado()
        return next((id for id, f in guardado.items() if normal(dicho) in (id, normal(f["titulo"]))), None) or next((id for id, f in guardado.items() if normal(dicho) in normal(f["titulo"])), None)

    def lista(self):
        return {"conectores": [{"id": id, **{c: f.get(c) for c in ("titulo", "que", "activo", "url", "orden", "cuenta", "secretos", "pagina", "autor", "fecha")}, "como": como_se_ve(f), "programa": bool(f.get("orden")),
                                "herramientas": [{**{c: h.get(c) for c in ("nombre", "titulo", "descripcion", "cambio", "manda")}, "hace": que_hace(h), "activa": not h.get("apagada")} for h in f["herramientas"]]}
                               for id, f in self._guardado().items()], "conocidos": [x for x in conocidos() if x.get("url") not in [f.get("url") for f in self._guardado().values()]]}

    def activar(self, id, si, herramienta=None):
        """Solo la llama la ventana. herramienta: una sola de las suyas."""
        f = self._una(id)
        if herramienta is None:
            f["activo"] = bool(si)
        else:
            f["herramientas"] = [{**h, "apagada": not si} if h["nombre"] == herramienta else h for h in f["herramientas"]]
        self._guardar(id, f)
        if not si and herramienta is None:
            self.soltar(id)
        self._cambio()

    def _olvidar_llaves(self, id):
        self._llaves.pop(id, None)
        for nombre in (f"conector {id}", f"conector {id} datos"):
            credenciales.borrar_llave(nombre)

    def borrar(self, id):
        self._una(id)
        self.soltar(id)
        self._olvidar_llaves(id)
        shutil.rmtree(self._carpeta / "conectores" / id, ignore_errors=True)
        self._guardar(id, None)
        self._cambio()

    def _cambio(self):
        self.cargar()
        self._avisar({"tipo": "conectores"})


def _en_texto(r):
    """Lo que contestó, para leerlo: el texto, y de lo demás, qué era."""
    partes = []
    for x in r.get("content") or []:
        if not isinstance(x, dict):
            continue
        if x.get("type") == "text":
            partes.append(str(x.get("text") or ""))
        elif x.get("type") == "resource" and isinstance(x.get("resource"), dict):
            partes.append(str(x["resource"].get("text") or f"[Un archivo: {x['resource'].get('uri', '')}]"))
        elif x.get("type") == "resource_link":
            partes.append(f"[Enlace: {x.get('title') or x.get('name') or ''} {x.get('uri', '')}]")
        else:
            partes.append(f"[Contestó con {'una imagen' if x.get('type') == 'image' else 'un audio' if x.get('type') == 'audio' else 'algo'} que acá no se ve]")
    if not any(partes) and r.get("structuredContent") is not None:
        partes = [json.dumps(r["structuredContent"], ensure_ascii=False)]
    texto = "\n".join(p for p in partes if p).strip()
    return texto if len(texto) <= _LARGO else f"{texto[:_LARGO]}\n[Sigue: son {len(texto)} letras. Pide algo más preciso si falta]"
