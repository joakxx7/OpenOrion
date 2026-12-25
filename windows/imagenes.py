"""Achicar, recortar y convertir imágenes con GDI+, que ya viene con Windows."""

import ctypes
import uuid
from collections import Counter
from contextlib import contextmanager
from ctypes import byref, c_void_p, wintypes as w

ABRIBLES = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tif", ".tiff"}
_GUARDAR = {".png": "557cf406-1a04-11d3-9a73-0000f81ef32e", ".jpg": "557cf401-1a04-11d3-9a73-0000f81ef32e"}
_CALIDAD = "1d5be4b5-fa4a-452d-9cdd-5db35105e7eb"
_GIROS = {2: 4, 3: 2, 4: 6, 5: 5, 6: 1, 7: 7, 8: 3}  # cómo tenía el teléfono quien sacó la foto
_gdi = ctypes.WinDLL("gdiplus")
_iniciado = None


class _Inicio(ctypes.Structure):
    _fields_ = [("version", w.UINT), ("aviso", c_void_p), ("sin_hilo", w.BOOL), ("sin_codecs", w.BOOL)]


class _Dato(ctypes.Structure):
    _fields_ = [("id", w.ULONG), ("largo", w.ULONG), ("tipo", w.WORD), ("valor", ctypes.POINTER(w.WORD))]


class _Opciones(ctypes.Structure):
    _fields_ = [("cuantas", w.UINT), ("cual", ctypes.c_ubyte * 16), ("valores", w.ULONG), ("tipo", w.ULONG), ("valor", c_void_p)]


def _llamar(funcion, *args):
    global _iniciado
    if _iniciado is None:
        _iniciado = c_void_p()
        _gdi.GdiplusStartup(byref(_iniciado), byref(_Inicio(1)), None)
    r = getattr(_gdi, funcion)(*args)
    if r:
        raise ValueError({10: "no es una imagen", 2: "esa imagen está dañada o es de un formato que Windows no abre", 13: "no es una imagen",
                          7: "no pude guardar la imagen: puede faltar permiso o espacio", 3: "la imagen es demasiado grande"}.get(
            r, f"Windows no pudo con esa imagen (error {r})"))


@contextmanager
def _abierta(ruta):
    imagen, ancho, alto, largo = c_void_p(), w.UINT(), w.UINT(), w.UINT()
    _llamar("GdipLoadImageFromFile", str(ruta), byref(imagen))
    try:
        if not _gdi.GdipGetPropertyItemSize(imagen, 0x0112, byref(largo)) and largo.value:
            crudo = ctypes.create_string_buffer(largo.value)
            _llamar("GdipGetPropertyItem", imagen, 0x0112, largo, crudo)
            giro = _GIROS.get(_Dato.from_buffer(crudo).valor[0])
            if giro:
                _llamar("GdipImageRotateFlip", imagen, giro)
        _llamar("GdipGetImageWidth", imagen, byref(ancho))
        _llamar("GdipGetImageHeight", imagen, byref(alto))
        yield imagen, ancho.value, alto.value
    finally:
        _gdi.GdipDisposeImage(imagen)


def medidas(ruta):
    with _abierta(ruta) as (_, ancho, alto):
        return ancho, alto


def de_un_color(ruta, puntos=24):
    """(ancho, alto, qué parte es del color que más hay, cuántos colores), mirando unos puntos repartidos."""
    with _abierta(ruta) as (imagen, ancho, alto):
        vistos, color = Counter(), w.DWORD()
        for i in range(puntos * puntos):
            _llamar("GdipBitmapGetPixel", imagen, ancho * (2 * (i % puntos) + 1) // (2 * puntos), alto * (2 * (i // puntos) + 1) // (2 * puntos), byref(color))
            vistos[color.value] += 1
        return ancho, alto, max(vistos.values()) / (puntos * puntos), len(vistos)


def guardar_como(origen, destino, ancho, alto, parte=None):
    """La copia tiene exactamente esas medidas: si la forma no es la misma, recorta lo que sobra a los costados, sin deformar.

    parte: (x, y, ancho, alto) del pedazo que interesa. Sin eso, toda la imagen.
    """
    with _abierta(origen) as (imagen, a, b):
        x, y, a, b = parte or (0, 0, a, b)
        largo, altura = min(a, round(b * ancho / alto)), min(b, round(a * alto / ancho))
        jpg = destino.suffix.lower() in (".jpg", ".jpeg")
        nueva, lienzo, bordes = c_void_p(), c_void_p(), c_void_p()
        _llamar("GdipCreateBitmapFromScan0", ancho, alto, 0, 0x21808 if jpg else 0x26200A, None, byref(nueva))
        try:
            _llamar("GdipGetImageGraphicsContext", nueva, byref(lienzo))
            _llamar("GdipCreateImageAttributes", byref(bordes))
            try:
                _llamar("GdipSetImageAttributesWrapMode", bordes, 3, 0, False)  # sin una línea clara en los bordes
                _llamar("GdipSetInterpolationMode", lienzo, 7)
                _llamar("GdipSetPixelOffsetMode", lienzo, 2)
                if jpg:
                    _llamar("GdipGraphicsClear", lienzo, 0xFFFFFFFF)
                _llamar("GdipDrawImageRectRectI", lienzo, imagen, 0, 0, ancho, alto, x + (a - largo) // 2, y + (b - altura) // 2, largo, altura, 2,
                        bordes, None, None)
            finally:
                _gdi.GdipDisposeImageAttributes(bordes)
                _gdi.GdipDeleteGraphics(lienzo)
            formato = (ctypes.c_ubyte * 16)(*uuid.UUID(_GUARDAR[".jpg" if jpg else ".png"]).bytes_le)
            calidad = w.ULONG(92)
            opciones = _Opciones(1, (ctypes.c_ubyte * 16)(*uuid.UUID(_CALIDAD).bytes_le), 1, 4, ctypes.cast(byref(calidad), c_void_p))
            _llamar("GdipSaveImageToFile", nueva, str(destino), byref(formato), byref(opciones) if jpg else None)
        finally:
            _gdi.GdipDisposeImage(nueva)
