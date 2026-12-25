"""Capturas de pantalla en memoria, listas para el modelo de visión. No se guardan en disco."""

import ctypes
import struct
import zlib
from ctypes import byref, wintypes as w

from windows import ventanas

user32 = ventanas.user32
gdi32 = ctypes.WinDLL("gdi32")
for _f, _args, _res in [
    ("CreateCompatibleDC", [w.HDC], w.HDC), ("DeleteDC", [w.HDC], w.BOOL),
    ("CreateCompatibleBitmap", [w.HDC, ctypes.c_int, ctypes.c_int], w.HBITMAP),
    ("SelectObject", [w.HDC, w.HGDIOBJ], w.HGDIOBJ), ("DeleteObject", [w.HGDIOBJ], w.BOOL),
    ("SetStretchBltMode", [w.HDC, ctypes.c_int], ctypes.c_int),
    ("StretchBlt", [w.HDC] + [ctypes.c_int] * 4 + [w.HDC] + [ctypes.c_int] * 4 + [w.DWORD], w.BOOL),
    ("GetDIBits", [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT], ctypes.c_int),
]:
    getattr(gdi32, _f).argtypes, getattr(gdi32, _f).restype = _args, _res
user32.GetDC.argtypes, user32.GetDC.restype = [w.HWND], w.HDC
user32.ReleaseDC.argtypes = [w.HWND, w.HDC]
user32.PrintWindow.argtypes = [w.HWND, w.HDC, w.UINT]


class _Mapa(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("ancho", w.LONG), ("alto", w.LONG), ("planos", w.WORD),
                ("bits", w.WORD), ("resto", w.DWORD * 6)]


class Captura:
    """Una imagen de la pantalla y la cuenta para volver de la imagen a la pantalla."""

    def __init__(self, png, ancho, alto, area):
        self.png, self.ancho, self.alto, self.area = png, ancho, alto, area

    def punto(self, x, y):
        """De coordenadas relativas (0 a 1000, como las da el modelo) a píxeles de la pantalla."""
        i, a, d, b = self.area
        return round(i + (d - i) * x / 1000), round(a + (b - a) * y / 1000)


def _a_png(datos, ancho, alto):
    rgb = bytearray(ancho * alto * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = datos[2::4], datos[1::4], datos[0::4]
    fila = ancho * 3
    crudo = b"".join(b"\0" + rgb[i:i + fila] for i in range(0, len(rgb), fila))

    def parte(tipo, d):
        return struct.pack(">I", len(d)) + tipo + d + struct.pack(">I", zlib.crc32(tipo + d))
    return (b"\x89PNG\r\n\x1a\n" + parte(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + parte(b"IDAT", zlib.compress(crudo, 1)) + parte(b"IEND", b""))


impedida = lambda: False  # la pone el modo privado: ahí no se toma ninguna, ni para comprobar si algo cambió


def _tomar(area, maximo, minimo=0, pintar=None, ventana=None, en_crudo=False):
    """pintar(dc) dibuja la ventana en vez de copiarla de la pantalla. maximo y minimo: el lado más largo."""
    if impedida():
        raise RuntimeError("en modo privado no miro la pantalla")
    ancho, alto = area[2] - area[0], area[3] - area[1]
    if ancho <= 0 or alto <= 0:
        raise ValueError("no hay nada para capturar")
    escala = max(min(1, maximo / max(ancho, alto)), minimo / max(ancho, alto))
    final = max(1, round(ancho * escala)), max(1, round(alto * escala))
    pantalla = user32.GetDC(None)
    objetos, contextos = [], []
    try:
        def lienzo(tamano):
            dc = gdi32.CreateCompatibleDC(pantalla)
            mapa = gdi32.CreateCompatibleBitmap(pantalla, *tamano)
            gdi32.SelectObject(dc, mapa)
            contextos.append(dc)
            objetos.append(mapa)
            return dc, mapa
        origen, x, y = pantalla, area[0], area[1]
        if pintar:
            origen, _ = lienzo((ventana[2] - ventana[0], ventana[3] - ventana[1]))
            x, y = area[0] - ventana[0], area[1] - ventana[1]
            if not pintar(origen):
                raise RuntimeError("esa ventana no se dejó capturar")
        dc, mapa = lienzo(final)
        gdi32.SetStretchBltMode(dc, 4)
        if not gdi32.StretchBlt(dc, 0, 0, *final, origen, x, y, ancho, alto, 0x00CC0020):
            raise RuntimeError("no pude capturar la pantalla")
        info = _Mapa(40, final[0], -final[1], 1, 32)
        datos = ctypes.create_string_buffer(final[0] * final[1] * 4)
        gdi32.GetDIBits(dc, mapa, 0, final[1], datos, byref(info), 0)
        return datos.raw if en_crudo else Captura(_a_png(datos.raw, *final), *final, area)
    finally:
        for dc in contextos:
            gdi32.DeleteDC(dc)
        for o in objetos:
            gdi32.DeleteObject(o)
        user32.ReleaseDC(None, pantalla)


def de_monitor(numero=None, maximo=1600):
    return _tomar(ventanas.monitor(numero).area, maximo)


def de_ventana(hwnd, maximo=1600, minimo=0, parte=None):
    """Funciona aunque haya otra ventana encima; minimizada, no. parte: solo ese pedazo de la pantalla."""
    if user32.IsIconic(hwnd):
        raise ValueError("esa ventana está minimizada")
    area = ventana = _rect(hwnd)
    if parte:
        area = (*map(max, parte[:2], ventana[:2]), *map(min, parte[2:], ventana[2:]))
    return _tomar(area, maximo, minimo, lambda dc: user32.PrintWindow(hwnd, dc, 2), ventana)


def _rect(hwnd):
    r = w.RECT()
    user32.GetWindowRect(hwnd, byref(r))
    return r.left, r.top, r.right, r.bottom


def miniatura(hwnd):
    """La ventana en chiquito y sin comprimir, para saber si cambió."""
    r = _rect(hwnd)
    return _tomar(r, 160, 0, lambda dc: user32.PrintWindow(hwnd, dc, 2), r, en_crudo=True)


def distintas(a, b):
    """Si dos miniaturas muestran algo diferente. Ignora cambios mínimos, como un cursor que parpadea."""
    return len(a) != len(b) or sum(abs(x - y) > 24 for x, y in zip(a, b)) > len(a) * 0.004
