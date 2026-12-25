"""Cuadros de Windows: elegir una carpeta o un archivo, y avisar un problema."""

import ctypes
import threading
from ctypes import byref, wintypes as w

_shell32, _ole32, _comdlg32 = ctypes.WinDLL("shell32"), ctypes.WinDLL("ole32"), ctypes.WinDLL("comdlg32")


class _Explorar(ctypes.Structure):
    _fields_ = [("dueno", w.HWND), ("raiz", ctypes.c_void_p), ("nombre", w.LPWSTR), ("titulo", w.LPCWSTR),
                ("marcas", w.UINT), ("funcion", ctypes.c_void_p), ("dato", w.LPARAM), ("imagen", ctypes.c_int)]


class _Archivo(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("dueno", w.HWND), ("programa", w.HINSTANCE), ("filtro", ctypes.c_void_p),
                ("filtro_propio", ctypes.c_void_p), ("largo_filtro", w.DWORD), ("cual", w.DWORD), ("ruta", ctypes.c_void_p),
                ("largo_ruta", w.DWORD), ("nombre", ctypes.c_void_p), ("largo_nombre", w.DWORD), ("carpeta", w.LPCWSTR),
                ("titulo", w.LPCWSTR), ("marcas", w.DWORD), ("donde", w.WORD), ("donde_ext", w.WORD), ("extension", w.LPCWSTR),
                ("dato", w.LPARAM), ("funcion", ctypes.c_void_p), ("plantilla", w.LPCWSTR), ("reservado", ctypes.c_void_p),
                ("reservado2", w.DWORD), ("marcas2", w.DWORD)]


_shell32.SHBrowseForFolderW.argtypes, _shell32.SHBrowseForFolderW.restype = [ctypes.POINTER(_Explorar)], ctypes.c_void_p
_shell32.SHGetPathFromIDListEx.argtypes = [ctypes.c_void_p, w.LPWSTR, w.DWORD, ctypes.c_int]
_ole32.CoTaskMemFree.argtypes = _ole32.OleInitialize.argtypes = [ctypes.c_void_p]


def _en_su_hilo(abrir):
    """Windows pide un hilo aparte, preparado para cuadros."""
    def correr():
        _ole32.OleInitialize(None)
        abrir()
        _ole32.OleUninitialize()
    hilo = threading.Thread(target=correr)
    hilo.start()
    hilo.join()


def elegir_carpeta(titulo, dueno=None):
    """La ruta que elige el usuario, o '' si cancela."""
    ruta = ctypes.create_unicode_buffer(32768)

    def abrir():
        elegida = _shell32.SHBrowseForFolderW(byref(_Explorar(dueno=dueno, titulo=titulo, marcas=0x51)))
        if elegida:
            _shell32.SHGetPathFromIDListEx(elegida, ruta, len(ruta), 0)
            _ole32.CoTaskMemFree(elegida)
    _en_su_hilo(abrir)
    return ruta.value


def elegir_archivo(titulo, guardar_como="", dueno=None, extension="json"):
    """La ruta de un archivo que ya existe o, con guardar_como, dónde guardar uno nuevo. '' si cancela."""
    ruta = ctypes.create_unicode_buffer(guardar_como, 32768)
    filtro = ctypes.create_unicode_buffer(f"Archivos {extension.upper()}\0*.{extension}\0\0")
    datos = _Archivo(largo=ctypes.sizeof(_Archivo), dueno=dueno, filtro=ctypes.addressof(filtro), cual=1, ruta=ctypes.addressof(ruta),
                     largo_ruta=len(ruta), titulo=titulo, extension=extension,
                     marcas=0x80808 | (0x2 if guardar_como else 0x1000))  # no cambia de carpeta; pregunta antes de pisar
    listo = []
    _en_su_hilo(lambda: listo.append((_comdlg32.GetSaveFileNameW if guardar_como else _comdlg32.GetOpenFileNameW)(byref(datos))))
    return ruta.value if listo[0] else ""


def elegir_archivos(titulo, dueno=None):
    """Las rutas de uno o varios archivos que ya existen. [] si cancela."""
    ruta, filtro = ctypes.create_unicode_buffer(65536), ctypes.create_unicode_buffer("Todos los archivos\0*.*\0\0")
    datos = _Archivo(largo=ctypes.sizeof(_Archivo), dueno=dueno, filtro=ctypes.addressof(filtro), cual=1, ruta=ctypes.addressof(ruta),
                     largo_ruta=len(ruta), titulo=titulo, marcas=0x81A08)  # varios, que existan, y sin cambiar de carpeta
    listo = []
    _en_su_hilo(lambda: listo.append(_comdlg32.GetOpenFileNameW(byref(datos))))
    return separar(ruta[:]) if listo[0] else []


def separar(crudo):
    """Con uno solo llega la ruta; con varios, la carpeta y después cada nombre."""
    primera, *nombres = crudo.split("\0\0", 1)[0].rstrip("\0").split("\0")
    return [f"{primera.rstrip(chr(92))}{chr(92)}{n}" for n in nombres] if nombres else [primera]


def avisar_problema(texto):
    ctypes.windll.user32.MessageBoxW(None, texto, "ORION", 0x10010)