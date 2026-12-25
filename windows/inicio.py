"""Abrir ORION al encender la PC. Usa la lista de inicio del usuario: no necesita permisos de administrador."""

import sys
import winreg

_RUTA = r"Software\Microsoft\Windows\CurrentVersion\Run"
ES_EXE = getattr(sys, "frozen", False)


def leer():
    """True o False. None si no es ORION.exe: ahí no hay nada que abrir."""
    if not ES_EXE:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUTA) as k:
            return winreg.QueryValueEx(k, "ORION")[0].lower() == f'"{sys.executable}"'.lower()  # Windows no distingue mayúsculas
    except FileNotFoundError:
        return False


def poner(activo):
    if not ES_EXE:
        raise ValueError("solo disponible en ORION.exe")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUTA) as k:
        if activo:
            winreg.SetValueEx(k, "ORION", 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(k, "ORION")
            except FileNotFoundError:
                pass