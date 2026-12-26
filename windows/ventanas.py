"""Ventanas, programas abiertos y monitores, con las funciones propias de Windows."""

import ctypes
import difflib
import re
import time
from ctypes import byref, wintypes as w
from dataclasses import dataclass
from pathlib import Path

from memoria import normal

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
_version = ctypes.WinDLL("version")
ntdll = ctypes.WinDLL("ntdll")
advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

_CADA_VENTANA = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
_CADA_MONITOR = ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
for _f, _args, _res in [
    ("EnumWindows", [_CADA_VENTANA, w.LPARAM], w.BOOL),
    ("EnumChildWindows", [w.HWND, _CADA_VENTANA, w.LPARAM], w.BOOL),
    ("GetWindowTextW", [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int),
    ("GetClassNameW", [w.HWND, w.LPWSTR, ctypes.c_int], ctypes.c_int),
    ("GetWindowThreadProcessId", [w.HWND, ctypes.POINTER(w.DWORD)], w.DWORD),
    ("IsWindow", [w.HWND], w.BOOL), ("IsWindowVisible", [w.HWND], w.BOOL),
    ("IsIconic", [w.HWND], w.BOOL), ("IsZoomed", [w.HWND], w.BOOL),
    ("GetWindow", [w.HWND, w.UINT], w.HWND), ("GetAncestor", [w.HWND, w.UINT], w.HWND),
    ("GetWindowLongW", [w.HWND, ctypes.c_int], w.LONG),
    ("GetForegroundWindow", [], w.HWND), ("SetForegroundWindow", [w.HWND], w.BOOL),
    ("BringWindowToTop", [w.HWND], w.BOOL), ("ShowWindow", [w.HWND, ctypes.c_int], w.BOOL),
    ("GetWindowRect", [w.HWND, ctypes.POINTER(w.RECT)], w.BOOL),
    ("SetWindowPos", [w.HWND, w.HWND] + [ctypes.c_int] * 4 + [w.UINT], w.BOOL),
    ("MonitorFromWindow", [w.HWND, w.DWORD], w.HMONITOR),
    ("EnumDisplayMonitors", [w.HDC, w.LPRECT, _CADA_MONITOR, w.LPARAM], w.BOOL),
    ("GetMonitorInfoW", [w.HMONITOR, ctypes.c_void_p], w.BOOL),
    ("AttachThreadInput", [w.DWORD, w.DWORD, w.BOOL], w.BOOL),
    ("PostMessageW", [w.HWND, w.UINT, w.WPARAM, w.LPARAM], w.BOOL),
    ("GetWindowPlacement", [w.HWND, ctypes.c_void_p], w.BOOL),
    ("SetWindowPlacement", [w.HWND, ctypes.c_void_p], w.BOOL),
    ("SetProcessDpiAwarenessContext", [w.HANDLE], w.BOOL), ("WindowFromPoint", [w.POINT], w.HWND),
]:
    getattr(user32, _f).argtypes, getattr(user32, _f).restype = _args, _res
kernel32.OpenProcess.argtypes, kernel32.OpenProcess.restype = [w.DWORD, w.BOOL, w.DWORD], w.HANDLE
kernel32.CloseHandle.argtypes = [w.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
dwmapi.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
ntdll.NtQueryInformationProcess.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.ULONG, ctypes.POINTER(w.ULONG)]
advapi32.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
advapi32.GetTokenInformation.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]

# Sin esto, con el zoom de Windows distinto de 100 % las coordenadas saldrían corridas.
user32.SetProcessDpiAwarenessContext(w.HANDLE(-4))


class _Info(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("area", w.RECT), ("trabajo", w.RECT), ("marcas", w.DWORD),
                ("nombre", ctypes.c_wchar * 32)]


class Lugar(ctypes.Structure):
    """WINDOWPLACEMENT: dónde y cómo está una ventana. Sirve para devolverla a su sitio."""
    _fields_ = [("largo", w.UINT), ("marcas", w.UINT), ("mostrar", w.UINT), ("minimo", w.POINT),
                ("maximo", w.POINT), ("normal", w.RECT)]


@dataclass(frozen=True)
class Monitor:
    numero: int
    principal: bool
    area: tuple      # izquierda, arriba, derecha, abajo
    trabajo: tuple   # lo mismo, sin la barra de tareas

    def __str__(self):
        a = self.area
        return (f"monitor {self.numero}{' (principal)' * self.principal}: "
                f"{a[2] - a[0]}x{a[3] - a[1]}")


@dataclass(frozen=True)
class Ventana:
    id: int
    titulo: str
    programa: str
    exe: str
    pid: int
    estado: str      # normal, maximizada o minimizada
    monitor: int
    activa: bool

    def __str__(self):
        return f"«{self.titulo}» ({self.programa})"


def _tupla(r):
    return (r.left, r.top, r.right, r.bottom)


def monitores():
    lista = []

    def cada(manija, *_):
        info = _Info(largo=ctypes.sizeof(_Info))
        if user32.GetMonitorInfoW(manija, byref(info)):
            numero = int("".join(c for c in info.nombre if c.isdigit()) or len(lista) + 1)
            lista.append(Monitor(numero, bool(info.marcas & 1), _tupla(info.area), _tupla(info.trabajo)))
        return True
    user32.EnumDisplayMonitors(None, None, _CADA_MONITOR(cada), 0)
    return sorted(lista, key=lambda m: m.numero)


def monitor(numero=None):
    todos = monitores()
    if numero is None:
        return next(m for m in todos if m.principal)
    for m in todos:
        if m.numero == numero:
            return m
    raise ValueError(f"no hay monitor {numero}. Hay: {'; '.join(map(str, todos))}")


def monitor_de(hwnd):
    info = _Info(largo=ctypes.sizeof(_Info))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), byref(info))
    area = _tupla(info.area)
    return next((m for m in monitores() if m.area == area), monitor())


# ---------- Programas ----------

def ruta_de(pid):
    proceso = kernel32.OpenProcess(0x1000, False, pid)
    if not proceso:
        return ""
    try:
        texto, largo = ctypes.create_unicode_buffer(1024), w.DWORD(1024)
        return texto.value if kernel32.QueryFullProcessImageNameW(proceso, 0, texto, byref(largo)) else ""
    finally:
        kernel32.CloseHandle(proceso)


def orden_de(pid):
    """La línea de comandos con la que se abrió ese programa, o ''."""
    proceso = kernel32.OpenProcess(0x1000, False, pid)
    if not proceso:
        return ""
    try:
        largo = w.ULONG()
        ntdll.NtQueryInformationProcess(proceso, 60, None, 0, byref(largo))
        datos = ctypes.create_string_buffer(largo.value or 16)
        if ntdll.NtQueryInformationProcess(proceso, 60, datos, largo, byref(largo)):
            return ""
        return ctypes.wstring_at(ctypes.c_void_p.from_buffer(datos, 8).value, ctypes.c_ushort.from_buffer(datos).value // 2)
    finally:
        kernel32.CloseHandle(proceso)


def nivel_de(pid):
    """Con cuántos permisos corre: 8192 como cualquier programa, 12288 como administrador, 16384 si es del sistema. 0 si ya no está."""
    proceso, ficha, datos, largo = kernel32.OpenProcess(0x1000, False, pid), w.HANDLE(), ctypes.create_string_buffer(64), w.DWORD()
    if not proceso:
        return 16384 if ctypes.get_last_error() == 5 else 0  # ni siquiera deja mirarlo
    try:
        if not advapi32.OpenProcessToken(proceso, 8, byref(ficha)):
            return 16384 if ctypes.get_last_error() == 5 else 0
        try:
            hay = advapi32.GetTokenInformation(ficha, 25, datos, len(datos), byref(largo))
            return int.from_bytes(datos.raw[largo.value - 4:largo.value], "little") if hay else 0
        finally:
            kernel32.CloseHandle(ficha)
    finally:
        kernel32.CloseHandle(proceso)


def con_mas_permisos(hwnd):
    """Si ese programa corre como administrador y ORION no: Windows no deja moverlo, cerrarlo, usarlo ni sacarlo de adelante."""
    return nivel_de(_pid(hwnd)) > nivel_de(kernel32.GetCurrentProcessId())


def manda_adelante():
    """El nombre del programa de adelante, si nadie le puede sacar el lugar porque corre como administrador. '' si no es así."""
    adelante = user32.GetForegroundWindow()
    return nombre_de(ruta_de(_pid(adelante))) if adelante and con_mas_permisos(adelante) else ""


_TIENDAS = re.compile(r"\\(steamapps\\common|epic games\\(?!launcher)|riot games\\(?!riot client)|roblox|xboxgames|gog galaxy\\games|"
                      r"ea games|ubisoft game launcher\\games)\\", re.IGNORECASE)


def es_juego(v):
    """Si esa ventana es de un juego: los que marcó el usuario, o lo que está instalado donde van los juegos."""
    return v.exe in juegos or bool(_TIENDAS.search(ruta_de(v.pid)))


# Se juegan contra otras personas, o vigilan lo que corre en la PC: ahí un programa que mueve el mouse cuenta como trampa.
_COMPITEN = set("""hd-player.exe bluestacks.exe msiappplayer.exe dnplayer.exe ldplayer.exe nox.exe memu.exe memuheadless.exe androidemulatoren.exe aow_exe.exe
    valorant.exe valorant-win64-shipping.exe cs2.exe csgo.exe fortniteclient-win64-shipping.exe fortnitelauncher.exe leagueclient.exe leagueclientux.exe r5apex.exe
    r5apex_dx12.exe rainbowsix.exe rainbowsix_vulkan.exe rainbowsix_dx11.exe overwatch.exe dota2.exe rocketleague.exe tslgame.exe cod.exe codhq.exe modernwarfare.exe
    blackopscoldwar.exe robloxplayerbeta.exe gta5.exe gta5_enhanced.exe rdr2.exe fivem.exe destiny2.exe escapefromtarkov.exe rustclient.exe dayz_x64.exe arma3_x64.exe
    eldenring.exe fc24.exe fc25.exe fc26.exe nba2k25.exe nba2k26.exe efootball.exe brawlhalla.exe warframe.x64.exe genshinimpact.exe starrail.exe zenlesszonezero.exe
    wow.exe wowclassic.exe deadbydaylight-win64-shipping.exe marvel-win64-shipping.exe theFinals.exe discovery.exe""".lower().split()) | {"league of legends.exe"}
_ANTITRAMPAS = ("EasyAntiCheat", "EasyAntiCheat_EOS", "BattlEye", "start_protected_game.exe", "EAAntiCheat.Installer.exe")


def compite(v):
    """Si ese juego es contra otras personas o tiene antitrampas."""
    ruta = ruta_de(v.pid)
    if v.exe in _COMPITEN or re.search(r"\\(riot games|roblox)\\", ruta, re.IGNORECASE):
        return True
    return bool(ruta) and any((c / x).exists() for c in list(Path(ruta).parents)[:4] if len(c.parts) > 2 for x in _ANTITRAMPAS)


_nombres = {}
propias = set()  # la ventana de ORION: «activa» es la que el usuario estaba usando antes
elegir = lambda iguales: iguales[0]  # entre varias que coinciden igual, la más reciente. Lo mejora herramientas/programas.py
juegos = set()   # los .exe de los juegos del usuario, que completa el modo gaming: así sabe cuál es «el juego»


def nombre_de(ruta):
    """El nombre del programa como lo dice su propio archivo: «Google Chrome» y no chrome.exe."""
    if ruta not in _nombres:
        nombre = ""
        largo = _version.GetFileVersionInfoSizeW(ruta, None) if ruta else 0
        if largo:
            datos = ctypes.create_string_buffer(largo)
            valor, n = ctypes.c_void_p(), w.UINT()
            if (_version.GetFileVersionInfoW(ruta, 0, largo, datos)
                    and _version.VerQueryValueW(datos, "\\VarFileInfo\\Translation", byref(valor), byref(n))
                    and n.value >= 4):
                idioma, codigo = (ctypes.c_ushort * 2).from_address(valor.value)
                clave = f"\\StringFileInfo\\{idioma:04x}{codigo:04x}\\FileDescription"
                if _version.VerQueryValueW(datos, clave, byref(valor), byref(n)) and n.value > 1:
                    nombre = ctypes.wstring_at(valor.value).strip()
        _nombres[ruta] = nombre or Path(ruta).stem or "programa"
    return _nombres[ruta]


def version_de(ruta):
    """La versión que declara el propio archivo, por ejemplo «30.1.2.0», o ''."""
    largo = _version.GetFileVersionInfoSizeW(ruta, None) if ruta else 0
    if not largo:
        return ""
    datos, valor, n = ctypes.create_string_buffer(largo), ctypes.c_void_p(), w.UINT()
    if not (_version.GetFileVersionInfoW(ruta, 0, largo, datos)
            and _version.VerQueryValueW(datos, "\\", byref(valor), byref(n)) and n.value >= 16):
        return ""
    numeros = (w.DWORD * 4).from_address(valor.value)
    return ".".join(str(x) for x in (numeros[2] >> 16, numeros[2] & 0xFFFF, numeros[3] >> 16, numeros[3] & 0xFFFF))


def _clase(hwnd):
    texto = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, texto, 256)
    return texto.value


def _pid(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, byref(pid))
    return pid.value


def _pid_real(hwnd):
    """Las apps de la Tienda viven dentro de un marco ajeno: el proceso propio es el de adentro."""
    propio = _pid(hwnd)
    if _clase(hwnd) == "ApplicationFrameWindow":
        hallado = []

        def cada(hijo, _):
            if _pid(hijo) != propio:
                hallado.append(_pid(hijo))
                return False
            return True
        user32.EnumChildWindows(hwnd, _CADA_VENTANA(cada), 0)
        return hallado[0] if hallado else propio
    return propio


def emergentes(hwnd):
    """Los menús y las listas que ese programa tiene abiertos ahora: para Windows son ventanas aparte."""
    pid, lista = _pid(hwnd), []

    def cada(h, _):
        if h != hwnd and _pid(h) == pid and user32.IsWindowVisible(h) and not _es_de_usuario(h):
            estilo, r = user32.GetWindowLongW(h, -16), w.RECT()
            user32.GetWindowRect(h, byref(r))
            # Sin barra de título y con un tamaño de verdad. Los globos de ayuda no cuentan.
            if estilo & 0xC00000 != 0xC00000 and r.right - r.left > 20 and r.bottom - r.top > 10 and "tooltip" not in _clase(h).lower():
                lista.append(h)
        return True
    user32.EnumWindows(_CADA_VENTANA(cada), 0)
    return lista


_ZONAS = {8: "minimizar", 9: "maximizar", 20: "cerrar", **dict.fromkeys((2, 3, 4, 5, 6, 7, *range(10, 19)), "borde")}


def zona(hwnd, x, y):
    """Si ese punto es un botón de la barra de título, o un borde. '' si es lo de adentro."""
    r = ctypes.c_size_t()
    if not user32.SendMessageTimeoutW(hwnd, 0x84, 0, (y & 0xFFFF) << 16 | x & 0xFFFF, 2, 200, byref(r)):
        return ""
    dice, botones, total = _ZONAS.get(r.value, ""), w.RECT(), w.RECT()
    if dice and not dwmapi.DwmGetWindowAttribute(hwnd, 5, byref(botones), ctypes.sizeof(botones)) and botones.right > botones.left:
        # Eso se corre unos píxeles de lo dibujado: vale el lugar donde están los botones.
        user32.GetWindowRect(hwnd, byref(total))
        cuales = ("minimizar", "maximizar", "cerrar") if user32.GetWindowLongW(hwnd, -16) & 0x30000 else ("cerrar",)
        n = (x - total.left - botones.left) * len(cuales) // (botones.right - botones.left)
        if 0 <= n < len(cuales) and y - total.top < botones.bottom:
            return cuales[n]
    return dice


_CAPA = 0x80000 | 0x20 | 0x200000  # transparentes o que dejan pasar el clic: las de NVIDIA, Discord o un juego cubren todo y no tapan nada


def _maciza(hwnd):
    if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or user32.GetWindowLongW(hwnd, -20) & _CAPA:
        return False
    oculta = w.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, 14, byref(oculta), 4)
    return not oculta.value


def _se_ve(caja, encima):
    """Si queda a la vista algún punto de esa caja, con esas otras encima."""
    x1, y1, x2, y2 = caja
    puntos = [(x1 + (x2 - x1) * i // 8, y1 + (y2 - y1) * j // 6) for i in range(1, 8) for j in range(1, 6)]
    return any(not any(a <= x < c and b <= y < d for a, b, c, d in encima) for x, y in puntos)


def tapada(hwnd):
    """Si no se ve nada de esa ventana, porque está minimizada o hay otras encima. Ante la duda, se ve."""
    if user32.IsIconic(hwnd):
        return True
    encima, llego = [], []

    def cada(otra, _):
        if otra == hwnd:
            llego.append(True)
            return False
        if _maciza(otra):
            encima.append(marco(otra))
        return True
    user32.EnumWindows(_CADA_VENTANA(cada), 0)
    return bool(llego) and not _se_ve(marco(hwnd), encima)


def titulo_de(hwnd):
    texto = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, texto, 512)
    return texto.value.strip()


def _es_de_usuario(hwnd):
    """Descarta ventanas invisibles, auxiliares y las que Windows tiene ocultas."""
    if not user32.IsWindowVisible(hwnd) or not titulo_de(hwnd):
        return False
    estilo = user32.GetWindowLongW(hwnd, -20)
    if estilo & 0x80 or (user32.GetWindow(hwnd, 4) and not estilo & 0x40000):
        return False
    oculta = w.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, 14, byref(oculta), 4)
    return not oculta.value and _clase(hwnd) not in ("Progman", "WorkerW", "Shell_TrayWnd")


def ventana(hwnd):
    pid = _pid_real(hwnd)
    exe = ruta_de(pid)
    estado = ("minimizada" if user32.IsIconic(hwnd) else
              "maximizada" if user32.IsZoomed(hwnd) else "normal")
    return Ventana(hwnd, titulo_de(hwnd), nombre_de(exe), Path(exe).name.lower(), pid, estado,
                   monitor_de(hwnd).numero, user32.GetForegroundWindow() == hwnd)


def ventanas():
    """Las ventanas abiertas, de la más reciente a la más vieja."""
    ids = []

    def cada(hwnd, _):
        if _es_de_usuario(hwnd):
            ids.append(hwnd)
        return True
    user32.EnumWindows(_CADA_VENTANA(cada), 0)
    return [ventana(h) for h in ids]


def activa():
    hwnd = user32.GetForegroundWindow()
    raiz = user32.GetAncestor(hwnd, 3) if hwnd else None
    return ventana(raiz) if raiz and _es_de_usuario(raiz) else None


_DE_MAS = set("el la los las de navegador browser web app aplicacion programa ventana microsoft google mozilla desktop premium".split())


def es_de(nombre, programa, exe):
    """Si ese nombre es el de ese programa, dicho más largo: «Brave Browser», «el navegador Brave»."""
    dichas = set(normal(nombre).split())
    return any(suyas and suyas <= dichas and dichas - suyas <= _DE_MAS for suyas in (set(normal(programa).split()) - _DE_MAS, set(normal(exe).removesuffix(".exe").split())))


EXACTA = "Programa exacto · "


def buscar(nombre):
    """La ventana que mejor coincide con ese programa o título."""
    buscado = normal(nombre)
    abiertas = ventanas()
    if nombre.startswith(EXACTA):
        programa = nombre[len(EXACTA):]
        candidatas = [v for v in abiertas if v.id not in propias and v.programa == programa]
        if len(candidatas) != 1:
            raise ValueError(f"hay varias ventanas de {programa}, deja una sola" if candidatas else f"abre primero {programa}")
        return candidatas[0]
    if buscado in ("", "activa", "actual", "la activa", "esta", "ventana activa", "ventana actual"):
        for v in abiertas:  # vienen ordenadas: la primera es la que está más adelante
            if v.id not in propias and v.estado != "minimizada":
                return v
        raise ValueError("no hay ninguna ventana activa")
    if buscado.isdigit() and any(v.id == int(buscado) for v in abiertas):
        return next(v for v in abiertas if v.id == int(buscado))
    if buscado in ("juego", "el juego", "mi juego", "este juego"):
        jugando = [v for v in abiertas if v.exe in juegos]
        if jugando:
            return jugando[0]

    def puntos(v):
        programa, titulo, exe = normal(v.programa), normal(v.titulo), v.exe.removesuffix(".exe")
        if buscado in (programa, titulo, exe):
            return 4
        if buscado in programa or buscado in exe or buscado in titulo:
            return 3
        palabras = buscado.split()
        if es_de(buscado, programa, exe):
            return 3
        if all(p in f"{programa} {titulo} {exe}" for p in palabras):
            return 2
        cerca = max(difflib.SequenceMatcher(None, buscado, x).ratio() for x in (programa, exe))
        return 1 if cerca > 0.75 else 0
    notas = [puntos(v) for v in abiertas]
    mejores = [v for v, n in zip(abiertas, notas) if n and n == max(notas)]
    if not mejores:
        lista = ", ".join(sorted({v.programa for v in abiertas})) or "ninguna"
        raise ValueError(f"no hay una ventana abierta de «{nombre}». Abiertas: {lista}. Si ninguna es esa, díselo al "
                         "usuario: no uses otra en su lugar")
    return elegir(mejores)


# ---------- Acciones, cada una comprobada ----------

def _hasta(condicion, segundos=1.5):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if condicion():
            return True
        time.sleep(0.03)
    return bool(condicion())


def esta_activa(hwnd):
    """También vale si adelante hay un cuadro de diálogo de esa misma ventana."""
    frente = user32.GetForegroundWindow()
    return bool(frente) and (frente == hwnd or user32.GetAncestor(frente, 3) == hwnd)


def activar(hwnd):
    """Trae la ventana al frente. Devuelve si quedó realmente al frente."""
    if not user32.IsWindow(hwnd):
        raise ValueError("esa ventana ya se cerró")
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if esta_activa(hwnd):
        return True
    user32.SetForegroundWindow(hwnd)
    if _hasta(lambda: esta_activa(hwnd), 0.3):
        return True
    # Windows no deja que un programa de fondo se ponga adelante solo: se une al que está al frente.
    frente = user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None)
    propio = kernel32.GetCurrentThreadId()
    unidos = frente and frente != propio and user32.AttachThreadInput(propio, frente, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if unidos:
            user32.AttachThreadInput(propio, frente, False)
    if _hasta(lambda: esta_activa(hwnd), 0.4):
        return True
    user32.keybd_event(0x12, 0, 0, 0)  # con Alt apretado, Windows sí acepta el cambio
    user32.SetForegroundWindow(hwnd)
    user32.keybd_event(0x12, 0, 2, 0)
    return _hasta(lambda: esta_activa(hwnd), 0.6)


def al_frente(hwnd, cual="esa ventana"):
    """Trae la ventana al frente o, si no se puede, explica por qué."""
    if not activar(hwnd):
        manda = manda_adelante()
        raise RuntimeError(f"no pude traer {cual} al frente" + (
            f": adelante está {manda}, que corre como administrador, y Windows no deja que otro programa le saque el lugar. Haz clic en otra "
            "ventana y pídemelo de nuevo" if manda else ""))


def lugar_de(hwnd):
    lugar = Lugar(largo=ctypes.sizeof(Lugar))
    if not user32.GetWindowPlacement(hwnd, byref(lugar)):
        raise ValueError("esa ventana ya se cerró")
    return [lugar.mostrar, *_tupla(lugar.normal)]


def volver_a(hwnd, lugar):
    """Deja la ventana como estaba antes de moverla."""
    if not user32.IsWindow(hwnd):
        raise ValueError("esa ventana ya se cerró")
    mostrar, *rect = lugar
    datos = Lugar(largo=ctypes.sizeof(Lugar), mostrar=mostrar, normal=w.RECT(*rect))
    return bool(user32.SetWindowPlacement(hwnd, byref(datos)))


# Qué parte del monitor ocupa cada disposición: izquierda, arriba, derecha, abajo.
_PARTES = {
    "izquierda": (0, 0, .5, 1), "derecha": (.5, 0, 1, 1), "arriba": (0, 0, 1, .5), "abajo": (0, .5, 1, 1),
    "arriba izquierda": (0, 0, .5, .5), "arriba derecha": (.5, 0, 1, .5),
    "abajo izquierda": (0, .5, .5, 1), "abajo derecha": (.5, .5, 1, 1), "centro": (.15, .1, .85, .9)}
ACCIONES = ["activar", "minimizar", "maximizar", "restaurar", *_PARTES, "mover"]


def marco(hwnd):
    """El borde visible de la ventana, sin la sombra que Windows cuenta como parte de ella."""
    r = w.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, byref(r), ctypes.sizeof(r)):
        user32.GetWindowRect(hwnd, byref(r))
    return _tupla(r)


def _poner(hwnd, destino):
    total, visible = w.RECT(), marco(hwnd)
    user32.GetWindowRect(hwnd, byref(total))
    sombra = [visible[0] - total.left, visible[1] - total.top,
              total.right - visible[2], total.bottom - visible[3]]
    x, y = destino[0] - sombra[0], destino[1] - sombra[1]
    ancho = destino[2] - destino[0] + sombra[0] + sombra[2]
    alto = destino[3] - destino[1] + sombra[1] + sombra[3]
    user32.SetWindowPos(hwnd, None, x, y, ancho, alto, 0x14)


def _parte(t, cual):
    p, ancho, alto = _PARTES[cual], t[2] - t[0], t[3] - t[1]
    return t[0] + round(ancho * p[0]), t[1] + round(alto * p[1]), t[0] + round(ancho * p[2]), t[1] + round(alto * p[3])


def parte_de(hwnd, lugar):
    """Qué mitad o esquina de su monitor ocupa, o ''."""
    t = monitor_de(hwnd).trabajo
    return next((cual for cual in _PARTES if _cerca(lugar, _parte(t, cual))), "")


def acomodar(hwnd, accion, numero_monitor=None):
    """Mueve o cambia de tamaño. Devuelve si la ventana quedó como se pidió."""
    if con_mas_permisos(hwnd):
        raise RuntimeError("ese programa corre como administrador, y Windows no deja que otro lo mueva ni le cambie el tamaño: esa parte te toca a ti")
    destino = monitor(numero_monitor) if numero_monitor else monitor_de(hwnd)
    if accion == "activar" and not numero_monitor:
        return activar(hwnd)
    if accion == "minimizar":
        user32.ShowWindow(hwnd, 6)
        return _hasta(lambda: user32.IsIconic(hwnd))
    cambia_monitor = destino.numero != monitor_de(hwnd).numero
    if accion == "maximizar" and not cambia_monitor:
        user32.ShowWindow(hwnd, 3)
        return _hasta(lambda: user32.IsZoomed(hwnd))
    estaba_grande = bool(user32.IsZoomed(hwnd))
    if user32.IsIconic(hwnd) or estaba_grande:
        user32.ShowWindow(hwnd, 9)
        _hasta(lambda: not user32.IsIconic(hwnd) and not user32.IsZoomed(hwnd))
    if accion == "restaurar" and not cambia_monitor:
        return not user32.IsIconic(hwnd) and not user32.IsZoomed(hwnd)

    t = destino.trabajo
    ancho, alto = t[2] - t[0], t[3] - t[1]
    if accion in _PARTES:
        lugar = _parte(t, accion)
    else:  # cambiar de monitor conservando el tamaño, si entra
        m = marco(hwnd)
        largo, altura = min(m[2] - m[0], ancho), min(m[3] - m[1], alto)
        x, y = t[0] + (ancho - largo) // 2, t[1] + (alto - altura) // 2
        lugar = (x, y, x + largo, y + altura)
    # Dos veces: al pasar a un monitor con otro zoom, Windows cambia el tamaño por su cuenta.
    _poner(hwnd, lugar)
    if not _hasta(lambda: _cerca(marco(hwnd), lugar), 0.4):
        _poner(hwnd, lugar)
    quedo = _hasta(lambda: _cerca(marco(hwnd), lugar), 0.6)
    if accion == "maximizar" or (accion == "mover" and estaba_grande):
        user32.ShowWindow(hwnd, 3)
        return _hasta(lambda: user32.IsZoomed(hwnd)) and monitor_de(hwnd).numero == destino.numero
    if accion in ("mover", "restaurar", "activar"):
        quedo = monitor_de(hwnd).numero == destino.numero
        if accion == "activar":
            quedo = activar(hwnd) and quedo
    return quedo


def _cerca(a, b, margen=16):
    return all(abs(x - y) <= margen for x, y in zip(a, b))


def cerrar(hwnd, segundos=4):
    """Le pide a la ventana que se cierre, como la X. Devuelve si se cerró."""
    if not user32.PostMessageW(hwnd, 0x10, 0, 0) and user32.IsWindow(hwnd):
        return False  # corre como administrador: ni siquiera le llega
    return _hasta(lambda: not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd), segundos)
