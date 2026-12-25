"""Mandar archivos a la Papelera de Windows y recuperarlos."""

import ctypes
import os
import sys
import time
from ctypes import byref, wintypes as w
from pathlib import Path

sys.coinit_flags = 0

import comtypes.client

_shell = ctypes.WinDLL("shell32")
_kernel = ctypes.WinDLL("kernel32")


class _Operacion(ctypes.Structure):
    _fields_ = [("ventana", w.HWND), ("que", w.UINT), ("de", w.LPCWSTR), ("a", w.LPCWSTR),
                ("marcas", w.WORD), ("abortado", w.BOOL), ("nombres", ctypes.c_void_p),
                ("titulo", w.LPCWSTR)]


class _Tamano(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("bytes", ctypes.c_longlong), ("cantidad", ctypes.c_longlong)]


def _tiene_papelera(ruta):
    """En un pendrive o una carpeta de red, «a la Papelera» borraría para siempre."""
    unidad = os.path.splitdrive(str(ruta))[0] + "\\"
    info = _Tamano(largo=ctypes.sizeof(_Tamano))
    return (_kernel.GetDriveTypeW(unidad) == 3
            and _shell.SHQueryRecycleBinW(unidad, byref(info)) == 0)


def mandar(rutas):
    """Todo a la Papelera. Si algo no se puede recuperar después, no borra nada."""
    rutas = [Path(r) for r in rutas]
    for r in rutas:
        if not r.exists():
            raise ValueError(f"no existe {r}")
        if not _tiene_papelera(r):
            raise ValueError(f"{r.name} está en una unidad sin Papelera: borrarlo sería definitivo")
    # A la Papelera, sin preguntar ni mostrar ventanas, pero avisando si no entrara en ella.
    op = _Operacion(None, 3, "\0".join(map(str, rutas)) + "\0\0", None, 0x40 | 0x10 | 0x4 | 0x4000, False)
    error = _shell.SHFileOperationW(byref(op))
    quedan = [r.name for r in rutas if r.exists()]
    if error or op.abortado or quedan:
        raise RuntimeError(f"no se pudo borrar {', '.join(quedan) or 'todo'}: puede estar en uso")


def recuperar(rutas):
    """Devuelve a su lugar lo que ORION mandó a la Papelera. Lo más reciente primero."""
    pendientes = {str(Path(r)).lower(): Path(r) for r in rutas}
    for r in pendientes.values():
        if r.exists():
            raise ValueError(f"ya hay otro {r.name} en ese lugar")
    papelera = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace(10)
    hallados = []
    for e in papelera.Items():
        origen = str(Path(e.ExtendedProperty("System.Recycle.DeletedFrom") or "") / Path(e.Name).name)
        # Windows puede ocultar la extensión en el nombre: se completa con la del archivo guardado.
        if not origen.lower().endswith(Path(e.Path).suffix.lower()):
            origen += Path(e.Path).suffix
        if origen.lower() in pendientes:
            hallados.append((str(e.ExtendedProperty("System.Recycle.DateDeleted")), origen.lower(), e))
    recuperados = []
    for _, origen, e in sorted(hallados, key=lambda h: h[0], reverse=True):
        destino = pendientes.pop(origen, None)
        if destino is None:
            continue
        e.InvokeVerb("undelete")
        limite = time.monotonic() + 5
        while not destino.exists() and time.monotonic() < limite:
            time.sleep(0.05)
        if not destino.exists():
            raise RuntimeError(f"Windows no pudo recuperar {destino.name}")
        recuperados.append(destino)
    if pendientes:
        raise RuntimeError(f"ya no están en la Papelera: {', '.join(p.name for p in pendientes.values())}")
    return recuperados
