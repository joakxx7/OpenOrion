"""Voz y oído neuronales, en el procesador: no ocupan la placa de video ni usan internet. El motor es sherpa-onnx."""

import contextlib
import ctypes
import json
import math
import threading
from array import array
from ctypes import POINTER, Structure, byref, c_char_p, c_float, c_int32, c_void_p
from pathlib import Path

import ajustes

DLL = ("onnxruntime.dll", "sherpa-onnx-c-api.dll")
_CARGANDO, FALLA = "cargando", "no-anduvo"  # marcas en la carpeta de cada uno
RITMO = 16000  # como lo entrega el micrófono
_TIPOS = {"p": c_char_p, "i": c_int32, "f": c_float}


def _forma(nombre, *campos):
    """Una estructura de C. Cada campo es «nombre:tipo», o (nombre, otra estructura)."""
    return type(nombre, (Structure,), {"_fields_": [(c[0], c[1]) if isinstance(c, tuple) else (c.split(":")[0], _TIPOS[c.split(":")[1]])
                                                    for x in campos for c in (x.split() if isinstance(x, str) else [x])]})


# Copian, campo por campo, las de c-api.h de sherpa-onnx 1.13.8. Hay que revisarlas si se cambia esa versión.
_Uno = _forma("Uno", "modelo:p")
_Decir = _forma("Decir", (  # con qué modelo se habla
    "modelo", _forma("ModeloDecir", ("vits", _forma("Vits", "modelo:p lexico:p fichas:p datos:p ruido:f ruido2:f largo:f dic:p")),
                     "hilos:i depurar:i en:p", ("matcha", _forma("Matcha", "a:p b:p c:p d:p e:p f:f g:f h:p")),
                     ("kokoro", _forma("Kokoro", "a:p b:p c:p d:p e:f f:p g:p h:p")), ("kitten", _forma("Kitten", "a:p b:p c:p d:p e:f")),
                     ("zipvoice", _forma("Zipvoice", "a:p b:p c:p d:p e:p f:p g:f h:f i:f j:f")), ("pocket", _forma("Pocket", "a:p b:p c:p d:p e:p f:p g:p h:i")),
                     ("supertonic", _forma("Supertonic", "duracion:p texto:p vector:p sonido:p datos:p letras:p estilo:p")))),
    "reglas:p oraciones:i reglas2:p silencio:f")
_Audio = _forma("Audio", ("muestras", POINTER(c_float)), "cuantas:i ritmo:i")
_Como = _forma("Como", "silencio:f velocidad:f quien:i", ("ejemplo", POINTER(c_float)), "largo:i ritmo:i dice:p pasos:i mas:p")
_Oir = _forma("Oir", "ritmo:i rasgos:i", ("modelo", _forma(
    "ModeloOir", "codificador:p decodificador:p union:p", ("paraformer", _Uno), ("ctc", _Uno), ("whisper", _forma("Whisper", "a:p b:p c:p d:p e:i f:i g:i")),
    ("tdnn", _Uno), "fichas:p hilos:i depurar:i en:p tipo:p unidad:p bpe:p tele:p", ("sense", _forma("Sense", "a:p b:p c:i")),
    ("moonshine", _forma("Moonshine", "a:p b:p c:p d:p e:p")), ("fire", _forma("Fire", "a:p b:p")), ("dolphin", _Uno), ("zipformer", _Uno),
    ("canary", _forma("Canary", "a:p b:p c:p d:p e:i")), ("wenet", _Uno), ("omni", _Uno), ("med", _Uno),
    ("fun", _forma("Fun", "a:p b:p c:p d:p e:p f:p g:i h:f i:f j:i k:p l:i m:p")), ("fire_ctc", _Uno),
    ("qwen", _forma("Qwen", "a:p b:p c:p d:p e:i f:i g:f h:f i:i j:p")), ("cohere", _forma("Cohere", "a:p b:p c:p d:i e:i")))),
    ("lm", _forma("Lm", "modelo:p peso:f")), "busqueda:p caminos:i palabras:p peso:f reglas:p reglas2:p castigo:f", ("hr", _forma("Hr", "a:p b:p c:p")))

_dll, _candado = None, threading.Lock()


def sirve(oido, cual, archivos):
    """Si está todo lo de esa voz o ese oído, y no es de los que ya cerraron el programa dos veces al cargarse. oido: la carpeta de los dos."""
    return all((oido / x).is_file() for x in (*DLL, *(f"{cual}/{y}" for y in archivos))) and not (oido / cual / FALLA).exists()


def motor():
    """La biblioteca, cargada una sola vez. Windows trae otro onnxruntime.dll, más viejo: por eso se carga primero el propio."""
    global _dll
    with _candado:
        if _dll is None:
            for nombre in DLL:
                dll = ctypes.CDLL(str(ajustes.OIDO / nombre), winmode=0x8)
            for nombre, devuelve, recibe in (
                    ("CreateOfflineTts", c_void_p, [POINTER(_Decir)]), ("DestroyOfflineTts", None, [c_void_p]), ("OfflineTtsNumSpeakers", c_int32, [c_void_p]),
                    ("OfflineTtsGenerateWithConfig", POINTER(_Audio), [c_void_p, c_char_p, POINTER(_Como), c_void_p, c_void_p]),
                    ("DestroyOfflineTtsGeneratedAudio", None, [POINTER(_Audio)]),
                    ("CreateOfflineRecognizer", c_void_p, [POINTER(_Oir)]), ("DestroyOfflineRecognizer", None, [c_void_p]),
                    ("CreateOfflineStreamWithHotwords", c_void_p, [c_void_p, c_char_p]), ("DestroyOfflineStream", None, [c_void_p]),
                    ("AcceptWaveformOffline", None, [c_void_p, c_int32, POINTER(c_float), c_int32]), ("DecodeOfflineStream", None, [c_void_p, c_void_p]),
                    ("GetOfflineStreamResultAsJson", c_void_p, [c_void_p]), ("DestroyOfflineStreamResultJson", None, [c_void_p])):
                f = getattr(dll, "SherpaOnnx" + nombre)
                f.restype, f.argtypes = devuelve, recibe
            _dll = dll
    return _dll


class _Cargado:
    """Un modelo en memoria. Se usa de a uno por vez, y no se suelta mientras trabaja."""

    def __init__(self, crear, borrar, config, carpeta):
        dll = motor()
        self._borrar, self._uso = getattr(dll, "SherpaOnnx" + borrar), threading.Lock()
        marcas = carpeta / _CARGANDO, carpeta / FALLA
        with contextlib.suppress(OSError):  # con un archivo dañado, el motor cierra el programa entero: a la segunda vez no se intenta más
            marcas[marcas[0].exists()].touch()
        self._m = getattr(dll, "SherpaOnnx" + crear)(byref(config))
        for marca in marcas:
            with contextlib.suppress(OSError):
                marca.unlink(missing_ok=True)
        if not self._m:
            raise RuntimeError("esa voz o ese oído no se pudo cargar. Prueba reparar los componentes en Ajustes")

    def cerrar(self):
        with self._uso:
            if self._m:
                self._borrar(self._m)
                self._m = None

    def _en_uso(self):
        if not self._m:
            raise RuntimeError("se acaba de cerrar")
        return self._m


def _ruta(p):
    return str(p).encode()


class Voz(_Cargado):
    def __init__(self, carpeta, hilos=2, estilo=None):
        """carpeta: la de Supertonic, tal como viene."""
        carpeta, c = Path(carpeta), _Decir()
        c.modelo.hilos, c.modelo.en, c.oraciones, c.silencio = hilos, b"cpu", 1, 0.2
        t = c.modelo.supertonic
        t.duracion, t.texto, t.vector, t.sonido = (_ruta(carpeta / f"{x}.int8.onnx") for x in ("duration_predictor", "text_encoder", "vector_estimator", "vocoder"))
        t.datos, t.letras, t.estilo = _ruta(carpeta / "tts.json"), _ruta(carpeta / "unicode_indexer.bin"), _ruta(estilo or carpeta / "voice.bin")
        super().__init__("CreateOfflineTts", "DestroyOfflineTts", c, carpeta)
        self.cuantas = _dll.SherpaOnnxOfflineTtsNumSpeakers(self._m)

    def decir(self, texto, velocidad=1.0, quien=0, pasos=5, idioma="es"):
        """(muestras de 16 bits, cuántas por segundo)."""
        como = _Como(silencio=0.2, velocidad=velocidad, quien=quien, pasos=pasos, mas=b'{"lang": "%s"}' % idioma.encode())
        with self._uso:
            a = _dll.SherpaOnnxOfflineTtsGenerateWithConfig(self._en_uso(), texto.encode(), byref(como), None, None)
            if not a:
                raise RuntimeError("esa frase no se pudo decir")
            try:
                crudas = a.contents.muestras[:a.contents.cuantas]
                return array("h", [int(max(-1.0, min(1.0, x)) * 32767) for x in crudas]).tobytes(), a.contents.ritmo
            finally:
                _dll.SherpaOnnxDestroyOfflineTtsGeneratedAudio(a)


class Oido(_Cargado):
    def __init__(self, carpeta, hilos=4):
        """carpeta: la de un modelo Parakeet TDT, tal como viene."""
        carpeta, c = Path(carpeta), _Oir(ritmo=RITMO, rasgos=80, busqueda=b"modified_beam_search", caminos=4, peso=1.5)
        m = c.modelo
        m.codificador, m.decodificador, m.union = (_ruta(carpeta / f"{x}.int8.onnx") for x in ("encoder", "decoder", "joiner"))
        m.fichas, m.hilos, m.en, m.tipo = _ruta(carpeta / "tokens.txt"), hilos, b"cpu", b"nemo_transducer"
        m.unidad, m.bpe = b"bpe", _ruta(carpeta / "bpe.vocab")
        super().__init__("CreateOfflineRecognizer", "DestroyOfflineRecognizer", c, carpeta)

    def oir(self, pcm, palabras=()):
        """(texto, confianza). La confianza es el logaritmo medio de la probabilidad de cada pieza del texto.
        palabras: las que es probable que se digan. «Orión :3.0» pesa el doble que las demás."""
        crudas = array("h", pcm[:len(pcm) // 2 * 2])
        muestras = (c_float * len(crudas))(*[x / 32768 for x in crudas])
        with self._uso:
            s = _dll.SherpaOnnxCreateOfflineStreamWithHotwords(self._en_uso(), "/".join(palabras).encode())
            try:
                _dll.SherpaOnnxAcceptWaveformOffline(s, RITMO, muestras, len(crudas))
                _dll.SherpaOnnxDecodeOfflineStream(self._m, s)
                r = _dll.SherpaOnnxGetOfflineStreamResultAsJson(s)
                datos = json.loads(ctypes.string_at(r))
                _dll.SherpaOnnxDestroyOfflineStreamResultJson(r)
            finally:
                _dll.SherpaOnnxDestroyOfflineStream(s)
        seguras = [x for x in datos.get("ys_log_probs") or [] if math.isfinite(x)]
        return " ".join(datos["text"].split()), sum(seguras) / len(seguras) if seguras else (0.0 if datos["text"].strip() else -9.0)
