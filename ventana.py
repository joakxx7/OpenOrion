"""La ventana de ORION: Edge sin barras, con un perfil propio que no se mezcla con el del usuario."""

import os
import subprocess
import threading
import time

from ajustes import CARPETA
from web.navegador import edge
from windows import ventanas

TITULO = "ORION"  # el <title> de la página


def _abiertas():
    """Las de este ORION: Edge con su perfil. Una página que se llame igual en el navegador del usuario no cuenta."""
    perfil = str(CARPETA / "ventana").lower()
    return [v.id for v in ventanas.ventanas()
            if v.titulo == TITULO and v.exe == "msedge.exe" and perfil in ventanas.orden_de(v.pid).lower()]


class Ventana:
    def __init__(self, url):
        self._url = url
        self._candado = threading.Lock()
        self._id = None

    @property
    def id(self):
        """La ventana abierta, o None."""
        if not self.sigue:
            self._id = next(iter(_abiertas()), None)
            ventanas.propias.clear()
            if self._id:
                ventanas.propias.add(self._id)
        return self._id

    @property
    def sigue(self):
        """Si la última que se conoció sigue abierta. No busca: se puede preguntar seguido."""
        return bool(self._id) and ventanas.titulo_de(self._id) == TITULO

    @property
    def a_la_vista(self):
        return bool(self.id) and not ventanas.user32.IsIconic(self.id)

    def mostrar(self, minimizada=False):
        """La trae al frente; si estaba cerrada, la abre. minimizada: solo que esté abierta, sin ponerse adelante."""
        with self._candado:
            if self.id:
                return minimizada or ventanas.activar(self.id)
            adelante = ventanas.user32.GetForegroundWindow()
            como = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=7) if minimizada else None
            subprocess.Popen([
                str(edge()), f"--app={self._url}", f"--user-data-dir={CARPETA / 'ventana'}", "--window-size=1280,820",
                "--no-first-run", "--no-default-browser-check", "--disable-background-mode", "--disable-save-password-bubble",
                # Minimizada tiene que seguir escuchando y avisando a tiempo.
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
                "--autoplay-policy=no-user-gesture-required",  # hablar sin esperar un clic
                *os.environ.get("ORION_EDGE", "").split()], startupinfo=como)   # lo último, para las pruebas
            limite = time.monotonic() + 20
            while time.monotonic() < limite:
                if self.id:
                    if minimizada:
                        self._abajo(adelante)
                    return True
                time.sleep(0.05 if minimizada else 0.2)
            return False

    def _abajo(self, adelante):
        """Edge a veces se muestra igual al abrirse: se la baja, y el teclado vuelve a donde lo tenía el usuario."""
        u, limite = ventanas.user32, time.monotonic() + 1.5
        while time.monotonic() < limite:
            if not u.IsIconic(self._id):
                u.ShowWindow(self._id, 7)
            ahora = u.GetForegroundWindow()
            if adelante and ahora != adelante and (not ahora or ahora == self._id or u.IsIconic(ahora) or not u.IsWindowVisible(ahora) or time.monotonic() > limite - 1.4):
                ventanas.activar(adelante)
                return
            time.sleep(0.05)

    @staticmethod
    def cerrar_anteriores():
        """Si ORION se cerró de golpe pudo quedar su ventana, que ya no sirve: cada arranque usa otra llave."""
        for id in _abiertas():
            ventanas.cerrar(id)

    def cerrar(self):
        if self.id:
            ventanas.cerrar(self.id)