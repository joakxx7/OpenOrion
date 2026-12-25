"""Por dónde sale a internet el navegador propio: cada conexión de una página pasa por acá, y ninguna llega a la red de la casa.

No alcanza con mirar la dirección que se abre: después la página puede redirigir, abrir recuadros o conectarse por su
cuenta, y el nombre de un sitio puede apuntar a cualquier lado. Acá se mira con quién se conecta de verdad cada una.
"""

import select
import socket
import socketserver
import threading
import urllib.parse
import urllib.request

import red

_ENCABEZADO = 1 << 16  # lo más largo que puede ser el encabezado de un pedido
_CALLADOS = 120        # segundos sin que nadie mande nada antes de cortar


class _Conexion(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(30)
        cabeza = b""
        while b"\r\n\r\n" not in cabeza:
            trozo = self.request.recv(8192)
            if not trozo or len(cabeza) > _ENCABEZADO:
                return
            cabeza += trozo
        cabeza, _, resto = cabeza.partition(b"\r\n\r\n")
        pedido, *datos = cabeza.decode("latin-1").split("\r\n")
        metodo, destino, version = pedido.split(" ")
        tunel = metodo == "CONNECT"
        lugar = urllib.parse.urlsplit(f"//{destino}" if tunel else destino)
        if not lugar.hostname or not tunel and lugar.scheme != "http":
            return  # no es un pedido del navegador propio
        try:
            afuera = _conectar(lugar.hostname, lugar.port or 80)
        except ValueError as e:
            motivo = str(e).encode()
            self.request.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Type: text/plain; charset=utf-8\r\nConnection: close\r\n"
                                 b"Content-Length: %d\r\n\r\n" % len(motivo) + motivo)
            return
        with afuera:
            if tunel:
                self.request.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            else:  # al sitio se le pide solo la ruta, y una conexión por pedido: la siguiente se vuelve a comprobar
                ruta = "/" + "".join(destino.split("/", 3)[3:])
                datos = [d for d in datos if d.partition(":")[0].lower() not in ("connection", "proxy-connection")]
                resto = "\r\n".join([f"{metodo} {ruta} {version}", *datos, "Connection: close", "", ""]).encode("latin-1") + resto
            if resto:
                afuera.sendall(resto)
            self._pasar(afuera)

    def _pasar(self, afuera):
        """Lleva y trae hasta que los dos terminaron de mandar."""
        otro, espera = {self.request: afuera, afuera: self.request}, _CALLADOS
        while otro and (listos := select.select(list(otro), [], [], espera)[0]):
            for s in listos:
                trozo = s.recv(1 << 16)
                if trozo:
                    otro[s].sendall(trozo)
                else:  # el otro todavía puede estar terminando
                    otro.pop(s).shutdown(socket.SHUT_WR)
                    espera = 5


def _conectar(sitio, puerto):
    proxy = urllib.request.getproxies().get("https")
    if not proxy:
        return red.conectar(sitio, puerto)
    # Windows tiene puesto un proxy: la conexión es con él, y le pide llegar al sitio.
    red.solo_internet(f"https://{f'[{sitio}]' if ':' in sitio else sitio}:{puerto}")
    donde = urllib.parse.urlsplit(proxy)
    s = socket.create_connection((donde.hostname, donde.port or 80), 20)
    s.sendall(f"CONNECT {sitio}:{puerto} HTTP/1.1\r\nHost: {sitio}:{puerto}\r\n\r\n".encode())
    contesta = b""
    while b"\r\n\r\n" not in contesta:
        trozo = s.recv(4096)
        if not trozo:
            break
        contesta += trozo
    if b" 200" not in contesta.partition(b"\r\n")[0]:
        s.close()
        raise ConnectionError("el proxy no llega a ese sitio")
    return s


class Salida(socketserver.ThreadingTCPServer):
    daemon_threads, request_queue_size = True, 128

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Conexion)
        self.direccion = f"127.0.0.1:{self.server_address[1]}"
        threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True, name="salida del navegador").start()

    def handle_error(self, *_):
        pass  # una conexión que se corta no es un problema de ORION: el navegador ya se entera

    def cerrar(self):
        self.shutdown()
        self.server_close()