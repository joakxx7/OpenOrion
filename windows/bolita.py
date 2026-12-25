"""La bolita: el círculo de ORION en chico, siempre adelante, para cuando su ventana no está a la vista.

La dibuja la ventana (ventana/bolita.js) con el mismo círculo, y acá llega cada cuadro ya hecho. Esto pone esos
cuadros en la pantalla con su transparencia, sin robar el teclado, y atiende el mouse.
"""

import ctypes
import math
import queue
import threading
from ctypes import byref, wintypes as w

from windows import ventanas
from windows.bandeja import _FUNCION, _Clase, mostrar_menu
from windows.ventanas import kernel32, user32

_gdi = ctypes.WinDLL("gdi32")
_shcore = ctypes.WinDLL("shcore")


class _Mezcla(ctypes.Structure):
    _fields_ = [("op", ctypes.c_ubyte), ("marcas", ctypes.c_ubyte), ("opacidad", ctypes.c_ubyte), ("formato", ctypes.c_ubyte)]


class _Mapa(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("ancho", w.LONG), ("alto", w.LONG), ("planos", w.WORD), ("bits", w.WORD),
                ("compresion", w.DWORD), ("peso", w.DWORD), ("px", w.LONG), ("py", w.LONG), ("usados", w.DWORD),
                ("importantes", w.DWORD), ("colores", w.DWORD * 3)]


class _Seguir(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("marcas", w.DWORD), ("ventana", w.HWND), ("espera", w.DWORD)]


for _dll, _f, _args, _res in [
    (user32, "UpdateLayeredWindow", [w.HWND, w.HDC, ctypes.POINTER(w.POINT), ctypes.POINTER(w.SIZE), w.HDC,
                                     ctypes.POINTER(w.POINT), w.DWORD, ctypes.POINTER(_Mezcla), w.DWORD], w.BOOL),
    (user32, "SetWindowLongW", [w.HWND, ctypes.c_int, w.LONG], w.LONG), (user32, "SetCapture", [w.HWND], w.HWND),
    (user32, "ReleaseCapture", [], w.BOOL), (user32, "SetTimer", [w.HWND, ctypes.c_size_t, w.UINT, ctypes.c_void_p], ctypes.c_size_t),
    (user32, "KillTimer", [w.HWND, ctypes.c_size_t], w.BOOL), (user32, "LoadCursorW", [w.HINSTANCE, ctypes.c_void_p], w.HANDLE),
    (user32, "TrackMouseEvent", [ctypes.POINTER(_Seguir)], w.BOOL), (user32, "MonitorFromPoint", [w.POINT, w.DWORD], w.HMONITOR),
    (_gdi, "CreateCompatibleDC", [w.HDC], w.HDC), (_gdi, "SelectObject", [w.HDC, w.HGDIOBJ], w.HGDIOBJ),
    (_gdi, "DeleteObject", [w.HGDIOBJ], w.BOOL),
    (_gdi, "CreateDIBSection", [w.HDC, ctypes.POINTER(_Mapa), w.UINT, ctypes.POINTER(ctypes.c_void_p), w.HANDLE, w.DWORD], w.HBITMAP),
    (_shcore, "GetDpiForMonitor", [w.HMONITOR, ctypes.c_int, ctypes.POINTER(w.UINT), ctypes.POINTER(w.UINT)], ctypes.c_long),
]:
    getattr(_dll, _f).argtypes, getattr(_dll, _f).restype = _args, _res

MARGEN = 1.7    # cuánto más grande que la bolita es su cuadro, para que pueda rebotar. Igual en ventana/bolita.js
_MAXIMO = 900   # píxeles de lado de un cuadro
_TAREA, _CLIC, _VOLVER = 0x8000 + 3, 1, 2
_CORRIDA = 4    # píxeles desde los que mover el mouse apretado es arrastrar


def acercar(x, y, radio, monitores):
    """El centro más cercano en el que la bolita se ve entera, y el monitor en el que queda."""
    def dentro(m):
        a, b, c, d = m.trabajo
        return min(max(x, a + radio), max(c - radio, a + radio)), min(max(y, b + radio), max(d - radio, b + radio))
    m = min(monitores, key=lambda m: math.dist((x, y), dentro(m)))
    return *map(round, dentro(m)), m


def de_entrada(monitores, radio):
    """Abajo a la derecha de la pantalla principal."""
    a, b, c, d = next((m for m in monitores if m.principal), monitores[0]).trabajo
    return round(c - radio * 1.7), round(d - radio * 1.7)


def _escala(x, y):
    dpi = w.UINT(96)
    _shcore.GetDpiForMonitor(user32.MonitorFromPoint(w.POINT(round(x), round(y)), 2), 0, byref(dpi), byref(w.UINT()))
    return (dpi.value or 96) / 96


class _Capa:
    """Una ventana sin marco, que es solo la imagen que se le pone. Lo transparente deja pasar el clic."""

    def __init__(self, nombre, programa, marcas=0):
        self.dc, self.mapa, self.medida, self.puntos, self.visible = _gdi.CreateCompatibleDC(None), None, (0, 0), ctypes.c_void_p(), False
        # En capas, siempre adelante, sin botón en la barra de tareas, y sin quitarle el teclado a nadie.
        self.id = user32.CreateWindowExW(0x80000 | 0x8 | 0x80 | 0x08000000 | marcas, nombre, "ORION bolita", 0x80000000, 0, 0, 0, 0, None, None, programa, None)

    def pintar(self, ancho, alto, pixeles):
        if (ancho, alto) != self.medida:
            mapa = _gdi.CreateDIBSection(self.dc, byref(_Mapa(largo=40, ancho=ancho, alto=-alto, planos=1, bits=32)), 0, byref(self.puntos), None, 0)
            _gdi.SelectObject(self.dc, mapa)
            if self.mapa:
                _gdi.DeleteObject(self.mapa)
            self.mapa, self.medida = mapa, (ancho, alto)
        ctypes.memmove(self.puntos, pixeles, ancho * alto * 4)

    def poner(self, x, y):
        """Lo pintado, con esa esquina."""
        user32.UpdateLayeredWindow(self.id, None, byref(w.POINT(round(x), round(y))), byref(w.SIZE(*self.medida)), self.dc,
                                   byref(w.POINT(0, 0)), 0, byref(_Mezcla(0, 0, 255, 1)), 2)
        if not self.visible:
            self.visible = True
            user32.SetWindowPos(self.id, w.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x40)

    def ocultar(self):
        if self.visible:
            self.visible = False
            user32.ShowWindow(self.id, 0)


class Bolita:
    """clic(modo), doble() y rueda(pasos): lo que hace el mouse. menu(): como el del ícono. avisar(datos): lo que tiene que
    saber quien la dibuja. lugar: el centro donde la dejó el usuario, y movida(centro) para guardarlo."""

    def __init__(self, clic, doble, rueda, menu, avisar, movida, lugar=None):
        self._clic, self._doble, self._rueda, self._menu, self._avisar, self._movida = clic, doble, rueda, menu, avisar, movida
        self._lugar = tuple(lugar) if lugar else None
        self._tareas, self._listo = queue.Queue(), threading.Event()
        self._bola = self._globo = self._toma = self._dormida = None
        self._encima = self._primero = False
        self._modo, self._izquierda, self._zoom = "", True, 0

    # ---------- Para los demás módulos ----------

    def empezar(self):
        threading.Thread(target=self._correr, daemon=True, name="bolita").start()
        self._listo.wait(5)

    def terminar(self):
        self._en_su_hilo(lambda: user32.DestroyWindow(self._bola.id))

    @property
    def visible(self):
        return bool(self._bola and self._bola.visible)

    def cuadro(self, pixeles, que, ancho, alto, modo="", dormida=False):
        """Un dibujo listo para mostrar: azul, verde, rojo y opacidad de cada punto. Sin tamaño, se esconde.
        dormida: no lo muestra; lo guarda para cuando no haya quien la dibuje."""
        if que not in ("bola", "globo") or not all(type(n) is int and 0 <= n <= _MAXIMO for n in (ancho, alto)) or len(pixeles) != ancho * alto * 4:
            raise ValueError("ese dibujo no sirve")
        if dormida:
            self._dormida = ancho, alto, pixeles
            return {}
        self._en_su_hilo(lambda: self._mostrar(que, ancho, alto, pixeles, str(modo)[:20]))
        return self._alrededor()

    def _alrededor(self):
        """Dónde está el mouse, contando desde el centro y en radios de la bolita, y dónde está ella: para que reaccione."""
        if not self._lugar:
            return {}
        (x, y), (mx, my) = self._lugar, self._mouse()
        return {"mouse": [round((mx - x) / self._radio, 2), round((my - y) / self._radio, 2)], "lugar": [x, y]}

    def dormir(self):
        """Se cerró la ventana que la dibuja: queda quieta, y un clic la despierta."""
        if self._dormida:
            self._en_su_hilo(lambda: (self._globo.ocultar(), self._mostrar("bola", *self._dormida, "reposo")))

    def ocultar(self):
        self._en_su_hilo(lambda: (self._bola.ocultar(), self._globo.ocultar()))

    def a_su_esquina(self):
        def volver():
            self._lugar = None
            self._ubicar(True)
        self._en_su_hilo(volver)

    def apartar(self):
        """ORION va a usar el mouse: por un momento, el clic pasa a lo que haya debajo."""
        if self.visible:
            self._traspasar(True)
            self._en_su_hilo(lambda: user32.SetTimer(self._bola.id, _VOLVER, 1500, None))

    def contar(self):
        """Lo que necesita quien la dibuja, por si recién se abre."""
        x, y = self._lugar or de_entrada(ventanas.monitores(), 60)
        return {"escala": _escala(x, y), "izquierda": self._izquierda}

    # ---------- Por dentro: Windows pide que todo pase en un mismo hilo ----------

    def _en_su_hilo(self, tarea):
        if self._listo.is_set():
            self._tareas.put(tarea)
            user32.PostMessageW(self._bola.id, _TAREA, 0, 0)

    def _correr(self):
        self._funcion = _FUNCION(self._mensaje)  # si se suelta la referencia, Windows llama a la nada
        programa, nombre = kernel32.GetModuleHandleW(None), f"OrionBolita{id(self):x}"
        user32.RegisterClassW(byref(_Clase(funcion=self._funcion, programa=programa, nombre=nombre, cursor=user32.LoadCursorW(None, 32649))))
        self._bola, self._globo = _Capa(nombre, programa), _Capa(nombre, programa, 0x20)
        self._listo.set()
        m = w.MSG()
        while user32.GetMessageW(byref(m), None, 0, 0) > 0:
            user32.DispatchMessageW(byref(m))

    @staticmethod
    def _lanzar(funcion, *datos):
        threading.Thread(target=funcion, args=datos, daemon=True).start()

    def _traspasar(self, si):
        marcas = user32.GetWindowLongW(self._bola.id, -20)
        user32.SetWindowLongW(self._bola.id, -20, marcas | 0x20 if si else marcas & ~0x20)

    def _mostrar(self, que, ancho, alto, pixeles, modo):
        capa = self._bola if que == "bola" else self._globo
        if que == "bola":
            self._modo = modo
        if not ancho or not alto:
            return capa.ocultar()
        capa.pintar(ancho, alto, pixeles)
        if que == "bola":
            self._ubicar(not capa.visible, True)
        elif self._bola.visible:
            self._ubicar_globo()

    @property
    def _radio(self):
        return (self._bola.medida[0] or 177) / MARGEN / 2

    def _ubicar(self, ajustar=False, mostrar=False):
        """La pone en su lugar. ajustar: cuidando que se vea entera, por si cambiaron los monitores. mostrar: aunque esté escondida."""
        todos = ventanas.monitores() if ajustar or not self._lugar else None
        if todos:
            x, y = self._lugar or de_entrada(todos, self._radio)
            x, y, m = acercar(x, y, self._radio, todos)
            self._lugar = x, y
            self._contar(m)
        if self._bola.medida[0] and (mostrar or self._bola.visible):
            x, y = self._lugar
            self._bola.poner(x - self._bola.medida[0] / 2, y - self._bola.medida[1] / 2)
            if self._globo.visible:
                self._ubicar_globo()

    def _contar(self, m):
        """El globo va del lado en el que hay más lugar."""
        x, y = self._lugar
        izquierda, escala = x > (m.trabajo[0] + m.trabajo[2]) / 2, _escala(x, y)
        if (izquierda, escala) != (self._izquierda, self._zoom):
            self._izquierda, self._zoom = izquierda, escala
            self._lanzar(self._avisar, {"izquierda": izquierda, "escala": escala})

    def _ubicar_globo(self):
        x, y = self._lugar
        ancho, alto = self._globo.medida
        self._globo.poner(x - self._radio - ancho if self._izquierda else x + self._radio, y - alto / 2)

    def _mensaje(self, ventana, mensaje, wp, lp):
        if mensaje == _TAREA:
            while not self._tareas.empty():
                self._tareas.get()()
        elif mensaje == 0x21:                       # la tocaron: que no le quite el teclado a lo que esté usando
            return 3
        elif mensaje == 0x201:
            p = self._mouse()
            self._toma = p, self._lugar, False
            user32.SetCapture(ventana)
        elif mensaje == 0x200:
            self._mover(ventana)
        elif mensaje == 0x202 and self._toma:
            corrida, self._toma = self._toma[2], None
            user32.ReleaseCapture()
            if corrida:
                self._soltar()
            elif self._primero:                     # el segundo de un doble clic
                self._primero = False
                user32.KillTimer(ventana, _CLIC)
                self._lanzar(self._doble)
            else:
                self._primero = True
                user32.SetTimer(ventana, _CLIC, 280, None)
        elif mensaje == 0x215 and self._toma and self._toma[2]:   # algo le sacó el mouse en medio del arrastre
            self._toma = None
            self._soltar()
        elif mensaje == 0x113:
            user32.KillTimer(ventana, wp)
            if wp == _VOLVER:
                self._traspasar(False)
            elif self._primero:
                self._primero = False
                self._lanzar(self._clic, self._modo)
        elif mensaje == 0x205:
            mostrar_menu(ventana, self._menu(), self._lanzar)
        elif mensaje == 0x20A:
            self._lanzar(self._rueda, 1 if ctypes.c_short(wp >> 16 & 0xFFFF).value > 0 else -1)
        elif mensaje == 0x2A3:
            self._encima = False
            self._lanzar(self._avisar, {"encima": False})
        elif mensaje == 0x7E and ventana == self._bola.id and self._lugar:   # cambiaron los monitores o su resolución
            self._ubicar(True)
        elif mensaje == 2:
            if self._bola and ventana == self._bola.id:
                user32.PostQuitMessage(0)
        else:
            return user32.DefWindowProcW(ventana, mensaje, wp, lp)
        return 0

    @staticmethod
    def _mouse():
        p = w.POINT()
        user32.GetCursorPos(byref(p))
        return p.x, p.y

    def _mover(self, ventana):
        if not self._encima:
            self._encima = True
            user32.TrackMouseEvent(byref(_Seguir(ctypes.sizeof(_Seguir), 2, ventana, 0)))
            self._lanzar(self._avisar, {"encima": True})
        if not self._toma:
            return
        (x0, y0), (cx, cy), corrida = self._toma
        x, y = self._mouse()
        if not corrida and math.dist((x, y), (x0, y0)) > _CORRIDA:
            corrida = True
            self._lanzar(self._avisar, {"lleva": True})
        self._toma = (x0, y0), (cx, cy), corrida
        if corrida:
            self._lugar = cx + x - x0, cy + y - y0   # libre: puede pasar de un monitor a otro
            self._ubicar()

    def _soltar(self):
        self._ubicar(True)
        self._lanzar(self._avisar, {"lleva": False})
        self._lanzar(self._movida, self._lugar)
