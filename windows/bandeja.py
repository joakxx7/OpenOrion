"""El ícono junto al reloj y los atajos de teclado que funcionan desde cualquier programa."""

import ctypes
import queue
import threading
from ctypes import byref, wintypes as w

import idiomas
from windows import entrada
from windows.ventanas import kernel32, user32

_shell32 = ctypes.WinDLL("shell32")
_FUNCION = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, w.HWND, w.UINT, w.WPARAM, w.LPARAM)


class _Clase(ctypes.Structure):
    _fields_ = [("estilo", w.UINT), ("funcion", _FUNCION), ("extra", ctypes.c_int), ("extra2", ctypes.c_int),
                ("programa", w.HINSTANCE), ("icono", w.HICON), ("cursor", w.HANDLE), ("fondo", w.HBRUSH),
                ("menu", w.LPCWSTR), ("nombre", w.LPCWSTR)]


class _Icono(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("ventana", w.HWND), ("id", w.UINT), ("marcas", w.UINT), ("mensaje", w.UINT),
                ("icono", w.HICON), ("texto", ctypes.c_wchar * 128), ("estado", w.DWORD), ("mascara", w.DWORD),
                ("globo", ctypes.c_wchar * 256), ("version", w.UINT), ("titulo", ctypes.c_wchar * 64),
                ("tipo_globo", w.DWORD), ("guid", ctypes.c_ubyte * 16), ("icono_globo", w.HICON)]


for _f, _args, _res in [
    ("DefWindowProcW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM], ctypes.c_ssize_t),
    ("RegisterClassW", [ctypes.POINTER(_Clase)], w.ATOM),
    ("CreateWindowExW", [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4
     + [w.HWND, w.HMENU, w.HINSTANCE, ctypes.c_void_p], w.HWND),
    ("DestroyWindow", [w.HWND], w.BOOL), ("RegisterHotKey", [w.HWND, ctypes.c_int, w.UINT, w.UINT], w.BOOL),
    ("UnregisterHotKey", [w.HWND, ctypes.c_int], w.BOOL), ("CreatePopupMenu", [], w.HMENU),
    ("AppendMenuW", [w.HMENU, w.UINT, ctypes.c_size_t, w.LPCWSTR], w.BOOL), ("DestroyMenu", [w.HMENU], w.BOOL),
    ("TrackPopupMenu", [w.HMENU, w.UINT] + [ctypes.c_int] * 3 + [w.HWND, ctypes.c_void_p], w.BOOL),
    ("LoadImageW", [w.HINSTANCE, w.LPCWSTR, w.UINT, ctypes.c_int, ctypes.c_int, w.UINT], w.HANDLE),
    ("GetMessageW", [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT], ctypes.c_int),
    ("DispatchMessageW", [ctypes.POINTER(w.MSG)], ctypes.c_ssize_t),
    ("RegisterWindowMessageW", [w.LPCWSTR], w.UINT),
]:
    getattr(user32, _f).argtypes, getattr(user32, _f).restype = _args, _res
_shell32.Shell_NotifyIconW.argtypes = [w.DWORD, ctypes.POINTER(_Icono)]
kernel32.GetModuleHandleW.argtypes, kernel32.GetModuleHandleW.restype = [w.LPCWSTR], w.HMODULE

_AVISO, _TAREA = 0x8000 + 1, 0x8000 + 2


def como_atajo(texto):
    """(modificadores, tecla) para Windows. Un atajo global necesita Ctrl, Alt o Windows, y una tecla más."""
    codigos = entrada.interpretar(texto)
    marcas = {0x12: 1, 0x11: 2, 0x10: 4, 0x5B: 8}
    teclas = [c for c in codigos if c not in marcas]
    modo = sum(marcas[c] for c in set(codigos) if c in marcas)
    if len(teclas) != 1 or not modo & 11:
        raise ValueError(f"«{texto}» no sirve de atajo: tiene que llevar Ctrl o Alt y una tecla, por ejemplo ctrl+alt+j")
    return modo, teclas[0]


def _oscuros():
    """Los menús, del mismo tono que ORION. Windows lo permite pero no lo documenta: si algún día no está, quedan claros."""
    try:
        tema = ctypes.WinDLL("uxtheme")
        tema[135](2)
        tema[136]()
    except (OSError, AttributeError):
        pass


def mostrar_menu(ventana, opciones, lanzar):
    """Un menú donde está el mouse. opciones: (texto, función, si va marcado), o None para una línea divisoria."""
    _oscuros()
    menu, donde = user32.CreatePopupMenu(), w.POINT()
    for n, o in enumerate(opciones, 1):
        user32.AppendMenuW(menu, 0x800 if o is None else 8 * bool(o[2]), n, None if o is None else idiomas.t(o[0]))
    user32.GetCursorPos(byref(donde))
    user32.SetForegroundWindow(ventana)  # sin esto, el menú no se cierra al hacer clic afuera
    elegida = user32.TrackPopupMenu(menu, 0x180, donde.x, donde.y, 0, ventana, None)
    user32.DestroyMenu(menu)
    if elegida:
        lanzar(opciones[elegida - 1][1])


class Bandeja:
    """menu(): lista de (texto, función, si va marcado) o None para una línea divisoria. La primera es la del clic."""

    def __init__(self, icono, menu):
        self._archivo, self._menu = str(icono), menu
        self._tareas = queue.Queue()
        self._atajos = {}
        self._listo = threading.Event()
        self._ventana = None
        self._texto = "ORION"

    # ---------- Para los demás módulos ----------

    def empezar(self):
        threading.Thread(target=self._correr, daemon=True, name="bandeja").start()
        self._listo.wait(5)

    def terminar(self):
        self._en_su_hilo(lambda: user32.DestroyWindow(self._ventana))

    def poner_texto(self, texto):
        self._texto = texto[:127]
        self._en_su_hilo(lambda: self._icono(1, 4))

    def globo(self, titulo, texto):
        titulo, texto = idiomas.t(titulo), idiomas.t(texto)
        self._en_su_hilo(lambda: self._icono(1, 0x10, titulo, texto))

    def poner_atajo(self, numero, texto, funcion):
        """Registra el atajo, o lo cambia. Falla si otro programa ya lo usa. A la función le llega sigue(): si lo mantienen apretado."""
        modo, tecla = como_atajo(texto) if texto else (0, 0)
        respuesta = queue.Queue()

        def cambiar():
            user32.UnregisterHotKey(self._ventana, numero)
            bien = not texto or bool(user32.RegisterHotKey(self._ventana, numero, modo | 0x4000, tecla))
            if bien:
                self._atajos[numero] = lambda: funcion(lambda: bool(user32.GetAsyncKeyState(tecla) & 0x8000))
            respuesta.put(bien)
        self._en_su_hilo(cambiar)
        if not respuesta.get(timeout=5):
            raise ValueError(f"otro programa ya usa {texto}. Elige otro atajo en Ajustes")

    # ---------- Por dentro: Windows pide que todo pase en un mismo hilo ----------

    def _en_su_hilo(self, tarea):
        self._tareas.put(tarea)
        user32.PostMessageW(self._ventana, _TAREA, 0, 0)

    def _correr(self):
        self._funcion = _FUNCION(self._mensaje)  # si se suelta la referencia, Windows llama a la nada
        programa = kernel32.GetModuleHandleW(None)
        nombre = f"OrionBandeja{id(self):x}"
        clase = _Clase(funcion=self._funcion, programa=programa, nombre=nombre)
        user32.RegisterClassW(byref(clase))
        self._reaparecio = user32.RegisterWindowMessageW("TaskbarCreated")  # se reinició el Explorador
        self._ventana = user32.CreateWindowExW(0, nombre, "ORION bandeja", 0, 0, 0, 0, 0, None, None, programa, None)
        self._dibujo = user32.LoadImageW(None, self._archivo, 1, 0, 0, 0x50)
        self._icono(0, 7)
        self._listo.set()
        m = w.MSG()
        while user32.GetMessageW(byref(m), None, 0, 0) > 0:
            user32.DispatchMessageW(byref(m))

    def _icono(self, orden, marcas, titulo="", texto=""):
        _shell32.Shell_NotifyIconW(orden, byref(_Icono(
            largo=ctypes.sizeof(_Icono), ventana=self._ventana, id=1, marcas=marcas, mensaje=_AVISO, icono=self._dibujo,
            texto=self._texto, titulo=titulo[:63], globo=texto[:255], tipo_globo=4, icono_globo=self._dibujo)))

    def _mensaje(self, ventana, mensaje, wp, lp):
        if mensaje == _TAREA:
            while not self._tareas.empty():
                self._tareas.get()()
        elif mensaje == _AVISO and lp & 0xFFFF in (0x202, 0x405):   # clic, o clic en el globo
            self._lanzar(self._menu()[0][1])
        elif mensaje == _AVISO and lp & 0xFFFF == 0x205:
            mostrar_menu(self._ventana, self._menu(), self._lanzar)
        elif mensaje == 0x0312 and wp in self._atajos:
            self._lanzar(self._atajos[wp])
        elif mensaje == self._reaparecio:
            self._icono(0, 7)
        elif mensaje == 2:
            self._icono(2, 0)
            user32.PostQuitMessage(0)
        else:
            return user32.DefWindowProcW(ventana, mensaje, wp, lp)
        return 0

    @staticmethod
    def _lanzar(funcion):
        threading.Thread(target=funcion, daemon=True).start()