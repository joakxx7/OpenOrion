"""El código que ORION cambió de sí mismo: se carga por encima del de fábrica, y si algo sale mal vuelve solo.

El programa instalado no se toca nunca. Cada versión cambiada es una carpeta numerada en <datos>/propio, con los archivos distintos y la huella de cada
uno. Se carga antes que lo demás; la primera vez queda «a prueba», y si ORION no llega a abrir bien, el arranque siguiente usa la de antes.
Acá está solo lo que hace falta para abrir. Qué se puede cambiar y cómo se prueba, en autocodigo.py.
"""

import ctypes
import hashlib
import importlib.abc
import importlib.util
import json
import os
import subprocess
import sys
import threading
import traceback
from datetime import datetime, timedelta
from pathlib import Path

from ajustes import AQUI, CARPETA, VERSION, escribir, leer

ES_EXE = getattr(sys, "frozen", False)
LUGAR = CARPETA / "propio"
VENTANA = (".js", ".css", ".html")
_FABRICA = AQUI / "codigo" if ES_EXE else AQUI  # los .py; dentro del .exe van compilados, y estos son los mismos, para leer
_NO_VAN = {"pruebas", "instalador", "__pycache__", "codigo"}
_PACIENCIA = 120  # segundos para terminar de abrir: después se da por colgado
_PRIMER_DIA = timedelta(days=1)

_carpeta = None    # la de la versión cambiada que se cargó
_textos = {}       # lo que trae: ruta → texto
_reloj = None
por_volver = ""    # ya se eligió lo de antes, y falta reiniciarse: por qué


# ---------- Leer el código que se está usando ----------

def huella(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def leer_texto(archivo):
    return Path(archivo).read_text("utf-8-sig")


def de_fabrica():
    """{ruta: archivo} de todo lo que trae el programa y se puede leer: los .py y la ventana."""
    hay = {p.relative_to(_FABRICA).as_posix(): p for p in _FABRICA.rglob("*.py")}
    hay |= {p.relative_to(AQUI).as_posix(): p for p in (AQUI / "ventana").rglob("*") if p.suffix in VENTANA}
    return {r: hay[r] for r in sorted(hay) if not _NO_VAN & set(r.split("/")[:-1])}


def ruta(relativa):
    """El archivo que se está usando: el cambiado, o el de fábrica."""
    return _carpeta / "archivos" / relativa if relativa in _textos else (_FABRICA if relativa.endswith(".py") else AQUI) / relativa


def texto(relativa):
    return _textos[relativa] if relativa in _textos else leer_texto(ruta(relativa))


def cambiados():
    return sorted(_textos)


def en_uso():
    """La carpeta de la versión cambiada, o «» si es todo de fábrica. Así se la pasa ORION a los procesos que abre para probarse."""
    return str(_carpeta or "")


def marca():
    return huella(json.dumps(sorted(_textos.items())))[:10] if _textos else ""


# ---------- Cargarlo por encima del de fábrica ----------

class _Cargador(importlib.abc.InspectLoader):
    def __init__(self, relativa):
        self._relativa = relativa

    def create_module(self, spec):
        return None

    def is_package(self, nombre):
        return self._relativa.endswith("__init__.py")

    def get_source(self, nombre):
        return _textos[self._relativa]

    def get_code(self, nombre):
        return compile(self.get_source(nombre), str(ruta(self._relativa)), "exec", dont_inherit=True)  # con su lugar verdadero: así un error dice de dónde salió

    def exec_module(self, modulo):
        exec(self.get_code(modulo.__name__), modulo.__dict__)  # noqa: S102 — es el código que el usuario aprobó, con su huella comprobada


class _Buscador:
    @staticmethod
    def find_spec(nombre, path=None, destino=None):
        base = nombre.replace(".", "/")
        for relativa, paquete in ((f"{base}.py", None), (f"{base}/__init__.py", [str(AQUI / base)])):
            if relativa in _textos:  # __file__ dice el lugar de siempre: de ahí salen las imágenes, la ventana y lo demás
                return importlib.util.spec_from_file_location(nombre, str(AQUI / relativa), loader=_Cargador(relativa), submodule_search_locations=paquete)
        return None


def cargar(carpeta):
    """Desde ahora se usan los archivos de esa carpeta. ValueError si falta alguno, o si alguien lo tocó."""
    global _carpeta
    carpeta = Path(carpeta)
    datos = json.loads((carpeta / "cambio.json").read_text("utf-8"))
    textos = {r: leer_texto(carpeta / "archivos" / r) for r in datos["archivos"]}
    if any(huella(textos[r]) != x["huella"] for r, x in datos["archivos"].items()):
        raise ValueError("alguien cambió sus archivos por afuera")
    _textos.clear()
    _textos.update(textos)
    _carpeta = carpeta
    sys.meta_path[:] = [_Buscador, *(x for x in sys.meta_path if x is not _Buscador)]


# ---------- Qué versión toca ----------

def estado():
    return {"version": VERSION, "en_uso": 0, "a_prueba": False, "intentos": 0, "desde": "", "anteriores": [], "historia": [], "aviso": ""} | leer(LUGAR / "estado.json")


def guardar(e):
    LUGAR.mkdir(parents=True, exist_ok=True)
    escribir(LUGAR / "estado.json", {**e, "historia": e["historia"][-40:]})


def _ahora():
    return datetime.now().isoformat(timespec="seconds")


def poner(numero, archivos, que=""):
    """Elige esa versión para la próxima vez que se abra. Queda a prueba."""
    e = estado()
    _anotar(e, e["en_uso"], "reemplazada")
    e["anteriores"] = [*e["anteriores"], e["en_uso"]][-8:]
    e |= {"en_uso": numero, "a_prueba": True, "intentos": 0, "desde": _ahora(), "version": VERSION, "aviso": ""}
    e["historia"].append({"numero": numero, "momento": _ahora(), "archivos": sorted(archivos), "que": que, "estado": "a prueba", "motivo": ""})
    guardar(e)


def _anotar(e, numero, como, motivo=""):
    for h in e["historia"]:
        if h["numero"] == numero:
            h |= {"estado": como, "motivo": motivo}


def volver(motivo, a_fabrica=False):
    """Elige la de antes para la próxima vez que se abra. Devuelve su número: 0 es la de fábrica."""
    e = estado()
    if not e["en_uso"]:
        raise ValueError("ya uso mi código de fábrica: no hay nada que volver atrás")
    _anotar(e, e["en_uso"], "sacada", motivo)
    antes = 0 if a_fabrica or not e["anteriores"] else e["anteriores"].pop()
    if a_fabrica:
        e["anteriores"] = []
    _anotar(e, antes, "en uso")
    e |= {"en_uso": antes, "a_prueba": False, "intentos": 0, "desde": _ahora() if antes else "", "aviso": ""}
    guardar(e)
    return antes


def _volver_solo(motivo):
    antes = volver(motivo)
    e = estado()
    e["aviso"] = f"Saqué el último cambio de mi código porque {motivo}. Volví {'al que usaba antes' if antes else 'a mi código de fábrica'}, y no perdiste nada."
    guardar(e)


def _otro_abierto():
    """Si ya hay un ORION abierto con estos datos: entonces este solo le avisa que se muestre, y no cuenta como un intento."""
    k = ctypes.WinDLL("kernel32")
    k.OpenMutexW.argtypes, k.OpenMutexW.restype = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p], ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    marca = k.OpenMutexW(0x100000, False, "Orion-" + hashlib.sha256(str(CARPETA).lower().encode()).hexdigest()[:16])
    if marca:
        k.CloseHandle(marca)
    return bool(marca)


def _al_dia(e):
    """Se actualizó ORION. Queda lo que se cambió en archivos que la versión nueva trae iguales; del resto, avisa."""
    fabrica = de_fabrica()
    try:
        archivos = json.loads((LUGAR / str(e["en_uso"]) / "cambio.json").read_text("utf-8"))["archivos"]
        sirven = {r: x for r, x in archivos.items() if x["fabrica"] == (huella(leer_texto(fabrica[r])) if r in fabrica else "")}
        if sirven and len(sirven) < len(archivos):
            nueva = siguiente()
            for r in sirven:
                destino = LUGAR / str(nueva) / "archivos" / r
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_text(leer_texto(LUGAR / str(e["en_uso"]) / "archivos" / r), "utf-8", newline="\n")
            escribir(LUGAR / str(nueva) / "cambio.json", {"archivos": sirven})
        else:
            nueva = e["en_uso"] if sirven else 0
    except (OSError, ValueError, KeyError):
        archivos, sirven, nueva = {}, {}, 0
    quedaron_afuera = sorted(set(archivos) - set(sirven))
    if nueva != e["en_uso"]:
        _anotar(e, e["en_uso"], "sacada", f"se actualizó ORION a la {VERSION}")
        if nueva:
            e["historia"].append({"numero": nueva, "momento": _ahora(), "archivos": sorted(sirven), "que": "Lo que quedó después de actualizar", "estado": "a prueba", "motivo": ""})
    e |= {"version": VERSION, "en_uso": nueva, "anteriores": [], "a_prueba": bool(nueva), "intentos": 0, "desde": _ahora() if nueva else "", "aviso":
          f"Me actualicé a la {VERSION}. Lo que me habías cambiado en {', '.join(quedaron_afuera)} no quedó, porque esa parte también es nueva: si todavía hace falta, pídemelo otra vez."
          if quedaron_afuera else ""}
    guardar(e)


def siguiente():
    return max([int(p.name) for p in LUGAR.iterdir() if p.name.isdigit()], default=0) + 1 if LUGAR.is_dir() else 1


# ---------- Al abrirse ----------

def empezar(opciones):
    """Antes de cargar lo demás: pone los cambios que correspondan."""
    global _reloj
    pedida = os.environ.get("ORION_PROPIO")
    if pedida is not None:  # lo abrió ORION para probarse: con la versión que le dijo, y sin tocar el estado
        if pedida:
            cargar(pedida)
        return
    if {x.partition("=")[0] for x in opciones if x.startswith("--")} - {"--despues-de", "--sin-ventana"} or not (LUGAR / "estado.json").exists() or _otro_abierto():
        return  # el instalador y lo que cierra o repara van siempre con lo de fábrica
    e = estado()
    if not e["en_uso"]:
        return
    if e["version"] != VERSION:
        _al_dia(e)
    elif e["a_prueba"] and e["intentos"]:
        _volver_solo("con él no llegué a abrir bien")
    e = estado()
    while e["en_uso"]:
        try:
            cargar(LUGAR / str(e["en_uso"]))
            break
        except (OSError, ValueError, KeyError) as x:
            _volver_solo(str(x) if isinstance(x, ValueError) and not isinstance(x, json.JSONDecodeError) else "sus archivos están dañados")
            e = estado()
    if e["en_uso"] and e["a_prueba"]:
        guardar({**e, "intentos": e["intentos"] + 1})
        _reloj = threading.Timer(_PACIENCIA, _colgado)
        _reloj.daemon = True
        _reloj.start()


def confirmar():
    """La ventana abrió y anda: el cambio queda."""
    if _reloj:
        _reloj.cancel()
    e = estado()
    if _carpeta and e["a_prueba"] and str(e["en_uso"]) == _carpeta.name:
        _anotar(e, e["en_uso"], "en uso")
        guardar({**e, "a_prueba": False, "intentos": 0})
        return True
    return False


def aviso():
    """Qué contarle al usuario de lo que pasó con sus cambios. Una sola vez."""
    if not (LUGAR / "estado.json").exists():
        return ""
    e = estado()
    dicho = e["aviso"]
    if dicho:
        guardar({**e, "aviso": ""})
    return dicho


def reabrir():
    subprocess.Popen([sys.executable, *([] if ES_EXE else [str(AQUI / "principal.py")]), "--despues-de", str(os.getpid())], close_fds=True,
                     creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})


def _colgado():
    _volver_solo("con él no terminaba de abrir")
    reabrir()
    os._exit(1)


def _donde(error):
    """«herramientas/agenda.py, línea 40», del último lugar que sea de los archivos cambiados."""
    suyo = next(((c.f_code.co_filename, n) for c, n in reversed(list(traceback.walk_tb(error.__traceback__))) if es_mio(c.f_code.co_filename)), None)
    if not suyo and isinstance(error, SyntaxError) and error.filename and es_mio(error.filename):
        suyo = error.filename, error.lineno
    return f"{Path(suyo[0]).relative_to(_carpeta / 'archivos').as_posix()}, línea {suyo[1]}" if suyo else ""


def es_mio(archivo):
    return bool(_carpeta) and os.path.normcase(str(archivo)).startswith(os.path.normcase(str(_carpeta / "archivos")) + os.sep)


def _que_paso(error):
    donde = _donde(error)
    return f"dio un error{f' en {donde}' * bool(donde)}: {type(error).__name__}: {str(error)[:200]}"


def no_abrio(error, cargando=False):
    """ORION no pudo abrir. Si fue con un cambio, vuelve a lo de antes y se abre de nuevo: devuelve si lo hizo. cargando: ni llegó a empezar."""
    if not _carpeta or os.environ.get("ORION_PROPIO") is not None or not (cargando or estado()["a_prueba"]):
        return False
    _volver_solo(_que_paso(error))
    reabrir()
    return True


def fallo(error):
    """Un error del programa mientras se usa. Si salió de un archivo cambiado hace menos de un día, se vuelve a lo de antes cuando ORION quede libre."""
    global por_volver
    if not _carpeta or por_volver or not _donde(error) or os.environ.get("ORION_PROPIO") is not None:
        return False
    e = estado()
    if str(e["en_uso"]) != _carpeta.name or not e["desde"] or datetime.now() - datetime.fromisoformat(e["desde"]) > _PRIMER_DIA:
        return False
    _volver_solo(_que_paso(error))
    por_volver = estado()["aviso"]
    return True
