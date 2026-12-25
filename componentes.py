"""Las piezas que ORION necesita además de sí mismo: Ollama, los modelos Qwen y el oído.

Usa lo que ya está instalado, baja lo que falta de sus sitios oficiales, comprueba cada archivo y sigue una
descarga cortada desde donde quedó. Lo usan el instalador (ORION.exe --preparar) y Ajustes → Componentes.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import lugares
import red
from ajustes import AQUI, CARPETA, OIDO
from boca import ARCHIVOS, CARPETA_VOZ, Boca
from cerebro import llamacpp
from cerebro.motores import ErrorMotor
from cerebro.servidor_modelo import Servidor, pedir, programa
from web.navegador import edge
from voz import ARCHIVOS_PARAKEET, PARAKEET, Oido
from windows import equipo, hijos, neuronal


@dataclass(frozen=True)
class Archivo:
    nombre: str
    url: str
    sha256: str
    bytes: int


def _voz(nombre, sha256, bytes):
    return Archivo(nombre, f"https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{nombre}", sha256, bytes)


OLLAMA = Archivo("OllamaSetup.exe", "https://github.com/ollama/ollama/releases/download/v0.40.25/OllamaSetup.exe",
                 "60604424688d1f4faf091db6fc83b7c995124f2f5880ef49385108cd8fad2489", 0)
OLLAMA_MINIMA = (0, 17, 0)  # desde acá entiende los modelos Qwen 3.5
WHISPER = Archivo("whisper-bin-x64.zip",
                  "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip",
                  "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b", 0)
VOCES = {a.nombre: a for a in (
    _voz("ggml-base-q5_1.bin", "422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898", 0),
    _voz("ggml-small-q5_1.bin", "ae85e4a935d7a567bd102fe55afc16bb595bdb618e11b2fc7591bc08120411bb", 0),
    _voz("ggml-large-v3-turbo-q5_0.bin", "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2", 0))}
_SHERPA = "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
MOTOR_VOZ = Archivo("sherpa-onnx-v1.13.8-win-x64-shared-MT-Release.tar.bz2", _SHERPA + "v1.13.8/sherpa-onnx-v1.13.8-win-x64-shared-MT-Release.tar.bz2",
                    "6dffdc715a4465b989446a6105265d2cb345e7101591a17d35534b6758f6e8df", 0)
VOZ = Archivo("sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2", _SHERPA + "tts-models/sherpa-onnx-supertonic-3-tts-int8-2026-05-11.tar.bz2",
              "82fa96f91c4ef8abaae3a14a3f4153facf88bed821d1f7331cec2700f432c427", 0)
OIDO_FINO = Archivo("sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2", _SHERPA + "asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2",
                    "a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1", 0)
# Tamaño aproximado de cada descarga, en MB, para mostrar cuánto falta y comprobar el espacio.
_MEGAS = {"OllamaSetup.exe": 2011, "whisper-bin-x64.zip": 9, "ggml-base-q5_1.bin": 57, "ggml-small-q5_1.bin": 181,
          "ggml-large-v3-turbo-q5_0.bin": 547, MOTOR_VOZ.nombre: 24, VOZ.nombre: 123, OIDO_FINO.nombre: 466, "qwen3.5:0.8b": 1230, "qwen3.5:2b": 2500, "qwen3.5:4b": 3100,
          "qwen3.5:9b": 6100, "qwen3.5:27b": 16280, "qwen3.5:35b": 20550}
_OLLAMA_OCUPA = 6000  # megas: mientras se instala están los dos, el instalador y lo instalado. Lo demás ocupa lo que baja
_TITULOS = {"ggml-base-q5_1.bin": "Oído básico", "ggml-small-q5_1.bin": "Oído rápido",
            "ggml-large-v3-turbo-q5_0.bin": "Oído preciso"}
# Las piezas que hablan y escuchan sin la placa de video: qué son, en qué carpeta van y qué archivos hacen falta.
_NEURONALES = {"sonido": ("Motor de la voz y el oído", "MOTOR_VOZ", "", neuronal.DLL), "voz": ("Voz de ORION", "VOZ", CARPETA_VOZ, ARCHIVOS),
               PARAKEET: ("Oído de ORION", "OIDO_FINO", PARAKEET, ARCHIVOS_PARAKEET)}
PERFILES = ("ligera", "equilibrada", "avanzada")
_MARGEN = 2048  # megas que siempre tienen que quedar libres
_PAUSA = 1.0  # segundos antes de reintentar; se duplica con cada falla
# Lo que dice Ollama cuando el problema es la conexión: vale la pena insistir.
_DE_RED = re.compile(r"no such host|dial tcp|connect|timeout|timed out|deadline|unreachable|EOF|max retries|reset|handshake|misbehaving", re.IGNORECASE)


class ErrorComponente(Exception):
    """Un problema al preparar algo, explicado para el usuario."""


class SinConexion(ErrorComponente):
    """Se cortó, y con insistir no alcanzó. Lo que se bajó queda guardado."""


class Cancelada(Exception):
    pass


def recomendado(ficha):
    """El perfil que mejor le va a esa PC."""
    if ficha["vram"] >= 9.5 and ficha["ram"] >= 15 and (ficha["hilos"] or 4) >= 12:
        return "avanzada"
    return "equilibrada" if ficha["vram"] >= 5.5 or ficha["ram"] >= 15 else "ligera"


def recomendar(ficha, perfil):
    """Qué modelos convienen en esa PC. ficha: lo que devuelve equipo.ficha()."""
    vram, ram, avanzada = ficha["vram"], ficha["ram"], perfil == "avanzada"
    if vram >= 22:
        principal = "qwen3.5:27b"
    elif vram >= 9.5:
        principal = "qwen3.5:9b"
    elif vram >= 5.5:
        principal = "qwen3.5:4b"
    else:  # sin placa de video capaz, trabaja el procesador
        principal = "qwen3.5:2b" if ram >= 7.5 else "qwen3.5:0.8b"
    chico = "qwen3.5:2b" if ram >= 7.5 else "qwen3.5:0.8b"
    if perfil == "ligera":
        principal = "qwen3.5:4b" if vram >= 5.5 else chico
        return {"modelos.principal": principal, "modelos.ligero": principal, "modelos.oido": "ggml-small-q5_1.bin",
                "modelos.oido_preciso": "", "contexto": 8192}
    return {"modelos.principal": principal, "modelos.ligero": chico, "modelos.oido": PARAKEET if ram >= 7.5 else "ggml-small-q5_1.bin",
            "modelos.oido_preciso": "ggml-large-v3-turbo-q5_0.bin" if avanzada else "",
            # Con más no contesta mejor, y ocupa la placa todo el tiempo: 330 MB de video por cada 8192 con qwen3.5:9b.
            "contexto": 16384 if vram >= 5.5 or ram >= 15 else 8192}


# ---------- Descargas ----------

def huella(archivo):
    with open(archivo, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def bajar(a, destino, avance=lambda bytes, total: None, cancelado=None, intentos=6, esperando=lambda motivo, segundos: None, abrir=red.abrir):
    """Baja un archivo y comprueba que sea exactamente el esperado, si se sabe su huella. Si se corta, sigue desde donde quedó."""
    cancelado = cancelado or threading.Event()
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and huella(destino) == a.sha256:
        return destino
    parcial, fallas, motivo = destino.with_name(destino.name + ".parte"), 0, ""
    while fallas < intentos:
        if cancelado.is_set():
            raise Cancelada
        antes, es_la_red = parcial.stat().st_size if parcial.exists() else 0, True
        try:
            completo = _traer(a.url, parcial, antes, avance, cancelado, abrir)
            if completo:
                if not a.sha256 or huella(parcial) == a.sha256:
                    parcial.replace(destino)
                    return destino
                parcial.unlink()
                motivo, antes, es_la_red = "el archivo llegó dañado", 0, False
                fallas += 2  # con probar una vez más alcanza: no tiene sentido bajarlo entero seis veces
            else:
                motivo = "se cortó la conexión"
        except urllib.error.HTTPError as e:
            motivo, es_la_red = f"el sitio contestó {e.code}", e.code in (408, 429) or e.code >= 500
        except OSError as e:
            if getattr(e, "winerror", None) == 112 or getattr(e, "errno", None) == 28:
                raise ErrorComponente("no queda lugar en el disco") from None
            motivo = "no hay conexión con el sitio"
        avanzo = parcial.exists() and parcial.stat().st_size > antes
        fallas = 0 if avanzo else fallas + 1  # mientras avance, vale la pena insistir
        if fallas < intentos:
            esperando(motivo, min(30, 2 ** fallas))
            if cancelado.wait(_PAUSA * min(30, 2 ** fallas)):
                raise Cancelada
    raise (SinConexion if es_la_red else ErrorComponente)(f"no pude bajar {a.nombre}: {motivo}. Lo que ya se bajó queda guardado para seguir después")


def _traer(url, parcial, desde, avance, cancelado, abrir):
    """Baja lo que falta. Devuelve si llegó hasta el final."""
    pedido = urllib.request.Request(url, headers={"User-Agent": red.AGENTE, **(
        {"Range": f"bytes={desde}-"} if desde else {})})
    try:
        respuesta = abrir(pedido, 30)
    except urllib.error.HTTPError as e:
        if e.code == 416 and desde:  # ya estaba completo
            return True
        raise
    with respuesta as r:
        if r.status != 206:
            desde = 0  # ese sitio no sabe retomar: se empieza de nuevo
        largo = r.headers.get("Content-Length")
        total = desde + int(largo) if largo else 0
        with open(parcial, "ab" if desde else "wb") as f:
            while trozo := r.read(262144):
                if cancelado.is_set():
                    raise Cancelada
                f.write(trozo)
                desde += len(trozo)
                avance(desde, total)
    return not total or desde >= total


def firmante(archivo):
    """Quién firmó un programa, según Windows. '' si la firma falta o no es válida."""
    orden = ("$f = Get-AuthenticodeSignature -LiteralPath $env:ORION_ARCHIVO; "
             "if ($f.Status -eq 'Valid') { $f.SignerCertificate.Subject }")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", orden], capture_output=True, text=True,
                       env={**os.environ, "ORION_ARCHIVO": str(archivo)}, creationflags=subprocess.CREATE_NO_WINDOW)
    return r.stdout.strip()


# ---------- Preparar ----------

def _sacar(paquete, destino, nombres):
    """De un .tar.bz2 saca solo los archivos que hacen falta. Se guardan por su nombre: nada puede salir de la carpeta."""
    destino.mkdir(parents=True, exist_ok=True)
    with tarfile.open(paquete, "r:bz2") as t:
        for x in t:
            nombre = x.name.rpartition("/")[2]
            if x.isfile() and nombre in nombres:
                parcial = destino / f"{nombre}.parte"
                with t.extractfile(x) as de, open(parcial, "wb") as a:
                    shutil.copyfileobj(de, a)
                parcial.replace(destino / nombre)


def _ocupan(piezas):
    """(megas de los modelos, megas de lo demás): van en carpetas distintas, y pueden ser discos distintos."""
    modelos = sum(p["megas"] for p in piezas if ":" in p["id"])
    return modelos, sum(_OLLAMA_OCUPA if p["id"] == "ollama" else p["megas"] for p in piezas if ":" not in p["id"])


class Preparador:
    def __init__(self, ajustes, avisar=lambda datos: None, cancelado=None, servidor=None):
        """servidor: el motor que ya tiene abierto ORION. Sin eso abre uno, que se cierra al terminar el programa."""
        self._ajustes, self._avisar = ajustes, avisar
        self.cancelado = cancelado or threading.Event()
        self._servidor = servidor or Servidor(ajustes)
        self._hecho, self._total, self._ultimo = 0.0, 1.0, 0.0
        self._ritmo = []
        self.capas = set()  # las partes del modelo de Ollama que se está bajando

    # --- Qué hay y qué falta ---

    def _json(self, ruta, cuerpo=None, espera=8, **mas):
        return pedir(self._servidor.url + ruta, cuerpo, espera, **mas)

    def version_ollama(self):
        """'' si no está instalado."""
        try:
            return self._json("/api/version", espera=2)["version"]
        except (OSError, ValueError, KeyError):
            pass
        exe = programa()
        if not exe:
            return ""
        r = subprocess.run([str(exe), "--version"], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        m = re.search(r"(\d+\.\d+\.\d+)", r.stdout + r.stderr)
        return m[1] if m else "instalado"

    def _modelos(self):
        directos = set(llamacpp.anotados())
        try:
            return {m["name"] for m in self._json("/api/tags")["models"]} | directos
        except (OSError, ValueError, KeyError):  # con Ollama cerrado, se mira lo que tiene guardado
            manifiestos = llamacpp.de_ollama() / "manifests"
            partes = [p.relative_to(manifiestos).parts for p in manifiestos.glob("*/*/*/*")]
            return directos | {f"{'' if sitio == 'registry.ollama.ai' else sitio + '/'}{'' if de == 'library' else de + '/'}{modelo}:{etiqueta}" for sitio, de, modelo, etiqueta in partes}

    def _qwen(self):
        return list(dict.fromkeys(m for m in (self._ajustes["modelos.principal"], self._ajustes["modelos.ligero"]) if m))

    def _voces(self):
        return list(dict.fromkeys(m for m in (self._ajustes["modelos.oido"], self._ajustes["modelos.oido_preciso"]) if m))

    def revisar(self):
        """Cada pieza, si está y cuánto hay que bajar."""
        return self._piezas(self.version_ollama(), self._modelos())

    def _piezas(self, version, hay):
        numeros = tuple(int(x) for x in re.findall(r"\d+", version)[:3])
        piezas = [{"id": "ollama", "titulo": "Ollama, el motor de los modelos",
                   "estado": "falta" if not version else "viejo" if numeros and numeros < OLLAMA_MINIMA else "listo",
                   "detalle": version, "megas": _MEGAS[OLLAMA.nombre]}]
        for m in self._qwen():
            uso = "para todo" if m == self._ajustes["modelos.principal"] else "para el modo gaming"
            piezas.append({"id": m, "titulo": f"Modelo {m}", "estado": "listo" if m in hay else "falta",
                           "detalle": uso, "megas": _MEGAS.get(m, 0)})
        propias = [dll.name for dll in (AQUI / "bibliotecas").glob("*.dll")]
        completo = all((OIDO / n).is_file() for n in ("whisper-server.exe", "whisper.dll", *propias))
        voces = self._voces()
        for id in ("sonido", "voz", *(PARAKEET for v in voces if v == PARAKEET)):
            titulo, que, carpeta, archivos = _NEURONALES[id]
            esta = all((OIDO / carpeta / x).is_file() for x in archivos) and not (OIDO / carpeta / neuronal.FALLA).exists()
            piezas.append({"id": id, "titulo": titulo, "estado": "listo" if esta else "falta", "detalle": "", "megas": _MEGAS[globals()[que].nombre]})
        de_whisper = [v for v in voces if v != PARAKEET]
        if de_whisper:
            piezas.append({"id": "whisper", "titulo": "Programa del oído local", "estado": "listo" if completo else "falta",
                           "detalle": "", "megas": _MEGAS[WHISPER.nombre]})
        for v in de_whisper:
            piezas.append({"id": v, "titulo": _TITULOS.get(v, v), "estado": "listo" if (OIDO / v).is_file() else "falta",
                           "detalle": "", "megas": _MEGAS.get(v, 0)})
        return piezas

    # --- Preparar todo ---

    def elegir(self, perfil):
        """Deja en los ajustes los modelos que convienen para ese perfil."""
        for clave, valor in {"perfil": perfil, **recomendar(equipo.ficha(), perfil)}.items():
            self._ajustes.cambiar(clave, valor)

    def preparar(self, reparar=False):
        """Instala lo que falte y prueba que todo ande. reparar: vuelve a comprobar también lo que ya está."""
        self._decir("Revisando qué hace falta", 0)
        piezas = self.revisar()
        faltan = [p for p in piezas if p["estado"] != "listo"]
        self._total = sum(p["megas"] for p in faltan) + 300 or 1  # la prueba final también lleva su tiempo
        modelos, resto = _ocupan(faltan)
        self._espacio((llamacpp.de_ollama(), modelos), (CARPETA, resto))
        for p in piezas:
            if self.cancelado.is_set():
                raise Cancelada
            falta = p["estado"] != "listo"
            if p["id"] == "ollama":
                if falta:
                    self._instalar_ollama()
            elif p["id"] == "whisper":
                if falta or reparar:
                    self._instalar_whisper()
            elif p["id"] in _NEURONALES:
                if falta or reparar and self._no_anda(p["id"]):
                    self._instalar_neuronal(p["id"])
            elif p["id"] in VOCES:
                if falta or reparar:
                    self._bajar(VOCES[p["id"]], OIDO / p["id"], f"Preparando: {p['titulo'].lower()}")
            elif falta or reparar:
                self._bajar_modelo(p["id"])
            if falta:
                self._hecho += p["megas"]
        self._probar()
        self._hecho = self._total
        self._decir("Todo listo", 1, forzar=True)

    def bajar_modelo(self, modelo, megas):
        """Uno solo de Ollama."""
        self._total = megas or 1
        self._espacio((llamacpp.de_ollama(), megas))
        self._bajar_modelo(modelo, megas)

    def bajar_partes(self, archivos, carpeta, paso):
        """Varios archivos que van juntos. Lo que ya esté bajado de antes no cuenta."""
        self._total = sum(a.bytes for a in archivos) / 2**20 or 1
        guardado = sum(p.stat().st_size for a in archivos for p in (carpeta / a.nombre, carpeta / f"{a.nombre}.parte") if p.exists()) / 2**20
        self._espacio((carpeta, max(0, self._total - guardado)))
        for a in archivos:
            self._bajar(a, carpeta / a.nombre, paso)
            self._hecho += a.bytes / 2**20

    def quitar_modelos(self, de_ollama=True):
        """Al desinstalar, si el usuario lo pide: son lo que más ocupa. También los que ORION armó con los mismos archivos."""
        if de_ollama and self._servidor.abrir():
            for modelo in [*self._qwen(), *(m for m in self._modelos() if m.startswith("orion-texto:"))]:
                try:
                    self._json("/api/delete", {"model": modelo}, 60, metodo="DELETE")
                except urllib.error.HTTPError as e:
                    if e.code != 404:  # ya no estaba
                        raise
        for d in llamacpp.anotados().values():
            if d.get("bajado"):  # los que el usuario pidió guardar en otra carpeta
                shutil.rmtree(Path(d["archivo"]).parent, ignore_errors=True)
        real = llamacpp.LUGAR.resolve()  # puede estar en otro disco: se borra lo que hay allá, y después el enlace
        shutil.rmtree(real, ignore_errors=True)
        if llamacpp.LUGAR.is_junction():
            os.rmdir(llamacpp.LUGAR)

    @staticmethod
    def _espacio(*partes):
        """partes: (carpeta, megas que van a ir ahí). Lo que va al mismo disco se suma."""
        discos = {}
        for lugar, megas in partes:
            if megas:
                discos.setdefault(Path(lugar).resolve().anchor, [lugar, 0])[1] += megas
        for disco, (lugar, megas) in discos.items():
            libre = lugares.libre(lugar) / 2**20
            if libre < megas + _MARGEN:
                raise ErrorComponente(f"hacen falta {(megas + _MARGEN) / 1024:.0f} GB libres en {disco} y quedan "
                                      f"{libre / 1024:.0f}. Libera espacio, elige otro disco para los modelos o una instalación más ligera")

    def _decir(self, paso, avance, detalle="", megas=0, forzar=False):
        ahora = time.monotonic()
        if forzar or ahora - self._ultimo > 0.25 or avance in (0, 1):
            self._ultimo = ahora
            self._avisar({"paso": paso, "detalle": detalle, "avance": round(avance, 4),
                          "total": round(min(1, (self._hecho + megas * avance) / self._total), 4)})

    def _cuanto(self, bytes, total):
        """«3,2 de 6,1 GB · 12 MB/s · faltan 4 min»"""
        ahora = time.monotonic()
        if self._ritmo and bytes < self._ritmo[-1][1]:
            self._ritmo.clear()
        self._ritmo = [x for x in self._ritmo if ahora - x[0] < 8] + [(ahora, bytes)]
        t0, b0 = self._ritmo[0]
        ritmo = (bytes - b0) / (ahora - t0) if ahora - t0 > 1 else 0
        unidad, divisor = ("GB", 2**30) if total > 2**30 else ("MB", 2**20)
        partes = [f"{bytes / divisor:.1f} de {total / divisor:.1f} {unidad}".replace(".", ",")]
        if ritmo:
            falta = (total - bytes) / ritmo
            partes += [f"{ritmo / 2**20:.1f} MB/s".replace(".", ","),
                       f"faltan {falta / 60:.0f} min" if falta > 90 else f"faltan {falta:.0f} s"]
        return " · ".join(partes)

    def _bajar(self, a, destino, paso):
        megas, van = _MEGAS.get(a.nombre) or a.bytes / 2**20, 0

        def avance(b, t):
            nonlocal van
            van = b / (t or megas * 2**20)
            self._decir(paso, van, self._cuanto(b, t or megas * 2**20), megas)
        self._decir(paso, 0, "Comprobando", megas)
        return bajar(a, destino, avance, self.cancelado, esperando=lambda motivo, s: self._reintento(paso, van, motivo, s, megas))

    def _reintento(self, paso, avance, motivo, segundos, megas):
        self._decir(paso, avance, f"{motivo[0].upper()}{motivo[1:]}. Vuelvo a probar en {segundos} s", megas, forzar=True)

    def _instalar_ollama(self):
        exe = self._bajar(OLLAMA, CARPETA / "descargas" / OLLAMA.nombre, "Descargando Ollama")
        self._decir("Comprobando la firma de Ollama", 1, forzar=True)
        if "ollama" not in firmante(exe).lower():
            exe.unlink()
            raise ErrorComponente("la firma del instalador de Ollama no es válida, así que no lo usé")
        self._decir("Instalando Ollama", 1, "Tarda un par de minutos", _MEGAS[OLLAMA.nombre], forzar=True)
        self._servidor.cerrar()  # si está en uso, no se puede reemplazar
        r = subprocess.run([str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], timeout=1200)
        if r.returncode or not programa():
            raise ErrorComponente(f"el instalador de Ollama terminó con el código {r.returncode}")
        exe.unlink()

    def _instalar_whisper(self):
        paquete = self._bajar(WHISPER, OIDO / WHISPER.nombre, "Preparando el oído local")  # queda guardado: para reparar no hace falta internet
        with zipfile.ZipFile(paquete) as z:
            for ruta in z.namelist():
                nombre = Path(ruta).name  # solo el nombre: nada puede salir de la carpeta
                if nombre == "whisper-server.exe" or re.fullmatch(r"(whisper|ggml[\w-]*)\.dll", nombre):
                    (OIDO / nombre).write_bytes(z.read(ruta))
        for dll in (AQUI / "bibliotecas").glob("*.dll"):  # de Microsoft: una PC recién instalada no las trae
            shutil.copy2(dll, OIDO / dll.name)

    def _instalar_neuronal(self, id):
        titulo, que, carpeta, archivos = _NEURONALES[id]
        a, titulo = globals()[que], titulo[0].lower() + titulo[1:]
        paquete = self._bajar(a, CARPETA / "descargas" / a.nombre, f"Descargando: {titulo}")
        self._decir(f"Preparando: {titulo}", 1, "Descomprimiendo", _MEGAS[a.nombre], forzar=True)
        try:
            _sacar(paquete, OIDO / carpeta, (*archivos, "LICENSE") if id == "voz" else archivos)
            (OIDO / carpeta / neuronal.FALLA).unlink(missing_ok=True)
        except PermissionError:
            raise ErrorComponente(f"no puedo reemplazar {titulo} porque está en uso. Cierra ORION del todo y vuelve a intentar") from None
        paquete.unlink()

    def _no_anda(self, id):
        """Por qué no funciona esa pieza, o ''."""
        if id == "sonido":
            try:
                neuronal.motor()
                return ""
            except OSError as e:
                return str(e)
        quien = Boca(self._ajustes) if id == "voz" else Oido(self._ajustes, "es-AR")
        try:
            if id != "voz":
                quien.preparar()
            elif not quien.decir("Listo.", quien=0)[0]:
                return "no sonó nada"
            return ""
        except (RuntimeError, ValueError, OSError) as e:
            return str(e) or type(e).__name__
        finally:
            quien.cerrar()

    def _bajar_modelo(self, modelo, megas=0):
        if not self._servidor.abrir():
            raise ErrorComponente("Ollama está instalado, pero no arranca. Reinicia la PC y vuelve a intentar")
        paso, megas, fallas, antes = f"Descargando el modelo {modelo}", megas or _MEGAS.get(modelo, 1000), 0, 0
        while True:
            capas, llegaron, motivo = {}, 0, "se cortó la conexión"
            try:
                for d in self._traer_modelo(modelo):
                    if "error" in d:
                        if "does not exist" in d["error"]:
                            raise ErrorComponente(f"Ollama no tiene ningún modelo que se llame {modelo}")
                        if "newer version" in d["error"]:
                            raise ErrorComponente(f"{modelo} necesita un Ollama más nuevo que el que tienes. Pídeme que actualice Ollama, o que busque ese modelo en Hugging Face")
                        if not _DE_RED.search(d["error"]):
                            raise ErrorComponente(f"Ollama no pudo bajar {modelo}: {d['error']}")
                        motivo = "no hay conexión con el sitio de Ollama"
                        break
                    if d.get("total"):
                        self.capas.add(d["digest"])
                        capas[d["digest"]] = (d.get("completed", 0), d["total"])
                        llegaron, t = map(sum, zip(*capas.values()))
                        if t > 2**20:
                            self._decir(paso, llegaron / t, self._cuanto(llegaron, t), megas)
                    elif d.get("status", "").startswith("verifying"):
                        self._decir(f"Comprobando el modelo {modelo}", 1, megas=megas, forzar=True)
                    if d.get("status") == "success":
                        return
            except OSError:
                pass
            fallas = 0 if llegaron > antes else fallas + 1  # mientras avance, vale la pena insistir
            antes = max(antes, llegaron)
            if fallas >= 6:
                raise SinConexion(f"no pude bajar {modelo}: {motivo}. Lo que ya se bajó queda guardado para seguir después")
            self._reintento(paso, llegaron / max(1, sum(t for _, t in capas.values())), motivo, min(30, 2 ** fallas), megas)
            if self.cancelado.wait(_PAUSA * min(30, 2 ** fallas)):
                raise Cancelada

    def _traer_modelo(self, modelo):
        pedido = urllib.request.Request(self._servidor.url + "/api/pull", json.dumps({"model": modelo}).encode(),
                                        {"Content-Type": "application/json"})
        with red.en_esta_pc(pedido, 120) as r:
            for linea in r:
                if self.cancelado.is_set():
                    raise Cancelada  # Ollama guarda lo que ya bajó
                yield json.loads(linea)

    def _probar(self):
        """Que esté instalado no alcanza: se comprueba que cada pieza conteste."""
        if not self._servidor.abrir():
            raise ErrorComponente("Ollama no contesta. Reinicia la PC y vuelve a intentar")
        for modelo in (m for m in self._qwen() if m not in llamacpp.anotados()):  # esos ya se probaron al instalarlos, y no los abre Ollama
            self._decir(f"Probando el modelo {modelo}", 0.5, megas=0, forzar=True)
            try:
                r = self._json("/api/chat", {"model": modelo, "stream": False, "think": False, "keep_alive": 0,
                                             "options": {"num_ctx": 2048, "num_predict": 20},
                                             "messages": [{"role": "user", "content": "Contesta solo: listo"}]}, 300)
            except urllib.error.HTTPError as e:
                raise ErrorComponente(f"el modelo {modelo} no funciona en esta PC: "
                                      f"{e.read().decode(errors='replace')[:200]}") from None
            except OSError:
                raise ErrorComponente(f"el modelo {modelo} no contestó") from None
            if not r.get("message", {}).get("content", "").strip():
                raise ErrorComponente(f"el modelo {modelo} contestó vacío")
        for id, que, avance in ((PARAKEET, "el oído", 0.8), ("voz", "la voz", 0.9)):
            self._decir(f"Probando {que}", avance, forzar=True)
            if motivo := self._no_anda(id):
                raise ErrorComponente(f"{que} de ORION no funciona: {motivo}")


def _escribir(archivo, **partes):
    """Un .ini, que es lo que sabe leer el instalador. En UTF-16: así Windows entiende las tildes."""
    texto = "".join(f"[{parte}]\n" + "".join(f"{k}={' '.join(str(v).split())}\n" for k, v in datos.items()) for parte, datos in partes.items())
    temporal = archivo.with_suffix(".tmp")
    temporal.write_text(texto, encoding="utf-16")
    for _ in range(20):
        try:
            temporal.replace(archivo)
            return
        except PermissionError:  # el asistente lo está leyendo justo ahora
            time.sleep(0.05)


def _gb(megas):
    return f"{megas / 1024:.1f} GB".replace(".", ",")


def mirar_la_pc(ajustes, archivo, problema=""):
    """Qué PC es, si algo impide instalar ORION, y qué habría que bajar con cada perfil. No cambia nada."""
    ficha, p = equipo.ficha(), Preparador(ajustes)
    version, hay = p.version_ollama(), p._modelos()
    casa = Path.home()
    libre = shutil.disk_usage(casa).free / 2**20
    try:
        edge()
    except RuntimeError as e:
        problema = problema or str(e)

    def perfil(titulo, detalle, cambios):
        faltan = [x for x in Preparador({"ollama_url": ajustes["ollama_url"], **cambios})._piezas(version, hay) if x["estado"] != "listo"]
        modelos, resto = _ocupan(faltan)  # si alcanza el lugar lo mira el asistente, que sabe qué carpeta eligió el usuario
        return {"titulo": titulo, "detalle": detalle, "megas": round(sum(x["megas"] for x in faltan)), "modelos": round(modelos), "resto": round(resto),
                "descarga": "No hay que descargar nada." if not faltan else f"Descarga {_gb(sum(x['megas'] for x in faltan))}."}
    con = {x: recomendar(ficha, x) for x in PERFILES}
    principal, ligero = con["equilibrada"]["modelos.principal"], con["equilibrada"]["modelos.ligero"]
    partes = {
        "ligera": perfil("Ligera", f"Un solo modelo chico, {con['ligera']['modelos.principal']}: contesta rápido y ocupa poco.", con["ligera"]),
        "equilibrada": perfil("Equilibrada", f"Piensa con {principal} y, mientras juegas, con {ligero}." if principal != ligero else
                              f"Piensa con {principal} y recuerda más de cada charla que la ligera.", con["equilibrada"]),
        "avanzada": perfil("Avanzada", "Como la equilibrada, y además vuelve a escuchar lo que no entendió bien.", con["avanzada"])}
    if ajustes["perfil"]:
        partes["actual"] = perfil("Como está ahora", f"Con lo que ya tienes elegido: {ajustes['modelos.principal']}.",
                                  {c: ajustes[c] for c in ("modelos.principal", "modelos.ligero", "modelos.oido", "modelos.oido_preciso")})
    marca = equipo.sin_controlador()
    cpu = re.sub(r"\((R|TM)\)| \d+-Core Processor| CPU @.*", "", ficha["cpu"])
    _escribir(archivo, pc={
        "problema": problema, "recomendado": recomendado(ficha), "modelos": lugares.ahora(), "pesan": round(lugares.pesan() / 2**20), "margen": _MARGEN,
        "nota": marca and f"Tu placa {marca} todavía no tiene su controlador, y sin él los modelos usan el procesador, que es mucho más lento. "
                          f"Conviene instalarlo primero ({'nvidia.com/drivers' if marca == 'NVIDIA' else 'amd.com/support'}) y abrir otra vez este instalador.",
        "linea1": f"{ficha['windows']} · {cpu}",
        "linea2": f"{ficha['gpu']}, {ficha['vram']:.0f} GB de video" if ficha["vram"] >= 1 else "Sin placa de video potente: los modelos usan el procesador",
        "linea3": f"{ficha['ram']:.0f} GB de memoria · {libre / 1024:.0f} GB libres en {casa.anchor[:2]}",
        "linea4": "Falta Ollama, el motor de los modelos: se instala solo" if not version else
        f"Ollama {version}, ya instalado: se aprovecha" if tuple(map(int, re.findall(r"\d+", version)[:3])) >= OLLAMA_MINIMA else
        f"Ollama {version} es viejo: se actualiza"}, **partes)


def _llevar_modelos(carpeta, avisar, cancelado):
    """A la carpeta que eligió en el asistente."""
    def comprobar():
        if cancelado.is_set():
            raise Cancelada

    def avance(hecho, total):
        avisar({"paso": f"Pasando los modelos a {carpeta}", "detalle": f"{_gb(hecho / 2**20)} de {_gb(total / 2**20)}", "avance": hecho / max(1, total), "total": hecho / max(1, total)})
    avisar({"paso": "Preparando la carpeta de los modelos", "detalle": str(carpeta), "avance": 0, "total": 0})
    lugares.pasar(lugares.elegir(carpeta), avance, comprobar)


def desde_el_instalador(ajustes, perfil, estado, reparar=False, modelos_en=""):
    """Prepara todo y va contando cómo sigue en un archivo que lee el asistente. Devuelve el código de salida.

    modelos_en: solo lleva los modelos a esa carpeta, antes de bajar nada.
    """
    estado, cancelado, termino = Path(estado), threading.Event(), threading.Event()
    cancelar, abierto = estado.with_suffix(".cancelar"), hijos.quien_abrio()

    def escribir(**datos):
        if estado.parent.exists():
            _escribir(estado, orion=datos)

    def mirar():
        if cancelar.exists() or not estado.parent.exists() or not abierto():  # canceló, o cerraron el asistente de golpe
            cancelado.set()
        return cancelado.is_set()

    def avisar(d):
        if not mirar():
            escribir(estado="en curso", paso=d["paso"], detalle=d["detalle"], avance=int(d["avance"] * 1000), total=int(d["total"] * 1000))

    def vigilar():
        while not termino.wait(0.1):
            if mirar():
                if not termino.wait(4):  # quedó esperando a un sitio que no contesta: lo que ya bajó está guardado
                    escribir(estado="cancelado")
                    os._exit(2)
                return
    p = Preparador(ajustes, avisar, cancelado)
    threading.Thread(target=vigilar, daemon=True, name="asistente").start()
    try:
        if modelos_en:
            _llevar_modelos(modelos_en, avisar, cancelado)
        else:
            if perfil:
                p.elegir(perfil)
            p.preparar(reparar)
        escribir(estado="listo", paso="Todo listo", detalle="", avance=1000, total=1000)
        return 0
    except Cancelada:
        escribir(estado="cancelado")
        return 2
    except (ErrorComponente, ErrorMotor, OSError, ValueError, subprocess.SubprocessError) as e:
        escribir(estado="error", error=str(e) or type(e).__name__)
        return 1
    finally:
        termino.set()