"""La parte de adentro de Windows: consola, Registro, antivirus y controladores. Lo que cambia algo siempre espera el clic del usuario."""

import json
import os
import re
import time
import winreg
from pathlib import Path

from herramientas.base import FallaAjena, MalPedido, Resultado, entero, herramienta, servicios, si_no, texto, trabajo
from memoria import normal
from seguridad import consola as cons
from seguridad.permisos import Alcance, Bloqueo
from seguridad.registro import reversion
from windows import elevado, equipo, hijos

# ---------- Consola ----------


def _categoria_consola(comando, administrador=False, **_):
    r = cons.revisar(comando)
    if administrador or not r.consulta:
        return "consola"
    if not r.sale:
        return "informacion"
    return "internet_dudoso" if trabajo().privado else "internet"


def _vista_consola(comando, para_que="", administrador=False, minutos=2):
    r = cons.revisar(comando)
    return [r.texto, *(r.que_hace if not r.consulta else ("Solo consulta: no cambia nada",)), *([f"Lo quiere para: {para_que}"] if para_que else []),
            *(["Con permisos de administrador: después de tu clic, Windows te lo va a preguntar aparte"] if administrador else [])]


def _correr(corrida, minutos):
    t, dicho = trabajo(), ""
    with t.mientras(corrida.cortar):
        while not corrida.esperar(0.2):
            t.comprobar()
            if corrida.segundos > minutos * 60:
                corrida.cortar()
                corrida.esperar(3)
                raise RuntimeError(f"tardó más de {minutos} minutos y lo corté. Lo último que dijo: {corrida.salida[-600:]}")
            ultima = corrida.salida.rpartition("\n")[2][:160]
            if ultima and ultima != dicho:
                dicho = ultima
                t.emitir("salida", texto=dicho, comando="consola")
    t.comprobar()
    return corrida.codigo, corrida.salida


def como_administrador(guion, minutos=10):
    """(código, lo que dijo). Windows le pregunta al usuario antes de correrlo."""
    t = trabajo()
    t.emitir("salida", texto="Windows te está pidiendo permiso de administrador", comando="consola")
    try:
        return elevado.correr(cons.POWERSHELL, cons.codificado(guion), minutos, t.comprobar, lambda linea: t.emitir("salida", texto=linea[:160], comando="consola"))
    except elevado.NoQuiso as e:
        raise ValueError(f"{e}, así que no se hizo") from None


def _como_usuario(guion, minutos=2):
    orden, entorno = cons.orden(guion)
    return _correr(hijos.Corrida(orden, Path.home(), entorno, int(equipo.memoria()["total"] * 0.5 * 2**30)), minutos)


def _resumido(salida):
    salida = cons.legible(salida)
    if len(salida) <= 6000:
        return salida or "(no dijo nada)"
    return f"{salida[:2500]}\n[… se saltean {len(salida) - 6000} letras …]\n{salida[-3500:]}"


@herramienta(lambda comando, **_: "Consultando en la consola" if len(comando) > 60 or "\n" in comando else f"Ejecutando en la consola: {comando}",
             "Corre un comando de PowerShell en esta PC, para lo que no tiene una herramienta propia: consultar cualquier cosa de Windows, o repararla y "
             "configurarla. Lo que cambia algo se le muestra al usuario, que tiene que permitirlo. Escríbelo directo, sin abrir otra consola ni armar los "
             "valores con cuentas.", _categoria_consola, repetible=True, vista=_vista_consola,
             alcance=lambda comando, **_: [Alcance("comando", comando.strip(), "este comando", ofrecer=False)],
             comando=texto("El comando, por ejemplo Get-Service | Where-Object Status -eq Running", largo=3000),
             para_que=texto("Para qué hace falta, en palabras simples para el usuario", largo=200, opcional=True),
             administrador=si_no("true solo si no funciona sin permisos de administrador", opcional=True),
             minutos=entero("Cuánto puede tardar. Si no lo pones, 2", 1, 60, opcional=True))
def consola(comando, para_que="", administrador=False, minutos=2):
    cons.revisar(comando)
    empezo = time.monotonic()
    codigo, salida = como_administrador(comando.strip(), max(minutos, 5)) if administrador else _como_usuario(comando.strip(), minutos)
    if codigo:
        sin_permiso = re.search(r"acceso (?:denegado|no autorizado)|access is denied|administrador|elevat|0x80070005|error 740|requires? admin", salida, re.IGNORECASE)
        ayuda = ". Prueba con administrador en true" if sin_permiso and not administrador else ""
        raise FallaAjena(f"terminó con errores (código {codigo}){ayuda}. Dijo:\n{_resumido(salida)[-2500:]}", f"{comando.strip()[:80]} {' '.join(cons.legible(salida).split())[-120:]}")
    return Resultado(f"Terminó bien en {time.monotonic() - empezo:.0f} s. Dijo:\n{_resumido(salida)}", True, ajeno="la salida de un comando")


# ---------- Registro ----------

_RAICES = {"HKCU": winreg.HKEY_CURRENT_USER, "HKLM": winreg.HKEY_LOCAL_MACHINE, "HKCR": winreg.HKEY_CLASSES_ROOT, "HKU": winreg.HKEY_USERS}
_LARGAS = {"HKEY_CURRENT_USER": "HKCU", "HKEY_LOCAL_MACHINE": "HKLM", "HKEY_CLASSES_ROOT": "HKCR", "HKEY_USERS": "HKU"}
_TIPOS = {"texto": winreg.REG_SZ, "texto con variables": winreg.REG_EXPAND_SZ, "número": winreg.REG_DWORD, "número largo": winreg.REG_QWORD, "lista": winreg.REG_MULTI_SZ, "binario": winreg.REG_BINARY}
_NOMBRES = {v: k for k, v in _TIPOS.items()}
# Lo que protege Windows, sus contraseñas y lo que arranca antes que el usuario. No se toca ni con permiso.
_VEDADAS = re.compile(
    r"\\windows defender|\\microsoft antimalware|\\windows advanced threat|\\security center|\\sharedaccess\\|firewallpolicy|\\policies\\(?:system|explorer|microsoft)|\\policies\\?$|"
    r"\\control\\(?:lsa|securityproviders|session manager|safeboot|ci|deviceguard|minint)|\\winlogon|image file execution options|silentprocessexit|\\appcertdlls|appinit|\\wdigest|"
    r"^hklm\\(?:sam|security|bcd)|smartscreen|\\services\\(?:windefend|wdnissvc|wdfilter|wdboot|wscsvc|mpssvc|bfe|sense|securityhealthservice|sgrmbroker|eventlog)|"
    r"\\systemcertificates|\\cryptography\\|\\enterprisecertificates|\\active setup|terminal server|\\openssh|\.orion|\\jarvis", re.IGNORECASE)
_SE_ABRE_SOLO = re.compile(r"\\currentversion\\(?:run|runonce)\b|\\shell\\open\\command|\\explorer\\(?:shell folders|user shell folders)", re.IGNORECASE)


def _clave(dicha):
    r"""(raíz, resto) de «HKCU:\Software\X», «Equipo\HKEY_CURRENT_USER\Software\X» o parecidas."""
    partes = [p for p in re.sub(r"^(?:registry::|equipo\\|computer\\|mi pc\\)", "", dicha.strip().strip("\"'").replace("/", "\\"), flags=re.IGNORECASE).split("\\") if p]
    raiz = partes[0].upper().rstrip(":") if partes else ""
    raiz = _LARGAS.get(raiz, raiz)
    if raiz not in _RAICES or any(p in ("..", ".") for p in partes):
        raise MalPedido("la clave tiene que empezar con HKCU, HKLM, HKCR o HKU, por ejemplo HKCU\\Software\\Microsoft")
    return raiz, "\\".join(partes[1:])


def _valor(raiz, ruta, nombre):
    """(dato, tipo), o None si no está."""
    try:
        with winreg.OpenKey(_RAICES[raiz], ruta) as k:
            return winreg.QueryValueEx(k, nombre)
    except FileNotFoundError:
        return None


def _hay_en(raiz, ruta):
    """([(valor, dato, tipo)], [subclave]) de una clave."""
    with winreg.OpenKey(_RAICES[raiz], ruta) as k:
        claves, valores, _ = winreg.QueryInfoKey(k)
        return [winreg.EnumValue(k, i) for i in range(min(valores, 200))], [winreg.EnumKey(k, i) for i in range(min(claves, 400))]


def _dicho(v):
    if v is None:
        return "no está"
    dato, tipo = v
    return f"{dato.hex(' ')[:200] if isinstance(dato, bytes) else ', '.join(dato) if isinstance(dato, list) else dato} ({_NOMBRES.get(tipo, 'otro tipo')})"


@herramienta("Mirando el Registro: {clave}", "Muestra lo que hay en una clave del Registro de Windows: sus valores y sus subclaves.", "informacion", lee=True,
             clave=texto("Por ejemplo HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run", largo=400))
def ver_registro(clave):
    raiz, ruta = _clave(clave)
    try:
        valores, claves = _hay_en(raiz, ruta)
    except FileNotFoundError:
        raise ValueError("esa clave no existe") from None
    except PermissionError:
        raise ValueError("Windows no deja leer esa clave sin permisos de administrador") from None
    filas = [f"{n or '(predeterminado)'} = {_dicho((d, t))[:300]}" for n, d, t in valores[:60]]
    return Resultado(f"{raiz}\\{ruta}\nValores: {'; '.join(filas) or 'ninguno'}{f' (y {len(valores) - 60} más)' if len(valores) > 60 else ''}\n"
                     f"Subclaves: {', '.join(claves[:80]) or 'ninguna'}{f' (y {len(claves) - 80} más)' if len(claves) > 80 else ''}", ajeno="el Registro")


def _dato(dato, tipo):
    """Lo que pidió escribir, con su tipo de Windows."""
    if tipo in (winreg.REG_DWORD, winreg.REG_QWORD):
        try:
            n = int(dato.strip(), 0)
        except ValueError:
            raise MalPedido("ese valor guarda un número: escribe solo el número") from None
        if not 0 <= n < 2 ** (32 if tipo == winreg.REG_DWORD else 64):
            raise MalPedido("ese número no entra")
        return n
    if tipo == winreg.REG_MULTI_SZ:
        return [x.strip() for x in dato.splitlines() if x.strip()]
    if tipo == winreg.REG_BINARY:
        try:
            return bytes.fromhex(dato.replace(",", " "))
        except ValueError:
            raise MalPedido("los datos binarios se escriben como «01 a0 ff»") from None
    return dato


def _cambio(clave, nombre="", dato="", tipo="", quitar=False):
    """(raíz, ruta, nombre, lo de antes, lo de después)."""
    raiz, ruta = _clave(clave)
    if _VEDADAS.search(f"{raiz}\\{ruta}\\") or _VEDADAS.search(f"{raiz}\\{ruta}\\{nombre}"):
        raise Bloqueo("Esa parte del Registro protege a Windows o guarda sus contraseñas: no la toco")
    if raiz not in ("HKCU", "HKLM") or ruta.count("\\") < 1:
        raise MalPedido("solo cambio valores dentro de HKCU o HKLM, y no en las claves de arriba de todo")
    nombre = "" if normal(nombre) in ("(predeterminado)", "predeterminado", "(default)", "default") else nombre
    antes = _valor(raiz, ruta, nombre)
    if quitar:
        if antes is None:
            raise ValueError("ese valor no está")
        return raiz, ruta, nombre, antes, None
    como = _TIPOS[tipo] if tipo else antes[1] if antes and antes[1] in _NOMBRES else winreg.REG_DWORD if re.fullmatch(r"\d{1,9}|0x[\da-fA-F]{1,8}", dato.strip()) else winreg.REG_SZ
    return raiz, ruta, nombre, antes, (_dato(dato, como), como)


def _vista_registro(**args):
    raiz, ruta, nombre, antes, despues = _cambio(**args)
    return [f"Clave: {raiz}\\{ruta}", f"Valor: {nombre or '(predeterminado)'}", f"Ahora: {_dicho(antes)}", f"Queda: {_dicho(despues) if despues else 'sin ese valor'}",
            *(["Ojo: ahí se anota lo que Windows abre solo"] if _SE_ABRE_SOLO.search(f"\\{ruta}") else []),
            *(["Es de toda la PC: Windows te va a pedir permiso de administrador"] if raiz == "HKLM" else [])]


def _guion_registro(ruta, nombre, valor):
    """Lo mismo que hace winreg, para correrlo como administrador. Los datos van entre comillas que no interpretan nada."""
    q = cons.entre_comillas
    k = f"$k=[Microsoft.Win32.Registry]::LocalMachine.CreateSubKey({q(ruta)});"
    if valor is None:
        return k + f"$k.DeleteValue({q(nombre)});$k.Close()"
    dato, tipo = valor
    dicho = ({winreg.REG_DWORD: f"[int]{dato if not isinstance(dato, int) or dato < 2**31 else dato - 2**32}", winreg.REG_QWORD: f"[long]{dato if not isinstance(dato, int) or dato < 2**63 else dato - 2**64}"}.get(tipo)
             or (f"[string[]]@({','.join(map(q, dato))})" if tipo == winreg.REG_MULTI_SZ else f"[byte[]]@({','.join(map(str, dato))})" if tipo == winreg.REG_BINARY else q(dato)))
    como = {winreg.REG_SZ: "String", winreg.REG_EXPAND_SZ: "ExpandString", winreg.REG_DWORD: "DWord", winreg.REG_QWORD: "QWord", winreg.REG_MULTI_SZ: "MultiString", winreg.REG_BINARY: "Binary"}[tipo]
    return k + f"$k.SetValue({q(nombre)},{dicho},'{como}');$k.Close()"


def _escribir(raiz, ruta, nombre, valor):
    if raiz == "HKLM":
        codigo, salida = como_administrador(_guion_registro(ruta, nombre, valor), 2)
        if codigo:
            raise RuntimeError(f"Windows no lo dejó cambiar: {' '.join(salida.split())[-200:]}")
        return
    with winreg.CreateKeyEx(_RAICES[raiz], ruta, 0, winreg.KEY_SET_VALUE) as k:
        if valor is None:
            winreg.DeleteValue(k, nombre)
        else:
            winreg.SetValueEx(k, nombre, 0, valor[1], valor[0])


def _para_guardar(v):
    return v and [v[0].hex() if isinstance(v[0], bytes) else v[0], v[1]]


@reversion("registro_de_windows")
def _volver_registro(raiz, ruta, nombre, antes):
    if raiz == "HKLM":
        raise ValueError("para volver atrás un cambio de toda la PC, pídemelo en el chat: hace falta el permiso de administrador")
    _escribir(raiz, ruta, nombre, antes and (bytes.fromhex(antes[0]) if antes[1] == winreg.REG_BINARY else antes[0], antes[1]))
    return "El Registro quedó como estaba"


@herramienta(lambda clave, nombre, quitar, **_: f"{'Quitando' if quitar else 'Cambiando'} «{nombre or 'predeterminado'}» en el Registro",
             "Cambia, crea o quita un valor del Registro de Windows. El usuario ve cómo está y cómo quedaría, y tiene que permitirlo. Mira antes la clave con ver_registro.",
             "consola", repetible=True, vista=_vista_registro,
             clave=texto("Por ejemplo HKCU\\Control Panel\\Desktop", largo=400), nombre=texto("El valor. Vacío: el predeterminado", largo=200, opcional=True),
             dato=texto("Lo que tiene que quedar", largo=4000, opcional=True), tipo=texto("Solo si es nuevo", tuple(_TIPOS), opcional=True),
             quitar=si_no("true para quitar ese valor", opcional=True))
def cambiar_registro(clave, nombre="", dato="", tipo="", quitar=False):
    raiz, ruta, nombre, antes, despues = _cambio(clave, nombre, dato, tipo, quitar)
    _escribir(raiz, ruta, nombre, despues)
    quedo = _valor(raiz, ruta, nombre)
    return Resultado(f"{raiz}\\{ruta}, «{nombre or 'predeterminado'}»: antes {_dicho(antes)}, ahora {_dicho(quedo)}. Algunos cambios se notan recién al volver a iniciar sesión",
                     quedo == (tuple(despues) if despues else None),
                     {"con": "registro_de_windows", "raiz": raiz, "ruta": ruta, "nombre": nombre, "antes": _para_guardar(antes)} if raiz == "HKCU" else None)


# ---------- Antivirus ----------

_ESTADO_AV = ("$e=Get-MpComputerStatus;$t=@(Get-MpThreatDetection|Sort-Object InitialDetectionTime -Descending|Select-Object -First 8);$n=@{};Get-MpThreat|%{$n[$_.ThreatID]=$_.ThreatName};"
              "@{activo=$e.RealTimeProtectionEnabled;dias=$e.AntivirusSignatureAge;rapido=\"$($e.QuickScanEndTime)\";completo=\"$($e.FullScanEndTime)\";"
              "amenazas=@($t|%{@{cuando=\"$($_.InitialDetectionTime)\";que=\"$($n[$_.ThreatID])\";bien=$_.ActionSuccess;donde=\"$($_.Resources -join ', ')\"}})}|ConvertTo-Json -Depth 4 -Compress")


def _mpcmdrun():
    base = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft/Windows Defender/Platform"
    hay = sorted(base.glob("*/MpCmdRun.exe"), key=lambda p: [int(x) for x in re.findall(r"\d+", p.parent.name)])
    exe = hay[-1] if hay else Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender/MpCmdRun.exe"
    if not exe.is_file():
        raise ValueError("no encuentro el antivirus de Windows: puede que uses otro")
    return str(exe)


@herramienta(lambda que, ruta: {"analizar": f"Buscando virus{f' en {Path(ruta).name}' if ruta else ' en la PC'}", "actualizar": "Actualizando el antivirus", "abrir": "Abriendo Seguridad de Windows"}.get(
    que, "Mirando el antivirus"),
             "El antivirus de Windows: ver cómo está y qué encontró, buscar virus en la PC o en un archivo, o actualizarlo. No se puede apagar desde acá.", "informacion", repetible=True,
             que=texto("Qué hacer", ["estado", "analizar", "actualizar", "abrir"]), ruta=texto("Solo para analizar una carpeta o un archivo. Vacío: análisis rápido de la PC", opcional=True))
def antivirus(que, ruta=""):
    if que == "abrir":
        os.startfile("windowsdefender:")
        return Resultado("Abrí Seguridad de Windows", True)
    if que == "estado":
        codigo, salida = _como_usuario(_ESTADO_AV)
        if codigo:
            raise ValueError("el antivirus de Windows no contesta: puede que uses otro")
        d = json.loads(salida)
        amenazas = "; ".join(f"{a['cuando']}: {a['que'] or 'amenaza'} en {a['donde'][:160]} ({'resuelta' if a['bien'] else 'SIN resolver'})" for a in d["amenazas"])
        return (f"Protección en tiempo real {'encendida' if d['activo'] else 'APAGADA'}. Definiciones de hace {d['dias']} días. Último análisis rápido: {d['rapido'] or 'nunca'}. "
                f"Completo: {d['completo'] or 'nunca'}. Lo que encontró: {amenazas or 'nada'}")
    if que == "actualizar":
        args = ["-SignatureUpdate"]
    elif ruta:
        from herramientas.archivos import _ubicar
        args = ["-Scan", "-ScanType", "3", "-File", str(_ubicar(ruta))]
    else:
        args = ["-Scan", "-ScanType", "1"]
    codigo, salida = _correr(hijos.Corrida([_mpcmdrun(), *args], Path.home()), 45)
    if que == "actualizar":
        if codigo:
            raise FallaAjena(f"no se pudo actualizar (código {codigo}): {' '.join(salida.split())[-300:]}", "actualizar definiciones Windows Defender error")
        return Resultado("El antivirus quedó con las definiciones más nuevas", True)
    if codigo not in (0, 2):
        raise FallaAjena(f"el análisis no terminó (código {codigo}): {' '.join(salida.split())[-300:]}", "MpCmdRun scan error")
    limpio = codigo == 0
    return Resultado("No encontró ninguna amenaza" if limpio else f"Encontró algo: {' '.join(salida.split())[-900:]}", True)


# ---------- Controladores ----------

_CLASES = {"DISPLAY": "Placa de video", "NET": "Red", "MEDIA": "Sonido", "BLUETOOTH": "Bluetooth", "SCSIADAPTER": "Discos", "HDC": "Discos", "PRINTER": "Impresora", "CAMERA": "Cámara", "MONITOR": "Monitor"}
_BUSCAR = ("$s=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher();$s.ServerSelection=2;$r=$s.Search(\"IsInstalled=0 and Type='Driver'\");"
           "ConvertTo-Json -Compress -InputObject @($r.Updates|%{@{id=$_.Identity.UpdateID;titulo=$_.Title;clase=\"$($_.DriverClass)\";marca=\"$($_.DriverProvider)\";fecha=$(if($_.DriverVerDate){$_.DriverVerDate.ToString('yyyy-MM-dd')});"
           "mb=[math]::Round($_.MaxDownloadSize/1MB,1)}})")
_INSTALAR = ("$ErrorActionPreference='Stop';try{{Checkpoint-Computer -Description 'Antes de un controlador (ORION)' -RestorePointType DEVICE_DRIVER_INSTALL;'Punto de restauración creado'}}catch{{'Sin punto de restauración: '+$_}};"
             "$m=New-Object -ComObject Microsoft.Update.Session;$s=$m.CreateUpdateSearcher();$s.ServerSelection=2;$r=$s.Search(\"UpdateID='{id}'\");if($r.Updates.Count -ne 1){{throw 'ya no está disponible'}};"
             "$c=New-Object -ComObject Microsoft.Update.UpdateColl;[void]$c.Add($r.Updates.Item(0));if(!$r.Updates.Item(0).EulaAccepted){{$r.Updates.Item(0).AcceptEula()}};"
             "'Descargando';$d=$m.CreateUpdateDownloader();$d.Updates=$c;if($d.Download().ResultCode -ne 2){{throw 'no se pudo descargar'}};"
             "'Instalando';$i=$m.CreateUpdateInstaller();$i.Updates=$c;$q=$i.Install();'Resultado '+$q.ResultCode+' Reiniciar '+$q.RebootRequired;if($q.ResultCode -ne 2){{exit 1}}")


def _instalados():
    from windows.salud import _wmi
    vistos = {}
    for d in _wmi("SELECT DeviceClass, DeviceName, DriverVersion, DriverDate, DriverProviderName FROM Win32_PnPSignedDriver"):
        if d["DeviceClass"] in _CLASES and d["DeviceName"]:
            vistos[d["DeviceName"]] = (_CLASES[d["DeviceClass"]], d["DriverVersion"] or "?", (d["DriverDate"] or "")[:8], d["DriverProviderName"] or "?")
    malos = _wmi("SELECT Name, ConfigManagerErrorCode FROM Win32_PnPEntity WHERE ConfigManagerErrorCode <> 0")
    return vistos, [f"{m['Name'] or 'un dispositivo sin nombre'} (código {m['ConfigManagerErrorCode']})" for m in malos if m["ConfigManagerErrorCode"] not in (22, 45)]


def _ofrecido(cual):
    hay = servicios.memoria.meta("controladores_ofrecidos") or []
    elegidos = [x for x in hay if normal(cual) in normal(x["titulo"]) or cual == x["id"]]
    if len(elegidos) != 1:
        raise MalPedido("primero usa que=buscar, y pide instalar uno de esa lista con su nombre completo")
    return elegidos[0]


@herramienta(lambda que, cual: {"buscar": "Buscando controladores nuevos", "instalar": f"Instalando el controlador {cual}"}.get(que, "Mirando los controladores"),
             "Los controladores de la PC: ver qué versión tiene cada uno y cuáles fallan, buscar si Windows Update tiene otros más nuevos, o instalar uno de los que encontró.",
             lambda que, cual="": "instalar" if que == "instalar" else "internet" if que == "buscar" else "informacion", repetible=True,
             vista=lambda que, cual="": [f"Controlador: {(x := _ofrecido(cual))['titulo']}", f"De {x['marca'] or 'Windows Update'}, {x['fecha'] or 'sin fecha'}, {x['mb']} MB",
                                         "Lo trae Windows Update, el servicio oficial. Antes se crea un punto de restauración", "Windows te va a pedir permiso de administrador"],
             que=texto("Qué hacer", ["ver", "buscar", "instalar"]), cual=texto("Solo para instalar: el nombre que dio buscar", largo=300, opcional=True))
def controladores(que, cual=""):
    if que == "ver":
        vistos, malos = _instalados()
        filas = [f"- {clase}: {n}, versión {v}, del {f[6:8]}/{f[4:6]}/{f[:4]}, de {de}" for n, (clase, v, f, de) in sorted(vistos.items(), key=lambda x: x[1])]
        return f"Dispositivos con problemas: {', '.join(malos) or 'ninguno'}\n" + "\n".join(filas[:40])
    if que == "buscar":
        codigo, salida = _como_usuario(_BUSCAR, 5)
        if codigo:
            raise FallaAjena(f"Windows Update no contestó: {' '.join(salida.split())[-300:]}", "Windows Update error al buscar controladores")
        hay = [x for x in json.loads(salida or "[]") if x]
        servicios.memoria.meta("controladores_ofrecidos", hay)
        return Resultado("Windows Update ofrece: " + "; ".join(f"«{x['titulo']}» ({x['fecha']}, {x['mb']} MB)" for x in hay) if hay else
                         "Windows Update no ofrece ningún controlador más nuevo. Los de la placa de video conviene mirarlos en la página de su marca", ajeno="Windows Update", publico=True)
    x = _ofrecido(cual)
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", x["id"]):
        raise ValueError("ese controlador no se puede identificar")
    codigo, salida = como_administrador(_INSTALAR.format(id=x["id"]), 40)
    if codigo:
        raise FallaAjena(f"no se instaló: {' '.join(salida.split())[-400:]}", f"instalar controlador {x['titulo']} Windows Update error")
    return Resultado(f"Quedó instalado «{x['titulo']}»." + (" Hay que reiniciar para que empiece a usarse" if "Reiniciar True" in salida else ""), True)
