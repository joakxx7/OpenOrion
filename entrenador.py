"""Con qué aprende la IA propia: un Python aparte con PyTorch, que se baja la primera vez y trabaja fuera de ORION.

Todo sale de sus sitios oficiales (python.org, pypi.org, pytorch.org y huggingface.co), cada archivo con su versión y su huella fijas en
entrenador.json. No se instala nada en Windows: es una carpeta, y se borra entera.
"""

import json
import os
import re
import shutil
import struct
import sys
import zipfile
from pathlib import Path, PurePosixPath

import propio
from ajustes import AQUI, CARPETA, escribir, leer
from componentes import Archivo, Cancelada, ErrorComponente
from windows import equipo
from windows.hijos import Corrida

LUGAR = Path(os.environ.get("ORION_ENTRENADOR") or CARPETA / "entrenador")
PYTHON = LUGAR / "python" / "python.exe"
_ARMADO = LUGAR / "armado.json"
# Cuánta placa libre hace falta para enseñarle a cada uno, en GB: medido con el de 2B, y los otros según su tamaño.
BASES = {"qwen3.5:0.8b": 3.5, "qwen3.5:2b": 5.5, "qwen3.5:4b": 10}
_TIPO = "qwen35"  # la familia, como la llama llama.cpp
POCOS, SIN_MEMORIA = 2, 3  # con qué código termina entrenar.py
_CAPA = re.compile(r"blk\.\d+\.(?:attn_(?:q|k|v|output)|ffn_(?:gate|up|down))\.weight\.lora_[ab]")


def _hoja():
    return json.loads((AQUI / "entrenador.json").read_text("utf-8"))


def variante(ficha=None):
    """Qué PyTorch le va a esta PC. Con «cpu» aprende el procesador, que tarda muchísimo más."""
    f = ficha or equipo.ficha()
    if not f["nvidia"]:
        return "cpu"
    controlador = float((re.match(r"\d+(?:\.\d+)?", str(f["controlador"] or "")) or ["0"])[0])
    if re.search(r"RTX (?:PRO )?50\d\d", f["gpu"] or ""):  # las más nuevas no las entiende el de siempre
        return "cu130" if controlador >= 580 else "cpu"
    return "cu126" if controlador >= 528 else "cpu"


def _archivos(cual):
    hoja = _hoja()
    return [Archivo(*hoja["python"]), *(Archivo(*x[:4]) for x in hoja["piezas"] if x[4] in ("", cual))]


def _de_base(base):
    return [Archivo(*x) for x in _hoja()["bases"][base]]


def carpeta_de(base):
    return LUGAR / "bases" / base.replace(":", "-")


def armado():
    """El Python del entrenador está completo y es el que va en esta PC."""
    return PYTHON.is_file() and leer(_ARMADO).get("variante") == variante()


def tiene_base(base):
    return all((carpeta_de(base) / a.nombre).is_file() and (carpeta_de(base) / a.nombre).stat().st_size == a.bytes for a in _de_base(base))


def falta_bajar(base):
    """Cuántos bytes hay que descargar para poder enseñarle a esa."""
    return sum(a.bytes for a in (() if armado() else _archivos(variante()))) + (0 if tiene_base(base) else sum(a.bytes for a in _de_base(base)))


def ocupa():
    """Lo que hay en el disco, en bytes."""
    return sum(p.stat().st_size for p in LUGAR.rglob("*") if p.is_file()) if LUGAR.is_dir() else 0


def borrar():
    shutil.rmtree(LUGAR, ignore_errors=True)


# ---------- Armarlo ----------

def preparar(base, preparador, contar, cancelado):
    """Baja y arma lo que falte. preparador(): uno nuevo de componentes.py, que ya sabe retomar una descarga cortada y comprobarla."""
    if not armado():
        bajado, cual = LUGAR / "bajado", variante()
        archivos = _archivos(cual)
        preparador().bajar_partes(archivos, bajado, "Descargando con qué aprende")
        _armar(archivos, bajado, contar, cancelado)
        contar(paso="Probando el entrenador", detalle="La primera vez tarda un minuto")
        c = Corrida([str(PYTHON), "-I", "-c", "import torch, transformers; print('anda', torch.cuda.is_available())"], LUGAR, _entorno())
        try:
            while not c.esperar(0.3):
                if cancelado.is_set():
                    raise Cancelada
                if c.segundos > 400:
                    break
        finally:
            c.cortar()
        if "anda" not in c.salida:
            raise ErrorComponente("el entrenador no abre en esta PC: " + " ".join(c.salida.split())[-200:])
        escribir(_ARMADO, {"variante": cual, "placa": "anda True" in c.salida})
        shutil.rmtree(bajado, ignore_errors=True)
    if not tiene_base(base):
        preparador().bajar_partes(_de_base(base), carpeta_de(base), "Descargando el modelo al que le voy a enseñar")


def _armar(archivos, bajado, contar, cancelado):
    """Descomprime cada pieza en su lugar. Son archivos .whl: un zip con las carpetas ya hechas."""
    nuevo = LUGAR / "python.nuevo"
    shutil.rmtree(nuevo, ignore_errors=True)
    total, van = sum(a.bytes for a in archivos), 0
    for a in archivos:
        contar(paso="Armando el entrenador", detalle=a.nombre.split("-")[0], total=van / total)
        de_python = a.nombre.endswith(".zip")
        with zipfile.ZipFile(bajado / a.nombre) as z:
            for x in z.infolist():
                if cancelado.is_set():
                    raise Cancelada
                destino = None if x.is_dir() else donde_va(x.filename)
                if destino:
                    destino = (nuevo if de_python else nuevo / "Lib" / "site-packages") / destino
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(x) as de, open(destino, "wb") as para:
                        shutil.copyfileobj(de, para, 1 << 20)
        van += a.bytes
    for dll in (AQUI / "bibliotecas").glob("*.dll"):  # de Microsoft: una PC recién instalada no las trae
        if not (nuevo / dll.name).exists():
            shutil.copy2(dll, nuevo / dll.name)
    shutil.rmtree(PYTHON.parent, ignore_errors=True)
    nuevo.rename(PYTHON.parent)


def donde_va(nombre):
    """En qué lugar queda un archivo de una pieza, o None si no hace falta. Nada puede salir de la carpeta."""
    partes = PurePosixPath(nombre.replace("\\", "/")).parts
    if not partes or partes[0] == "/" or ".." in partes or ":" in nombre:
        raise ErrorComponente("una pieza del entrenador trae una ruta rara, así que no la usé")
    if partes[0].endswith(".data"):  # las que separan lo que va en cada lado
        return Path(*partes[2:]) if partes[1] in ("purelib", "platlib") and len(partes) > 2 else None
    return Path(*partes)


# ---------- Enseñar ----------

def _entorno():
    """Sin las claves del usuario, y sin nada que cambie cómo trabaja PyTorch."""
    return {c: v for c, v in os.environ.items() if not c.upper().endswith(("_KEY", "_TOKEN")) and not c.upper().startswith(("PYTHON", "TORCH", "HF_", "CUDA_"))}


def guion():
    """El programa que enseña: también se puede llevar a otra PC, con los ejemplos."""
    return propio.ruta("entrenar.py")


def pedido(base, carpeta, ejemplos, placa, hilos, anterior=""):
    return {"base": str(carpeta_de(base)), "carpeta": str(carpeta), "ejemplos": str(ejemplos), "anterior": str(anterior), "placa": placa, "hilos": hilos, "tipo": _TIPO,
            "rango": 16, "alfa": 16, "junto": 4, "vueltas": 3, "ritmo": 0.0002, "largo": 3072, "pocos": 8}


def correr(p, contar, cancelado):
    """Le enseña, contando cómo va con cada cosa que dice. Si se corta, la próxima vez sigue desde donde quedó. Devuelve el resultado."""
    carpeta = Path(p["carpeta"])
    escribir(carpeta / "pedido.json", p)
    c, vistas = Corrida([str(PYTHON), "-I", "-X", "utf8", str(guion()), str(carpeta / "pedido.json")], carpeta, _entorno()), 0
    try:
        fin = False
        while not fin:
            if cancelado.is_set():
                raise Cancelada
            fin = c.esperar(0.5)
            dicho = [json.loads(x) for x in c.salida.splitlines() if x.startswith("{") and x.endswith("}")]
            for d in dicho[vistas:]:
                contar(d)
            vistas = max(vistas, len(dicho))
    finally:
        c.cortar()
    ultimo = dicho[-1] if dicho else {}
    if c.codigo == 0 and ultimo.get("listo"):
        return ultimo
    raise ErrorComponente(ultimo.get("error") or " ".join((c.salida.splitlines() or ["se cerró sin decir por qué"])[-1].split())[:300])


def revisar_aprendido(archivo):
    """Que ese archivo sea de verdad unas capas aprendidas para esta familia de modelos, y no otra cosa. ValueError si no."""
    with open(archivo, "rb") as f:
        def leer_(forma):
            crudo = f.read(struct.calcsize(forma))
            if len(crudo) < struct.calcsize(forma):
                raise ValueError("ese archivo está incompleto")
            return struct.unpack(forma, crudo)[0]

        def texto():
            largo = leer_("<Q")
            if largo > 4096:
                raise ValueError("ese archivo no es de una IA de ORION")
            return f.read(largo).decode("utf-8", "replace")
        if f.read(4) != b"GGUF" or leer_("<I") != 3:
            raise ValueError("ese archivo no es de una IA de ORION")
        partes, datos, dice = leer_("<Q"), leer_("<Q"), {}
        for _ in range(min(datos, 40)):
            clave, tipo = texto(), leer_("<I")
            dice[clave] = texto() if tipo == 8 else leer_({4: "<I", 5: "<i", 6: "<f"}.get(tipo, "<Q"))
        if dice.get("general.type") != "adapter" or dice.get("general.architecture") != _TIPO or datos > 40 or partes > 2000:
            raise ValueError("ese archivo no es de una IA de ORION")
        for _ in range(partes):
            nombre, medidas = texto(), leer_("<I")
            if not _CAPA.fullmatch(nombre) or medidas != 2:
                raise ValueError("ese archivo trae partes que no conozco")
            f.read(8 * medidas + 12)
        if not partes:
            raise ValueError("ese archivo está vacío")
