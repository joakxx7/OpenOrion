"""Un sitio web de mentira, dentro de esta PC: para probar descargas y modelos sin internet y sin gastar."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Sitio:
    """with Sitio(atender) as url. atender(ruta, cuerpo, cabeceras) devuelve (código, cabeceras, bytes).

    Si Content-Length promete más de lo que llega, para el que baja es una conexión cortada.
    """

    def __init__(self, atender):
        self.pedidos = []

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(yo):
                crudo = yo.rfile.read(int(yo.headers.get("Content-Length") or 0))
                cuerpo = json.loads(crudo) if crudo else None
                self.pedidos.append((yo.path, cuerpo, dict(yo.headers)))
                codigo, cabeceras, salida = atender(yo.path, cuerpo, yo.headers)
                yo.send_response(codigo)
                for nombre, valor in {"Content-Length": len(salida), **cabeceras}.items():
                    yo.send_header(nombre, str(valor))
                try:
                    yo.end_headers()
                    yo.wfile.write(salida)
                except OSError:
                    pass  # el que pedía se fue: también se prueba

            do_POST = do_DELETE = do_GET

        self._servidor = type("Servidor", (ThreadingHTTPServer,), {"request_queue_size": 128})(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self._servidor.server_port}"

    def __enter__(self):
        threading.Thread(target=self._servidor.serve_forever, args=(0.05,), daemon=True).start()
        return self

    def __exit__(self, *_):
        self._servidor.shutdown()
        self._servidor.server_close()


def en_json(datos, codigo=200):
    return codigo, {"Content-Type": "application/json"}, json.dumps(datos).encode()


def en_lineas(*datos):
    return 200, {"Content-Type": "application/x-ndjson"}, b"".join(json.dumps(d).encode() + b"\n" for d in datos)
