"""La corriente y la batería, si la hay."""

import ctypes
from ctypes import byref, wintypes as w

from windows.ventanas import kernel32


class _Estado(ctypes.Structure):
    _fields_ = [("corriente", ctypes.c_ubyte), ("marca", ctypes.c_ubyte), ("carga", ctypes.c_ubyte), ("ahorro", ctypes.c_ubyte),
                ("queda", w.DWORD), ("total", w.DWORD)]


def _leer():
    e = _Estado()
    return e if kernel32.GetSystemPowerStatus(byref(e)) else None


def mantener_despierta(si):
    """Mientras haya trabajo en marcha, que Windows no suspenda la PC. La pantalla sí se puede apagar. Vale mientras viva el hilo que la llama."""
    kernel32.SetThreadExecutionState(w.DWORD(0x80000001 if si else 0x80000000))


def con_bateria():
    e = _leer()
    return bool(e) and e.marca != 128


def enchufada():
    """Si no está gastando la batería. Una PC de escritorio, siempre."""
    e = _leer()
    return not e or e.corriente != 0
