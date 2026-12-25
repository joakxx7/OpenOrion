"""Con qué corre ORION los programas que escribe, los de las skills y los conectores: su propio Python y su propio Node.

Se bajan la primera vez que hacen falta, de sus sitios oficiales y con su huella fija. No se instala nada en Windows: es una
carpeta, y se borra entera. Las piezas de Python salen de pypi.org ya armadas (ninguna corre nada al instalarse) y tienen que
llevar publicadas al menos una semana: las que traen algo malo suelen durar horas.
"""

import ast
import functools
import hashlib
import os
import re
import shutil
import sys
import threading
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from ajustes import CARPETA
from componentes import Archivo, bajar
from windows import encerrado
from windows.hijos import Corrida

LUGAR = Path(os.environ.get("ORION_PROGRAMAS") or CARPETA / "programas")
_UV = Archivo("uv-x86_64-pc-windows-msvc.zip", "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip",
              "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f", 15_830_000)
_NODE = Archivo("node-v26.15.1-win-x64.zip", "https://nodejs.org/dist/v26.15.1/node-v26.15.1-win-x64.zip",
                "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e", 0)
_PYTHON = "3.13"
QUE_SON = {"python": "Python", "node": "Node", "uv": "uv, que trae las piezas de Python"}
_PESAN = {"uv": 15, "python": 22, "node": 36}  # megas que se bajan
_SITIOS = {"uv": "github.com (Astral)", "python": "github.com (Astral)", "node": "nodejs.org"}
_UNA_SEMANA = timedelta(days=7)
_candado = threading.Lock()

# Cómo se llama en pypi.org lo que en el código se importa con otro nombre.
_PAQUETE_DE = {"PIL": "pillow", "docx": "python-docx", "pptx": "python-pptx", "fitz": "pymupdf", "cv2": "opencv-python-headless", "yaml": "pyyaml", "bs4": "beautifulsoup4",
               "sklearn": "scikit-learn", "skimage": "scikit-image", "dateutil": "python-dateutil", "dotenv": "python-dotenv", "serial": "pyserial", "Crypto": "pycryptodome",
               "OpenSSL": "pyopenssl", "magic": "python-magic-bin", "ebooklib": "ebooklib", "barcode": "python-barcode", "midiutil": "midiutil", "speech_recognition": "speechrecognition",
               "slugify": "python-slugify", "jwt": "pyjwt", "attr": "attrs", "pkg_resources": "setuptools", "mpl_toolkits": "matplotlib", "pylab": "matplotlib"}
_PAQUETE = re.compile(r"[A-Za-z0-9](?:[\w.-]{0,60}[A-Za-z0-9])?(?:\[[\w,.-]{1,60}\])?(?:(?:==|>=|<=|~=|!=|<|>)[\w.*]{1,30}(?:,(?:==|>=|<=|~=|!=|<|>)[\w.*]{1,30})*)?")


class FaltaPreparar(RuntimeError):
    """Todavía no está con qué correrlo. cual: «python» o «node»."""

    def __init__(self, cual):
        super().__init__(f"falta preparar {QUE_SON[cual]}")
        self.cual = cual


def _uv():
    return LUGAR / "uv" / "uv.exe"


def _node():
    return LUGAR / "node" / "node.exe"


def _python():
    try:
        return next((p for p in sorted((LUGAR / "python").glob(f"cpython-{_PYTHON}*/python.exe"), reverse=True)), None)
    except OSError:
        return None


def esta(cual):
    return bool(_uv().is_file() and _python()) if cual == "python" else (_uv() if cual == "uv" else _node()).is_file()


def programa(cual):
    if not esta(cual):
        raise FaltaPreparar(cual)
    return _python() if cual == "python" else _uv() if cual == "uv" else _node()


def que_baja(cual):
    """Para mostrarlo antes de bajarlo: [líneas]."""
    faltan = [x for x in (("uv", "python") if cual == "python" else (cual,)) if not (esta(x) if x != "python" else _python())]
    return [f"{QUE_SON[x][:1].upper()}{QUE_SON[x][1:]}: unos {_PESAN[x]} MB, de {_SITIOS[x]}" for x in faltan] + (["Queda en la carpeta de ORION. En Windows no se instala nada"] if faltan else [])


def ocupa():
    return sum(p.stat().st_size for p in LUGAR.rglob("*") if p.is_file()) if LUGAR.is_dir() else 0


# ---------- Prepararlos ----------

def limpio(**mas):
    """Las variables de Windows sin las claves del usuario ni nada que cambie cómo trabajan, y todo lo que guarden, en la carpeta de ORION."""
    base = {c: v for c, v in os.environ.items() if not re.search(r"KEY|TOKEN|SECRET|PASS|CREDENTIAL", c.upper()) and not c.upper().startswith(("PYTHON", "UV_", "NODE_", "NPM_", "PIP_", "ORION_"))}
    rutas = [str(_node().parent), str(_uv().parent), *([str(_python().parent)] if _python() else [])]
    return {**base, "PATH": ";".join([*rutas, os.environ.get("PATH", "")]), "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1", "UV_NO_PROGRESS": "1", "UV_NO_CONFIG": "1",
            "UV_CACHE_DIR": str(LUGAR / "guardado" / "uv"), "UV_PYTHON_INSTALL_DIR": str(LUGAR / "python"), "UV_TOOL_DIR": str(LUGAR / "guardado" / "herramientas"),
            "UV_PYTHON_PREFERENCE": "only-managed", "UV_LINK_MODE": "copy", "UV_PYTHON_INSTALL_BIN": "0", "UV_PYTHON_INSTALL_REGISTRY": "0",
            "npm_config_cache": str(LUGAR / "guardado" / "npm"), "npm_config_update_notifier": "false", "npm_config_fund": "false", "npm_config_audit": "false", **mas}


def _descomprimir(paquete, destino, sin_primera=False):
    nuevo = destino.with_name(destino.name + ".nuevo")
    shutil.rmtree(nuevo, ignore_errors=True)
    with zipfile.ZipFile(paquete) as z:
        for x in z.infolist():
            partes = [p for p in x.filename.replace("\\", "/").split("/") if p][1 if sin_primera else 0:]
            if x.is_dir() or not partes:
                continue
            if ".." in partes or ":" in x.filename:
                raise ValueError("ese paquete trae una ruta rara, así que no lo usé")
            a = nuevo.joinpath(*partes)
            a.parent.mkdir(parents=True, exist_ok=True)
            with z.open(x) as de, open(a, "wb") as para:
                shutil.copyfileobj(de, para, 1 << 20)
    shutil.rmtree(destino, ignore_errors=True)
    nuevo.rename(destino)


def asegurar(cual, contar=lambda texto: None, comprobar=lambda: None):
    """Baja y arma lo que falte. contar(texto): cómo va."""
    with _candado:
        if esta(cual):
            return programa(cual)
        LUGAR.mkdir(parents=True, exist_ok=True)
        encerrado.abrirle(LUGAR)
        for a, destino, sin_primera, listo in ((_UV, LUGAR / "uv", False, _uv), (_NODE, LUGAR / "node", True, _node)):
            if (a is _UV) == (cual == "node") or listo().is_file():
                continue
            quien, dicho = "uv" if a is _UV else "node", [-1]

            def avance(van, total):
                comprobar()
                if total and van * 20 // total != dicho[0]:
                    dicho[0] = van * 20 // total
                    contar(f"Bajando {QUE_SON[quien]}: {van * 100 // total} %")
            paquete = bajar(a, LUGAR / "bajado" / a.nombre, avance)
            _descomprimir(paquete, destino, sin_primera)
            paquete.unlink(missing_ok=True)
        if cual == "python" and not _python():
            contar(f"Bajando Python {_PYTHON}")
            _correr([_uv(), "python", "install", _PYTHON], comprobar, "no pude preparar Python")
        return programa(cual)


def _correr(orden, comprobar, si_falla, minutos=15):
    c = Corrida([str(x) for x in orden], LUGAR, limpio())
    try:
        while not c.esperar(0.3):
            comprobar()
            if c.segundos > minutos * 60:
                raise RuntimeError(f"{si_falla}: tardó demasiado")
    finally:
        c.cortar()
    if c.codigo:
        raise RuntimeError(f"{si_falla}: {_motivo(c.salida)}")
    return c.salida


def _motivo(salida):
    lineas = [x.strip(" ×╰─▶│├") for x in salida.splitlines() if x.strip()]
    return " ".join(lineas[-4:])[-400:] or "no dijo por qué"


# ---------- Piezas de Python ----------

@functools.cache
def _de_python():
    return sys.stdlib_module_names | {"__future__"}


def que_importa(codigo, propios=()):
    """Las piezas que hacen falta para ese código, por lo que importa. Lo que no se entiende, no se adivina."""
    try:
        arbol = ast.parse(codigo)
    except (SyntaxError, ValueError):
        return []
    nombres = [x.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for x in n.names] + [n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom) and n.module and not n.level]
    sueltos = dict.fromkeys(n.partition(".")[0] for n in nombres)
    return [_PAQUETE_DE.get(n, n) for n in sueltos if n not in _de_python() and n not in propios]


def _nombre(paquete):
    return re.sub(r"[-_.]+", "-", re.split(r"[\[<>=!~]", paquete)[0]).lower()


def juntar(*listas):
    """Sin repetir la misma pieza con otra forma de escribirla. Vale la primera, que es la que trae la versión."""
    juntas = {}
    for p in (x for lista in listas for x in lista):
        p = re.sub(r"\s+", "", p)
        if not _PAQUETE.fullmatch(p):
            raise ValueError(f"«{p[:60]}» no es el nombre de una pieza de pypi.org")
        p = _PAQUETE_DE.get(p, p)
        juntas.setdefault(_nombre(p), p)
    return [juntas[n] for n in sorted(juntas)]


def _carpeta_de(paquetes):
    return LUGAR / "piezas" / hashlib.sha256("\n".join([_PYTHON, *paquetes]).encode()).hexdigest()[:16]


def faltan(paquetes):
    return bool(paquetes) and not (_carpeta_de(paquetes) / "listo").is_file()


def piezas(paquetes, comprobar=lambda: None):
    """La carpeta con esas piezas y las que ellas necesitan. Nada corre al bajarlas: tienen que venir ya armadas."""
    if not paquetes:
        return None
    carpeta = _carpeta_de(paquetes)
    with _candado:
        if faltan(paquetes):
            shutil.rmtree(carpeta, ignore_errors=True)
            carpeta.mkdir(parents=True)
            hasta = (datetime.now(UTC) - _UNA_SEMANA).strftime("%Y-%m-%dT00:00:00Z")
            _correr([programa("uv"), "pip", "install", "--python", programa("python"), "--target", carpeta, "--only-binary", ":all:", "--exclude-newer", hasta, *paquetes],
                    comprobar, f"no pude traer {', '.join(paquetes)}")
            (carpeta / "listo").write_text("\n".join(paquetes), "utf-8")
    return carpeta


# ---------- Correr algo encerrado ----------

DE_PYTHON, DE_NODE = {".py", ".pyw"}, {".js", ".mjs", ".cjs", ".ts", ".mts"}


def encerrar(guion, argumentos, carpeta, paquetes=(), internet=False, memoria=0):
    """Pone a correr ese programa encerrado en su carpeta de trabajo. Devuelve la corrida, para esperarla o cortarla."""
    raiz, casa = os.environ["SystemRoot"], str(carpeta)
    de_node = Path(guion).suffix.lower() in DE_NODE
    exe, suyas = programa("node" if de_node else "python"), piezas(list(paquetes))
    entorno = {"SystemRoot": raiz, "SystemDrive": os.environ.get("SystemDrive", "C:"), "PATH": f"{exe.parent};{raiz}\\System32", "TEMP": casa + "\\.temporal", "TMP": casa + "\\.temporal",
               "HOME": casa, "USERPROFILE": casa, "APPDATA": casa + "\\.temporal", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1", "MPLBACKEND": "Agg", "NO_COLOR": "1",
               "NUMBER_OF_PROCESSORS": str(os.cpu_count() or 4), **({"PYTHONPATH": str(suyas)} if suyas else {})}
    (Path(carpeta) / ".temporal").mkdir(exist_ok=True)
    encerrado.abrirle(carpeta, escribe=True)
    # Sin esas dos opciones, Node quiere mirar las carpetas de más arriba, que desde adentro no se ven.
    orden = [exe, *(["--preserve-symlinks", "--preserve-symlinks-main"] if de_node else ["-X", "utf8"]), guion, *argumentos]
    return encerrado.Encerrada([str(x) for x in orden], casa, entorno, memoria, internet)
