"""Buscar, leer, crear, ordenar y borrar archivos, siempre dentro de las carpetas autorizadas."""

import fnmatch
import functools
import hashlib
import os
import re
import shutil
import tarfile
import time
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import cambios
from ajustes import CARPETA
from fechas import MESES, en_palabras
from herramientas.base import MalPedido, Resultado, entero, herramienta, lista, lo_dijo_el_usuario, servicios, si_no, texto, trabajo
from herramientas.programas import es_programa, esperar_ventana
from memoria import dato_sensible, normal
from seguridad.permisos import Alcance, Bloqueo
from seguridad.registro import reversion
from windows import abrir, carpetas, documentos, papelera, ventanas

_SENSIBLE = re.compile(r"\b(claves?|contrasen\w*|password\w*|secret\w*|token\w*|credencial\w*|dni|pasaporte|"
                       r"cbu|tarjeta|seed|wallet|billetera|resumen de cuenta|id_rsa|historia clinica)\b|"
                       r"\.(env|pem|key|pfx|p12|kdbx|ovpn)$")
# Solo documentos y multimedia: nada que ejecute código.
_ABRIBLES = set(".pdf .txt .md .docx .xlsx .pptx .odt .ods .odp .rtf .csv .jpg .jpeg .png .gif .webp .bmp "
                ".heic .mp3 .wav .flac .m4a .ogg .mp4 .mkv .avi .mov .webm .zip .rar .7z".split())
_TIPOS = {
    "Imágenes": ".jpg .jpeg .png .gif .webp .bmp .heic .svg .psd .tif .tiff",
    "Videos": ".mp4 .mkv .avi .mov .webm .wmv", "Música": ".mp3 .wav .flac .m4a .ogg .aac",
    "Documentos": ".pdf .doc .docx .txt .md .odt .rtf .epub", "Planillas": ".xls .xlsx .csv .ods",
    "Presentaciones": ".ppt .pptx .odp", "Comprimidos": ".zip .rar .7z .tar .gz",
    "Instaladores": ".exe .msi .msix .appx .apk .iso"}
_DE_TIPO = {e: tipo for tipo, todas in _TIPOS.items() for e in todas.split()}
_CLASES = {"Imágenes": "imagen imagenes foto fotos fotografia fotografias", "Videos": "video videos pelicula peliculas", "Música": "musica cancion canciones audio audios",
           "Documentos": "documento documentos", "Planillas": "planilla planillas excel", "Presentaciones": "presentacion presentaciones powerpoint",
           "Comprimidos": "comprimido comprimidos", "Instaladores": "instalador instaladores"}
_CLASES = {palabra: tipo for tipo, palabras in _CLASES.items() for palabra in palabras.split()}
_QUIETOS = {".lnk", ".url", ".ini", ".crdownload", ".part", ".tmp", ".partial"}
_PARTE = 7000


def _permitidas():
    """Las personales, las que sumó el usuario y las de sus proyectos."""
    pasadas = servicios.adjuntos.carpetas() if hasattr(servicios, "adjuntos") else {}
    return {**pasadas, **carpetas.autorizadas(servicios.ajustes["carpetas"]), **servicios.proyectos.carpetas()}


def pasado(dicha):
    """El archivo que el usuario le pasó a la charla, si habla de ese. Puede estar fuera de sus carpetas: lo eligió él."""
    return servicios.adjuntos.archivo(dicha) if hasattr(servicios, "adjuntos") else None


def _cuidar(*rutas):
    """Lo protegido de un proyecto no se cambia, no se mueve y no se borra."""
    servicios.proyectos.cuidar(*rutas)


def _alcance(ruta="", carpeta="", archivos=(), destino="", accion="", nueva=False, **_):
    """Las carpetas que toca, para las reglas de permisos. nueva: si es algo que se va a crear."""
    lugares = []
    if accion in ("mover", "copiar", "renombrar"):
        lugares = [(x, de.is_dir()) for de, a in _pares(accion, archivos, destino) for x in (de if de.is_dir() else de.parent, a.parent)]
    elif carpeta:
        lugares = [(_ubicar(carpeta), False)]
    else:
        rutas = [_ubicar(ruta, nueva)] if ruta else _todas(archivos)
        lugares = [(p if p.is_dir() else p.parent, p.is_dir()) for p in rutas]
    return [Alcance("carpeta", str(p), f"en la carpeta {p.name}", entera) for p, entera in dict(lugares).items()]


def _ubicar(dicha, nueva=False):
    if not nueva and (suyo := pasado(dicha)):
        return suyo
    try:
        return carpetas.ubicar(dicha, _permitidas(), nueva)
    except FileNotFoundError:
        return _por_nombre(dicha)


def _por_nombre(dicha):
    """El modelo dio un nombre sin la carpeta correcta, o solo una parte («presupuesto»): si hay uno solo así, es ese."""
    nombre, limite = normal(re.split(r"[\\/]", dicha.strip().strip('"'))[-1]), time.monotonic() + 3
    # Con extensión, el nombre es completo: «carta.docx» no puede terminar siendo «carta de Ana.docx».
    palabras = [] if re.search(r"\.[a-z]\w{0,4}$", nombre) else re.findall(r"[^\W_]+", nombre)
    iguales, parecidos = {}, {}
    for base in _permitidas().values():
        for p in _recorrer(base):
            if nombre in (normal(p.name), normal(p.stem)):
                iguales[p] = True
            elif palabras and set(palabras) <= set(re.findall(r"[^\W_]+", normal(p.stem))):
                parecidos[p] = True
            if time.monotonic() > limite:
                break
    hallados = list(iguales or parecidos)
    if len(hallados) == 1:
        return carpetas.ubicar(str(hallados[0]), _permitidas())  # pasa por los mismos controles
    if hallados:
        raise ValueError(f"hay varios que se llaman así: {'; '.join(map(str, hallados[:6]))}. Di cuál")
    primera = re.split(r"[\\/]", dicha.strip().strip('"'))[0]
    if es_programa(primera):  # «Bloc de notas/Hola mundo.txt»
        raise MalPedido(f"{primera} es un programa, no un archivo ni una carpeta: ábrelo con abrir_programa, y escribe ahí con escribir_texto")
    raise ValueError(f"no existe {dicha}. Mira con ver_carpeta o buscar_archivos qué hay")


_MUCHOS = 500


def _todas(archivos):
    """Las rutas de verdad. «Descargas/*.txt» son todos los que haya así."""
    rutas = {}
    for dicha in archivos:
        lugar, _, patron = dicha.strip().strip('"').replace("\\", "/").rpartition("/")
        if not re.search(r"[*?]", patron):
            rutas[_ubicar(dicha)] = True
            continue
        if not lugar or re.search(r"[*?]", lugar):
            raise MalPedido(f"no sé en qué carpeta buscar {dicha}: escríbelo como «Descargas/*.txt»")
        carpeta = _ubicar(lugar)
        patron = "*" if patron == "*.*" else patron
        hallados = [p for p in sorted(carpeta.iterdir()) if fnmatch.fnmatch(normal(p.name), normal(patron)) and not p.name.startswith((".", "~$"))
                    and p.name.lower() != "desktop.ini" and not carpetas.reservada(p)] if carpeta.is_dir() else []
        if not hallados:
            raise ValueError(f"no hay ningún {patron} en {carpeta.name}")
        rutas |= dict.fromkeys(hallados, True)
    if len(rutas) > _MUCHOS:
        raise ValueError(f"son {len(rutas)} archivos: de a {_MUCHOS} como máximo")
    return list(rutas)


def _tamano(n):
    for unidad in ("bytes", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {unidad}"
        n /= 1024
    return f"{n:.1f} GB"


def _linea(p):
    try:
        s = p.stat()
    except OSError:
        return str(p)
    detalle = "carpeta" if p.is_dir() else _tamano(s.st_size)
    return f"{p} ({detalle}, {en_palabras(datetime.fromtimestamp(s.st_mtime))})"


# ---------- Buscar y mirar ----------

def _vedada(p, vedadas):
    return any(p == v or v in p.parents for v in vedadas)


def _recorrer(base):
    vedadas = servicios.permisos.vedadas()
    if carpetas.reservada(base) or _vedada(base, vedadas):
        return
    for raiz, dirs, archivos in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d.lower() != "node_modules"
                   and not carpetas.reservada(Path(d)) and Path(raiz, d) not in vedadas]
        for nombre in dirs + archivos:
            yield Path(raiz, nombre)


def _por_contenido(palabras, bases, cuantos):
    """Busca dentro de los documentos con el índice que ya mantiene Windows."""
    import comtypes.client
    lugares = " OR ".join("SCOPE='file:{}'".format(str(b).replace("'", "''")) for b in bases)
    condicion = " AND ".join(f"CONTAINS(*, '\"{p}*\"')" for p in palabras)  # solo letras y números
    try:
        conexion = comtypes.client.CreateObject("ADODB.Connection", dynamic=True)
        conexion.Open("Provider=Search.CollatorDSO;Extended Properties='Application=Windows';")
        filas = conexion.Execute(f"SELECT TOP {cuantos} System.ItemPathDisplay FROM SystemIndex "
                                 f"WHERE ({lugares}) AND {condicion} ORDER BY System.DateModified DESC")[0]
        hallados = []
        while not filas.EOF:
            hallados.append(Path(filas.Fields(0).Value))
            filas.MoveNext()
        conexion.Close()
        return hallados
    except Exception:
        return []  # el buscador de Windows está apagado


def _nombradas(lugares, bases):
    """De esas carpetas y las que las contienen, las que nombró el usuario. bases: el nombre de cada carpeta autorizada."""
    pedido = normal(trabajo().pedido)

    def la_nombro(nombre):
        letras = r"\W+".join(re.findall(r"[^\W_]+", normal(nombre)))
        # «Las imágenes» no nombra a la carpeta Imágenes; «las de Imágenes», sí.
        antes = r"(?:carpeta|en|de|desde|a) (?:mis? )?" if letras in _CLASES else ""
        return bool(letras and re.search(rf"\b{antes}{letras}\b", pedido))
    cerca = {d for x in lugares for d in (x, *x.parents) if d in bases or any(b in d.parents for b in bases)}
    suyas = {d for d in cerca if la_nombro(bases.get(d, d.name))}
    # «En Documentos hay una carpeta Casa» habla de Casa, y no de todo Documentos.
    return {d for d in suyas if d not in bases or not any(d in otra.parents for otra in suyas)}


@herramienta("Buscando «{texto}» en tus archivos",
             "Busca archivos y carpetas por nombre, por tipo, y también por lo que dicen los documentos.", "leer", lee=True, alcance=_alcance,
             texto=texto("Palabras del nombre o del contenido, el tipo, o las dos cosas: «contrato pdf», «imágenes», «mp3 wav»"),
             carpeta=texto("Solo en esta carpeta", opcional=True))
def buscar_archivos(texto, carpeta=""):
    dichas = re.findall(r"\w+", normal(texto))
    if not dichas:
        raise ValueError("falta qué buscar")
    # Los tipos son alternativas («jpg png» es cualquiera de los dos); las demás palabras tienen que estar todas.
    tipos = {f".{x}" for x in dichas if f".{x}" in _DE_TIPO} | {e for x in dichas if x in _CLASES for e in _TIPOS[_CLASES[x]].split()}
    clases, palabras = [x for x in dichas if x in _CLASES], [x for x in dichas if x not in _CLASES and f".{x}" not in _DE_TIPO]
    bases = [_ubicar(carpeta)] if carpeta else list(_permitidas().values())
    limite, hallados, completa = time.monotonic() + 10, {}, True
    for base in bases:
        for n, p in enumerate(_recorrer(base)):
            if n % 500 == 0:
                trabajo().comprobar()
            nombre, ruta = normal(p.name), normal(str(p.relative_to(base)))
            # Es de ese tipo, o alguna palabra está en el nombre; el resto puede ser de la carpeta.
            if all(x in ruta for x in palabras) and (p.suffix.lower() in tipos or any(x in nombre for x in clases or palabras * (not tipos))):
                hallados[p] = p.stat().st_mtime if p.exists() else 0
            if time.monotonic() > limite:
                completa = False
                break
    suyas = {ruta: nombre for nombre, ruta in _permitidas().items()}
    lugar = {p: p if p.is_dir() else p.parent for p in hallados}
    habla_de = set() if carpeta else _nombradas(set(lugar.values()), suyas)
    adentro = {d for d in lugar.values() if any(x == d or x in d.parents for x in habla_de)}
    # «Las imágenes» de una carpeta no son todas las que hay: las de afuera se cuentan aparte.
    afuera = Counter(suyas.get(p.parent, p.parent.name) for p in hallados if lugar[p] not in adentro) if adentro else {}
    hallados = {p: cuando for p, cuando in hallados.items() if not adentro or lugar[p] in adentro}
    en = f" en {' y '.join(sorted(suyas.get(d, d.name) for d in habla_de))}" if adentro else ""
    nombres = sorted(hallados, key=hallados.get, reverse=True)[:15]
    vedadas = servicios.permisos.vedadas()
    dentro = [p for p in (_por_contenido(palabras, bases, 10) if palabras else [])
              if p not in hallados and not carpetas.reservada(p) and not _vedada(p, vedadas) and (not tipos or p.suffix.lower() in tipos)][:8]
    cuantos = f"Son {len(hallados)}{en}; van los {len(nombres)} más nuevos" if len(hallados) > len(nombres) else f"Hay {len(hallados)}{en}, del más nuevo al más viejo"
    partes = [f"{cuantos}:\n" + "\n".join(map(_linea, nombres))] if nombres else []
    lugares = Counter(suyas.get(p.parent, p.parent.name) for p in hallados)
    if len(lugares) > 1:
        partes.append(f"Ojo, están en carpetas distintas: {'; '.join(f'{n} en {d}' for d, n in lugares.most_common(6))}.")
    if afuera:
        partes.append(f"Hay otros {sum(afuera.values())} en carpetas de las que el usuario no habló ({'; '.join(f'{n} en {d}' for d, n in afuera.most_common(6))}).")
    if dentro:
        partes.append("Lo mencionan adentro:\n" + "\n".join(map(_linea, dentro)))
    if not completa:
        partes.append("Hay muchos archivos y no llegué a mirar todos.")
    if not hallados and not dentro:
        raise ValueError(f"no hay archivos que coincidan con «{texto}» en "
                         f"{carpeta or ', '.join(_permitidas())}{' hasta donde llegué a mirar' * (not completa)}")
    return "\n\n".join(partes)


@herramienta("Mirando la carpeta {carpeta}",
             "Lista lo que hay en una carpeta, lo más nuevo primero.", "leer", lee=True, alcance=_alcance,
             carpeta=texto("Nombre o ruta, por ejemplo Descargas o Documentos/Facultad"))
def ver_carpeta(carpeta):
    p = _ubicar(carpeta)
    if not p.is_dir():
        raise ValueError(f"{p.name} es un archivo: usa leer_archivo")
    cosas = sorted((x for x in p.iterdir() if not x.name.startswith(".") and x.name != "desktop.ini"),
                   key=lambda x: x.stat().st_mtime, reverse=True)
    cuenta = f"{sum(x.is_dir() for x in cosas)} carpetas y {sum(x.is_file() for x in cosas)} archivos"
    de_cada = Counter(_DE_TIPO[x.suffix.lower()].lower() for x in cosas if x.suffix.lower() in _DE_TIPO and x.is_file())
    if len(cosas) > 5 and de_cada:
        cuenta += f" ({', '.join(f'{n} {tipo}' for tipo, n in de_cada.most_common())})"
    filas = "\n".join(f"- {_linea(x).removeprefix(str(p) + os.sep)}" for x in cosas[:40])
    return f"{p}: {cuenta}" + (f"\n{filas}" if filas else "") + ("\n(y más)" if len(cosas) > 40 else "")


def _categoria_lectura(ruta, parte=1):
    p = _ubicar(ruta)
    if _SENSIBLE.search(normal(p.name)):
        return "sensible"
    if p.is_file() and p.suffix.lower() in documentos.LEGIBLES and dato_sensible(_contenido(p)):
        return "sensible"
    return "leer"


def _contenido(p):
    leidos = trabajo().datos.setdefault("leidos", {})  # se lee una vez por pedido
    clave = (p, p.stat().st_mtime)
    if clave not in leidos:
        try:
            leidos[clave] = documentos.leer(p)
        except ValueError as e:
            if re.search(r"\babri(?:r|me|lo|la|melo|mela)*\b|\babre(?:me|lo|la|melo|mela)?\b", normal(trabajo().pedido)):
                raise ValueError(f"{e}. Pero el usuario pidió abrirlo, no leerlo: ábrelo con abrir_archivo") from None
            raise
    return leidos[clave]


def entero_de(ruta):
    """Todo el texto de un archivo que ya se autorizó leer."""
    return _contenido(_ubicar(ruta))


def _vista_lectura(ruta, parte=1):
    motor = trabajo().datos.get("motor", "local")
    return [f"Archivo: {_ubicar(ruta)}", "Parece tener claves o datos personales",
            "Lo lee el modelo de tu PC, no sale de acá" if motor == "local" else
            "Su contenido se enviaría a Claude, fuera de tu PC"]


def es_una_foto(ruta, **_):
    """Una imagen guardada no se lee como un documento ni se busca en internet: se mira."""
    if not re.search(r"\.(?:png|jpe?g|webp|gif)$", ruta.strip(' "'), re.IGNORECASE):
        return None
    try:
        p = _ubicar(ruta)
    except (ValueError, OSError):
        return None
    return ("mirar_imagen", {"ruta": str(p), "pregunta": trabajo().pedido[:800]}) if p.is_file() else None


@herramienta("Leyendo {ruta}",
             "Lee el texto de un documento: txt, Word, Excel, PowerPoint, PDF y otros.", _categoria_lectura,
             lee=True, en_realidad=es_una_foto, vista=_vista_lectura, alcance=_alcance, ruta=texto("Ruta o nombre del archivo"),
             parte=entero("Si es largo viene en partes: cuál leer", 1, 500, opcional=True))
def leer_archivo(ruta, parte=1):
    p = _ubicar(ruta)
    if p.is_dir():
        raise ValueError("es una carpeta: usa ver_carpeta")
    contenido = _contenido(p)
    partes = max(1, -(-len(contenido) // _PARTE))
    if parte > partes:
        raise ValueError(f"ese archivo tiene {partes} partes")
    trozo = contenido[(parte - 1) * _PARTE:parte * _PARTE]
    return Resultado(f"{p.name}, parte {parte} de {partes}:\n{trozo or '(vacío)'}", ajeno=f"el archivo {p.name}")


def _es_un_programa(ruta, mostrar=False, **_):
    """«Bloc de notas» como si fuera un archivo: es el programa, salvo que haya un archivo que se llame así."""
    if not mostrar and es_programa(ruta):
        try:
            _ubicar(ruta)
        except ValueError:
            return "abrir_programa", {"nombre": ruta}


_MEJORES = ("fotos", "photos", "bloc de notas", "notepad")  # si el programa elegido ya no está y Windows ofrece varios


def _con_que(p, nombre):
    """(nombre, cuál) del programa que dijo, entre los que Windows ofrece para abrirlo."""
    hay, dicho = abrir.con_que(p.suffix), normal(nombre)
    uno = next((x for x in hay if normal(x[0]) == dicho), None) or next((x for x in hay if dicho in normal(x[0]) or normal(x[0]) in dicho), None)
    if not uno:
        raise ValueError(f"Windows no ofrece {nombre} para abrir archivos {p.suffix}. Ofrece: {', '.join(dict.fromkeys(n for n, _ in hay)) or 'ninguno'}")
    return uno


@herramienta(lambda ruta, con, mostrar: f"Mostrando dónde está {ruta}" if mostrar else f"Abriendo {ruta}{f' con {con}' if con else ''}",
             "Abre un documento, imagen, audio, video o carpeta con su programa o con el que diga el usuario, o muestra dónde está en el Explorador de archivos.",
             "abrir", manos=True, alcance=_alcance, en_realidad=_es_un_programa, nombrado=lambda ruta, **_: lo_dijo_el_usuario(_ubicar(ruta).stem, 1),
             ruta=texto("Ruta o nombre del archivo"), con=texto("Con qué programa, si pidió uno: «Paint»", largo=60, opcional=True),
             mostrar=si_no("true para no abrirlo y mostrar dónde está, marcado en su carpeta", opcional=True))
def abrir_archivo(ruta, con="", mostrar=False):
    p, antes, aviso = _ubicar(ruta), ventanas.ventanas(), ""
    if mostrar:
        abrir.en_su_carpeta(p)
        v = esperar_ventana(antes, lambda v: v.exe == "explorer.exe" and normal(p.parent.name) in normal(v.titulo))
        return Resultado(f"{p.name} está en {p.parent}. " + (f"Lo dejé marcado en su carpeta: {v}" if v else "Todavía no veo la ventana de su carpeta"), bool(v))
    if not p.is_dir() and p.suffix.lower() not in _ABRIBLES:
        raise ValueError(f"por seguridad no abro archivos {p.suffix or 'sin extensión'}")
    if con and not p.is_dir():
        abrir.archivo_con(p, _con_que(p, con)[1])
    else:
        try:
            abrir.archivo(p)
        except OSError as e:
            hay = abrir.con_que(p.suffix) if getattr(e, "winerror", 0) in (2, 1155, 1156) else []
            if not hay:
                raise ValueError(f"Windows no tiene con qué abrir archivos {p.suffix}") from None
            nombre, cual = next((x for x in hay[:4] if normal(x[0]) in _MEJORES), hay[0])
            abrir.archivo_con(p, cual)
            aviso = f". El programa que Windows tenía elegido para los {p.suffix} ya no está, así que usé {nombre}"
    v = esperar_ventana(antes, lambda v: normal(p.stem) in normal(v.titulo) or normal(p.name) in normal(v.titulo) or con and normal(con) in normal(f"{v.programa} {v.titulo}"))
    if v:
        return Resultado(f"Abrí {p.name}: {v}, en el monitor {v.monitor}{aviso}", True)
    return Resultado(f"Le pedí a Windows que abra {p.name}, pero todavía no veo su ventana{aviso}", False)


# ---------- Crear y ordenar ----------

@reversion("a_papelera")
def _a_papelera(rutas):
    papelera.mandar(rutas)
    return "Lo que había creado está en la Papelera"


@reversion("recuperar")
def _recuperar(rutas):
    return "Recuperé " + ", ".join(p.name for p in papelera.recuperar(rutas))


@reversion("mover")
def _volver_a_mover(pares, carpetas_nuevas=()):
    for de, a in reversed(pares):
        if Path(de).exists():
            raise ValueError(f"ya hay otro {Path(de).name} en su lugar original")
        Path(de).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(a, de)
    for c in carpetas_nuevas:
        try:
            Path(c).rmdir()  # solo si quedó vacía
        except OSError:
            pass
    return f"{len(pares)} archivos en su lugar original"


@reversion("contenido")
def _volver_contenido(ruta, respaldo):
    shutil.copyfile(respaldo, ruta)
    return f"{Path(ruta).name} como estaba"


def _es_codigo(ruta, contenido):
    """«gastos.py» se crea con la herramienta que sabe de código: revisa que esté bien escrito y arma el proyecto."""
    from herramientas import proyectos
    return ("editar_codigo", {"ruta": ruta, "despues": contenido}) if proyectos.es_codigo(ruta) else None


@herramienta("Creando {ruta}",
             "Crea un archivo nuevo: .txt, .md, .csv (para Excel) o .docx (Word). En Word, una línea que "
             "empieza con # es un título. Para código, usa editar_codigo.", "ordenar", alcance=functools.partial(_alcance, nueva=True), en_realidad=_es_codigo,
             ruta=texto("Carpeta y nombre, por ejemplo Documentos/ideas.docx"),
             contenido=texto("Todo el texto del archivo", largo=1_000_000))
def crear_archivo(ruta, contenido):
    p = _ubicar(ruta, nueva=True)
    if not p.suffix:
        p = p.with_suffix(".txt")
    if p.suffix.lower() not in documentos.CREABLES:
        raise MalPedido(f"con esta herramienta puedo crear {', '.join(sorted(documentos.CREABLES))}. Un {p.suffix} sí se puede: hazlo con correr_programa, con un programa que lo guarde como save(\"{p.name}\")")
    if p.exists():
        raise ValueError(f"ya existe {p}. Elige otro nombre, o usa cambiar_archivo")
    _cuidar(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    documentos.crear(p, contenido)
    cambios.mostrar(trabajo(), p, None, contenido)
    esperado = re.sub(r"(?m)^#{1,3}\s|\*\*", "", contenido) if p.suffix.lower() == ".docx" else contenido
    return Resultado(f"Creé {p} ({_tamano(p.stat().st_size)})", documentos.leer(p).split() == esperado.split(),
                     {"con": "a_papelera", "rutas": [str(p)]})


def _nombre_de_word(nombre, contenido):
    """El que le puso, o cómo empieza lo que dice."""
    dicho = re.sub(r"\.docx?$", "", nombre.strip(), flags=re.IGNORECASE) or " ".join(re.sub(r"^#+\s*", "", contenido.strip()).split()[:6])
    limpio = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", dicho).split())[:60].strip(" .,;")
    return limpio or "Documento"


@herramienta("Creando un documento de Word",
             "Crea un documento de Word (.docx) con el texto que le pases, lo guarda en Documentos y lo deja abierto. Una línea que empieza con # es un título. "
             "Sirve también si Word no está instalado.", "ordenar", manos=True, alcance=lambda **_: _alcance(ruta="Documentos/Documento.docx", nueva=True),
             nombre=texto("Cómo se llama, sin la carpeta. Si no lo dijo, déjalo vacío", largo=80, opcional=True), texto=texto("Todo lo que tiene que decir. Vacío, para un documento en blanco", largo=200_000, opcional=True))
def crear_word(nombre="", texto=""):
    base = _nombre_de_word(nombre, texto)
    p = next(x for n in range(1, 1000) if not (x := _ubicar(f"Documentos/{base}{f' ({n})' if n > 1 else ''}.docx", nueva=True)).exists())
    _cuidar(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    antes = ventanas.ventanas()
    documentos.crear(p, texto or " ")
    cambios.mostrar(trabajo(), p, None, texto)
    vuelta = {"con": "a_papelera", "rutas": [str(p)]}
    try:
        abrir.archivo(p)
    except OSError:
        return Resultado(f"Creé {p}. Windows no tiene con qué abrir documentos de Word", True, vuelta, dicho=f"Creé «{p.stem}» en Documentos, pero Windows no tiene con qué abrirlo.")
    v = esperar_ventana(antes, lambda v: normal(p.stem) in normal(v.titulo))
    con = f" y lo abrí con {v.programa}" if v else ". Le pedí a Windows que lo abra, pero todavía no veo su ventana"
    return Resultado(f"Creé {p}{con}", True, vuelta, dicho=f"Listo, creé «{p.stem}» en Documentos{con}.")


_NO_SE_SACAN = {".lnk", ".url", ".scf", ".library-ms", ".searchconnector-ms"}  # Windows los abre solo con mirar la carpeta


def _de_adentro(p):
    """[(ruta adentro, tamaño, cómo leerlo)] de un comprimido, y con qué cerrarlo."""
    if p.suffix.lower() == ".zip":
        z = zipfile.ZipFile(p)
        if any(x.flag_bits & 1 for x in z.infolist()):
            raise ValueError("ese zip tiene contraseña: ábrelo tú, que la contraseña no pasa por la charla")
        return [(x.filename, x.file_size, functools.partial(z.open, x)) for x in z.infolist() if not x.is_dir() and x.external_attr >> 28 != 0xA], z
    if re.search(r"\.(?:tar|tgz|tbz2|txz|tzst|tar\.\w+)$", p.name.lower()):
        z = tarfile.open(p)
        return [(x.name, x.size, functools.partial(z.extractfile, x)) for x in z.getmembers() if x.isfile()], z
    raise MalPedido(f"los {p.suffix} no los abro con esto: prueba con correr_programa y la librería {'rarfile' if p.suffix.lower() == '.rar' else 'py7zr'}, pasándole el archivo")


@herramienta("Descomprimiendo {archivo}", "Saca lo que hay adentro de un .zip o un .tar.gz y lo deja en una carpeta nueva. Sirve para los programas que vienen en un zip y no se instalan.", "ordenar",
             alcance=lambda archivo, destino="": _alcance(ruta=archivo) + (_alcance(ruta=destino, nueva=True) if destino else []),
             archivo=texto("El comprimido: su ruta o su nombre", largo=300), destino=texto("En qué carpeta. Si no la dijo, al lado del comprimido", largo=300, opcional=True))
def descomprimir_archivo(archivo, destino=""):
    from herramientas.descargas import _de_donde, _marcar
    p, t = _ubicar(archivo), trabajo()
    en = _ubicar(destino, nueva=True) if destino else p.parent
    try:
        hay, z = _de_adentro(p)
    except (zipfile.BadZipFile, tarfile.TarError, OSError) as e:
        raise ValueError(f"no pude abrir {p.name}: está dañado o no es un comprimido ({e})") from None
    with z:
        pesa = sum(n for _, n, _ in hay)
        if len(hay) > 50_000 or pesa > shutil.disk_usage(p.parent).free - 2 * 2**30:
            raise ValueError(f"adentro hay {len(hay)} archivos que ocupan {_tamano(pesa)}: es demasiado para el lugar que queda")
        rutas = [(nombre, n, leer, [x for x in nombre.replace("\\", "/").split("/") if x not in ("", ".")]) for nombre, n, leer in hay]
        if raro := next((nombre for nombre, _, _, partes in rutas if ".." in partes or not partes or any(re.search(r'[<>:"|?*\x00-\x1f]|[. ]$', x) for x in partes)), ""):
            raise ValueError(f"trae un archivo que quiere salirse de su carpeta ({raro[:80]}), así que no lo toqué")
        primeras = {partes[0] for *_, partes in rutas}
        junto = len(primeras) == 1 and all(len(partes) > 1 for *_, partes in rutas)  # ya trae su propia carpeta
        carpeta = _libre(en / (primeras.pop() if junto else p.name.split(".tar")[0].removesuffix(p.suffix)))
        _cuidar(carpeta)
        vino, van, salteados = _de_donde(p), 0, 0
        try:
            for i, (_, n, leer, partes) in enumerate(rutas):
                t.comprobar()
                a = carpeta.joinpath(*partes[1 if junto else 0:])
                if a.suffix.lower() in _NO_SE_SACAN or a.name.lower() in ("desktop.ini", "autorun.inf"):
                    salteados += 1
                    continue
                a.parent.mkdir(parents=True, exist_ok=True)
                with leer() as de, open(a, "wb") as para:
                    while trozo := de.read(1 << 20):
                        van += len(trozo)
                        if van > pesa + 2**20:
                            raise ValueError("adentro hay más de lo que dice: no lo saqué")
                        para.write(trozo)
                if vino and a.suffix.lower() in (".exe", ".msi", ".bat", ".cmd", ".ps1", ".dll"):
                    _marcar(a, f"https://{vino}/")  # así Windows lo revisa antes de abrirlo, como si se bajara suelto
                if i % 200 == 199:
                    t.emitir("salida", texto=f"{i + 1} de {len(rutas)} archivos", comando="descomprimir")
        except BaseException:
            shutil.rmtree(carpeta, ignore_errors=True)
            raise
    programas_ = [x.name for x in carpeta.rglob("*.exe")][:6]
    return Resultado(f"Quedó en {carpeta}: {len(rutas) - salteados} archivos, {_tamano(van)}" + (f". Programas que trae: {', '.join(programas_)}" if programas_ else "")
                     + (f". No saqué {salteados} accesos directos" if salteados else ""), carpeta.is_dir(), {"con": "a_papelera", "rutas": [str(carpeta)]}, ajeno=f"el comprimido {p.name}")


@herramienta("Creando la carpeta {ruta}", "Crea una carpeta vacía.", "ordenar", alcance=functools.partial(_alcance, nueva=True),
             ruta=texto("Dónde y cómo se llama, por ejemplo Documentos/Facultad/Apuntes"))
def crear_carpeta(ruta):
    p = _ubicar(ruta, nueva=True)
    if p.is_dir():
        return Resultado(f"{p} ya existía", True)
    _cuidar(p)
    p.mkdir(parents=True)
    return Resultado(f"Creé la carpeta {p}", p.is_dir(), {"con": "mover", "pares": [], "carpetas_nuevas": [str(p)]})


def _respaldar(p):
    carpeta = CARPETA / "respaldos"
    carpeta.mkdir(parents=True, exist_ok=True)
    copia = carpeta / f"{datetime.now():%Y%m%d-%H%M%S-%f} {p.name}"
    shutil.copy2(p, copia)
    for vieja in sorted(carpeta.iterdir())[:-100]:
        vieja.unlink()
    return str(copia)


@herramienta("Cambiando {ruta}",
             "Agrega texto al final de un archivo de texto, o reemplaza todo su contenido.",
             lambda ruta, contenido, modo: "ordenar" if modo == "agregar" else "borrar", alcance=_alcance,
             vista=lambda ruta, contenido, modo: [f"Archivo: {_ubicar(ruta)}", "Se guarda una copia de cómo está ahora",
                                                  f"Contenido nuevo: {contenido[:400]}"],
             ruta=texto("Ruta o nombre del archivo"), contenido=texto("El texto", largo=60000),
             modo=texto("Qué hacer", ["agregar", "reemplazar"]))
def cambiar_archivo(ruta, contenido, modo):
    p = _ubicar(ruta)
    if p.suffix.lower() not in (".txt", ".md", ".csv"):
        raise MalPedido(f"con esto solo cambio archivos .txt, .md y .csv. Para {p.name} usa editar_codigo")
    _cuidar(p)
    respaldo, antes = _respaldar(p), documentos.leer(p)
    final = contenido if modo == "reemplazar" else antes.rstrip("\r\n") + "\n" * bool(antes) + contenido
    p.write_text(final, encoding="utf-8-sig" if p.suffix.lower() == ".csv" else "utf-8", newline="\r\n")
    cambios.mostrar(trabajo(), p, antes, final)
    return Resultado(f"{p.name}: {'agregué el texto' if modo == 'agregar' else 'reemplacé el contenido'}",
                     documentos.leer(p).split() == final.split(),
                     {"con": "contenido", "ruta": str(p), "respaldo": respaldo})


def _libre(p):
    """Nunca pisa un archivo: si ya hay uno igual, agrega un número."""
    n, base = 2, p
    while p.exists():
        p = base.with_name(f"{base.stem} ({n}){base.suffix}")
        n += 1
    return p


def _hacer(pares, copiar=False):
    """Mueve o copia. Devuelve (hechos, carpetas creadas, fallas). Si se cancela, frena en el acto."""
    hechos, nuevas, fallas = [], [], []
    for de, a in pares:
        if trabajo().cancelado:
            break
        try:
            if not a.parent.exists():
                a.parent.mkdir(parents=True)
                nuevas.append(str(a.parent))
            a = _libre(a)
            if copiar:
                (shutil.copytree if de.is_dir() else shutil.copy2)(de, a)
            else:
                shutil.move(de, a)
            hechos.append([str(de), str(a)])
        except OSError as e:
            fallas.append(f"{de.name} ({'está en uso' if getattr(e, 'winerror', 0) == 32 else e.strerror or e})")
    return hechos, nuevas, fallas


def _descargas():
    base = carpetas.personales().get("Descargas")
    if not base or str(base).startswith("\\\\") or carpetas.reservada(base.resolve()):
        raise ValueError("no encuentro una carpeta local de Descargas")
    return base.resolve()


def _propuesta(p):
    tipo = _DE_TIPO.get(p.suffix.lower())
    if (not tipo or p.suffix.lower() not in _ABRIBLES or p.name.startswith((".", "~", " "))
            or _SENSIBLE.search(normal(p.name.replace("_", " "))) or set("{}").intersection(p.name)):
        return None
    destino = p.parent / tipo
    try:
        s = p.lstat()
        if (s.st_file_attributes & (2 | 4 | 1024) or not p.is_file() or destino.resolve() != destino
                or destino.is_file() or os.path.lexists(destino / p.name)):
            return None
        _cuidar(p, destino / p.name)
    except (OSError, ValueError, RuntimeError, Bloqueo):
        return None
    datos = (str(p), s.st_dev, s.st_ino, s.st_mtime_ns, s.st_size, tipo)
    return {"nombre": p.name, "destino": tipo, "marca": hashlib.sha256(repr(datos).encode()).hexdigest()}


def vista_descargas():
    """Solo nombres y metadatos, al pedir la vista previa. No se abre ningún archivo."""
    filas = []
    for p in _descargas().iterdir():
        if f := _propuesta(p):
            filas.append(f)
            if len(filas) == 100:
                break
    return sorted(filas, key=lambda f: (f["destino"], f["nombre"].casefold()))


def _pares(accion, archivos, destino):
    marcas = trabajo().datos.get("seleccion_descargas")
    if marcas:
        # Nunca buscar un homónimo si el original desapareció mientras se pedía permiso.
        base, pares = _descargas(), []
        for ruta in archivos:
            p = base / Path(ruta).name
            f = _propuesta(p)
            if (accion != "mover" or not f or f["marca"] not in marcas.split(",")
                    or ruta != "Descargas/" + p.name or destino != "Descargas/" + f["destino"]):
                raise ValueError("Descargas cambió, revisa la selección de nuevo")
            pares.append((p, base / f["destino"] / p.name))
        return pares
    de = _todas(archivos)
    raices = {b.resolve() for b in _permitidas().values()}
    for p in de:
        if p in raices:
            raise ValueError(f"{p.name} es una de tus carpetas principales: no la muevo")
    if accion == "renombrar":
        if len(de) != 1:
            raise ValueError("para renombrar, de a un archivo")
        nombre = re.split(r"[\\/]", destino)[-1]
        a = de[0].with_name(nombre)
        if de[0].is_file() and a.suffix.lower() != de[0].suffix.lower():
            a = a.with_name(a.name + de[0].suffix)  # la extensión no se cambia
        a = _ubicar(str(a), nueva=True)
        _cuidar(de[0], a)
        return [(de[0], a)]
    # Una carpeta dicha sin lugar («Fotos») es la que está junto a esos archivos.
    suelta = not re.search(r"[\\/:]", destino) and (normal(destino) not in map(normal, _permitidas())
                                                   or bool(re.search(rf"\b(?:una|otra) (?:carpeta )?(?:llamada )?{re.escape(normal(destino))}\b", normal(trabajo().pedido))))
    d = _ubicar(str(de[0].parent / destino) if suelta else destino, nueva=True)
    if d.is_file():
        raise ValueError("el destino debe ser una carpeta")
    if any(p == d or p in d.parents for p in de):
        raise ValueError("no puedo mover una carpeta dentro de sí misma")
    _cuidar(*(d / p.name for p in de), *(de if accion == "mover" else ()))
    return [(p, d / p.name) for p in de]


def _categoria_orden(accion, archivos, destino):
    """Mover algo que el usuario no nombró, ni a él ni a su carpeta, se pregunta: puede ser un malentendido."""
    if trabajo().datos.get("seleccion_descargas"):
        return "ordenar_muchos"
    raices = {b.resolve() for b in _permitidas().values()}

    def nombrado(p):
        lugares = [x for x in p.parents if any(b == x or b in x.parents for b in raices)]
        return any(lo_dijo_el_usuario(x, 0.5) for x in (p.stem, *(_nombre_comun(y) for y in lugares)))
    rutas = _todas(archivos)
    if len(rutas) > 5 or (accion != "copiar" and not all(map(nombrado, rutas))):
        return "ordenar_muchos"
    return "ordenar"


def _nombre_comun(p):
    return next((n for n, b in _permitidas().items() if b.resolve() == p), p.name)


@herramienta(lambda accion, archivos, destino: {
                 "mover": f"Moviendo {archivos} a {destino}", "copiar": f"Copiando {archivos} a {destino}",
                 "renombrar": f"Cambiando el nombre de {archivos} a {destino}"}.get(accion, "Ordenando archivos"),
             "Mueve o copia archivos y carpetas a otra carpeta, o renombra uno. Si la carpeta no existe, la "
             "crea. Nunca pisa otro archivo.", _categoria_orden, alcance=_alcance,
             vista=lambda accion, archivos, destino: [f"{accion.capitalize()} {de.name} → {a}"
                                                      for de, a in _pares(accion, archivos, destino)],
             accion=texto("Qué hacer", ["mover", "copiar", "renombrar"]),
             archivos=lista("Rutas o nombres. «Descargas/*.pdf» son todos los de ese tipo"),
             destino=texto("Carpeta de destino, o el nombre nuevo"))
def organizar_archivos(accion, archivos, destino):
    pares = _pares(accion, archivos, destino)
    hechos, nuevas, fallas = _hacer(pares, accion == "copiar")
    if not hechos:
        raise RuntimeError(f"no pude {accion}: {'; '.join(fallas) or 'se canceló'}")
    bien = all(Path(a).exists() and (accion == "copiar" or not Path(de).exists()) for de, a in hechos)
    deshacer = ({"con": "a_papelera", "rutas": [a for _, a in hechos]} if accion == "copiar" else
                {"con": "mover", "pares": hechos, "carpetas_nuevas": nuevas})
    dicho = "; ".join(f"{Path(de).name} → {a}" for de, a in hechos[:10])
    return Resultado(f"{accion.capitalize()}: {len(hechos)} listos ({dicho})"
                     + (f". Con problemas: {'; '.join(fallas)}" if fallas else ""), bien and not fallas, deshacer)


def _pares_carpeta(carpeta, por):
    p = _ubicar(carpeta)
    if not p.is_dir():
        raise ValueError("eso no es una carpeta")
    pares = []
    for x in sorted(p.iterdir()):
        if x.is_dir() or x.name.startswith((".", "~")) or x.suffix.lower() in _QUIETOS:
            continue
        if por == "tipo":
            lugar = _DE_TIPO.get(x.suffix.lower(), "Otros")
        else:
            fecha = datetime.fromtimestamp(x.stat().st_mtime)
            lugar = f"{fecha.year}/{fecha.month:02} {MESES[fecha.month - 1].capitalize()}"
        pares.append((x, p / lugar / x.name))
    if not pares:
        raise ValueError("no hay archivos sueltos para ordenar ahí")
    _cuidar(*(x for par in pares for x in par))
    return pares


def _vista_orden(carpeta, por):
    pares, cuenta = _pares_carpeta(carpeta, por), {}
    for de, a in pares:
        cuenta.setdefault(a.parent, []).append(de.name)
    return [f"{len(pares)} archivos sueltos de {_ubicar(carpeta)}. Las carpetas y accesos no se tocan"] + [
        f"{lugar.name}: {len(n)} ({', '.join(n[:4])}{'…' if len(n) > 4 else ''})" for lugar, n in cuenta.items()]


# «Las imágenes a una carpeta Imágenes, y los PDF no los muevas»: ordenar todo por tipo no es eso.
_A_SU_CARPETA = re.compile(r"\b(?:a|en) (?:una|la|otra) carpeta \w+|\buna carpeta \w+ con\b")
_QUE_QUEDEN = re.compile(r"\bno (?:(?:los|las|lo|la|me) )*(?:muevas|toques|ordenes)\b|\b(?:deja|dejes|quedan?|queden?)(?:l[oa]s?)?\b.*\b(?:sueltos?|sueltas?|donde esta\w*|ahi|como esta\w*)\b|\b(?:menos|salvo|excepto) (?:los|las|el|la)\b")


@herramienta("Ordenando {carpeta} por {por}",
             "Ordena los archivos sueltos de una carpeta en subcarpetas, por tipo o por mes.", "ordenar_muchos",
             vista=_vista_orden, alcance=_alcance, carpeta=texto("Qué carpeta, por ejemplo Descargas"),
             por=texto("Con qué criterio", ["tipo", "fecha"]))
def ordenar_carpeta(carpeta, por):
    pide = normal(trabajo().pedido)
    if not trabajo().paso_fijo and (_A_SU_CARPETA.search(pide) or _QUE_QUEDEN.search(pide)):
        raise MalPedido("el usuario dijo a qué carpeta va cada cosa, o qué no hay que mover, y esto mueve todo: hazlo con organizar_archivos, una vez por carpeta, y deja lo demás donde está")
    pares = _pares_carpeta(carpeta, por)
    hechos, nuevas, fallas = _hacer(pares)
    bien = all(Path(a).exists() and not Path(de).exists() for de, a in hechos)
    return Resultado(f"Ordené {len(hechos)} de {len(pares)} archivos en {len({Path(a).parent for _, a in hechos})} "
                     "carpetas" + (f". No pude con: {'; '.join(fallas[:8])}" if fallas else ""),
                     bien and not fallas, {"con": "mover", "pares": hechos, "carpetas_nuevas": nuevas[::-1]})


# ---------- Borrar ----------

def _para_borrar(archivos):
    rutas, raices = _todas(archivos), {b.resolve() for b in _permitidas().values()}
    for p in rutas:
        if p in raices:
            raise ValueError(f"{p.name} es una de tus carpetas principales: no la borro")
    _cuidar(*rutas)
    return rutas


def _vista_borrar(archivos):
    filas = []
    for p in _para_borrar(archivos):
        adentro = sum(1 for _ in _recorrer(p)) if p.is_dir() else 0
        filas.append(f"{_linea(p)}{f', con {adentro} cosas adentro' if adentro else ''}")
    return [*filas, "Van a la Papelera: se pueden recuperar"]


@herramienta("Mandando a la Papelera {archivos}",
             "Manda archivos o carpetas a la Papelera. Se pueden recuperar con deshacer_ultimo.", "borrar",
             vista=_vista_borrar, alcance=_alcance, archivos=lista("Rutas o nombres. «Descargas/*.txt» son todos los de ese tipo"))
def borrar_archivos(archivos):
    rutas = _para_borrar(archivos)
    papelera.mandar(rutas)
    return Resultado(f"En la Papelera: {', '.join(p.name for p in rutas)}", not any(p.exists() for p in rutas),
                     {"con": "recuperar", "rutas": [str(p) for p in rutas]})
