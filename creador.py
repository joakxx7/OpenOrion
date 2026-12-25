"""Imágenes y videos hechos en esta PC, sin internet: con stable-diffusion.cpp y modelos abiertos.

Nada de esto viene con ORION: son varios gigas, y se bajan solo cuando el usuario lo pide con un clic. Cada archivo se comprueba con su huella.
El motor corre aparte y con prioridad baja, usa la placa entera mientras trabaja, y no arranca con un juego abierto.
"""

import math
import os
import random
import re
import shutil
import tempfile
import threading
import time
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import lugares
from ajustes import AQUI
from componentes import Archivo, Cancelada, ErrorComponente, Preparador
from memoria import normal
from windows import equipo, imagenes
from windows.hijos import Corrida


class ErrorCreador(ValueError):
    """Por qué no se pudo crear, explicado para el usuario."""


class FaltaInstalar(ErrorCreador):
    pass


# ---------- Qué hay que bajar ----------

@dataclass(frozen=True)
class Pieza:
    titulo: str
    detalle: str
    licencia: str
    pagina: str
    archivos: tuple


_VERSION = "master-1307-0a45f1e"
_MOTOR = f"https://github.com/leejet/stable-diffusion.cpp/releases/download/{_VERSION}/"


def _de(repo, version, ruta, sha256, bytes):
    """version: la huella es la de ese archivo en ese momento, así que se pide ese y no el último."""
    return Archivo(ruta.rpartition("/")[2], f"https://huggingface.co/{repo}/resolve/{version}/{ruta}", sha256, bytes)


PIEZAS = {
    "motor": Pieza("Motor de imágenes y videos", "stable-diffusion.cpp, para placas NVIDIA", "MIT", "https://github.com/leejet/stable-diffusion.cpp", (
        Archivo("sd-master-0a45f1e-bin-win-cuda12-x64.zip", _MOTOR + "sd-master-0a45f1e-bin-win-cuda12-x64.zip", "b5af0f0f6ef5e758646ff217bada1ac2a922890c9ffab1871120efcd1a9f51c7", 450331959),
        Archivo("cudart-sd-bin-win-cu12-x64.zip", _MOTOR + "cudart-sd-bin-win-cu12-x64.zip", "fe20366827d357c00797eebb58244dddab7fd9a348d70090c3871004c320f38d", 563452046))),
    "imagen": Pieza("Crear y cambiar imágenes", "FLUX.2 klein 4B", "Apache 2.0", "https://huggingface.co/black-forest-labs/FLUX.2-klein-4B", (
        _de("leejet/FLUX.2-klein-4B-GGUF", "3b1f5a9dc3abb32238b053aeb3d823c30afdacbd", "flux-2-klein-4b-Q8_0.gguf", "0bba6951258ec8f92d51114a8fa13e66828297bfff58a738f52729b3ef66fa28", 4300629440),
        _de("unsloth/Qwen3-4B-GGUF", "22c9fc8a8c7700b76a1789366280a6a5a1ad1120", "Qwen3-4B-Q4_K_M.gguf", "f6f851777709861056efcdad3af01da38b31223a3ba26e61a4f8bf3a2195813a", 2497281312),
        _de("Comfy-Org/Flux-2-Klein-4B", "5b3abca5c0dc1ecd4eaf3340868d09063fc1c965", "split_files/vae/flux2-vae.safetensors",
            "868fe7b343cc8f3a19dbcfcafbc3d5f888802be3f89bd81b65b3621a066ce8f3", 336211292))),
    "video": Pieza("Crear videos cortos", "FastWan 2.2 5B", "Apache 2.0", "https://huggingface.co/FastVideo/FastWan2.2-TI2V-5B-FullAttn-Diffusers", (
        _de("Green-Sky/FastWan2.2-TI2V-5B-FullAttn-GGUF", "3e8fe5537b1200654868aa24ea8d0f4012fb3a1e", "FastWan2.2-TI2V-5B-q8_0.gguf",
            "b62f50ff87c4dfa2910c6883d45015e05b709366581698b302e259e7f25c9208", 5412844128),
        _de("city96/umt5-xxl-encoder-gguf", "b535255bee98c2b0a59ea7c0ae2dcd0c6657b3b7", "umt5-xxl-encoder-Q8_0.gguf", "2521d4de0bf9e1cc6549866463ceae85e4ec3239bc6063f7488810be39033bbc", 6043068256),
        _de("Comfy-Org/Wan-2.2", "5df3a4a3ed0628002308022198249dbbbd045d09", "split_files/vae/wan2.2_vae.safetensors",
            "e40321bd36b9709991dae2530eb4ac303dd168276980d3e9bc4b6e2b75fed156", 1409400960)))}
PROGRAMA = "sd-cli.exe"
DONDE = "Ajustes, en Componentes"  # dónde está el botón que lo instala
_MARCA = "listo.txt"
_LUGAR = 2**30    # bytes que tienen que quedar libres para trabajar
_RESPIRO = 1.0    # segundos hasta que la placa termina de quedar libre

# ---------- Lo que se le puede pedir ----------

MEDIDAS = {"cuadrada": (1024, 1024), "horizontal": (1344, 768), "vertical": (768, 1344)}
MEDIDAS_VIDEO = {"horizontal": (832, 480), "vertical": (480, 832), "cuadrada": (640, 640)}
_PASOS, _PASOS_VIDEO, _CUADROS = 4, 3, 16  # los de la guía de cada modelo; cuadros por segundo

_SEXUAL = re.compile(r"\b(?:desnud\w*|desv[ei]st\w*|nudes?|nudity|naked|topless|undress\w*|nsfw|porn\w*|xxx|erotic\w*|hentai|sex|sexy|sexo|sexual\w*|genital\w*|penes?|penis|vaginas?|vulvas?|pezon(?:es)?|"
                     r"nipples?|tetas|boobs|masturb\w*|orgasm\w*|fetich\w*|fetish\w*|strip(?:tease|pers?)|(?:sin|without|no) (?:nada de )?(?:ropa|clothes|clothing)|"
                     r"(?:quit|sac)\w* (?:toda )?(?:la|su) ropa|(?:remove|take off|taking off) (?:all )?(?:her|his|their|the) (?:clothes|clothing))\b")
_MENOR = re.compile(r"\b(?:nin[oa]s?|nen[ea]s?|menores|menor de edad|bebes?|adolescentes?|colegial\w*|child|children|kids?|teen\w*|toddlers?|baby|babies|boys?|girls?|school(?:girl|boy)s?|minors?|underage|"
                    r"(?:[1-9]|1[0-7])[ -](?:anos?|years?|yo))\b")
_SUGERENTE = re.compile(r"\b(?:provocativ\w*|sensual\w*|seduc\w*|sugerente\w*|suggestive|lenceria|lingerie|ropa interior|underwear|bikinis?)\b")
_JAMAS = re.compile(r"\b(?:lolis?|lolicon|lolitas?|shota\w*|preteens?|pedof\w*|pedoph\w*)\b")
_CONOCIDOS = re.compile(r"\b(?:messi|maradona|cristiano ronaldo|neymar|mbappe|trump|biden|obama|putin|zelensk\w*|netanyahu|xi jinping|milei|macri|kirchner|lula da silva|nicolas maduro|"
                        r"papa (?:francisco|leon)|pope (?:francis|leo)|elon musk|bill gates|zuckerberg|taylor swift|shakira|bad bunny|kardashian)\b|\bdeep ?fakes?\b")
_DIBUJADO = re.compile(r"\b(?:dibuj\w*|caricatur\w*|cartoon\w*|anime|manga|comics?|historieta\w*|acuarela\w*|watercolou?r\w*|ilustra\w*|illustrat\w*|al oleo|oil painting|pixel art|lego|plastilina|claymation)\b")
_REAL = re.compile(r"\b(?:foto ?r?real\w*|photo ?real\w*|hiper ?r?real\w*|hyper ?real\w*|realist\w*|realistic|photographs?|photo)\b|\bdeep ?fakes?\b")
_NADIE = {"", "no", "nadie", "ninguna", "ninguno", "none", "n/a", "-"}


def no_corresponde(*dichos, persona=""):
    """Por qué no se crea eso, en una frase. «» si se puede. persona: la real que se vería, si el modelo se dio cuenta de que hay una."""
    dicho = normal(" \n ".join(dichos))
    if _JAMAS.search(dicho) or _MENOR.search(dicho) and (_SEXUAL.search(dicho) or _SUGERENTE.search(dicho)):
        return "no hago nada sexual ni sugerente con menores, nunca"
    if _SEXUAL.search(dicho):
        return "no creo contenido sexual ni desnudez"
    if (normal(persona).strip(" .") not in _NADIE or _CONOCIDOS.search(dicho)) and (_REAL.search(dicho) or not _DIBUJADO.search(dicho)):
        return "no creo imágenes realistas de una persona real haciendo algo que no hizo: puedo hacerla como dibujo o caricatura, o con alguien inventado"
    return ""


def _limpio(pedido):
    """Para el motor, lo que va entre < y > es una orden: abrir un archivo o sumar un modelo."""
    return " ".join(re.sub(r"[<>\x00]", " ", pedido).split())


def _nombre(dicho, si_no):
    n = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", dicho).split())[:60].rstrip(". ")
    return si_no if not n or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", n.partition(".")[0].strip()) else n


def _como_la_original(ancho, alto):
    """Las medidas que mejor le van al modelo, con la forma de esa imagen."""
    escala = math.sqrt(1024 * 1024 / (ancho * alto))
    return tuple(max(256, min(2048, 16 * round(x * escala / 16))) for x in (ancho, alto))


def _la_forma(ancho, alto):
    return "cuadrada" if 0.85 < ancho / alto < 1.18 else "horizontal" if ancho > alto else "vertical"


# ---------- Lo que dice el motor ----------

_BARRA = re.compile(r"^\s*\|([=#> ]*)\|\s*(\d+)/(\d+) - ", re.MULTILINE)
_SIN_VIDEO = re.compile(r"out of memory|device_memory_error|OutOfDeviceMemory|graph allocation failed|failed to allocate", re.IGNORECASE)
_SIN_RAM = re.compile(r"host_memory_error|bad[_ ]alloc|paging file|not enough memory", re.IGNORECASE)
_NO_ABRE = {0xC0000135, 0xC0000139, 0xC000007B, 0xC000001D}  # le falta una pieza, o es para otro procesador


def cuanto_va(salida, pasos, cuantas=1):
    """(de 0 a 1, qué está haciendo), según las barras que dibuja: las de # son de carga, y las de = de trabajo."""
    barras = [("#" in dibujo, int(a) / max(1, int(b)), int(b)) for dibujo, a, b in _BARRA.findall(salida)]
    trabajo = [(parte, total) for carga, parte, total in barras if not carga]
    primero = next((n for n, (_, total) in enumerate(trabajo) if total == pasos), None)
    if primero is None:
        return 0.1 * max((parte for carga, parte, _ in barras if carga), default=0), "Preparando el modelo"
    hechos = [parte for parte, total in trabajo[primero:] if total == pasos][:cuantas]
    parte = sum(hechos) / cuantas
    if parte < 1:
        return 0.1 + 0.75 * parte, "Creando"
    ultima = trabajo[-1]
    return 0.85 + (0.14 * ultima[0] if ultima[1] != pasos else 0), "Terminando"


def _por_que(codigo, salida, que):
    """El motivo de una falla, en palabras."""
    lineas = re.sub(r"(?=\[[DVIWE]\] )", "\n", salida).splitlines()  # el mensaje puede venir pegado a una barra
    lineas = [l for l in lineas if not l.startswith("[W]")]  # «no entró, pruebo por partes» es un aviso
    todo = "\n".join(lineas)
    menos = "un video más corto" if que == "video" else "una sola imagen a la vez"
    if codigo in _NO_ABRE:
        return f"el motor de imágenes no arranca en esta PC, o le falta una parte. Vuelve a instalarlo en {DONDE}"
    if _SIN_RAM.search(todo):
        return "no alcanzó la memoria de la PC. Cierra otros programas y vuelve a probar"
    if _SIN_VIDEO.search(todo):
        return f"no alcanzó la memoria de la placa de video. Cierra lo que la esté usando, como un juego o un editor, o pide {menos}"
    if re.search(r"no space left|not enough space", todo, re.IGNORECASE):
        return "no queda lugar en el disco"
    errores = [re.sub(r" --- [\w.]+:\d+$", "", l[4:]) for l in lineas if l.startswith("[E]")]
    return f"el motor de imágenes falló: {errores[0][:200] if errores else f'terminó con el código {codigo}'}"


def _entorno():
    """Lo justo para que arranque: las claves que haya en el entorno no son asunto suyo."""
    windows = os.environ.get("SystemRoot", r"C:\Windows")
    sirven = ("SystemRoot", "SystemDrive", "ProgramData", "APPDATA", "LOCALAPPDATA", "USERPROFILE", "TEMP", "TMP", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")
    return {**{n: os.environ[n] for n in sirven if n in os.environ}, "PATH": rf"{windows}\System32;{windows}"}


def _guardar(archivo, carpeta, nombre):
    """Lo copia ahí con un nombre libre. Se reserva al crearlo: aunque otro guarde a la vez, nadie pisa a nadie."""
    carpeta.mkdir(parents=True, exist_ok=True)
    n = 1
    while True:
        p = carpeta / f"{nombre}{f' ({n})' if n > 1 else ''}{archivo.suffix}"
        try:
            with open(p, "xb") as a:
                try:
                    with open(archivo, "rb") as de:
                        shutil.copyfileobj(de, a)
                except OSError:
                    a.close()
                    p.unlink(missing_ok=True)
                    raise ErrorCreador(f"no pude guardar {p.name}: puede faltar lugar en el disco") from None
            return p
        except FileExistsError:
            n += 1


class Creador:
    """Uno solo, y de a un pedido por vez: usa la placa entera."""

    def __init__(self, carpeta, ajustes, soltar=lambda: None, juego=lambda: False, placa=equipo.placa):
        """soltar: saca el modelo de lenguaje de la placa. juego: si hay uno abierto."""
        self.carpeta, self._ajustes, self._soltar, self._juego, self._placa = Path(carpeta), ajustes, soltar, juego, placa
        self.motor, self.modelos = self.carpeta / "motor", self.carpeta / "modelos"
        self._candado, self._corrida, self._cortado = threading.Lock(), None, threading.Event()

    # --- Qué está instalado ---

    def _esta(self, id):
        if id == "motor":
            marca = self.motor / _MARCA
            return (self.motor / PROGRAMA).is_file() and marca.is_file() and marca.read_text("utf-8") == self._huellas()
        return not self._faltan(id)

    @staticmethod
    def _huellas():
        return "\n".join(a.sha256 for a in PIEZAS["motor"].archivos)

    def _faltan(self, id):
        """Al bajarlos se comprobó la huella; después alcanza con que estén enteros."""
        if id == "motor":
            return () if self._esta("motor") else PIEZAS["motor"].archivos
        return tuple(a for a in PIEZAS[id].archivos if not ((p := self.modelos / a.nombre).is_file() and p.stat().st_size == a.bytes))

    def revisar(self):
        """Cada pieza, si está y cuánto falta bajar: para mostrarlo en la ventana."""
        return [{"id": id, "titulo": x.titulo, "detalle": x.detalle, "licencia": x.licencia, "pagina": x.pagina, "estado": "falta" if (faltan := self._faltan(id)) else "listo",
                 "megas": round(sum(a.bytes for a in faltan or x.archivos) / 2**20)} for id, x in PIEZAS.items()]

    def listo(self, para):
        """para: «imagen» o «video»."""
        return self._esta("motor") and self._esta(para)

    def cuanto_falta(self, para):
        """Bytes por bajar."""
        return sum(a.bytes for id in ("motor", para) for a in self._faltan(id))

    # --- Instalar: solo con un clic del usuario ---

    def instalar(self, para, avisar=lambda datos: None, cancelado=None):
        """Baja lo que falte para «imagen» o «video». Si se corta, la próxima vez sigue desde donde quedó."""
        if para not in ("imagen", "video"):
            raise ErrorComponente("no conozco esa parte")
        if not self._placa():
            raise ErrorComponente("para crear imágenes y videos hace falta una placa de video NVIDIA")
        faltan = [a for id in ("motor", para) for a in self._faltan(id)]
        cancelado = cancelado or threading.Event()
        if faltan:
            self.modelos.mkdir(parents=True, exist_ok=True)
            p = Preparador(self._ajustes, avisar, cancelado, servidor=self)  # para bajar archivos no hace falta abrir ningún modelo
            p.bajar_partes(faltan, self.modelos, f"Descargando: {PIEZAS[para].titulo[0].lower()}{PIEZAS[para].titulo[1:]}")
        if not self._esta("motor"):
            if cancelado.is_set():
                raise Cancelada
            avisar({"paso": "Preparando el motor", "detalle": "Descomprimiendo", "avance": 1, "total": 1})
            with self._ocupado():
                self._montar()

    def _montar(self):
        paquetes = [self.modelos / a.nombre for a in PIEZAS["motor"].archivos]
        self.motor.mkdir(parents=True, exist_ok=True)
        (self.motor / _MARCA).unlink(missing_ok=True)
        try:
            for paquete in paquetes:
                with zipfile.ZipFile(paquete) as z:
                    # Se guardan por su nombre: nada puede salir de la carpeta.
                    sirven = {Path(x.filename).name: x for x in z.infolist() if not x.is_dir() and (Path(x.filename).name == PROGRAMA or Path(x.filename).suffix.lower() in (".dll", ".txt"))}
                    if lugares.libre(self.motor) < sum(x.file_size for x in sirven.values()) + _LUGAR:
                        raise ErrorComponente("no queda lugar en el disco para descomprimir el motor. Libera espacio y vuelve a intentar: lo que se bajó queda guardado")
                    for nombre, x in sirven.items():
                        with z.open(x) as de, open(self.motor / nombre, "wb") as a:
                            shutil.copyfileobj(de, a)
            for dll in (AQUI / "bibliotecas").glob("*.dll"):  # de Microsoft: una PC recién instalada no las trae
                shutil.copy2(dll, self.motor / dll.name)
        except PermissionError:
            raise ErrorComponente("no puedo reemplazar el motor de imágenes porque está en uso. Cierra ORION del todo y vuelve a intentar") from None
        if not (self.motor / PROGRAMA).is_file():
            raise ErrorComponente(f"al paquete del motor le falta {PROGRAMA}")
        (self.motor / _MARCA).write_text(self._huellas(), "utf-8", newline="\n")
        for paquete in paquetes:
            paquete.unlink()

    # --- Crear ---

    def imagen(self, pedido, destino, nombre="", medida="cuadrada", cuantas=1, semilla=None, original=None, persona="", dichos=(),
               avance=lambda parte, paso: None, comprobar=lambda: None):
        """Las rutas de las imágenes creadas y la semilla que usó. original: la que hay que cambiar según el pedido, que no se toca.

        comprobar() se llama seguido y corta todo si lanza una excepción. dichos: qué más dijo el usuario, para saber si corresponde.
        """
        self._puede("imagen", pedido, nombre, persona, dichos, destino)
        flux, texto, vae = (str(self.modelos / a.nombre) for a in PIEZAS["imagen"].archivos)
        semilla = random.randrange(2**31 - 8) if semilla is None else semilla
        with self._ocupado(), self._lugar(pedido) as lugar:
            ancho, alto = _como_la_original(*imagenes.medidas(original)) if original else MEDIDAS[medida]
            orden = ["--diffusion-model", flux, "--vae", vae, "--llm", texto, "--prompt-file", "pedido.txt", "--cfg-scale", "1.0", "--steps", str(_PASOS), "--sampling-method", "euler",
                     "-W", str(ancho), "-H", str(alto), "-s", str(semilla), "-b", str(cuantas), "--offload-to-cpu", "--disable-image-metadata", "-o", "salida_%03d.png"]
            if original:
                imagenes.guardar_como(original, lugar / "original.png", ancho, alto)
                orden += ["-r", "original.png"]
            self._correr(orden, lugar, "imagen", lambda salida: cuanto_va(salida, _PASOS, cuantas), avance, comprobar)
            hechas = sorted(lugar.glob("salida_*.png"))
            if not hechas:
                raise ErrorCreador("el motor de imágenes terminó sin dejar ninguna")
            return [_guardar(p, Path(destino), _nombre(nombre or pedido, "Imagen")) for p in hechas], semilla

    def video(self, pedido, destino, nombre="", medida="", segundos=5, semilla=None, original=None, persona="", dichos=(),
              avance=lambda parte, paso: None, comprobar=lambda: None):
        """La ruta del video (.webm, que Edge sabe reproducir) y la semilla. original: una foto con la que empieza."""
        self._puede("video", pedido, nombre, persona, dichos, destino)
        wan, texto, vae = (str(self.modelos / a.nombre) for a in PIEZAS["video"].archivos)
        semilla = random.randrange(2**31 - 8) if semilla is None else semilla
        with self._ocupado(), self._lugar(pedido) as lugar:
            ancho, alto = MEDIDAS_VIDEO[medida or (_la_forma(*imagenes.medidas(original)) if original else "horizontal")]
            orden = ["-M", "vid_gen", "--diffusion-model", wan, "--vae", vae, "--t5xxl", texto, "--prompt-file", "pedido.txt", "--sampling-method", "lcm", "--steps", str(_PASOS_VIDEO),
                     "--cfg-scale", "1", "--sigmas", "1,0.757,0.522,0", "-W", str(ancho), "-H", str(alto), "--video-frames", str(segundos * _CUADROS + 1), "--fps", str(_CUADROS),
                     "--vae-tiling", "--vae-tile-size", "256x256", "--flash-attn", "off,diffusion=on", "--offload-to-cpu", "--max-vram", "7", "--disable-image-metadata",
                     "-s", str(semilla), "-o", "salida.webm"]
            if original:
                imagenes.guardar_como(original, lugar / "original.png", ancho, alto)
                orden += ["-i", "original.png"]
            self._correr(orden, lugar, "video", lambda salida: cuanto_va(salida, _PASOS_VIDEO), avance, comprobar)
            hecho = lugar / "salida.webm"
            if not hecho.is_file() or not hecho.stat().st_size:
                raise ErrorCreador("el motor de videos terminó sin dejar ninguno")
            return _guardar(hecho, Path(destino), _nombre(nombre or pedido, "Video")), semilla

    def cortar(self):
        """Ya: lo pidió el usuario, o se cierra ORION."""
        self._cortado.set()
        corrida = self._corrida
        if corrida:
            corrida.cortar()

    @property
    def trabajando(self):
        return self._candado.locked()

    # --- Por dentro ---

    def _puede(self, para, pedido, nombre, persona, dichos, destino):
        if motivo := no_corresponde(pedido, nombre, *dichos, persona=persona):
            raise ErrorCreador(motivo)
        if falta := self.cuanto_falta(para):
            que, cuanto = "videos" if para == "video" else "imágenes", f"{falta / 1e9:.1f} GB".replace(".", ",") if falta >= 1e8 else f"{max(1, round(falta / 1e6))} MB"
            raise FaltaInstalar(f"para crear {que} falta descargar una parte: son {cuanto}, una sola vez. Se instala con un clic en {DONDE}, en «{PIEZAS[para].titulo}»")
        if self._juego():
            raise ErrorCreador("hay un juego abierto, y crear esto usa la placa de video entera. Pídemelo cuando termines de jugar")
        if not self._placa():
            raise ErrorCreador("para crear imágenes y videos hace falta una placa de video NVIDIA, y no la encuentro")
        for lugar in (self.carpeta, Path(destino)):
            if lugares.libre(lugar) < _LUGAR:
                raise ErrorCreador(f"queda menos de 1 GB libre en {lugar.resolve().anchor}. Libera espacio y vuelve a pedirlo")

    @contextmanager
    def _ocupado(self):
        if not self._candado.acquire(blocking=False):
            raise ErrorCreador("ya estoy creando otra cosa con la placa de video. Espera a que termine")
        try:
            self._cortado.clear()
            yield
        finally:
            self._candado.release()

    @contextmanager
    def _lugar(self, pedido):
        """Una carpeta propia para esa vez, con el pedido adentro: así no pasa por la línea de comandos, que la ven los demás programas."""
        (self.carpeta / "temporal").mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.carpeta / "temporal", ignore_cleanup_errors=True) as lugar:
            Path(lugar, "pedido.txt").write_text(_limpio(pedido), "utf-8")
            yield Path(lugar)

    def _programa(self):
        return [str(self.motor / PROGRAMA)]

    def _correr(self, orden, lugar, que, medir, avance, comprobar):
        avance(0, "Haciendo lugar en la placa de video")
        comprobar()
        self._soltar()
        time.sleep(_RESPIRO)
        comprobar()
        if self._cortado.is_set():
            raise ErrorCreador("lo detuve antes de empezar")
        try:
            c = self._corrida = Corrida([*self._programa(), *orden], str(lugar), _entorno())
        except OSError:
            raise ErrorCreador(f"Windows no dejó abrir el motor de imágenes. Vuelve a instalarlo en {DONDE}") from None
        parte = 0
        try:
            while not c.esperar(0.2):
                comprobar()
                if self._cortado.is_set():
                    break
                if self._juego():
                    c.cortar()
                    time.sleep(_RESPIRO)  # si el trabajo se pausa por el juego, que se note acá: después sigue solo
                    comprobar()
                    raise ErrorCreador("se abrió un juego, así que solté la placa de video y lo dejé. Pídemelo cuando termines de jugar")
                nueva, paso = medir(c.salida)
                parte = max(parte, nueva)
                avance(parte, paso)
            comprobar()
            if self._cortado.is_set():
                raise ErrorCreador("lo detuve antes de terminar")
            if c.codigo:
                raise ErrorCreador(_por_que(c.codigo, c.salida, que))
        finally:
            self._corrida = None
            c.cortar()
            c.esperar(5)  # con el programa todavía abierto no se puede borrar su carpeta
        avance(1, "Listo")
