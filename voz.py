"""Oído local: pasa a texto lo que se dice. El audio no sale de la PC ni se guarda.

El de fábrica es Parakeet: tarda unas dos décimas y se le puede avisar qué palabras son probables, como los programas de esta PC.
En las PC con poca memoria, o si todavía no se descargó, escucha uno chico de whisper.cpp. Si el que escuchó indica que dudó, y está
instalado, vuelve a escuchar otro más preciso, que tarda unos tres segundos.
"""

import difflib
import io
import json
import math
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
import wave
from array import array
from operator import mul

import idiomas
import red
from ajustes import OIDO
from cerebro import decision
from herramientas import programas
from memoria import normal
from windows import hijos, neuronal

RITMO = 16000  # muestras por segundo, de 16 bits y un canal

# Oraciones de ejemplo: inclinan al modelo a escribir como habla el usuario.
_VOSEO = ("Orión, abrí Spotify. Cerrá Discord. ¿Va a llover mañana? Bajá el volumen, poné música, buscá, agregá, "
          "recordame, activá el modo gaming.")
_TUTEO = ("Orión, abre Spotify. Cierra Discord. ¿Va a llover mañana? Baja el volumen, pon música, busca, agrega, "
          "recuérdame, activa el modo gaming.")
_GUIAS = {"en": ("Orion, open Spotify. Close Discord. Is it going to rain tomorrow? Turn the volume down, play music, search, add, remind me, turn on gaming mode.",
                 ("close", "open"), "Remind Open Close Send Search Put Lower Raise Stop"),
          "pt": ("Orion, abra o Spotify. Feche o Discord. Vai chover amanhã? Abaixe o volume, toque música, busque, adicione, me lembre, ative o modo gaming.",
                 ("feche o", "abra o"), "Lembre Avise Anote Abra Mande Busque Feche Abaixe Aumente Pare")}
PARAKEET = "parakeet"  # el valor del ajuste, y la carpeta donde está
ARCHIVOS_PARAKEET = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "bpe.vocab")
_CHICO = "ggml-small-q5_1.bin"
_OTRAS_LETRAS = re.compile(r"[^\W\d_a-zA-ZÀ-ɏ]")
_CONOCIDOS = "Spotify,YouTube,WhatsApp,Discord,Netflix,Steam,Chrome,Brave,Claude,Free Fire,Instagram,Twitch".split(",")
# Lo que estos modelos escriben cuando en realidad no hay nadie hablando.
_FANTASMA = re.compile(r"amara\.org|subtitul|gracias por ver|suscribi|suscribete|www\.|^\W*(musica|aplausos|risas)\W*$|^\W*$")


def hay_voz(pcm):
    """Si en ese audio habla alguien. Las cuerdas vocales vibran parejo, entre 70 y 400 veces por segundo; un
    ventilador, un teclado o un golpe, no. Sin esto, el modelo inventa frases a partir del ruido."""
    crudas = array("h", pcm[:len(pcm) // 2 * 2])
    bajas = [a + b + c + d for a, b, c, d in zip(crudas[::4], crudas[1::4], crudas[2::4], crudas[3::4])]  # a 4000 por segundo
    con_voz = 0
    for i in range(0, len(bajas) - 218, 160):  # de a 40 milésimas
        trozo = bajas[i:i + 160]
        fuerza = sum(map(mul, trozo, trozo))
        if fuerza < 160 * 400 ** 2:
            continue
        bajo = False  # el parecido tiene que caer y volver a subir: eso es un ciclo, y no un ruido grave
        for salto in range(4, 58):
            otro = bajas[i + salto:i + salto + 160]
            parecido = sum(map(mul, trozo, otro)) / math.sqrt(fuerza * (sum(map(mul, otro, otro)) or 1))
            bajo = bajo or parecido < 0.4
            if bajo and salto >= 10 and parecido > 0.6:
                con_voz += 1
                break
        if con_voz == 3:
            return True
    return False


def limpiar(texto):
    texto = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|♪", " ", texto).split())
    texto = re.sub(r"(.{2,80}?[.!?,])(?:\s+\1)+", r"\1", texto, flags=re.IGNORECASE)  # a veces se queda repitiendo
    return "" if _FANTASMA.search(normal(texto)) else texto


def _aclarar(texto):
    """Una sola palabra casi igual a «pará» es «pará»: cortar de más no hace daño, y no cortar, sí."""
    palabra = re.sub(r"\W", "", normal(texto))
    if idiomas.actual() != "es":
        return "Stop." if idiomas.actual() == "en" and palabra in ("stop", "stopp", "stap", "top") else "Pare." if idiomas.actual() == "pt" and palabra in ("pare", "para", "par", "pari") else texto
    return "Pará." if difflib.SequenceMatcher(None, palabra, "para").ratio() >= 0.75 else texto


def _es_corta_y_clara(texto):
    """«Pará», «sí, dale», «¿qué hora es?»: no hace falta volver a escucharla."""
    _, resto = separar_nombre(texto)
    resto = idiomas.entender(resto) or resto
    return decision.es_parar(resto) or decision.si_o_no(resto) is not None or decision.rapida(resto) is not None


_PERDIDA = -0.9     # confianza: con menos que esto, el preciso tampoco lo entendía
_PACIENCIA = 4      # segundos que se lo espera


def como_termina(texto):
    """«ya» si es una orden entera y se puede hacer sin esperar más, «espera» si se cortó en el medio («abrí el…»), o «»."""
    texto = idiomas.entender(texto) or texto
    if decision.es_parar(texto) or decision.rapida(texto) is not None or programas.cual_orden(texto):
        return "ya"
    if idiomas.actual() != "es":
        return ""
    return "espera" if texto and decision.le_falta(texto) and len(texto.split()) > 1 else ""


# «Orión» casi siempre llega bien escrito. Dicho de lejos o pegado a «hey» o a «che», no: «Oryón», «Chéorión», «Gerrion», «O Ryan».
_NOMBRE = re.compile(r"(?:g|gu?e|je|hey?|ey|che|oye|ok)?h?[ou]?r+[iy]+[oe]n|h?or[iy]an")
_NO_ES_EL_NOMBRE = set("oracion porcion gorrion morrion orina orine orino orin origen opcion nocion pocion mocion locion oriol torio dorio".split())
_SOLO_ESO = {"audion", "orient", "oriente"}  # así lo escribe cuando lo llaman y no dicen nada más; en una frase son otra cosa
_SIN_PALABRAS = re.compile(r"\W*(?:(?:h*m+|e+h*|a+h+|u+h+|o+h+|aja+|aha+|uf+|yea+h*|ya+h+|na+h+|hu+h+|wo+w+|(?:ja|je|ji)+)\W*)+")  # un «mm-hmm» no pide nada
_ANTES_DE_LA_CONSTELACION = re.compile(r"\b(?:de|la|el|a|en|es|con|sobre|constelacion|nebulosa|cinturon)$")


def _es_el_nombre(palabra, cuanto=0.8):
    limpia = normal(palabra)
    return limpia not in _NO_ES_EL_NOMBRE and bool(
        _NOMBRE.fullmatch(limpia) or 3 < len(limpia) < 9 and difflib.SequenceMatcher(None, limpia, "orion").ratio() >= cuanto)


def separar_nombre(texto):
    """(si nombró a ORION, el resto del pedido)."""
    sola = re.fullmatch(r"\W*(\w+)\W*", texto)
    if sola and (normal(sola[1]) in _SOLO_ESO or _es_el_nombre(sola[1], 0.7)):
        return True, ""
    pregunta = "?" if texto.rstrip().endswith("?") else ""
    m = re.match(r"\W*((?:hey|oye|che|hola|ok|okey|ey|eh)\W+)?(\w+)(?:\W+(\w+))?", texto, re.IGNORECASE)
    if not m:
        return False, texto
    for palabra, fin in ((m[2], m.end(2)), (m[2] + (m[3] or ""), m.end())):
        if _es_el_nombre(palabra):
            return True, texto[fin:].strip(" ,.:;!¡¿?-") + pregunta
    final = re.search(r"([\s,]+)(\w+)\W*$", texto)  # «¿qué hora es, Orión?», pero no «¿dónde queda el cinturón de Orión?»
    if final and _es_el_nombre(final[2]) and ("," in final[1] or not _ANTES_DE_LA_CONSTELACION.search(normal(texto[:final.start()]))):
        return True, texto[:final.start()].strip() + pregunta
    return False, texto


def es_eco(oido, diciendo):
    """Si lo que se oyó es la propia voz de ORION saliendo por los parlantes."""
    dicho = idiomas.entender(oido) or oido
    if not diciendo or decision.es_parar(dicho) or decision.si_o_no(dicho) is False:
        return False
    # Puede faltar la última letra de una sigla si se cortó el audio justo ahí.
    sigla = re.fullmatch(r"\W*(?:(?:la|el)\s+)?([A-Z]{2,3})\W*", oido, re.I)
    if sigla and sigla[1].isupper() and re.search(rf"\b{sigla[1]}[A-Z]\b", diciendo):
        return True
    # Compara también cómo se pronuncian cifras, unidades y palabras cortas.
    oidas, pronunciadas = _pronunciadas(oido), _pronunciadas(diciendo)
    if oidas and (" " + " ".join(oidas) + " ") in (" " + " ".join(pronunciadas) + " "):
        return True
    # «Ponlo al 50 %» no es un eco de «ponlo al 30 %».
    for cifra in re.findall(r"\d+(?:[.,]\d+)?", oido):
        if not set(_pronunciadas(cifra)).issubset(pronunciadas):
            return False
    dichas = {p[:5] for p in re.findall(r"\w+", normal(diciendo))}
    palabras = [p[:5] for p in re.findall(r"\w+", normal(oido)) if len(p) > 2]
    return bool(palabras and dichas) and sum(p in dichas for p in palabras) >= len(palabras) * 0.6


def _pronunciadas(frase):
    from boca import para_decir
    return re.findall(r"\w+", normal(para_decir(frase)))


def se_oyo(texto, nombrado, resto, diciendo):
    """Si eso lo dijo él mismo. Cuando dice su nombre en voz alta, también parece que lo llaman."""
    if not nombrado:
        return bool(diciendo) and es_eco(texto, diciendo)
    return "orion" in normal(diciendo) and (not re.search(r"\w", resto) or es_eco(resto, diciendo))


class _Parakeet:
    duda = -0.2      # confianza media: debajo de esto están casi todos los errores
    ruido = -1.5     # y debajo de esto no era voz
    vivo = True

    def __init__(self, hilos, palabras):
        self._o, self._palabras = neuronal.Oido(OIDO / PARAKEET, hilos), palabras
        self.cerrar = self._o.cerrar

    def oir(self, pcm, *_):
        return self._o.oir(pcm, self._palabras())


class _Whisper:
    """Un modelo cargado en su propio proceso. Solo atiende en esta PC y en una dirección secreta."""
    duda, ruido = -0.3, -1.6

    def __init__(self, modelo, hilos, extra=(), prioridad_baja=False):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
        camino = "/" + secrets.token_hex(16)
        self._url = f"http://127.0.0.1:{puerto}{camino}"
        self._proceso = hijos.lanzar(
            [str(OIDO / "whisper-server.exe"), "-m", str(OIDO / modelo), "--host", "127.0.0.1", "--port", str(puerto),
             # -nt: escucha de una sola pasada. -nlp: sin adivinar el idioma, que duplica la demora.
             "--request-path", camino, "-l", idiomas.actual(), "-t", str(hilos), "-sns", "-nt", "-nlp", *extra], OIDO, prioridad_baja)
        limite = time.monotonic() + 20
        while True:
            try:
                red.en_esta_pc(self._url + "/", 1).close()
                break
            except urllib.error.HTTPError:
                break  # contesta, aunque no tenga una página que mostrar
            except OSError:
                if self._proceso.poll() is not None or time.monotonic() > limite:
                    self.cerrar()
                    raise RuntimeError("el oído local no arrancó. Prueba reparar los componentes en Ajustes") from None
                time.sleep(0.05)

    @property
    def vivo(self):
        return self._proceso.poll() is None

    def cerrar(self):
        self._proceso.kill()

    def oir(self, pcm, guia, margen, espera=60):
        """(texto, confianza). La confianza es el logaritmo medio de la probabilidad de cada palabra."""
        archivo = io.BytesIO()
        with wave.open(archivo, "wb") as sonido:
            sonido.setnchannels(1)
            sonido.setsampwidth(2)
            sonido.setframerate(RITMO)
            sonido.writeframes(pcm)
        # Mira solo la parte con audio y no los 30 segundos de siempre: tarda la cuarta parte.
        largo = min(1500, len(pcm) // 2 * 50 // RITMO + margen)
        campos = {"temperature": "0", "response_format": "verbose_json", "prompt": guia, "audio_ctx": str(largo)}
        marca = uuid.uuid4().hex
        cuerpo = b"".join(f'--{marca}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                          for k, v in campos.items())
        cuerpo += (f'--{marca}\r\nContent-Disposition: form-data; name="file"; filename="voz.wav"\r\n'
                   f'Content-Type: audio/wav\r\n\r\n').encode() + archivo.getvalue() + f"\r\n--{marca}--\r\n".encode()
        pedido = urllib.request.Request(self._url + "/inference", cuerpo,
                                        {"Content-Type": f"multipart/form-data; boundary={marca}"})
        with red.en_esta_pc(pedido, espera) as r:
            datos = json.load(r)
        palabras = [w["probability"] for s in datos.get("segments", []) for w in s.get("words", [])
                    if re.search(r"\w", w["word"])]
        confianza = sum(math.log(max(p, 1e-6)) for p in palabras) / len(palabras) if palabras else -9
        return " ".join(datos.get("text", "").split()), confianza


class Oido:
    def __init__(self, ajustes, idioma, nombres=lambda: []):
        """nombres: lo que se suele nombrar en esta PC, además de los programas."""
        self._ajustes, self._nombres = ajustes, nombres
        self._abiertos = {}
        self._candado = threading.Lock()   # de a una frase por vez
        self.en_idioma(idioma)
        self._programas, self._mirados = [], -1e9
        self._usado = {}
        self._reducido = self._cargando = False

    def en_idioma(self, idioma):
        """Qué espera oír. Los modelos abiertos se cierran: vuelven con el idioma nuevo."""
        self.cerrar()
        if idioma[:2] in _GUIAS:
            self._guia, self._verbos, sueltas = _GUIAS[idioma[:2]]
            self._seguido = ["Orion :3.0", *(f"{v} {x}" for x in _CONOCIDOS for v in self._verbos), *_CONOCIDOS, *sueltas.split()]
            return
        self._verbos = "cerrá", "abrí"
        vosea = idioma in ("es-AR", "es-UY", "es-PY")
        self._guia = _VOSEO if vosea else _TUTEO
        self._seguido = ["Orión :3.0", *(f"{v} {x}" for x in _CONOCIDOS for v in (("abrí", "cerrá") if vosea else ("abre", "cierra"))), *_CONOCIDOS,
                         *("Recordame Avisame Anotame Abrime Mandá Buscá Poné Cerrá Bajá Subí" if vosea else "Recuérdame Avísame Anótame Ábreme Manda Busca Cierra Baja Sube").split()]

    def modelo(self, cual):
        """El modelo rápido o el preciso, si está instalado."""
        for nombre in (self._ajustes["modelos.oido"], _CHICO) if cual == "rapido" else (self._ajustes["modelos.oido_preciso"],):
            if neuronal.sirve(OIDO, PARAKEET, ARCHIVOS_PARAKEET) if nombre == PARAKEET else nombre and (OIDO / nombre).is_file() and (OIDO / "whisper-server.exe").is_file():
                return nombre
        return None

    @property
    def disponible(self):
        return self.modelo("rapido") is not None

    def _palabras(self):
        """Lo que es probable que se diga. Los programas se miran aparte, que tarda un par de segundos."""
        if time.monotonic() - self._mirados > 1800:
            self._mirados = time.monotonic()
            threading.Thread(target=self._mirar_programas, daemon=True).start()
        abiertos = [f"{v} {x}" for x in programas.abiertos()[:12] for v in self._verbos]  # lo más probable es que hable de lo que tiene adelante
        limpios = (" ".join(re.sub(r"\(.*?\)|[^\w\s.+'-]", " ", x).split())[:40] for x in [*abiertos, *self._nombres(), *self._programas])
        return [*self._seguido, *dict.fromkeys(x for x in limpios if len(x) > 2)][:400]

    def _mirar_programas(self):
        try:
            self._programas = [*programas.nombres()]
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # se arregla con las palabras de siempre

    def preparar(self):
        """Deja listo el modelo rápido, para que la primera frase no espere."""
        if self.disponible:
            with self._candado:
                self._abrir("rapido").oir(bytes(RITMO), self._guia, 128)

    def reducir(self, activo):
        """En modo gaming usa pocos hilos y solo el modelo rápido."""
        if activo != self._reducido:
            self._reducido = activo
            self.cerrar()

    def cerrar(self):
        with self._candado:
            for w in self._abiertos.values():
                w.cerrar()
            self._abiertos.clear()

    def descansar(self):
        """Se llama cada tanto: ningún modelo queda ocupando memoria si no se usa."""
        with self._candado:
            for cual, minutos in (("preciso", 10), ("rapido", 120)):  # volver a leerlo de un disco lento son varios segundos callado
                if cual in self._abiertos and time.monotonic() - self._usado[cual] > minutos * 60:
                    self._abiertos.pop(cual).cerrar()

    def _abrir(self, cual):
        w = self._abiertos.get(cual)
        if not w or not w.vivo:
            modelo, hilos = self.modelo(cual), self._ajustes["gaming.hilos" if self._reducido else "limites.hilos"]
            if modelo == PARAKEET:
                w = _Parakeet(2 if self._reducido else min(4, hilos), self._palabras)
            elif cual == "preciso":
                w = _Whisper(modelo, min(os.cpu_count(), hilos * 2), ["-nf"])
            else:
                w = _Whisper(modelo, hilos, prioridad_baja=self._reducido)
            self._abiertos[cual] = w
        self._usado[cual] = time.monotonic()
        return w

    def _preciso(self, pcm, texto, confianza):
        """Lo mismo, con más cuidado: «» si no vale la pena o no llega a tiempo. Tarda unos segundos: solo si hay una frase que entender, y no un ruido."""
        if self._reducido or not self.modelo("preciso") or len(re.findall(r"\w+", texto)) < 3 or confianza < _PERDIDA:
            return ""
        w = self._abiertos.get("preciso")
        if not w or not w.vivo:  # cargarlo tarda más que la respuesta: queda listo para la próxima
            if not self._cargando:
                self._cargando = True
                threading.Thread(target=self._traer_el_preciso, daemon=True).start()
            return ""
        self._usado["preciso"] = time.monotonic()
        try:
            return limpiar(w.oir(pcm, self._guia, 384, _PACIENCIA)[0])
        except OSError:  # no llegó
            return ""

    def _traer_el_preciso(self):
        try:
            w = _Whisper(self.modelo("preciso"), min(os.cpu_count(), self._ajustes["limites.hilos"] * 2), ["-nf"])
            with self._candado:
                if self._reducido or "preciso" in self._abiertos and self._abiertos["preciso"].vivo:
                    w.cerrar()
                else:
                    self._abiertos["preciso"], self._usado["preciso"] = w, time.monotonic()
        except (OSError, RuntimeError):
            pass  # sigue con el rápido
        finally:
            self._cargando = False

    def oir(self, pcm, llamar=False, diciendo="", adelanto=False):
        """Qué se dijo. llamar: solo importa si nombró a ORION. diciendo: lo que él dice en voz alta ahora.
        adelanto: hizo una pausa y todavía no se sabe si terminó. Con «duda» en la respuesta, hay que volver a pedirlo sin adelanto."""
        if not self.disponible:
            raise ValueError("el oído local no está instalado")
        nada = {"texto": "", "nombrado": False, "eco": False}
        corta = not hay_voz(pcm)
        if corta and (idiomas.actual() != "en" or len(pcm) > 2 * RITMO * 3 or not any(pcm)):
            return nada
        t0 = time.monotonic()
        with self._candado:
            quien = self._abrir("rapido")
            crudo, confianza = quien.oir(pcm, self._guia, 128)
            texto, como = _aclarar(limpiar(crudo)), "rapido"
            nombrado, _ = separar_nombre(texto)
            en_ruso = _OTRAS_LETRAS.search(texto)  # el de fábrica sabe 25 idiomas, y con mucho ruido a veces se confunde
            if corta and not (confianza >= 0 and decision.es_parar(idiomas.entender(separar_nombre(texto)[1]) or "")):
                return nada  # la vocal de «stop» es tan breve que parece un golpe: de eso solo vale una orden de parar, bien clara
            if not texto or confianza < quien.ruido or (llamar and not nombrado) or en_ruso and not self.modelo("preciso"):
                return nada
            ajeno = not nombrado and idiomas.actual() == "es" and decision.otro_idioma(texto)
            duda = bool(en_ruso) or ajeno or confianza < quien.duda and not _es_corta_y_clara(texto)
            if duda and not adelanto:
                mejor = self._preciso(pcm, texto, confianza)
                if mejor:
                    texto, como = mejor, "preciso"
                elif en_ruso or ajeno:
                    return nada
        nombrado, resto = separar_nombre(texto)
        if not nombrado and (llamar or _SIN_PALABRAS.fullmatch(normal(texto))):
            return nada
        return {"texto": resto if nombrado else texto, "nombrado": nombrado,
                "eco": se_oyo(texto, nombrado, resto, diciendo),
                "duda": duda and adelanto, "fin": como_termina(resto if nombrado else texto) if adelanto else "",
                "como": como, "confianza": round(confianza, 2), "segundos": round(time.monotonic() - t0, 2)}
