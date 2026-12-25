"""El servidor de la ventana. Solo atiende en esta PC, y solo a quien tenga la llave de este arranque."""

import json
import logging
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import propio
from ajustes import AQUI
from cerebro.motores import ErrorMotor
from componentes import ErrorComponente

_TIPOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
          ".ico": "image/x-icon"}
_PAGINAS = {"/icono.ico": AQUI / "icono.ico", **{r.removeprefix("ventana"): propio.ruta(r) for r in {*propio.de_fabrica(), *propio.cambiados()} if r.startswith("ventana/")}}
# La página no puede cargar nada de afuera ni ejecutar código que no venga en sus archivos.
_REGLAS = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
           "media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def crear(api, puerto):
    """Si otro programa ya usa ese puerto, toma cualquiera que esté libre."""
    try:
        return Servidor(api, puerto)
    except OSError:
        return Servidor(api, 0)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # en Windows dejaría que dos programas usen el mismo puerto
    request_queue_size = 128     # la ventana pide todos sus archivos de golpe: con los 5 de fábrica, Windows rechaza los que no entran

    def __init__(self, api, puerto):
        super().__init__(("127.0.0.1", puerto), _Manejador)
        self.api = api
        self.llave = secrets.token_urlsafe(32)
        self.escuchando = 0      # ventanas conectadas al canal
        self.cerrado = False

    @property
    def url(self):
        return f"http://127.0.0.1:{self.server_port}/?llave={self.llave}"

    def cerrar(self):
        self.cerrado = True
        self.shutdown()
        self.server_close()

    def handle_error(self, request, client_address):
        logging.debug("La ventana cortó la conexión", exc_info=True)


class _Manejador(BaseHTTPRequestHandler):
    timeout = 60
    server_version, sys_version = "ORION", ""

    def log_message(self, *_):
        pass

    # ---------- Quién puede entrar ----------

    def _es_de_aca(self):
        """Una web cualquiera puede apuntar su dirección a esta PC: por eso se mira con qué nombre llegó."""
        sitios = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        origen = self.headers.get("Origin")
        return self.headers.get("Host") in sitios and (origen is None or urlsplit(origen).netloc in sitios)

    def _tiene_llave(self, llave):
        return secrets.compare_digest(llave.encode(), self.server.llave.encode())

    # ---------- Respuestas ----------

    def _empezar(self, codigo, tipo, largo=None):
        self.send_response(codigo)
        for nombre, valor in {
            "Content-Type": tipo, "Cache-Control": "no-store", "Content-Security-Policy": _REGLAS,
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
            "Cross-Origin-Resource-Policy": "same-origin", **({} if largo is None else {"Content-Length": str(largo)})}.items():
            self.send_header(nombre, valor)
        self.end_headers()

    def _responder(self, codigo, datos):
        cuerpo = json.dumps(datos, ensure_ascii=False, default=str).encode()
        self._empezar(codigo, "application/json; charset=utf-8", len(cuerpo))
        self.wfile.write(cuerpo)

    def do_GET(self):
        partes = urlsplit(self.path)
        if partes.path.startswith("/ver/") and self._es_de_aca():  # una imagen, un audio o un video: la dirección la conoce solo esta ventana
            return self.server.api.visor.mandar(self, partes.path[5:])
        if partes.path == "/":
            permitido = self._es_de_aca() and self._tiene_llave(parse_qs(partes.query).get("llave", [""])[0])
            archivo = _PAGINAS["/index.html"] if permitido else None
        else:
            permitido, archivo = self._es_de_aca(), _PAGINAS.get(partes.path)
        if not permitido:
            return self._responder(403, {"error": "Abre ORION desde su ícono."})
        if not archivo:
            return self._responder(404, {"error": "No existe"})
        cuerpo = archivo.read_bytes()
        self._empezar(200, _TIPOS[archivo.suffix], len(cuerpo))
        self.wfile.write(cuerpo)

    def do_POST(self):
        if not self._es_de_aca() or not self._tiene_llave(self.headers.get("X-Orion", "")):
            return self._responder(403, {"error": "Abre ORION desde su ícono."})
        nombre = self.path.strip("/")
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            if not 0 <= largo <= {"oir": 2_000_000, "cuadro": 3_300_000, "recibir": 101_000_000, "visor_guardar": 8_000_000, "visor_nuevo": 8_000_000, "visor_imagen": 45_000_000}.get(nombre, 200_000):
                raise ValueError("es demasiado largo")
            crudo = self.rfile.read(largo)
            if nombre == "eventos":
                return self._eventos(json.loads(crudo)["desde"])
            if nombre == "decir":  # contesta con sonido: cuatro bytes con las muestras por segundo, y las muestras
                pcm, ritmo = self.server.api.decir(**json.loads(crudo))
                self._empezar(200, "application/octet-stream", len(pcm) + 4)
                self.wfile.write(ritmo.to_bytes(4, "little") + pcm)
                return
            if nombre == "oir":  # cuatro bytes con el largo de los datos, los datos y después el audio
                corte = 4 + int.from_bytes(crudo[:4], "little")
                respuesta = self.server.api.oir(crudo[corte:], **json.loads(crudo[4:corte]))
            elif nombre == "cuadro":  # igual, con un dibujo de la bolita
                corte = 4 + int.from_bytes(crudo[:4], "little")
                respuesta = self.server.api.cuadro(crudo[corte:], **json.loads(crudo[4:corte]))
            elif nombre == "recibir":  # igual, con un archivo
                corte = 4 + int.from_bytes(crudo[:4], "little")
                respuesta = self.server.api.recibir(crudo[corte:], str(json.loads(crudo[4:corte])["nombre"]))
            else:
                pedido = json.loads(crudo or b"{}")
                try:
                    respuesta = self.server.api.atender(nombre, pedido)
                except json.JSONDecodeError as e:  # no es culpa de la ventana: algo guardado no se pudo leer, y tiene que quedar anotado
                    raise RuntimeError(f"no pude leer algo que tenía guardado ({e})") from e
        except (ValueError, ErrorMotor, ErrorComponente) as e:
            return self._responder(400, {"error": str(e)})
        except ConnectionError:
            return
        except Exception as e:
            logging.exception("Al atender /%s", nombre)
            return self._responder(500, {"error": f"Tuve un problema: {e or type(e).__name__}"})
        self._responder(200, respuesta or {})

    def _eventos(self, n):
        """Una línea JSON por cada cosa que pasa, en el momento en que pasa."""
        self._empezar(200, "application/x-ndjson; charset=utf-8")
        self.server.escuchando += 1
        try:
            while not self.server.cerrado:
                nuevos = self.server.api.canal.desde(n, 5)
                if nuevos is None:  # se perdió algo en el medio: la ventana vuelve a pedir el estado completo
                    self.wfile.write(b'{"tipo": "recargar"}\n')
                    return
                for e in nuevos or [{"tipo": "latido"}]:
                    self.wfile.write(json.dumps(e, ensure_ascii=False, default=str).encode() + b"\n")
                    n = e.get("n", n)
                self.wfile.flush()
        except OSError:
            pass  # se cerró la ventana
        finally:
            self.server.escuchando -= 1