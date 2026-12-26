"""Perfiles locales para el banco Supertonic 3 que ya instala ORION."""

import json
import math
import re
import struct
from array import array
from pathlib import Path

from windows import carpetas

PREVIAS = {"relator": (6, 8, 35), "calma": (2, 4, 40), "narrador": (7, 9, 45)}
_MEZCLA = re.compile(r"mezcla:([0-9]):([0-9]):([1-9][0-9]?)")
_CABECERA = struct.Struct("<6q")
_TTL, _DP = 50 * 256, 8 * 16


def combinacion(voz):
    if voz in PREVIAS:
        return PREVIAS[voz]
    if m := _MEZCLA.fullmatch(voz):
        return tuple(map(int, m.groups()))


def _vector(datos, nombre, alto, ancho):
    seccion = datos[nombre]
    if seccion["dims"] != [1, alto, ancho]:
        raise ValueError
    filas, = seccion["data"]
    if len(filas) != alto or any(len(f) != ancho for f in filas):
        raise ValueError
    valores = [x for fila in filas for x in fila]
    if not all(type(v) in (float, int) and -4 <= v <= 4 and math.isfinite(v) for v in valores) or not any(valores):
        raise ValueError
    return array("f", valores)


def leer(ruta):
    """Solo dos tablas de números. Nunca se carga un ejecutable, modelo ONNX o código del archivo elegido."""
    p = Path(ruta)
    if p.suffix.lower() != ".json" or not p.is_absolute() or str(p).startswith("\\\\") or p.is_symlink():
        raise ValueError("elige un perfil JSON local de Supertonic 3")
    try:
        if p.resolve() != p or p.stat().st_size > 1_000_000:
            raise ValueError
        with p.open("rb") as archivo:
            datos = json.loads(archivo.read(1_000_001))
        return _vector(datos, "style_ttl", 50, 256), _vector(datos, "style_dp", 8, 16)
    except (OSError, KeyError, TypeError, ValueError, RecursionError, OverflowError):
        raise ValueError("no es un perfil de voz compatible con Supertonic 3") from None


def importar(ruta, destino):
    origen = Path(ruta)
    if origen.suffix.lower() != ".json" or str(origen).startswith("\\\\") or origen.is_symlink():
        raise ValueError("elige un perfil JSON local")
    ttl, dp = leer(carpetas.elegida(str(origen)))
    guardar(destino, ttl, dp)


def guardar(destino, ttl, dp):
    import ajustes
    def tabla(x, ancho):
        return {"dims": [1, len(x) // ancho, ancho], "data": [[x[i:i+ancho].tolist() for i in range(0, len(x), ancho)]]}
    ajustes.escribir(destino, {"style_ttl": tabla(ttl, 256), "style_dp": tabla(dp, 16)})


def mezclar(carpeta, mezcla):
    datos = (carpeta / "voice.bin").read_bytes()
    if (len(datos) != _CABECERA.size + 40 * (_TTL + _DP)
            or _CABECERA.unpack_from(datos) != (10, 50, 256, 10, 8, 16)):
        raise ValueError("esta mezcla necesita el banco original de diez voces")
    banco = array("f", datos[_CABECERA.size:])
    a, b, parte = mezcla

    def combinar(inicio, largo):
        i, j = inicio + a * largo, inicio + b * largo
        return array("f", ((banco[i+k] * (100-parte) + banco[j+k] * parte) / 100 for k in range(largo)))
    return combinar(0, _TTL), combinar(10 * _TTL, _DP)


def banco(ttl, dp):
    return _CABECERA.pack(1, 50, 256, 1, 8, 16) + ttl.tobytes() + dp.tobytes()
