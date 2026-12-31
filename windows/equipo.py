"""El estado real de la PC: uso, temperaturas, memoria de video, discos, red y programas.

Lo que Windows o la placa no informan se devuelve como None; nunca se inventa un valor.
"""

import ctypes
import ipaddress
import json
import os
import re
import shutil
import string
import threading
import time
import urllib.request
import winreg
from ctypes import byref, wintypes as w

from windows import ventanas

_kernel = ventanas.kernel32
_kernel.GetTickCount64.restype = ctypes.c_ulonglong  # después de 25 días ya no cabe en un entero con signo de 32 bits
_pdh = ctypes.WinDLL("pdh")
_psapi = ctypes.WinDLL("psapi")
_kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD, w.DWORD, w.HANDLE]
_kernel.CreateFileW.restype = w.HANDLE
_kernel.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.c_void_p,
                                    w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
_kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
_kernel.Process32FirstW.argtypes = _kernel.Process32NextW.argtypes = [w.HANDLE, ctypes.c_void_p]
_kernel.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
_kernel.GetProcessIoCounters.argtypes = [w.HANDLE, ctypes.c_void_p]
_psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD]


# ---------- Contadores de rendimiento de Windows ----------

class _Valor(ctypes.Structure):
    _fields_ = [("estado", w.DWORD), ("doble", ctypes.c_double)]


class _Fila(ctypes.Structure):
    _fields_ = [("nombre", w.LPWSTR), ("valor", _Valor)]


for _f in ("PdhAddEnglishCounterW", "PdhCollectQueryData", "PdhGetFormattedCounterArrayW",
           "PdhCloseQuery"):
    getattr(_pdh, _f).restype = w.DWORD
_pdh.PdhAddEnglishCounterW.argtypes = [w.HANDLE, w.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(w.HANDLE)]
_pdh.PdhCollectQueryData.argtypes = _pdh.PdhCloseQuery.argtypes = [w.HANDLE]
_pdh.PdhGetFormattedCounterArrayW.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.DWORD),
                                              ctypes.POINTER(w.DWORD), ctypes.c_void_p]


class Contadores:
    """Consulta varios contadores a la vez. Cada lectura cubre el tiempo desde la anterior, y nunca menos de un cuarto de segundo:
    con dos momentos pegados, los porcentajes no dicen nada."""

    def __init__(self, **rutas):
        self._candado = threading.Lock()
        self._consulta = w.HANDLE()
        _pdh.PdhOpenQueryW(None, 0, byref(self._consulta))
        self._manijas = {}
        for nombre, ruta in rutas.items():
            manija = w.HANDLE()
            if _pdh.PdhAddEnglishCounterW(self._consulta, ruta, 0, byref(manija)) == 0:
                self._manijas[nombre] = manija
        _pdh.PdhCollectQueryData(self._consulta)
        self._ultima = time.monotonic()

    def leer(self):
        with self._candado:
            time.sleep(max(0, self._ultima + 0.25 - time.monotonic()))
            _pdh.PdhCollectQueryData(self._consulta)
            self._ultima = time.monotonic()
            return {n: self._valores(m) for n, m in self._manijas.items()}

    @staticmethod
    def _valores(manija):
        largo, cuantos = w.DWORD(), w.DWORD()
        _pdh.PdhGetFormattedCounterArrayW(manija, 0x8200, byref(largo), byref(cuantos), None)
        if not largo.value:
            return {}
        datos = ctypes.create_string_buffer(largo.value)
        if _pdh.PdhGetFormattedCounterArrayW(manija, 0x8200, byref(largo), byref(cuantos), datos):
            return {}
        filas = ctypes.cast(datos, ctypes.POINTER(_Fila * cuantos.value)).contents
        return {f.nombre: f.valor.doble for f in filas if f.valor.estado in (0, 1)}

    def cerrar(self):
        _pdh.PdhCloseQuery(self._consulta)


# ---------- Placa de video (NVIDIA) ----------

class _Uso(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memoria", ctypes.c_uint)]


class _MemoriaVideo(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong), ("usada", ctypes.c_ulonglong)]


def _abrir_placa():
    try:
        nvml = ctypes.WinDLL("nvml.dll")
        placa = ctypes.c_void_p()
        if nvml.nvmlInit_v2() or nvml.nvmlDeviceGetHandleByIndex_v2(0, byref(placa)):
            return None
        return nvml, placa
    except OSError:
        return None  # no hay placa NVIDIA


_placa = _abrir_placa()


def placa():
    if not _placa:
        return None
    nvml, manija = _placa
    uso, memoria, numero = _Uso(), _MemoriaVideo(), ctypes.c_uint()

    def dato(funcion, *previos):
        return None if getattr(nvml, funcion)(manija, *previos, byref(numero)) else numero.value
    if nvml.nvmlDeviceGetMemoryInfo(manija, byref(memoria)):
        return None
    sin_uso = nvml.nvmlDeviceGetUtilizationRates(manija, byref(uso))
    vatios, limite = dato("nvmlDeviceGetPowerUsage"), dato("nvmlDeviceGetEnforcedPowerLimit")
    return {
        "uso": None if sin_uso else uso.gpu,
        "temperatura": dato("nvmlDeviceGetTemperature", 0),
        "vatios": None if vatios is None else round(vatios / 1000),
        "vatios_max": None if limite is None else round(limite / 1000),
        "ventilador": dato("nvmlDeviceGetFanSpeed"),
        "vram_usada": round(memoria.usada / 2**30, 1), "vram_total": round(memoria.total / 2**30, 1)}


# ---------- Temperaturas ----------

def _temperatura_disco(numero):
    """La que informa el propio disco. Muchos SATA no la dan sin permisos de administrador."""
    disco = _kernel.CreateFileW(f"\\\\.\\PhysicalDrive{numero}", 0, 3, None, 3, 0, None)
    if disco in (None, w.HANDLE(-1).value):
        return None
    try:
        consulta = (w.DWORD * 3)(52, 0, 0)
        salida, largo = ctypes.create_string_buffer(512), w.DWORD()
        if not _kernel.DeviceIoControl(disco, 0x2D1400, consulta, 12, salida, 512, byref(largo), None):
            return None
        cuantos = int.from_bytes(salida.raw[12:14], "little")
        grados = int.from_bytes(salida.raw[26:28], "little", signed=True)
        return grados if cuantos and 0 < grados < 120 else None
    finally:
        _kernel.CloseHandle(disco)


_cpu_externa = {"hasta": 0.0, "valor": None}


def temperatura_cpu():
    """Windows no la informa sin un controlador especial. Si LibreHardwareMonitor está abierto con
    su servidor web, se toma de ahí; si no, None."""
    ahora = time.monotonic()
    if ahora < _cpu_externa["hasta"]:
        return _cpu_externa["valor"]
    valor = None
    try:
        with urllib.request.urlopen("http://127.0.0.1:8085/data.json", timeout=0.3) as r:
            valor = _buscar_cpu(json.load(r))
    except (OSError, ValueError):
        pass
    _cpu_externa.update(valor=valor, hasta=ahora + (2 if valor is not None else 60))
    return valor


def _buscar_cpu(nodo, en_cpu=False):
    texto = nodo.get("Text", "")
    en_cpu = en_cpu or "cpu" in nodo.get("ImageURL", "").lower()
    if en_cpu and ("Tctl" in texto or "Package" in texto) and "°C" in nodo.get("Value", ""):
        return round(float(nodo["Value"].split()[0].replace(",", ".")))
    for hijo in nodo.get("Children", []):
        valor = _buscar_cpu(hijo, en_cpu)
        if valor is not None:
            return valor
    return None


# ---------- Resumen ----------

class _Memoria(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("uso", w.DWORD), ("total", ctypes.c_ulonglong),
                ("libre", ctypes.c_ulonglong), ("resto", ctypes.c_ulonglong * 5)]


def segundos_desde_inicio():
    return _kernel.GetTickCount64() // 1000


def memoria():
    m = _Memoria(largo=ctypes.sizeof(_Memoria))
    _kernel.GlobalMemoryStatusEx(byref(m))
    return {"uso": m.uso, "usada": round((m.total - m.libre) / 2**30, 1), "total": round(m.total / 2**30, 1)}


_cpu_antes = None


def _uso_cpu():
    """Cuánto trabajó el procesador desde la última vez que se preguntó. Casi no cuesta: no abre contadores."""
    global _cpu_antes
    tiempos = [w.FILETIME() for _ in range(3)]
    _kernel.GetSystemTimes(*map(byref, tiempos))
    libre, nucleo, usuario = (t.dwHighDateTime << 32 | t.dwLowDateTime for t in tiempos)  # el del núcleo incluye el libre
    antes, _cpu_antes = _cpu_antes, (libre, nucleo + usuario)
    total = _cpu_antes[1] - antes[1] if antes else 0
    return round(100 * (1 - (libre - antes[0]) / total)) if total > 0 else None


def pulso():
    """Lo que se ve siempre arriba en la ventana."""
    video, ram = placa(), memoria()
    return {"cpu": _uso_cpu(), "gpu": video and video["uso"], "vatios": video and video["vatios"],
            "vram": video and [video["vram_usada"], video["vram_total"]], "ram": [ram["usada"], ram["total"]]}


_contadores = None
_VIRTUALES = ("isatap", "teredo", "loopback", "pseudo", "virtual", "6to4")


def estado():
    """Todo junto."""
    global _contadores
    if _contadores is None:
        _contadores = Contadores(
            cpu=r"\Processor Information(_Total)\% Processor Utility",
            ritmo=r"\Processor Information(_Total)\% Processor Performance",
            libre=r"\PhysicalDisk(*)\% Idle Time",
            lee=r"\PhysicalDisk(*)\Disk Read Bytes/sec",
            escribe=r"\PhysicalDisk(*)\Disk Write Bytes/sec",
            baja=r"\Network Interface(*)\Bytes Received/sec",
            sube=r"\Network Interface(*)\Bytes Sent/sec")
    c = _contadores.leer()
    base = _ghz_base()
    discos = []
    for nombre, libre in sorted(c.get("libre", {}).items()):
        if nombre == "_Total":
            continue
        numero, *letras = nombre.split()
        d = {"disco": int(numero), "unidades": letras, "uso": round(max(0, min(100, 100 - libre))),
             "lee": round(c["lee"].get(nombre, 0) / 2**20, 1),
             "escribe": round(c["escribe"].get(nombre, 0) / 2**20, 1),
             "temperatura": _temperatura_disco(int(numero)), "espacio": []}
        for letra in letras:
            total, _, queda = shutil.disk_usage(letra + "\\")
            d["espacio"].append({"unidad": letra, "libre": round(queda / 2**30), "total": round(total / 2**30)})
        discos.append(d)

    def red(cual):
        return round(sum(v for n, v in c.get(cual, {}).items()
                         if not any(x in n.lower() for x in _VIRTUALES)) / 2**20, 2)
    ritmo = c.get("ritmo", {}).get("_Total")
    return {
        "cpu": {"uso": round(min(100, c.get("cpu", {}).get("_Total", 0))),
                "ghz": round(base * ritmo / 100, 2) if base and ritmo else None,
                "temperatura": temperatura_cpu()},
        "ram": memoria(), "gpu": placa(), "discos": discos,
        "red": {"baja": red("baja"), "sube": red("sube")}}


def _registro(ruta, valor):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta) as k:
            return winreg.QueryValueEx(k, valor)[0]
    except OSError:
        return None


_CPU = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"


def _ghz_base():
    return (_registro(_CPU, "~MHz") or 0) / 1000


def ficha():
    """Qué PC es: para elegir modelos y límites."""
    version = _registro(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuild") or "0"
    edicion = _registro(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName") or "Windows"
    if int(version) >= 22000:
        edicion = edicion.replace("Windows 10", "Windows 11")
    video = placa()
    nombre, vram = _de_la_placa("nvmlDeviceGetName", True), video["vram_total"] if video else 0
    controlador = _de_la_placa("nvmlSystemGetDriverVersion")
    if not video:  # AMD o Intel: lo que anota su controlador
        for n in range(8):
            clave = rf"SYSTEM\CurrentControlSet\Control\Class\{{4d36e968-e325-11ce-bfc1-08002be10318}}\{n:04}"
            crudo = _registro(clave, "HardwareInformation.qwMemorySize")
            if isinstance(crudo, int) and crudo / 2**30 > vram:
                nombre, vram = _registro(clave, "DriverDesc") or "", round(crudo / 2**30, 1)
                controlador = _registro(clave, "DriverVersion") or ""
    return {"windows": f"{edicion} ({version})", "compilacion": int(version),
            "cpu": " ".join((_registro(_CPU, "ProcessorNameString") or "").split()),
            "hilos": os.cpu_count(), "ram": memoria()["total"], "gpu": nombre, "vram": vram,
            "nvidia": bool(video), "controlador": controlador}


class _Pantalla(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("nombre", ctypes.c_wchar * 32), ("texto", ctypes.c_wchar * 128), ("estado", w.DWORD),
                ("id", ctypes.c_wchar * 128), ("clave", ctypes.c_wchar * 128)]


def sin_controlador():
    """La marca de una placa de video que todavía no tiene su controlador, como en una PC recién formateada. '' si está todo bien."""
    for n in range(16):
        d = _Pantalla(largo=ctypes.sizeof(_Pantalla))
        if not ctypes.windll.user32.EnumDisplayDevicesW(None, n, byref(d), 0):
            break
        if "VEN_10DE" in d.id and not placa():
            return "NVIDIA"
        if "VEN_1002" in d.id and not ficha()["vram"]:
            return "AMD"
    return ""


def resumen():
    """La PC en una línea, para que lo que se averigüe en internet sirva para esta y no para otra."""
    f = ficha()
    return ", ".join(x for x in (f["windows"], f["cpu"], f["gpu"], f"{f['ram']:.0f} GB de RAM") if x)


def _de_la_placa(funcion, suya=False):
    """Un texto que informa NVIDIA. suya: si es de esa placa, y no de todo el sistema."""
    if not _placa:
        return ""
    texto = ctypes.create_string_buffer(96)
    return "" if getattr(_placa[0], funcion)(*[_placa[1]] * suya, texto, 96) else texto.value.decode()


def libre(unidad):
    """Los GB libres de una unidad, por ejemplo «C:»."""
    return shutil.disk_usage(unidad + "\\").free / 2**30


def unidades():
    return [f"{l}:" for l in string.ascii_uppercase if _kernel.GetDriveTypeW(f"{l}:\\") == 3]


# ---------- Programas ----------

class _Proceso(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("uso", w.DWORD), ("pid", w.DWORD), ("monton", ctypes.c_size_t),
                ("modulo", w.DWORD), ("hilos", w.DWORD), ("padre", w.DWORD), ("prioridad", w.LONG),
                ("marcas", w.DWORD), ("exe", ctypes.c_wchar * 260)]


def _corriendo():
    foto, p = _kernel.CreateToolhelp32Snapshot(2, 0), _Proceso(largo=ctypes.sizeof(_Proceso))
    try:
        sigue = _kernel.Process32FirstW(foto, byref(p))
        while sigue:
            yield p.pid, p.padre, p.exe.lower()
            sigue = _kernel.Process32NextW(foto, byref(p))
    finally:
        _kernel.CloseHandle(foto)


def procesos():
    """{pid: nombre.exe} de todo lo que está corriendo."""
    return {pid: exe for pid, _, exe in _corriendo()}


def hijos_de(pid):
    """{pid: nombre.exe} de los programas que abrió ese."""
    return {suyo: exe for suyo, padre, exe in _corriendo() if padre == pid}


class _MemoriaProceso(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("fallas", w.DWORD), ("pico", ctypes.c_size_t),
                ("trabajo", ctypes.c_size_t), ("resto", ctypes.c_size_t * 6)]


def _consumo():
    """{exe: [segundos de procesador, memoria]} de los programas que se pueden mirar."""
    total = {}
    for pid, exe in procesos().items():
        manija = _kernel.OpenProcess(0x1000, False, pid)
        if not manija:
            continue
        try:
            t = [w.FILETIME() for _ in range(4)]
            m = _MemoriaProceso(largo=ctypes.sizeof(_MemoriaProceso))
            if _kernel.GetProcessTimes(manija, *map(byref, t)):
                _psapi.GetProcessMemoryInfo(manija, byref(m), m.largo)
                usado = sum((x.dwHighDateTime << 32) + x.dwLowDateTime for x in t[2:]) / 1e7
                fila = total.setdefault(exe, [0.0, 0])
                fila[0] += usado
                fila[1] += m.trabajo
        finally:
            _kernel.CloseHandle(manija)
    return total


def familia(pid):
    """Ese programa, los que abrió y los que abrieron esos."""
    todos, suyos = list(_corriendo()), [pid]
    for p in suyos:
        suyos += [hijo for hijo, padre, _ in todos if padre == p and hijo not in suyos]
    return suyos


def ram_de(*pids):
    """Cuántos bytes de memoria usan entre todos."""
    total = 0
    for pid in pids:
        manija = _kernel.OpenProcess(0x1000, False, pid)
        if manija:
            m = _MemoriaProceso(largo=ctypes.sizeof(_MemoriaProceso))
            _psapi.GetProcessMemoryInfo(manija, byref(m), m.largo)
            _kernel.CloseHandle(manija)
            total += m.trabajo
    return total


def mas_ram(cuantos=5):
    """Para ordenar por memoria alcanza con una toma, sin esperar a medir el procesador."""
    filas = [{"programa": exe.removesuffix(".exe"), "ram_mb": round(ram / 2**20)}
             for exe, (_, ram) in _consumo().items() if ram > 0]
    return sorted(filas, key=lambda f: -f["ram_mb"])[:cuantos]


def los_que_mas_usan(cuantos=5, segundos=0.6):
    antes, t0 = _consumo(), time.monotonic()
    time.sleep(segundos)
    despues, paso = _consumo(), time.monotonic() - t0
    filas = [{"programa": exe.removesuffix(".exe"),
              "cpu": round(max(0, uso - antes.get(exe, [uso])[0]) / paso / os.cpu_count() * 100, 1),
              "ram_mb": round(ram / 2**20)} for exe, (uso, ram) in despues.items()]
    return {"por_procesador": sorted(filas, key=lambda f: -f["cpu"])[:cuantos],
            "por_memoria": sorted(filas, key=lambda f: -f["ram_mb"])[:cuantos]}


def _gastado(pid):
    """(segundos de procesador, bytes leídos y escritos) desde que abrió, o None si no se puede mirar."""
    manija = _kernel.OpenProcess(0x1000, False, pid)
    if not manija:
        return None
    try:
        t, io = [w.FILETIME() for _ in range(4)], (ctypes.c_ulonglong * 6)()
        if not _kernel.GetProcessTimes(manija, *map(byref, t)) or not _kernel.GetProcessIoCounters(manija, byref(io)):
            return None
        return sum((x.dwHighDateTime << 32) + x.dwLowDateTime for x in t[2:]) / 1e7, io[3] + io[4]
    finally:
        _kernel.CloseHandle(manija)


def _con_los_que_abrieron(exes):
    """Los procesos que se llaman así y los que abrieron, que es donde trabaja un compilador. Los que tienen ventana propia son otro programa."""
    todos, aparte = list(_corriendo()), {v.pid for v in ventanas.ventanas()}
    suyos = [pid for pid, _, exe in todos if exe in exes]
    for p in suyos:
        suyos += [hijo for hijo, padre, _ in todos if padre == p and hijo not in suyos and hijo not in aparte]
    return set(suyos)


def actividad(exes, segundos=1):
    """Cuánto trabajan entre todos: {"procesos", "sin_medir", "cambian", "cpu" y "placa" en %, "disco" en MB por segundo}.

    sin_medir: los que siguen abiertos y no se dejaron mirar; de esos no se sabe nada, que no es lo mismo que 0. cambian: los que
    aparecieron o terminaron en el medio.
    """
    exes = {x.lower() for x in exes}
    placa = Contadores(gpu=r"\GPU Engine(*)\Utilization Percentage")
    try:
        antes, t0 = {p: _gastado(p) for p in _con_los_que_abrieron(exes)}, time.monotonic()
        time.sleep(segundos)
        despues, paso = {p: _gastado(p) for p in _con_los_que_abrieron(exes)}, time.monotonic() - t0
        motores = placa.leer().get("gpu", {})
    finally:
        placa.cerrar()
    juntos = [(antes[p], despues[p]) for p in antes.keys() & despues.keys() if antes[p] and despues[p]]
    de_placa = [uso for nombre, uso in motores.items() if (m := re.match(r"pid_(\d+)_", nombre)) and int(m[1]) in despues]
    return {"procesos": len(despues), "sin_medir": sum(1 for x in despues.values() if x is None), "cambian": len(antes.keys() ^ despues.keys()),
            "cpu": round(sum(max(0, b[0] - a[0]) for a, b in juntos) / paso / os.cpu_count() * 100, 1),
            "disco": round(sum(max(0, b[1] - a[1]) for a, b in juntos) / paso / 2**20, 2), "placa": round(max(de_placa, default=0), 1)}


def escuchan(puerto):
    """En qué direcciones atiende algún programa ese puerto. Si no es solo 127.0.0.1, se llega desde la red."""
    lugares, funcion = [], ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    for familia, ancho in ((2, 24), (23, 56)):  # IPv4 e IPv6
        largo = w.DWORD()
        funcion(None, byref(largo), False, familia, 3, 0)
        datos = ctypes.create_string_buffer(largo.value or 4)
        if funcion(datos, byref(largo), False, familia, 3, 0):
            continue
        for n in range(int.from_bytes(datos.raw[:4], "little")):
            fila = datos.raw[4 + n * ancho:4 + (n + 1) * ancho]
            direccion, suyo = (fila[4:8], fila[8:10]) if familia == 2 else (fila[:16], fila[20:22])
            if int.from_bytes(suyo, "big") == puerto:
                lugares.append(str(ipaddress.ip_address(direccion)))
    return lugares


def expuesto(puerto):
    """Si ese puerto se puede alcanzar desde otra computadora de la red."""
    return any(not ipaddress.ip_address(x).is_loopback for x in escuchan(puerto))


def pantalla_completa():
    """Si hay un juego o video a pantalla completa, según Windows."""
    valor = ctypes.c_int()
    ctypes.windll.shell32.SHQueryUserNotificationState(byref(valor))
    return valor.value in (3, 4)


def idioma(preferido):
    """Código de idioma y país, por ejemplo ("es-AR", "Argentina"). "auto" usa el de Windows."""
    if len(preferido) == 2 or preferido == "auto":
        nombre = ctypes.create_unicode_buffer(85)
        _kernel.GetUserDefaultLocaleName(nombre, 85)
        suyo = nombre.value[:2]
        cual = preferido if preferido != "auto" else suyo if suyo in ("es", "en", "pt") else "es"
        preferido = nombre.value if suyo == cual and "-" in nombre.value else {"es": "es-MX", "en": "en-US", "pt": "pt-BR"}[cual]
    pais = ctypes.create_unicode_buffer(80)
    _kernel.GetLocaleInfoEx(preferido, 0x6, pais, 80)
    return preferido, pais.value
