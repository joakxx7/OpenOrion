"""Los modelos que puede usar ORION, todos detrás de la misma interfaz.

El cerebro habla con un Motor y no sabe cuál es. Para sumar otro proveedor o un modelo futuro,
alcanza con otra clase que implemente responder() y una línea en Motores.
"""

import base64
import contextlib
import http.client
import json
import os
import queue
import re
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

import idiomas
import red
from ajustes import clave
from cerebro import a_mano, llamacpp, nubes, servidor_modelo
from cerebro.trabajos import Fila
from windows import equipo


class ErrorMotor(Exception):
    """Un problema con el modelo, con un mensaje listo para mostrarle al usuario."""


class SinModelo(ErrorMotor):
    """El modelo no está: falta descargarlo, o Ollama no contesta."""


class SinClave(ErrorMotor):
    """Se eligió Claude y no hay con qué conectarse."""


class Saturada(ErrorMotor):
    """La IA de internet no puede atender ahora: está saturada, se llegó al límite o no hay conexión. El pedido no tiene nada de malo. porque: dicho en corto."""

    def __init__(self, mensaje, porque):
        super().__init__(mensaje)
        self.porque = porque


class _SeTrabo(ErrorMotor):
    """Empezó a repetir siempre lo mismo, y Ollama lo cortó."""


class _PensoDeMas(ErrorMotor):
    """Lleva más de un minuto razonando y no dijo nada. Lleva lo que pensó."""


class _MalEscrita(ErrorMotor):
    """Escribió mal la llamada a una herramienta, y no se pudo leer."""


def _segun(detalle):
    """Qué clase de problema es, por lo que dice el motor."""
    if "exceeds the available context size" in detalle:
        return ErrorMotor("Es más largo de lo que ese modelo puede tener a la vista. Prueba con una parte, o con un modelo que recuerde más.")
    tipo = _SeTrabo if "repeat limit" in detalle else _MalEscrita if re.search("XML syntax|expected element type|parsing tool call|Failed to parse", detalle) else ErrorMotor
    return tipo(f"El motor del modelo devolvió un error: {detalle}")


@dataclass
class Llamada:
    nombre: str
    argumentos: dict
    id: str = ""


@dataclass
class Mensaje:
    rol: str                    # usuario, orion o herramienta
    texto: str = ""
    contexto: str = ""          # del usuario: qué pasaba en la PC en ese momento
    llamadas: list = field(default_factory=list)  # de orion: qué herramientas pidió
    llamada: Llamada | None = None                # de herramienta: a cuál responde
    error: bool = False
    imagenes: list = field(default_factory=list)  # el archivo tal cual: PNG, JPG, WEBP o GIF
    crudo: tuple | None = None  # (motor, contenido), tal como lo devolvió ese modelo
    interno: bool = False       # lo agregó ORION para guiar al modelo; no lo dijo el usuario
    pensado: str = ""           # de orion: lo que razonó antes, para que siga desde ahí al volver de una herramienta


def largo(m):
    """Cuántas letras ocupa, también las de los argumentos: un archivo que escribió entero está ahí."""
    return len(m.texto) + len(m.contexto) + sum(len(json.dumps(x.argumentos, ensure_ascii=False)) for x in m.llamadas)


@dataclass
class Pedido:
    sistema: str
    mensajes: list
    trabajo: object
    herramientas: list = field(default_factory=list)
    fijas: int = 0               # cuántas de las herramientas, desde la primera, van en todos los pedidos
    esquema: dict | None = None  # si está, la respuesta es un JSON con esa forma
    rol: str = "principal"       # principal, ligero, vision o pesado
    pensar: bool = False
    dificil: bool = False        # vale la pena que una de internet razone todo lo que quiera
    maximo: int = 1500
    basta: object = None         # función que mira lo que lleva escrito y dice si con eso ya alcanza


@dataclass
class Respuesta:
    texto: str
    llamadas: list = field(default_factory=list)
    crudo: tuple | None = None
    pensado: str = ""

    def como_mensaje(self):
        return Mensaje("orion", self.texto, llamadas=self.llamadas, crudo=self.crudo, pensado=self.pensado)


class Motor:
    """Interfaz de cualquier modelo."""
    nombre = ""
    local = True
    libre = True   # si ahora mismo no está contestando otra cosa

    def responder(self, pedido, al_decir=lambda trozo: None):
        """Devuelve una Respuesta. Llama a al_decir con cada pedazo de texto que va llegando."""
        raise NotImplementedError

    def sabe(self, capacidad):
        """«vision» o «herramientas»."""
        raise NotImplementedError

    def lugar(self, pedido):
        """Cuántas letras de charla entran además de lo fijo. None si no hay que cuidarlo."""
        return None


_FIN = object()


def _en_otro_hilo(trabajo, generar, cortar=lambda: None):
    """Entrega lo que va dando generar(), que corre en otro hilo: así cancelar es inmediato, aunque del otro lado no contesten nunca."""
    llegan, basta = queue.SimpleQueue(), threading.Event()

    def leer():
        fuente = None
        try:
            fuente = iter(generar())
            for x in fuente:
                if basta.is_set():
                    break
                llegan.put((x, None))
            llegan.put((_FIN, None))
        except Exception as e:
            llegan.put((_FIN, e))
        finally:
            if hasattr(fuente, "close"):
                fuente.close()

    def despertar():
        basta.set()
        llegan.put((_FIN, None))
    try:
        with trabajo.mientras(despertar):
            threading.Thread(target=leer, daemon=True, name="modelo").start()
            while True:
                x, error = llegan.get()
                trabajo.comprobar()
                if error:
                    raise error
                if x is _FIN:
                    return
                yield x
    finally:
        basta.set()
        cortar()


# ---------- Los de esta PC ----------

_TEXTO = "orion-texto:"  # así se llaman los modelos sin la parte que mira imágenes
_PIENSA_HASTA = 60       # segundos: en la charla hay alguien esperando. Con lo que ya pensó, contesta
_PARA_PENSAR = 3000      # fichas de más para los que razonan siempre: si no, se quedan sin lugar antes de contestar
_LOTE = 256              # fichas que lee por vez: con más no va más rápido, y ocupa más


class MotorOllama(Motor):
    """Los modelos que corren acá, con Ollama. Los que se abren sin él (llamacpp.py) se usan igual: para el resto de ORION son uno más."""
    nombre = "local"

    def __init__(self, ajustes):
        self._ajustes = ajustes
        self.servidor = servidor_modelo.Servidor(ajustes)
        self._comienzos = servidor_modelo.Comienzos(self.servidor)
        self.directo = llamacpp.directo
        self._fila, self._cargando = Fila(), threading.Lock()
        self._fichas = {}       # de cada modelo: qué sabe hacer, en qué archivo está y cómo se llama sin la parte de mirar
        self._usados = {}       # para cada cosa, con cuál se atendió la última vez
        self._con, self._carga = None, 0.0  # qué cargó en el motor propio, con qué opciones y cuánto tardó
        self.reducido = False   # modo gaming: solo el modelo ligero, en el procesador
        self.suspendido = False
        self.semilla = None     # la pone el laboratorio, para que una prueba se pueda repetir igual
        self.ultimo_uso = {}
        self._listo = ("", 0)   # cuál quedó cargado, y hasta cuándo
        self._piden = 0         # cuántas veces seguidas se vio que otro programa necesita la placa
        # Los modelos corren en esta PC: ORION no se conecta a un Ollama de otra máquina.
        if urlsplit(ajustes["ollama_url"]).hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ErrorMotor("ollama_url debe apuntar a esta PC (127.0.0.1).")

    # --- Qué modelo usar ---

    @property
    def libre(self):
        return self._fila.libre

    def _guardados(self, dato):
        try:
            return {m["name"]: m[dato] for m in self._json("/api/tags")["models"] if not m["name"].startswith(_TEXTO)}
        except OSError:
            return {}

    def instalados(self):
        return self._guardados("size") | {n: d["bytes"] for n, d in llamacpp.anotados().items() if "@" not in n}  # con @: una IA propia que se está examinando

    def versiones(self):
        """La huella de cada modelo instalado: cambia si se descarga uno nuevo con el mismo nombre."""
        return self._guardados("digest") | {n: d["huella"] for n, d in llamacpp.anotados().items() if "@" not in n}

    def cargados(self):
        d = self.directo
        propio = [{"name": d.abierto, "size": max(d.ocupa, d.pesa), "size_vram": d.ocupa}] if d.abierto else []
        try:
            return propio + [{**m, "name": self._de_quien(m["name"])} for m in self._json("/api/ps")["models"]]
        except OSError:
            return propio

    def con(self):
        """Con qué programa se abre el modelo elegido."""
        return "llama.cpp" if self.modelo() in llamacpp.anotados() else "Ollama"

    def modelo(self, rol="principal"):
        """El que atiende esa clase de pedido. «=nombre» es ese y ningún otro: así se prueba uno recién instalado."""
        if rol[0] == "=":
            return rol[1:]
        if self.reducido:
            rol = "ligero"
        modelos = self._ajustes["modelos"]
        elegido = modelos.get(rol) or modelos["principal"]
        hay = self.instalados()
        if elegido in hay:
            return self._que_ve(elegido, hay) if rol == "vision" else elegido
        if hay.keys() <= llamacpp.anotados().keys():  # Ollama no contesta: lo explica al responder
            return elegido
        if rol != "ligero" and modelos["principal"] in hay:
            return modelos["principal"]
        if rol == "ligero" and self.reducido:
            raise SinModelo("En modo gaming uso solo el modelo ligero, y no está instalado.")
        for otro in (modelos["principal"], modelos["ligero"]):
            if otro in hay:
                return otro
        raise SinModelo(f"Falta descargar el modelo {elegido}. Lo puedes hacer desde Ajustes.")

    def _que_ve(self, elegido, hay):
        """Si el elegido no ve imágenes, otro de los instalados que sí."""
        try:
            return next((m for m in (elegido, *hay) if "vision" in self._ficha(m)["sabe"]), elegido)
        except OSError:
            return elegido

    def sabe(self, capacidad, rol="principal"):
        nombre = {"herramientas": "tools", "vision": "vision", "pensar": "thinking"}[capacidad]
        try:
            return nombre in self._ficha(self.modelo(rol))["sabe"]
        except OSError:
            return False

    def _ficha(self, modelo):
        """Lo que hay que saber de un modelo. Se le pregunta a Ollama una sola vez."""
        if modelo not in self._fichas and (d := llamacpp.anotados().get(modelo)):
            self._fichas[modelo] = {"sabe": d["sabe"], "contexto": d["contexto"], "archivo": llamacpp.marca(d), "texto": ""}
        elif modelo not in self._fichas:
            d = self._json("/api/show", {"model": modelo})
            archivos = re.findall(r"(?m)^FROM .*?sha256-([0-9a-f]{64})\s*$", d.get("modelfile", ""))
            divisible = "vision" in d.get("capabilities", []) and len(archivos) == 2 and d.get("renderer")
            self._fichas[modelo] = {"sabe": d.get("capabilities", []), "archivo": archivos[0] if archivos else "", "texto": None if divisible else "",
                                    "contexto": next((v for c, v in (d.get("model_info") or {}).items() if c.endswith(".context_length")), 0),
                                    **{c: d.get(c) or "" for c in ("renderer", "parser", "parameters")}}
        f = self._fichas[modelo]
        if "piensa" not in f:
            visto = llamacpp.probados().get(modelo, {})
            f["piensa"] = bool(visto.get("piensa"))
            if visto.get("a_mano"):  # dice que sabe usar herramientas, pero en la prueba no le salió
                f["sabe"] = [x for x in f["sabe"] if x != "tools"]
        if f["texto"] is None and self.servidor.propio:
            f["texto"] = self._solo_texto(modelo, f)
        return f

    def que_sabe(self, modelo):
        """Lo que dice saber: «completion» es conversar, y además «tools», «vision», «thinking» o «embedding»."""
        return self._ficha(modelo)["sabe"]

    def recuerda(self, modelo):
        """Cuántas fichas puede tener a la vista, como mucho. 0 si no lo dice."""
        return self._ficha(modelo)["contexto"]

    def archivo_de(self, modelo):
        """Dónde está en el disco, en formato GGUF."""
        d = llamacpp.anotados().get(modelo)
        p = Path(d["archivo"]) if d else llamacpp.de_ollama() / "blobs" / f"sha256-{self._ficha(modelo)['archivo']}"
        if not p.is_file():
            raise ErrorMotor(f"No encuentro el archivo del modelo {modelo}.")
        return p

    def quitar(self, modelo):
        """Lo borra del disco, con su copia sin la parte de mirar."""
        self.servidor.encender()
        self.soltar()
        for m in self._json("/api/tags")["models"]:
            if m["name"] == modelo or m["name"].startswith(f"{_TEXTO}{_en_limpio(modelo)}-"):
                self._json("/api/delete", {"model": m["name"]}, 60, metodo="DELETE")
        self.olvidar()

    def _solo_texto(self, modelo, f):
        """El mismo modelo sin la parte que mira imágenes, que ocupa más de un giga de la placa. Usa el archivo que ya está: no se descarga ni se copia nada."""
        nombre = f"{_TEXTO}{_en_limpio(modelo)}-{f['archivo'][:8]}"
        try:
            hay = [m["name"] for m in self._json("/api/tags")["models"]]
            siguen = {_en_limpio(m) for m in hay} - {_en_limpio(modelo)}
            for viejo in hay:  # de uno que se descargó de nuevo, o que ya se quitó: guardarían su archivo para siempre
                if viejo.startswith(_TEXTO) and viejo != nombre and viejo[len(_TEXTO):].rpartition("-")[0] not in siguen:
                    self._json("/api/delete", {"model": viejo}, metodo="DELETE")
            if nombre not in hay:
                self._json("/api/create", {
                    "model": nombre, "files": {"model.gguf": f"sha256:{f['archivo']}"}, "renderer": f["renderer"], "parser": f["parser"] or f["renderer"],
                    "parameters": _parametros(f["parameters"]), "stream": False}, 60)
            sabe = self._json("/api/show", {"model": nombre}).get("capabilities", [])
            return nombre if set(f["sabe"]) - {"vision"} <= set(sabe) else ""
        except (OSError, ValueError, KeyError):
            return ""

    def _de_quien(self, nombre):
        """El modelo que eligió el usuario, si ese es el mismo sin la parte de mirar."""
        return next((m for m, f in self._fichas.items() if f["texto"] == nombre), nombre)

    def olvidar(self):
        """Se descargó o se quitó un modelo: lo que se sabía de cada uno puede haber cambiado."""
        self._fichas = {}

    def en_memoria(self):
        """El modelo que está listo para contestar enseguida, sin preguntarle a Ollama. None si la placa quedó libre."""
        modelo, hasta = self._listo
        return {"nombre": self._de_quien(modelo), "segundos": round(hasta - time.monotonic())} if time.monotonic() < hasta else None

    def _anotar_listo(self, modelo):
        self._listo = modelo, time.monotonic() + self._minutos * 60

    @property
    def _minutos(self):
        """Cuánto queda cargado sin usarse. Si piensa una IA de internet, este se usa de a ratos: no hay por qué ocupar la placa."""
        minutos = self._ajustes["limites.minutos_cargado"]
        return minutos if self._ajustes["motor"] == "local" else min(minutos, 3)

    def dejar(self):
        """El usuario eligió otra IA: se le devuelve la placa ya, salvo que justo la esté usando."""
        if self._fila.libre and not self._cargando.locked():
            threading.Thread(target=self.soltar, daemon=True).start()

    def soltar(self, menos=None):
        """Saca los modelos de la memoria de video, salvo el que se diga."""
        if self._listo[0] != menos:
            self._listo = ("", 0)
        if self.directo.nombre and self.directo.nombre != menos:
            self.directo.cerrar()
        with contextlib.suppress(OSError):
            for m in self._json("/api/ps")["models"]:
                if m["name"] != menos:
                    self._json("/api/generate", {"model": m["name"], "keep_alive": 0})

    def apagar(self):
        """Devuelve toda la memoria: se cierra ORION, o el usuario quiere la PC entera para un juego."""
        if not self.servidor.propio:
            self.soltar()
        self._listo = ("", 0)
        self.directo.cerrar()
        self.servidor.cerrar()

    def hacer_lugar(self):
        """Se llama cada pocos segundos: si otro programa necesita la placa y el modelo está cargado sin usarse, se la deja."""
        if self.directo.nombre and not self.en_memoria() and self._fila.libre and not self._cargando.locked():
            self.directo.cerrar()  # Ollama los suelta solo cuando pasa su tiempo; el otro motor, no
        p = equipo.placa() if self.en_memoria() and not self.reducido and self._fila.libre else None
        apretada = p and (p["vram_total"] - p["vram_usada"] < 1 or (p["uso"] or 0) > 50)
        self._piden = self._piden + 1 if apretada else 0
        if self._piden >= 3:
            self._piden = 0
            self.soltar()

    # --- Cargarlo ---

    def _cual(self, modelo, mira):
        """Sin la parte de mirar, salvo que haga falta o que ya esté cargado con ella: cambiarlo tardaría más que usarlo."""
        if mira or self._listo[0] == modelo and self.en_memoria():
            return modelo
        return self._ficha(modelo)["texto"] or modelo

    def _cargar(self, modelo, elegido):
        """Que quede ese, y ningún otro, en el motor propio. elegido: cómo se llama el completo."""
        opciones = self._opciones(elegido)
        con = modelo, {c: v for c, v in opciones["options"].items() if c in ("num_ctx", "num_batch", "num_gpu", "num_thread")}
        if [m["name"] for m in self._json("/api/ps")["models"]] == [modelo] and con == self._con:
            return
        self.soltar(menos=modelo)
        empezo = time.monotonic()
        self._json("/api/generate", {"model": modelo, **opciones}, 900)  # uno enorme, desde un disco lento, tarda
        self._con, self._carga = con, time.monotonic() - empezo
        self._comienzos.nuevo(self._ficha(elegido)["archivo"])
        self._anotar_listo(modelo)

    def _preparar(self, pedido):
        """Deja listo el modelo que hace falta. Va por pasos: así cancelar lo corta entre uno y otro. Lo último que da es cuál es y si razona antes."""
        self.servidor.encender()
        yield
        elegido = self._usados[pedido.rol] = self.modelo(pedido.rol)
        with contextlib.suppress(OSError):  # si hay un problema, lo explica al responder
            self._ficha(elegido)
        piensa = pedido.pensar and not self.reducido and self._tiene(elegido, "thinking", False)
        yield
        if elegido in llamacpp.anotados():
            yield from self._abrir_directo(elegido, pedido)
            yield elegido, piensa
            return
        if not self.servidor.propio:
            self.soltar(menos=elegido)  # un solo modelo pesado a la vez
            yield elegido, piensa
            return
        with self._cargando:  # si cancelaron otro a mitad de la carga, primero termina ese paso
            modelo = elegido
            with contextlib.suppress(OSError):  # si hay un problema, lo explica al responder
                modelo = self._cual(elegido, any(m.imagenes for m in pedido.mensajes))
                yield
                self._cargar(modelo, elegido)
                yield
                if self._tiene(elegido, "tools"):
                    self._comienzos.reponer(modelo, self._ficha(elegido)["archivo"], self._opciones(elegido)["options"], pedido.sistema,
                                            _en_esquemas(pedido.herramientas), pedido.fijas)
            yield modelo, piensa

    def _abrir_directo(self, modelo, pedido):
        """Lo mismo, sin Ollama."""
        opciones, hilos = self._opciones(modelo)["options"], self._ajustes["gaming.hilos"] if self.reducido else max(1, (os.cpu_count() or 2) // 2)
        with self._cargando:
            self.soltar(menos=modelo)
            yield
            try:
                yield from self.directo.abrir(modelo, opciones["num_ctx"], hilos, not self.reducido, any(m.imagenes for m in pedido.mensajes))
            except llamacpp.Problema as e:
                raise ErrorMotor(f"No pude abrir {modelo}: {e}.") from None
            self._carga, self.directo.tardo = self._carga + self.directo.tardo, 0.0
            self._anotar_listo(modelo)
            yield
            if self._tiene(modelo, "tools"):
                self.directo.comienzos.reponer(modelo, self._ficha(modelo)["archivo"], opciones, pedido.sistema, _en_esquemas(pedido.herramientas), pedido.fijas)

    def _tiene(self, modelo, que, si_no_se_sabe=True):
        f = self._fichas.get(modelo)
        return que in f["sabe"] if f else si_no_se_sabe

    def calentar(self, sistema="", herramientas=(), fijas=0):
        """Carga el modelo de antemano, con lo que no cambia de un pedido a otro ya leído: así el primero sale tan rápido como los demás."""
        if self.suspendido or not self._fila.libre:
            return
        try:
            if self.servidor.encender() or self.modelo() in llamacpp.anotados():
                for _ in self._preparar(Pedido(sistema, [], None, list(herramientas), fijas)):
                    pass
                return
            modelo = self.modelo()
            if any(m["name"] == modelo for m in self.cargados()):
                return
            self.soltar(menos=modelo)
            cuerpo = {"model": modelo, "messages": [], **self._opciones(modelo, 1)}
            if herramientas:
                cuerpo |= {"messages": _para_ollama(sistema, [Mensaje("usuario", "Hola")]), "tools": _en_esquemas(herramientas), "think": False}
            self._json("/api/chat", cuerpo, 120)
            self._anotar_listo(modelo)
        except (OSError, ErrorMotor):
            pass  # si hay un problema, se explica al responder

    def _contexto(self, modelo):
        """Cuántas fichas puede tener a la vista: las que eligió el usuario, si ese modelo las admite."""
        elegido = min(self._ajustes["contexto"], 8192) if self.reducido else self._ajustes["contexto"]
        return min(elegido, self._fichas.get(modelo, {}).get("contexto") or elegido)

    @staticmethod
    def _tope(contexto, maximo):
        """Lo que escribe sale del mismo lugar que lo que lee: con poco contexto, escribir mucho le haría olvidar el pedido."""
        return min(maximo, max(1500, contexto // 3))

    def _opciones(self, modelo, maximo=1500):
        a = self._ajustes
        maximo += _PARA_PENSAR if self._fichas.get(modelo, {}).get("piensa") else 0
        opciones = {"num_ctx": self._contexto(modelo), "num_predict": maximo, "temperature": a["temperatura"]}
        if self.semilla is not None:
            opciones["seed"] = self.semilla
        if self.reducido:
            opciones |= {"num_gpu": 0, "num_thread": a["gaming.hilos"]}
        else:
            opciones["num_batch"] = _LOTE
        return {"options": opciones, "keep_alive": f"{self._minutos}m"}

    # --- Conversar ---

    def _con_paciencia(self, cuerpo, trabajo, al_decir, basta=None):
        """Si se quedó repitiendo, o escribió mal la llamada a una herramienta, se le pide de nuevo: al segundo intento casi siempre sale."""
        dicho, aparte = [], []

        def decir(trozo):
            dicho.append(trozo)
            al_decir(trozo)
        for quedan in (2, 1, 0):
            aparte.clear()  # si en el intento anterior ya había empezado a hablar, esto se muestra solo si termina en palabras
            try:
                r = self._una_respuesta(cuerpo, trabajo, aparte.append if dicho else decir, basta)
                if aparte and not r.llamadas:
                    al_decir("\n\n" + "".join(aparte))
                return r
            except _PensoDeMas as e:
                *otros, ultimo = cuerpo["messages"]
                cuerpo |= {"think": False, "messages": [*otros, ultimo | {"content": f"{ultimo['content']}\n\n[Ya lo pensaste. Tus notas: {str(e)[-1800:]}\nContesta ahora con eso.]"}]}
            except _SeTrabo:
                if not quedan or "repeat_penalty" in cuerpo["options"]:
                    raise ErrorMotor("El modelo se quedó repitiendo lo mismo. Prueba decirlo de otra forma.") from None
                cuerpo["options"] |= {"temperature": 0.8, "repeat_penalty": 1.1}
            except _MalEscrita:
                if not quedan:
                    raise ErrorMotor("El modelo no logró escribir bien esa orden. Prueba decirla de otra forma.") from None
                cuerpo["options"] |= {"temperature": max(0.4, cuerpo["options"]["temperature"])}
                if self.semilla is not None:
                    cuerpo["options"]["seed"] = self.semilla + 1000 * (3 - quedan)

    def responder(self, pedido, al_decir=lambda trozo: None):
        if self.suspendido:
            raise ErrorMotor("Estoy en modo gaming con el modelo apagado. Atiendo órdenes simples.")
        with self._fila.turno(pedido.trabajo):
            *_, (modelo, piensa) = _en_otro_hilo(pedido.trabajo, lambda: self._preparar(pedido))
            cuerpo = {"model": modelo, "messages": _para_ollama(pedido.sistema, self._que_entre(pedido)), "think": piensa, **self._opciones(self._de_quien(modelo), self._tope(self._contexto(self._de_quien(modelo)), pedido.maximo))}
            if pedido.herramientas:
                cuerpo["tools"] = _en_esquemas(pedido.herramientas)
            if pedido.esquema:
                cuerpo["format"] = pedido.esquema
            return self._con_paciencia(cuerpo, pedido.trabajo, al_decir, pedido.basta)

    def _una_respuesta(self, cuerpo, trabajo, al_decir, basta=None):
        texto, pensado, llamadas, enviado, lector, en_voz_alta = "", "", [], cuerpo, None, _EnVozAlta()
        apura, desde = cuerpo.get("think") and trabajo is not None and trabajo.origen == "charla", None
        if a_mano.hace_falta(cuerpo) and not self._tiene(self._de_quien(cuerpo["model"]), "tools"):
            enviado, lector = a_mano.explicar(cuerpo)
        try:
            for trozo in self._flujo("/api/chat", enviado, trabajo):
                m = trozo.get("message", {})
                llamadas += m.get("tool_calls") or []
                pensado += m.get("thinking") or ""
                if apura and pensado and not texto and not llamadas:
                    desde = desde or time.monotonic()
                    if time.monotonic() - desde > _PIENSA_HASTA:
                        raise _PensoDeMas(pensado)
                dice = en_voz_alta.mas(m.get("content") or "")
                if lector:
                    dice = lector.mas(dice)
                if dice:
                    texto += dice
                    al_decir(dice)
                    if basta and basta(texto):
                        break  # al soltarlo, el motor deja de generar
                if trozo.get("done"):
                    self._medir(cuerpo["model"], trozo, trabajo)
        except _SeTrabo:
            texto = re.sub(r"(?s)(.{1,40}?)\1{5,}\s*$", r"\1", texto)
            if len(texto.strip()) < 20 or "format" in cuerpo:
                raise  # todavía no dijo nada que sirva: se intenta de nuevo
        if lector:
            try:
                llamadas += filter(None, [lector.llamada()])
            except ValueError as e:
                raise _MalEscrita(str(e)) from None
        return Respuesta(texto.rpartition("</think>")[2].strip(), [self._llamada(x) for x in llamadas], pensado=pensado or en_voz_alta.resto())

    def lugar(self, pedido):
        contexto = self._contexto(self._usados.get(pedido.rol))
        maximo = self._tope(contexto, pedido.maximo)
        fijo = len(pedido.sistema) + sum(len(json.dumps(h.esquema)) + len(h.descripcion) for h in pedido.herramientas)
        return (contexto - maximo) * 3 - fijo  # unas tres letras por ficha

    def _que_entre(self, pedido):
        """Si no entra todo en el contexto, acorta los resultados más viejos y lo más largo que escribió: lo último es lo que importa."""
        mensajes = list(pedido.mensajes)
        sobra = sum(map(largo, mensajes)) - self.lugar(pedido)
        for i, m in enumerate(mensajes[:-2]):
            if sobra <= 0:
                break
            corto = m
            if m.rol == "herramienta" and len(m.texto) > 400:
                corto = replace(m, texto=m.texto[:300] + "… (recortado)")
            elif any(len(str(v)) > 600 for x in m.llamadas for v in x.argumentos.values()):
                corto = replace(m, llamadas=[replace(x, argumentos={n: v[:300] + "… (recortado)" if isinstance(v, str) and len(v) > 600 else v
                                                                    for n, v in x.argumentos.items()}) for x in m.llamadas])
            sobra -= largo(m) - largo(corto)
            mensajes[i] = corto
        return mensajes

    @staticmethod
    def _llamada(x):
        f = x["function"]
        argumentos = f.get("arguments") or {}
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos)
            except ValueError:
                pass  # el ejecutor le explica al modelo qué está mal
        return Llamada(f["name"], argumentos, x.get("id") or f"call_{uuid.uuid4().hex[:16]}")

    def _medir(self, modelo, fin, trabajo):
        self._anotar_listo(modelo)
        segundos = fin.get("eval_duration", 0) / 1e9
        self.ultimo_uso = {
            "modelo": self._de_quien(modelo), "leidos": fin.get("prompt_eval_count", 0),
            "leer": round(fin.get("prompt_eval_duration", 0) / 1e9, 2),
            "escritos": fin.get("eval_count", 0),
            "por_segundo": round(fin.get("eval_count", 0) / segundos, 1) if segundos else 0,
            "carga": round(fin.get("load_duration", 0) / 1e9 + self._carga, 2)}
        self._carga = 0.0
        antes = trabajo.uso
        trabajo.uso = {**self.ultimo_uso, **{c: antes.get(c, 0) + self.ultimo_uso[c] for c in ("leidos", "escritos")}}

    # --- Red ---

    def _json(self, ruta, cuerpo=None, espera=8, **mas):
        return servidor_modelo.pedir(self.servidor.url + ruta, cuerpo, espera, **mas)

    def _flujo(self, ruta, cuerpo, trabajo):
        """Las líneas que manda Ollama. Si el modelo está abierto con el otro motor, las suyas, traducidas."""
        otro = llamacpp.Traductor(cuerpo, self.directo) if cuerpo["model"] == self.directo.nombre else None
        datos, cabeceras = json.dumps(otro.cuerpo if otro else cuerpo).encode(), self.directo.cabeceras if otro else {"Content-Type": "application/json"}
        for intento in range(2):
            lugar = urlsplit(self.directo.url if otro else self.servidor.url)
            c = http.client.HTTPConnection(lugar.hostname, lugar.port or 11434, timeout=1800)  # uno que no entra en la placa puede leer mucho rato antes de empezar
            try:
                c.connect()
                break
            except OSError:
                if otro:
                    self.directo.cerrar()
                    raise SinModelo("Se cerró el motor que tenía abierto ese modelo. Prueba de nuevo.") from None
                if intento or not list(_en_otro_hilo(trabajo, lambda: [self.servidor.abrir()]))[0]:
                    raise SinModelo("No pude hablar con el modelo local. Comprueba que Ollama esté "
                                    "instalado y abierto.") from None
        conexion = c.sock

        def leer():
            try:
                c.request("POST", otro.ruta if otro else ruta, datos, cabeceras)
                r = c.getresponse()
                if r.status != 200:
                    detalle = r.read()
                    if r.status == 404 and not otro:
                        raise SinModelo(f"Falta descargar el modelo {cuerpo['model']}.")
                    raise _segun(otro.leer(b"error: " + detalle)["error"] if otro else detalle.decode(errors="replace")[:300])
                for linea in r:
                    trozo = otro.leer(linea) if otro else json.loads(linea)
                    if trozo is None:
                        continue
                    if "error" in trozo:
                        raise _segun(str(trozo["error"]))
                    yield trozo
            except (OSError, http.client.HTTPException, ValueError) as e:
                raise SinModelo("Se cortó la comunicación con el modelo local.") from e
            finally:
                c.close()

        def cortar():
            """Al ver que nadie escucha, el motor deja de generar."""
            try:
                conexion.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass  # ya había terminado
        yield from _en_otro_hilo(trabajo, leer, cortar)


class _EnVozAlta:
    """Algunos modelos escriben lo que van pensando adentro de la respuesta, entre marcas. Lo separa a medida que llega."""
    _EMPIEZA = re.compile(r"\s*(?:<(think|thinking|thought|reasoning)>|\[(THINK)\])")

    def __init__(self):
        self.pensado, self._junto, self._cierre = "", "", None  # None: todavía no se sabe; "": ya está contestando

    def mas(self, trozo):
        """Lo que contesta en ese pedazo."""
        if self._cierre == "":
            return trozo
        self._junto += trozo
        if self._cierre is None:
            m, dicho = self._EMPIEZA.match(self._junto), self._junto.lstrip()
            if m:
                self._cierre, self._junto = f"</{m[1]}>" if m[1] else "[/THINK]", self._junto[m.end():]
            elif dicho and not any(x.startswith(dicho) for x in ("<thinking>", "<thought>", "<reasoning>", "[THINK]")):
                self._cierre = ""
                return self._junto
        if self._cierre and self._cierre in self._junto:
            self.pensado, _, dicho = self._junto.partition(self._cierre)
            self._cierre = ""
            return dicho.lstrip()
        return ""

    def resto(self):
        """Si se cortó antes de contestar, lo que llevaba pensado."""
        return self._junto if self._cierre else self.pensado


def _en_limpio(nombre):
    return re.sub(r"[^\w.-]+", "-", nombre)


def _parametros(texto):
    """Los valores de fábrica de un modelo, que Ollama escribe de a uno por línea."""
    datos = {}
    for linea in texto.splitlines():
        nombre, _, valor = linea.strip().partition(" ")
        with contextlib.suppress(ValueError):
            valor = json.loads(valor.strip())
        datos[nombre] = [*datos[nombre], valor] if isinstance(datos.get(nombre), list) else [valor] if nombre == "stop" else valor
    return datos


def _en_esquemas(herramientas):
    return [{"type": "function", "function": {"name": h.nombre, "description": h.descripcion, "parameters": h.esquema}} for h in herramientas]


def _para_ollama(sistema, mensajes):
    ultimo = max((i for i, m in enumerate(mensajes) if m.rol == "usuario" and not m.interno), default=-1)
    salida = [{"role": "system", "content": sistema}]
    for i, m in enumerate(mensajes):
        if m.rol == "usuario":
            # El contexto de mensajes viejos ya no sirve, y el modelo tiende a imitarlo.
            texto = f"{m.contexto}\n\n{m.texto}" if m.contexto and i == ultimo else m.texto
            salida.append({"role": "user", "content": texto})
            if m.imagenes:
                salida[-1]["images"] = [base64.b64encode(x).decode() for x in m.imagenes]
        elif m.rol == "orion":
            salida.append({"role": "assistant", "content": m.texto})
            if m.pensado and i > ultimo:
                salida[-1]["thinking"] = m.pensado
            if m.llamadas:
                salida[-1]["tool_calls"] = [
                    {"function": {"name": x.nombre, "arguments": x.argumentos}} for x in m.llamadas]
        else:
            salida.append({"role": "tool", "tool_name": m.llamada.nombre, "content": m.texto + idiomas.recuerda()})
    return salida


# ---------- Claude ----------

class MotorClaude(Motor):
    nombre = "claude"
    local = False

    def __init__(self, ajustes):
        self._ajustes = ajustes

    def sabe(self, capacidad, rol="principal"):
        return True

    def responder(self, pedido, al_decir=lambda trozo: None):
        import anthropic  # tarda en cargar y solo hace falta con este motor
        from cerebro.trabajos import Cancelado
        try:
            return self._responder(anthropic, pedido, al_decir, con_crudo=True)
        except (ErrorMotor, Cancelado):
            raise
        except anthropic.BadRequestError as e:
            if "thinking" not in str(e).lower():
                raise ErrorMotor(self._explicar(anthropic, e)) from e
            # La API no aceptó un bloque viejo: se manda la charla solo como texto.
            return self._responder(anthropic, pedido, al_decir, con_crudo=False)
        except Exception as e:
            pedido.trabajo.comprobar()
            raise (SinClave if self._sin_clave(anthropic, e) else ErrorMotor)(self._explicar(anthropic, e)) from e

    def _responder(self, anthropic, pedido, al_decir, con_crudo):
        modelo = self._ajustes["modelo_claude"]
        herramientas = [{"name": h.nombre, "description": h.descripcion, "input_schema": h.esquema}
                        for h in pedido.herramientas]
        if herramientas:
            herramientas.append({"type": "web_search_20260318", "name": "web_search", "max_uses": 5})
        salida = {"effort": self._ajustes["esfuerzo_claude"]}
        if pedido.esquema:
            salida["format"] = {"type": "json_schema", "schema": _esquema_claude(pedido.esquema)}
        extra = {}
        if "haiku" not in modelo:
            # Si el modelo rechaza un pedido, la API reintenta con otro modelo.
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        if herramientas:
            extra["tools"] = herramientas
        mensajes = _para_claude(pedido.mensajes, con_crudo)
        cliente, texto, contenidos = anthropic.Anthropic(api_key=clave("ANTHROPIC_API_KEY") or None), "", []
        while True:
            pedido.trabajo.comprobar()
            contenedor, flujos, r = pedido.trabajo.datos.get("contenedor"), [], None

            def leer():
                with cliente.beta.messages.stream(
                    model=modelo, max_tokens=16000, system=pedido.sistema, messages=mensajes, output_config=salida, cache_control={"type": "ephemeral"},
                    **({"container": contenedor} if contenedor else {}), **extra) as flujo:
                    flujos.append(flujo)
                    yield from flujo
                    yield flujo.get_final_message()
            for evento in _en_otro_hilo(pedido.trabajo, leer, lambda: [f.close() for f in flujos]):
                if evento.type == "text":
                    texto += evento.text
                    al_decir(evento.text)
                elif evento.type == "message":
                    r = evento
                elif evento.type == "content_block_start" and evento.content_block.type == "server_tool_use" and evento.content_block.name == "web_search":
                    pedido.trabajo.emitir("accion", texto="Buscando en internet")
            if r.container:
                pedido.trabajo.datos["contenedor"] = r.container.id
            if r.stop_reason == "refusal":
                raise ErrorMotor("Claude no puede ayudar con ese pedido.")
            if r.stop_reason not in ("end_turn", "tool_use", "pause_turn"):
                raise ErrorMotor(f"La respuesta quedó incompleta ({r.stop_reason}).")
            contenidos.append(r.content)
            antes = pedido.trabajo.uso
            pedido.trabajo.uso = {"modelo": r.model, "leidos": antes.get("leidos", 0) + r.usage.input_tokens,
                                  "escritos": antes.get("escritos", 0) + r.usage.output_tokens}
            if r.stop_reason != "pause_turn":
                break
            mensajes.append({"role": "assistant", "content": r.content})
        llamadas = [Llamada(b.name, b.input, b.id) for b in r.content
                    if b.type == "tool_use" and r.stop_reason == "tool_use"]
        return Respuesta(texto.strip(), llamadas, ("claude", contenidos))

    @staticmethod
    def _sin_clave(anthropic, e):
        return isinstance(e, anthropic.AuthenticationError) or not isinstance(e, anthropic.APIError) and any(x in str(e).lower() for x in ("authentication", "credentials"))

    @staticmethod
    def _explicar(anthropic, e):
        if isinstance(e, anthropic.AuthenticationError):
            return "La clave de Claude no es válida. Revísala en claves.env."
        if isinstance(e, anthropic.NotFoundError):
            return "Ese modelo de Claude no existe. Revisa modelo_claude en config.json."
        if isinstance(e, anthropic.RateLimitError):
            return "Llegaste al límite de uso de Claude. Espera un momento."
        if isinstance(e, anthropic.APIStatusError):
            return f"Claude devolvió un error: {e.message}"
        if isinstance(e, anthropic.APIConnectionError):
            return "No pude conectarme con Claude. Revisa tu internet."
        if "authentication" in str(e).lower() or "credentials" in str(e).lower():
            return ("Falta conectar Claude: agrega tu clave en claves.env y reinicia ORION, "
                    "o vuelve al modelo local.")
        return f"Error inesperado: {e}"


def _esquema_claude(e):
    """La API no acepta límites de cantidad ni de valor, y pide objetos cerrados."""
    if isinstance(e, list):
        return [_esquema_claude(x) for x in e]
    if not isinstance(e, dict):
        return e
    limpio = {k: _esquema_claude(v) for k, v in e.items() if k not in ("minItems", "maxItems", "minimum", "maximum")}
    return limpio | {"additionalProperties": False} if limpio.get("type") == "object" else limpio


def _formato(imagen):
    return ("image/jpeg" if imagen[:2] == b"\xff\xd8" else "image/gif" if imagen[:3] == b"GIF" else
            "image/webp" if imagen[8:12] == b"WEBP" else "image/png")


def _para_claude(mensajes, con_crudo):
    salida, propio = [], False
    for m in mensajes:
        if m.rol == "usuario":
            contenido = [{"type": "image", "source": {
                "type": "base64", "media_type": _formato(x),
                "data": base64.b64encode(x).decode()}} for x in m.imagenes]
            texto = f"{m.contexto}\n\n{m.texto}" if m.contexto else m.texto
            salida.append({"role": "user", "content": [*contenido, {"type": "text", "text": texto}]
                           if contenido else texto})
        elif m.rol == "orion":
            propio = bool(m.crudo and m.crudo[0] == "claude")
            if propio and con_crudo:
                salida += [{"role": "assistant", "content": c} for c in m.crudo[1]]
                continue
            bloques = [{"type": "text", "text": m.texto}] if m.texto else []
            if propio:
                bloques += [{"type": "tool_use", "id": x.id, "name": x.nombre, "input": x.argumentos}
                            for x in m.llamadas]
            if bloques:  # de lo que hizo otro modelo va solo lo que dijo
                salida.append({"role": "assistant", "content": bloques})
        elif propio:
            bloque = {"type": "tool_result", "tool_use_id": m.llamada.id, "content": m.texto + idiomas.recuerda(),
                      "is_error": m.error}
            if salida and salida[-1]["role"] == "user" and isinstance(salida[-1]["content"], list):
                salida[-1]["content"].append(bloque)  # todos los resultados van en un mensaje
            else:
                salida.append({"role": "user", "content": [bloque]})
    return salida


class _Reintentar(Exception):
    """La IA rechazó algo del pedido: se arregla y se prueba de nuevo. args: (qué arreglar, mensaje por si no se puede)."""


def _mensaje_de(cuerpo):
    try:
        d = json.loads(cuerpo)
        d = d[0] if isinstance(d, list) and d else d
        e = d.get("error") or d.get("message") or d.get("detail") or d
        return (e.get("message") or str(e)) if isinstance(e, dict) else str(e)
    except (ValueError, AttributeError):
        return cuerpo[:300].strip()


def _todo_obligatorio(e):
    """Si la forma se puede pedir estricta: las IA que la cumplen a rajatabla no aceptan datos opcionales."""
    if isinstance(e, list):
        return all(map(_todo_obligatorio, e))
    if not isinstance(e, dict):
        return True
    return set(e.get("properties") or ()) <= set(e.get("required") or ()) and all(map(_todo_obligatorio, e.values()))


def _para_nube(sistema, mensajes, quien):
    """La charla como la entiende OpenAI. Lo que contestó esa misma IA vuelve con su razonamiento y sus firmas: Gemini y DeepSeek cortan si les faltan."""
    salida, cambio = llamacpp._mensajes(_para_ollama(sistema, mensajes)), {}
    for b, m in zip(salida[1:], mensajes):
        if m.rol == "orion":
            b.pop("reasoning_content", None)
            suyo = m.crudo[1] if m.crudo and m.crudo[0] == quien else None
            for n, x in enumerate(b.get("tool_calls", ())):
                # Algunas (Mistral) solo aceptan nombres de nueve letras o números.
                nuevo = suyo and m.llamadas[n].id or f"c{len(cambio):08d}"
                cambio[x["id"]] = x["id"] = nuevo
                if suyo and n < len(suyo["firmas"]):
                    x |= suyo["firmas"][n]
            if suyo:
                b |= suyo["razono"]
        elif m.rol == "herramienta":
            b["tool_call_id"] = cambio.get(b["tool_call_id"], b["tool_call_id"])
    return salida


class MotorRemoto(Motor):
    """Cualquier IA que hable como OpenAI, de internet o de otro programa de esta PC. La clave vive en claves.env y el modelo no la ve."""
    local = False
    _AIRE = 8000  # fichas de más: muchas razonan antes de contestar, y eso cuenta dentro del límite. Solo se paga lo que usan
    _ESPERAS = (2, 6)
    _SIGUE_SATURADA = 120  # segundos en que no vale la pena insistirle: se prueba una vez

    def __init__(self, ajustes, ficha):
        self._ajustes = ajustes
        self.nombre = ficha["id"]
        self.ficha = ficha  # {id, nombre, url, clave, modelo}
        self._aca = nubes.en_esta_pc(ficha["url"])
        self._razona = "generativelanguage.googleapis.com" in ficha["url"]  # Gemini razona bastante antes de contestar, salvo que se le pida poco
        self._fallo = -1e9   # cuándo dijo por última vez que no podía atender
        self._arreglos = []  # lo que ya se sabe que esa IA no acepta: no se vuelve a probar en cada pedido

    def sabe(self, capacidad, rol="principal"):
        return capacidad != "vision"  # la pantalla se mira con el modelo de esta PC, para que la captura no salga de acá

    def responder(self, pedido, al_decir=lambda trozo: None):
        api = clave(self.ficha["clave"])
        if not api and not self._aca:
            raise SinClave(f"Falta la clave de {self.ficha['nombre']}: ponla en Ajustes, Inteligencia, o vuelve al modelo local.")
        arreglos, esperas, van = list(self._arreglos), 0, 0
        cuantas = 0 if time.monotonic() - self._fallo < self._SIGUE_SATURADA else len(self._ESPERAS)
        while True:
            cuerpo, lector = self._armar(pedido, arreglos)
            empezo, van = time.monotonic(), van + 1
            try:
                r = self._una_vez(cuerpo, lector, api, pedido, al_decir)
                if isinstance(getattr(pedido.trabajo, "datos", None), dict):  # para saber de quién es la demora
                    pedido.trabajo.datos.setdefault("nube", []).append({"segundos": round(time.monotonic() - empezo, 1), "intentos": van, "letras": len(json.dumps(cuerpo, ensure_ascii=False))})
                self._fallo = -1e9
                self._arreglos = [x for x in arreglos if x not in ("firma", "menos")]
                return r
            except _Reintentar as e:
                arreglo = e.args[0]
                if arreglo == "esperar" and esperas < cuantas:
                    pedido.trabajo.dormir(self._ESPERAS[esperas])
                    esperas += 1
                    continue
                if arreglo == "formato" and "formato" in arreglos:
                    arreglo = "sin_formato"
                if arreglo == "esperar":
                    self._fallo = time.monotonic()
                    raise Saturada(e.args[1], f"{self.ficha['nombre']} está saturado") from None
                if arreglo in arreglos:
                    raise ErrorMotor(e.args[1]) from None
                arreglos.append(arreglo)

    def _armar(self, pedido, arreglos):
        """Lo que se manda, sin lo que esa IA ya dijo que no acepta. Y con qué leer la respuesta, si hubo que explicarle las herramientas por escrito."""
        lector, tope = None, pedido.maximo + self._AIRE * ("menos" not in arreglos)
        if "a_mano" in arreglos:
            simple = {"messages": _para_ollama(pedido.sistema, pedido.mensajes), "tools": _en_esquemas(pedido.herramientas)}
            if pedido.esquema:
                simple["format"] = pedido.esquema
            simple, lector = a_mano.explicar(simple)
            mensajes = llamacpp._mensajes(simple["messages"])
        else:
            mensajes = _para_nube(pedido.sistema, pedido.mensajes, (self.nombre, self.ficha["modelo"]))
        cuerpo = {"model": self.ficha["modelo"], "messages": mensajes, "stream": True, "stream_options": {"include_usage": True}, "temperature": self._ajustes["temperatura"],
                  "max_completion_tokens" if "max_completion_tokens" in arreglos else "max_tokens": tope}
        if self._razona and not pedido.dificil and "esfuerzo" not in arreglos:
            cuerpo["reasoning_effort"] = "low"
        if pedido.herramientas and "a_mano" not in arreglos:
            cuerpo |= {"tools": _en_esquemas(pedido.herramientas), "parallel_tool_calls": True}
        if pedido.esquema:
            if "formato" not in arreglos:
                cuerpo["response_format"] = {"type": "json_schema", "json_schema": {
                    "name": "respuesta", "strict": _todo_obligatorio(pedido.esquema), "schema": _esquema_claude(pedido.esquema)}}
            else:
                mensajes[0]["content"] += "\n\nContesta solo con un JSON válido, sin nada alrededor, con esta forma: " + json.dumps(pedido.esquema, ensure_ascii=False)
                if "sin_formato" not in arreglos:
                    cuerpo["response_format"] = {"type": "json_object"}
        for m in mensajes:
            if m["role"] != "assistant":
                continue
            if "sin_razonar" in arreglos:
                for c in ("reasoning_content", "reasoning", "reasoning_details"):
                    m.pop(c, None)
            elif "razonado" in arreglos:
                m.setdefault("reasoning_content", " ")
            if "firma" in arreglos:  # la que Google da para lo que hizo otro modelo
                for x in m.get("tool_calls", ()):
                    x.setdefault("extra_content", {"google": {"thought_signature": "skip_thought_signature_validator"}})
        return {c: v for c, v in cuerpo.items() if c not in ("stream_options", "parallel_tool_calls", "temperature") or c not in arreglos}, lector

    def _una_vez(self, cuerpo, lector, api, pedido, al_decir):
        cabeceras = {"Content-Type": "application/json", "Accept": "text/event-stream", "User-Agent": red.AGENTE, **({"Authorization": f"Bearer {api}"} if api else {})}
        http_pedido = urllib.request.Request(self.ficha["url"] + "/chat/completions", json.dumps(cuerpo).encode(), cabeceras, method="POST")
        texto, crudo, razono, detalles, llamadas, donde, uso, razon, respuestas, suelto = "", "", {}, [], [], {}, {}, "", [], ""
        en_voz_alta = _EnVozAlta()

        def abrir():
            try:
                r = (red.en_esta_pc if self._aca else red.abrir)(http_pedido, 300)
            except urllib.error.HTTPError as e:
                raise self._error(e.code, e.read().decode("utf-8", "replace"), cuerpo) from None
            except OSError:
                raise Saturada(f"No pude conectarme con {self.ficha['nombre']}. " + ("Fíjate que el programa esté abierto y con su servidor encendido." if self._aca else "Revisa tu internet."), f"no pude conectarme con {self.ficha['nombre']}") from None
            respuestas.append(r)
            yield from r
        for linea in _en_otro_hilo(pedido.trabajo, abrir, lambda: [r.close() for r in respuestas]):
            dato = linea.decode("utf-8", "replace").strip()
            if not dato.startswith("data:"):
                suelto += dato if not dato.startswith((":", "event:", "id:")) else ""
                continue
            dato = dato[5:].strip()
            if dato == "[DONE]":
                break
            try:
                d = json.loads(dato)
            except ValueError:
                continue
            uso, razon = self._leer(d, dato, llamadas, donde, razono, detalles) or uso, next((x["finish_reason"] for x in d.get("choices") or [] if x.get("finish_reason")), razon)
            for x in d.get("choices") or []:
                trozo = en_voz_alta.mas(_solo_texto((x.get("delta") or {}).get("content")))
                crudo += trozo
                if dice := lector.mas(trozo) if lector and trozo else trozo:
                    texto += dice
                    al_decir(dice)
        if suelto and not crudo and not llamadas:  # contestó todo junto, sin ir de a pedazos
            with contextlib.suppress(ValueError):
                d = json.loads(suelto)
                for x in d.get("choices") or []:
                    x["delta"] = x.get("message") or {}
                uso = self._leer(d, suelto, llamadas, donde, razono, detalles) or uso
                crudo = en_voz_alta.mas("".join(_solo_texto(x["delta"].get("content")) for x in d.get("choices") or []))
                if not lector:
                    texto = crudo
                    al_decir(texto)
        salida = [Llamada(x["nombre"], _argumentos(x["args"]), x["id"] or uuid.uuid4().hex[:9]) for x in llamadas if x["nombre"]]
        if lector and not texto:
            pedida, dicho = _a_mano(crudo)
            salida += pedida
            texto = dicho
            if dicho:
                al_decir(dicho)
        antes = pedido.trabajo.uso
        pedido.trabajo.uso = {"modelo": self.ficha["modelo"], "leidos": antes.get("leidos", 0) + (uso.get("prompt_tokens") or 0),
                              "escritos": antes.get("escritos", 0) + (uso.get("completion_tokens") or 0)}
        if not texto.strip() and not salida and razon == "length":
            raise ErrorMotor(f"{self.ficha['nombre']} se quedó sin lugar antes de contestar. Prueba de nuevo o elige otro de sus modelos.")
        if pedido.esquema and not salida:
            texto = _solo_json(texto)
        if detalles:
            razono["reasoning_details"] = detalles
        propio = (self.nombre, self.ficha["modelo"]), {"razono": razono, "firmas": [x["firma"] for x in llamadas if x["nombre"]]}
        return Respuesta(texto.strip(), salida, None if lector else propio, razono.get("reasoning_content") or razono.get("reasoning") or en_voz_alta.resto())

    def _leer(self, d, dato, llamadas, donde, razono, detalles):
        """Suma lo que trae un pedazo, salvo lo que dice. Devuelve cuánto lleva usado, si lo cuenta."""
        if d.get("error"):
            raise ErrorMotor(f"{self.ficha['nombre']}: {_mensaje_de(dato)}")
        for x in d.get("choices") or []:
            delta = x.get("delta") or {}
            for c in ("reasoning_content", "reasoning"):  # se guarda con el nombre que usa cada una: así hay que devolvérselo
                if isinstance(delta.get(c), str) and delta[c]:
                    razono[c] = razono.get(c, "") + delta[c]
            detalles += delta.get("reasoning_details") or []
            for p in delta.get("tool_calls") or []:
                f, i = p.get("function") or {}, p.get("index")
                n = donde.get(i) if i is not None else len(llamadas) - 1 if llamadas and not f.get("name") else None
                if n is None or f.get("name") and p.get("id") and llamadas[n]["id"] not in ("", p["id"]):  # algunas numeran todas igual
                    llamadas.append({"id": "", "nombre": "", "args": "", "firma": {}})
                    n = len(llamadas) - 1
                    if i is not None:
                        donde[i] = n
                ll, args = llamadas[n], f.get("arguments") or ""
                ll["id"] = p.get("id") or ll["id"]
                ll["nombre"] += f.get("name") or ""
                ll["args"] += args if isinstance(args, str) else json.dumps(args)
                if p.get("extra_content"):
                    ll["firma"] = {"extra_content": p["extra_content"]}
        return d.get("usage")

    def _error(self, codigo, texto, cuerpo):
        bajo, quien, dice = texto.lower(), self.ficha["nombre"], _mensaje_de(texto)
        completo = f"{quien} devolvió un error: {dice or f'código {codigo}'}"
        if codigo in (401, 403) or codigo == 400 and re.search(r"(?:incorrect|invalid|valid|wrong|expired)[^.]{0,20}api[ _-]?key|api[ _-]?key[^.]{0,20}(?:incorrect|invalid|not valid|expired|not found)", bajo):
            return SinClave(f"La clave de {quien} no sirve o no tiene permiso. Revísala en Ajustes, Inteligencia.")
        if codigo == 402 or codigo == 429 and re.search(r"insufficient|credit|balance|deplet", bajo):  # «billing» solo no: Gemini lo nombra también cuando es ir muy seguido
            return Saturada(f"Tu cuenta de {quien} se quedó sin saldo. Cárgale en su página, o elige otra IA.", f"tu cuenta de {quien} se quedó sin saldo")
        if codigo in (400, 404, 413, 422, 429):
            if "max_completion_tokens" in bajo and "max_tokens" in cuerpo:
                return _Reintentar("max_completion_tokens", completo)
            if re.search(r"thought[_ ]?signature", bajo):
                return _Reintentar("firma", completo)
            if "reasoning_effort" in cuerpo and re.search(r"reasoning_effort|thinking[_ ]?(?:level|budget|config)", bajo):
                return _Reintentar("esfuerzo", completo)
            if "reasoning" in bajo and "messages" in cuerpo:
                tiene = any({"reasoning_content", "reasoning", "reasoning_details"} & m.keys() for m in cuerpo["messages"])
                if re.search(r"must|missing|required|passed back", bajo):
                    return _Reintentar("razonado", completo)
                if tiene:
                    return _Reintentar("sin_razonar", completo)
            if re.search(r"max_(?:completion_)?tokens|maximum (?:output|context)|tokens per minute|too large", bajo):
                return _Reintentar("menos", f"{quien} no puede recibir tanto de una vez con tu cuenta. Prueba con otro de sus modelos. Dice: {dice}")
            if "response_format" in cuerpo and re.search(r"response_format|json_schema|json mode|json_object|schema", bajo):
                return _Reintentar("formato", f"{quien} no admite respuestas con formato fijo.")
            for campo in ("stream_options", "parallel_tool_calls", "temperature"):
                if campo in cuerpo and campo in bajo:
                    return _Reintentar(campo, completo)
            if "tools" in cuerpo and re.search(r"(?:tool|function)[^.]{0,60}(?:not|n't|un)[ -]?(?:be )?(?:support|available|allowed|enabled)|(?:not|n't) support[^.]{0,40}(?:tool|function)|no endpoints[^.]{0,40}tool", bajo):
                return _Reintentar("a_mano", f"El modelo «{self.ficha['modelo']}» de {quien} no puede usar mis herramientas. Elige otro en Ajustes, Inteligencia.")
        if codigo == 404:
            return ErrorMotor(f"{quien} no encontró el modelo «{self.ficha['modelo']}». Elige otro en Ajustes, Inteligencia.")
        if codigo == 429:
            return Saturada(f"Llegaste al límite de uso de {quien}. Espera un momento o revisa tu saldo.", f"llegaste al límite de uso de {quien}")
        return _Reintentar("esperar", completo) if codigo in (500, 502, 503, 504, 529) else ErrorMotor(completo)


def _solo_texto(contenido):
    """Lo que dice, venga como texto o en partes."""
    return "".join(x.get("text") or "" for x in contenido if isinstance(x, dict) and x.get("type", "text") == "text") if isinstance(contenido, list) else contenido or ""


def _argumentos(escritos):
    try:
        return json.loads(escritos or "{}")
    except ValueError:
        return escritos  # el ejecutor le explica al modelo qué está mal


def _solo_json(texto):
    """El JSON, sin la explicación ni las comillas que algunas le ponen alrededor."""
    m = re.search(r"(?s)\{.*\}|\[.*\]", texto)
    return m[0] if m else texto


def _a_mano(crudo):
    """([la herramienta que pidió], lo que dijo), de una IA que no sabe usarlas y las pide por escrito."""
    lector = a_mano.Lector()
    try:
        dicho = lector.mas(_solo_json(crudo))
        pedida = lector.llamada()
    except (ValueError, AttributeError):
        return [], crudo.strip()  # contestó como siempre
    return ([Llamada(pedida["function"]["name"], pedida["function"]["arguments"], uuid.uuid4().hex[:9])] if pedida else []), dicho


class Motores:
    """Elige con qué modelo se atiende cada cosa."""

    def __init__(self, ajustes):
        self._ajustes = ajustes
        self.local = MotorOllama(ajustes)
        self._todos = {"local": self.local, "claude": MotorClaude(ajustes)}
        self.recargar()

    def recargar(self):
        """Relee las nubes configuradas: el usuario pudo agregar, cambiar o sacar alguna. Conserva local y claude (en las pruebas, el motor de mentira)."""
        self._todos = {k: v for k, v in self._todos.items() if k in ("local", "claude")}
        for f in nubes.validar(self._ajustes["nubes"]):
            self._todos[f["id"]] = MotorRemoto(self._ajustes, f)

    def __getitem__(self, nombre):
        return self._todos.get(nombre) or self.local

    def nombres(self):
        return list(self._todos)

    def para_ver(self, preferido):
        """La pantalla se mira con el modelo local si puede: así la captura no sale de la PC."""
        if self.local.sabe("vision", "vision") and not self.local.suspendido:
            return self.local
        return preferido
