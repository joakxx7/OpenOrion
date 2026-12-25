"""Trabajar en los proyectos del usuario: leer y cambiar su código, compilar, probar y copiarlos por las dudas."""

import ast
import difflib
import fnmatch
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import tomllib
from pathlib import Path
from xml.etree import ElementTree

import autocodigo
import cambios
from cerebro import biblioteca, oficio, proyectos, saberes
from cerebro.trabajos import Cancelado
from fechas import en_palabras
from herramientas import archivos
from herramientas.base import FallaAjena, MalPedido, Resultado, entero, herramienta, servicios, si_no, texto, trabajo
from memoria import normal
from seguridad import comandos
from seguridad.permisos import Alcance
from red import SinRed
from seguridad.registro import reversion
from web import prueba
from windows import carpetas, equipo, hijos

_MAXIMO = 2 * 2**20
_LINEAS = 300
_MINUTOS = 20     # lo que puede tardar un comando
_CREABLES = set(".py .pyi .js .mjs .cjs .jsx .ts .tsx .vue .svelte .json .html .css .scss .less .cs .java .kt .go .rs .c .h .cpp .hpp .php "
                ".rb .lua .luau .dart .swift .gd .tscn .ino .cc .kts .r .razor .xaml .sln .gradle .properties .svg .http .proto .graphql "
                ".sql .yml .yaml .toml .ini .cfg .xml .csproj .md .txt .csv .gitignore .editorconfig .godot "
                ".mod .sum .lock .cmake .gemspec .astro .hs .ex .exs .scala .clj .jl .zig .nim .pas .vb .fs .f90 .asm .erl .ml .groovy "
                ".tf .sol .cr .elm .pl .pm .m .mm .glsl .shader .prefab .asmdef .tres .rockspec .prisma .hbs .ejs .twig .example".split())
_GUIONES = {".ps1": "powershell", ".psm1": "powershell", ".bat": "batch", ".cmd": "batch", ".sh": "bash"}  # se abren con doble clic: solo si pidió uno


def es_codigo(ruta):
    """Si un archivo que se llama así se escribe con editar_codigo."""
    e = Path(ruta.strip().strip('"')).suffix.lower()
    return e in _CREABLES - {".md", ".txt", ".csv"} or e in _GUIONES


_DE_SU_PROYECTO = ("el archivo ", "el proyecto ", "el código de ", "la salida de ")


def _lo_pidio(p):
    """Si el usuario pidió un guion de esos, ahora o antes en este mismo proyecto: «sigue mejorándolo» no vuelve a decir «con un build.bat»."""
    lenguaje, suyo = _GUIONES[p.suffix.lower()], servicios.proyectos.de_ruta(p)
    if lenguaje in oficio.lenguajes(trabajo().pedido):
        return True
    antes = servicios.memoria.filas("SELECT pedido FROM trabajos WHERE origen = 'charla' AND json_valid(datos) AND json_extract(datos, '$.proyecto') = ? "
                                    "ORDER BY id DESC LIMIT 60", suyo["id"]) if suyo else []
    return any(lenguaje in oficio.lenguajes(f["pedido"]) for f in antes)


def _por_que_no(p):
    """Por qué no se escribe ese archivo, o «» si se puede. Un guion se abre con doble clic: hace falta que lo haya pedido el usuario, y que no venga de algo leído afuera."""
    e = p.suffix.lower()
    if e in _GUIONES:
        t = trabajo()
        if t.web or t.ajeno and not t.ajeno.startswith(_DE_SU_PROYECTO):
            return f"en este trabajo leí cosas de afuera ({t.web or t.ajeno}), y así no escribo un {e}. No lo guardes con otro nombre: dile al usuario que te lo pida en un mensaje aparte"
        return "" if _lo_pidio(p) else f"no creo archivos {e} si el usuario no lo pidió. No lo guardes con otro nombre: sigue con lo demás y ofréceselo"
    se_puede = e in _CREABLES or p.name.lower() in _CREABLES | {"dockerfile", "makefile", "gemfile", "rakefile", "procfile", "license"}
    return "" if se_puede else f"no creo archivos {p.suffix or 'sin extensión'}"


_A_MEDIAS = re.compile(r"\b(?:resto|el demas) (?:del?|de la) (?:codigo|archivo|programa|pagina|estilos?)|\b(?:rest of|existing) (?:the )?(?:code|file)|\b(?:codigo|igual) (?:que )?(?:anterior|antes|existente)\b")


def _es_todo(donde, actual, nuevo):
    """Si «nuevo» es el archivo entero reescrito, y no un pedazo que lo dejaría cortado."""
    renglones = [sum(bool(l.strip()) for l in x.split("\n")) for x in (actual, nuevo)]
    if renglones[1] < renglones[0] * 0.6 or _A_MEDIAS.search(normal(nuevo)) and not _A_MEDIAS.search(normal(actual)):
        return False
    if donde.suffix.lower() == ".html" and "</html>" in actual.lower() and "</html>" not in nuevo.lower():
        return False
    return donde.suffix.lower() not in (".py", ".json", ".toml", ".xml") or not _sintaxis(donde, nuevo) or bool(_sintaxis(donde, actual))


def _hay():
    return bool(servicios.proyectos.lista() or hasattr(servicios, "adjuntos") and servicios.adjuntos.archivos)


def _proyecto(nombre=""):
    p = servicios.proyectos.por_nombre(nombre) if nombre else servicios.proyectos.de(trabajo())
    if not p:
        raise ValueError(f"di en qué proyecto: {', '.join(x['nombre'] for x in servicios.proyectos.lista()) or 'todavía no hay ninguno'}")
    if not Path(p["carpeta"]).is_dir():
        raise ValueError(f"la carpeta de {p['nombre']} ya no está, o el disco no está conectado")
    return p


def _sin_lo_de_mas(limpia, p, nueva):
    """El modelo a veces antepone carpetas que no van: «Documentos/Tienda/carrito.py», estando en Tienda. None si no se reconoce."""
    partes, suyos = limpia.rstrip("\\").split("\\"), {normal(p["nombre"]), normal(Path(p["carpeta"]).name)}
    donde = max((i for i, x in enumerate(partes[:-1] if nueva else partes) if normal(x) in suyos), default=None)
    if donde is not None:
        return Path(p["carpeta"], *partes[donde + 1:])
    finales = (Path(p["carpeta"], *partes[i:]) for i in range(1, len(partes)))
    return None if nueva or ".." in partes else next((x for x in finales if x.exists()), None)


def _parecidos(ruta, base):
    """Los que casi se llaman así: el modelo a veces escribe mal un nombre que leyó recién."""
    todos = {str(x.relative_to(base)).replace("\\", "/"): x.name.lower() for x in proyectos.archivos(base)}
    cerca = difflib.get_close_matches(ruta.name.lower(), {*todos.values()}, 2, 0.8)
    return [r for r, n in todos.items() if n in cerca][:3]


def _con_su_carpeta(limpia):
    """«Documentos/promedio.cs», cuando nadie dijo que fuera ahí: lo que se arma desde cero va en su propia carpeta y no suelto."""
    t, p = trabajo(), Path(limpia)
    for nombre, carpeta in carpetas.personales().items():
        suelto = p.parent == Path(carpeta) if p.is_absolute() else normal(str(p.parent)) == normal(nombre)
        if suelto and normal(nombre) not in normal(t.pedido) and not t.datos.get("adjuntos") and oficio.pide_armar(t.pedido):
            return p.name
    return limpia


def _sin_proyecto(limpia):
    """Si ese archivo nuevo no va en ningún proyecto que ya exista: pidió armar algo aparte, o no hay ninguno."""
    s, t = servicios.proyectos, trabajo()
    if Path(limpia).is_absolute():
        return not s.de_ruta(Path(limpia).resolve())
    if t.datos.get("proyecto_nuevo") or t.datos.get("adjuntos"):
        return False
    primera = normal(limpia.partition("\\")[0])
    if any(normal(p["nombre"]) == primera for p in s.lista()):
        return False
    return not s.de(t) or oficio.pide_armar(t.pedido) and not s.nombra(t.pedido)


def _en_uno_nuevo(limpia):
    """Dónde va el primer archivo de algo que se arma desde cero. No crea nada: también lo usan los permisos para mirar."""
    partes, suyas = limpia.split("\\"), carpetas.personales()
    if ".." in partes:
        raise ValueError("escribe la ruta sin subir de carpeta")
    if Path(limpia).is_absolute() or normal(partes[0]) in map(normal, suyas):
        ruta = archivos._ubicar(limpia, nueva=True)
    else:
        nombre = partes[0] if len(partes) > 1 else Path(partes[0]).stem
        suya = suyas.get("Documentos", Path.home()) / nombre
        t = trabajo()
        lugar = suya if len(partes) > 1 and suya.is_dir() else Path(t.datos.setdefault("lugar_nuevo", str(_lugar_nuevo(nombre))))
        ruta = archivos._ubicar(str(lugar.joinpath(*(partes[1:] or partes))), nueva=True)
    return {"id": 0, "nombre": ruta.parent.name, "carpeta": str(ruta.parent), "protegidos": []}, ruta


def _queda_como_proyecto(p, donde):
    """La carpeta de lo que se arma desde cero queda como proyecto: así los demás archivos van al mismo lugar."""
    t, s, base = trabajo(), servicios.proyectos, Path(p["carpeta"])
    if p["id"] or archivos.pasado(str(donde)) or base.resolve() in {x.resolve() for x in carpetas.personales().values()}:
        return
    for n in range(1, 9):
        try:
            id = s.agregar(base.name if n == 1 else f"{base.name} {n}", base)
        except ValueError:
            continue
        s.activar(id)
        t.datos.update(proyecto=id, proyecto_nuevo=str(base.resolve()))
        return


def _ubicar(dicha, nueva=False):
    """De lo que dijo el modelo a una ruta real, siempre dentro de la carpeta de un proyecto. Devuelve (proyecto, ruta)."""
    limpia = re.sub(r"(\.\w{1,5}):\d+(?::\d+)?$", r"\1", dicha.strip().strip('"')).replace("/", "\\").removeprefix(".\\")  # «arranque.py:257», como lo muestra buscar_codigo
    if limpia.startswith("\\\\"):
        raise ValueError("no uso carpetas de red")
    suyo = archivos.pasado(limpia)
    if suyo:  # un archivo suelto que el usuario pasó a la charla, sin proyecto
        return servicios.proyectos.de_ruta(suyo) or {"id": 0, "nombre": "lo que me pasaste", "carpeta": str(suyo.parent), "protegidos": []}, suyo
    ruta = Path(limpia)
    if nueva:
        limpia = _con_su_carpeta(limpia)
        ruta = Path(limpia)
    if nueva and _sin_proyecto(limpia):
        return _en_uno_nuevo(limpia)
    if ruta.is_absolute():
        ruta = ruta.resolve()
        p = servicios.proyectos.de_ruta(ruta)
        if not p:
            raise ValueError(f"{ruta} no es de ninguno de los proyectos")
    else:
        primera, _, resto = limpia.partition("\\")
        nombrado = next((x for x in servicios.proyectos.lista() if normal(x["nombre"]) == normal(primera)), None)
        p = nombrado if nombrado and resto else _proyecto()
        base = Path(p["carpeta"])
        ruta = base / (resto if nombrado and resto and not (base / limpia).exists() else limpia)
        ruta = (ruta if ruta.exists() else _sin_lo_de_mas(limpia, p, nueva) or ruta).resolve()
    base = Path(p["carpeta"])
    if ruta != base and base not in ruta.parents:
        raise ValueError(f"{dicha} está fuera de la carpeta del proyecto {p['nombre']}")
    if carpetas.reservada(ruta.relative_to(base)):
        raise ValueError("esa carpeta es de claves o datos de programas, y no se toca")
    if not ruta.exists() and (ya := trabajo().datos.get("quiso_decir", {}).get(normal(ruta.name))):
        return p, Path(ya).resolve()
    if not ruta.exists() and not nueva:
        iguales = [x for x in proyectos.archivos(base) if normal(x.name) == normal(ruta.name)]
        if len(iguales) != 1:
            quizas = [] if iguales else _parecidos(ruta, base)
            if len(quizas) == 1:
                trabajo().datos.setdefault("quiso_decir", {})[normal(ruta.name)] = str(base / quizas[0])
                return p, (base / quizas[0]).resolve()
            raise (MalPedido if quizas else ValueError)(f"no existe {dicha} en {p['nombre']}" + (
                f". Hay varios con ese nombre: {', '.join(str(x.relative_to(base)) for x in iguales[:6])}" if iguales else f". Se llama {' o '.join(quizas)}" * bool(quizas)))
        ruta = iguales[0]
    return p, ruta


def _alcance(ruta="", carpeta="", proyecto="", despues=None, antes="", **_):
    if ruta or carpeta:  # el mismo lugar que va a usar la herramienta: si no, se mirarían los permisos de otra carpeta
        p, donde = _ubicar(ruta or carpeta, despues is not None and _es_nuevo(ruta, antes))
        donde = donde if donde.is_dir() else donde.parent
    else:
        p = _proyecto(proyecto)
        donde = Path(p["carpeta"])
    return [*([Alcance("proyecto", str(p["id"]), f"en el proyecto {p['nombre']}")] if p["id"] else []),
            Alcance("carpeta", str(donde), f"en la carpeta {donde.name}", ofrecer=False)]


# ---------- Conocerlos ----------

@herramienta("Mirando el proyecto {proyecto}",
             "Cuenta cómo está un proyecto de programación del usuario: carpetas, versiones, estado, partes protegidas, comandos y "
             "lo último que se hizo.", "leer", lee=True, requiere=_hay, alcance=lambda proyecto="": _alcance(
                 proyecto=proyecto) if proyecto or servicios.proyectos.de(trabajo()) else [],
             proyecto=texto("Cuál. Vacío: el que está activo", largo=80, opcional=True))
def ver_proyecto(proyecto=""):
    s, todos = servicios.proyectos, servicios.proyectos.lista()
    if not proyecto and not s.de(trabajo()):
        return "No hay uno activo. Proyectos: " + "; ".join(f"{p['nombre']} ({p['estado'] or 'sin estado'})" for p in todos)
    p = _proyecto(proyecto)
    base = Path(p["carpeta"])
    v, andando = proyectos.mirar(base), [c for c in _andando if c["proyecto"] == p["id"]]
    filas = [f"{p['nombre']}, en {base}", p["descripcion"], f"Estado: {p['estado'] or 'sin anotar'}",
             f"Versión {v['version']}" if v["version"] else "", f"Rama de git: {v['rama']}" if v["rama"] else "",
             f"Usa: {', '.join(v['tecnologias'])}" if v["tecnologias"] else "",
             f"Comandos: {', '.join(v['comandos'])}" if v["comandos"] else "",
             f"Protegido, no se modifica: {', '.join(p['protegidos'])}" if p["protegidos"] else "",
             *(f"Andando: {c['texto']}, desde {en_palabras(c['desde'])}" for c in andando),
             "Archivos:\n" + proyectos.estructura(base)]
    notas = [f"- {en_palabras(n['momento'])}: {n['texto']}" for n in s.notas(p["id"], 8)]
    suyos = [r["texto"] for r in servicios.memoria.recuerdos("", 60, p["id"]) if r["proyecto"] == p["id"]][:12]
    filas.insert(3, "Lo que el usuario te contó de este proyecto: " + "; ".join(suyos) if suyos else "")
    return Resultado("\n".join(f for f in filas if f) + ("\nLo último:\n" + "\n".join(notas) if notas else ""),
                     ajeno=f"el proyecto {p['nombre']}")


@reversion("proyecto_activo")
def _volver_activo(id):
    servicios.proyectos.activar(id)
    return "Volví al proyecto anterior" if id else "Sin proyecto activo"


def _lugar_nuevo(nombre):
    """Documentos\\Proyectos\\<nombre>. Si ya hay algo ahí, no se mezcla."""
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", nombre).strip(" .")[:60]
    if not limpio:
        raise MalPedido("falta cómo se llama el proyecto")
    base = carpetas.personales().get("Documentos", Path.home()) / "Proyectos"
    donde, n = base / limpio, 2
    while donde.exists() and any(donde.iterdir()):
        donde, n = base / f"{limpio} {n}", n + 1
    return donde


_SE_NOMBRA = re.compile(r"""(?:src|href)\s*=\s*["']([^"'#?]+)|(?:from|import)\s*\(?\s*["'](\.[^"']+)|@import\s+(?:url\()?["']([^"']+)|url\(\s*["']?([^"')#?]+)""", re.IGNORECASE)


def _faltantes(base):
    """[(archivo, quién lo usa)] que una página o un programa nombra y no están. Solo lo que se nombra con su ruta, que no deja dudas."""
    faltan, hay = {}, list(proyectos.archivos(base))
    suyos = {p.suffix.lower() for p in hay}
    if ".cs" in suyos and not suyos & {".csproj", ".sln", ".godot", ".unity", ".asmdef"} and not any(
            re.search(r"\busing (?:UnityEngine|Godot)\b", p.read_text("utf-8", "replace")) for p in hay if p.suffix.lower() == ".cs"):
        faltan[f"{base.name}.csproj"] = "dotnet para compilarlo"
    for p in hay:
        if p.suffix.lower() not in (".html", ".css", ".js", ".mjs", ".ts", ".tsx", ".jsx") or p.stat().st_size > 300_000:
            continue
        for m in _SE_NOMBRA.finditer(p.read_text("utf-8", "replace")):
            x = next(filter(None, m.groups())).strip()
            if re.match(r"(?i)[a-z][a-z0-9+.\-]*:|//|\$|\{", x) or not re.search(r"\.\w{1,5}$", x) and not x.startswith("."):
                continue
            q = (base / x.lstrip("/") if x.startswith("/") else p.parent / x).resolve()
            if base in q.parents and not any(q.with_name(q.name + e).exists() for e in ("", ".js", ".ts", ".tsx", ".jsx")) and not q.is_dir():
                faltan.setdefault(str(q.relative_to(base)).replace("\\", "/"), p.name)
    return list(faltan.items())


def _lo_que_falta(base, t):
    """En un proyecto que está armando desde cero, qué queda por hacer. Lo deja anotado para que no termine antes."""
    if t.datos.get("proyecto_nuevo") != str(base):
        return ""
    faltan = _faltantes(base)
    t.datos["a_medias"] = "crear con editar_codigo " + ", ".join(f"{x}, que usa {quien}" for x, quien in faltan[:5]) if faltan else ""
    return f". Todavía falta {t.datos['a_medias']}" if faltan else ""


@herramienta(lambda accion, proyecto, **_: {"crear": f"Creando el proyecto {proyecto}", "activar": f"Pasando al proyecto {proyecto}", "cerrar": "Cerrando el proyecto", "agregar": f"Agregando el proyecto {proyecto}",
                                             "anotar estado": f"Anotando en qué quedó {proyecto or 'el proyecto'}"}.get(accion, "Actualizando tus proyectos"),
             "Proyectos de programación del usuario: crea uno desde cero con su carpeta, activa uno para trabajar en él, lo cierra, agrega una carpeta que ya existe, o "
             "anota en qué quedó.", lambda accion, **_: "ordenar" if accion == "crear" else "memoria",
             accion=texto("Qué hacer", ["crear", "activar", "cerrar", "agregar", "anotar estado"]),
             proyecto=texto("Nombre del proyecto. Para crear, uno corto que diga qué es", largo=80, opcional=True),
             carpeta=texto("Para agregar: su carpeta", opcional=True),
             nota=texto("Para agregar: de qué se trata. Para anotar: en qué quedó y qué falta", largo=600, opcional=True))
def cambiar_proyecto(accion, proyecto="", carpeta="", nota=""):
    s = servicios.proyectos
    antes = s.activo["id"] if s.activo else 0
    volver = {"con": "proyecto_activo", "id": antes}
    if accion == "cerrar":
        s.activar(None)
        return Resultado("Listo, ya no hay un proyecto activo", s.activo is None, volver)
    if accion == "crear":
        donde = _lugar_nuevo(proyecto)
        donde.mkdir(parents=True, exist_ok=True)
        nombre = donde.name
        id = s.agregar(nombre, donde, nota)
        s.activar(id)
        t = trabajo()
        t.datos.update(proyecto=id, proyecto_nuevo=str(donde.resolve()), a_medias="escribir los archivos del proyecto con editar_codigo")
        return Resultado(f"Creé el proyecto {nombre} en {donde}, y quedó activo. Está vacío: ahora escribe cada archivo entero con editar_codigo, sin «antes», con rutas como index.html o src/app.js. "
                         "Después pruébalo si se puede, y cuéntale cómo se abre", donde.is_dir(), {"con": "proyecto_activo", "id": antes})
    if accion == "agregar":
        if not carpeta or not proyecto:
            raise ValueError("falta el nombre o la carpeta del proyecto. También se agrega desde la ventana, en Proyectos")
        id = s.agregar(proyecto, archivos._ubicar(carpeta), nota)
        s.activar(id)
        trabajo().datos["proyecto"] = id
        return Resultado(f"Agregué el proyecto {proyecto} y quedó activo. Lo que no deba tocar se marca en la ventana, en Proyectos", True)
    p = _proyecto(proyecto)
    if accion == "activar":
        s.activar(p["id"])
        trabajo().datos["proyecto"] = p["id"]
        return Resultado(f"Proyecto activo: {p['nombre']}. {p['estado']}".strip(), s.activo["id"] == p["id"], volver,
                         dicho=f"Listo, estamos con {p['nombre']}." + (f" Quedó así: {p['estado']}" if p["estado"] else ""))
    if not nota:
        raise ValueError("falta qué anotar")
    s.guardar(p["id"], {"estado": nota})
    s.anotar(p["id"], nota)
    return Resultado(f"Anotado en {p['nombre']}: {nota}", True)


# ---------- Leer código ----------

def _abrir(p):
    """(texto, codificación, fin de línea) de un archivo de texto, para poder guardarlo igual que estaba."""
    if p.stat().st_size > _MAXIMO:
        raise ValueError(f"{p.name} es demasiado grande")
    crudo = p.read_bytes()
    if b"\0" in crudo[:4096]:
        raise ValueError(f"{p.name} no es un archivo de texto")
    codigo = "utf-8-sig" if crudo.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        dicho = crudo.decode(codigo)
    except UnicodeDecodeError:
        codigo = "cp1252"
        dicho = crudo.decode(codigo, "replace")
    return dicho.replace("\r\n", "\n"), codigo, "\r\n" if b"\r\n" in crudo else "\n"


@herramienta("Buscando «{texto}» en el código",
             "Busca un texto en los archivos de un proyecto y dice en qué archivo y línea está.", "leer", lee=True, requiere=_hay,
             alcance=lambda texto, solo="", proyecto="": _alcance(proyecto=proyecto),
             texto=texto("Tal como estaría escrito en el código, sin importar mayúsculas", largo=200),
             solo=texto("Solo en estos archivos, por ejemplo *.ts", largo=80, opcional=True),
             proyecto=texto("Si no es el activo", largo=80, opcional=True))
def buscar_codigo(texto, solo="", proyecto=""):
    p = _proyecto(proyecto)
    base, buscado, filas, total, limite = Path(p["carpeta"]), texto.lower(), [], 0, time.monotonic() + 15
    vedadas = servicios.permisos.vedadas()
    for n, ruta in enumerate(proyectos.archivos(base)):
        if n % 200 == 0:
            trabajo().comprobar()
        relativa = str(ruta.relative_to(base)).replace("\\", "/")
        if solo and not (fnmatch.fnmatch(ruta.name.lower(), solo.lower()) or fnmatch.fnmatch(relativa.lower(), solo.lower())):
            continue
        if ruta.name.lower().startswith(".env") or ruta.stat().st_size > _MAXIMO or any(v in ruta.parents for v in vedadas):
            continue
        crudo = ruta.read_bytes()
        if b"\0" in crudo[:4096] or time.monotonic() > limite:
            continue
        for numero, linea in enumerate(crudo.decode("utf-8", "replace").splitlines(), 1):
            if buscado in linea.lower():
                total += 1
                if len(filas) < 40:
                    filas.append(f"{relativa}:{numero}: {linea.strip()[:200]}")
    if not filas:
        raise ValueError(f"«{texto}» no aparece en {p['nombre']}")
    return Resultado("\n".join(filas) + (f"\n(y {total - 40} más)" if total > 40 else ""), ajeno=f"el código de {p['nombre']}")


def _categoria_lectura(ruta, desde=1):
    return "sensible" if archivos._SENSIBLE.search(normal(_ubicar(ruta)[1].name)) else "leer"


@herramienta("Leyendo {ruta}",
             "Lee un archivo de código de un proyecto, con los números de línea. El número y la barra no son parte del archivo.",
             _categoria_lectura, lee=True, requiere=_hay, alcance=_alcance,
             vista=lambda ruta, desde=1: [f"Archivo: {_ubicar(ruta)[1]}", "Puede tener claves"],
             ruta=texto("Archivo, por ejemplo src/app.ts"), desde=entero("Desde qué línea", 1, 1_000_000, opcional=True))
def leer_codigo(ruta, desde=1):
    p, donde = _ubicar(ruta)
    if donde.is_dir():
        return Resultado(proyectos.estructura(donde), ajeno=f"el proyecto {p['nombre']}")
    lineas = _abrir(donde)[0].split("\n")
    if desde > len(lineas):
        raise ValueError(f"{donde.name} tiene {len(lineas)} líneas")
    trozo, lugar = [], 14_000
    for n, linea in enumerate(lineas[desde - 1:desde - 1 + _LINEAS], desde):
        lugar -= len(linea) + 7
        if lugar < 0 and trozo:
            break
        trozo.append(f"{n:>4}| {linea[:1000]}")
    hasta = desde + len(trozo) - 1
    resto = f"\n(Sigue: pide desde={hasta + 1})" if hasta < len(lineas) else ""
    return Resultado(f"{donde.relative_to(p['carpeta'])}, líneas {desde} a {hasta} de {len(lineas)}:\n" + "\n".join(trozo) + resto,
                     ajeno=f"el archivo {donde.name}")


@herramienta("Repasando cómo se hace: {tema}",
             "Busca en tus guías y en tu biblioteca de programación: cómo se hace algo, con un ejemplo («leer un archivo en rust»), o qué recibe una función de Python, .NET o PowerShell («File.ReadAllText»). "
             "Úsala si dudas de un nombre, en vez de inventarlo. Guías: " + ", ".join(saberes.GUIAS).replace("_", " ") + ".",
             "informacion", lee=True, tema=texto("Qué buscas: un tema, algo que hay que hacer y en qué lenguaje, o el nombre de una función", largo=120))
def consultar_guia(tema):
    fichas = biblioteca.buscar(tema)
    exacta = fichas and re.search(r"\w[._-]\w", tema) and tema.strip(" ()").lower() in fichas[0]["nombre"].lower()
    id = "" if exacta else saberes.buscar(tema)
    if not id and not fichas:
        raise MalPedido(f"no tengo una guía de eso. Hay de: {saberes.titulos()}. Si no es ninguna, búscalo en internet")
    return "\n\n".join(([f"{saberes.GUIAS[id].titulo}: {saberes.GUIAS[id].texto}"] if id else []) + [biblioteca.mostrar(f) for f in fichas])


# ---------- Cambiar código ----------

def _reemplazar(actual, antes, despues, nombre):
    veces = actual.count(antes)
    if veces == 1:
        return actual.replace(antes, despues)
    if veces > 1:
        raise MalPedido(f"ese texto está {veces} veces en {nombre}: copia también las líneas de al lado, para que sea uno solo")
    # El modelo a veces copia los números de línea, o pierde los espacios del final.
    quitar = re.compile(r"^\s*\d+\| ?")
    buscadas = antes.strip("\n").split("\n")
    if all(quitar.match(l) for l in buscadas if l.strip()):
        buscadas = [quitar.sub("", l) for l in buscadas]
        despues = "\n".join(quitar.sub("", l) for l in despues.split("\n"))
    buscadas, lineas = [l.rstrip() for l in buscadas], actual.split("\n")
    lugares = [i for i in range(len(lineas) - len(buscadas) + 1)
               if all(lineas[i + n].rstrip() == b for n, b in enumerate(buscadas))]
    if len(lugares) == 1:
        i = lugares[0]
        return "\n".join(lineas[:i] + despues.strip("\n").split("\n") * bool(despues.strip()) + lineas[i + len(buscadas):])
    parecida = difflib.get_close_matches(next((b.strip() for b in buscadas if b.strip()), ""), [l.strip() for l in lineas], 1, 0.6)
    pista = f". Lo más parecido está en la línea {[l.strip() for l in lineas].index(parecida[0]) + 1}: {parecida[0][:120]}" if parecida else ""
    raise MalPedido(f"ese texto no está en {nombre}{pista}. Vuelve a leerlo con leer_codigo y cópialo igual")


def _es_nuevo(ruta, antes):
    """Si ese archivo todavía no está. En lo que se arma desde cero a veces dice qué reemplazar de un archivo que falta: se crea."""
    base = trabajo().datos.get("proyecto_nuevo")
    nombre = normal(re.split(r"[\\/]", ruta.strip().strip('"'))[-1])
    return not antes.strip() or bool(base) and not any(normal(x.name) == nombre for x in proyectos.archivos(Path(base)))


def _cambio(ruta, despues, antes=""):
    """(archivo, cómo está, cómo quedaría, codificación, fin de línea). cómo está es None si el archivo es nuevo."""
    _, donde = _ubicar(ruta, _es_nuevo(ruta, antes))  # si cambia una parte, el archivo ya existe
    servicios.proyectos.cuidar(donde)
    if donde.is_dir():
        raise MalPedido(f"{donde.name} es una carpeta: falta qué archivo")
    despues = despues.replace("\r\n", "\n")
    if not donde.exists():
        if no := _por_que_no(donde):
            raise ValueError(no)
        return donde, None, despues, "utf-8", "\n"
    actual, codigo, fin = _abrir(donde)
    if antes.strip():
        nuevo = _reemplazar(actual, antes.replace("\r\n", "\n"), despues, donde.name)
    elif _es_mi_codigo(_ubicar(ruta, True)[0]) or not _es_todo(donde, actual, despues):
        raise MalPedido(f"{donde.name} ya existe, y eso parece solo una parte. Para cambiar un pedazo, pon en «antes» el texto exacto que reemplaza, copiado de "
                        "leer_codigo. Para reescribirlo, manda en «despues» el archivo completo, de la primera línea a la última")
    elif no := _por_que_no(donde):
        raise ValueError(no)
    else:
        nuevo = despues  # lo reescribió entero: queda una copia de cómo estaba, y se puede deshacer
    if nuevo == actual:
        raise ValueError("con ese cambio el archivo queda igual")
    return donde, actual, nuevo, codigo, fin


def _vista_cambio(ruta, despues, antes=""):
    donde, actual, nuevo, *_ = _cambio(ruta, despues, antes)
    if donde.suffix.lower() in _GUIONES:  # se abre con doble clic: se ve entero antes de decir que sí
        return [f"{'Archivo nuevo' if actual is None else 'Así queda'}: {donde}", *(f"+ {l}" for l in nuevo.split("\n"))]
    if actual is None:
        return [f"Archivo nuevo: {donde}", *(f"+ {l}" for l in nuevo.split("\n")[:60])]
    diferencia = [l for l in difflib.unified_diff(actual.split("\n"), nuevo.split("\n"), lineterm="", n=2)][2:]
    return [f"Archivo: {donde}", *diferencia[:80], *([f"… y {len(diferencia) - 80} líneas más"] if len(diferencia) > 80 else [])]


def _en_la_pagina(escrito):
    """Los errores del código que va adentro de una página: el navegador no los muestra, y simplemente no anda."""
    for m in re.finditer(r"<script(?![^>]*\bsrc\b)([^>]*)>(.*?)</script>", escrito, re.IGNORECASE | re.DOTALL):
        if re.search(r"type\s*=", m[1]) and not re.search(r"module|javascript", m[1]) or not m[2].strip():
            continue
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as c:
            suyo = Path(c, "pagina.mjs" if "module" in m[1] else "pagina.js")
            suyo.write_text(m[2], "utf-8")
            if error := _sintaxis(suyo, m[2]):
                antes, n = escrito[:m.start(2)].count("\n"), re.match(r"línea (\d+): (.*)", error)
                return f"línea {int(n[1]) + antes}: {n[2]}" if n else error
    return ""


def _sintaxis(donde, escrito):
    """El error de sintaxis, o «». Solo lo que se puede revisar sin ejecutar nada del proyecto."""
    try:
        match donde.suffix.lower():
            case ".py":
                ast.parse(escrito)
            case ".json":
                json.loads(escrito or "null")
            case ".toml":
                tomllib.loads(escrito)
            case ".xml" | ".csproj":
                ElementTree.fromstring(escrito)
            case ".html" if comandos.esta("node"):
                return _en_la_pagina(escrito)
            case ".js" | ".mjs" | ".cjs" if comandos.esta("node"):
                r = subprocess.run([str(comandos.esta("node")), "--check", str(donde)], capture_output=True, encoding="utf-8",
                                   errors="replace", timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
                if r.returncode:
                    error = next((l for l in r.stderr.splitlines() if "Error" in l), "no se entiende")
                    linea = re.search(r":(\d+)\s*$", r.stderr.splitlines()[0]) if r.stderr else None
                    return f"línea {linea[1]}: {error}" if linea else error
    except SyntaxError as e:
        return f"línea {e.lineno}: {e.msg}"
    except (ValueError, ElementTree.ParseError) as e:
        return str(e)[:200]
    except (OSError, subprocess.SubprocessError):
        pass  # no se pudo revisar: no es un error del archivo
    return ""


def _es_mi_codigo(p):
    return p["nombre"] == autocodigo.NOMBRE and Path(p["carpeta"]) == autocodigo.lugar().resolve()


def _categoria_cambio(ruta, despues, antes=""):
    """En la copia del código de ORION no pregunta en cada archivo: nada de eso se usa hasta que el usuario ve todo junto y lo aprueba.
    Un guion de Windows, después de leer archivos, se confirma siempre."""
    p, donde = _ubicar(ruta, _es_nuevo(ruta, antes))
    if _es_mi_codigo(p):
        return "ordenar"
    return "consola" if trabajo().ajeno and donde.suffix.lower() in _GUIONES else "codigo"


@herramienta("Cambiando {ruta}",
             "Cambia un archivo de código de un proyecto: reemplaza un texto exacto por otro. También crea archivos nuevos, o reescribe uno entero, sin «antes». "
             "Lee antes el archivo con leer_codigo.", _categoria_cambio, repetible=True, vista=_vista_cambio, alcance=_alcance,
             ruta=texto("Archivo, por ejemplo src/app.ts"),
             antes=texto("El texto exacto que está ahora, con las líneas necesarias para que sea único", largo=20000, opcional=True),
             despues=texto("El texto que va en su lugar", largo=60000))
def editar_codigo(ruta, despues, antes=""):
    donde, actual, nuevo, codigo, fin = _cambio(ruta, despues, antes)
    de_quien = _ubicar(ruta, _es_nuevo(ruta, antes))[0]
    deshacer = {"con": "contenido", "ruta": str(donde), "respaldo": archivos._respaldar(donde)} if actual is not None else {
        "con": "a_papelera", "rutas": [str(donde)]}
    roto = _sintaxis(donde, actual) if actual is not None else ""
    donde.parent.mkdir(parents=True, exist_ok=True)
    try:
        crudo = nuevo.replace("\n", fin).encode(codigo)
    except UnicodeEncodeError:
        crudo = nuevo.replace("\n", fin).encode("utf-8")
    temporal = donde.with_name(donde.name + ".orion-tmp")
    try:
        temporal.write_bytes(crudo)
        os.replace(temporal, donde)
    finally:
        temporal.unlink(missing_ok=True)
    cambios.mostrar(trabajo(), donde, actual, nuevo)
    if actual is None:
        _queda_como_proyecto(de_quien, donde)
    error = _sintaxis(donde, nuevo)
    lineas = nuevo.count("\n") + 1 - (actual.count("\n") + 1 if actual is not None else 0)
    dicho = f"Creé {donde.name}, {lineas} líneas" if actual is None else f"Cambié {donde.name} ({lineas:+} líneas)"
    if error and not roto:
        dicho += f". OJO: quedó con un error de sintaxis, {error}. Corrígelo o deshaz el cambio"
    dicho += _lo_que_falta(Path((servicios.proyectos.de_ruta(donde) or de_quien)["carpeta"]).resolve(), trabajo())
    t = trabajo()
    if _es_mi_codigo(de_quien) and t.datos.get("a_medias"):  # le pidió cambiarlo y usarlo, no solo preparar la copia
        t.datos.update(sin_usar=True, a_medias="empezar a usarlo: llama a mi_codigo con «usar cambios»")
        dicho += ". Está solo en la copia: cuando no quede nada por cambiar, llama a mi_codigo con «usar cambios»"
    return Resultado(dicho, _abrir(donde)[0] == nuevo and not (error and not roto), deshacer)


@herramienta("Probando {ruta}",
             "Abre una página o un juego .html de un proyecto en un navegador oculto y sin internet, aprieta sus botones y dice qué errores da. Úsala después de escribirla o cambiarla.",
             _categoria_lectura, lee=True, repetible=True, requiere=_hay, alcance=lambda ruta: _alcance(ruta), ruta=texto("La página, por ejemplo index.html"))
def probar_pagina(ruta):
    p, donde = _ubicar(ruta)
    if donde.is_dir():
        donde = donde / "index.html"
    if donde.suffix.lower() not in (".html", ".htm") or not donde.is_file():
        raise ValueError(f"{donde.name} no es una página que se pueda abrir. Un programa se prueba con ejecutar_comando")
    try:
        v = prueba.probar(servicios.navegador, Path(p["carpeta"]), donde, trabajo())
    except (SinRed, RuntimeError, OSError) as e:
        return Resultado(f"No la pude probar: {e}. Si lo cuentas, di que no está probada", None, ajeno=f"la página {donde.name}")
    trabajo().datos["probada"] = v.bien and not v.fuera
    if v.fuera and not (v.colgada or v.con_modulos or v.faltan):  # sin lo que trae de internet falla sola: esos errores no dicen nada
        return Resultado(f"No la pude probar entera: usa cosas de internet ({', '.join(v.fuera)}) y acá se abre sin conexión. Si puede andar sin eso, mejor; si no, di que hace falta internet", None, ajeno=f"la página {donde.name}")
    mal = [f"No existe {x}, y la página lo usa" for x in v.faltan[:5]] + v.errores[:6]
    if v.con_modulos:
        mal.append("Carga su código con type=\"module\" desde otro archivo: con doble clic el navegador no lo deja. Usa <script src> común, o ponlo todo en la página")
    if v.fugaz:
        mal.append("El juego se pierde solo en menos de un segundo, sin tocar nada: así no se puede jugar. Seguro da un paso por cada cuadro: que lo dé según el tiempo, uno cada 120 ms más o menos")
    if v.colgada:
        mal.append("Se queda colgada: algo da vueltas sin terminar nunca")
    elif v.vacia:
        mal.append("Se abre y no se ve nada")
    toque = f" Apreté {', '.join(f'«{x}»' for x in v.botones)}." if v.botones else ""
    if mal:
        return Resultado(f"La probé y falla:\n- " + "\n- ".join(mal) + f"\n{toque}".rstrip(), True, ajeno=f"la página {donde.name}", ok=False)
    return Resultado(f"La abrí y no dio errores.{toque} Eso no prueba que el juego o las cuentas estén bien, solo que carga y responde", True, ajeno=f"la página {donde.name}")


# ---------- Ejecutar comandos ----------

_andando = []  # los que quedaron abiertos a pedido, como un servidor de pruebas
_candado = threading.Lock()


def _orden(comando, carpeta=""):
    p, donde = _ubicar(carpeta) if carpeta else (_proyecto(), None)
    donde = donde or Path(p["carpeta"])
    if not donde.is_dir():
        raise ValueError(f"{carpeta} no es una carpeta")
    try:
        return p, donde, comandos.revisar(comando, donde, Path(p["carpeta"]))
    except FileNotFoundError as e:
        raise FallaAjena(str(e), f"instalar {comando.split()[0]} en Windows") from None


def _alcance_comando(comando, carpeta="", dejar_andando=False):
    p, donde, orden = _orden(comando, carpeta)
    return [Alcance("comando", json.dumps([p["id"], str(donde), orden.texto]), f"este comando en {p['nombre']}"),
            Alcance("proyecto", str(p["id"]), f"en el proyecto {p['nombre']}", ofrecer=False),
            Alcance("carpeta", str(donde), f"en la carpeta {donde.name}", ofrecer=False)]


def _vista_comando(comando, carpeta="", dejar_andando=False):
    p, donde, orden = _orden(comando, carpeta)
    return [orden.texto, f"En {donde}"] + ["Queda andando hasta que lo pares"] * dejar_andando + (
        ["Puede descargar y ejecutar código de otras personas"] if orden.categoria == "instalar" else [])


def _entorno():
    # Sin preguntas ni páginas: no hay nadie mirando esa consola.
    return {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_PAGER": "cat", "PAGER": "cat", "NO_COLOR": "1", "PYTHONIOENCODING": "utf-8",
            "NPM_CONFIG_UPDATE_NOTIFIER": "false", "NPM_CONFIG_FUND": "false"}


@herramienta("Ejecutando {comando}",
             "Ejecuta un comando de programación en la carpeta de un proyecto y cuenta cómo salió: compilar, probar, git, npm, python, "
             "dotnet. De a uno, sin && ni >.", lambda comando, carpeta="", dejar_andando=False: _orden(comando, carpeta)[2].categoria,
             repetible=True, requiere=_hay, vista=_vista_comando, alcance=_alcance_comando,
             comando=texto("El comando, por ejemplo npm test", largo=600),
             carpeta=texto("Subcarpeta del proyecto, si no es la principal", opcional=True),
             dejar_andando=si_no("true para algo que no termina solo, como un servidor de pruebas", opcional=True))
def ejecutar_comando(comando, carpeta="", dejar_andando=False):
    p, donde, orden = _orden(comando, carpeta)
    t = trabajo()
    if any(c["texto"] == orden.texto and c["donde"] == str(donde) for c in _andando):
        raise ValueError("ese comando ya está andando")
    resguardo = None if orden.categoria == "leer" else servicios.proyectos.resguardar(p)
    corrida = hijos.Corrida(orden.completa, donde, _entorno(), int(equipo.memoria()["total"] * 0.6 * 2**30))
    limite, dicho, quedo = min(_MINUTOS, t.minutos or _MINUTOS) * 60, "", False
    try:
        with t.mientras(corrida.cortar):
            while not corrida.esperar(0.2):
                t.comprobar()
                if dejar_andando and corrida.segundos > 6:
                    quedo = True
                    break
                if corrida.segundos > limite:
                    corrida.cortar()
                    corrida.esperar(3)
                    raise RuntimeError(f"tardó más de {limite // 60:.0f} minutos y lo corté. Lo último que dijo: {corrida.salida[-600:]}")
                ultima = corrida.salida.rpartition("\n")[2][:160]
                if ultima and ultima != dicho:
                    dicho = ultima
                    t.emitir("salida", texto=dicho, comando=orden.texto)
    except Cancelado:
        corrida.cortar()
        corrida.esperar(2)
        raise
    finally:
        aviso = "" if quedo or not resguardo else _devolver(resguardo)
    if quedo:
        with _candado:
            _andando.append({"texto": orden.texto, "donde": str(donde), "proyecto": p["id"], "corrida": corrida,
                             "desde": time.strftime("%Y-%m-%dT%H:%M:%S"), "resguardo": resguardo})
        return Resultado(f"Quedó andando «{orden.texto}». Hasta ahora dijo:\n{_resumen(corrida.salida)}", True, ajeno=f"la salida de {comando}")
    t.comprobar()
    bien = corrida.codigo == 0
    como = "terminó bien" if bien else f"terminó con errores (código {corrida.codigo})"
    return Resultado(f"«{orden.texto}» {como} en {corrida.segundos:.0f} s.{aviso}\n{_resumen(corrida.salida)}", bien and not aviso,
                     ajeno=f"la salida de {comando}", ok=bien)


def _devolver(resguardo):
    repuestos, perdidos = resguardo.revisar()
    return (f" El comando había cambiado algo protegido y lo dejé como estaba: {', '.join(repuestos[:6])}." if repuestos else "") + (
        f" CAMBIÓ algo protegido y no pude devolverlo: {', '.join(perdidos[:6])}." if perdidos else "")


def _resumen(salida):
    """Lo importante de una salida larga: las líneas con errores y el final."""
    if not salida:
        return "(no dijo nada)"
    if len(salida) <= 5000:
        return salida
    lineas = salida.split("\n")
    errores = [l.strip()[:300] for l in lineas[:-40] if re.search(r"\b(error|failed|exception|fatal|cannot|not found)\b", l, re.IGNORECASE)]
    return ("Líneas con errores:\n" + "\n".join(errores[:15]) + "\n" if errores else "") + "El final:\n" + salida[-3500:]


@herramienta("Deteniendo {comando}", "Detiene un comando que quedó andando en un proyecto, como un servidor de pruebas.", "ventanas",
             requiere=lambda: bool(_andando), comando=texto("Cuál, o «todos»"))
def detener_comando(comando):
    elegidos = [c for c in _andando if normal(comando) in ("todos", "todo") or normal(comando) in normal(c["texto"])]
    if not elegidos:
        raise ValueError(f"no está andando. Hay: {', '.join(c['texto'] for c in _andando) or 'ninguno'}")
    avisos = "".join(_parar(c) for c in elegidos)
    return Resultado(f"Detenido: {', '.join(c['texto'] for c in elegidos)}.{avisos}", all(c["corrida"].codigo is not None for c in elegidos))


def _parar(c):
    c["corrida"].cortar()
    c["corrida"].esperar(3)
    with _candado:
        if c in _andando:
            _andando.remove(c)
    return _devolver(c["resguardo"]) if c["resguardo"] else ""


def parar(id, comando):
    """El botón de la ventana."""
    for c in [c for c in _andando if c["proyecto"] == id and c["texto"] == comando]:
        _parar(c)


def parar_todos():
    """El botón de emergencia y el cierre de ORION."""
    for c in list(_andando):
        _parar(c)


def andando(id):
    return [{"texto": c["texto"], "desde": c["desde"], "salida": c["corrida"].salida[-4000:]} for c in _andando if c["proyecto"] == id]


# ---------- Copias ----------

@herramienta("Haciendo una copia de {proyecto}",
             "Guarda una copia de seguridad completa de un proyecto en un zip. Conviene antes de cambios grandes.", "ordenar",
             requiere=_hay, alcance=_alcance, proyecto=texto("Cuál. Vacío: el activo", largo=80, opcional=True))
def respaldar_proyecto(proyecto=""):
    p = _proyecto(proyecto)
    archivo, cuantos = servicios.proyectos.respaldar(p["id"], trabajo().comprobar)
    return Resultado(f"Copia de {p['nombre']}: {cuantos} archivos, {archivos._tamano(archivo.stat().st_size)}, en {archivo}", True,
                     dicho=f"Listo, guardé una copia de {p['nombre']} con {cuantos} archivos.")
