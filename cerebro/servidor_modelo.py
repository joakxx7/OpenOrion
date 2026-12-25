"""El motor de los modelos: el mismo Ollama que ya está instalado, abierto por ORION para él solo y preparado para ocupar lo menos posible.

Atiende en un puerto propio, que solo se ve desde esta PC, y se cierra junto con ORION. Si no se puede abrir, o si en ollama_url hay
otro, se usa ese.
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import red
from ajustes import CARPETA
from windows import equipo, hijos, ollama, ventanas

DE_FABRICA = "http://127.0.0.1:11434"
_ESPERA = 25      # segundos que puede tardar en empezar a contestar
_DESCANSO = 600   # si no se pudo abrir, cuánto esperar para volver a probar


def programa():
    """Dónde está Ollama. None si no está instalado."""
    propio = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama.exe"
    otro = None if propio.is_file() else shutil.which("ollama")
    return propio if propio.is_file() else otro and Path(otro)


def pedir(url, cuerpo=None, espera=8, metodo=None):
    """Le habla a un motor de esta PC. Si contesta de a varias líneas, devuelve la última."""
    pedido = urllib.request.Request(url, json.dumps(cuerpo).encode() if cuerpo is not None else None, {"Content-Type": "application/json"}, method=metodo)
    with red.en_esta_pc(pedido, espera) as r:
        return json.loads((r.read().strip().splitlines() or [b"{}"])[-1])


def _contesta(url, espera=2):
    try:
        red.en_esta_pc(url + "/api/version", espera).close()
        return True
    except OSError:
        return False


def abrir_ollama(url):
    """El de siempre: si está instalado pero cerrado, lo abre y espera a que conteste."""
    url = url.rstrip("/")
    if _contesta(url):
        return True
    app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/Ollama/ollama app.exe"
    if not app.is_file():
        return False
    subprocess.Popen([str(app), "--hide"], env=os.environ | {"OLLAMA_MODELS": str(ollama.carpeta().resolve())})
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        time.sleep(0.5)
        if _contesta(url):
            return True
    return False


def en_ram():
    """Megas de memoria común para no releer todo al ir y venir entre dos pedidos distintos. Se usan solo con un modelo cargado."""
    total = equipo.memoria()["total"]
    return 1024 if total > 24 else 512 if total > 12 else 0


class Servidor:
    """Abre ese Ollama, lo vigila y lo cierra."""

    def __init__(self, ajustes):
        self._ajustes, self._candado = ajustes, threading.RLock()
        self._corrida, self._direccion, self._pid, self._hasta = None, "", 0, 0.0
        self.estados = CARPETA / "modelo"
        heredado = os.environ.get("ORION_MOTOR", "")
        self._apagado = heredado == "no"
        if heredado.count("|") == 2:  # el laboratorio usa el que ya abrió ORION
            self._direccion, pid, estados = heredado.split("|")
            self._pid, self.estados = int(pid), Path(estados)
        self.recuerda = en_ram() // 512  # cuántos pedidos distintos puede haber en el medio sin que olvide el anterior

    @property
    def propio(self):
        return bool(self._direccion)

    @property
    def url(self):
        return self._direccion or self._ajustes["ollama_url"].rstrip("/")

    def encender(self):
        """Lo abre, si no estaba. Devuelve si quedó andando: si no, queda el Ollama de siempre."""
        with self._candado:
            if self._direccion and (not self._corrida or not self._corrida.esperar(0)):
                return True
            self._corrida, self._direccion, self._pid = None, "", 0
            exe = programa()
            if self._apagado or not exe or self.url != DE_FABRICA or time.monotonic() < self._hasta:
                return False
            try:
                if self._abrir(exe) or self._abrir(exe):  # dos veces, por si justo otro programa tomó ese puerto
                    return True
            except OSError:
                pass
            self._hasta = time.monotonic() + _DESCANSO
            return False

    def _abrir(self, exe):
        self.estados.mkdir(parents=True, exist_ok=True)
        if ollama.fija().is_junction():  # si los mudó una versión de antes, el Ollama de la PC no se había enterado
            ollama.apuntar(ollama.fija().resolve())
        with socket.create_server(("127.0.0.1", 0)) as s:
            puerto = s.getsockname()[1]
        url, limite = f"http://127.0.0.1:{puerto}", time.monotonic() + _ESPERA
        corrida = hijos.Corrida([str(exe), "serve"], exe.parent, self._entorno(puerto))
        while time.monotonic() < limite and not corrida.esperar(0.05):
            if _contesta(url, 0.25):
                self._corrida, self._direccion, self._pid = corrida, url, corrida.pid
                return True
        corrida.cortar()
        return False

    def _entorno(self, puerto):
        propio = {
            "OLLAMA_HOST": f"127.0.0.1:{puerto}",
            "OLLAMA_MODELS": str(ollama.carpeta().resolve()),  # la verdadera: a través de un enlace no los encuentra
            "OLLAMA_NOPRUNE": "1",      # si no, al abrirse borra lo que quedó a medio descargar
            "OLLAMA_NO_CLOUD": "1",     # nada de lo que se le pide sale de esta PC
            "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NUM_PARALLEL": "1",
            "OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0",  # lo que lleva leído ocupa la mitad
            "OLLAMA_GPU_OVERHEAD": str(2**30),  # un giga de la placa queda siempre para los demás programas
            # Para el programa que Ollama usa por debajo.
            "LLAMA_ARG_CACHE_RAM": str(en_ram()), "LLAMA_ARG_CTX_CHECKPOINTS": "6", "LLAMA_ARG_SLOT_SAVE_PATH": str(self.estados)}
        if equipo.placa():
            propio["OLLAMA_VULKAN"] = "0"  # con NVIDIA alcanza CUDA, y buscar la placa de las dos formas a veces tarda un minuto y medio
        return {c: v for c, v in os.environ.items() if not c.upper().endswith(("_KEY", "_TOKEN"))} | propio

    def abrir(self):
        """Que haya un motor contestando: el propio o, si no se puede, el de siempre."""
        return self.encender() or (_contesta if self._apagado else abrir_ollama)(self.url)

    def cerrar(self):
        """Lo cierra con lo que tenga cargado: no queda nada suyo en la memoria."""
        with self._candado:
            corrida, self._corrida = self._corrida, None
            if corrida:
                self._direccion, self._pid = "", 0
                corrida.cortar()

    def para_otro(self):
        """Lo que va en ORION_MOTOR para que otro proceso de ORION use este mismo."""
        return f"{self._direccion}|{self._pid}|{self.estados}" if self._direccion else "no"

    def puerto_de(self, archivo):
        """En qué puerto atiende el programa que tiene cargado ese modelo. 0 si no se encuentra."""
        for pid in equipo.hijos_de(self._pid):
            orden = ventanas.orden_de(pid)
            puerto = re.search(r"--port (\d+)", orden)
            if puerto and archivo in orden:
                return int(puerto[1])
        return 0


# ---------- Lo que se lee igual en cada pedido ----------

_OTRA = {"type": "function", "function": {"name": "zzz", "description": "zzz", "parameters": {"type": "object", "properties": {}}}}
_GUARDADOS = 5   # de unos 200 MB cada uno


def _huella(*partes):
    return hashlib.sha256(json.dumps(partes, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]


class Comienzos:
    """Las herramientas y las instrucciones, ya leídas por el modelo y guardadas en el disco.

    Leerlas de nuevo lleva varios segundos de placa a fondo cada vez que se carga el modelo; reponerlas, un cuarto de segundo. No hay
    nada del usuario ahí adentro: la charla empieza después.
    """

    def __init__(self, servidor):
        self._servidor = servidor
        self._puerto, self._usos, self._numero = 0, {}, 0

    def nuevo(self, archivo):
        """Se acaba de cargar un modelo: todavía no leyó nada."""
        self._usos, self._puerto = {}, self._servidor.puerto_de(archivo)

    def reponer(self, modelo, archivo, opciones, sistema, herramientas, fijas):
        """Antes de un pedido: si el modelo no tiene a mano ese comienzo, lo pone. fijas: cuántas de las herramientas van siempre."""
        self._numero += 1
        todo = _huella(sistema, herramientas)
        hace, self._usos[todo] = self._numero - self._usos.get(todo, -99), self._numero
        if hace <= 1 + self._servidor.recuerda or not fijas or not self._puerto:
            return
        nucleo, base = herramientas[:fijas], (archivo, [opciones.get(c) for c in ("num_ctx", "num_batch", "num_gpu")])
        corto, largo = _huella(base, nucleo) + ".bin", _huella(base, nucleo, sistema) + ".bin"
        cual = largo if len(herramientas) == fijas else corto
        try:
            if (self._servidor.estados / cual).is_file():
                self._poner(cual)
            else:
                self._leer(modelo, opciones, sistema, nucleo, corto, largo)
                if cual == corto:
                    self._poner(corto)
        except (OSError, ValueError, KeyError):  # sin esto anda igual, solo que lee todo cada vez
            self._puerto = 0
            with contextlib.suppress(OSError):
                (self._servidor.estados / cual).unlink()

    def _motor(self, ruta, cuerpo, espera=60):
        return pedir(f"http://127.0.0.1:{self._puerto}{ruta}", cuerpo, espera)

    def _en_fichas(self, modelo, opciones, sistema, herramientas, dicho):
        """Ese pedido tal como lo lee el modelo."""
        r = pedir(self._servidor.url + "/api/chat", {
            "model": modelo, "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": dicho}], "tools": herramientas,
            "think": False, "stream": False, "options": {**opciones, "num_predict": 1}, "_debug_render_only": True}, 60)
        return self._motor("/tokenize", {"content": r["_debug_info"]["rendered_template"], "parse_special": True})["tokens"]

    def _poner(self, nombre):
        self._motor("/slots/0?action=restore", {"filename": nombre})
        with contextlib.suppress(OSError):  # el laboratorio no puede tocar nada de afuera
            os.utime(self._servidor.estados / nombre)

    def _leer(self, modelo, opciones, sistema, nucleo, corto, largo):
        """Lee lo que no cambia y lo guarda en dos puntos: después de la última herramienta fija, y justo donde empieza la charla."""
        def fichas(herramientas, dicho):
            return self._en_fichas(modelo, opciones, sistema, herramientas, dicho)
        una = fichas(nucleo, "1")
        for nombre, otra in ((corto, fichas([*nucleo, _OTRA], "1")), (largo, fichas(nucleo, "x"))):
            iguales = next((i for i, (a, b) in enumerate(zip(una, otra)) if a != b), 0)
            if iguales < 300:
                raise ValueError("no hay casi nada que valga la pena guardar")
            if (self._servidor.estados / nombre).is_file():
                self._poner(nombre)
                continue
            self._motor("/completion", {"prompt": una[:iguales], "n_predict": 0, "cache_prompt": True, "id_slot": 0}, 300)
            self._motor("/slots/0?action=save", {"filename": nombre})
        with contextlib.suppress(OSError):
            for viejo in sorted(self._servidor.estados.glob("*.bin"), key=lambda p: p.stat().st_mtime)[:-_GUARDADOS]:
                viejo.unlink()
