"""El lado de adentro del taller: corre código que escribió ORION sin dejarle tocar la PC.

Es un proceso aparte, con el nivel de permisos más bajo que da Windows. Recibe el código y los datos por una tubería, y lo que necesite
de afuera —leer una página, abrir un archivo, usar otra herramienta— se lo pide a ORION, que lo hace con los permisos de siempre.
No usa ningún otro módulo del proyecto: así arranca enseguida.
"""

import builtins
import codecs
import ctypes
import importlib
import json
import msvcrt
import os
import sys
import types
from ctypes import wintypes as w

NOMBRE = "<herramienta>"
MODULOS = """base64 bisect calendar collections colorsys copy csv dataclasses datetime decimal difflib enum fractions functools hashlib heapq html io
itertools json math operator random re secrets statistics string textwrap time typing unicodedata urllib.parse uuid zlib""".split()
# Con esto se llegaría a lo que no se declaró.
VEDADOS = set("""Formatter attrgetter methodcaller get_type_hints ForwardRef open open_code FileIO make_dataclass file_digest getnode namedtuple_factory
eval exec compile open __import__ globals locals vars getattr setattr delattr input breakpoint help exit quit memoryview""".split())
_DE_FABRICA = set("""abs all any ascii bin bool bytearray bytes callable chr classmethod complex dict divmod enumerate filter float format frozenset hasattr hash hex
id int isinstance issubclass iter len list map max min next object oct ord pow print property range repr reversed round set slice sorted staticmethod str sum super
tuple type zip True False None NotImplemented Ellipsis __build_class__ ArithmeticError AssertionError AttributeError BaseException EOFError Exception
FloatingPointError IndexError KeyError KeyboardInterrupt LookupError NameError NotImplementedError OSError OverflowError RecursionError RuntimeError
StopIteration TimeoutError TypeError UnicodeDecodeError UnicodeEncodeError UnicodeError ValueError ZeroDivisionError""".split())
# Lo único que hace Python por dentro mientras calcula. Todo lo demás —archivos, red, programas, Registro— no se puede.
_INOFENSIVOS = {"compile", "exec", "object.__getattr__", "object.__setattr__", "sys._getframe", "sys._getframemodulename", "time.sleep", "builtins.id", "sys.excepthook",
                "sys.unraisablehook"}
LARGO = 100_000


class NoSePuede(PermissionError):
    pass


class DeAfuera(RuntimeError):
    """No salió algo que se le pidió a ORION: no es un error del código."""


def _tuberias():
    """Las que dejó ORION. En un programa sin consola, Python no las abre solo."""
    k = ctypes.WinDLL("kernel32")
    k.GetStdHandle.argtypes, k.GetStdHandle.restype = [w.DWORD], w.HANDLE
    entra, sale = (msvcrt.open_osfhandle(k.GetStdHandle(n), marcas) for n, marcas in ((0xFFFFFFF6, os.O_RDONLY | os.O_BINARY), (0xFFFFFFF5, os.O_BINARY)))
    return os.fdopen(entra, "rb"), os.fdopen(sale, "wb")


class _Sid(ctypes.Structure):
    _fields_ = [("revision", w.BYTE), ("cuantas", w.BYTE), ("autoridad", w.BYTE * 6), ("nivel", w.DWORD)]


class _Etiqueta(ctypes.Structure):
    _fields_ = [("sid", ctypes.POINTER(_Sid)), ("atributos", w.DWORD)]


def bajar_permisos():
    """Con integridad baja, Windows no le deja escribir en los archivos ni en el Registro del usuario, ni mandarles nada a otras ventanas."""
    k, a = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("advapi32", use_last_error=True)
    k.GetCurrentProcess.restype = w.HANDLE
    a.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    a.SetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    ficha = w.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), 0x80 | 0x8, ctypes.byref(ficha)):
        raise ctypes.WinError(ctypes.get_last_error())
    sid = _Sid(1, 1, (w.BYTE * 6)(0, 0, 0, 0, 0, 16), 0x1000)
    etiqueta = _Etiqueta(ctypes.pointer(sid), 0x20)
    if not a.SetTokenInformation(ficha, 25, ctypes.byref(etiqueta), ctypes.sizeof(etiqueta) + ctypes.sizeof(sid)):
        raise ctypes.WinError(ctypes.get_last_error())


def _limpio(modulo, nombre):
    """El módulo sin lo privado ni los otros módulos que tenga adentro: por ahí se llegaría a «os»."""
    copia = types.ModuleType(nombre)
    for n in dir(modulo):
        valor = getattr(modulo, n)
        if not n.startswith("_") and n not in VEDADOS and not isinstance(valor, types.ModuleType):
            setattr(copia, n, valor)
    return copia


def _modulos():
    limpios = {}
    for nombre in MODULOS:
        limpios[nombre] = _limpio(importlib.import_module(nombre), nombre)
    limpios["urllib"] = types.ModuleType("urllib")
    limpios["urllib"].parse = limpios["urllib.parse"]
    limpios["collections"].abc = _limpio(importlib.import_module("collections.abc"), "collections.abc")
    limpios["collections.abc"] = limpios["collections"].abc
    fechas = importlib.import_module("_strptime")  # lo busca recién al leer la primera fecha, con ese nombre
    limpios["_strptime"] = types.ModuleType("_strptime")
    vars(limpios["_strptime"]).update({n: v for n, v in vars(fechas).items() if n.startswith("_strptime")})
    for nombre in ("latin-1", "cp1252", "cp850", "utf-8-sig", "utf-16", "utf-16-le", "utf-32", "ascii", "idna", "punycode"):
        codecs.lookup(nombre)
    return limpios


def encerrar():
    """Desde acá y hasta que termine, cualquier intento de tocar algo de afuera falla antes de ocurrir. No se puede sacar."""
    def vigilar(suceso, datos):
        if suceso not in _INOFENSIVOS:
            raise NoSePuede(f"eso no se puede hacer desde el código ({suceso}): usa las funciones que te da ORION")
    sys.addaudithook(vigilar)


def _donde(e, codigo):
    """La línea del código en la que falló."""
    numero, t = 0, e.__traceback__
    while t:
        if t.tb_frame.f_code.co_filename == NOMBRE:
            numero = t.tb_lineno
        t = t.tb_next
    if isinstance(e, SyntaxError):
        numero = e.lineno or 0
    lineas = codigo.splitlines()
    return numero, lineas[numero - 1].strip() if 0 < numero <= len(lineas) else ""


def correr(codigo, argumentos, pedir, limpios):
    """Ejecuta hacer(**argumentos) y devuelve su resultado en texto. pedir(que, *datos) es la única salida."""
    def importar(nombre, _globales=None, _locales=None, desde=(), nivel=0):
        if nivel or nombre not in limpios:
            raise ImportError(f"{nombre} no se puede usar acá")
        return limpios[nombre] if desde else limpios[nombre.partition(".")[0]]

    dichos = []
    propios = {n: getattr(builtins, n) for n in _DE_FABRICA if hasattr(builtins, n)}
    propios |= {"__import__": importar, "print": lambda *x, sep=" ", end="\n", **_: dichos.append(sep.join(map(str, x)) + end)}
    espacio = {"__builtins__": propios, "__name__": "herramienta",
               "leer_web": lambda direccion: pedir("leer_web", str(direccion)), "leer_archivo": lambda ruta: pedir("leer_archivo", str(ruta)),
               "guardar_archivo": lambda ruta, contenido: pedir("guardar_archivo", str(ruta), str(contenido)),
               "recordado": lambda clave, de_fabrica=None: pedir("recordado", str(clave), de_fabrica),
               "recordar": lambda clave, valor: pedir("recordar", str(clave), valor),
               "usar": lambda herramienta, **datos: pedir("usar", str(herramienta), datos)}
    exec(compile(codigo, NOMBRE, "exec"), espacio)
    valor = espacio["hacer"](**argumentos)
    if valor is None:
        valor = "".join(dichos).strip()  # lo mostró con print en vez de devolverlo
    return valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)


def main():
    entra, sale = _tuberias()

    def mandar(**datos):
        sale.write(json.dumps(datos, ensure_ascii=False, default=str).encode("utf-8", "replace") + b"\n")
        sale.flush()

    def pedir(que, *datos):
        mandar(pide=que, datos=datos)
        contesta = json.loads(entra.readline())
        if not contesta["bien"]:
            raise DeAfuera(contesta["valor"])
        return contesta["valor"]

    pedido = json.loads(entra.readline())
    codigo = pedido["codigo"]
    limpios = _modulos()
    bajar_permisos()  # si Windows no lo permite, falla y no corre nada
    encerrar()
    mandar(listo=True)
    try:
        texto = correr(codigo, pedido["argumentos"], pedir, limpios)
        mandar(fin=texto[:LARGO])
    except MemoryError:
        mandar(error="usa demasiada memoria", linea=0, codigo="")
    except BaseException as e:
        linea, dice = _donde(e, codigo)
        a_proposito = type(e) is ValueError and dice.startswith("raise ")  # lo escribió el código, para el usuario
        propio = a_proposito or isinstance(e, (NoSePuede, DeAfuera))
        mandar(error=str(e)[:2000] if propio else f"{type(e).__name__}: {str(e)[:2000]}", linea=linea, codigo=dice, dicho=a_proposito, afuera=isinstance(e, DeAfuera))


def abrir():
    try:
        main()
    finally:
        os._exit(0)


if __name__ == "__main__":
    abrir()
