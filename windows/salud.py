"""La salud de la PC: discos, memoria, errores de Windows, arranque, pantallas, protección y conexión.

Solo mira: nunca cambia nada, y los consejos son para que los aplique el usuario. Todo sale de datos que Windows le da a
un usuario normal; lo que no se puede saber, no se dice.
"""

import ctypes
import os
import re
import socket
import subprocess
import threading
import time
import winreg
from ctypes import byref, wintypes as w
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from fechas import en_palabras
from memoria import normal
from windows import equipo, ventanas
from windows.energia import con_bateria

GRAVE, ATENCION, BIEN = "grave", "atención", "bien"
_ORDEN = {GRAVE: 0, ATENCION: 1, BIEN: 2}
_ALMACEN = r"root\Microsoft\Windows\Storage"
_VERSION = r"Software\Microsoft\Windows\CurrentVersion"


@dataclass
class Hallazgo:
    nivel: str
    que: str           # lo que se comprobó
    consejo: str = ""  # qué puede hacer el usuario
    clave: str = ""    # si conviene avisarlo sin que pregunte: con esto no se avisa dos veces


def _wmi(consulta, espacio=r"root\cimv2"):
    """Las filas que contesta Windows, como diccionarios. [] si esa parte no está disponible."""
    import comtypes.client
    try:
        lugar = comtypes.client.CreateObject("WbemScripting.SWbemLocator", dynamic=True).ConnectServer(".", espacio)
        return [{p.Name: p.Value for p in fila.Properties_} for fila in lugar.ExecQuery(consulta, "WQL", 48)]
    except Exception:
        return []


def _leer(raiz, ruta, valor, vista=0):
    try:
        with winreg.OpenKey(raiz, ruta, 0, winreg.KEY_READ | vista) as k:
            return winreg.QueryValueEx(k, valor)[0]
    except OSError:
        return None


def _existe(ruta):
    try:
        winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, ruta).Close()
        return True
    except OSError:
        return False


# ---------- Discos ----------

def discos():
    letras, hallados = {}, []
    for p in _wmi("SELECT DiskNumber, DriveLetter FROM MSFT_Partition", _ALMACEN):
        if p["DriveLetter"]:
            letras.setdefault(str(p["DiskNumber"]), []).append(chr(p["DriveLetter"]) + ":")
    sistema = os.environ.get("SystemDrive", "C:")
    for d in _wmi("SELECT DeviceId, FriendlyName, MediaType, HealthStatus, Size FROM MSFT_PhysicalDisk", _ALMACEN):
        suyas = letras.get(d["DeviceId"], [])
        quien = f"{'SSD' if d['MediaType'] == 4 else 'Disco'} {d['FriendlyName'].strip()}" + (f" ({', '.join(suyas)})" if suyas else "")
        if d["HealthStatus"] in (1, 2):
            hallados.append(Hallazgo(GRAVE, f"{quien}: el propio disco avisa que {'está fallando' if d['HealthStatus'] == 2 else 'puede fallar'}",
                                     "Copia hoy mismo lo importante a otro disco y planea cambiarlo", f"disco-{d['FriendlyName']}"))
        elif d["HealthStatus"] == 0:
            hallados.append(Hallazgo(BIEN, f"{quien}: dice que está sano"))
        if d["MediaType"] == 3 and sistema in suyas:
            hallados.append(Hallazgo(ATENCION, "Windows está en un disco mecánico", "Pasarlo a un SSD es lo que más se nota en velocidad"))
    for v in _wmi("SELECT DriveLetter, HealthStatus FROM MSFT_Volume", _ALMACEN):
        if v["DriveLetter"] and v["HealthStatus"] in (1, 2, 3):
            u = chr(v["DriveLetter"]) + ":"
            hallados.append(Hallazgo(ATENCION, f"La unidad {u} tiene errores que Windows quiere revisar",
                                     f"Explorador, clic derecho en {u}, Propiedades, Herramientas, Comprobar", f"volumen-{u}"))
    for u in equipo.unidades():
        hallados += _espacio(u)
    return hallados


def _espacio(unidad):
    try:
        total, _, libre = equipo.shutil.disk_usage(unidad + "\\")
    except OSError:
        return []
    gb, parte, mes = libre / 2**30, libre / total, f"{datetime.now():%Y-%m}"
    que = f"{unidad} tiene {gb:.0f} GB libres de {total / 2**30:.0f} ({parte:.0%})"
    if gb < 5 or parte < 0.03:
        return [Hallazgo(GRAVE, que + ": casi no queda lugar", "Pídeme que mire qué ocupa más espacio", f"lleno-{unidad}-{mes}")]
    if parte < 0.1 and gb < 60:
        return [Hallazgo(ATENCION, que, "Pídeme que mire qué ocupa más espacio", f"poco-{unidad}-{mes}")]
    return [Hallazgo(BIEN, que)]


# ---------- Memoria, energía y pantallas ----------

def memoria():
    modulos = _wmi("SELECT Capacity, Speed, ConfiguredClockSpeed FROM Win32_PhysicalMemory")
    if not modulos:
        return []
    va, puede = (min((m[c] or 0) for m in modulos) for c in ("ConfiguredClockSpeed", "Speed"))
    gb = [int(m["Capacity"]) / 2**30 for m in modulos]
    que = f"RAM: {len(gb)} módulo{'s' * (len(gb) > 1)}, {sum(gb):.0f} GB" + (f" a {va} MHz" if va else "")
    if va and puede - va > 50:
        return [Hallazgo(ATENCION, f"{que}, pero es de {puede} MHz", "Se activa en la BIOS con el perfil XMP o DOCP. Yo no la toco: si quieres, "
                         "busco los pasos para tu placa")]
    if len(gb) == 1 and not con_bateria():
        return [Hallazgo(ATENCION, que, "Con dos módulos iguales trabajaría en doble canal, y los juegos lo notan")]
    return [Hallazgo(BIEN, que)]


def energia():
    plan, p = ctypes.c_void_p(), ctypes.WinDLL("powrprof")
    if p.PowerGetActiveScheme(None, byref(plan)):
        return []
    codigo = ctypes.string_at(plan, 16)
    nombre, largo = ctypes.create_unicode_buffer(256), w.DWORD(512)
    p.PowerReadFriendlyName(None, plan, None, None, nombre, byref(largo))
    ventanas.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    ventanas.kernel32.LocalFree(plan)
    ahorra = codigo.hex() == "081384a14135ab4fbc81f71556f20b4a"  # Economizador
    if ahorra and not con_bateria():
        return [Hallazgo(ATENCION, f"Plan de energía: {nombre.value}, que frena al procesador",
                         "Panel de control, Opciones de energía, elige Equilibrado o Alto rendimiento")]
    return [Hallazgo(BIEN, f"Plan de energía: {nombre.value}")]


class _Modo(ctypes.Structure):
    _fields_ = [("nombre", ctypes.c_wchar * 32), ("version", w.WORD), ("driver", w.WORD), ("largo", w.WORD), ("extra", w.WORD),
                ("campos", w.DWORD), ("lugar", w.POINT), ("giro", w.DWORD * 2), ("color", ctypes.c_short * 5), ("forma", ctypes.c_wchar * 32),
                ("puntos", w.WORD), ("bits", w.DWORD), ("ancho", w.DWORD), ("alto", w.DWORD), ("marcas", w.DWORD), ("hz", w.DWORD),
                ("resto", w.DWORD * 8)]


class _Salida(ctypes.Structure):
    _fields_ = [("largo", w.DWORD), ("nombre", ctypes.c_wchar * 32), ("texto", ctypes.c_wchar * 128), ("marcas", w.DWORD),
                ("id", ctypes.c_wchar * 128), ("clave", ctypes.c_wchar * 128)]


def pantallas():
    hallados, donde, salida, cual = [], {m.area[:2]: m.numero for m in ventanas.monitores()}, _Salida(largo=ctypes.sizeof(_Salida)), 0
    while ventanas.user32.EnumDisplayDevicesW(None, cual, byref(salida), 0):
        cual += 1
        actual, otro, posibles, n = _Modo(largo=ctypes.sizeof(_Modo)), _Modo(largo=ctypes.sizeof(_Modo)), set(), 0
        if not salida.marcas & 1 or not ventanas.user32.EnumDisplaySettingsW(salida.nombre, -1, byref(actual)):
            continue  # esa salida no tiene un monitor en uso
        while ventanas.user32.EnumDisplaySettingsW(salida.nombre, n, byref(otro)):
            n += 1
            if (otro.ancho, otro.alto) == (actual.ancho, actual.alto):
                posibles.add(otro.hz)
        numero = donde.get((actual.lugar.x, actual.lugar.y), cual)
        que, tope = f"Monitor {numero}: {actual.ancho}×{actual.alto} a {actual.hz} Hz", max(posibles, default=actual.hz)
        hallados.append(Hallazgo(ATENCION, f"{que}, y admite {tope}", "Configuración, Pantalla, Configuración de pantalla avanzada, Frecuencia de "
                                 "actualización") if tope > actual.hz + 5 else Hallazgo(BIEN, que))
    return hallados


def configuracion():
    """{qué: cómo está}: lo que suele cambiar la velocidad de la PC. Sirve para saber qué cambió entre dos mediciones."""
    datos = {h.que.partition(":")[0]: h.que.partition(": ")[2].partition(", y admite")[0] for h in [*energia(), *pantallas()] if ":" in h.que}
    velocidades = {m["ConfiguredClockSpeed"] for m in _wmi("SELECT ConfiguredClockSpeed FROM Win32_PhysicalMemory") if m["ConfiguredClockSpeed"]}
    if velocidades:
        datos["RAM"] = f"{min(velocidades)} MHz"
    for v in _wmi("SELECT Name, DriverVersion FROM Win32_VideoController"):
        datos[f"Controlador de {v['Name']}"] = v["DriverVersion"]
    return datos


# ---------- Errores que anotó Windows ----------

_HARDWARE = ("El procesador, la memoria o la placa informaron un error de hardware",
             "Si tienes overclock o un perfil XMP, prueba sin eso unos días. Mira también las temperaturas")
_VIDEO = ("El controlador de la placa de video se colgó y se recuperó",
          "Si se repite, quita el overclock de la placa y actualiza el controlador desde la página del fabricante")
_COPIAR = "Copia hoy mismo lo importante a otro disco y planea cambiarlo"
# (origen, número): (nivel, qué pasó, consejo). Lo que no está acá se cuenta, pero no se interpreta.
_CONOCIDOS = {
    ("Microsoft-Windows-Kernel-Power", 41): (ATENCION, "La PC se apagó de golpe", "Suele ser un corte de luz, el botón mantenido o la fuente. "
                                             "Si pasa jugando, mira la temperatura y la fuente"),
    ("Microsoft-Windows-WER-SystemErrorReporting", 1001): (GRAVE, "Hubo una pantalla azul", "Pídeme que investigue ese código"),
    **{("Microsoft-Windows-WHEA-Logger", n): (GRAVE, *_HARDWARE) for n in (1, 18, 20, 46)},
    **{("Microsoft-Windows-WHEA-Logger", n): (ATENCION, *_HARDWARE) for n in (17, 19, 47)},
    ("disk", 7): (GRAVE, "Un disco tiene sectores dañados", _COPIAR), ("disk", 52): (GRAVE, "Un disco avisó que va a fallar", _COPIAR),
    ("disk", 11): (ATENCION, "Un disco tuvo errores de conexión", "Revisa el cable y el conector de ese disco"),
    ("disk", 51): (ATENCION, "Un disco tuvo un error al leer o escribir", "Revisa el cable y copia lo importante por las dudas"),
    ("disk", 153): (ATENCION, "Un disco tardó en contestar y Windows tuvo que insistir", "Revisa el cable y el conector de ese disco"),
    ("storahci", 129): (ATENCION, "Un disco tardó en contestar y Windows tuvo que insistir", "Revisa el cable y el conector de ese disco"),
    ("Ntfs", 55): (GRAVE, "Una unidad tiene dañado el índice de archivos", "Explorador, clic derecho en la unidad, Propiedades, Herramientas, Comprobar"),
    ("Microsoft-Windows-Ntfs", 55): (GRAVE, "Una unidad tiene dañado el índice de archivos",
                                     "Explorador, clic derecho en la unidad, Propiedades, Herramientas, Comprobar"),
    ("Display", 4101): (ATENCION, *_VIDEO), **{("nvlddmkm", n): (ATENCION, *_VIDEO) for n in (13, 14, 153)},
    ("Microsoft-Windows-Resource-Exhaustion-Detector", 2004): (ATENCION, "Windows se quedó casi sin memoria",
                                                               "Cierra lo que no uses cuando pase; puedo mostrarte qué programas ocupan más"),
    ("Microsoft-Windows-DNS-Client", 1014): (ATENCION, "Internet no contestó a tiempo", "Pídeme que revise la conexión"),
    ("Microsoft-Windows-WindowsUpdateClient", 20): (ATENCION, "No se pudo instalar una actualización de Windows",
                                                    "Configuración, Actualización y seguridad, Reintentar"),
    ("Application Error", 1000): (ATENCION, "Se cerró por un error: {0}", "Si se repite, actualízalo o reinstálalo"),
    ("Application Hang", 1002): (ATENCION, "Dejó de responder: {0}", "Si se repite, actualízalo o reinstálalo"),
    **{("Service Control Manager", n): (ATENCION, "Falló el servicio {0}", "") for n in (7000, 7022, 7023, 7024, 7031, 7034)}}
# Windows los anota seguido y no significan un problema.
_RUIDO = {"Microsoft-Windows-DistributedCOM", "Schannel", "Microsoft-Windows-RestartManager", "Microsoft-Windows-Security-SPP",
          "Microsoft-Windows-CAPI2", "SecurityCenter", "Microsoft-Windows-Search", "ESENT", "Microsoft-Windows-AppModel-State", ".NET Runtime"}
_ESPACIO = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}


def _sucesos(registro, dias, niveles="(Level=1 or Level=2 or Level=3)"):
    """[(origen, número, nivel, cuándo, datos)], los más nuevos primero."""
    consulta = f"*[System[{niveles} and TimeCreated[timediff(@SystemTime) <= {int(dias * 86_400_000)}]]]"
    r = subprocess.run(["wevtutil", "qe", registro, f"/q:{consulta}", "/f:xml", "/c:1500", "/rd:true"], capture_output=True, encoding="oem",
                       errors="replace", timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        arbol = ElementTree.fromstring(f"<x>{re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', r.stdout)}</x>")
    except ElementTree.ParseError:
        return []
    filas = []
    for s in arbol:
        utc = datetime.fromisoformat(s.find("e:System/e:TimeCreated", _ESPACIO).get("SystemTime")[:19]).replace(tzinfo=timezone.utc)
        datos = [(d.get("Name") or "", d.text or "") for d in s.iterfind("e:EventData/e:Data", _ESPACIO)]
        filas.append((s.find("e:System/e:Provider", _ESPACIO).get("Name"), int(s.findtext("e:System/e:EventID", "0", _ESPACIO)),
                      int(s.findtext("e:System/e:Level", "4", _ESPACIO)), utc.astimezone().replace(tzinfo=None), datos))
    return filas


def errores(dias=14):
    grupos, otros, ruido = {}, {}, 0
    for origen, numero, nivel, cuando, datos in _sucesos("System", dias) + _sucesos("Application", dias):
        conocido, valores = _CONOCIDOS.get((origen, numero)), [v for _, v in datos]
        if conocido:
            como, que, consejo = conocido
            que = que.format(*(valores or ["un programa"]))
            pantalla = dict(datos).get("BugcheckCode", "0") if numero == 41 else "0"
            if pantalla != "0":  # se apagó por una pantalla azul que no llegó a anotarse
                como, que, consejo = GRAVE, f"Hubo una pantalla azul (código 0x{int(pantalla):X})", "Pídeme que investigue ese código"
            elif numero == 1001 and valores:
                que += f" ({valores[0].split()[0]})"
            g = grupos.setdefault((que, como, consejo, origen, numero), [0, cuando])
            g[0] += 1
        elif origen in _RUIDO or nivel == 3:
            ruido += 1
        elif (origen, numero) != ("EventLog", 6008):  # repite lo que ya dice Kernel-Power 41
            otros[f"{origen} {numero}"] = otros.get(f"{origen} {numero}", 0) + 1
    hallados = []
    for (que, como, consejo, origen, numero), (veces, ultima) in grupos.items():
        if numero == 1014 and veces < 5:
            continue  # que un sitio no conteste alguna vez es normal
        cuantas = f"{veces} veces, la última" if veces > 1 else "una vez,"
        hallados.append(Hallazgo(como, f"{que}: {cuantas} {en_palabras(ultima)}", consejo,
                                 f"{origen}-{numero}-{ultima:%Y-%m-%d %H:%M}" if como == GRAVE else ""))
    if otros:
        varios = ", ".join(f"{n} ({v})" for n, v in sorted(otros.items(), key=lambda x: -x[1])[:6])
        hallados.append(Hallazgo(ATENCION, f"Otros errores que anotó Windows: {varios}", "No sé si importan. Si notas algo raro, pídeme que los investigue"))
    if not hallados:
        hallados.append(Hallazgo(BIEN, f"Windows no anotó errores importantes en los últimos {dias} días"))
    return hallados


# ---------- Arranque y servicios ----------

def al_inicio():
    """[{nombre, programa, orden, activo}] de lo que se abre solo con Windows."""
    lista, cu, lm = [], winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE
    for raiz, ruta, aprobado in ((cu, _VERSION + r"\Run", "Run"), (lm, _VERSION + r"\Run", "Run"),
                                 (lm, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Run", "Run32")):
        try:
            with winreg.OpenKey(raiz, ruta) as k:
                valores = [winreg.EnumValue(k, n) for n in range(winreg.QueryInfoKey(k)[1])]
        except OSError:
            continue
        for nombre, orden, _ in valores:
            lista.append(_de_inicio(raiz, aprobado, nombre, str(orden)))
    for raiz, carpeta in ((cu, Path(os.environ["APPDATA"])), (lm, Path(os.environ["ProgramData"]))):
        for p in (carpeta / r"Microsoft\Windows\Start Menu\Programs\Startup").glob("*"):
            if p.name.lower() != "desktop.ini":
                lista.append({**_de_inicio(raiz, "StartupFolder", p.name, str(p)), "programa": p.stem})
    return lista


def _de_inicio(raiz, aprobado, nombre, orden):
    marca = _leer(raiz, rf"{_VERSION}\Explorer\StartupApproved\{aprobado}", nombre)
    exe = re.match(r'"([^"]+)"|(\S+?\.exe)|(.+?\.exe)', os.path.expandvars(orden), re.IGNORECASE)
    ruta = next((g for g in exe.groups() if g), "") if exe else ""
    if ruta and not Path(ruta).is_file():  # «C:\Program Files\...» sin comillas
        entera = re.match(r"(.+?\.exe)", os.path.expandvars(orden), re.IGNORECASE)
        ruta = entera[1].strip('"') if entera else ruta
    programa = ventanas.nombre_de(ruta) if ruta and Path(ruta).is_file() else nombre
    return {"nombre": nombre, "programa": programa, "orden": orden, "activo": not marca or marca[0] % 2 == 0, "donde": "pc" if raiz == winreg.HKEY_LOCAL_MACHINE else "usuario", "aprobado": aprobado}


def arranque():
    activos = [x["programa"] for x in al_inicio() if x["activo"]]
    hallados = [Hallazgo(ATENCION if len(activos) > 8 else BIEN, f"Se abren {len(activos)} programas con Windows: {', '.join(dict.fromkeys(activos))}"
                         if activos else "No se abre ningún programa con Windows",
                         "Los que no uses todos los días conviene que no se abran solos: dime cuáles y los saco del inicio" if len(activos) > 4 else "")]
    dias = ventanas.kernel32.GetTickCount64() / 86_400_000
    if dias > 7:
        hallados.append(Hallazgo(ATENCION, f"La PC lleva {dias:.0f} días sin reiniciarse", "Reiniciar limpia la memoria y termina las actualizaciones"))
    if any(_existe(rf"SOFTWARE\Microsoft\Windows\CurrentVersion\{x}") for x in (
            r"WindowsUpdate\Auto Update\RebootRequired", r"Component Based Servicing\RebootPending")):
        hallados.append(Hallazgo(ATENCION, "Hay una actualización esperando que reinicies", "Reinicia cuando te quede cómodo"))
    return hallados


_ESTADOS = {"Running": "andando", "Stopped": "detenido", "Paused": "en pausa"}
_INICIOS = {"Auto": "automático", "Manual": "manual", "Disabled": "desactivado", "Boot": "automático", "System": "automático"}


def servicios(buscar=""):
    """Con buscar, los que se llaman así. Sin él, los que tendrían que estar andando y fallaron."""
    if buscar:
        palabras, hallados = normal(buscar).split(), []
        for s in _wmi("SELECT Name, DisplayName, State, StartMode, Description, PathName, ProcessId FROM Win32_Service"):
            if all(p in normal(f"{s['Name']} {s['DisplayName']}") for p in palabras):
                hallados.append(Hallazgo(BIEN, f"{s['DisplayName']} ({s['Name']}): {_ESTADOS.get(s['State'], s['State'])}, inicio "
                                         f"{_INICIOS.get(s['StartMode'], s['StartMode'])}. {(s['Description'] or '')[:300]}"))
        return hallados[:12] or [Hallazgo(BIEN, f"No hay ningún servicio que se llame «{buscar}»")]
    # 1077: todavía no hizo falta abrirlo.
    malos = [s for s in _wmi("SELECT DisplayName, ExitCode, DelayedAutoStart FROM Win32_Service WHERE StartMode='Auto' AND State<>'Running'")
             if s["ExitCode"] not in (0, 1077)]
    return [Hallazgo(ATENCION, f"El servicio {s['DisplayName']} tendría que estar andando y falló (código {s['ExitCode']})",
                     "Pídeme que investigue ese error") for s in malos] or [Hallazgo(BIEN, "Los servicios automáticos de Windows están en orden")]


def procesos(buscar):
    """Qué es un proceso: de quién, dónde está y cuánto usa."""
    pedido, hallados, por_exe = normal(buscar).removesuffix(".exe"), [], {}
    for pid, exe in equipo.procesos().items():
        por_exe.setdefault(exe, []).append(pid)
    uso = equipo.los_que_mas_usan(500)
    ram, cpu = ({f["programa"]: f[c] for f in uso[l]} for l, c in (("por_memoria", "ram_mb"), ("por_procesador", "cpu")))
    for exe, pids in por_exe.items():
        ruta = next((r for r in map(ventanas.ruta_de, pids) if r), "")
        nombre = ventanas.nombre_de(ruta) if ruta else exe
        if pedido in normal(f"{exe} {nombre}"):
            corto = exe.removesuffix(".exe")
            hallados.append(Hallazgo(BIEN, f"{nombre} ({exe}): {len(pids)} proceso{'s' * (len(pids) > 1)}, {ram.get(corto, 0)} MB de memoria, "
                                     f"{cpu.get(corto, 0)} % del procesador. {f'Está en {ruta}' if ruta else 'Es de Windows y no deja ver dónde está'}"))
    return hallados[:10] or [Hallazgo(BIEN, f"No hay ningún proceso que se llame «{buscar}»")]


# ---------- Protección ----------

def seguridad():
    antivirus = _wmi("SELECT displayName, productState FROM AntiVirusProduct", r"root\SecurityCenter2")
    activos = [a for a in antivirus if a["productState"] >> 12 & 0xF == 1]
    hallados = []
    if antivirus and not activos:
        hallados.append(Hallazgo(GRAVE, "No hay ningún antivirus activo", "Abre Seguridad de Windows y activa la protección en tiempo real", "antivirus"))
    for a in activos:
        viejo = a["productState"] & 0x10
        hallados.append(Hallazgo(ATENCION if viejo else BIEN, f"{a['displayName']}: activo{', pero desactualizado' if viejo else ' y al día'}",
                                 "Seguridad de Windows, Protección antivirus, Buscar actualizaciones" if viejo else ""))
    base = r"SYSTEM\CurrentControlSet\Services\SharedAccess\Parameters\FirewallPolicy"
    perfiles = {"StandardProfile": "privadas", "PublicProfile": "públicas"}
    apagado = [n for p, n in perfiles.items() if _leer(winreg.HKEY_LOCAL_MACHINE, rf"{base}\{p}", "EnableFirewall") == 0]
    if apagado:
        hallados.append(Hallazgo(ATENCION, f"El firewall está apagado en las redes {' y '.join(apagado)}",
                                 "Seguridad de Windows, Firewall y protección de red. Si tienes otro firewall, no hace falta"))
    if not hallados:
        return []
    return hallados if apagado else [*hallados, Hallazgo(BIEN, "El firewall de Windows está encendido")]


# ---------- Rendimiento, medido ahora ----------

def rendimiento(segundos=5, comprobar=lambda: None):
    """Mide unos segundos. Un pico suelto no es un problema: vale lo que se mantiene."""
    equipo.estado()
    antes, t0, tomas = equipo._consumo(), time.monotonic(), []
    while time.monotonic() - t0 < segundos:
        time.sleep(1)
        comprobar()
        tomas.append(equipo.estado())
    paso, despues = time.monotonic() - t0, equipo._consumo()
    cpu = {e: max(0, u - antes.get(e, [u])[0]) / paso / os.cpu_count() * 100 for e, (u, _) in despues.items()}
    ram = {e: m / 2**30 for e, (_, m) in despues.items()}

    def los(uso, unidad, cuantos=3):
        filas = sorted(uso.items(), key=lambda x: -x[1])[:cuantos]
        return ", ".join(f"{e.removesuffix('.exe')} {v:.{1 if unidad == 'GB' else 0}f} {unidad}" for e, v in filas if v >= (0.1 if unidad == "GB" else 1))

    def medio(leer):
        valores = [v for t in tomas if (v := leer(t)) is not None]
        return sum(valores) / len(valores) if valores else None
    hallados, usada = [], medio(lambda t: t["cpu"]["uso"])
    hallados.append(Hallazgo(ATENCION, f"El procesador está al {usada:.0f} % de forma sostenida: {los(cpu, '%')}", "Cierra o espera a que termine lo que más usa")
                    if usada > 80 else Hallazgo(BIEN, f"Procesador al {usada:.0f} %" + (f". Lo que más usa: {los(cpu, '%')}" if los(cpu, "%") else "")))
    m = tomas[-1]["ram"]
    hallados.append(Hallazgo(ATENCION, f"La memoria está al {m['uso']} %: {los(ram, 'GB')}", "Cierra lo que no uses. Cuando se llena, todo se pone lento")
                    if m["uso"] >= 88 else Hallazgo(BIEN, f"Memoria al {m['uso']} % ({m['usada']} de {m['total']} GB). Lo que más usa: {los(ram, 'GB')}"))
    g = tomas[-1]["gpu"]
    if g:
        calor, llena = medio(lambda t: t["gpu"]["temperatura"]) or 0, g["vram_usada"] / g["vram_total"]
        if calor > 84:
            hallados.append(Hallazgo(ATENCION, f"La placa de video está a {calor:.0f} °C", "Revisa que los ventiladores giren y que no haya polvo"))
        if llena > 0.93:
            hallados.append(Hallazgo(ATENCION, f"La memoria de video está llena: {g['vram_usada']} de {g['vram_total']} GB", "Un juego con todo al máximo, "
                                     "o un modelo de ORION cargado, la llenan. El modo gaming libera la parte de ORION"))
        hallados.append(Hallazgo(BIEN, f"Placa de video al {medio(lambda t: t['gpu']['uso']) or 0:.0f} %, {calor:.0f} °C, {g['vram_usada']} de {g['vram_total']} GB"))
    for n, d in enumerate(tomas[-1]["discos"]):
        uso = medio(lambda t: t["discos"][n]["uso"] if n < len(t["discos"]) else None)
        if uso > 85:
            hallados.append(Hallazgo(ATENCION, f"El disco {', '.join(d['unidades']) or d['disco']} está ocupado el {uso:.0f} % del tiempo",
                                     "Suele ser una copia, una descarga o el antivirus revisando. Si sigue así siempre, el disco puede estar fallando"))
    colgadas = [v for v in ventanas.ventanas() if ventanas.user32.IsHungAppWindow(v.id)]
    hallados += [Hallazgo(ATENCION, f"{v.programa} no responde", "Dale un minuto; si no vuelve, puedo cerrarlo") for v in colgadas]
    return hallados


# ---------- Conexión ----------

class _Eco(ctypes.Structure):
    _fields_ = [("direccion", w.DWORD), ("estado", w.DWORD), ("ms", w.DWORD), ("largo", w.WORD), ("reservado", w.WORD),
                ("datos", ctypes.c_void_p), ("opciones", ctypes.c_ubyte * 16)]


def ecos(direccion, cuantos=20, espera=500):
    """Los milisegundos que tardó cada eco; None los que no volvieron."""
    ip = ctypes.WinDLL("iphlpapi")
    ip.IcmpCreateFile.restype = w.HANDLE
    ip.IcmpSendEcho.argtypes = [w.HANDLE, w.DWORD, ctypes.c_void_p, w.WORD, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, w.DWORD]
    ip.IcmpCloseHandle.argtypes = [w.HANDLE]
    manija, tiempos = ip.IcmpCreateFile(), []
    destino, respuesta = int.from_bytes(socket.inet_aton(direccion), "little"), ctypes.create_string_buffer(256)
    try:
        for _ in range(cuantos):
            llegaron = ip.IcmpSendEcho(manija, destino, b"x" * 32, 32, None, respuesta, len(respuesta), espera)
            eco = _Eco.from_buffer(respuesta)
            tiempos.append(eco.ms if llegaron and eco.estado == 0 else None)
            time.sleep(0.05)
    finally:
        ip.IcmpCloseHandle(manija)
    return tiempos


def medir_conexion(cuantos=20):
    """{router, afuera: {perdidos, ms, de}, adaptador, mbps}. Lo de afuera son dos servidores públicos muy estables."""
    red = next((r for r in _wmi("SELECT Description, DefaultIPGateway, Index FROM Win32_NetworkAdapterConfiguration WHERE IPEnabled=TRUE")
                if r["DefaultIPGateway"]), None)
    if not red:
        return None
    puerta = next((d for d in red["DefaultIPGateway"] if "." in d), "")
    destinos, medidas = {"router": [puerta] if puerta else [], "afuera": ["1.1.1.1", "8.8.8.8"]}, {}
    hilos = [threading.Thread(target=lambda c=c, d=d: medidas.setdefault(c, []).extend(ecos(d, cuantos))) for c, ds in destinos.items() for d in ds]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    placa = next(iter(_wmi(f"SELECT Speed, NetConnectionID FROM Win32_NetworkAdapter WHERE Index={int(red['Index'])}")), {})
    salida = {"adaptador": placa.get("NetConnectionID") or red["Description"], "mbps": round(int(placa.get("Speed") or 0) / 1e6)}
    for cual, tiempos in medidas.items():
        llegaron = sorted(t for t in tiempos if t is not None)
        salida[cual] = {"perdidos": round(100 * (1 - len(llegaron) / len(tiempos))), "de": len(tiempos), "ms": llegaron[len(llegaron) // 2] if llegaron else None}
    return salida


def conexion(cuantos=20):
    m = medir_conexion(cuantos)
    if not m:
        return [Hallazgo(GRAVE, "La PC no está conectada a ninguna red", "Revisa el cable o el Wi-Fi")]
    router, afuera = m.get("router"), m["afuera"]
    por = f"{m['adaptador']}" + (f", {m['mbps']} Mbps" if m["mbps"] else "")
    # Hay routers que no contestan estas pruebas: ahí no se puede separar de quién es el problema.
    se_sabe = router and router["perdidos"] < 100
    if afuera["perdidos"] == 100:
        return [Hallazgo(GRAVE, f"No hay internet{', aunque el router contesta' if se_sabe else ''} ({por})", "Reinicia el router y espera dos minutos. "
                         "Si sigue igual, llama a tu proveedor" if se_sabe else "Revisa el cable o el Wi-Fi, y reinicia el router")]
    hallados = []
    if se_sabe and router["perdidos"] >= 5:
        hallados.append(Hallazgo(ATENCION, f"Entre la PC y el router se pierde el {router['perdidos']} % de los datos ({por})",
                                 "Es de tu casa: prueba otro cable, otro puerto del router o acercarte si es Wi-Fi"))
    elif afuera["perdidos"] >= 5:
        que = f"Hacia internet se pierde el {afuera['perdidos']} % de los datos ({afuera['de']} pruebas)"
        hallados.append(Hallazgo(GRAVE if afuera["perdidos"] >= 15 else ATENCION, que + (", y hasta el router ninguno" if se_sabe and not router["perdidos"] else ""),
                                 "Tu red de casa está bien: el problema es del proveedor. Reinicia el router y, si sigue, reclama con este dato"
                                 if se_sabe else "Reinicia el router y vuelve a probar"))
    else:
        hallados.append(Hallazgo(BIEN, f"La conexión es estable: {afuera['ms']} ms hasta internet y {afuera['perdidos']} % de pérdida ({por})"))
    if afuera["ms"] and afuera["ms"] > 120:
        hallados.append(Hallazgo(ATENCION, f"Internet responde lento: {afuera['ms']} ms", "Mira si hay descargas o videos en otros aparatos de la casa"))
    if m["mbps"] == 100 and "wi-fi" not in m["adaptador"].lower():
        hallados.append(Hallazgo(BIEN, "El cable de red va a 100 Mbps", "Si contrataste más velocidad, el límite puede ser el cable o el puerto del router"))
    return hallados


# ---------- Todo junto ----------

AREAS = {"rendimiento": rendimiento, "discos": discos, "memoria": memoria, "errores": errores, "internet": conexion, "arranque": arranque,
         "servicios": servicios, "energia": energia, "pantallas": pantallas, "seguridad": seguridad}


def revisar(areas=tuple(AREAS)):
    """{área: [Hallazgo]}, todas a la vez. Si una no se pudo revisar, no aparece."""
    salida = {}

    def una(area):
        try:
            salida[area] = AREAS[area]()
        except Exception:
            pass  # las demás sirven igual
    hilos = [threading.Thread(target=una, args=(a,)) for a in areas]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    return {a: sorted(salida[a], key=lambda h: _ORDEN[h.nivel]) for a in areas if a in salida}
