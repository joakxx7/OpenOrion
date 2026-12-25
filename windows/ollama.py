"""Decirle al Ollama de la PC dónde quedaron los modelos cuando se mudan.

Desde la versión 0.40 no los encuentra a través de un enlace: la lista sale vacía, como si se hubieran borrado. Hay que darle la carpeta verdadera en los dos
lugares donde la busca: la variable OLLAMA_MODELS del usuario, y «Model location» de su ventana, que manda sobre la otra. No necesita permisos de administrador.
"""

import contextlib
import ctypes
import logging
import os
import sqlite3
import winreg
from pathlib import Path

import mudanza


def fija():
    """Donde los guarda si nadie le dice otra cosa."""
    return Path.home() / ".ollama" / "models"


def carpeta():
    """Donde los busca ORION: el lugar de siempre, aunque ahí haya un enlace, o el que eligió el usuario en OLLAMA_MODELS."""
    dicha = os.environ.get("OLLAMA_MODELS")
    return fija() if not dicha or fija().is_junction() and mudanza.igual(fija().resolve(), Path(dicha).resolve()) else Path(dicha)


def _de_prueba():
    return bool(os.environ.get("ORION_HOME") or os.environ.get("ORION_APARTE"))  # un ORION aparte no le cambia nada al de la PC


def variable():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, "OLLAMA_MODELS")[0]
    except FileNotFoundError:
        return ""


def _poner_variable(valor):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
        if valor:
            winreg.SetValueEx(k, "OLLAMA_MODELS", 0, winreg.REG_SZ, valor)
        else:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(k, "OLLAMA_MODELS")
    # Que Windows se lo cuente a lo que se abra desde ahora, sin reiniciar.
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 2000, None)


def _en_su_ventana(base, real, antes):
    """Solo si tenía anotada una de las carpetas de antes: si el usuario eligió otra, es de él."""
    if not base.is_file():
        return
    with contextlib.closing(sqlite3.connect(base, timeout=3)) as b:
        for (anotada,) in b.execute("SELECT DISTINCT models FROM settings").fetchall():
            if anotada and any(mudanza.igual(anotada, a) for a in antes):
                b.execute("UPDATE settings SET models = ? WHERE models = ?", (str(real), anotada))
        b.commit()


def apuntar(real, antes=()):
    """real: dónde están de verdad. antes: por dónde se llegaba hasta ahora. Si algo no se puede, ORION sigue andando igual."""
    if _de_prueba():
        return
    try:
        valor = "" if mudanza.igual(real, fija()) else str(real)
        if variable() != valor:
            _poner_variable(valor)
        _en_su_ventana(Path(os.environ.get("LOCALAPPDATA", "")) / "Ollama" / "db.sqlite", real, [fija(), *antes])
    except (OSError, sqlite3.Error) as e:
        logging.warning("No le pude avisar a Ollama dónde están los modelos: %s", e)
