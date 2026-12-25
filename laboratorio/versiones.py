"""Con qué versión de cada cosa se hizo cada medición: el núcleo, los modelos, las herramientas, las rutinas y las dependencias."""

import functools
import hashlib
import json
import platform
import sys
from importlib import metadata

import componentes
import mejoras
import propio
from ajustes import AQUI, OIDO, VERSION
from cerebro import razonamiento
from herramientas import base
from memoria import ahora
from windows import equipo

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS versiones (id INTEGER PRIMARY KEY AUTOINCREMENT, momento TEXT NOT NULL, datos TEXT NOT NULL);
"""
_NO_IMPORTAN = ("rutinas", "controlador de video")  # se anotan, pero no cambian lo que ORION sabe hacer


def marca(*partes):
    """Una huella corta: cambia si cambia cualquiera de las partes."""
    return hashlib.sha256(json.dumps(partes, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:10]


@functools.cache
def _codigo():
    """La huella del programa: del .exe, o de los .py si se corre desde el código."""
    if getattr(sys, "frozen", False):
        archivos = [sys.executable]
    else:
        archivos = sorted(p for p in AQUI.rglob("*.py") if p.relative_to(AQUI).parts[0] not in ("pruebas", "instalador"))
    suma = hashlib.sha256()
    for archivo in archivos:
        with open(archivo, "rb") as f:
            suma.update(hashlib.file_digest(f, "sha256").digest())
    suma.update(propio.marca().encode())
    return suma.hexdigest()[:10]


class Versiones:
    def __init__(self, memoria, motor, ajustes):
        memoria.crear(_ESQUEMA)
        self._memoria, self._motor, self._ajustes = memoria, motor, ajustes

    def _juntar(self):
        """Lo que hay ahora, o None si Ollama no contesta: sin saber qué modelo es, la anotación no serviría."""
        modelos = self._motor.versiones()
        if not modelos:
            return None
        ficha = equipo.ficha()
        datos = {"ORION": f"{VERSION} ({_codigo()})", "Ollama": componentes.Preparador(self._ajustes).version_ollama(),
                 "herramientas": f"{len(base.todas)} ({marca([(h.nombre, h.descripcion, h.esquema) for h in base.todas.values()])})",
                 "instrucciones": marca(razonamiento.sistema("", "", self._ajustes["personalidad"], self._ajustes["detalle"]))}
        for rol in ("principal", "ligero", "vision", "pesado"):
            nombre = self._ajustes["modelos"].get(rol)
            if nombre:
                datos[f"modelo {rol}"] = f"{nombre} ({modelos[nombre][:10]})" if nombre in modelos else f"{nombre}, sin instalar"
        mias = [(m["id"], m["titulo"]) for m in mejoras.todas() if m["estado"] == "activa"]
        if mias:
            datos["mejoras propias"] = f"{len(mias)} ({marca(mias)})"
        rutinas = self._memoria.filas("SELECT nombre, pasos FROM rutinas ORDER BY id")
        datos |= {"modelo de voz": self._ajustes["modelos.oido"] if (OIDO / self._ajustes["modelos.oido"]).exists() else "sin instalar",
                  "sherpa-onnx": componentes.MOTOR_VOZ.url.split("/")[-2], "whisper.cpp": componentes.WHISPER.url.split("/")[-2], "Python": platform.python_version(),
                  "Windows": platform.version(), "controlador de video": ficha.get("controlador") or "",
                  "rutinas": f"{len(rutinas)} ({marca(rutinas)})"}
        for paquete in ("anthropic", "comtypes"):
            try:
                datos[paquete] = metadata.version(paquete)
            except metadata.PackageNotFoundError:
                pass
        return {c: v for c, v in datos.items() if v}

    def anotar(self):
        """El número de la versión de ahora: la misma de antes si no cambió nada. None si no se pudo saber."""
        datos = self._juntar()
        if not datos:
            return None
        ultima = next(iter(self.lista(1)), None)
        if ultima and ultima["datos"] == datos:
            return ultima["id"]
        return self._memoria.ejecutar("INSERT INTO versiones(momento, datos) VALUES (?, ?)", ahora(), json.dumps(datos, ensure_ascii=False)).lastrowid

    def lista(self, limite=50):
        """De la última a la primera, cada una con lo que cambió respecto de la anterior."""
        filas = [{**f, "datos": json.loads(f["datos"])} for f in self._memoria.filas("SELECT * FROM versiones ORDER BY id DESC LIMIT ?", limite + 1)]
        for f, previa in zip(filas, filas[1:]):
            f["cambios"] = diferencias(previa["datos"], f["datos"])
        if filas and "cambios" not in filas[-1]:
            filas[-1]["cambios"] = []
        return filas[:limite]

    def una(self, id):
        filas = self._memoria.filas("SELECT * FROM versiones WHERE id = ?", id)
        return {**filas[0], "datos": json.loads(filas[0]["datos"])} if filas else None


def diferencias(antes, despues):
    """«Ollama: de 0.40.25 a 0.41.0»."""
    return [f"{c}: de {antes.get(c, 'nada')} a {despues.get(c, 'nada')}" for c in dict.fromkeys([*antes, *despues]) if antes.get(c) != despues.get(c)]


def cambia_algo(antes, despues):
    """Si entre las dos cambió algo que puede hacer que ORION conteste distinto."""
    return any(antes.get(c) != despues.get(c) for c in {*antes, *despues} - {*_NO_IMPORTAN})
