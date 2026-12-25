"""Bloquear, suspender, apagar y reiniciar la PC."""

import ctypes
import subprocess

_ORDENES = {"apagar": ["/s", "/t", "60"], "reiniciar": ["/r", "/t", "60"], "cancelar apagado": ["/a"]}


def bloquear():
    ctypes.windll.user32.LockWorkStation()


def suspender():
    ctypes.windll.powrprof.SetSuspendState(0, 0, 0)


def programar(accion):
    """Apaga o reinicia en un minuto, o cancela eso. False si no había nada para cancelar."""
    r = subprocess.run(["shutdown", *_ORDENES[accion]], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode not in (0, 1116):
        raise RuntimeError(f"Windows no lo permitió (código {r.returncode})")
    return not r.returncode
