"""Un navegador propio, sin ventana y separado del usuario: no tiene sus sesiones, sus claves ni su historial.

Es Microsoft Edge manejado por tuberías. Sirve para las páginas que necesitan un navegador de verdad y para ver videos.
No entra a la red de la casa (sale siempre por web/salida.py), no descarga archivos y no resuelve CAPTCHAs.
"""

import base64
import json
import msvcrt
import os
import shutil
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from ajustes import CARPETA
from red import SinRed, solo_internet
from web.salida import Salida
from windows import hijos

# Lo que no hace falta para leer un texto: con una conexión lenta, la página carga mucho antes.
PESADO = [f"*.{x}*" for x in ("png", "jpg", "jpeg", "gif", "webp", "avif", "woff", "woff2", "ttf", "mp4", "webm")]
_QUIETO = 60  # segundos sin uso antes de cerrarse


def edge():
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        exe = Path(os.environ.get(base, "")) / "Microsoft/Edge/Application/msedge.exe"
        if exe.is_file():
            return exe
    raise RuntimeError("ORION necesita Microsoft Edge. Se descarga gratis de microsoft.com/edge")


class Navegador:
    """Se abre solo cuando hace falta y se cierra al rato. Varios trabajos pueden usarlo a la vez."""

    def __init__(self, carpeta=CARPETA / "navegador", de_casa=False):
        """de_casa: solo para mirar la propia ventana de ORION, que está en esta PC."""
        self._carpeta, self._de_casa = carpeta, de_casa
        self._candado, self._escribiendo = threading.RLock(), threading.Lock()
        self._proceso = self._tuberia = self._salida = None
        self._esperan, self._numero, self._abiertas, self._ultimo = {}, 0, 0, 0
        self._llego = {}  # cuándo llegó el último dato de cada página
        self._oyen = {}   # quién quiere enterarse de lo que pasa en una página

    # ---------- El programa ----------

    def _abrir(self):
        with self._candado:
            if self._proceso and self._proceso.poll() is None:
                return
            self.cerrar()
            lee, escribe_yo = os.pipe()      # lo que recibe el navegador
            leo_yo, escribe = os.pipe()      # lo que contesta
            suyas = [msvcrt.get_osfhandle(x) for x in (lee, escribe)]
            for h in suyas:
                os.set_handle_inheritable(h, True)
            self._salida = Salida()
            self._proceso = hijos.lanzar(
                [str(edge()), "--headless=new", "--remote-debugging-pipe", f"--remote-debugging-io-pipes={suyas[0]},{suyas[1]}",
                 f"--user-data-dir={self._carpeta}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
                 "--disable-sync", "--mute-audio", "--disable-background-networking", "--disable-component-update",
                 # Todo por la salida propia, también lo que apunte a esta PC, y nada que la esquive.
                 f"--proxy-server=http://{self._salida.direccion}", *([] if self._de_casa else ["--proxy-bypass-list=<-loopback>"]),
                 "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                 "--disable-features=Translate,msEdgeUpdateLaunchServicesPreferredVersion", "--lang=es", "about:blank"],
                None, True, startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": suyas}))
            os.close(lee)
            os.close(escribe)
            self._tuberia = escribe_yo
            threading.Thread(target=self._leer, args=(leo_yo,), daemon=True, name="navegador").start()

    def _leer(self, entrada):
        resto = b""
        while True:
            try:
                trozo = os.read(entrada, 1 << 18)
            except OSError:
                trozo = b""
            if not trozo:
                break
            *mensajes, resto = (resto + trozo).split(b"\0")
            for m in mensajes:
                m = json.loads(m)
                espera = self._esperan.get(m.get("id"))
                if espera:
                    espera["respuesta"] = m
                    espera["llego"].set()
                elif m.get("method") == "Network.dataReceived":
                    self._llego[m["sessionId"]] = time.monotonic()
                elif m.get("sessionId") in self._oyen and m.get("method", "").startswith(("Fetch.", "Runtime.")):
                    threading.Thread(target=self._oyen[m["sessionId"]], args=(m["method"], m["params"]), daemon=True).start()
                elif m.get("method") == "Page.javascriptDialogOpening":
                    threading.Thread(target=self._sin_dialogo, args=(m["sessionId"],), daemon=True).start()
        os.close(entrada)
        for espera in list(self._esperan.values()):  # se cerró: que nadie quede esperando
            espera["llego"].set()

    def _sin_dialogo(self, sesion):
        try:
            self.mandar("Page.handleJavaScriptDialog", {"accept": False}, sesion)
        except SinRed:
            pass

    def mandar(self, metodo, datos=None, sesion=None, trabajo=None, espera=30):
        llego = threading.Event()
        with self._candado:
            self._numero += 1
            n = self._numero
        self._esperan[n] = pedido = {"llego": llego, "respuesta": None}
        try:
            mensaje = {"id": n, "method": metodo, "params": datos or {}, **({"sessionId": sesion} if sesion else {})}
            with self._escribiendo:
                os.write(self._tuberia, json.dumps(mensaje).encode() + b"\0")
            limite = time.monotonic() + espera
            while not llego.wait(0.1):
                if trabajo:
                    trabajo.comprobar()
                if time.monotonic() > limite:
                    raise SinRed("el navegador tardó demasiado", pasajero=True)
        except (OSError, TypeError) as e:
            raise e if isinstance(e, SinRed) else SinRed("se cerró el navegador", pasajero=True) from None
        finally:
            del self._esperan[n]
        r = pedido["respuesta"]
        if r is None:
            raise SinRed("se cerró el navegador", pasajero=True)
        if "error" in r:
            raise SinRed(f"el navegador no pudo: {r['error']['message']}")
        return r["result"]

    def descansar(self):
        """Lo llama ORION cada tanto: si nadie lo usa, no ocupa memoria."""
        with self._candado:
            if self._proceso and not self._abiertas and time.monotonic() - self._ultimo > _QUIETO:
                self.cerrar()

    def cerrar(self):
        with self._candado:
            if not self._proceso:
                return
            self._proceso.kill()
            self._salida.cerrar()
            try:
                self._proceso.wait(5)
                os.close(self._tuberia)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self._proceso = None
            shutil.rmtree(self._carpeta, ignore_errors=True)  # no queda nada de lo que visitó

    # ---------- Páginas ----------

    @contextmanager
    def pagina(self, url, trabajo=None, ancho=1280, alto=900, sin=()):
        """Abre una página y al terminar la cierra. Cada tanda empieza sin las cookies de la anterior. sin: qué no bajar."""
        solo_internet(url)
        with self._nueva(trabajo, ancho, alto, sin) as p:
            p.ir(url)
            yield p

    @contextmanager
    def hoja(self, contenido, trabajo=None, ajena=False, ancho=1280, alto=900):
        """Muestra una página escrita acá, sin salir a internet. ajena: la escribió otro, y no puede correr nada."""
        with self._nueva(trabajo, ancho, alto, ["http:*", "https:*", "ws:*", "wss:*", "file:*"]) as p:  # con los dos puntos: Edge busca esto en cualquier parte, también adentro de una imagen
            if ajena:
                p.mandar("Emulation.setScriptExecutionDisabled", {"value": True})
            marco = p.mandar("Page.getFrameTree")["frameTree"]["frame"]["id"]
            p.mandar("Page.setDocumentContent", {"frameId": marco, "html": contenido}, 90)
            p.hasta("document.readyState == 'complete' && [...document.images].every(i => i.complete)", 40)
            yield p

    @contextmanager
    def encerrada(self, oir, antes="", trabajo=None, ancho=1280, alto=800):
        """Una página que no carga nada por su cuenta: cada cosa que pide se la da, o no, oir(qué pasó, datos, página). antes: código que corre antes que el suyo."""
        with self._nueva(trabajo, ancho, alto, ["ws:*", "wss:*"]) as p:
            self._oyen[p._sesion] = lambda metodo, datos: oir(metodo, datos, p.suelta())
            try:
                p.mandar("Runtime.enable")
                p.mandar("Fetch.enable", {"patterns": [{"urlPattern": "*"}]})
                if antes:
                    p.mandar("Page.addScriptToEvaluateOnNewDocument", {"source": antes})
                yield p
            finally:
                del self._oyen[p._sesion]

    def imagen(self, crudo, tipo, a, minimo=0, trabajo=None):
        """Una imagen pasada a otro tipo: image/png, image/jpeg o image/webp. minimo: cuánto mide como poco su lado mayor, para los dibujos que se agrandan sin perder nada."""
        with self.hoja("", trabajo) as p:
            salida = p.js(f"""(async () => {{
                const i = new Image();
                i.src = "data:{tipo};base64,{base64.b64encode(crudo).decode()}";
                try {{ await i.decode(); }} catch {{ return ""; }}
                const k = Math.max(1, {minimo} / Math.max(i.naturalWidth, i.naturalHeight)), c = document.createElement("canvas"), d = c.getContext("2d");
                c.width = Math.round(i.naturalWidth * k);
                c.height = Math.round(i.naturalHeight * k);
                if ("{a}" === "image/jpeg") {{ d.fillStyle = "#fff"; d.fillRect(0, 0, c.width, c.height); }}
                d.drawImage(i, 0, 0, c.width, c.height);
                return c.toDataURL("{a}", .92);
            }})()""") or ""
        if not salida.startswith(f"data:{a};"):
            raise ValueError("esa imagen está dañada o es de un tipo que no conozco")
        return base64.b64decode(salida.partition(",")[2])

    @contextmanager
    def _nueva(self, trabajo, ancho, alto, sin):
        with self._candado:
            self._abrir()
            self._abiertas += 1
            sola = self._abiertas == 1
        destino = None
        try:
            self.mandar("Browser.setDownloadBehavior", {"behavior": "deny"}, trabajo=trabajo)
            # En su propia ventana: una pestaña de fondo se frena sola y muchas páginas no terminan de cargar.
            destino = self.mandar("Target.createTarget", {"url": "about:blank", "newWindow": True, "width": ancho, "height": alto})["targetId"]
            sesion = self.mandar("Target.attachToTarget", {"targetId": destino, "flatten": True})["sessionId"]
            p = Pagina(self, sesion, trabajo)
            for metodo, datos in (("Page.enable", None), ("Network.enable", None), ("Network.setBlockedURLs", {"urls": [*sin]}),
                                  ("Emulation.setFocusEmulationEnabled", {"enabled": True}),
                                  # Con Windows en oscuro, YouTube carga todo y después recarga la página entera para cambiar de tema.
                                  ("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]}),
                                  *[("Network.clearBrowserCookies", None)] * sola):
                p.mandar(metodo, datos)
            yield p
        finally:
            with self._candado:
                self._abiertas -= 1
                self._ultimo = time.monotonic()
                if not self._abiertas:
                    self._llego.clear()
            if destino:
                try:
                    self.mandar("Target.closeTarget", {"targetId": destino}, espera=5)
                except SinRed:
                    pass


class Pagina:
    def __init__(self, navegador, sesion, trabajo):
        self._navegador, self._sesion, self._trabajo = navegador, sesion, trabajo
        self._desde = time.monotonic()

    def mandar(self, metodo, datos=None, espera=30):
        return self._navegador.mandar(metodo, datos, self._sesion, self._trabajo, espera)

    def suelta(self):
        """La misma, para usarla desde otro hilo: que se cancele el trabajo no la corta en la mitad."""
        return Pagina(self._navegador, self._sesion, None)

    def ir(self, url):
        self._desde = time.monotonic()
        falla = self.mandar("Page.navigate", {"url": url}).get("errorText")
        if falla and "ABORTED" not in falla:
            raise SinRed(f"el navegador no pudo entrar ({falla.removeprefix('net::')})", pasajero=True)

    def recargar(self):
        """La carga otra vez. Lo que ya había bajado entero no se vuelve a bajar."""
        self._desde = time.monotonic()
        self.mandar("Page.reload")

    def quieta(self):
        """Hace cuántos segundos que no le llega nada."""
        return time.monotonic() - max(self._desde, self._navegador._llego.get(self._sesion, 0))

    def bajar_todo(self):
        """Desde ahora también lo que se había dejado afuera."""
        self.mandar("Network.setBlockedURLs", {"urls": []})

    def js(self, codigo, espera=30):
        r = self.mandar("Runtime.evaluate", {"expression": codigo, "returnByValue": True, "awaitPromise": True}, espera)
        if "exceptionDetails" in r:
            raise SinRed(f"la página no contestó bien: {r['exceptionDetails'].get('text', '')}")
        return r["result"].get("value")

    def hasta(self, codigo, segundos=15, espera=30):
        """Espera a que esa expresión sea cierta. Devuelve su valor, o None si no llegó."""
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            try:
                valor = self.js(codigo, espera)
            except SinRed:
                valor = None  # está cambiando de página
            if valor:
                return valor
            self.dormir(0.25)
        return None

    def dormir(self, segundos):
        if self._trabajo:
            self._trabajo.dormir(segundos)
        else:
            time.sleep(segundos)

    def foto(self, area=None):
        """PNG de la página, o de un rectángulo (x, y, ancho, alto)."""
        datos = {"format": "png"}
        if area:
            datos["clip"] = dict(zip(("x", "y", "width", "height"), area), scale=1)
        return base64.b64decode(self.mandar("Page.captureScreenshot", datos)["data"])

    def imprimir(self):
        """La página como PDF, en hojas A4 salvo que ella pida otra cosa."""
        return base64.b64decode(self.mandar("Page.printToPDF", {"printBackground": True, "preferCSSPageSize": True, "paperWidth": 8.27, "paperHeight": 11.69}, 90)["data"])
