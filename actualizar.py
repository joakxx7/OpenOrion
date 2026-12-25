"""Actualizaciones: mira si hay una versión nueva y, si el usuario acepta, la instala.

Busca en el GitHub de OpenOrion, o en la dirección que haya puesto el usuario. Solo lee ese archivo: no manda ningún dato.
En esa dirección va un JSON: {"version": "2.1.0", "url": "https://…/ORION-Setup.exe", "sha256": "…", "notas": "…"}
Cada instalador se guarda al usarlo: si una versión nueva no convence, se puede volver a la de antes.
"""

import json
import re
import subprocess
import threading
import time
from datetime import date, datetime
from urllib.parse import urlsplit

import red
from ajustes import CARPETA, VERSION
from componentes import Archivo, bajar

GUARDADOS = CARPETA / "instaladores"  # los deja el propio instalador: ORION-Setup-2.0.0.exe
DE_FABRICA = "https://raw.githubusercontent.com/joakxx7/OpenOrion/main/version.json"
_AL_EMPEZAR = 300  # segundos: recién abierto tiene otras cosas que hacer
_BAJADO = CARPETA / "descargas" / "ORION-Setup.exe"


def direccion(ajustes):
    return ajustes["actualizaciones_url"] or DE_FABRICA


def _segura(url):
    partes = urlsplit(url)
    if partes.scheme != "https" and partes.hostname != "127.0.0.1":
        raise ValueError("la dirección de actualizaciones tiene que empezar con https://")
    return url


def _numeros(version):
    return [int(x) for x in version.split(".")]


def buscar(url):
    if not url:
        raise ValueError("no hay una dirección de actualizaciones. También puedes actualizar abriendo un ORION-Setup.exe "
                         "más nuevo: conserva tus datos")
    try:
        with red.abrir(_segura(url)) as r:
            datos = json.loads(r.read(100_000))
    except OSError:
        raise ValueError("no pude conectarme con el sitio de actualizaciones") from None
    if (not isinstance(datos, dict) or not re.fullmatch(r"\d+(\.\d+){1,3}", str(datos.get("version")))
            or not re.fullmatch(r"[0-9a-fA-F]{64}", str(datos.get("sha256")))):
        raise ValueError("el sitio de actualizaciones contestó algo que no entiendo")
    return {"version": datos["version"], "url": _segura(str(datos.get("url"))), "sha256": datos["sha256"].lower(),
            "notas": str(datos.get("notas", ""))[:2000], "hay": _numeros(datos["version"]) > _numeros(VERSION)}


def instalar(datos, avance, cancelado):
    """Baja el instalador, comprueba que sea el anunciado y lo abre. Él cierra ORION y lo vuelve a abrir."""
    _abrir(bajar(Archivo("ORION-Setup.exe", datos["url"], datos["sha256"], 0), _BAJADO, avance, cancelado))


def _abrir(instalador, *mas):
    subprocess.Popen([str(instalador), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS", "/ABRIR=1", *mas])  # sin eso, el modelo local abierto lo frena


class Vigia:
    """Una vez por día mira si salió una versión nueva, y la ofrece una sola vez. Nunca la instala sin un clic."""

    def __init__(self, memoria, ajustes, gaming, avisar):
        self._memoria, self._ajustes, self._gaming, self._avisar = memoria, ajustes, gaming, avisar
        self._desde = time.monotonic() + _AL_EMPEZAR

    def revisar(self):
        """La llama el vigilante cada pocos segundos; casi siempre no hay nada que hacer."""
        hoy = date.today().isoformat()
        if time.monotonic() < self._desde or self._gaming.activo or not self._ajustes["avisos.versiones"] or self._memoria.meta("version_dia") == hoy:
            return
        self._memoria.meta("version_dia", hoy)
        threading.Thread(target=self.mirar, daemon=True, name="versiones").start()

    def mirar(self):
        try:
            datos = buscar(direccion(self._ajustes))
        except ValueError:  # sin internet o sin respuesta: será mañana
            return
        if datos["hay"] and self._memoria.meta("version_ofrecida") != datos["version"]:
            self._memoria.meta("version_ofrecida", datos["version"])
            self._avisar({"tipo": "version_nueva", "version": datos["version"], "notas": datos["notas"]})


# ---------- Volver atrás ----------

def _guardadas():
    """[(versión, archivo)], de la más nueva a la más vieja."""
    # Las de cuando se llamaba Jarvis no cuentan: buscarían los datos en la carpeta de antes.
    pares = ((re.fullmatch(r"ORION-Setup-(\d+(?:\.\d+){1,3})", p.stem), p) for p in GUARDADOS.glob("*.exe"))
    return sorted(((m[1], p) for m, p in pares if m), key=lambda x: _numeros(x[0]), reverse=True)


def anteriores():
    return [{"version": v, "momento": datetime.fromtimestamp(p.stat().st_birthtime).isoformat(timespec="seconds")} for v, p in _guardadas() if v != VERSION]


def volver(version):
    archivo = dict(_guardadas()).get(version)
    if not archivo:
        raise ValueError("esa versión no está guardada")
    _abrir(archivo)


def ordenar(cuantas=3):
    """Al abrir ORION: el instalador ya usado se borra, y de los guardados quedan los últimos."""
    for archivo in (_BAJADO, *GUARDADOS.glob("JARVIS-Setup*.exe"), *(p for v, p in _guardadas()[cuantas:] if v != VERSION)):
        try:
            archivo.unlink(missing_ok=True)
        except OSError:  # todavía se está cerrando: será la próxima
            pass
