"""Crear de todo: ORION escribe un programa, lo corre encerrado y se queda con lo que hizo. También corre así los de las skills."""

import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

import cambios
import entornos
from cerebro.motores import Llamada
from herramientas import archivos as suyos
from herramientas.base import MalPedido, Resultado, herramienta, lista, servicios, si_no, texto, trabajo
from seguridad.permisos import Alcance, Bloqueo
from windows import documentos, equipo, imagenes

_MINUTOS = 10
_CUANTOS, _PESO = 300, 2 * 2**30   # lo más que puede dejar, y lo más que se le puede pasar
# Windows los abre solo con mirar la carpeta: nada que haga un programa tiene por qué dejar uno.
_NO_SALEN = {".lnk", ".url", ".scf", ".library-ms", ".searchconnector-ms", ".settingcontent-ms", ".theme"}
_RUIDO = re.compile(r"(?m)^Failed to find real location of .*\n?")


# «Documentos/qr.png» y «/tmp/qr.png»: ahí adentro no existen, y lo que guarda queda igual en la carpeta del usuario.
_EN_OTRO_LADO = re.compile(r"""(["'])(?:~|\.)?[\\/]*(?:tmp|temp|documentos|documents|escritorio|desktop|im[aá]genes|pictures|descargas|downloads)[\\/]+(?=[^"'\\/\n]+\.\w{2,5}["'])""", re.IGNORECASE)


def _a_su_lado(codigo, destino, entran):
    """El programa corre en una carpeta aparte y lo que deja se copia a la del usuario. Si escribió la ruta de esa carpeta, o la de un archivo que se le pasa, va sin ella."""
    def como_se_escribe(p):
        return r"[\\/]+".join(re.escape(x.strip("\\/")) for x in p.parts)

    for p in entran:
        codigo = re.sub(rf"(?i)(?<=[\"'`]){como_se_escribe(p)}(?=[\"'`\\/])", lambda _: p.name, codigo)
    codigo = _EN_OTRO_LADO.sub(r"\1", codigo)
    if len(destino.parts) < 2:  # un disco entero no es «su carpeta»
        return codigo
    return re.sub(rf"(?i)(?<=[\"'`]){como_se_escribe(destino)}(?:[\\/]+(?=[^\"'`\\/])|[\\/]*(?=[\"'`]))", lambda m: "" if m[0][-1] in "\\/" and m.string[m.end()] not in "\"'`" else ".", codigo)


def _datos(que="", codigo="", lenguaje="python", skill="", archivo="", argumentos=(), paquetes=(), archivos=(), internet=False, guardar_en=""):
    """Todo lo que se va a hacer, ya resuelto: lo mismo que se muestra es lo que se corre."""
    if bool(codigo.strip()) == bool(archivo.strip()):
        raise MalPedido("pasa «codigo» con el programa entero, o «skill» y «archivo» para correr uno de una skill: una de las dos cosas")
    if archivo and not skill:
        raise MalPedido("falta de qué skill es ese programa. Para correr código tuyo, pásalo en «codigo»")
    if archivo:
        x, guion = servicios.skills.programa(skill, archivo)
        extension = guion.suffix.lower()
        if extension not in entornos.DE_PYTHON | entornos.DE_NODE:
            raise MalPedido(f"solo corro programas de Python y de JavaScript, y ese es {extension}. Léelo con usar_skill y haz lo mismo con «codigo» o con consola")
        escrito, propios = guion.read_text("utf-8", "replace"), {Path(a).parts[0].removesuffix(".py") for a in x["archivos"]} | {p.stem for p in guion.parent.glob("*.py")} | {p.name for p in guion.parent.iterdir() if p.is_dir()}
        pedidas = x["lugar"] / "requirements.txt"
        de_la_skill = [l.split("#")[0].strip() for l in pedidas.read_text("utf-8", "replace").splitlines()] if pedidas.is_file() else []
    else:
        guion, extension, escrito, propios, de_la_skill = None, ".mjs" if lenguaje == "javascript" and re.search(r"(?m)^\s*(?:import\s.+\sfrom\s|export\s)", codigo) else ".cjs" if lenguaje == "javascript" else ".py", codigo, (), []
    de_python = extension in entornos.DE_PYTHON
    entran = suyos._todas(list(archivos)) if archivos else []
    for p in entran:
        if suyos._vedada(p, servicios.permisos.vedadas()):
            raise Bloqueo(f"Una regla tuya no deja mirar {p.parent.name}")
    destino = suyos._ubicar(guardar_en or "Documentos", nueva=True)
    destino = destino.parent if destino.suffix and not destino.is_dir() else destino
    escrito = escrito if guion else _a_su_lado(escrito, destino, entran)
    argumentos = [_a_su_lado(f'"{a}"', destino, entran)[1:-1] for a in argumentos]
    return {"que": que, "guion": guion, "extension": extension, "codigo": escrito, "de_python": de_python, "entran": entran, "destino": destino, "internet": internet, "skill": skill,
            "argumentos": [str(a) for a in argumentos], "paquetes": entornos.juntar([p for p in de_la_skill if p and not p.startswith("-")], list(paquetes), entornos.que_importa(escrito, propios)) if de_python else []}


def _categoria(**args):
    d = _datos(**args)
    if any(suyos._categoria_lectura(str(p)) == "sensible" for p in d["entran"] if p.is_file()):
        return "sensible"
    return "internet_dudoso" if d["internet"] and (d["entran"] or trabajo().privado) else "encerrado"


def _vista(**args):
    d = _datos(**args)
    return [f"Para: {d['que']}", "Corre encerrado: ve solo lo que le paso" + (", y sale a internet" if d["internet"] else ", y sin internet"),
            *([f"Le paso una copia de: {', '.join(p.name for p in d['entran'][:12])}"] if d["entran"] else []), *([f"Usa piezas de pypi.org: {', '.join(d['paquetes'])}"] if d["paquetes"] else []),
            f"Lo que haga queda en {d['destino']}, sin pisar nada", f"Programa{f' de la skill {d['skill']}: {d['guion'].name}' if d['guion'] else ':'}", *d["codigo"].splitlines()[:400]]


def _alcance(**args):
    d = _datos(**args)
    return [Alcance("carpeta", str(p), f"en la carpeta {p.name}", ofrecer=False) for p in dict.fromkeys([d["destino"], *(p if p.is_dir() else p.parent for p in d["entran"])])]


@herramienta(lambda cual: f"Preparando con qué correr programas: {entornos.QUE_SON.get(cual, 'lo que falta')}", "Baja con qué correr los programas que escribe.", "instalar", interna=True,
             vista=lambda cual: entornos.que_baja(cual) or ["Ya está"], cual=texto("Cuál", ("python", "node")))
def preparar_programas(cual):
    t = trabajo()
    entornos.asegurar(cual, lambda x: t.emitir("salida", texto=x, comando="preparar"), t.comprobar)
    return Resultado(f"Ya tengo {entornos.QUE_SON[cual]}", entornos.esta(cual))


def preparar(cual):
    """Que esté con qué correrlo. La primera vez se baja, y lo decide el usuario."""
    if not entornos.esta(cual):
        r = servicios.ejecutor.ejecutar(Llamada("preparar_programas", {"cual": cual}), trabajo())
        if not r.ok:
            raise RuntimeError(f"para eso necesito {entornos.QUE_SON[cual]}, y no lo bajé: {r.texto.removeprefix('Error: ')}")


@herramienta(lambda que, **_: f"Programando: {que}" if que else "Corriendo un programa",
             "Escribe y corre un programa de Python (o JavaScript) para crear, convertir o calcular lo que ninguna otra herramienta sabe: presentaciones .pptx, .pdf, .xlsx con fórmulas y gráficos, "
             "imágenes, sonidos, páginas .html, juegos, datos. Lo que el programa guarde en su carpeta queda en la del usuario. Puede importar cualquier librería de pypi. Corre encerrado: solo ve los "
             "archivos que le pases en «archivos», y no puede mostrar ventanas ni hacer preguntas. También corre los programas que trae una skill. Si falla, corrige el código y pruébalo otra vez.",
             _categoria, repetible=True, vista=_vista, alcance=_alcance,
             que=texto("Qué hace, en pocas palabras: «una presentación sobre volcanes»", largo=120),
             codigo=texto("El programa entero. Guarda lo que cree con un nombre sin carpeta, como save(\"volcanes.pptx\"), y termina con un print que diga qué hizo", largo=60000, opcional=True),
             lenguaje=texto("Si no es Python", ("python", "javascript"), opcional=True),
             skill=texto("Para correr un programa que trae una skill: el nombre de la skill", largo=80, opcional=True),
             archivo=texto("Y cuál de sus programas, por ejemplo scripts/crear.py", largo=200, opcional=True),
             argumentos=lista("Los datos que recibe ese programa al empezar", 60, opcional=True),
             paquetes=lista("Librerías de pypi, solo si no se llaman igual que lo que importa", 30, opcional=True),
             archivos=lista("Archivos del usuario que necesita. Los encuentra con su nombre, sin carpeta", 100, opcional=True),
             internet=si_no("true solo si el programa tiene que conectarse", opcional=True),
             guardar_en=texto("En qué carpeta dejar lo que haga. Si no la dijo, va a Documentos", largo=300, opcional=True))
def correr_programa(**args):
    d, t = _datos(**args), trabajo()
    preparar("python" if d["de_python"] else "node")
    lugar = entornos.LUGAR / "trabajo"
    lugar.mkdir(parents=True, exist_ok=True)
    casa = Path(tempfile.mkdtemp(prefix="t-", dir=lugar))
    try:
        if d["guion"]:  # con toda su skill al lado, que suele usar sus otros archivos
            suya = servicios.skills._una(d["skill"])["lugar"]
            shutil.copytree(suya, casa / suya.name)
            guion = casa / suya.name / d["guion"].relative_to(suya)
        else:
            guion = casa / f"programa{d['extension']}"
            guion.write_text(d["codigo"], "utf-8")
        _pasarle(d["entran"], casa)
        if entornos.faltan(d["paquetes"]):
            t.emitir("salida", texto=f"Trayendo {', '.join(d['paquetes'])}", comando="programa")
        entornos.piezas(d["paquetes"], t.comprobar)
        antes = _foto(casa)
        c = entornos.encerrar(guion, d["argumentos"], casa, d["paquetes"], d["internet"], int(equipo.memoria()["total"] * 0.5 * 2**30))
        limite, dicho = min(_MINUTOS, t.minutos or _MINUTOS) * 60, ""
        with t.mientras(c.cortar):
            while not c.esperar(0.2):
                t.comprobar()
                if c.segundos > limite:
                    c.cortar()
                    c.esperar(3)
                    raise RuntimeError(f"tardó más de {limite // 60:.0f} minutos y lo corté. Si espera algo del usuario o no termina solo, cámbialo. Lo último que dijo: {_limpia(c.salida)[-600:]}")
                ultima = _limpia(c.salida).rpartition("\n")[2][:160]
                if ultima and ultima != dicho:
                    dicho = ultima
                    t.emitir("salida", texto=dicho, comando="programa")
        t.comprobar()
        salida, hechos = _limpia(c.salida), [p for p, como in _foto(casa).items() if antes.get(p) != como and p != guion]
        if c.codigo:
            return Resultado(f"El programa falló, así que no guardé nada. Dijo:\n{salida[-3500:] or '(nada)'}\n{_pista(salida)}Corrige la causa y pásalo entero otra vez", ok=False, ajeno=_de_quien(d))
        quedaron = _guardar(hechos, casa, d["destino"], d["que"])
    finally:
        _limpiar(casa)
    if not quedaron:
        guardaba = re.search(r"\bsave\w*\(|\bwrite\w*\(|\bopen\([^)]*['\"][wax]", d["codigo"])
        como = " Quería guardar algo y no quedó: guárdalo con el nombre solo, sin carpeta, como save(\"dibujo.png\"), y córrelo otra vez." if guardaba else ""
        return Resultado(f"Terminó bien y no dejó ningún archivo.{como} Dijo:\n{salida[-6000:] or '(nada)'}", None if guardaba or not salida else True, ajeno=_de_quien(d))
    _mostrar_cambios(t, d["entran"], quedaron)
    filas = [f"- {p} ({suyos._tamano(p.stat().st_size)}){_como_quedo(p)}" for p in quedaron[:20]]
    return Resultado("Hecho. Quedó en:\n" + "\n".join(filas) + (f"\ny {len(quedaron) - 20} más" if len(quedaron) > 20 else "") + (f"\nEl programa dijo:\n{salida[-2500:]}" if salida else ""),
                     all(p.stat().st_size for p in quedaron), {"con": "a_papelera", "rutas": [str(p) for p in quedaron]}, ajeno=_de_quien(d))


def _mostrar_cambios(t, entraron, quedaron):
    """Le pasó un documento y salió otro del mismo tipo: se ve qué cambió de lo escrito."""
    for p in quedaron[:5]:
        suyo = [x for x in entraron if x.is_file() and x.suffix.lower() == p.suffix.lower()]
        if len(suyo) != 1 or p.suffix.lower() not in (".docx", ".xlsx", ".txt", ".md", ".csv", ".html", ".json"):
            continue
        try:
            cambios.mostrar(t, p, documentos.leer(suyo[0]), documentos.leer(p))
        except Exception:
            continue  # no se pudo leer alguno: el archivo está igual, solo no se muestra


def _de_quien(d):
    """Lo que diga puede traer lo de un archivo, una página o una skill: eso no manda."""
    return f"el programa «{d['que'][:60]}»" if d["entran"] or d["internet"] or d["guion"] else ""


def _limpia(salida):
    return _RUIDO.sub("", salida).strip()


def _pista(salida):
    if m := re.search(r"No module named '([\w.]+)'", salida):
        return f"Falta la librería que trae «{m[1]}»: ponla en «paquetes» con su nombre en pypi. "
    if "PermissionError" in salida or "EPERM" in salida or "Access is denied" in salida:
        ruta = re.search(r"(?:Permission denied|Acceso denegado|Access is denied|EPERM[^']*): '([A-Za-z]:[^'\n]+)'", salida)
        nombre = re.split(r"[\\/]+", ruta[1])[-1] if ruta else ""
        cambia = f"Donde dice '{ruta[1]}' pon solo '{nombre}', sin carpeta ni mover nada. " if "." in nombre else "Saca del programa todas las rutas con carpeta, y no crees ni muevas carpetas. "
        return f"Los permisos están bien: el programa corre encerrado y solo escribe en su propia carpeta. {cambia}Lo que guarde así lo copio yo a la carpeta del usuario. Los archivos de él se los pasas en «archivos». "
    if re.search(r"getaddrinfo|ConnectionError|ENOTFOUND|10013", salida):
        return "No tiene internet: si le hace falta, pasa internet: true. "
    return ""


def _pasarle(entran, casa):
    """Le deja copias: lo del usuario no lo toca."""
    pesa = sum(x.stat().st_size for p in entran for x in ([p] if p.is_file() else p.rglob("*")) if x.is_file())
    if pesa > _PESO:
        raise ValueError(f"son {suyos._tamano(pesa)}: es demasiado para pasárselo a un programa")
    for p in entran:
        a = casa / p.name
        if a.exists():
            raise ValueError(f"hay dos que se llaman {p.name}: pásale uno por vez")
        shutil.copytree(p, a) if p.is_dir() else shutil.copyfile(p, a)


def _foto(casa):
    """{archivo: (tamaño, fecha)} de lo que hay, sin lo pasajero ni enlaces hacia afuera."""
    return {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in casa.rglob("*") if p.is_file() and not p.is_symlink() and ".temporal" not in p.relative_to(casa).parts and "__pycache__" not in p.parts}


def _guardar(hechos, casa, destino, que):
    """Copia lo que hizo a la carpeta del usuario. Lo que ya estaba no se pisa: lo nuevo lleva un número."""
    hechos = [p for p in hechos if p.suffix.lower() not in _NO_SALEN and p.name.lower() not in ("desktop.ini", "autorun.inf")]
    if len(hechos) > _CUANTOS or sum(p.stat().st_size for p in hechos) > _PESO:
        raise RuntimeError(f"dejó {len(hechos)} archivos: es demasiado, así que no los guardé")
    primeras = {p.relative_to(casa).parts[0] for p in hechos}
    if len(primeras) == 1 and all(p.parent != casa for p in hechos):  # ya hizo su propia carpeta
        casa = casa / primeras.pop()
        destino = _libre(destino / casa.name)
    elif len(hechos) > 3 or any(p.parent != casa for p in hechos):  # muchos sueltos ensucian: van juntos en una carpeta
        nombre = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", que).strip(" .")[:60] or "Lo que hice"
        destino = _libre(destino / nombre)
    quedaron = []
    mias = trabajo().__dict__.setdefault("de_sus_programas", {})  # lo que hizo recién para este mismo pedido: si lo corrige, queda uno solo
    for p in sorted(hechos):
        a = destino / p.relative_to(casa)
        a = a if a.is_file() and mias.get(a) == _marca(a) else _libre(a)
        suyos._cuidar(a)
        a.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p, a)
        mias[a] = _marca(a)
        quedaron.append(a)
    return quedaron


def _marca(p):
    return p.stat().st_size, p.stat().st_mtime_ns  # si el usuario la cambió, ya no coincide y no se pisa


def _libre(p):
    n, este = 1, p
    while este.exists():
        n += 1
        este = p.with_name(f"{p.stem} ({n}){p.suffix}")
    return este


def _como_quedo(p):
    """Si abre bien y qué tiene: con eso el modelo se da cuenta de que algo salió vacío."""
    tipo = p.suffix.lower()
    try:
        if tipo in (".pptx", ".docx", ".xlsx"):
            with zipfile.ZipFile(p) as z:
                nombres = z.namelist()
            cuantas = sum(bool(re.fullmatch(r"ppt/slides/slide\d+\.xml", n)) for n in nombres) if tipo == ".pptx" else sum(bool(re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)) for n in nombres)
            dice = " ".join(documentos.leer(p).split())
            return f": {f'{cuantas} diapositivas, ' if tipo == '.pptx' else f'{cuantas} hojas, ' if tipo == '.xlsx' else ''}{f'empieza con «{dice[:120]}»' if dice else 'sin texto'}"
        if tipo in imagenes.ABRIBLES:
            ancho, alto, parte, colores = imagenes.de_un_color(p)
            return f": {ancho}×{alto}" + (f", OJO: el {parte:.0%} es de un solo color. Si no tenía que ser así, el dibujo está mal: revisa el código" if parte > 0.95 else
                                          f", dibujada entera, con {colores} colores o más. Está bien aunque pese poco: no hace falta rehacerla" if colores >= 12 else "")
        return "" if p.stat().st_size else ": OJO, quedó vacío"
    except Exception:  # sea lo que sea, no se pudo abrir
        return ": OJO, no se puede abrir, así que algo salió mal"


def _limpiar(casa):
    """Lo que quedó de trabajar. Si algo tarda en soltarse, se borra la próxima vez."""
    shutil.rmtree(casa, ignore_errors=True)
    for vieja in casa.parent.glob("t-*"):
        try:
            if time.time() - vieja.stat().st_mtime > 86400:
                shutil.rmtree(vieja, ignore_errors=True)
        except OSError:
            pass
