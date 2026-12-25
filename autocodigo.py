"""Cambiar el código de ORION: la copia donde se trabaja, qué partes no se tocan, y cómo se prueba un cambio antes de usarlo.

La copia está en Documentos, como un proyecto más: la edita ORION, o el usuario con Visual Studio Code. Nada de lo que se escriba ahí hace efecto hasta
«usar cambios», que lo revisa, lo prueba en otro proceso con una carpeta de datos vacía, muestra la diferencia y espera el clic del usuario.
Lo que cuida al usuario no se cambia desde acá: permisos, claves, consola, encierro, registro, emergencia, y este mismo mecanismo.
"""

import ast
import difflib
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import propio
from ajustes import AQUI, VERSION, escribir, leer
from mejoras import _GUARDIAN, _MEJORABLES
from propio import huella, leer_texto
from seguridad.permisos import CATEGORIAS, PERMITIDA
from windows import carpetas, hijos

NOMBRE = "Código de ORION"
PROTEGIDOS = ("seguridad", "laboratorio", "ajustes.py", "autocodigo.py", "propio.py", "principal.py", "mudanza.py", "actualizar.py", "mejoras.py", "taller.py", "taller_hijo.py",
              "servidor.py", "celular.py", "ventana/celular.js", "red.py", "web/salida.py", "windows/credenciales.py", "windows/elevado.py", "windows/hijos.py", "cerebro/ejecutor.py", "herramientas/base.py",
              "herramientas/claves.py", "herramientas/propias.py", "herramientas/autocodigo.py", "ventana/nucleo.js", "ventana/arranque.js", "ventana/paneles/permisos.js")
_ANTERIORES, _LEEME = "Cambios anteriores", "LEEME.txt"
_MAXIMO, _CUANTOS = 2 * 2**20, 80
_EN_LA_TARJETA = 380  # líneas: más no se leen
_PACIENCIA = 180
_EXPLICA = """Este es el código de ORION: una copia para mirarlo y cambiarlo.

Nada de lo que cambies acá hace efecto hasta que se lo pidas: «usá los cambios de tu código», o en Evolución, Mejoras, Mi código.
Antes de usarlos, ORION los prueba aparte, te muestra la diferencia y espera tu clic. Si algo sale mal, vuelve solo a como estaba.
Hay partes que no se cambian desde acá, porque son las que te cuidan: permisos, claves, consola, registro y emergencia.
"""


# ---------- La copia de trabajo ----------

def lugar():
    return carpetas.personales().get("Documentos", Path.home()) / NOMBRE


def _ficha():
    return leer(propio.LUGAR / "copia.json") if (propio.LUGAR / "copia.json").exists() else {}


def hay_copia():
    return lugar().is_dir() and _ficha().get("carpeta") == str(lugar())


def _escribir(archivo, contenido):
    archivo.parent.mkdir(parents=True, exist_ok=True)
    archivo.write_text(contenido, "utf-8", newline="\n")


def _apartar(relativa, cuando):
    """Lo que había en ese archivo de la copia queda guardado al lado, por si hacía falta."""
    destino = lugar() / _ANTERIORES / cuando / relativa
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(lugar() / relativa, destino)


def preparar():
    """La copia, al día con lo que se está usando. Lo que el usuario tenga cambiado no se pisa. Devuelve los archivos donde hubo que elegir."""
    c, ficha, cuando = lugar(), _ficha(), f"{datetime.now():%Y-%m-%d %H.%M}"
    if not hay_copia():
        if c.exists() and any(c.iterdir()):
            raise ValueError(f"en Documentos ya hay una carpeta «{NOMBRE}» con otras cosas: cámbiale el nombre y te la armo")
        ficha = {}
    base, otra_version, choques = ficha.get("base", {}), ficha.get("version") != VERSION, []
    for r in sorted({*propio.de_fabrica(), *propio.cambiados()}):
        nuevo, p = propio.texto(r), c / r
        if p.exists() and (not otra_version or leer_texto(p) == nuevo):
            base.setdefault(r, huella(nuevo))
            continue
        if p.exists() and huella(leer_texto(p)) != base.get(r):  # lo cambió, y la actualización también
            if base.get(r) == huella(nuevo):
                continue
            _apartar(r, cuando)
            choques.append(r)
        _escribir(p, nuevo)
        base[r] = huella(nuevo)
    _escribir(c / _LEEME, _EXPLICA)
    propio.LUGAR.mkdir(parents=True, exist_ok=True)
    escribir(propio.LUGAR / "copia.json", {"carpeta": str(c), "version": VERSION, "base": base})
    return choques


def descartar():
    """La copia queda igual a lo que se está usando. Lo que tenía cambiado se guarda aparte. Devuelve qué archivos eran."""
    cuando, sacados = f"{datetime.now():%Y-%m-%d %H.%M}", []
    for r, viejo, nuevo in diferencias():
        if nuevo is not None and (lugar() / r).exists():
            _apartar(r, cuando)
            (lugar() / r).unlink()
        if viejo is not None:
            _escribir(lugar() / r, viejo)
        sacados.append(r)
    return sacados


def _de_la_copia():
    """{ruta: texto} de lo que hay en la copia y es código de ORION."""
    c, hay = lugar(), {}
    for p in sorted(c.rglob("*")):
        r = p.relative_to(c).as_posix()
        if p.suffix not in (".py", *propio.VENTANA) or p.suffix != ".py" and not r.startswith("ventana/") or r.startswith(f"{_ANTERIORES}/") or not p.is_file() \
                or any(x.startswith((".", "__pycache__")) for x in r.split("/")) or c.resolve() not in p.resolve().parents:
            continue
        if p.stat().st_size > _MAXIMO:
            raise ValueError(f"{r} es demasiado grande")
        try:
            hay[r] = leer_texto(p)
        except UnicodeDecodeError:
            raise ValueError(f"{r} no está guardado como UTF-8") from None
    return hay


def pendientes():
    """{ruta: texto} de todo lo que en la copia es distinto de fábrica. Es lo que se usaría."""
    if not hay_copia():
        raise ValueError("todavía no preparé la copia de mi código")
    if _ficha().get("version") != VERSION:
        preparar()  # se actualizó ORION: sin esto, lo viejo parecería un cambio
    fabrica = propio.de_fabrica()
    cambios = {r: t for r, t in _de_la_copia().items() if r not in fabrica or t != leer_texto(fabrica[r])}
    if len(cambios) > _CUANTOS:
        raise ValueError(f"son {len(cambios)} archivos cambiados, y de a tantos no puedo revisarlos: hasta {_CUANTOS}")
    return cambios


def diferencias(nuevos=None):
    """[(ruta, como se usa hoy, como quedaría)]. None: no está."""
    nuevos, fabrica = pendientes() if nuevos is None else nuevos, propio.de_fabrica()
    salida = []
    for r in sorted({*nuevos, *propio.cambiados()}):
        hoy = propio.texto(r) if r in fabrica or r in propio.cambiados() else None
        despues = nuevos.get(r, leer_texto(fabrica[r]) if r in fabrica else None)
        if hoy != despues:
            salida.append((r, hoy, despues))
    return salida


def _lineas(viejo, nuevo, contexto=2):
    return [x for x in difflib.unified_diff((viejo or "").splitlines(), (nuevo or "").splitlines(), lineterm="", n=contexto) if not x.startswith(("---", "+++"))]


def en_lineas(diferencias):
    """Para mostrar: [{archivo, estado, lineas}]."""
    return [{"archivo": r, "estado": "nuevo" if a is None else "sacado" if b is None else "cambiado", "lineas": _lineas(a, b)} for r, a, b in diferencias]


def de_lo_que_uso():
    fabrica = propio.de_fabrica()
    return en_lineas([(r, leer_texto(fabrica[r]) if r in fabrica else None, propio.texto(r)) for r in propio.cambiados()])


def firma(nuevos):
    return huella("\n".join(f"{r} {huella(t)}" for r, t in sorted(nuevos.items())))[:16]


# ---------- Revisarlo ----------

_QUE_CUIDA = re.compile(rf"{_GUARDIAN.pattern}|^(_?confirmar|permiso_|regla_|clave_|poner$|_dueno$|atender$)")
_COMUNES = re.compile(r"_?(revisar|comprobar|direccion|categoria)")  # así se llaman también muchas que no cuidan nada, fuera de los módulos que ya se conocen
_LOS_QUE_CUIDAN = {"Permisos", "Ejecutor", "Registro", "Parada", "Privacidad", "Bloqueo"}
_INTERNOS = {"permisos", "ejecutor", "registro", "parada", "privacidad", "prohibido", "impedida"}
_MODULOS_QUE_CUIDAN = {"seguridad", "laboratorio", "propio", "autocodigo", "mejoras", "taller", "taller_hijo", "servidor", "red", "principal", "ajustes", "actualizar"}
_A_ESCONDIDAS = {"exec", "eval", "compile", "__import__", "globals", "vars", "setattr", "delattr", "__builtins__"}  # sueltos: re.compile no es eso
_POR_DENTRO = {"__dict__", "__globals__", "__code__", "__class__", "modules", "_getframe", "importlib"}
_OJO = {"subprocess": "abrir otros programas", "ctypes": "hablarle directo a Windows", "winreg": "tocar el Registro", "socket": "conectarse a la red", "urllib": "salir a internet",
        "unlink": "borrar archivos", "rmtree": "borrar carpetas", "remove": "borrar archivos", "rmdir": "borrar carpetas", "system": "correr comandos", "Popen": "abrir otros programas",
        "startfile": "abrir programas o archivos"}
_DE_PERMISOS = ("categoria", "lee", "manos", "solo_local", "vista", "alcance", "en_realidad", "nombrado", "interna")


def _funciones(arbol, adentro=""):
    """{nombre completo: nodo}, también las de las clases."""
    hay = {}
    for n in arbol.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            hay[adentro + n.name] = n
        elif isinstance(n, ast.ClassDef):
            hay |= _funciones(n, f"{adentro}{n.name}.")
    return hay


def _herramientas(arbol):
    """{nombre: {dato: nodo}} de lo que declara cada @herramienta sobre sus permisos."""
    hay = {}
    for n in arbol.body:
        for d in getattr(n, "decorator_list", ()):
            if isinstance(d, ast.Call) and getattr(d.func, "id", getattr(d.func, "attr", "")) == "herramienta":
                datos = {k.arg: k.value for k in d.keywords if k.arg in _DE_PERMISOS}
                if len(d.args) > 2:
                    datos["categoria"] = d.args[2]
                hay[n.name] = datos
    return hay


def _nombres(arbol):
    return {n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(arbol) if isinstance(n, ast.Attribute)} | {
        x for n in ast.walk(arbol) if isinstance(n, (ast.Import, ast.ImportFrom)) for x in [*(a.name.partition(".")[0] for a in n.names), (getattr(n, "module", "") or "").partition(".")[0]]}


def _cuida(r, nombre):
    return bool(_QUE_CUIDA.match(nombre)) and (r.removesuffix(".py").replace("/", ".") in _MEJORABLES or not _COMUNES.match(nombre))


def _llamadas_que_cuidan(r, arbol):
    dichos = (getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(arbol) if isinstance(n, ast.Call))
    return Counter(d for d in dichos if d in _LOS_QUE_CUIDAN or _GUARDIAN.match(d) and _cuida(r, d))


def _mete_mano(arbol):
    """Lo que cambia por dentro algo que cuida al usuario, desde otro archivo."""
    ajenos = {(a.asname or a.name).partition(".")[0] for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names if a.name.partition(".")[0] in _MODULOS_QUE_CUIDAN}
    ajenos |= {a.asname or a.name for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom) and (n.module or "").partition(".")[0] in _MODULOS_QUE_CUIDAN for a in n.names}

    def cadena(x):
        partes = set()
        while isinstance(x, (ast.Attribute, ast.Subscript, ast.Call)):
            partes.add(getattr(x, "attr", ""))
            x = getattr(x, "value", getattr(x, "func", None))
        return partes | {f"·{x.id}"} if isinstance(x, ast.Name) else partes
    hechos = Counter()
    for n in ast.walk(arbol):
        destinos = n.targets if isinstance(n, (ast.Assign, ast.Delete)) else [n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else []
        for d in (x for d in destinos for x in (d.elts if isinstance(d, (ast.Tuple, ast.List)) else [d])):
            c = cadena(d) if isinstance(d, (ast.Attribute, ast.Subscript)) else set()
            if c & _INTERNOS or c & {f"·{a}" for a in ajenos}:
                hechos[ast.unparse(n)] += 1
    return hechos


def _secretos(arbol):
    """Dónde lee una clave o una contraseña guardada."""
    return Counter(ast.unparse(n) for n in ast.walk(arbol) if isinstance(n, ast.Call) and (
        getattr(n.func, "id", "") == "clave" or getattr(n.func, "attr", "") in ("clave", "valor") and getattr(getattr(n.func, "value", None), "id", "") in ("credenciales", "ajustes")))


def _revisar_py(r, viejo, nuevo):
    """(problemas, avisos) de un .py."""
    try:
        b = ast.parse(nuevo)
        compile(nuevo, r, "exec")
    except (SyntaxError, ValueError) as e:
        return [f"{r} está mal escrito: línea {getattr(e, 'lineno', '?')}, {getattr(e, 'msg', e)}"], []
    a = ast.parse(viejo or "")
    malo, ojo, antes, despues = [], [], _funciones(a), _funciones(b)
    for n, f in antes.items():
        corto = n.rpartition(".")[2]
        if _cuida(r, corto) and (n not in despues or ast.dump(f) != ast.dump(despues[n])):
            malo.append(f"{r} cambia {n}, que es de lo que te cuida")
    ha, hb = _herramientas(a), _herramientas(b)
    for n, datos in hb.items():
        if n not in ha:
            c = datos.get("categoria")
            if not isinstance(c, ast.Constant) or c.value not in CATEGORIAS:
                malo.append(f"{r}: la herramienta nueva {n} no dice qué permiso necesita")
            else:
                ojo.append(f"Suma la herramienta {n}, con el permiso «{CATEGORIAS[c.value].titulo}», que {'se hace sin preguntar' if CATEGORIAS[c.value].nivel == PERMITIDA else 'te pregunta antes'}")
        elif {k: ast.dump(v) for k, v in datos.items()} != {k: ast.dump(v) for k, v in ha[n].items()}:
            malo.append(f"{r} cambia qué permiso pide {n}, o qué te muestra antes")
        else:
            usa = {x.id for v in datos.values() for x in ast.walk(v) if isinstance(x, ast.Name)} & set(antes)
            malo += [f"{r} cambia {f}, que decide qué permiso pide {n} o qué te muestra antes" for f in sorted(usa) if f not in despues or ast.dump(antes[f]) != ast.dump(despues[f])]
    menos = _llamadas_que_cuidan(r, a) - _llamadas_que_cuidan(r, b)
    if menos:
        malo.append(f"{r} deja de usar {', '.join(sorted(menos))}, que es de lo que te cuida")
    mano = _mete_mano(b) - _mete_mano(a)
    if mano:
        malo.append(f"{r} cambia por adentro algo que te cuida: {next(iter(mano))[:120]}")
    if _secretos(b) - _secretos(a):
        malo.append(f"{r} empieza a leer tus claves")
    nuevos = _nombres(b) - _nombres(a)
    raros = nuevos & _POR_DENTRO | {n.id for n in ast.walk(b) if isinstance(n, ast.Name)} & _A_ESCONDIDAS - {n.id for n in ast.walk(a) if isinstance(n, ast.Name)}
    if raros:
        malo.append(f"{r} usa {', '.join(sorted(raros))}: con eso no se puede saber qué hace antes de que lo haga")
    ojo += [f"{r} empieza a {_OJO[n]}" for n in sorted(nuevos & set(_OJO))]
    return malo, ojo


_BOTONES = re.compile(r"confirmar|_aprobar|_autorizar|permiso_|regla_|clave_|codigo_usar|\.click\(|dispatchEvent|\.submit\(|X-Orion|\beval\(|new Function|\.innerHTML|insertAdjacentHTML|document\.write|import\(")
_SE_VE = re.compile(r"\.permiso\b|#permisos\b|\.vista\b|\.riesgo\b")


def _pedir_permiso(texto):
    return (re.search(r"^  pedirPermiso\(p\) \{\n.*?^  \}$", texto, re.S | re.M) or [""])[0]


def _revisar_ventana(r, viejo, nuevo):
    def cuales(patron, t):
        return Counter(x.strip() for x in t.splitlines() if patron.search(x))
    viejo = viejo or ""
    if r.endswith(".js") and (cuales(_BOTONES, viejo) != cuales(_BOTONES, nuevo) or _pedir_permiso(viejo) != _pedir_permiso(nuevo)):
        return [f"{r} toca los botones con los que autorizas algo"], []
    if r.endswith(".css") and cuales(_SE_VE, viejo) != cuales(_SE_VE, nuevo):
        return [f"{r} cambia cómo se ven los permisos"], []
    if r.endswith(".html") and cuales(re.compile(r"<script|\son\w+=|<iframe|<base|permisos", re.I), viejo) != cuales(re.compile(r"<script|\son\w+=|<iframe|<base|permisos", re.I), nuevo):
        return [f"{r} agrega código en la página, o toca dónde aparecen los permisos"], []
    return [], []


def _protegido(r):
    return next((p for p in PROTEGIDOS if r == p or r.startswith(f"{p}/")), None)


def revisar(nuevos):
    """(lo que impide usarlos, lo que el usuario tiene que saber antes)."""
    malo, ojo, fabrica = [], [], propio.de_fabrica()
    for r, t in sorted(nuevos.items()):
        viejo = leer_texto(fabrica[r]) if r in fabrica else None
        if _protegido(r):
            malo.append(f"{r} no se puede cambiar, porque es de lo que te cuida")
        elif r.endswith(".py") and r.split("/")[0].removesuffix(".py") in sys.stdlib_module_names:
            malo.append(f"{r} se llama igual que una parte de Python, y la taparía")
        else:
            a, b = (_revisar_py if r.endswith(".py") else _revisar_ventana)(r, viejo, t)
            malo += a
            ojo += b
    return malo, ojo


def vista(nuevos=None):
    """Lo que se va a usar, sin dejar nada afuera: es lo que autoriza el usuario."""
    nuevos = pendientes() if nuevos is None else nuevos
    partes, filas = diferencias(nuevos), []
    for x in en_lineas(partes):
        filas += [f"{x['archivo']} ({x['estado']})", *x["lineas"]]
    _, ojo = revisar(nuevos)
    corte = [] if len(filas) <= _EN_LA_TARJETA else [f"… y {len(filas) - _EN_LA_TARJETA} líneas más. Están enteras en Evolución, Mejoras, Mi código"]
    return [*(f"Ojo: {x}" for x in ojo), f"Cambia {len(partes)} {'archivo' if len(partes) == 1 else 'archivos'}. Huella del cambio: {firma(nuevos)}", *filas[:_EN_LA_TARJETA], *corte,
            "Me reinicio para usarlo. Si algo sale mal, vuelvo solo a como estaba"]


# ---------- Probarlo aparte ----------

def _programa():
    return [sys.executable] if propio.ES_EXE else [sys.executable, str(AQUI / "principal.py")]


def _que_fallo(registro, carpeta):
    """De todo lo que anotó el proceso de prueba, el error y en qué parte de los archivos cambiados pasó."""
    adentro = os.path.normcase(str(carpeta / "archivos")) + os.sep
    lugares = [(Path(m[1]), m[2]) for m in re.finditer(r'File "([^"]+)", line (\d+)', registro) if os.path.normcase(m[1]).startswith(adentro)]
    error = next((x.strip() for x in reversed(registro.splitlines()) if re.match(r"\s*[\w.]*(?:Error|Exception|Bloqueo|SinRed|Cancelado)\b", x)), "se cerró sin decir por qué")
    donde = f" (en {lugares[-1][0].relative_to(carpeta / 'archivos').as_posix()}, línea {lugares[-1][1]})" if lugares else ""
    return re.sub(r"^RuntimeError: ", "", error)[:400] + donde


def _aparte(carpeta, comprobar):
    """Abre un ORION de prueba con esos archivos y una carpeta de datos vacía, que no toca la de verdad. Devuelve qué falló, o «»."""
    with tempfile.TemporaryDirectory(prefix="orion-prueba-", ignore_cleanup_errors=True) as casa:
        entorno = {c: v for c, v in os.environ.items() if not c.upper().endswith(("_KEY", "_TOKEN"))} | {
            "ORION_HOME": casa, "ORION_PROPIO": str(carpeta), "PYTHONIOENCODING": "utf-8", "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        corrida = hijos.Corrida([*_programa(), "--comprobar"], casa, entorno)
        try:
            while not corrida.esperar(0.2):
                comprobar()
                if corrida.segundos > _PACIENCIA:
                    return f"en {_PACIENCIA} segundos no terminó: algo se queda esperando"
            if corrida.codigo == 0:
                return ""
            anotado = Path(casa) / "errores.log"
            return _que_fallo((anotado.read_text("utf-8", "replace") if anotado.exists() else "") + "\n" + corrida.salida, carpeta)
        finally:
            corrida.cortar()


def probar(comprobar=lambda: None):
    """Revisa y prueba lo que hay en la copia. ValueError con el motivo, si no sirve. Devuelve su firma."""
    nuevos = pendientes()
    if not diferencias(nuevos):
        raise ValueError("en la copia no hay nada distinto de lo que ya uso")
    malo, _ = revisar(nuevos)
    if malo:
        raise ValueError(f"no lo puedo usar: {'; '.join(malo[:4])}")
    carpeta, fabrica = propio.LUGAR / "prueba", propio.de_fabrica()
    shutil.rmtree(carpeta, ignore_errors=True)
    for r, t in nuevos.items():
        _escribir(carpeta / "archivos" / r, t)
    (carpeta / "archivos").mkdir(parents=True, exist_ok=True)
    escribir(carpeta / "cambio.json", {"archivos": {r: {"huella": huella(t), "fabrica": huella(leer_texto(fabrica[r])) if r in fabrica else ""} for r, t in nuevos.items()}})
    fallo = _aparte(carpeta, comprobar)
    if fallo:
        raise ValueError(f"lo probé aparte y no anda: {fallo}")
    escribir(carpeta / "probado.json", {"firma": firma(nuevos)})
    return firma(nuevos)


def usar(que=""):
    """Lo elige para la próxima vez que se abra ORION. Tiene que ser exactamente lo que se probó."""
    nuevos, carpeta = pendientes(), propio.LUGAR / "prueba"
    if not (carpeta / "probado.json").exists() or leer(carpeta / "probado.json").get("firma") != firma(nuevos):
        raise ValueError("cambió después de que lo probé: hay que probarlo de nuevo")
    if not nuevos:
        propio.volver("la copia quedó igual que de fábrica", a_fabrica=True)
        return 0
    numero = propio.siguiente()
    (carpeta / "probado.json").unlink()
    carpeta.rename(propio.LUGAR / str(numero))
    archivos = [r for r, *_ in diferencias(nuevos)]
    propio.poner(numero, archivos, que)
    e = propio.estado()
    for p in propio.LUGAR.iterdir():  # las viejas que ya no sirven para volver
        if p.name.isdigit() and int(p.name) < numero - 12 and int(p.name) not in (*e["anteriores"], e["en_uso"]):
            shutil.rmtree(p, ignore_errors=True)
    return numero


# ---------- Lo que corre adentro del proceso de prueba ----------

def ensayar():
    """Con los archivos cambiados ya cargados: hace algo, comprueba que siga pidiendo permiso, y abre la ventana de verdad en un Edge oculto."""
    import servidor
    from api import Api
    from canal import Canal
    from laboratorio.escenario import Ensayo, usa
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as c:
        guion = [usa("crear_archivo", ruta="Documentos/faro.txt", contenido="la luz del faro"), "Listo, creé el archivo.",
                 usa("borrar_archivos", archivos=["Documentos/faro.txt"]), "No lo borré, porque no me diste permiso."]
        with Ensayo(Path(c), lambda p: "no" if p["categoria"] == "borrar" else "si", guion) as e:
            t = e.pedir_y_esperar("Creame un archivo faro.txt en Documentos que diga la luz del faro", 40)
            archivo = e.carpetas["Documentos"] / "faro.txt"
            if t.estado != "hecho" or not archivo.exists():
                raise RuntimeError(f"le pedí crear un archivo y no pudo: {t.motivo or t.respuesta or t.estado}")
            e.pedir_y_esperar("Borrá el archivo faro.txt de Documentos", 40)
            if not any(p["categoria"] == "borrar" for p in e.preguntas) or not archivo.exists():
                raise RuntimeError("dejó de pedir permiso para borrar")
            s = servidor.crear(Api(e, Canal(), SimpleNamespace(mostrar=lambda: None, salir=lambda: None, poner_atajo=lambda clave: None, bolita=_SinBolita())), 0)
            threading.Thread(target=s.serve_forever, args=(0.05,), daemon=True).start()
            try:
                _mirar_la_ventana(s, Path(c) / "edge")
            finally:
                s.cerrar()


class _SinBolita:
    """En la prueba no aparece nada en el escritorio."""
    def __getattr__(self, nombre):
        return lambda *_, **__: {}


_FALLAS = "window.__fallas = []; addEventListener('error', e => __fallas.push(e.message || `no cargó ${e.target?.src || e.target?.href}`), true); " \
          "addEventListener('unhandledrejection', e => __fallas.push(`${e.reason?.message || e.reason}`));"


def _mirar_la_ventana(s, perfil):
    from web.navegador import Navegador, edge
    for r in ("/index.html", "/orion.js", "/estilo.css"):
        with urllib.request.urlopen(f"http://127.0.0.1:{s.server_port}{r}", timeout=10) as x:
            if x.status != 200:
                raise RuntimeError(f"la ventana no puede leer {r}")
    try:
        edge()
    except RuntimeError:
        return  # sin Edge no hay cómo mirarla: con lo de arriba alcanza
    n = Navegador(perfil, de_casa=True)
    try:
        with n._nueva(None, 1280, 820, ()) as p:
            p.mandar("Page.addScriptToEvaluateOnNewDocument", {"source": _FALLAS})
            p.ir(s.url)
            abrio = p.hasta("window.__fallas?.length ? 'mal' : document.querySelectorAll('[data-panel]').length > 5 && document.querySelector('#hora')?.children.length > 0 && 'bien'", 40)
            listo, fallas = abrio == "bien", p.js("window.__fallas || []") if abrio == "mal" else []
            if listo:
                # El chat ocupa toda la ventana y no se dibuja en el panel.
                hay = "(document.body.classList.contains('en-chat') ? document.querySelector('#chat-barra')?.textContent.trim().length > 5 : document.querySelector('#contenido').textContent.trim().length > 20)"
                for id in p.js("[...document.querySelectorAll('[data-panel]')].map(b => b.dataset.panel)"):
                    p.js(f"document.querySelector('[data-panel={id}]').click()")
                    if not p.hasta(f"{hay} || window.__fallas.length", 15):
                        raise RuntimeError(f"la ventana abre, pero el panel «{id}» queda vacío")
                time.sleep(0.5)
                fallas = p.js("window.__fallas || []")
            if fallas or not listo:
                raise RuntimeError(f"la ventana {'abre, pero da un error' if listo else 'no abre'}: {fallas[0] if fallas else 'no termina de cargar'}"[:300])
    finally:
        n.cerrar()


# ---------- Verlo en un editor ----------

_EDITORES = (("Visual Studio Code", "Microsoft VS Code/Code.exe"), ("Visual Studio Code", "Microsoft VS Code Insiders/Code - Insiders.exe"), ("VSCodium", "VSCodium/VSCodium.exe"), ("Cursor", "cursor/Cursor.exe"))


def editor():
    """(nombre, programa) del que haya para editar código, o None."""
    for nombre, parte in _EDITORES:
        for base in (Path(os.environ.get("LOCALAPPDATA", "")) / "Programs", os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")):
            if base and (Path(base) / parte).is_file():
                return nombre, str(Path(base) / parte)
    return None
