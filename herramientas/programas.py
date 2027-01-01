"""Abrir, ordenar, usar y cerrar programas."""

import contextlib
import difflib
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from cerebro import decision
from herramientas import base
from herramientas.base import FallaAjena, MalPedido, Resultado, entero, herramienta, lista, lo_dijo_el_usuario, texto, trabajo, servicios
from memoria import normal, raices
from seguridad.permisos import Alcance, Bloqueo
from seguridad.registro import reversion
from web.paginas import pide_robot
from windows import abrir, captura, controles, entrada, reproductor, ventanas

# ---------- Qué se puede tocar ----------

_CONSOLAS = {"ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS", "VirtualConsoleClass", "mintty", "PuTTY"}
# Para lo de estas hay herramientas propias, que muestran exactamente qué van a hacer.
_MEJOR = {"regedit.exe": "para ver o cambiar el Registro usa ver_registro o cambiar_registro, no su ventana", "mmc.exe": "para administrar Windows usa consola, no esa ventana",
          "sechealthui.exe": "para el antivirus usa antivirus. Apagarlo no se puede"}
_NUNCA = {
    "consent.exe": "los permisos de administrador",
    "credentialuibroker.exe": "un pedido de contraseña", "lockapp.exe": "la pantalla de bloqueo",
    "keepass.exe": "un gestor de contraseñas", "keepassxc.exe": "un gestor de contraseñas",
    "1password.exe": "un gestor de contraseñas", "bitwarden.exe": "un gestor de contraseñas",
    "claude.exe": "otro asistente con permisos propios"}
_CON_CONSOLA = {"code.exe", "cursor.exe", "devenv.exe", "idea64.exe", "pycharm64.exe", "sublime_text.exe"}
NAVEGADORES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe"}
_AJENOS = NAVEGADORES | set(
    "outlook.exe olk.exe thunderbird.exe discord.exe whatsapp.exe whatsapp.root.exe telegram.exe slack.exe "
    "teams.exe ms-teams.exe signal.exe acrobat.exe acrord32.exe winword.exe".split())
_BANCOS = re.compile(r"\b(banco|bank|banking|santander|galicia|bbva|macro|brubank|uala|mercado ?pago|"
                     r"paypal|binance|coinbase|wallet|billetera|afip|arca|anses|mi argentina)\b")
# Lo que dice un botón cuenta qué va a pasar al pulsarlo.
_BOTONES = [
    ("comunicacion", re.compile(
        r"\b(enviar|mandar|publicar|postear|compartir|comentar|responder|reenviar|invitar|llamar|send|"
        r"post|publish|share|reply|call|comprar|pagar|abonar|pedir|donar|transferir|suscribir\w*|reservar|"
        r"finalizar compra|confirmar|buy|pay|checkout|order|subscribe|purchase|aceptar? (y|todo|los)|"
        r"acepto|agree|accept all|autorizar|authorize|firmar|iniciar sesion|log ?in|sign ?(in|up)|registr\w+)\b")),
    ("borrar", re.compile(
        r"\b(eliminar|borrar|vaciar|descartar|no guardar|formatear|restablecer|delete|remove|discard|"
        r"don.?t save|erase|empty|reset)\b")),
    ("instalar", re.compile(r"\b(instalar|desinstalar|install|uninstall|actualizar|update)\b")),
    ("sistema", re.compile(r"\b(apagar|reiniciar|cerrar sesion|desactivar|shut ?down|restart|sign out|disable)\b")),
]


def revisar_ventana(v):
    """La categoría de permiso para usar esa ventana. Bloquea las que nunca se tocan."""
    if v.exe in _NUNCA:
        raise Bloqueo(f"No uso {_NUNCA[v.exe]}")
    if v.exe in _MEJOR or ventanas._clase(v.id) in _CONSOLAS:
        raise MalPedido(_MEJOR.get(v.exe, "en la ventana de una consola no se escribe: para correr un comando usa consola, que se lo muestra antes al usuario"))
    if v.exe == "explorer.exe" and normal(v.titulo) in ("ejecutar", "run"):
        raise Bloqueo("No uso el cuadro Ejecutar de Windows")
    if ventanas.con_mas_permisos(v.id):
        raise Bloqueo(f"{v.programa} corre como administrador, y Windows no deja que otro programa lo use: esa parte te toca a ti")
    if ventanas.es_juego(v):
        if ventanas.compite(v):
            raise Bloqueo("No juego contra otras personas: que un programa mueva el mouse cuenta como trampa, y te pueden cerrar la cuenta. Sí puedo mover, minimizar o cerrar el juego")
        return "juegos"
    if es_sensible(v):
        return "sensible"
    return "sistema" if v.exe in _CON_CONSOLA else "controles"


def es_sensible(v):
    return bool(_BANCOS.search(normal(v.titulo)))


def categoria_de_boton(nombre):
    """Si lo que dice el botón tiene consecuencias, la categoría que corresponde; si no, None."""
    return next((categoria for categoria, patron in _BOTONES if patron.search(normal(nombre))), None)


_PERSONA = re.compile(r"no (?:soy|eres|sos) un robot|not a robot|(?:eres|soy|are) (?:a )?human|captcha|verifica\w* que (?:eres|sos) (?:una persona|human)")


def de_una_persona(nombre):
    """Lo que comprueba que hay una persona del otro lado lo tiene que hacer una persona."""
    if _PERSONA.search(normal(nombre)):
        raise MalPedido("eso comprueba que hay una persona, y le toca al usuario: pídeselo con pedir_ayuda y después sigue")


def alcance(ventana="", programa="", nombre="", **_):
    """El programa sobre el que actúa, para las reglas de permisos."""
    if nombre:
        n, app_id = buscar_app(nombre)
        exe = re.search(r"([^\\]+\.exe)$", app_id, re.IGNORECASE)
        return [Alcance("programa", exe[1].lower() if exe else normal(n) + ".exe", f"para {n}")]
    v = ventanas.buscar(ventana or programa)
    return [Alcance("programa", v.exe, f"en {v.programa}")]


def ajeno(v):
    """De dónde sale el contenido de esa ventana, si no lo escribió el usuario."""
    quien = f"la ventana «{v.titulo[:60]}»"
    trabajo().datos["leyo"] = quien  # diga lo que diga, y sea del programa que sea, no es un pedido del usuario
    return quien if v.exe in _AJENOS else ""


# ---------- Abrir ----------

_apps = None
_miradas = 0.0  # cuándo se armó la lista
_armando = threading.Lock()


def _lista_apps():
    global _apps, _miradas
    if _apps is None:
        with _armando:  # si ya la está armando otro, se espera esa
            if _apps is None:
                propios = abrir.sueltos(servicios.ajustes["programas.propios"]) if hasattr(servicios, "ajustes") else []
                _apps, _miradas = [*propios, *abrir.instalados()], time.monotonic()  # los que sumó él, primero: si se llaman igual, habla de esos
    return _apps


def preparar():
    """Arma la lista de antemano, para que el primer «abrí…» no la espere."""
    try:
        _lista_apps()
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # se arma cuando haga falta


def olvidar():
    """Cambió la lista de los que sumó el usuario."""
    global _apps
    _apps = None


def nombres():
    """Los de todos los programas instalados."""
    return {n for n, _ in _lista_apps()}


def es_programa(nombre):
    """Si hay un programa instalado que se llama así, tal cual."""
    return normal(nombre) in {normal(n) for n, _ in _lista_apps()}


def buscar_app(nombre):
    """Devuelve (nombre, id) de la app instalada más parecida."""
    global _apps
    for intento in range(2):
        buscado, apps = normal(nombre), {}
        for n, i in _lista_apps():
            apps.setdefault(normal(n), (n, i))
        if buscado in apps:
            return apps[buscado]
        parciales = [n for n in apps if buscado and buscado in n and "desinstal" not in n
                     and "uninstall" not in n and (buscado, n) != ("word", "wordpad")]  # empiezan igual, y no es ese
        if parciales:
            return apps[min(parciales, key=len)]
        parecidas = difflib.get_close_matches(buscado, list(apps), 1, 0.75)
        if parecidas:
            return apps[parecidas[0]]
        if time.monotonic() - _miradas < 20:
            break
        _apps = None  # quizá se instaló después de armar la lista
    raise ValueError(f"no encontré ningún programa llamado {nombre}")


# Cómo se los llama, o cómo los escribe el oído cuando se los dice en inglés.
_APODOS = {apodo: suyos for suyos, apodos in {
    ("brave",): "breiv breif breib breve brei brey breyb bravo braves", ("discord",): "discor discort diskor", ("google chrome", "chrome"): "crom cromo cron chrom croum",
    ("whatsapp",): "wasap guasap wasa watsap wpp whatsap", ("spotify",): "espotifai espotify spotifai espotifi", ("steam",): "estim stim esteam istim", ("claude",): "clod clot cloud claud cloude",
    ("chatgpt",): "gpt chatgepete", ("microsoft edge",): "ech etch", ("visual studio code",): "vscode visualcode visual codigo", ("explorador de archivos", "explorador de windows"): "misarchivos explorador exploradordearchivos",
    ("simbolo del sistema",): "cmd", ("microsoft store",): "tienda latienda", ("herramienta recortes",): "recortes", ("msi app player", "bluestacks", "ldplayer"): "emulador bluestack",
    ("obs studio",): "obs", ("bloc de notas",): "bloc notepad", ("administrador de tareas",): "taskmanager"}.items() for apodo in apodos.split()}
_MARCAS = set("microsoft google mozilla el la los las".split())
_ACCESORIO = re.compile(r"\b(?:uninstall\w*|desinstal\w*|help|ayuda|manuals?|docs|support|reporter|readme)\b")


def _sin_marca(nombre):
    palabras = re.sub(r"\(.*?\)|[^\w\s]", " ", normal(nombre)).split()
    while len(palabras) > 1 and palabras[0] in _MARCAS:
        palabras = palabras[1:]
    return palabras


def _el_que_dice(dicho, hay):
    """De esos nombres, el que quiso decir, si no hay ninguna duda: el mismo, su apodo, o cómo empieza («explorador», «calcu»…)."""
    n, por_nombre = normal(dicho).strip(), {}
    for x in hay:
        por_nombre.setdefault(normal(x), x)
    if n in por_nombre:
        return por_nombre[n]
    palabras, junto = _sin_marca(n), re.sub(r"\W", "", n)
    if len(junto) < 2:
        return None
    limpios = {x: _sin_marca(x) for x in por_nombre.values()}
    iguales = [x for x, suyas in limpios.items() if suyas == palabras or "".join(suyas) == junto]
    if iguales:
        return iguales[0]
    for suyo in _APODOS.get(junto, ()):
        if suyo in por_nombre or (hallado := next((x for x, s in limpios.items() if s == _sin_marca(suyo)), None)):
            return por_nombre.get(suyo) or hallado
    empiezan = [x for x, suyas in limpios.items() if len(junto) > 2 and palabras and suyas[:len(palabras)] == palabras and not _ACCESORIO.search(normal(x))]
    return empiezan[0] if len(empiezan) == 1 else None


def _letras_de_mas(a, b):
    """Cuántas letras hay que cambiar, sumar, sacar o dar vuelta para pasar de uno al otro."""
    antes, fila = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        antes, previa, fila = fila, antes, [i]
        for j, y in enumerate(b, 1):
            fila.append(min(antes[j] + 1, fila[-1] + 1, antes[j - 1] + (x != y)))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                fila[j] = min(fila[j], previa[j - 2] + 1)
    return fila[-1]


def _mal_escrito(dicho, hay):
    """«Discrod», «administardor de tareas»: una letra cambiada, o dos si es largo, y uno solo que se le parezca."""
    n = " ".join(_sin_marca(dicho))
    if len(n) < 6:
        return None
    cerca = {x for x in hay if not _ACCESORIO.search(normal(x)) and _letras_de_mas(n, " ".join(_sin_marca(x))) <= (2 if len(n) > 11 else 1)}
    return cerca.pop() if len(cerca) == 1 else None


def cual(dicho):
    """Cómo se llama el programa instalado que nombró, si no hay dudas. Si no, None."""
    try:
        hay = [n for n, _ in _lista_apps()]
        return _el_que_dice(dicho, hay) or _mal_escrito(dicho, hay)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


_ORDEN_SOLA = re.compile(r"\W*(?:(?:orion|jarvis|che|me|podes|puedes)\W+)*(?:abr(?:i|e|is|ir|ime)|cerr(?:a|ar|ame)|cierra|minimiza|maximiza)\s+(?:el |la )?([^,]{2,40}?)\W*")


def cual_orden(texto):
    """Si es una orden entera sobre un programa que está: no hay nada más que esperar."""
    m = _ORDEN_SOLA.fullmatch(normal(texto))
    return bool(m) and " y " not in m[1] and bool(cual_abierto(m[1]) or cual(m[1]))


def abiertos():
    """Los programas que tienen una ventana abierta, el que se usó último primero."""
    return list(dict.fromkeys(v.programa for v in ventanas.ventanas() if v.id not in ventanas.propias))


def en_un_titulo(nombre):
    """Si alguna ventana lo nombra: puede ser ese, con otro nombre de programa."""
    return any(normal(nombre) in normal(v.titulo) for v in ventanas.ventanas() if v.id not in ventanas.propias)


_TAMBIEN = {"explorador de windows": ("explorador de archivos",)}  # otros nombres con que se lo nombra, para cuando lo oye mal


def cual_abierto(dicho):
    """El programa abierto que nombró, si no hay dudas: también si lo oyó parecido, que entre pocos no se confunde."""
    hay = [v for v in ventanas.ventanas() if v.id not in ventanas.propias]
    n, suyos = normal(dicho).strip(), list(dict.fromkeys(v.programa for v in hay))
    directo = next((v.programa for v in hay if n in (normal(v.programa), normal(v.titulo), v.exe.removesuffix(".exe")) or ventanas.es_de(n, v.programa, v.exe)), None) or _el_que_dice(dicho, suyos)
    if directo or len(n) < 4:
        return directo
    puntos = sorted(((max(difflib.SequenceMatcher(None, decision._suena(n), decision._suena(y)).ratio() for y in (x, *_TAMBIEN.get(normal(x), ()))), x) for x in suyos), reverse=True)[:2]
    return puntos[0][1] if puntos and puntos[0][0] >= 0.8 and (not puntos[1:] or puntos[1][0] < puntos[0][0] - 0.1) else None


def esperar_ventana(antes, coincide, segundos=10):
    """La ventana nueva, o la que pasó al frente, después de abrir algo. None si no aparece."""
    conocidas, adelante = {v.id for v in antes}, next((v.id for v in antes if v.activa), None)
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        trabajo().dormir(0.15)
        abiertas = ventanas.ventanas()
        for v in abiertas:
            if coincide(v) and (v.id not in conocidas or (v.activa and v.id != adelante)):
                return v
        if time.monotonic() > limite - segundos / 2:  # algunas cambian de título recién al cargar
            nuevas = [v for v in abiertas if v.id not in conocidas or (v.activa and coincide(v))]
            if nuevas:
                return nuevas[0]
    return None


@reversion("cerrar_ventana")
def _cerrar_la_que_abri(id, titulo):
    v = next((v for v in ventanas.ventanas() if v.id == id), None)
    if v is None:
        return "Ya estaba cerrado"
    if not ventanas.cerrar(v.id):
        raise RuntimeError(f"{titulo} no se cerró: puede estar preguntando si guardar cambios")
    return f"Cerré {titulo}"


def sin_abrir_para_cerrar():
    if decision.solo_cerrar(trabajo().pedido):
        raise MalPedido("el usuario pidió cerrar, no abrir. Usa cerrar_programa y, si no está abierto, díselo")


# De estos, «abrir» es tener una ventana nueva: en la que ya está puede haber algo del usuario sin terminar.
_DE_A_VARIAS = {"notepad.exe", "mspaint.exe", "explorer.exe", "winword.exe", "excel.exe", "powerpnt.exe", "wordpad.exe", "cmd.exe", "powershell.exe", "windowsterminal.exe", "python.exe"}
_OTRA_MAS = re.compile(r"\b(?:otr[oa]|nuev[oa]|segund[oa])\b")


@herramienta("Abriendo {nombre}", "Abre un programa instalado en la PC, o lo trae al frente si ya está abierto.",
             "abrir", manos=True, alcance=alcance, nombrado=lambda nombre: lo_dijo_el_usuario(buscar_app(nombre)[0], 1),
             nombre=texto("Nombre del programa, por ejemplo Spotify o Bloc de notas"))
def abrir_programa(nombre):
    sin_abrir_para_cerrar()
    n, app_id = buscar_app(nombre)
    antes = ventanas.ventanas()
    ya = None if _OTRA_MAS.search(normal(trabajo().pedido)) else next(
        (v for v in antes if v.exe not in _DE_A_VARIAS and (normal(v.programa) == normal(n) or ventanas.es_de(n, v.programa, v.exe))), None)
    if ya and ventanas.activar(ya.id):  # no hace falta pedírselo a Windows ni esperar a que aparezca nada
        return Resultado(f"{n} ya estaba abierto: lo traje al frente", True)

    def es(v):
        return normal(n) in normal(f"{v.programa} {v.titulo}")
    abrir.programa(app_id)
    v = esperar_ventana(antes, es)
    if v and v.id not in {x.id for x in antes}:
        return Resultado(f"{n} abierto: {v}, en el monitor {v.monitor}", True,
                         {"con": "cerrar_ventana", "id": v.id, "titulo": v.titulo})
    if v or any(es(x) for x in ventanas.ventanas()):
        return Resultado(f"{n} ya estaba abierto{': lo traje al frente' if v else ''}", True)
    return Resultado(f"Le pedí a Windows que abra {n}, pero todavía no veo su ventana", False)


# ---------- Mirar y ordenar ----------

@herramienta("Mirando qué hay abierto",
             "Lista las ventanas abiertas, en qué monitor está cada una, cuál está activa y qué monitores hay.",
             "ventanas", lee=True)
def ver_abiertos():
    filas = [f"- {v}: monitor {v.monitor}, {v.estado}{', activa' * v.activa}" for v in ventanas.ventanas()]
    return ("Monitores: " + "; ".join(map(str, ventanas.monitores()))
            + "\nVentanas, de la más reciente a la más vieja:\n" + ("\n".join(filas[:40]) or "ninguna"))


@reversion("ventana")
def _volver_ventana(id, lugar):
    ventanas.volver_a(id, lugar)
    return "Ventana como estaba"


_TODAS = re.compile(r"tod[oa]s?(?: las ventanas)?|las ventanas")
_escondidas = set()  # las que minimizó la última vez que le pidieron el escritorio


@reversion("ventanas")
def _volver_todas(lugares):
    hay = {v.id for v in ventanas.ventanas()}
    for id, lugar in lugares:
        if id in hay:
            ventanas.volver_a(id, lugar)
    return "Ventanas como estaban"


def _acomodar_todas(accion):
    global _escondidas
    if accion not in ("minimizar", "restaurar"):
        raise MalPedido("todas a la vez solo se pueden minimizar o restaurar. Para otra cosa, acomódalas de a una")
    hay = ventanas.ventanas()
    abajo = {v.id for v in hay if v.estado == "minimizada"}
    cuales = [v for v in hay if v.id not in abajo] if accion == "minimizar" else [v for v in reversed(hay) if v.id in (abajo & _escondidas or abajo)]
    lugares, quedan = [], []
    for v in cuales:
        trabajo().comprobar()
        antes = ventanas.lugar_de(v.id)
        try:
            bien = ventanas.acomodar(v.id, accion, None)
            lugares.append([v.id, antes])
        except (OSError, RuntimeError, ValueError):  # de un programa de administrador, o se cerró justo
            bien = False
        quedan += [] if bien else [v.programa]
    _escondidas = {id for id, _ in lugares} if accion == "minimizar" else set()
    menos = f", menos {', '.join(dict.fromkeys(quedan))}" if quedan else ""
    dicho = "Ya estaba así." if not cuales else f"Listo, estás en el escritorio{menos}." if accion == "minimizar" else f"Listo, ahí están de nuevo{menos}."
    return Resultado(f"{accion} todas: {len(lugares)} ventanas{menos}", not quedan, {"con": "ventanas", "lugares": lugares} if lugares else None, dicho=dicho)


_HABLA_DE_VARIAS = re.compile(r"\b(?:tod[oa]s?|menos|salvo|excepto|otr[oa]s? (?:ventanas?|programas?)|demas|resto|ventanas|programas|ordena\w*|acomoda\w*)\b")


def _que_sea_la_que_nombro(v):
    """El usuario dijo «Chrome», que está abierto, y el modelo iba a mover Discord."""
    t = trabajo()
    pide = normal(t.pedido)
    if t.origen != "charla" or t.paso_fijo or _HABLA_DE_VARIAS.search(pide):
        return
    dichas = [x for x in ventanas.ventanas() if any(len(p) > 3 and re.search(rf"\b{re.escape(p)}\b", pide) for p in normal(x.programa).split() if p not in _DE_VARIOS)]
    if dichas and v.id not in {x.id for x in dichas} and not raices(v.titulo) & (raices(pide) - _DE_CUALQUIERA):
        raise MalPedido(f"el usuario habló de {dichas[0].programa}, no de {v.programa}: hazlo con ventana «{dichas[0].programa}»")


_DE_VARIOS = {"microsoft", "google", "windows", "para", "desktop", "studio", "monitor"}


_ACOMODANDO = {"activar": "Trayendo {} al frente", "minimizar": "Minimizando {}", "maximizar": "Maximizando {}", "restaurar": "Restaurando {}",
               "izquierda": "Poniendo {} a la izquierda", "derecha": "Poniendo {} a la derecha", "arriba": "Poniendo {} arriba", "abajo": "Poniendo {} abajo",
               "arriba izquierda": "Poniendo {} arriba a la izquierda", "arriba derecha": "Poniendo {} arriba a la derecha",
               "abajo izquierda": "Poniendo {} abajo a la izquierda", "abajo derecha": "Poniendo {} abajo a la derecha", "centro": "Poniendo {} en el centro"}


def _acomodando(ventana, accion, monitor):
    cual = "la ventana de adelante" if ventana == "activa" else "todas las ventanas" if _TODAS.fullmatch(normal(str(ventana))) else ventana
    if accion == "mover":
        return f"Pasando {cual} al {f'monitor {monitor}' if monitor else 'otro monitor'}"
    return _ACOMODANDO.get(accion, "Acomodando {}").replace("{}", cual) + (f" en el monitor {monitor}" if monitor else "")


@herramienta(_acomodando,
             "Mueve una ventana: la activa, minimiza, maximiza, restaura, la pone en una mitad o esquina, o "
             "la pasa a otro monitor.", "ventanas", manos=True, repetible=True,
             alcance=lambda ventana, **_: [] if _TODAS.fullmatch(normal(ventana)) else alcance(ventana=ventana),
             ventana=texto("Programa o título. «activa» es la que está adelante, y «todas», para minimizar o restaurar todo"),
             accion=texto("Qué hacer. Para solo cambiar de monitor, «mover»", ventanas.ACCIONES),
             monitor=entero("Número de monitor. Si no lo pidió, no lo pongas", 1, 16, opcional=True))
def acomodar_ventana(ventana, accion, monitor=None):
    if _TODAS.fullmatch(normal(ventana)):
        return _acomodar_todas(accion)
    v = ventanas.buscar(ventana)
    _que_sea_la_que_nombro(v)
    if accion == "mover" and monitor is None:
        otros = [m.numero for m in ventanas.monitores() if m.numero != v.monitor]
        if not otros:
            raise ValueError("hay un solo monitor")
        monitor = otros[0]
    antes = ventanas.lugar_de(v.id)
    quedo = ventanas.acomodar(v.id, accion, monitor)
    ahora = ventanas.ventana(v.id)
    return Resultado(f"{v}: {accion}. Quedó {ahora.estado} en el monitor {ahora.monitor}", bool(quedo),
                     {"con": "ventana", "id": v.id, "lugar": antes})


_TODOS = re.compile(r"tod[oa]s?\b.*?(?:\b(?:menos|excepto|salvo)\s+(.+))?")
_DE_CUALQUIERA = raices("abrir cerrar minimizar maximizar mover pasar poner ventana pestaña programa aplicación monitor pantalla")


def nombradas(vs):
    """De esas ventanas, las que tienen en el título lo que dijo el usuario: «la de YouTube», «el que tiene las compras»."""
    t = base._trabajo.get(None)
    dichas = raices(t.pedido) - _DE_CUALQUIERA if t else set()
    puntos = [len(dichas & (raices(v.titulo) - raices(v.programa))) for v in vs]
    return [v for v, n in zip(vs, puntos) if n and n == max(puntos)]


# Con dos ventanas del mismo programa: la que nombró el usuario y, si no nombró ninguna, la última que usó.
ventanas.elegir = lambda iguales: (nombradas(iguales) or iguales)[0]


_LA_QUE_SE_VE = re.compile(r"(?:(?:la|esa|esta) )?(?:pestana|solapa)(?: (?:activa|actual|abierta|de adelante))?")
_UNA_PESTANA = re.compile(r"^(?:(?:la|una|esa) )?(?:pestana|solapa) (?:de|del|con|que dice)? ?(?:la |el )?|(?: (?:en|de|del) (?:el )?(?:navegador|chrome|brave|edge|firefox|opera))$")


def _en_una_pestana(nombre):
    """(ventana, pestaña) si eso está abierto adentro de un navegador, y no como programa."""
    t = base._trabajo.get(None)
    pide, vistas = normal(nombre), t.datos.setdefault("pestanas_vistas", {}) if t else {}
    if pide in vistas and time.monotonic() - vistas[pide][0] < 5:
        return vistas[pide][1]
    buscado, abiertas = _UNA_PESTANA.sub("", pide), [v for v in ventanas.ventanas() if v.id not in ventanas.propias]
    hallada = None
    entera = None if t and re.search(r"\bventana\b", normal(t.pedido)) else next((v for v in abiertas if v.exe in NAVEGADORES and pide == normal(v.titulo)), None)
    if entera or _LA_QUE_SE_VE.fullmatch(pide):  # el título de la ventana de un navegador es el de la pestaña que se ve: cerrarla no es cerrar las demás
        v = entera or next((v for v in abiertas if v.exe in NAVEGADORES and v.estado != "minimizada"), None)
        with contextlib.suppress(controles.Error):
            hallada = next(((v, p) for p in controles.pestanas(v.id) if p.activa), None) if v else None
    elif buscado and not _TODOS.fullmatch(buscado) and (buscado != pide or not any(buscado in normal(f"{v.programa} {v.exe}") or ventanas.es_de(buscado, v.programa, v.exe) for v in abiertas)):
        for v in abiertas:
            if v.exe not in NAVEGADORES or hallada:
                continue
            try:
                suyas = controles.pestanas(v.id)
                hallada = next(((v, p) for p in suyas if all(x in normal(p.nombre) for x in buscado.split())), None) or next(
                    ((v, p) for p in suyas if p.activa and buscado.replace(" ", "") in controles.sitio(v.id).replace("-", "")), None)
            except controles.Error:
                pass  # se cerró, o no contesta
    vistas[pide] = time.monotonic(), hallada
    return hallada


def en_pestana(que):
    """Si eso está en una pestaña de un navegador."""
    return bool(_en_una_pestana(f"pestaña de {que}"))


_UNA_BUSQUEDA = re.compile(r" - (?:Buscar con Google|Búsqueda de Google|Google Search|Pesquisa Google)\b")


def viendo_una_pagina():
    """Si lo que tiene adelante el usuario es un navegador."""
    v = next((v for v in ventanas.ventanas() if v.id not in ventanas.propias and v.estado != "minimizada"), None)
    return bool(v) and v.exe in NAVEGADORES


def con_youtube():
    """La ventana donde se está viendo YouTube, la de más adelante. None si no hay. Firefox no muestra sus botones igual que los otros."""
    return next((v for v in ventanas.ventanas() if v.exe in NAVEGADORES - {"firefox.exe"} and v.estado != "minimizada" and reproductor.es_youtube(v.titulo)), None)


def con_resultados():
    """El navegador que tiene adelante, si muestra una lista para elegir: YouTube o una búsqueda de Google."""
    v = next((v for v in ventanas.ventanas() if v.exe in NAVEGADORES - {"firefox.exe"} and v.estado != "minimizada"), None)
    return v if v and (reproductor.es_youtube(v.titulo) or _UNA_BUSQUEDA.search(v.titulo)) else None


def abierto(nombre):
    """Si es justo el nombre de un programa abierto, o de lo que hay en una pestaña."""
    n = normal(nombre)
    return any(n in (normal(v.programa), v.exe.removesuffix(".exe")) or ventanas.es_de(n, v.programa, v.exe) for v in ventanas.ventanas()) or bool(_en_una_pestana(nombre))


def _las_de(nombre, abiertas):
    """Con el nombre de un programa, todas sus ventanas, o solo las que nombró el usuario; con un título, esa."""
    v = ventanas.buscar(nombre)
    if normal(nombre) not in normal(f"{v.programa} {v.exe}"):
        return [v]
    suyas = [x for x in abiertas if x.exe == v.exe]
    return nombradas(suyas) or suyas or [v]


def _a_cerrar(programa, menos=()):
    abiertas = [v for v in ventanas.ventanas() if v.id not in ventanas.propias]
    todos = _TODOS.fullmatch(normal(programa))
    if not todos:
        return _las_de(programa, abiertas)
    quedan = {v.id for v in abiertas if v.exe in _NUNCA}
    for nombre in [*menos, *re.split(r"\s*,\s*|\s+y\s+", todos[1] or "")]:
        try:
            quedan |= {v.id for v in _las_de(nombre, abiertas)} if nombre else set()
        except ValueError:
            if en := _en_una_pestana(nombre):  # está adentro de ese navegador: queda abierto
                quedan.add(en[0].id)
                continue
            raise ValueError(f"«{nombre}» no está abierto. Si está bien escrito, llama de nuevo sin ponerlo en «menos»") from None
    elegidas = [v for v in abiertas if v.id not in quedan]
    if not elegidas:
        raise ValueError("no queda ninguna ventana para cerrar")
    return elegidas


def _vista_cierre(programa, menos=()):
    if en := _en_una_pestana(programa):
        return [f"Cerrar la pestaña «{en[1].nombre[:80]}» de {en[0].programa}"]
    return [f"Cerrar {x}" for x in _a_cerrar(programa, menos)] + ["Si hay algo sin guardar, el programa te lo va a preguntar"]


def _categoria_cierre(programa, menos=()):
    for v in () if _en_una_pestana(programa) else _a_cerrar(programa, menos):
        if v.exe in _NUNCA and v.exe != "claude.exe":
            raise Bloqueo(f"No cierro {_NUNCA[v.exe]}")
    return "cerrar"


def _alcance_cierre(programa, menos=()):
    en = _en_una_pestana(programa)
    return [Alcance("programa", exe, f"en {nombre}") for exe, nombre in {v.exe: v.programa for v in ([en[0]] if en else _a_cerrar(programa, menos))}.items()]


@herramienta("Cerrando {programa}", "Cierra un programa abierto, como si tocaras la X, o una sola pestaña de un navegador. Con «todos», cierra todo lo que está abierto, menos lo que digas.",
             _categoria_cierre, manos=True, vista=_vista_cierre, alcance=_alcance_cierre,
             programa=texto("El programa, el título de una sola ventana, lo que hay en una pestaña, como YouTube, o «todos»"),
             menos=lista("Solo con «todos»: los que tienen que quedar abiertos", opcional=True))
def cerrar_programa(programa, menos=()):
    if en := _en_una_pestana(programa):
        v, p = en
        trabajo().datos.pop("pestanas_vistas", None)
        if not controles.cerrar_pestana(v.id, p):
            raise FallaAjena(f"la pestaña «{p.nombre[:80]}» de {v.programa} sigue abierta: puede estar preguntando algo antes de cerrarse",
                             f"no se cierra una pestaña de {v.programa}")
        return Resultado(f"Cerré la pestaña «{p.nombre[:80]}» de {v.programa}. El navegador sigue abierto", True, dicho=f"Listo, cerré esa pestaña de {v.programa}.")
    cerradas, siguen, mandan = [], [], []
    trabajo().comprobar()
    elegidas = _a_cerrar(programa, menos)
    with ThreadPoolExecutor(min(8, len(elegidas))) as todas:  # a la vez: una que pregunta si guardar no hace esperar a las demás
        for v, cerro in zip(elegidas, list(todas.map(lambda v: ventanas.cerrar(v.id), elegidas))):
            (cerradas if cerro else mandan if ventanas.con_mas_permisos(v.id) else siguen).append(str(v))
    dicho = f"Cerré {', '.join(cerradas)}. " * bool(cerradas)
    if mandan:
        dicho += (f"{', '.join(mandan)} {'corren' if mandan[1:] else 'corre'} como administrador, y Windows no deja que otro programa "
                  f"{'los cierre: eso' if mandan[1:] else 'lo cierre: eso'} le toca al usuario. ")
    if siguen:
        que = "cerrar todas sus pestañas" if all(v.exe in NAVEGADORES for v in elegidas) else "guardar los cambios"
        dicho += (f"{', '.join(siguen)} {'siguen abiertos: seguramente están' if siguen[1:] else 'sigue abierto: seguramente está'} preguntando si {que}"
                  ". Eso lo decide el usuario")
    if not cerradas:  # no se cerró nada: que no quede como hecho. Ya se sabe por qué: no hay nada que buscar en internet
        raise FallaAjena(dicho.strip(), "")
    todas_ya = not siguen and not mandan
    return Resultado(dicho.strip(), todas_ya, dicho="Listo, ya está cerrado." if todas_ya and not cerradas[1:] else "")


# ---------- Usar ----------

def _elegir(ventana, control):
    v = ventanas.buscar(ventana)
    categoria = revisar_ventana(v)
    m = re.fullmatch(r"\[?(\d+)\]?", control.strip())
    vistos = trabajo().datos.get("controles", {}).get(v.id, [])
    if m and 0 < int(m[1]) <= len(vistos):
        return v, vistos[int(m[1]) - 1], categoria
    return v, controles.encontrar(v.id, control), categoria


def _centro(c):
    return (c.area[0] + c.area[2]) // 2, (c.area[1] + c.area[3]) // 2


def _categoria_control(ventana, control, accion, texto=""):
    v, c, categoria = _elegir(ventana, control)
    if accion in ("pulsar", "doble clic", "marcar"):
        de_una_persona(c.nombre)
        sin_insistir(v, *_centro(c))
        if categoria == "controles":
            return categoria_de_boton(c.nombre) or categoria
    return categoria


def _vista_control(ventana, control, accion, texto=""):
    v, c, _ = _elegir(ventana, control)
    return [f"Ventana: {v}", f"{accion.capitalize()}: {c}"] + ([f"Texto: {texto}"] if texto else [])


@herramienta("Mirando los controles de {ventana}",
             "Lista los botones, campos y opciones de una ventana, numerados. Úsala antes de usar_control.",
             lambda ventana, buscar="": "sensible" if es_sensible(ventanas.buscar(ventana)) else "pantalla", alcance=alcance,
             lee=True, ventana=texto("Programa o título. «activa» es la que está adelante"),
             buscar=texto("Solo los que contengan estas palabras", opcional=True))
def ver_controles(ventana, buscar=""):
    v = ventanas.buscar(ventana)
    if v.estado == "minimizada":
        raise ValueError(f"{v} está minimizada: primero actívala con acomodar_ventana")
    hallados, total = controles.leer(v.id, buscar)
    trabajo().datos.setdefault("controles", {})[v.id] = hallados
    filas = "\n".join(f"[{n}] {c}" for n, c in enumerate(hallados, 1))
    resto = f"\n({total - len(hallados)} más: usa buscar para filtrar)" if total > len(hallados) else ""
    if not filas:
        filas = (f"Ninguno tiene «{buscar}»: prueba sin «buscar»" if buscar and total else
                 "Este programa dibuja sus propios controles: para leerlo usa leer_ventana, y para pulsar algo, clic_en_pantalla")
    return Resultado(f"{v}\n{filas}{resto}", ajeno=ajeno(v))


def _foto(v):
    """Lo que se lee en la ventana, para contar qué cambió después de una acción."""
    try:
        textos = {str(c) for c in controles.leer(v.id, limite=300)[0]}
    except Exception:
        textos = set()  # la ventana se cerró o no contesta
    try:
        imagen = captura.miniatura(v.id)
    except (ValueError, RuntimeError):
        imagen = b""
    return textos, {x.id: str(x) for x in ventanas.ventanas()}, imagen


def _que_cambio(v, antes, donde=None):
    """Qué se ve distinto. Si no se nota nada, sigue mirando un par de segundos: hay programas que tardan en reaccionar.

    donde: en qué punto se hizo clic, para no apretarlo de nuevo a ciegas.
    """
    t = trabajo()
    t.datos.pop("sin_efecto", None)
    for espera in (0.45, 0.6, 1):
        t.dormir(espera)
        textos, abiertas, imagen = _foto(v)
        partes = [f"se abrió {n}" for id, n in abiertas.items() if id not in antes[1]]
        partes += [f"se cerró {n}" for id, n in antes[1].items() if id not in abiertas]
        if v.id in abiertas and abiertas[v.id] != antes[1].get(v.id):
            partes.append(f"la ventana pasó a llamarse {abiertas[v.id]}")
        nuevos = list(textos - antes[0])[:8]
        if nuevos:
            partes.append("ahora se ve: " + "; ".join(nuevos))
        if not partes and imagen and antes[2] and captura.distintas(antes[2], imagen):
            partes.append("la imagen de la ventana cambió")
        if partes:
            return ". Después de eso, " + ". ".join(partes)
    if donde:
        t.datos["sin_efecto"] = (v.id, *donde, len(t.acciones))
    if textos or imagen and antes[2]:
        return ". No noté ningún cambio en la ventana, aunque puede que tarde"
    return ". No pude ver si eso cambió algo"


_VARIAS = re.compile(r"\b(\d+|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|varias|muchas) (veces|clics?)\b|\b(otra vez|de nuevo|hasta que|repet\w+)\b")


def sin_insistir(v, x, y):
    """El modelo no aprieta otra vez el mismo lugar a ciegas: si no se notó nada, puede que solo tarde. Primero tiene que mirar."""
    t = trabajo()
    previo = t.datos.get("sin_efecto")
    if (previo and not t.paso_fijo and previo[0] == v.id and max(abs(previo[1] - x), abs(previo[2] - y)) <= 12
            and not any(h.ok and not h.cambia for h in t.acciones[previo[3]:]) and not _VARIAS.search(normal(t.pedido))):
        raise MalPedido("ya hice clic ahí y no noté cambios, pero puede que el programa tarde. Mira primero cómo quedó, con leer_ventana o "
                        "mirar_pantalla, y repítelo solo si hace falta")


_USANDO = {"pulsar": "Pulsando", "doble clic": "Haciendo doble clic en", "clic derecho": "Haciendo clic derecho en", "escribir": "Escribiendo en",
           "agregar texto": "Escribiendo en", "marcar": "Marcando", "desmarcar": "Desmarcando", "leer": "Leyendo",
           "poner el mouse encima": "Poniendo el mouse sobre"}


def _usando(ventana, control, accion, texto):
    if accion == "elegir" and texto:
        return f"Eligiendo «{texto[:60]}» en «{control}» de {ventana}"
    return f"{_USANDO.get(accion, 'Usando')} «{control}» en {ventana}"


@herramienta(_usando,
             "Usa un control de una ventana: pulsa un botón, escribe en un campo, marca una casilla o elige "
             "una opción. Para una contraseña guardada está usar_clave.", _categoria_control, manos=True, repetible=True, alcance=alcance,
             vista=_vista_control,
             ventana=texto("Programa o título"),
             control=texto("Número que dio ver_controles, o el nombre del control"),
             accion=texto("Qué hacer", ["pulsar", "doble clic", "clic derecho", "escribir", "agregar texto", "marcar",
                                       "desmarcar", "elegir", "leer", "poner el mouse encima"]),
             texto=texto("Lo que hay que escribir, o la opción a elegir", largo=20000, opcional=True))
def usar_control(ventana, control, accion, texto=""):
    v, c, _ = _elegir(ventana, control)
    r = _usar(v, c, control, accion, texto)
    r.preciso = {"ventana": v.programa} | ({"control": c.nombre} if c.nombre else {})
    return r


def _usar(v, c, control, accion, texto):
    if not c.habilitado and accion != "leer":
        raise ValueError(f"{c.nombre or control} está deshabilitado")
    if accion == "leer":
        return Resultado(f"{c}: {controles.valor(c)[:6000]}", ajeno=ajeno(v))
    if accion in ("escribir", "agregar texto"):
        if not texto and accion == "agregar texto":
            raise ValueError("falta el texto")
        quedo, como = controles.escribir(v.id, c, texto, accion == "agregar texto", trabajo().comprobar)
        return Resultado(f"Escribí en {c.tipo} «{c.nombre}» de {v} ({como}). "
                         f"El campo dice: {controles.valor(c)[-300:]}", quedo)
    if accion == "poner el mouse encima":
        entrada.esperar_al_usuario(trabajo().comprobar)
        ventanas.al_frente(v.id, v)
        return Resultado(f"Dejé el mouse sobre {c.tipo} «{c.nombre}», sin hacer clic", entrada.apuntar(v.id, *_centro(c)))
    if accion in ("marcar", "desmarcar"):
        quedo = controles.marcar(c, accion == "marcar")
        return Resultado(f"«{c.nombre}» quedó {'marcada' if accion == 'marcar' else 'sin marcar'}", quedo)
    if accion == "elegir":
        if not texto:
            raise ValueError("falta qué opción elegir")
        return Resultado(f"Elegí {texto} en «{c.nombre}»", controles.elegir(v.id, c, texto))
    antes = _foto(v)
    if accion in ("doble clic", "clic derecho"):
        entrada.esperar_al_usuario(trabajo().comprobar)
        controles.clic_en(v.id, c, accion == "doble clic", accion == "clic derecho")
    else:
        controles.pulsar(v.id, c)
    return Resultado(f"Pulsé {c.tipo} «{c.nombre}»{_que_cambio(v, antes, None if accion == 'clic derecho' else _centro(c))}")


@herramienta("Leyendo {ventana}",
             "Lee el texto de una ventana: una página web, un documento o una conversación.",
             lambda ventana: "sensible" if es_sensible(ventanas.buscar(ventana)) else "pantalla", alcance=alcance,
             lee=True, ventana=texto("Programa o título. «activa» es la que está adelante"))
def leer_ventana(ventana):
    v = ventanas.buscar(ventana)
    if v.estado == "minimizada":
        raise ValueError(f"{v} está minimizada: primero actívala con acomodar_ventana")
    contenido = controles.documento(v.id)
    if len(contenido.split()) < 4:  # un juego, o un programa que dibuja sus letras: se lee mirándolo
        from herramientas import pantalla
        visto = pantalla.a_simple_vista(v)
        if visto:
            return Resultado(f"{v} no tiene texto para leer directo. Mirándola se ve: {visto}", ajeno="lo que se ve en pantalla")
    robot = v.exe in NAVEGADORES and pide_robot(contenido)
    return Resultado(f"{v} dice:\n{contenido[:8000]}" + "\n(Ahí comprueban que hay una persona: pídeselo al usuario con pedir_ayuda.)" * robot, ajeno=ajeno(v))


def _categoria_teclas(ventana, teclas):
    v = ventanas.buscar(ventana)
    entrada.interpretar(teclas)
    if normal(teclas).replace(" ", "") == "alt+f4":
        return "cerrar"
    return revisar_ventana(v)


@herramienta("Presionando {teclas} en {ventana}",
             "Presiona un atajo de teclado en una ventana, por ejemplo ctrl+s o enter. Para pulsar un botón "
             "o escribir en un campo es mejor usar_control.", _categoria_teclas, manos=True, repetible=True, alcance=alcance,
             vista=lambda ventana, teclas: [f"Ventana: {ventanas.buscar(ventana)}", f"Teclas: {teclas}"],
             ventana=texto("Programa o título"), teclas=texto("Una combinación, por ejemplo ctrl+s", largo=40))
def presionar_teclas(ventana, teclas):
    v = ventanas.buscar(ventana)
    antes = _foto(v)
    entrada.esperar_al_usuario(trabajo().comprobar)
    ventanas.al_frente(v.id, v)
    entrada.teclas(v.id, teclas)
    return Resultado(f"Presioné {teclas} en {v}{_que_cambio(v, antes)}")


@herramienta("Escribiendo en {ventana}",
             "Escribe texto con el teclado donde esté el cursor de una ventana. Úsala solo si usar_control no "
             "encuentra el campo.",
             lambda ventana, texto: revisar_ventana(ventanas.buscar(ventana)), manos=True, repetible=True, alcance=alcance,
             vista=lambda ventana, texto: [f"Ventana: {ventanas.buscar(ventana)}", f"Texto: {texto}"],
             ventana=texto("Programa o título"), texto=texto("Lo que hay que escribir", largo=20000))
def escribir_texto(ventana, texto):
    v = ventanas.buscar(ventana)
    entrada.esperar_al_usuario(trabajo().comprobar)
    ventanas.al_frente(v.id, v)
    entrada.escribir(v.id, texto, trabajo().comprobar)
    trabajo().dormir(0.2)
    visto = controles.documento(v.id, 20000)
    return Resultado(f"Escribí el texto en {v}", " ".join(texto.split())[-80:] in " ".join(visto.split()))


# ---------- Instalar ----------

_ID = re.compile(r"[\w.+-]{2,100}")


def _winget(*args, espera=150):
    """La primera vez del día, winget actualiza su catálogo antes de buscar. Medido con mala conexión: 36 segundos, y a veces más de 60."""
    t = trabajo()
    p = subprocess.Popen(["winget", *args, "--disable-interactivity"], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                         creationflags=subprocess.CREATE_NO_WINDOW)
    with t.mientras(p.kill):
        try:
            salida, _ = p.communicate(timeout=espera)
        except subprocess.TimeoutExpired:
            p.kill()
            raise RuntimeError("winget tardó demasiado. Suele ser la conexión: antes de buscar, actualiza su catálogo") from None
    t.comprobar()
    return p.returncode, salida


def _ficha_winget(id):
    if not _ID.fullmatch(id):
        raise MalPedido("ese identificador no es válido. Búscalo antes con buscar_instalable")
    codigo, salida = _winget("show", "--id", id, "--exact", "--source", "winget", "--accept-source-agreements")
    if codigo:
        raise ValueError(f"winget no tiene {id}. Búscalo antes con buscar_instalable")
    lineas = [l.strip() for l in salida.splitlines() if l.strip()]
    ficha = [l for l in lineas if re.match(
        r"(Encontrado|Found|Versi[oó]n|Version|Editor|Publisher|Licencia|License|P[aá]gina principal|Homepage)\b", l)]
    return ficha[:6] or lineas[:4]


@herramienta("Buscando {nombre} para instalar",
             "Busca programas que se pueden instalar con winget, el instalador oficial de Windows.",
             "informacion", lee=True, nombre=texto("Nombre del programa", largo=80))
def buscar_instalable(nombre):
    try:
        _, salida = _winget("search", nombre, "--source", "winget", "--count", "8", "--accept-source-agreements", espera=75)
    except (RuntimeError, OSError) as e:  # la primera vez del día actualiza su catálogo, y con mala conexión no llega
        return Resultado(f"El catálogo de Windows no contesta ({e}). Hazlo de la otra forma: busca con buscar_internet la página oficial de {nombre} y bájalo de ahí con descargar_archivo")
    lineas = [l.rstrip() for l in salida.splitlines() if l.strip() and not re.fullmatch(r"[\s\-\\|/█▒▓]+", l)]
    return Resultado("\n".join(lineas[-9:]) or "Sin resultados. Búscalo en la página de quien lo hace, y bájalo con descargar_archivo", ajeno="el catálogo de winget")


@herramienta("Instalando {id}",
             "Instala un programa con winget. Busca antes su identificador exacto con buscar_instalable.",
             "instalar", id=texto("Identificador exacto, por ejemplo VideoLAN.VLC", largo=100),
             vista=lambda id: [*_ficha_winget(id), "Al permitirlo aceptas su licencia. Si pide administrador, "
                                                   "Windows te va a preguntar aparte"])
def instalar_programa(id):
    codigo, salida = _winget("install", "--id", id, "--exact", "--source", "winget", "--silent",
                             "--accept-source-agreements", "--accept-package-agreements", espera=1200)
    esta = _winget("list", "--id", id, "--exact", "--accept-source-agreements")[0] == 0
    if not esta:
        cola = " ".join(salida.split())[-300:]
        raise FallaAjena(f"no se instaló (código {codigo & 0xFFFFFFFF:#x}): {cola}", f"winget instalar {id} error {codigo & 0xFFFFFFFF:#x}")
    global _apps
    _apps = None
    return Resultado(f"{id} quedó instalado", True)
