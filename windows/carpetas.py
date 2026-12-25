"""Las carpetas personales del usuario y cuáles puede tocar ORION."""

import ctypes
import os
import re
import uuid
from ctypes import wintypes as w
from pathlib import Path

from memoria import normal

_kernel = ctypes.WinDLL('kernel32', use_last_error=True)
_kernel.CreateFileW.restype, _kernel.CreateFileW.argtypes = w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
_kernel.CloseHandle.argtypes = [w.HANDLE]

_CONOCIDAS = {
    "Escritorio": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641",
    "Documentos": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "Descargas": "374DE290-123F-4565-9164-39C4925E467B",
    "Imágenes": "33E28130-4E1E-4676-835A-98395C3BC3BB",
    "Música": "4BD8D571-6D19-48D3-BE97-422220080E43",
    "Videos": "18989B1D-99B5-455B-841C-AB7C74E4DDFC"}
_ALIAS = {"desktop": "Escritorio", "documents": "Documentos", "mis documentos": "Documentos",
          "downloads": "Descargas", "pictures": "Imágenes", "mis imagenes": "Imágenes", "music": "Música"}
# Aunque estén dentro de una carpeta autorizada, acá hay claves o cosas de los programas.
_RESERVADAS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".orion", ".jarvis", ".claude", ".config", "appdata",
               "$recycle.bin", "system volume information"}
_NO_VALE = re.compile(r'[<>:"|?*\x00-\x1f]|[. ]$|^(con|prn|aux|nul|com\d|lpt\d)(\.|$)', re.IGNORECASE)


def reservada(ruta):
    return bool(_RESERVADAS & {x.lower() for x in ruta.parts})


def _conocida(codigo):
    """Windows sabe dónde está cada una, aunque el usuario la haya movido o use OneDrive."""
    id, ruta = (ctypes.c_ubyte * 16)(*uuid.UUID(codigo).bytes_le), ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(id, 0, None, ctypes.byref(ruta)):
        return None
    p = Path(ruta.value)
    ctypes.windll.ole32.CoTaskMemFree(ruta)
    return p


def personales():
    todas = {nombre: _conocida(codigo) for nombre, codigo in _CONOCIDAS.items()}
    return {n: p for n, p in todas.items() if p and p.is_dir()}


def autorizable(ruta):
    """La carpeta lista para autorizar; si es del sistema o no existe, lo explica."""
    p = Path(ruta)
    if ruta.startswith(("\\\\", "//")) or not p.is_absolute() or not p.is_dir():
        raise ValueError(f"no existe la carpeta {ruta}")
    return _que_no_sea_de_windows(p.resolve())


def elegida(ruta):
    """Un archivo o una carpeta que el usuario eligió recién, esté donde esté. Lo de Windows, lo de los programas y las claves, no."""
    p = Path(ruta)
    if ruta.startswith(("\\\\", "//")) or not p.is_absolute() or not p.exists():
        raise ValueError(f"no encuentro {p.name or ruta}")
    p = p.resolve()
    if p.is_dir() and p == Path.home().resolve():
        raise ValueError("esa es tu carpeta de usuario entera: elige la que necesites de adentro")
    try:
        return _que_no_sea_de_windows(p)
    except ValueError:
        raise ValueError(f"{p.name or p} es de Windows, de un programa o guarda claves, y eso no lo toco") from None


def por_crear(ruta):
    """Lo mismo, para una carpeta que el usuario nombró y puede no existir todavía."""
    p = Path(ruta.strip().strip('"').replace("/", "\\"))
    if str(p).startswith("\\\\") or not p.is_absolute() or not Path(p.anchor).is_dir():
        raise ValueError(f"no existe {p.anchor or ruta}")
    if any(_NO_VALE.search(parte) for parte in p.parts[1:]):
        raise ValueError(f"Windows no acepta una carpeta que se llame así: {ruta}")
    return _que_no_sea_de_windows(p.resolve())


def _que_no_sea_de_windows(p):
    for variable in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        s = Path(os.environ.get(variable, r"C:\Windows")).resolve()
        if p == s or s in p.parents or p in s.parents:
            raise ValueError("esa carpeta es de Windows o de los programas, y por seguridad no se autoriza")
    if reservada(p):
        raise ValueError("esa carpeta guarda claves o datos de programas, y no se autoriza")
    return p


def autorizadas(propias=()):
    """{nombre: ruta}: las personales y las que sumó el usuario."""
    todas = dict(personales())
    for ruta in propias:
        try:
            p = autorizable(ruta)
        except ValueError:
            continue  # la borró, o es un disco que no está conectado
        todas[p.name or str(p)] = p
    return todas


def lo_escriben(ruta):
    """Si algún programa lo tiene abierto para escribir: un video que se está exportando ya existe, y todavía no sirve."""
    manija = _kernel.CreateFileW(str(ruta), 0x80000000, 1, None, 3, 0, None)  # solo comparte con quien lee
    if manija != w.HANDLE(-1).value:
        _kernel.CloseHandle(manija)
        return False
    return ctypes.get_last_error() == 32


def ubicar(dicha, permitidas, nueva=False):
    """De lo que dijo el modelo («Descargas/foto.jpg») a una ruta real, siempre dentro de lo autorizado.

    FileNotFoundError: el lugar es válido, pero no hay nada ahí.
    """
    limpia = dicha.strip().strip('"').replace("/", "\\")
    # Con solo mirar una ruta de red, Windows se conecta a ese servidor y le manda datos de la sesión.
    if limpia.startswith("\\\\"):
        raise ValueError("no uso carpetas de red")
    primera, _, resto = limpia.partition("\\")
    por_nombre = {normal(n): p for n, p in permitidas.items()}
    base = por_nombre.get(normal(_ALIAS.get(normal(primera), primera)))
    if base:
        p = base / resto if resto else base
    elif Path(limpia).is_absolute():
        p = Path(limpia)
    else:
        existentes = [b / limpia for b in permitidas.values() if (b / limpia).exists()]
        if not existentes and not nueva:
            raise FileNotFoundError(f"no encontré {dicha}")
        p = existentes[0] if existentes else permitidas.get("Documentos", Path.home()) / limpia
    p = p.resolve()  # deshace los «..» y los enlaces antes de comprobar
    if not any(p == b.resolve() or b.resolve() in p.parents for b in permitidas.values()):
        raise ValueError(f"{p} está fuera de las carpetas autorizadas: {', '.join(permitidas)}. "
                         "El usuario puede sumar otra en Ajustes")
    if reservada(p):
        raise ValueError("esa carpeta es de claves o datos de programas, y no se toca")
    if nueva:
        for parte in p.parts[1:]:
            if _NO_VALE.search(parte):
                raise ValueError(f"Windows no acepta el nombre «{parte}»")
    elif not p.exists():
        raise FileNotFoundError(f"no existe {p}")
    return p
