"""Control de Windows: sus ajustes de todos los días, sus actualizaciones, y desinstalar, cerrar a la fuerza, liberar lugar, copiar y guardar capturas."""

import json
import os
import re
import time
from pathlib import Path

from herramientas import administracion, archivos, graficos
from herramientas.base import FallaAjena, MalPedido, Resultado, herramienta, servicios, si_no, texto, trabajo
from memoria import normal
from seguridad import consola as cons
from seguridad.permisos import Alcance, Bloqueo
from seguridad.registro import reversion
from windows import abrir as abridor, captura, carpetas, credenciales, equipo, imagenes, preferencias, salud, ventanas
from windows.preferencias import AJUSTES

# ---------- Ver ----------

_MAS_PARA_VER = {"programas instalados": "appsfeatures", "red": "network-status", "servicios": ""}
_TITULOS = {**{n: a.titulo for n, a in AJUSTES.items()}, "programas instalados": "los programas instalados", "red": "la red", "servicios": "los servicios", "servicio": "un servicio"}


@herramienta(lambda que, **_: f"Mirando {_TITULOS.get(que, que)}",
             "Muestra cómo está un ajuste de Windows y qué se puede elegir: tema, fondo, brillo, resolución, por dónde suena, energía, lo que se abre con Windows, impresora… También los "
             "programas instalados y los datos de la red.", "informacion", lee=True, que=texto("Qué mirar", [*AJUSTES, *_MAS_PARA_VER]),
             buscar=texto("De los programas o servicios: cuál. De una pantalla: su número", largo=80, opcional=True), abrir=si_no("true para abrirle esa página de la Configuración", opcional=True))
def ver_windows(que, buscar="", abrir=False):
    abierta = ""
    if abrir and not trabajo().simulado:
        abridor.configuracion(AJUSTES[que].pagina if que in AJUSTES else _MAS_PARA_VER[que])
        abierta = " Ahí te abrí esa página de la Configuración."
    if que == "programas instalados":
        hay = [x for x in preferencias.instalados() if normal(buscar) in normal(f"{x['nombre']} {x['de']}")]
        hay = sorted(hay, key=lambda x: -x["mb"]) if not buscar else hay
        filas = [f"- {x['nombre']} {x['version']}, de {x['de'] or '?'}" + (f", {x['mb']} MB" if x["mb"] else "") for x in hay[:60]]
        return Resultado(f"{len(hay)} programas{f' con «{buscar}»' * bool(buscar)}:\n" + "\n".join(filas) + abierta, ajeno="los programas instalados")
    if que == "red":
        return Resultado(("\n".join(preferencias.red()) or "No hay ninguna conexión de red andando") + abierta)
    if que == "servicios":
        return Resultado("\n".join(h.que for h in salud.servicios(buscar)) + abierta)
    a = AJUSTES[que]
    if que == "inicio" and not buscar:
        hay = salud.al_inicio()
        return Resultado("Se abren con Windows: " + (", ".join(x["programa"] for x in hay if x["activo"]) or "ninguno") + ". Deshabilitados: " +
                         (", ".join(x["programa"] for x in hay if not x["activo"]) or "ninguno") + abierta)
    opciones = list(a.opciones(buscar)) if a.opciones else [f"del {a.medida[0]} al {a.medida[1]}{a.medida[2]}"] if a.medida else ["cualquier imagen"]
    return Resultado(f"{a.titulo[:1].upper()}{a.titulo[1:]}: {preferencias.en_palabras(que, a.leer(buscar), buscar)}. Se puede elegir: {', '.join(opciones[:30])}{abierta}")


# ---------- Cambiar ----------

_SERVICIO = {"iniciar": "Start-Service -Name {}", "detener": "Stop-Service -Name {} -Force", "reiniciar": "Restart-Service -Name {} -Force", "automatico": "Set-Service -Name {} -StartupType Automatic",
             "manual": "Set-Service -Name {} -StartupType Manual", "desactivado": "Set-Service -Name {} -StartupType Disabled"}
_A_PRUEBA = {"resolucion", "frecuencia del monitor", "pantallas"}  # si la pantalla queda negra, vuelve sola


def _servicio(cual, a):
    """(nombre, título, comando) de lo que pide hacer con un servicio."""
    hecho = next((x for x, p in (("reiniciar", "reinici"), ("desactivado", "desactiv|deshabilit"), ("detener", "deten|par[aeo]|fren|apag"), ("automatico", "automat"), ("manual", "manual"),
                                 ("iniciar", "inici|arranc|prend|encend|enciend")) if re.search(rf"\b(?:{p})", normal(a))), None)
    if not hecho:
        raise MalPedido(f"con un servicio se puede: {', '.join(_SERVICIO)}")
    dicho = normal(cual).strip()
    hay = [s for s in salud._wmi("SELECT Name, DisplayName FROM Win32_Service") if dicho and dicho in (normal(s["Name"]), normal(s["DisplayName"]))]
    if len(hay) != 1:
        raise MalPedido("di cuál es con su nombre exacto. Míralo con ver_windows, en servicios")
    comando = _SERVICIO[hecho].format(cons.entre_comillas(hay[0]["Name"]))
    cons.revisar(comando)  # los que protegen a Windows no se tocan
    return hay[0]["Name"], hay[0]["DisplayName"], comando


def _de_toda_la_pc(que, cual):
    return que == "inicio" and preferencias.al_inicio(cual)["donde"] == "pc"


def _categoria(que, a="", cual=""):
    return "consola" if que == "servicio" or _de_toda_la_pc(que, cual) else "ajustes"


def _que_poner(que, a, cual):
    if que == "fondo de pantalla":
        p = archivos._ubicar(a)
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif", ".tif", ".tiff"):
            raise MalPedido("el fondo tiene que ser una imagen: jpg, png, bmp o webp")
        return str(p)
    return preferencias.valor_de(que, a, cual)


def _vista(que, a="", cual=""):
    if que == "servicio":
        nombre, titulo, comando = _servicio(cual, a)
        return [f"Servicio: {titulo} ({nombre})", f"Comando: {comando}", "Windows te va a pedir permiso de administrador"]
    v = _que_poner(que, a, cual)
    antes, de = AJUSTES[que].leer(cual), f"{preferencias.al_inicio(cual)['programa']}: " if que == "inicio" else ""
    return [f"{_TITULOS[que][:1].upper()}{_TITULOS[que][1:]}", f"{de}{preferencias.en_palabras(que, antes, cual)} → {preferencias.en_palabras(que, v, cual)}",
            *(["Vale para todos los usuarios: Windows te va a pedir permiso de administrador"] if _de_toda_la_pc(que, cual) else [])]


@reversion("ajuste_de_windows")
def _volver(que, cual, valor):
    AJUSTES[que].dejar(valor, cual)
    return f"{_TITULOS[que][:1].upper()}{_TITULOS[que][1:]} quedó como estaba: {preferencias.en_palabras(que, valor, cual)}"


def _para_fondo(ruta):
    """Windows no sabe usar cualquier formato de fondo: los demás se pasan a PNG."""
    p = Path(ruta)
    if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".bmp"):
        return ruta
    ancho, alto = imagenes.medidas(p)
    destino = archivos._libre(carpetas.personales()["Imágenes"] / f"{p.stem}.png")
    imagenes.guardar_como(p, destino, ancho, alto)
    return str(destino)


@herramienta(lambda que, a, **_: f"Cambiando {_TITULOS.get(que, que)}{f' a {a}' if a and len(a) < 40 and que != 'fondo de pantalla' else ''}",
             "Cambia un ajuste de Windows: modo oscuro o claro, fondo de pantalla, brillo, resolución, frecuencia del monitor, por dónde suena, micrófono, Wi-Fi, Bluetooth, energía, qué se abre con "
             "Windows, impresora, velocidad del mouse, o un servicio.", _categoria, repetible=True, vista=_vista,
             que=texto("Qué cambiar", [*AJUSTES, "servicio"]),
             a=texto("Cómo tiene que quedar: oscuro, 70, 1920x1080, 144, auriculares, apagado, 10 minutos, nunca, la ruta de la imagen. De un servicio: iniciar, detener, reiniciar", largo=300),
             cual=texto("De inicio o servicio: su nombre. De una pantalla: su número", largo=120, opcional=True))
def cambiar_windows(que, a, cual=""):
    if que == "servicio":
        nombre, titulo, comando = _servicio(cual, a)
        codigo, salida = administracion.como_administrador(comando, 3)
        if codigo:
            raise FallaAjena(f"Windows no pudo: {' '.join(salida.split())[-300:]}", f"servicio {nombre} no se puede {a} error")
        s = salud._wmi(f"SELECT State, StartMode FROM Win32_Service WHERE Name='{nombre}'")
        estado = f"{salud._ESTADOS.get(s[0]['State'], s[0]['State'])}, inicio {salud._INICIOS.get(s[0]['StartMode'], s[0]['StartMode'])}" if s else "cambiado"
        return Resultado(f"El servicio {titulo} quedó {estado}", bool(s), dicho=f"Listo, el servicio {titulo} quedó {estado}.")
    ajuste, valor, antes = AJUSTES[que], _que_poner(que, a, cual), None
    try:
        antes = ajuste.leer(cual)
    except ValueError:
        if que not in ("salida de sonido", "microfono"):  # si no hay ninguno puesto, igual se puede elegir
            raise
    titulo, queda = f"{ajuste.titulo[:1].upper()}{ajuste.titulo[1:]}", preferencias.en_palabras(que, valor, cual)
    if antes == valor:
        return Resultado(f"{titulo} ya estaba así: {queda}", True, dicho=f"{titulo} ya estaba así: {queda}.")
    if que == "fondo de pantalla":
        valor = _para_fondo(valor)
    if _de_toda_la_pc(que, cual):
        x = preferencias.al_inicio(cual)
        codigo, salida = administracion.como_administrador(administracion._guion_registro(preferencias.ruta_de_inicio(x), x["nombre"], (preferencias.marca_de_inicio(valor), 3)), 2)
        if codigo:
            raise RuntimeError(f"Windows no lo dejó cambiar: {' '.join(salida.split())[-200:]}")
        antes = None  # para deshacerlo hace falta otra vez el permiso de administrador
    else:
        ajuste.dejar(valor, cual)
    if que in _A_PRUEBA and antes is not None and not servicios.permisos.preguntar(
            "¿Se ve bien?", [f"{titulo}: {queda}", "Si no contestas, en 15 segundos vuelve a como estaba"], trabajo(), 15):
        ajuste.dejar(antes, cual)
        vuelto = preferencias.en_palabras(que, antes, cual)
        return Resultado(f"No confirmó que se vea bien, así que volvió a {vuelto}", True, dicho=f"Como no me confirmaste que se ve bien, lo dejé como estaba: {vuelto}.")
    quedo = ajuste.leer(cual)
    bien = all(abs(quedo[m] - v) <= 3 for m, v in valor.items() if m in quedo) if que == "brillo" else normal(str(quedo)) == normal(str(valor))
    return Resultado(f"{titulo}: {preferencias.en_palabras(que, quedo, cual)}" + (f" (antes {preferencias.en_palabras(que, antes, cual)})" if antes is not None else ""), bien,
                     {"con": "ajuste_de_windows", "que": que, "cual": cual, "valor": antes} if antes is not None else None, dicho=f"Listo. {titulo}: {preferencias.en_palabras(que, quedo, cual)}.")


# ---------- Cerrar a la fuerza ----------

_DE_WINDOWS = set("""system registry smss.exe csrss.exe wininit.exe winlogon.exe services.exe lsass.exe lsaiso.exe svchost.exe fontdrvhost.exe dwm.exe sihost.exe conhost.exe
    runtimebroker.exe msmpeng.exe nissrv.exe mpdefendercoreservice.exe securityhealthservice.exe securityhealthsystray.exe smartscreen.exe wudfhost.exe dllhost.exe taskhostw.exe ctfmon.exe""".split()) | {
    "memory compression", "secure system", "system idle process", "[system process]"}


def _los_de(nombre):
    """({pid: exe}, cómo se llama) de los procesos de ese programa."""
    dicho, suyos, como = normal(nombre).removesuffix(".exe").strip(), {}, nombre
    todos, mios = equipo.procesos(), set(equipo.familia(os.getpid()))
    exactos = any(normal(exe).removesuffix(".exe") == dicho for exe in todos.values())
    for pid, exe in todos.items():
        ruta = ventanas.ruta_de(pid)
        titulo = ventanas.nombre_de(ruta) if ruta else ""
        if normal(exe).removesuffix(".exe") == dicho or not exactos and dicho and (dicho == normal(titulo) or len(dicho) > 3 and dicho in normal(titulo)):
            suyos[pid], como = exe, titulo or exe
    if not suyos:
        raise ValueError(f"no hay ningún proceso que se llame «{nombre}»")
    if mios & set(suyos):
        raise MalPedido("ese proceso eres tú. Para cerrarte usa cerrar_orion")
    if any(exe.lower() in _DE_WINDOWS for exe in suyos.values()):
        raise Bloqueo(f"{como} es parte de Windows: cerrarlo a la fuerza lo cuelga o lo deja sin protección")
    return suyos, como


def _vista_terminar(nombre):
    suyos, como = _los_de(nombre)
    return [f"{como}: {len(suyos)} proceso{'s' * (len(suyos) > 1)}, {round(equipo.ram_de(*suyos) / 2**20)} MB de memoria", "Se cierra de golpe: lo que no esté guardado se pierde",
            *(["Es el escritorio: desaparece un momento y vuelve solo"] if "explorer.exe" in map(str.lower, suyos.values()) else [])]


@herramienta("Cerrando a la fuerza {nombre}", "Cierra a la fuerza un programa que no responde o un proceso que no tiene ventana. Si se puede cerrar normalmente, usa cerrar_programa.", "cerrar",
             vista=_vista_terminar, alcance=lambda nombre: [Alcance("programa", next(iter(_los_de(nombre)[0].values())).lower(), f"en {nombre}")],
             nombre=texto("El programa, o el nombre de su proceso: discord.exe", largo=120))
def terminar_proceso(nombre):
    suyos, como = _los_de(nombre)
    quedan = preferencias.terminar(list(suyos))
    if len(quedan) == len(suyos):
        raise ValueError(f"Windows no dejó cerrar {como}: puede ser de administrador")
    return Resultado(f"{como} quedó cerrado" if not quedan else f"Cerré {len(suyos) - len(quedan)} procesos de {como} y quedaron {len(quedan)}", not quedan, dicho=f"Listo, cerré {como}." if not quedan else "")


# ---------- Desinstalar ----------

def _uno_instalado(nombre):
    dicho, hay = normal(nombre).strip(), preferencias.instalados()
    for sirve in (lambda n: n == dicho, lambda n: n.startswith(dicho), lambda n: all(p in n for p in dicho.split())):
        suyos = [x for x in hay if dicho and sirve(normal(x["nombre"]))]
        if len(suyos) == 1:
            if normal(suyos[0]["nombre"]) == "orion":
                raise MalPedido("ese programa eres tú. Dile que para sacarte vaya a Configuración, Aplicaciones, ORION, Desinstalar")
            return suyos[0]
        if suyos:
            raise MalPedido(f"hay varios: {', '.join(x['nombre'] for x in suyos[:8])}. Pregúntale cuál o usa el nombre completo")
    raise ValueError(f"no hay ningún programa instalado que se llame «{nombre}»")


def _vista_desinstalar(nombre):
    x = _uno_instalado(nombre)
    return [f"Desinstalar {x['nombre']} {x['version']}", f"De {x['de'] or 'quien lo hizo no lo dice'}" + (f", ocupa {x['mb']} MB" if x["mb"] else ""),
            "Algunos programas borran también sus datos", "Si hace falta, Windows te va a pedir permiso de administrador"]


@herramienta("Desinstalando {nombre}", "Desinstala un programa de la PC.", "instalar", vista=_vista_desinstalar, nombre=texto("El programa, como sale en ver_windows", largo=160))
def desinstalar_programa(nombre):
    from herramientas import programas
    x, codigo, salida = _uno_instalado(nombre), 1, ""
    try:
        codigo, salida = programas._winget("uninstall", "--name", x["nombre"], "--exact", "--silent", "--accept-source-agreements", espera=600)
    except (RuntimeError, OSError):  # sin winget queda el desinstalador del propio programa
        pass
    programas._apps = None
    if not preferencias.sigue_instalado(x):
        return Resultado(f"{x['nombre']} quedó desinstalado", True, dicho=f"Listo, desinstalé {x['nombre']}.")
    if trabajo().simulado:
        return Resultado(f"{x['nombre']} se desinstalaría", True)
    abridor.configuracion("appsfeatures")
    raise FallaAjena(f"{x['nombre']} no se dejó desinstalar solo{f' (código {codigo & 0xFFFFFFFF:#x})' if codigo else ''}. Le abrí la lista de aplicaciones de Windows: ahí tiene que tocar "
                     f"{x['nombre']} y Desinstalar", f"desinstalar {x['nombre']} no se puede Windows 10")


# ---------- Liberar lugar ----------

_QUE_LIBERA = {"todo": ("papelera", "temporales"), "papelera": ("papelera",), "temporales": ("temporales",)}


@herramienta(lambda que: {"papelera": "Vaciando la Papelera", "temporales": "Borrando archivos temporales"}.get(que, "Liberando espacio"),
             "Libera lugar en el disco: vacía la Papelera y borra los archivos temporales que ya no se usan.", "borrar",
             vista=lambda que: [*(f"{'Papelera' if n == 'papelera' else 'Temporales de hace más de un día'}: {c} archivos, {archivos._tamano(b)}" for n, (c, b) in preferencias.se_puede_liberar().items()
                                  if n in _QUE_LIBERA[que]), "Se borran para siempre: esto no se puede deshacer"], que=texto("Qué borrar", list(_QUE_LIBERA)))
def liberar_espacio(que):
    antes = preferencias.se_puede_liberar()
    for n in _QUE_LIBERA[que]:
        preferencias.liberar(n, trabajo().comprobar)
    despues = preferencias.se_puede_liberar()
    libre = sum(antes[n][1] - despues[n][1] for n in _QUE_LIBERA[que])
    quedan = sum(despues[n][0] for n in _QUE_LIBERA[que])
    return Resultado(f"Se liberaron {archivos._tamano(max(0, libre))}. {f'Quedaron {quedan} archivos, que otros programas están usando.' if quedan else ''}", True,
                     dicho=f"Listo, liberé {archivos._tamano(max(0, libre)).replace('.', ',')}.")


# ---------- Actualizaciones ----------

_BUSCAR = ("$s=(New-Object -ComObject Microsoft.Update.Session).CreateUpdateSearcher();$r=$s.Search(\"IsInstalled=0 and IsHidden=0 and Type='Software'\");"
           "ConvertTo-Json -Compress -InputObject @($r.Updates|%{@{titulo=$_.Title;mb=[math]::Round($_.MaxDownloadSize/1MB);opcional=!$_.AutoSelectOnWebSites}})")
_INSTALAR = ("$ErrorActionPreference='Stop';$m=New-Object -ComObject Microsoft.Update.Session;$r=$m.CreateUpdateSearcher().Search(\"IsInstalled=0 and IsHidden=0 and Type='Software'\");"
             "$c=New-Object -ComObject Microsoft.Update.UpdateColl;$r.Updates|?{$_.AutoSelectOnWebSites}|%{if(!$_.EulaAccepted){$_.AcceptEula()};[void]$c.Add($_)};if(!$c.Count){'NADA';exit 0};"
             "'Descargando '+$c.Count;$d=$m.CreateUpdateDownloader();$d.Updates=$c;[void]$d.Download();'Instalando';$i=$m.CreateUpdateInstaller();$i.Updates=$c;$q=$i.Install();"
             "for($n=0;$n -lt $c.Count;$n++){'RESULTADO '+$q.GetUpdateResult($n).ResultCode+' '+$c.Item($n).Title};'REINICIAR '+$q.RebootRequired")


def _hay_nuevas():
    codigo, salida = administracion._como_usuario(_BUSCAR, 6)
    if codigo:
        raise FallaAjena(f"Windows Update no contestó: {' '.join(salida.split())[-300:]}", "Windows Update error al buscar actualizaciones")
    return [x for x in json.loads(salida or "[]") if x]


@herramienta(lambda instalar=False: "Instalando las actualizaciones de Windows" if instalar else "Buscando actualizaciones de Windows",
             "Busca las actualizaciones que ofrece Windows Update, o las instala.", lambda instalar=False: "instalar" if instalar else "internet", repetible=True,
             vista=lambda instalar=False: [*(f"{x['titulo']} ({x['mb']} MB)" for x in _hay_nuevas() if not x["opcional"]), "Las trae Windows Update, el servicio oficial",
                                           "Windows te va a pedir permiso de administrador, y puede hacer falta reiniciar"],
             instalar=si_no("true para instalarlas", opcional=True))
def actualizar_windows(instalar=False):
    if not instalar:
        hay = _hay_nuevas()
        importantes, otras = [x["titulo"] for x in hay if not x["opcional"]], [x["titulo"] for x in hay if x["opcional"]]
        return Resultado(f"Para instalar: {'; '.join(importantes) or 'ninguna, Windows está al día'}." + (f" Opcionales: {'; '.join(otras)}." if otras else ""), ajeno="Windows Update", publico=True)
    codigo, salida = administracion.como_administrador(_INSTALAR, 60)
    if "NADA" in salida:
        return Resultado("Windows ya está al día", True, dicho="Windows ya está al día.")
    hechas = re.findall(r"RESULTADO (\d) (.+)", salida)
    malas = [t.strip() for n, t in hechas if n not in ("2", "3")]
    if codigo or not hechas or malas:
        raise FallaAjena(f"no se instalaron: {'; '.join(malas) or ' '.join(salida.split())[-300:]}", f"Windows Update error al instalar {malas[0][:80] if malas else ''}")
    reinicia = " Hay que reiniciar para terminar." * ("REINICIAR True" in salida)
    return Resultado(f"Se instalaron {len(hechas)}: {'; '.join(t.strip() for _, t in hechas)}.{reinicia}", True, dicho=f"Listo, instalé {len(hechas)} actualizaciones.{reinicia}")


# ---------- Portapapeles y capturas ----------

@herramienta(lambda copiar="": "Copiando al portapapeles" if copiar else "Mirando el portapapeles", "Lee el texto que el usuario copió, o copia uno para que lo pegue donde quiera.",
             lambda copiar="": "controles" if copiar else "leer", repetible=True, copiar=texto("El texto que hay que copiar. Vacío: leer lo que ya está copiado", largo=20000, opcional=True))
def portapapeles(copiar=""):
    if copiar:
        preferencias.copiar(copiar)
        return Resultado(f"Quedó copiado: {copiar[:80]}", normal(preferencias.portapapeles()) == normal(copiar), dicho="Listo, ya lo puedes pegar.")
    hay = credenciales.tapar(preferencias.portapapeles())
    return Resultado(hay[:12000] or "No hay ningún texto copiado", ajeno="el portapapeles")


@herramienta(lambda que="", **_: f"Guardando una captura de {que or 'la pantalla'}", "Guarda una captura de la pantalla o de una ventana como imagen. Para saber qué se ve en ella usa mirar_pantalla.", "pantalla",
             repetible=True, que=texto("Un número de monitor o el nombre de una ventana. Vacío: el monitor principal", largo=120, opcional=True), nombre=texto("Cómo llamar al archivo", largo=80, opcional=True))
def guardar_captura(que="", nombre=""):
    numero = re.fullmatch(r"(?:(?:el |la )?(?:monitor|pantalla) ?)?(\d)", normal(que).strip())
    if numero or not que or normal(que).strip() in ("pantalla", "la pantalla", "monitor", "monitor principal", "principal"):
        foto, de = captura.de_monitor(int(numero[1]) if numero else None, 8000), "la pantalla"
    else:
        v = ventanas.buscar(que)
        foto, de = captura.de_ventana(v.id, 8000), v.programa
    carpeta = carpetas.personales()["Imágenes"] / "ORION"
    carpeta.mkdir(parents=True, exist_ok=True)
    limpio = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nombre).split())[:80] or f"Captura {time.strftime('%Y-%m-%d %H.%M.%S')}"
    p = archivos._libre(carpeta / f"{limpio.removesuffix('.png')}.png")
    p.write_bytes(foto.png)
    graficos.mostrar(p.stem, foto.png, "image/png", ruta=str(p))
    return Resultado(f"Captura de {de} guardada en {p} ({foto.ancho}x{foto.alto})", p.is_file(), {"con": "a_papelera", "rutas": [str(p)]},
                     dicho=f"Listo, guardé la captura en Imágenes, en la carpeta ORION, como «{p.name}».")
