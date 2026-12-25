"""Los ajustes de Windows que se tocan a cada rato, y lo que hay instalado. Se hacen como los hace su Configuración: nada de esto necesita un administrador."""

import ctypes
import os
import re
import struct
import subprocess
import sys
import time
import winreg
from collections.abc import Callable
from ctypes import byref, wintypes as w
from dataclasses import dataclass
from pathlib import Path

sys.coinit_flags = 0

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

from memoria import normal
from windows import energia, equipo, medios, papelera, salud, sonido, ventanas

_user, _kernel = ventanas.user32, ventanas.kernel32
_CU, _LM, _VERSION = winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion"
_user.SystemParametersInfoW.argtypes = [w.UINT, w.UINT, ctypes.c_void_p, w.UINT]
_user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPCWSTR, w.UINT, w.UINT, ctypes.c_void_p]


def _correr(*orden, espera=30):
    r = subprocess.run(orden, capture_output=True, encoding="oem", errors="replace", timeout=espera, creationflags=subprocess.CREATE_NO_WINDOW)
    if r.returncode:
        raise RuntimeError(" ".join((r.stdout + r.stderr).split())[-200:] or f"Windows contestó con el error {r.returncode}")
    return r.stdout


# ---------- Tema y fondo ----------

_TEMA = _VERSION + r"\Themes\Personalize"
_PARTES = "AppsUseLightTheme", "SystemUsesLightTheme"


def _tema(cual=""):
    return [int(salud._leer(_CU, _TEMA, p) != 0) for p in _PARTES]


def _poner_tema(valor, cual=""):
    with winreg.CreateKeyEx(_CU, _TEMA, 0, winreg.KEY_SET_VALUE) as k:
        for parte, v in zip(_PARTES, valor):
            winreg.SetValueEx(k, parte, 0, winreg.REG_DWORD, v)
    _user.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "ImmersiveColorSet", 2, 300, None)  # los programas abiertos se enteran


def _fondo(cual=""):
    ruta = ctypes.create_unicode_buffer(520)
    _user.SystemParametersInfoW(0x73, 520, ruta, 0)
    return ruta.value


def _poner_fondo(ruta, cual=""):
    if not _user.SystemParametersInfoW(0x14, 0, ctypes.create_unicode_buffer(str(ruta)), 3):
        raise RuntimeError("Windows no aceptó esa imagen de fondo")


# ---------- Monitores ----------

class _Fisico(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("manija", w.HANDLE), ("nombre", ctypes.c_wchar * 128)]


def _numeros(cual):
    """Los monitores que pidió: «2», «el principal», o todos si no dijo cuál."""
    todos, dicho = ventanas.monitores(), normal(str(cual))
    n = re.search(r"\d+", dicho)
    if n:
        return [ventanas.monitor(int(n[0]))]
    if "principal" in dicho or "primer" in dicho:
        return [ventanas.monitor()]
    if re.search(r"\b(otro|segund|secundari)", dicho):
        return [m for m in todos if not m.principal] or todos
    return todos


def _con_brillo(numero, usar):
    """usar(manija) con ese monitor. None si no deja cambiar el brillo desde la PC."""
    dxva, hallado = ctypes.WinDLL("dxva2"), []

    def cada(manija, *_):
        info = ventanas._Info(largo=ctypes.sizeof(ventanas._Info))
        if _user.GetMonitorInfoW(manija, byref(info)) and info.nombre.endswith(f"DISPLAY{numero}"):
            hallado.append(manija)
        return True
    _user.EnumDisplayMonitors(None, None, ventanas._CADA_MONITOR(cada), 0)
    cuantos = w.DWORD()
    if not hallado or not dxva.GetNumberOfPhysicalMonitorsFromHMONITOR(w.HMONITOR(hallado[0]), byref(cuantos)) or not cuantos.value:
        return None
    fisicos = (_Fisico * cuantos.value)()
    if not dxva.GetPhysicalMonitorsFromHMONITOR(w.HMONITOR(hallado[0]), cuantos, fisicos):
        return None
    try:
        return usar(dxva, w.HANDLE(fisicos[0].manija))
    finally:
        dxva.DestroyPhysicalMonitors(cuantos, fisicos)


def _brillo(cual=""):
    """{número de monitor: porcentaje}"""
    def leer(dxva, manija):
        minimo, actual, maximo = w.DWORD(), w.DWORD(), w.DWORD()
        if dxva.GetMonitorBrightness(manija, byref(minimo), byref(actual), byref(maximo)) and maximo.value > minimo.value:
            return round(100 * (actual.value - minimo.value) / (maximo.value - minimo.value))
    hay = {str(m.numero): v for m in _numeros(cual) if (v := _con_brillo(m.numero, leer)) is not None}
    if not hay:  # la pantalla de una notebook lo cambia Windows, no el monitor
        hay = {"notebook": f["CurrentBrightness"] for f in salud._wmi("SELECT CurrentBrightness FROM WmiMonitorBrightness", r"root\wmi")}
    if not hay:
        raise ValueError("ese monitor no deja cambiar el brillo desde la PC: se cambia con sus botones")
    return hay


def _poner_brillo(valor, cual=""):
    for donde, cuanto in valor.items():
        if donde == "notebook":
            medios.correr(f"(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{int(cuanto)})|Out-Null", Path.home())
            continue

        def poner(dxva, manija):
            minimo, actual, maximo = w.DWORD(), w.DWORD(), w.DWORD()
            dxva.GetMonitorBrightness(manija, byref(minimo), byref(actual), byref(maximo))
            return dxva.SetMonitorBrightness(manija, w.DWORD(minimo.value + round((maximo.value - minimo.value) * cuanto / 100)))
        _con_brillo(int(donde), poner)
    time.sleep(0.15)  # el monitor tarda en contestar el valor nuevo


def _modo(numero):
    m = salud._Modo(largo=ctypes.sizeof(salud._Modo))
    if not _user.EnumDisplaySettingsW(rf"\\.\DISPLAY{numero}", -1, byref(m)):
        raise ValueError(f"no puedo ver cómo está el monitor {numero}")
    return m


def _modos(numero):
    """{(ancho, alto): {frecuencias}} que admite ese monitor."""
    m, hay, n = salud._Modo(largo=ctypes.sizeof(salud._Modo)), {}, 0
    while _user.EnumDisplaySettingsW(rf"\\.\DISPLAY{numero}", n, byref(m)):
        n += 1
        if m.bits == 32 and m.ancho >= 800:
            hay.setdefault((m.ancho, m.alto), set()).add(m.hz)
    return hay


def _uno(cual):
    """El monitor que pidió, o el principal."""
    return (_numeros(cual) if str(cual).strip() else [ventanas.monitor()])[0].numero


def _cambiar_modo(numero, ancho, alto, hz):
    m = _modo(numero)
    m.ancho, m.alto, m.hz, m.campos = ancho, alto, hz, 0x80000 | 0x100000 | 0x400000
    for marcas in (2, 1):  # primero lo prueba sin cambiar nada
        fallo = _user.ChangeDisplaySettingsExW(rf"\\.\DISPLAY{numero}", byref(m), None, marcas, None)
        if fallo:
            raise RuntimeError("ese monitor no lo acepta" if fallo < 0 else "Windows necesita reiniciar para ese cambio, así que lo dejé como estaba")
    time.sleep(1)


def _resolucion(cual=""):
    m = _modo(_uno(cual))
    return [_uno(cual), m.ancho, m.alto, m.hz]


def _poner_resolucion(valor, cual=""):
    _cambiar_modo(*valor)


def _resoluciones(cual=""):
    numero = _uno(cual)
    ahora, hay = _modo(numero).hz, _modos(numero)
    return {f"{a}x{b}": [numero, a, b, ahora if ahora in hz else max(hz)] for (a, b), hz in sorted(hay.items(), reverse=True)}


def _frecuencias(cual=""):
    numero = _uno(cual)
    m = _modo(numero)
    return {f"{hz} Hz": [numero, m.ancho, m.alto, hz] for hz in sorted(_modos(numero).get((m.ancho, m.alto), {m.hz}), reverse=True) if hz >= 50}


_PROYECCION = {"solo la principal": 1, "duplicar": 2, "extender": 4, "solo la otra": 8}


def _proyeccion(cual=""):
    return "extender" if len(ventanas.monitores()) > 1 else "solo la principal"


def _proyectar(valor, cual=""):
    fallo = _user.SetDisplayConfig(0, None, 0, None, 0x80 | _PROYECCION[valor])
    if fallo:
        raise RuntimeError("Windows no pudo cambiar cómo se usan las pantallas. ¿Hay más de una conectada?")
    time.sleep(1.5)


def apagar_pantallas():
    _user.PostMessageW(0xFFFF, 0x112, 0xF170, 2)


# ---------- Por dónde suena y por dónde escucha ----------

class _Politica(IUnknown):
    """Lo mismo que usa el panel de sonido al tocar «Establecer como predeterminado»."""
    _iid_ = GUID("{F8679F50-850A-41CF-9C72-430F290290C8}")
    _methods_ = [*(COMMETHOD([], HRESULT, f"Otro{n}") for n in range(10)), COMMETHOD([], HRESULT, "SetDefaultEndpoint", (["in"], w.LPCWSTR), (["in"], w.DWORD))]


_FLUJO = {"Render": (0, "{0.0.0.00000000}."), "Capture": (1, "{0.0.1.00000000}.")}


def _aparatos(clase):
    """{nombre: id} de los que están enchufados y habilitados."""
    ruta, hay = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\{clase}", {}
    with winreg.OpenKey(_LM, ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            guid = winreg.EnumKey(k, i)
            if (salud._leer(_LM, rf"{ruta}\{guid}", "DeviceState", winreg.KEY_WOW64_64KEY) or 0) & 0xF != 1:
                continue
            que, de = (salud._leer(_LM, rf"{ruta}\{guid}\Properties", p, winreg.KEY_WOW64_64KEY) for p in
                       ("{a45c254e-df1c-4efd-8020-67d146a850e0},2", "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"))
            if isinstance(que, str):
                hay[f"{que} ({de})" if isinstance(de, str) else que] = _FLUJO[clase][1] + guid
    return hay


def _en_uso(clase):
    try:
        aparatos = comtypes.CoCreateInstance(GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), sonido._Aparatos, comtypes.CLSCTX_INPROC_SERVER)
        return aparatos.GetDefaultAudioEndpoint(_FLUJO[clase][0], 1).GetId().lower()
    except comtypes.COMError:
        raise ValueError("Windows no encuentra ninguno conectado") from None


def _usar_aparato(id, cual=""):
    politica = comtypes.CoCreateInstance(GUID("{870AF99C-171D-4F9E-AF0D-E63DF40C2BC9}"), _Politica, comtypes.CLSCTX_ALL)
    for uso in (0, 1):  # no el de las llamadas: ese suele estar elegido aparte
        politica.SetDefaultEndpoint(id, uso)


# ---------- Wi-Fi y Bluetooth ----------

_RADIO = medios.ESPERAR + r'''
$null = [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType = WindowsRuntime]
$null = Esperar ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus])
$todos = Esperar ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
$r = $todos | Where-Object { $_.Kind -eq $env:ORION_QUE } | Select-Object -First 1
if (-not $r) { "NO HAY"; exit 0 }
if ($env:ORION_A) { $null = Esperar ($r.SetStateAsync($env:ORION_A)) ([Windows.Devices.Radios.RadioAccessStatus]) }
"ESTADO " + $r.State
'''


def _radio(que, a=""):
    salida = medios.correr(_RADIO, Path.home(), QUE=que, A=a)
    estado = re.search(r"ESTADO (\w+)", salida)
    if not estado:
        raise ValueError(f"esta PC no tiene {'Wi-Fi' if que == 'WiFi' else 'Bluetooth'}" if "NO HAY" in salida else f"Windows no contestó: {' '.join(salida.split())[-160:]}")
    return estado[1] == "On"


# ---------- Energía ----------

def _planes(cual=""):
    return {n.strip(): g for g, n in re.findall(r"([0-9a-f]{8}-[0-9a-f-]{27})\s+\((.+?)\)", _correr("powercfg", "/list"))}


def _plan(cual=""):
    return re.search(r"[0-9a-f]{8}-[0-9a-f-]{27}", _correr("powercfg", "/getactivescheme"))[0]


_ESPERAS = {"monitor": ("SUB_VIDEO", "VIDEOIDLE"), "standby": ("SUB_SLEEP", "STANDBYIDLE")}


def _minutos(que):
    return int(re.findall(r"0x([0-9a-f]{8})", _correr("powercfg", "/query", "SCHEME_CURRENT", *_ESPERAS[que]))[-2], 16) // 60


def _poner_minutos(que, valor):
    for como in ("ac", *(["dc"] if energia.con_bateria() else [])):
        _correr("powercfg", "/change", f"{que}-timeout-{como}", str(valor))


# ---------- Lo que se abre solo ----------

def al_inicio(cual):
    """Ese programa de los que se abren con Windows."""
    hay, dicho = salud.al_inicio(), normal(cual)
    suyos = [x for x in hay if dicho and (dicho in normal(x["programa"]) or dicho in normal(x["nombre"]))]
    if not suyos:
        raise ValueError(f"{f'«{cual}» no está entre lo que se abre con Windows' if dicho else 'falta en cual qué programa'}. Hay: {', '.join(x['programa'] for x in hay)}")
    return suyos[0]


def marca_de_inicio(activo):
    """Lo que anota el Administrador de tareas al habilitar o deshabilitar uno."""
    ahora = 0 if activo else int((time.time() + 11644473600) * 10**7)
    return struct.pack("<IQ", 2 if activo else 3, ahora)


def ruta_de_inicio(x):
    return rf"{_VERSION}\Explorer\StartupApproved\{x['aprobado']}"


def _poner_inicio(activo, cual=""):
    x = al_inicio(cual)
    with winreg.CreateKeyEx(_CU, ruta_de_inicio(x), 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, x["nombre"], 0, winreg.REG_BINARY, marca_de_inicio(activo))


# ---------- Impresora y mouse ----------

def _impresoras(cual=""):
    return {f["Name"]: f["Name"] for f in salud._wmi("SELECT Name FROM Win32_Printer")}


def _impresora(cual=""):
    return next((f["Name"] for f in salud._wmi("SELECT Name FROM Win32_Printer WHERE Default=TRUE")), "")


def _poner_impresora(nombre, cual=""):
    if not ctypes.WinDLL("winspool.drv").SetDefaultPrinterW(w.LPCWSTR(nombre)):
        raise RuntimeError("Windows no la dejó como predeterminada")


def _mouse(cual=""):
    v = ctypes.c_int()
    _user.SystemParametersInfoW(0x70, 0, byref(v), 0)
    return v.value


# ---------- Todos juntos ----------

@dataclass(frozen=True)
class Ajuste:
    titulo: str
    leer: Callable
    dejar: Callable
    opciones: Callable | None = None  # {cómo se llama: valor}, si se elige de una lista
    medida: tuple = ()                # (mínimo, máximo, unidad), si es un número
    pagina: str = ""                  # la de la Configuración de Windows


_SI_NO = lambda cual="": {"encendido": True, "apagado": False}
AJUSTES = {
    "tema": Ajuste("el tema de Windows", _tema, _poner_tema, lambda cual="": {"claro": [1, 1], "oscuro": [0, 0]}, pagina="colors"),
    "fondo de pantalla": Ajuste("el fondo de pantalla", _fondo, _poner_fondo, pagina="personalization-background"),
    "brillo": Ajuste("el brillo", _brillo, _poner_brillo, medida=(0, 100, " %"), pagina="display"),
    "resolucion": Ajuste("la resolución", _resolucion, _poner_resolucion, _resoluciones, pagina="display"),
    "frecuencia del monitor": Ajuste("la frecuencia del monitor", _resolucion, _poner_resolucion, _frecuencias, pagina="display-advanced"),
    "pantallas": Ajuste("cómo se usan las pantallas", _proyeccion, _proyectar, lambda cual="": {x: x for x in _PROYECCION}, pagina="display"),
    "salida de sonido": Ajuste("por dónde suena la PC", lambda cual="": _en_uso("Render"), _usar_aparato, lambda cual="": _aparatos("Render"), pagina="sound"),
    "microfono": Ajuste("el micrófono que se usa", lambda cual="": _en_uso("Capture"), _usar_aparato, lambda cual="": _aparatos("Capture"), pagina="sound"),
    "wifi": Ajuste("el Wi-Fi", lambda cual="": _radio("WiFi"), lambda v, cual="": _radio("WiFi", "On" if v else "Off"), _SI_NO, pagina="network-wifi"),
    "bluetooth": Ajuste("el Bluetooth", lambda cual="": _radio("Bluetooth"), lambda v, cual="": _radio("Bluetooth", "On" if v else "Off"), _SI_NO, pagina="bluetooth"),
    "plan de energia": Ajuste("el plan de energía", _plan, lambda v, cual="": _correr("powercfg", "/setactive", v), _planes, pagina="powersleep"),
    "apagar pantalla": Ajuste("cuándo se apaga la pantalla", lambda cual="": _minutos("monitor"), lambda v, cual="": _poner_minutos("monitor", v), medida=(0, 600, " minutos"), pagina="powersleep"),
    "suspender": Ajuste("cuándo se suspende la PC", lambda cual="": _minutos("standby"), lambda v, cual="": _poner_minutos("standby", v), medida=(0, 600, " minutos"), pagina="powersleep"),
    "inicio": Ajuste("lo que se abre con Windows", lambda cual="": al_inicio(cual)["activo"], _poner_inicio, _SI_NO, pagina="startupapps"),
    "impresora": Ajuste("la impresora predeterminada", _impresora, _poner_impresora, _impresoras, pagina="printers"),
    "velocidad del mouse": Ajuste("la velocidad del mouse", _mouse, lambda v, cual="": _user.SystemParametersInfoW(0x71, 0, ctypes.c_void_p(v), 3), medida=(1, 20, " de 20"), pagina="mousetouchpad")}
_PRENDE, _APAGA = re.compile(r"\b(?:encend|enciend|prend|activ|habilit|on\b|si\b)"), re.compile(r"\b(?:apag|desactiv|deshabilit|sac|quit|off\b|no\b)")
_COMO_SE_DICE = {"1080p": "1920x1080", "full hd": "1920x1080", "fhd": "1920x1080", "720p": "1280x720", "1440p": "2560x1440", "2k": "2560x1440", "qhd": "2560x1440", "4k": "3840x2160"}
_MAXIMO, _MINIMO, _MAS, _MENOS = (re.compile(p) for p in (r"\b(?:maxim|tope|mas alt|todo\b)", r"\b(?:minim|mas baj)", r"\b(?:mas\b|sub|aument)", r"\b(?:menos\b|baj|dismin)"))


def _numero(que, dicho, cual):
    minimo, maximo, unidad = AJUSTES[que].medida
    n = re.search(r"\d+(?:[.,]\d+)?", dicho)
    if n:
        v = float(n[0].replace(",", ".")) * (60 if "minuto" in unidad and re.search(r"\d ?h(?:ora|s?\b)", dicho) else 1)
    elif _MAXIMO.search(dicho) or _MINIMO.search(dicho):
        v = maximo if _MAXIMO.search(dicho) else minimo
    elif "minuto" in unidad and re.search(r"\b(?:nunca|jamas|no\b)", dicho):
        v = 0
    elif _MAS.search(dicho) or _MENOS.search(dicho):
        ahora = AJUSTES[que].leer(cual)
        v = (max(ahora.values()) if isinstance(ahora, dict) else ahora) + (maximo - minimo) / 5 * (1 if _MAS.search(dicho) else -1)
        v = min(maximo, max(minimo, v))
    else:
        raise ValueError(f"dime un número del {minimo} al {maximo}")
    if not minimo <= v <= maximo:
        raise ValueError(f"va del {minimo} al {maximo}")
    return round(v)


def valor_de(que, dicho, cual=""):
    """Lo que hay que poner para «oscuro», «144», «los auriculares» o «10 minutos»."""
    a, t = AJUSTES[que], normal(dicho).strip()
    if a.medida:
        v = _numero(que, t, cual)
        return dict.fromkeys(a.leer(cual), v) if que == "brillo" else v
    if not a.opciones:
        return dicho.strip()
    hay = a.opciones(cual)
    if set(hay) == {"encendido", "apagado"} and (_APAGA.search(t) or _PRENDE.search(t)):
        return not _APAGA.search(t)
    if que in ("resolucion", "frecuencia del monitor") and _MAXIMO.search(t):
        return next(iter(hay.values()))
    t = re.sub(r"(\d) ?(?:x|por|×) ?(\d)", r"\1x\2", _COMO_SE_DICE.get(t, t))
    for sirve in (lambda n: n == t, lambda n: re.match(rf"{re.escape(t)}\b", n), lambda n: all(p in n for p in t.split())):
        suyos = [v for n, v in hay.items() if t and sirve(normal(n))]
        if len(suyos) == 1:
            return suyos[0]
    raise ValueError(f"no hay «{dicho}». Se puede elegir: {', '.join(list(hay)[:25]) or 'nada'}")


def en_palabras(que, valor, cual=""):
    a = AJUSTES[que]
    if que == "brillo":
        return ", ".join(f"{v} %{f' en el monitor {m}' * (len(valor) > 1)}" for m, v in valor.items())
    if que == "resolucion":
        return f"{valor[1]}x{valor[2]}"
    if que == "frecuencia del monitor":
        return f"{valor[3]} Hz"
    if a.medida:
        return "nunca" if not valor and "minuto" in a.medida[2] else f"{valor}{a.medida[2]}"
    return next((n for n, v in a.opciones(cual).items() if v == valor), "mezclado" if que == "tema" else str(valor)) if a.opciones else Path(str(valor)).name or "ninguno"


# ---------- Lo instalado ----------

_DESINSTALAR = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"


def instalados():
    """[{nombre, version, de, mb, cuando, clave, orden}] de lo que se puede desinstalar, como en «Aplicaciones y características»."""
    lista = {}
    for raiz, ruta in ((_LM, _DESINSTALAR[0]), (_LM, _DESINSTALAR[1]), (_CU, _DESINSTALAR[0])):
        try:
            with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                claves = [winreg.EnumKey(k, i) for i in range(winreg.QueryInfoKey(k)[0])]
        except OSError:
            continue
        for clave in claves:
            d = lambda v: salud._leer(raiz, rf"{ruta}\{clave}", v, winreg.KEY_WOW64_64KEY)
            nombre, orden = d("DisplayName"), d("UninstallString")
            if not nombre or not orden or d("SystemComponent") == 1 or d("ParentKeyName"):
                continue
            lista[normal(nombre)] = {"nombre": nombre.strip(), "version": d("DisplayVersion") or "", "de": d("Publisher") or "", "mb": round((d("EstimatedSize") or 0) / 1024),
                                     "cuando": d("InstallDate") or "", "clave": ("HKCU" if raiz == _CU else "HKLM") + "\\" + ruta + "\\" + clave, "orden": orden}
    return sorted(lista.values(), key=lambda x: normal(x["nombre"]))


def sigue_instalado(x):
    raiz, _, ruta = x["clave"].partition("\\")
    return salud._leer(_CU if raiz == "HKCU" else _LM, ruta, "UninstallString", winreg.KEY_WOW64_64KEY) is not None


# ---------- Procesos ----------

def terminar(pids, segundos=4):
    """Los cierra a la fuerza. Devuelve los que no se dejaron."""
    for pid in pids:
        manija = _kernel.OpenProcess(1, False, pid)
        if manija:
            ctypes.WINFUNCTYPE(w.BOOL, w.HANDLE, w.UINT)(("TerminateProcess", _kernel))(manija, 1)
            _kernel.CloseHandle(manija)
    limite = time.monotonic() + segundos
    while (quedan := set(pids) & set(equipo.procesos())) and time.monotonic() < limite:
        time.sleep(0.1)
    return quedan


# ---------- Liberar espacio ----------

def _temporales():
    """Lo que nadie toca hace un día en las carpetas de temporales."""
    ayer = time.time() - 86400
    for base in {Path(os.environ.get("TEMP", "")), Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Temp"}:
        if not base.is_absolute() or normal(base.name) not in ("temp", "tmp"):
            continue
        for carpeta, _, archivos in os.walk(base, topdown=False, onerror=lambda e: None):
            for a in archivos:
                p = Path(carpeta, a)
                try:
                    d = p.lstat()
                    if max(d.st_mtime, d.st_ctime) < ayer and not p.is_symlink():
                        yield p, d.st_size
                except OSError:
                    continue


def se_puede_liberar():
    """{"papelera": (cuántos, bytes), "temporales": (cuántos, bytes)}"""
    info = papelera._Tamano(largo=ctypes.sizeof(papelera._Tamano))
    papelera._shell.SHQueryRecycleBinW(None, byref(info))
    tamanos = [n for _, n in _temporales()]
    return {"papelera": (info.cantidad, info.bytes), "temporales": (len(tamanos), sum(tamanos))}


def liberar(que, comprobar=lambda: None):
    """Borra para siempre lo de la Papelera o los temporales. Lo que está en uso queda."""
    if que == "papelera":
        papelera._shell.SHEmptyRecycleBinW(None, None, 7)
        return
    for p, _ in _temporales():
        comprobar()
        try:
            p.unlink()
        except OSError:
            continue


# ---------- Portapapeles ----------

for _f, _args, _res in (("GlobalAlloc", [w.UINT, ctypes.c_size_t], w.HGLOBAL), ("GlobalLock", [w.HGLOBAL], ctypes.c_void_p), ("GlobalUnlock", [w.HGLOBAL], w.BOOL), ("GlobalFree", [w.HGLOBAL], w.HGLOBAL)):
    getattr(_kernel, _f).argtypes, getattr(_kernel, _f).restype = _args, _res
_user.GetClipboardData.restype, _user.SetClipboardData.argtypes, _user.OpenClipboard.argtypes = w.HANDLE, [w.UINT, w.HANDLE], [w.HWND]


def _con_portapapeles(usar):
    for _ in range(20):  # otro programa puede tenerlo abierto un instante
        if _user.OpenClipboard(None):
            try:
                return usar()
            finally:
                _user.CloseClipboard()
        time.sleep(0.05)
    raise RuntimeError("otro programa está usando el portapapeles")


def portapapeles():
    def leer():
        manija = _user.GetClipboardData(13)
        if not manija:
            return ""
        try:
            return ctypes.wstring_at(_kernel.GlobalLock(manija))
        finally:
            _kernel.GlobalUnlock(manija)
    return _con_portapapeles(leer)


def copiar(texto):
    crudo = ctypes.create_unicode_buffer(texto.replace("\r\n", "\n").replace("\n", "\r\n"))
    manija = _kernel.GlobalAlloc(2, ctypes.sizeof(crudo))
    ctypes.memmove(_kernel.GlobalLock(manija), crudo, ctypes.sizeof(crudo))
    _kernel.GlobalUnlock(manija)

    def poner():
        _user.EmptyClipboard()
        return _user.SetClipboardData(13, manija)
    if not _con_portapapeles(poner):
        _kernel.GlobalFree(manija)
        raise RuntimeError("Windows no dejó copiarlo")


# ---------- Red ----------

def red():
    """En palabras: cada conexión con su dirección, su puerta de enlace, sus DNS y su velocidad."""
    filas, tarjetas = [], {f["Index"]: f for f in salud._wmi("SELECT Index, NetConnectionID, Speed FROM Win32_NetworkAdapter WHERE NetEnabled=TRUE")}
    for f in salud._wmi("SELECT Index, IPAddress, DefaultIPGateway, DNSServerSearchOrder, Description, MACAddress FROM Win32_NetworkAdapterConfiguration WHERE IPEnabled=TRUE"):
        t = tarjetas.get(f["Index"], {})
        filas.append(f"{t.get('NetConnectionID') or f['Description']} ({f['Description']}): IP {(f['IPAddress'] or ['?'])[0]}, router {(f['DefaultIPGateway'] or ['ninguno'])[0]}, "
                     f"DNS {', '.join(f['DNSServerSearchOrder'] or ['ninguno'])}, {int(t.get('Speed') or 0) // 10**6} Mbps, MAC {f['MACAddress']}")
    return filas
