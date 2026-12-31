"""La voz propia de ORION: natural, en español y sin internet. Trabaja en el procesador, así que no ocupa la placa de video.

Lee las letras y nada más: los números, las horas, las unidades y los nombres de archivo se le pasan ya escritos en palabras.
"""

import logging
import re
import threading
import tempfile
from pathlib import Path
import time

import ajustes as general
import idiomas
import perfiles_voz
from fechas import MESES
from memoria import normal
from windows import neuronal

CARPETA_VOZ = "voz"  # adentro de la del oído
ARCHIVOS = ("duration_predictor.int8.onnx", "text_encoder.int8.onnx", "vector_estimator.int8.onnx", "vocoder.int8.onnx", "tts.json", "unicode_indexer.bin", "voice.bin")
VOCES = 10  # las cinco primeras son más agudas y las cinco últimas, más graves
_HILOS = 2  # con más no va más rápido, y le saca procesador a lo demás

# ---------- Números en palabras ----------

_HASTA_29 = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte "
             "veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
_DECENAS = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
_CIENTOS = "ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()


def en_palabras(n, genero=""):
    """genero: «» para el número solo, «m» o «f» si después va lo que se cuenta: «un gato», «veintiuna horas»."""
    if n < 0:
        return "menos " + en_palabras(-n, genero)
    if n >= 10**15:
        return " ".join(_HASTA_29[int(d)] for d in str(n))
    for tamano, uno, varios in ((10**12, "un billón", "billones"), (10**6, "un millón", "millones")):
        if n >= tamano:
            cuantos, resto = divmod(n, tamano)
            return (uno if cuantos == 1 else f"{en_palabras(cuantos, 'm')} {varios}") + (f" {en_palabras(resto, genero)}" if resto else "")
    if n >= 1000:
        miles, resto = divmod(n, 1000)
        return ("mil" if miles == 1 else f"{en_palabras(miles, genero or 'm')} mil") + (f" {en_palabras(resto, genero)}" if resto else "")
    if n >= 100:
        if n == 100:
            return "cien"
        cientos, resto = divmod(n, 100)
        dicho = _CIENTOS[cientos - 1]
        return (dicho[:-2] + "as" if genero == "f" and cientos > 1 else dicho) + (f" {en_palabras(resto, genero)}" if resto else "")
    if n >= 30:
        decenas, resto = divmod(n, 10)
        return _DECENAS[decenas - 3] + (f" y {en_palabras(resto, genero)}" if resto else "")
    if n in (1, 21) and genero:
        return {(1, "m"): "un", (1, "f"): "una", (21, "m"): "veintiún", (21, "f"): "veintiuna"}[n, genero]
    return _HASTA_29[n]


def _decimal(entero, cola, genero=""):
    """7,45 es «siete coma cuarenta y cinco», y 0,05 es «cero coma cero cinco»."""
    if not cola.strip("0"):
        return en_palabras(int(entero), genero)
    ceros = len(cola) - len(cola.lstrip("0"))
    resto = cola[ceros:]
    return " ".join([en_palabras(int(entero)), "coma", *["cero"] * ceros, *([en_palabras(int(resto))] if len(resto) < 4 else [_HASTA_29[int(d)] for d in resto])])


_MASCULINOS_EN_A = re.compile(r"(?:dia|problema|programa|sistema|tema|mapa|idioma|planeta|clima|drama|esquema|diagrama|panorama|giga|mega|tera|euro)s?$")
_FEMENINOS = re.compile(r"(?:imagen|imagenes|cancion|canciones|vez|veces|noche|noches|clase|clases|clave|claves|aplicacion|aplicaciones|sesion|sesiones|opcion|opciones|"
                        r"version|versiones|mision|misiones|parte|partes|tarde|tardes|luz|luces|red|redes|actualizacion|actualizaciones|llave|llaves|nube|nubes)$")


def _genero(palabra):
    p = normal(palabra)
    return "f" if _FEMENINOS.match(p) or re.search(r"as?$", p) and not _MASCULINOS_EN_A.search(p) else "m"


_LETRAS = dict(zip("abcdefghijklmnñopqrstuvwxyz", "a be ce de e efe ge hache i jota ca ele eme ene eñe o pe cu erre ese te u uve doble-ve equis i-griega zeta".split()))
_UNIDADES = {  # cómo se escribe: (una, varias, género)
    "%": ("por ciento",) * 2 + ("",), "°c": ("grado", "grados", "m"), "°": ("grado", "grados", "m"), "gb": ("giga", "gigas", "m"), "mb": ("mega", "megas", "m"),
    "tb": ("tera", "teras", "m"), "kb": ("kilobyte", "kilobytes", "m"), "ghz": ("gigahercio", "gigahercios", "m"), "mhz": ("megahercio", "megahercios", "m"),
    "hz": ("hercio", "hercios", "m"), "w": ("vatio", "vatios", "m"), "kw": ("kilovatio", "kilovatios", "m"), "wh": ("vatio hora", "vatios hora", "m"),
    "kwh": ("kilovatio hora", "kilovatios hora", "m"), "km/h": ("kilómetro por hora", "kilómetros por hora", "m"), "km": ("kilómetro", "kilómetros", "m"),
    "cm": ("centímetro", "centímetros", "m"), "mm": ("milímetro", "milímetros", "m"), "m": ("metro", "metros", "m"), "kg": ("kilo", "kilos", "m"), "g": ("gramo", "gramos", "m"),
    "ml": ("mililitro", "mililitros", "m"), "l": ("litro", "litros", "m"), "mb/s": ("mega por segundo", "megas por segundo", "m"), "gb/s": ("giga por segundo", "gigas por segundo", "m"),
    "mbps": ("megabit por segundo", "megabits por segundo", "m"), "fps": ("cuadro por segundo", "cuadros por segundo", "m"), "ms": ("milisegundo", "milisegundos", "m"),
    "s": ("segundo", "segundos", "m"), "seg": ("segundo", "segundos", "m"), "min": ("minuto", "minutos", "m"), "h": ("hora", "horas", "f"), "hs": ("hora", "horas", "f"),
    "v": ("voltio", "voltios", "m"), "px": ("píxel", "píxeles", "m")}
_MONEDAS = {"us$": ("dólar", "dólares"), "u$s": ("dólar", "dólares"), "usd": ("dólar", "dólares"), "€": ("euro", "euros"), "eur": ("euro", "euros"), "ars": ("peso", "pesos"), "$": ("peso", "pesos")}
_ORDINALES = "primer segundo tercer cuarto quinto sexto séptimo octavo noveno décimo".split()
_TECLAS = {"ctrl": "control", "shift": "shift", "win": "Windows", "esc": "escape", "supr": "suprimir", "enter": "enter", "alt": "alt", "tab": "tabulador"}
_ABREVIADAS = {"etc.": "etcétera", "p. ej.": "por ejemplo", "p.ej.": "por ejemplo", "ej.:": "ejemplo:", "aprox.": "aproximadamente", "máx.": "máxima", "mín.": "mínima",
               "sr.": "señor", "sra.": "señora", "dr.": "doctor", "dra.": "doctora", "av.": "avenida", "nº": "número", "n.º": "número", "n°": "número", "vs.": "contra"}
_N = r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?"  # 1.250.000 · 3.500,75 · 7,4 · 7.4 · 12


def _numero(dicho, genero=""):
    entero, _, cola = dicho.partition(",")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", entero):
        entero = entero.replace(".", "")
    elif "." in entero:
        entero, _, cola = entero.partition(".")
    if cola:
        return _decimal(entero, cola, genero)
    if len(entero) > 1 and entero[0] == "0":  # un código o un teléfono
        return " ".join(_HASTA_29[int(d)] for d in entero)
    return en_palabras(int(entero), genero)


def _uno(dicho):
    return bool(re.fullmatch(r"1(?:,0+|\.0{1,2})?", dicho))


def _hora(m):
    h, minutos = int(m[1]), int(m[2])
    if h > 23 or minutos > 59:
        return m[0]
    return en_palabras(h, "f") + (f" y {en_palabras(minutos)}" if minutos else "")


def _fecha(m):
    dia, mes, anio = int(m[1]), int(m[2]), m[3]
    if not (1 <= dia <= 31 and 1 <= mes <= 12):
        return m[0]
    if not anio and dia < 10 and mes < 10 and "0" not in m[1] + m[2]:  # 1/2 es una mitad
        return {(1, 2): "un medio", (1, 3): "un tercio", (1, 4): "un cuarto", (3, 4): "tres cuartos", (2, 3): "dos tercios"}.get((dia, mes), f"{en_palabras(dia)} sobre {en_palabras(mes)}")
    return f"{'primero' if dia == 1 else en_palabras(dia)} de {MESES[mes - 1]}" + (f" de {en_palabras(int(anio) + 2000 * (len(anio) == 2))}" if anio else "")


def _placa(m):
    """RTX 3060 se dice «treinta sesenta»."""
    a, b = int(m[2][:2]), int(m[2][2:])
    return f"{m[1]} {en_palabras(a)} {en_palabras(b) if b else 'cien'}" if b >= 10 or not b and a > 9 else f"{m[1]} {en_palabras(int(m[2]))}"


def _con_unidad(m):
    una, varias, genero = _UNIDADES[m[2].lower().replace("º", "°")]
    return f"{_numero(m[1], genero)} {una if _uno(m[1]) else varias}"


def _moneda(m):
    una, varias = _MONEDAS[m["signo"].lower()]
    n = _numero(m["n"], "m")
    return f"{n}{' de' if re.search(r'(?:millón|millones|billón|billones)$', n) else ''} {una if _uno(m['n']) else varias}"


def _letras(texto):
    return " ".join(_LETRAS.get(c, _HASTA_29[int(c)] if c.isdigit() else c) for c in texto.lower())


def _archivo(m):
    return f"{m[1]} punto {m[2] if m[2].lower() in ('zip', 'log', 'bin', 'com', 'net', 'org') else _letras(m[2])}"


def _fecha_iso(m):
    from datetime import date
    try:
        dia = date.fromisoformat(m[0])
    except ValueError:
        return m[0]
    return _fecha((m[0], str(dia.day), str(dia.month), str(dia.year)))


_SIGLAS = {"CPU": "ce pe u", "GPU": "ge pe u", "VRAM": "memoria de video", "USB": "u ese be", "IA": "i a", "SSD": "ese ese de"}


_PASOS = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}\b"), _fecha_iso),
    (re.compile(r"\b1/2 (?=(?:taza|hora|cucharada|cucharadita|botella)\b)", re.I), lambda m: "media "),
    (re.compile(r"\b1/2 (?=(?:litro|kilo|vaso|metro|minuto)\b)", re.I), lambda m: "medio "),
    (re.compile(r"(?<![\w.,-])[-−](?=\d)"), lambda m: "menos "),
    (re.compile(r"[A-Za-z]:\\(?:[^\\\s\"«»]+\\)*([^\\\s\"«»,;]*)"), lambda m: m[1] or f"el disco {m[0][0].upper()}"),  # de una ruta, dónde termina
    (re.compile(r"\b(?:ctrl|alt|shift|win|esc|tab)(?:\s?\+\s?\w+)+", re.IGNORECASE),
     lambda m: " más ".join(_TECLAS.get(t.strip().lower(), re.sub(r"^f(?=\d)", "efe ", t.strip().lower())) for t in m[0].split("+"))),
    (re.compile(r"([\w-]+)?\.(txt|pdf|png|jpe?g|gif|webp|docx?|xlsx?|pptx?|csv|exe|msi|zip|rar|mp[34]|wav|html?|css|js|ts|py|json|bat|ps1|dll|ini|log|bin)\b", re.IGNORECASE),
     lambda m: _archivo([m[0], m[1] or "", m[2]]).strip()),
    (re.compile(r"\b([\w-]+)\.(com|net|org|ar|es|io|dev|gob|edu)\b(?=\W|$)", re.IGNORECASE), _archivo),
    (re.compile("|".join(rf"(?<!\w){re.escape(a)}" for a in _ABREVIADAS), re.IGNORECASE), lambda m: _ABREVIADAS[m[0].lower()]),
    (re.compile(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\b(?:\s?(?:hs?|horas)\b\.?)?"), _hora),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}|\d{2}))?\b(?!/)"), _fecha),
    (re.compile(r"\b(RTX|GTX|GT|RX|Arc)\s?(\d{4})\b"), _placa),
    (re.compile(r"\b(\d+)\.?([ºª])(?!\s?[CF]\b)"), lambda m: ((_ORDINALES[int(m[1]) - 1].removesuffix("o") + ("a" if m[1] not in "13" else "era"[0 if m[1] == "9" else 2:]) if m[2] == "ª" else _ORDINALES[int(m[1]) - 1])
                                                    if 1 <= int(m[1]) <= 10 else en_palabras(int(m[1])))),
    (re.compile(rf"(?P<signo>US\$|U\$S|USD|ARS|EUR|\$|€)\s?(?P<n>{_N})", re.IGNORECASE), _moneda),
    (re.compile(rf"(?P<n>{_N})\s?(?P<signo>US\$|U\$S|USD|ARS|EUR|\$|€)(?!\w)", re.IGNORECASE), _moneda),
    (re.compile(rf"(?<![\w.,])({_N})\s?(%|[°º]C|[°º](?!\w)|(?:GB/s|MB/s|km/h|kWh|Mbps|GHz|MHz|Hz|GB|MB|TB|KB|kW|Wh|W|km|cm|mm|kg|ml|fps|FPS|ms|seg|min|hs|px|[mgslhV])(?![\w/]))"), _con_unidad),
    (re.compile(r"\b(\d+)((?:\.\d+){2,})\b(?!\.?\d)"), lambda m: m[0] if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", m[0]) else " punto ".join(en_palabras(int(x)) for x in m[0].split("."))),  # una versión
    (re.compile(rf"(?<![\w.,-])({_N})\s?[-–]\s?({_N})(?![\w-])"), lambda m: f"{_numero(m[1])} a {_numero(m[2])}"),
    (re.compile(rf"(?<=\d)\s?[x×*]\s?(?=\d)"), lambda m: " por "),
    (re.compile(rf"({_N})(\s+)([^\W\d_]{{3,}})"), lambda m: f"{_numero(m[1], _genero(m[3]))}{m[2]}{m[3]}"),
    (re.compile(_N), lambda m: f"{'' if m.start() == 0 or not m.string[m.start() - 1].isalpha() else ' '}{_numero(m[0])}{' ' if m.end() < len(m.string) and m.string[m.end()].isalpha() else ''}"),
    (re.compile(r"\s?&\s?"), lambda m: " y "), (re.compile(r"\s?=\s?"), lambda m: " es "), (re.compile(r"\s\+\s"), lambda m: " más "), (re.compile(r"\s?(?:→|->|⇒)\s?"), lambda m: ", "),
    (re.compile(r"[~≈]\s?"), lambda m: "unos "), (re.compile(r"[«»“”\"()\[\]{}]"), lambda m: " "), (re.compile(r"\s+([.,;:!?])"), lambda m: m[1]), (re.compile(r"\s+"), lambda m: " ")]


def para_decir(texto):
    """El mismo texto, como se lee en voz alta."""
    if idiomas.actual() != "es":  # los números y las siglas de abajo son los del español: en los otros los dice la propia voz
        return " ".join(re.sub(r"[«»“”\"()\[\]{}]", " ", texto.replace("ORION", "Orion")).split())
    texto = re.sub(r"(?<!\w)@(?=\w)", "", texto.replace("ORION", "Orión"))  # un usuario se nombra sin decir «arroba»
    for patron, cambio in _PASOS:
        texto = patron.sub(cambio, texto)
    texto = re.sub(r"\b(?:CPU|GPU|VRAM|USB|IA|SSD)\b", lambda m: _SIGLAS[m[0]], texto)
    return texto.strip()


# ---------- Hablar ----------

class Boca:
    """Se carga la primera vez que habla, y se suelta de la memoria cuando pasa un rato callada."""

    def __init__(self, ajustes):
        self._ajustes, self._candado = ajustes, threading.Lock()
        self._voz, self._usada, self._apurada = None, 0.0, False
        self._perfil = None

    instalada = None  # en un ensayo se da por puesta

    @property
    def disponible(self):
        return neuronal.sirve(general.OIDO, CARPETA_VOZ, ARCHIVOS) if self.instalada is None else self.instalada

    @property
    def elegida(self):
        """Si es la que habla. Si no, habla una de las de Windows."""
        return self._ajustes["voz"] != "windows" and self.disponible

    def reducir(self, activo):
        """En modo gaming se suelta enseguida: mientras juegas, casi no habla."""
        self._apurada = activo

    def preparar(self):
        """La deja cargada, para que la primera frase no espere."""
        if self.elegida and not self._ajustes["silencio"]:
            with self._candado:
                self._abrir()

    def _abrir(self, voz=None):
        voz = voz or self._ajustes["voz"]
        mezcla = perfiles_voz.combinacion(voz)
        perfil = voz if mezcla or voz == "importada" else None
        if perfil != self._perfil:
            self._soltar()
        if not self._voz:
            carpeta = general.OIDO / CARPETA_VOZ
            if perfil:
                try:
                    vectores = perfiles_voz.mezclar(carpeta, mezcla) if mezcla else perfiles_voz.leer(self._ajustes.perfil_voz)
                except (ValueError, OSError) as e:
                    raise RuntimeError("no pude cargar el perfil de voz. Elige una de las voces originales") from e
                with tempfile.TemporaryDirectory(prefix="orion-voz-") as d:
                    estilo = Path(d) / "voice.bin"
                    estilo.write_bytes(perfiles_voz.banco(*vectores))
                    self._voz = neuronal.Voz(carpeta, _HILOS, estilo)
            else:
                self._voz = neuronal.Voz(carpeta, _HILOS)
            self._perfil = perfil
        self._usada = time.monotonic()
        return self._voz

    def decir(self, texto, velocidad=1.0, quien=None, tono=0):
        """(muestras de 16 bits, cuántas por segundo). tono sube o baja la voz: cambia el muestreo y compensa la velocidad para que hable igual de rápido."""
        if not self.disponible:
            raise ValueError("la voz de ORION no está instalada. Se instala en Ajustes, en Componentes")
        elegida = self._ajustes["voz"] if quien is None else str(quien)
        velocidad *= {"relator": 1.13, "calma": 0.88, "narrador": 0.96}.get(elegida, 1)
        quien = quien if quien is not None else int(elegida) if elegida.isdigit() else 7
        factor = 1.06 ** max(-5, min(5, tono))  # cada paso ≈ 6 % más agudo o más grave
        with self._candado:
            voz = self._abrir(elegida)
            muestras, ritmo = voz.decir(para_decir(texto), min(1.6, max(0.7, velocidad / factor)), 0 if self._perfil else min(VOCES - 1, max(0, quien)), idioma=idiomas.actual())
        return muestras, round(ritmo * factor)

    def en_voz_alta(self, texto):
        """Para avisar con la ventana cerrada. Espera a que termine: conviene llamarla en un hilo aparte."""
        from windows import habla
        if self.elegida:
            try:
                return habla.sonar(*self.decir(texto))
            except (RuntimeError, OSError):
                logging.exception("La voz propia no pudo hablar")
        habla.decir(texto)

    def descansar(self):
        """Se llama cada tanto."""
        with self._candado:
            if self._voz and time.monotonic() - self._usada > (20 if self._apurada else 240):
                self._soltar()

    def cerrar(self):
        with self._candado:
            self._soltar()

    def _soltar(self):
        if self._voz:
            self._voz.cerrar()
            self._voz = None
