"""ORION desde el celular, dentro de la casa.

Viene apagado y solo se enciende con un clic en la ventana de la PC. Es una puerta aparte, con lo justo: leer la charla, pedir y parar. No llega a los
ajustes, los permisos ni las claves, y lo delicado sigue esperando el clic en la PC: desde el celular no se aprueba nada.

Solo atiende en la red de la casa, si Windows la tiene como privada, y a los celulares que el usuario sumó. Cada uno tiene su código, que se lee de la
pantalla y nunca viaja por la red: con él se cifra y se firma todo lo que va y viene, y cada pedido vale una sola vez.
"""

import hmac
import ipaddress
import json
import logging
import re
import secrets
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import idiomas
import propio
import qr
from ajustes import AQUI
from memoria import ahora
from windows import credenciales

PUERTO = 8766
_LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin las que se confunden al copiarlas
_LARGO = 16           # del código: 80 bits
_VALE = 5 * 60        # segundos para usar un código nuevo
_CUANTOS = 5          # celulares
_ENTRA = 24_000       # bytes de un pedido
_MALOS = 20           # intentos fallidos seguidos antes de no atender a nadie por un minuto
_CASA = [ipaddress.ip_network(r) for r in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]
_PAGINAS = {"/": ("ventana/celular.html", "text/html; charset=utf-8"), "/celular.css": ("ventana/celular.css", "text/css; charset=utf-8"),
            "/celular.js": ("ventana/celular.js", "text/javascript; charset=utf-8"), "/idioma.js": ("ventana/idioma.js", "text/javascript; charset=utf-8")}
_REGLAS = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
_PUBLICA = ("Windows tiene esta red como pública, y en una red pública no me abro. Si es la de tu casa: Configuración de Windows, Red e Internet, "
            "Propiedades, y elige «Privada». Después vuelve acá.")


class Ajeno(Exception):
    """No es de un celular sumado, o lo tocaron en el camino."""


# ---------- El sobre: cifrado y firmado ----------

def _hmac(clave, *partes):
    return hmac.digest(clave, b"".join(partes), "sha256")


def _cifrar(clave, unico, datos):
    tira = b"".join(_hmac(clave, unico, n.to_bytes(4, "big")) for n in range((len(datos) + 31) // 32))
    return bytes(a ^ b for a, b in zip(datos, tira))


def quien(secreto):
    return _hmac(secreto, b"quien")[:8]


def cerrar(secreto, lado, datos, unico=None, atado=b""):
    """lado: «ida» o «vuelta», para que un mensaje no sirva en el otro sentido. atado: a qué pedido contesta."""
    unico = unico or secrets.token_bytes(16)
    oculto = _cifrar(_hmac(secreto, b"cifra ", lado.encode()), unico, datos)
    return unico + oculto + _hmac(_hmac(secreto, b"firma ", lado.encode()), unico, atado, oculto)


def abrir(secreto, lado, sobre, atado=b""):
    if len(sobre) < 48:
        raise Ajeno
    unico, oculto, firma = sobre[:16], sobre[16:-32], sobre[-32:]
    if not hmac.compare_digest(firma, _hmac(_hmac(secreto, b"firma ", lado.encode()), unico, atado, oculto)):
        raise Ajeno
    return _cifrar(_hmac(secreto, b"cifra ", lado.encode()), unico, oculto)


# ---------- La red ----------

def mi_direccion():
    """La de esta PC en la red de la casa, o «». No manda nada: solo pregunta por dónde saldría."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ip = s.getsockname()[0]
    except OSError:
        return ""
    return ip if any(ipaddress.ip_address(ip) in r for r in _CASA) else ""


def es_privada(ip):
    """Si Windows tiene esa red como privada (o del trabajo). Ante la duda, no."""
    guion = f"(Get-NetIPAddress -IPAddress '{ipaddress.ip_address(ip)}' | Get-NetConnectionProfile).NetworkCategory"
    try:
        r = subprocess.run([r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", "-NoProfile", "-NonInteractive", "-Command", guion],
                           capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.stdout.strip() in ("Private", "DomainAuthenticated")


# ---------- Los celulares y lo que pueden pedir ----------

class Celular:
    def __init__(self, orion, avisar):
        self._j, self._avisar = orion, avisar
        self._candado = threading.RLock()
        self._servidor, self._nuevo = None, None  # nuevo: (código, hasta cuándo vale)
        self._malos, self._cerrado = 0, 0
        self._proxima, self._ip = 0, ""
        self.problema = ""

    # ---------- Encender ----------

    @property
    def anda(self):
        return self._servidor is not None

    def revisar(self, ya=False):
        """Cada pocos segundos: se enciende, se apaga o se muda de dirección según haga falta."""
        with self._candado:
            if not self._j.ajustes["celular.activo"]:
                self.problema = ""
                return self._apagar()
            ip = mi_direccion()
            if not ya and ip == self._ip and time.monotonic() < self._proxima:
                return None
            antes, se_mudo, self._ip = self.estado(), ip != self._ip, ip
            falla = "Esta PC no está conectada a la red de una casa." if not ip else "" if es_privada(ip) else _PUBLICA
            if falla or se_mudo:
                self._apagar()
            if not falla and not self._servidor:
                try:
                    self._servidor = _Servidor(self, ip)
                except OSError:
                    falla = f"No pude usar el puerto {PUERTO} de esta PC: puede que lo tenga otro programa."
                else:
                    threading.Thread(target=self._servidor.serve_forever, daemon=True, name="celular").start()
            self.problema = falla
            self._proxima = time.monotonic() + (600 if self._servidor else 30)
            if self.estado() != antes:
                self._avisar({"tipo": "celular"})

    def _apagar(self):
        s, self._servidor, self._nuevo = self._servidor, None, None
        if s:
            s.shutdown()
            s.server_close()

    def terminar(self):
        with self._candado:
            self._apagar()

    def estado(self):
        return {"anda": self.anda, "problema": self.problema, "direccion": f"http://{self._ip}:{PUERTO}" if self.anda else "", "celulares": self.lista()}

    # ---------- Sumar y sacar ----------

    def lista(self):
        return self._j.memoria.meta("celulares") or []

    def sumar(self):
        """Un código nuevo, para leer con la cámara o para copiar. Sirve para un solo celular."""
        with self._candado:
            if not self.anda:
                raise ValueError(self.problema or "primero enciéndelo")
            if len(self.lista()) >= _CUANTOS:
                raise ValueError(f"ya hay {_CUANTOS} celulares: saca alguno primero")
            codigo = "".join(secrets.choice(_LETRAS) for _ in range(_LARGO))
            self._nuevo = codigo.encode(), time.monotonic() + _VALE
            direccion, partido = self.estado()["direccion"], "-".join(re.findall("....", codigo))
            return {"direccion": direccion, "codigo": partido, "dibujo": ["".join("1" if x else "0" for x in fila) for fila in qr.matriz(f"{direccion}/#{partido}")], "minutos": _VALE // 60}

    def quitar(self, id):
        with self._candado:
            self._j.memoria.meta("celulares", [c for c in self.lista() if c["id"] != id])
            credenciales.borrar_llave(f"celular {id}")
        self._avisar({"tipo": "celular"})

    def _secreto(self, id):
        """(secreto, si es uno que se está sumando)."""
        if self._nuevo and time.monotonic() < self._nuevo[1] and hmac.compare_digest(quien(self._nuevo[0]), id):
            return self._nuevo[0], True
        if any(c["id"] == id.hex() for c in self.lista()):
            guardado = credenciales.llave(f"celular {id.hex()}")
            if guardado:
                return guardado.encode(), False
        raise Ajeno

    def _guardar(self, id, secreto, nombre):
        nombre = " ".join(re.sub(r"[^\w .-]", " ", str(nombre)).split())[:30] or "Celular"
        credenciales.guardar_llave(f"celular {id}", secreto.decode())
        self._j.memoria.meta("celulares", [*self.lista(), {"id": id, "nombre": nombre, "desde": ahora(), "ultimo": 0}])
        self._nuevo = None
        self._avisar({"tipo": "celular"})
        self._avisar({"tipo": "aviso", "titulo": "Se sumó un celular", "texto": f"{nombre} ya puede hablarme desde la red de tu casa. Si no fuiste tú, sácalo en Ajustes, Celular.",
                      "panel": "ajustes", "vista": "celular"})

    # ---------- Atender ----------

    def atender(self, sobre):
        """Un pedido cerrado; devuelve la respuesta cerrada. Ajeno si no es de un celular sumado."""
        if time.monotonic() < self._cerrado:
            raise Ajeno
        try:
            with self._candado:
                id, sobre = sobre[:8], sobre[8:]
                secreto, es_nuevo = self._secreto(id)
                datos = json.loads(abrir(secreto, "ida", sobre))
                numero = datos["n"]
                if type(numero) is not int or numero < 1 or not es_nuevo and numero <= next(c["ultimo"] for c in self.lista() if c["id"] == id.hex()):
                    raise Ajeno  # ya se usó: alguien lo está repitiendo
                if es_nuevo:
                    self._guardar(id.hex(), secreto, datos.get("nombre", ""))
                self._j.memoria.meta("celulares", [{**c, "ultimo": numero, "visto": ahora()} if c["id"] == id.hex() else c for c in self.lista()])
        except (Ajeno, KeyError, TypeError, ValueError):
            self._malos += 1
            if self._malos >= _MALOS:
                self._malos, self._cerrado = 0, time.monotonic() + 60
            raise Ajeno from None
        self._malos = 0
        try:
            respuesta = self._hacer(str(datos.get("que")), datos)
        except ValueError as e:
            respuesta = {"error": str(e)}
        except Exception as e:
            logging.exception("Al atender al celular")
            respuesta = {"error": f"Tuve un problema: {type(e).__name__}"}
        return cerrar(secreto, "vuelta", json.dumps(respuesta, ensure_ascii=False, default=str).encode(), atado=sobre[:16])

    def _hacer(self, que, datos):
        j = self._j
        if not j.memoria.guarda() or j.ajustes["privado.activo"]:
            return {"privado": True}
        if que == "pedir":
            texto = str(datos.get("texto") or "")
            if len(texto) > 4000:
                raise ValueError("ese mensaje es demasiado largo")
            r = j.pedir(texto, celular=True)
            return {"respuesta": r.get("respuesta", "")}
        if que == "parar":
            return {"respuesta": j.pedir({"es": "pará todo", "en": "stop everything", "pt": "pare tudo"}[idiomas.actual()], celular=True).get("respuesta", "")}
        if que != "estado":
            raise ValueError("ese pedido no existe")
        return {"charla": [{"rol": m["rol"], "texto": m["texto"][:6000]} for m in j.memoria.esta_charla(30)],
                "trabajos": [{"pedido": t.pedido[:300], "estado": t.estado, "charla": t.origen == "charla"} for t in j.trabajos.activos()],
                "espera_clic": bool(j.permisos.pendientes()), "detenido": j.parada.activa, "jugando": j.gaming.activo}


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, celular, ip, puerto=PUERTO):
        super().__init__((ip, puerto), _Manejador)
        self.celular, self.lugar = celular, f"{ip}:{self.server_port}"

    def verify_request(self, request, client_address):
        """Nadie de afuera de la casa, aunque el módem lo deje pasar."""
        ip = ipaddress.ip_address(client_address[0])
        return ip.is_loopback or any(ip in r for r in _CASA)

    def handle_error(self, request, client_address):
        logging.debug("El celular cortó la conexión", exc_info=True)


class _Manejador(BaseHTTPRequestHandler):
    timeout = 15
    server_version, sys_version = "ORION", ""

    def log_message(self, *_):
        pass

    def _es_de_aca(self):
        origen = self.headers.get("Origin")
        return self.headers.get("Host") == self.server.lugar and origen in (None, f"http://{self.server.lugar}")

    def _responder(self, codigo, tipo, cuerpo):
        self.send_response(codigo)
        for nombre, valor in {"Content-Type": tipo, "Content-Length": str(len(cuerpo)), "Cache-Control": "no-store", "Content-Security-Policy": _REGLAS, "X-Content-Type-Options": "nosniff",
                              "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin"}.items():
            self.send_header(nombre, valor)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _no(self, codigo=403):
        self._responder(codigo, "text/plain; charset=utf-8", b"No")

    def do_GET(self):
        if not self._es_de_aca():
            return self._no()
        if self.path == "/icono.ico":
            return self._responder(200, "image/x-icon", (AQUI / "icono.ico").read_bytes())
        if self.path == "/textos":  # las traducciones del programa: no llevan nada del usuario
            return self._responder(200, "application/json; charset=utf-8", json.dumps(idiomas.catalogo(), ensure_ascii=False).encode())
        if self.path not in _PAGINAS:
            return self._no(404)
        archivo, tipo = _PAGINAS[self.path]
        self._responder(200, tipo, propio.ruta(archivo).read_bytes())

    def do_POST(self):
        largo = self.headers.get("Content-Length", "")
        if not self._es_de_aca() or self.path != "/orion" or not largo.isdigit() or int(largo) > _ENTRA:
            return self._no()
        try:
            respuesta = self.server.celular.atender(self.rfile.read(int(largo)))
        except Ajeno:
            return self._no()
        self._responder(200, "application/octet-stream", respuesta)

