"""Programas encerrados: ven su carpeta de trabajo y nada más.

Usa el encierro que Windows les pone a las aplicaciones de la tienda: adentro no se ven los archivos del usuario, no se
puede hablar con otros programas de esta PC ni con los aparatos de la casa, y a internet se sale solo si se le da permiso.
Lo hace cumplir Windows, así que vale para cualquier programa y para todo lo que ese programa abra.
"""

import ctypes
import msvcrt
import os
import subprocess
from ctypes import byref
from ctypes import wintypes as w

from windows import hijos

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_userenv = ctypes.WinDLL("userenv", use_last_error=True)
_advapi = ctypes.WinDLL("advapi32", use_last_error=True)
_NOMBRE = "ORION.Encerrado"
TODOS = "S-1-15-2-1"        # cualquier programa encerrado: para lo que solo se lee
_INTERNET = "S-1-15-3-1"    # permiso de salir a internet, y no a la red de la casa


class _Sid(ctypes.Structure):
    _fields_ = [("sid", ctypes.c_void_p), ("atributos", w.DWORD)]


class _Capacidades(ctypes.Structure):
    _fields_ = [("quien", ctypes.c_void_p), ("puede", ctypes.POINTER(_Sid)), ("cuantas", w.DWORD), ("reservado", w.DWORD)]


class _Inicio(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("reservado", w.LPWSTR), ("escritorio", w.LPWSTR), ("titulo", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("ancho", w.DWORD), ("alto", w.DWORD),
                ("columnas", w.DWORD), ("filas", w.DWORD), ("color", w.DWORD), ("marcas", w.DWORD), ("mostrar", w.WORD), ("cb2", w.WORD), ("reservado2", ctypes.c_void_p),
                ("entra", w.HANDLE), ("sale", w.HANDLE), ("errores", w.HANDLE), ("lista", ctypes.c_void_p)]


class _Nacido(ctypes.Structure):
    _fields_ = [("proceso", w.HANDLE), ("hilo", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


_k.InitializeProcThreadAttributeList.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t)]
_k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]
_k.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
_k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
_k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
_k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
_k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
_k.CloseHandle.argtypes = [w.HANDLE]
_k.LocalFree.argtypes = [ctypes.c_void_p]
_userenv.CreateAppContainerProfile.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, ctypes.POINTER(ctypes.c_void_p)]
_userenv.CreateAppContainerProfile.restype = _userenv.DeleteAppContainerProfile.restype = ctypes.c_long
_userenv.DeleteAppContainerProfile.argtypes = [w.LPCWSTR]
_userenv.DeriveAppContainerSidFromAppContainerName.argtypes = [w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
_userenv.DeriveAppContainerSidFromAppContainerName.restype = ctypes.c_long
_advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
_advapi.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]


def _quien():
    """Con qué identidad corren. La primera vez, Windows la anota y le hace su carpeta."""
    sid = ctypes.c_void_p()
    if _userenv.CreateAppContainerProfile(_NOMBRE, "ORION", "Programas que ORION corre encerrados", None, 0, byref(sid)) and (
            _userenv.DeriveAppContainerSidFromAppContainerName(_NOMBRE, byref(sid))):  # ya estaba
        raise OSError("esta versión de Windows no sabe encerrar programas")
    return sid


def olvidar():
    """Al desinstalar: Windows borra esa identidad y su carpeta."""
    _userenv.DeleteAppContainerProfile(_NOMBRE)


def _en_letras(sid):
    letras = w.LPWSTR()
    if not _advapi.ConvertSidToStringSidW(sid, byref(letras)):
        raise ctypes.WinError(ctypes.get_last_error())
    texto = letras.value
    _k.LocalFree(letras)
    return texto


def abrirle(carpeta, escribe=False):
    """Deja que los encerrados lean esa carpeta o, con escribe, que trabajen en ella."""
    quien, que = (_en_letras(_quien()), "M") if escribe else (TODOS, "RX")
    r = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "icacls.exe"), str(carpeta), "/grant", f"*{quien}:(OI)(CI){que}", "/q"],
                       capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise OSError("Windows no dejó preparar la carpeta de trabajo")


class _Proceso:
    """Lo que hace falta de subprocess.Popen, que no sabe abrir programas encerrados."""

    def __init__(self, orden, carpeta, entorno, internet):
        leer, escribir = os.pipe()
        nada = os.open(os.devnull, os.O_RDONLY)
        lista = None
        try:
            for x in (escribir, nada):
                os.set_inheritable(x, True)
            sale, entra = msvcrt.get_osfhandle(escribir), msvcrt.get_osfhandle(nada)
            suelta = ctypes.c_void_p()
            _advapi.ConvertStringSidToSidW(_INTERNET, byref(suelta))
            puede = (_Sid * 1)(_Sid(suelta, 4))
            quien = _quien()
            capacidades = _Capacidades(quien, puede, 1 if internet else 0, 0)
            largo = ctypes.c_size_t()
            _k.InitializeProcThreadAttributeList(None, 2, 0, byref(largo))
            lista = ctypes.create_string_buffer(largo.value)
            if not _k.InitializeProcThreadAttributeList(lista, 2, 0, byref(largo)):
                raise ctypes.WinError(ctypes.get_last_error())
            hereda = (w.HANDLE * 2)(entra, sale)
            for cual, valor in ((0x20009, capacidades), (0x20002, hereda)):  # encerrado, y de ORION recibe solo estas dos tuberías
                if not _k.UpdateProcThreadAttribute(lista, 0, cual, byref(valor), ctypes.sizeof(valor), None, None):
                    raise ctypes.WinError(ctypes.get_last_error())
            inicio, nacido = _Inicio(cb=ctypes.sizeof(_Inicio), marcas=0x100, entra=entra, sale=sale, errores=sale, lista=ctypes.addressof(lista)), _Nacido()
            entorno = {**entorno, "LOCALAPPDATA": os.environ["LOCALAPPDATA"]}  # sin ella no abre; Windows la cambia por la del encierro
            variables = ctypes.create_unicode_buffer("".join(f"{c}={v}\0" for c, v in sorted(entorno.items(), key=lambda x: x[0].upper())) + "\0")
            linea = ctypes.create_unicode_buffer(subprocess.list2cmdline(map(str, orden)))
            marcas = 0x80000 | 0x400 | 0x08000000 | 0x4000 | 0x4  # sin consola, prioridad baja, y detenido hasta estar en su grupo
            if not _k.CreateProcessW(str(orden[0]), linea, None, None, True, marcas, variables, str(carpeta), byref(inicio), byref(nacido)):
                raise ctypes.WinError(ctypes.get_last_error())
            _k.CloseHandle(nacido.hilo)
        except BaseException:
            os.close(leer)
            raise
        finally:
            os.close(escribir)
            os.close(nada)
            if lista is not None:
                _k.DeleteProcThreadAttributeList(lista)
        self._handle, self.pid, self.returncode, self.stdout = nacido.proceso, nacido.pid, None, os.fdopen(leer, "rb")

    def wait(self, segundos=None):
        if self.returncode is None:
            if _k.WaitForSingleObject(self._handle, 0xFFFFFFFF if segundos is None else max(0, int(segundos * 1000))):
                raise subprocess.TimeoutExpired("", segundos)
            codigo = w.DWORD()
            _k.GetExitCodeProcess(self._handle, byref(codigo))
            self.returncode = codigo.value
        return self.returncode

    def kill(self):
        _k.TerminateProcess(self._handle, 1)

    def __del__(self):
        if handle := getattr(self, "_handle", None):
            _k.CloseHandle(handle)


class Encerrada(hijos.Corrida):
    """Como Corrida, encerrada. La carpeta de trabajo tiene que haber pasado por abrirle(carpeta, escribe=True)."""

    def __init__(self, orden, carpeta, entorno, memoria=0, internet=False):
        self._internet = internet
        super().__init__(orden, carpeta, entorno, memoria)

    def _abrir(self, orden, carpeta, entorno):
        return _Proceso(orden, carpeta, entorno, self._internet)
