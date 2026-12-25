"""Teclado y mouse. Antes de cada pulsación comprueba que la ventana correcta esté adelante."""

import ctypes
import threading
import time
from ctypes import wintypes as w

from windows import ventanas

user32 = ventanas.user32
kernel32 = ventanas.kernel32


class _Mouse(ctypes.Structure):
    _fields_ = [("x", w.LONG), ("y", w.LONG), ("dato", w.DWORD), ("marcas", w.DWORD),
                ("hora", w.DWORD), ("extra", ctypes.c_size_t)]


class _Tecla(ctypes.Structure):
    _fields_ = [("tecla", w.WORD), ("codigo", w.WORD), ("marcas", w.DWORD), ("hora", w.DWORD),
                ("extra", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("mouse", _Mouse), ("tecla", _Tecla)]


class _Entrada(ctypes.Structure):
    _fields_ = [("tipo", w.DWORD), ("u", _Union)]


class _Ultima(ctypes.Structure):
    _fields_ = [("largo", w.UINT), ("hora", w.DWORD)]


user32.SendInput.argtypes = [w.UINT, ctypes.POINTER(_Entrada), ctypes.c_int]
user32.SendInput.restype = w.UINT
user32.VkKeyScanW.argtypes, user32.VkKeyScanW.restype = [w.WCHAR], ctypes.c_short
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [w.POINT], w.HWND

_MODIFICADORES = {"ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "mayus": 0x10,
                  "mayúsculas": 0x10, "win": 0x5B, "windows": 0x5B}
_TECLAS = {"enter": 0x0D, "intro": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "espacio": 0x20,
           "space": 0x20, "return": 0x0D,
           "borrar": 0x08, "retroceso": 0x08, "backspace": 0x08, "suprimir": 0x2E, "supr": 0x2E,
           "delete": 0x2E, "inicio": 0x24, "home": 0x24, "fin": 0x23, "end": 0x23, "repag": 0x21,
           "pageup": 0x21, "avpag": 0x22, "pagedown": 0x22, "izquierda": 0x25, "left": 0x25,
           "arriba": 0x26, "up": 0x26, "derecha": 0x27, "right": 0x27, "abajo": 0x28, "down": 0x28,
           "insert": 0x2D, "impr": 0x2C, **{f"f{n}": 0x6F + n for n in range(1, 25)}}
_EXTENDIDAS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B}
# Abren Ejecutar, el menú de administrador o cierran la sesión: ORION no las usa.
_PROHIBIDAS = {(0x5B, ord("R")), (0x5B, ord("X")), (0x5B, ord("L"))}

_candado = threading.Lock()
_apretadas = set()
_ultima_propia = 0


class UsuarioOcupado(Exception):
    pass


def apartar():
    """Lo pone principal.py: que la bolita no se quede en el medio."""


def _enviar(*entradas):
    global _ultima_propia
    bloque = (_Entrada * len(entradas))(*entradas)
    enviadas = user32.SendInput(len(bloque), bloque, ctypes.sizeof(_Entrada))
    _ultima_propia = kernel32.GetTickCount()
    if enviadas != len(bloque):
        raise RuntimeError("Windows no dejó usar el teclado o el mouse: puede que esa ventana corra "
                           "como administrador")


def _tecla(codigo, soltar=False):
    marcas = (2 if soltar else 0) | (1 if codigo in _EXTENDIDAS else 0)
    (_apretadas.discard if soltar else _apretadas.add)(codigo)
    return _Entrada(1, _Union(tecla=_Tecla(codigo, user32.MapVirtualKeyW(codigo, 0), marcas, 0, 0)))


def _letra(unidad, soltar=False):
    return _Entrada(1, _Union(tecla=_Tecla(0, unidad, 4 | (2 if soltar else 0), 0, 0)))


def soltar_todo():
    """Para la parada de emergencia: que no quede ninguna tecla ni botón apretado."""
    with _candado:
        entradas = [_tecla(c, soltar=True) for c in list(_apretadas)]
        entradas.append(_Entrada(0, _Union(mouse=_Mouse(0, 0, 0, 0x4, 0, 0))))
        _enviar(*entradas)


def segundos_sin_usar():
    """Cuánto hace que el usuario no toca el mouse ni el teclado."""
    ultima = _Ultima(ctypes.sizeof(_Ultima))
    user32.GetLastInputInfo(ctypes.byref(ultima))
    if abs(ultima.hora - _ultima_propia) < 60:  # eso último fuimos nosotros
        return 60.0
    return ((kernel32.GetTickCount() - ultima.hora) & 0xFFFFFFFF) / 1000


def esperar_al_usuario(comprobar, segundos=8):
    """No se pelea por el mouse: espera a que el usuario suelte por un momento."""
    limite = time.monotonic() + segundos
    while segundos_sin_usar() < 0.7:
        comprobar()
        if time.monotonic() > limite:
            raise UsuarioOcupado("estás usando el mouse o el teclado, así que no intervine")
        time.sleep(0.1)


def _asegurar(hwnd):
    if not ventanas.esta_activa(hwnd):
        raise RuntimeError("la ventana correcta dejó de estar adelante, así que paré")


def interpretar(combinacion):
    """«ctrl+s» → [0x11, 0x53]."""
    partes = [p.strip().lower() for p in combinacion.replace(" + ", "+").split("+") if p.strip()]
    if not partes:
        raise ValueError("falta la tecla")
    codigos = []
    for p in partes[:-1]:
        if p not in _MODIFICADORES:
            raise ValueError(f"no conozco la tecla {p}")
        codigos.append(_MODIFICADORES[p])
    ultima = partes[-1]
    if ultima in _TECLAS or ultima in _MODIFICADORES:
        codigos.append(_TECLAS.get(ultima) or _MODIFICADORES[ultima])
    elif len(ultima) == 1:
        codigo = user32.VkKeyScanW(ultima)
        if codigo == -1:
            raise ValueError(f"no conozco la tecla {ultima}")
        codigos.append(codigo & 0xFF)
    else:
        raise ValueError(f"no conozco la tecla {ultima}")
    if any(set(prohibida) <= set(codigos) for prohibida in _PROHIBIDAS):
        raise ValueError(f"no uso {combinacion} por seguridad")
    return codigos


def teclas(hwnd, combinacion):
    codigos = interpretar(combinacion)
    with _candado:
        _asegurar(hwnd)
        _enviar(*[_tecla(c) for c in codigos])
        time.sleep(0.03)
        _enviar(*[_tecla(c, soltar=True) for c in reversed(codigos)])


def escribir(hwnd, texto, comprobar=lambda: None):
    """Escribe de a pocos caracteres, y comprueba la ventana y la cancelación en cada tanda."""
    unidades = texto.replace("\r\n", "\n").replace("\n", "\r").encode("utf-16-le")
    codigos = [int.from_bytes(unidades[i:i + 2], "little") for i in range(0, len(unidades), 2)]
    for i in range(0, len(codigos), 12):
        comprobar()
        with _candado:
            _asegurar(hwnd)
            tanda = []
            for c in codigos[i:i + 12]:
                if c == 13:
                    tanda += [_tecla(0x0D), _tecla(0x0D, soltar=True)]
                else:
                    tanda += [_letra(c), _letra(c, soltar=True)]
            _enviar(*tanda)
        time.sleep(0.015)


def _es_suyo(hwnd, x, y):
    debajo = user32.WindowFromPoint(w.POINT(x, y))
    return debajo and (user32.GetAncestor(debajo, 3) == user32.GetAncestor(hwnd, 3)
                       or user32.GetAncestor(debajo, 2) in ventanas.emergentes(hwnd))


def _llevar(hwnd, x, y):
    """El mouse a un punto de la pantalla, solo si ese punto pertenece a la ventana indicada."""
    _asegurar(hwnd)
    apartar()
    limite = time.monotonic() + 0.6  # recién traída al frente, la que estaba encima tarda un instante en irse
    while not _es_suyo(hwnd, x, y):
        if time.monotonic() > limite:
            raise RuntimeError("en ese punto hay otra ventana, así que no hice clic")
        time.sleep(0.03)
    izq, arr = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    ancho, alto = user32.GetSystemMetrics(78), user32.GetSystemMetrics(79)
    nx, ny = round((x - izq) * 65535 / (ancho - 1)), round((y - arr) * 65535 / (alto - 1))
    _enviar(_Entrada(0, _Union(mouse=_Mouse(nx, ny, 0, 0xC001, 0, 0))))
    time.sleep(0.05)


def apuntar(hwnd, x, y):
    """Deja el mouse ahí, sin hacer clic. Devuelve si quedó."""
    with _candado:
        _llevar(hwnd, x, y)
        p = w.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return max(abs(p.x - x), abs(p.y - y)) <= 2


def _boton(marca, dato=0):
    return _Entrada(0, _Union(mouse=_Mouse(0, 0, dato & 0xFFFFFFFF, marca, 0, 0)))


def arrastrar(hwnd, x1, y1, x2, y2, comprobar=lambda: None):
    """Aprieta en un punto, lleva el mouse de a poco hasta el otro y suelta. Los dos tienen que ser de esa ventana."""
    with _candado:
        _llevar(hwnd, x1, y1)
        _enviar(_boton(0x2))
        try:
            time.sleep(0.12)  # muchos programas esperan un instante para darse cuenta de que es un arrastre
            for n in range(1, 13):
                comprobar()
                _llevar(hwnd, round(x1 + (x2 - x1) * n / 12), round(y1 + (y2 - y1) * n / 12))
            time.sleep(0.12)
        finally:
            _enviar(_boton(0x4))


def rueda(hwnd, x, y, pasos, comprobar=lambda: None):
    """Gira la rueda sobre ese punto. pasos: para abajo si es positivo."""
    with _candado:
        _llevar(hwnd, x, y)
        for _ in range(abs(pasos)):
            comprobar()
            _asegurar(hwnd)
            _enviar(_boton(0x800, -120 if pasos > 0 else 120))
            time.sleep(0.04)


def clic(hwnd, x, y, doble=False, derecho=False):
    """Clic en un punto de la pantalla."""
    with _candado:
        _llevar(hwnd, x, y)
        abajo, arriba = (0x8, 0x10) if derecho else (0x2, 0x4)
        for _ in range(2 if doble else 1):
            _enviar(_Entrada(0, _Union(mouse=_Mouse(0, 0, 0, abajo, 0, 0))),
                    _Entrada(0, _Union(mouse=_Mouse(0, 0, 0, arriba, 0, 0))))
            time.sleep(0.05)
