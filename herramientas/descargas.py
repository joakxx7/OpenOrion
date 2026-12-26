"""Bajar archivos de internet, y programas de la página de quien los hace cuando winget no los tiene."""

import http.client
import re
import shutil
import urllib.parse
from pathlib import Path

import red
from componentes import Archivo, ErrorComponente, bajar, firmante
from herramientas.archivos import _tamano
from herramientas.base import FallaAjena, MalPedido, Resultado, herramienta, servicios, texto, trabajo
from herramientas.internet import _alcance
from herramientas.programas import esperar_ventana
from seguridad.permisos import Bloqueo
from web.paginas import direccion, sitio
from windows import abrir, carpetas, hijos, ventanas

_PROGRAMAS = {".exe", ".msi", ".msix", ".appx", ".msixbundle", ".appxbundle"}
_GUIONES = set(".bat .cmd .ps1 .vbs .vbe .js .jse .wsf .wsh .hta .scr .com .pif .reg .lnk .url .jar .dll .sys .inf .cpl .msc .chm .iso .img .vhd .vhdx".split())
# Reparten programas de otros, a veces con agregados.
_INTERMEDIARIOS = re.compile(r"(?:^|\.)(?:softonic|uptodown|malavida|filehippo|softpedia|soft32|cnet|download\.cnet|brothersoft|filehorse|getintopc|oceanofgames|igetintopc|"
                             r"freedownloadmanager|softwareinformer|informer|apkpure|apponic|updatestar|en\.lo4d|lo4d|steamunlocked|fitgirl-repacks|rarbg|1337x|thepiratebay)\.")
_TOPE = 6 * 2**30


def _nombre(r, url):
    """Cómo se llama el archivo, según el sitio. Sin nada que sirva para salirse de la carpeta."""
    dicho = r.headers.get_filename() or urllib.parse.unquote(urllib.parse.urlsplit(r.url or url).path).rpartition("/")[2]
    limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", dicho).strip(" .")[-120:]
    return limpio or "descarga"


def _mirar(url):
    """Qué es lo que hay en esa dirección, sin bajarlo todavía."""
    vistos = trabajo().datos.setdefault("descargas", {})
    url = direccion(url)
    if url not in vistos:
        if urllib.parse.urlsplit(url).scheme != "https":
            raise MalPedido("solo bajo archivos de direcciones https")
        try:
            with red.descargar(url) as r:
                if "html" in (r.headers.get("Content-Type") or "").lower():
                    raise MalPedido(f"eso es una página, no un archivo. {_enlaces(url)}")
                vistos[url] = {"nombre": _nombre(r, url), "bytes": int(r.headers.get("Content-Length") or 0), "sitio": sitio(r.url or url), "final": r.url or url}
        except (OSError, http.client.HTTPException) as e:
            raise ValueError(f"no pude ver qué hay ahí: {red._explicado(e, sitio(url))}") from None
    d = vistos[url]
    tipo = Path(d["nombre"]).suffix.lower()
    if tipo in _GUIONES:
        raise Bloqueo(f"No bajo archivos {tipo}: al abrirlos hacen cosas sin mostrarlas")
    if tipo in _PROGRAMAS and (malo := next((x for x in (sitio(url), d["sitio"]) if _INTERMEDIARIOS.search(x + ".")), None)):
        raise MalPedido(f"{malo} reparte programas de otros, y a veces les agrega cosas. Busca la página de quien lo hace")
    if d["bytes"] > _TOPE:
        raise ValueError(f"pesa {_tamano(d['bytes'])}: es demasiado")
    if d["bytes"] and d["bytes"] > shutil.disk_usage(_descargas()).free - 2**30:
        raise ValueError(f"pesa {_tamano(d['bytes'])} y no queda lugar en el disco")
    return url, d


def _enlaces(url):
    """Los archivos que ofrece una página, para que elija uno."""
    hay = [e for e in dict.fromkeys(servicios.lector.leer(url, trabajo()).enlaces)
           if (s := Path(urllib.parse.urlsplit(e).path).suffix.lower()) in _PROGRAMAS or s in (".zip", ".pdf", ".7z", ".rar", ".mp3", ".mp4", ".docx", ".xlsx")]
    t = trabajo()
    t.ajeno = t.ajeno or f"la página {sitio(url)}"
    t.web = t.web or t.ajeno
    t.datos.setdefault("enlaces", set()).update(hay)
    return f"Ofrece estos: {'; '.join(hay[:12])}. Elige el de Windows de 64 bits" if hay else "No encontré ningún archivo directo ahí: prueba con otra página del mismo sitio"


def _descargas():
    return carpetas.personales()["Descargas"]


def _vista(url):
    url, d = _mirar(url)
    return [f"Archivo: {d['nombre']} ({_tamano(d['bytes']) if d['bytes'] else 'no dice cuánto pesa'})", f"De: {d['sitio']}" + (f", al que lleva {sitio(url)}" if sitio(url) != d["sitio"] else ""),
            "Queda en Descargas. No se abre", *(["Es un programa: antes de instalarlo te lo voy a volver a preguntar"] if Path(d["nombre"]).suffix.lower() in _PROGRAMAS else [])]


def _marcar(p, url):
    """Como lo hace un navegador: así Windows sabe que vino de internet y lo revisa antes de abrirlo."""
    with open(f"{p}:Zone.Identifier", "w", encoding="utf-8") as f:
        f.write(f"[ZoneTransfer]\nZoneId=3\nHostUrl={url}\n")


def _de_donde(p):
    try:
        with open(f"{p}:Zone.Identifier", encoding="utf-8", errors="replace") as f:
            m = re.search(r"HostUrl=(\S+)", f.read())
        return sitio(m[1]) if m else ""
    except (OSError, ValueError):
        return ""


def _antivirus(p):
    """«limpio», «amenaza» o «» si no se pudo revisar."""
    from herramientas.administracion import _correr, _mpcmdrun
    try:
        codigo, _ = _correr(hijos.Corrida([_mpcmdrun(), "-Scan", "-ScanType", "3", "-File", str(p), "-DisableRemediation"], Path.home()), 5)
    except (ValueError, RuntimeError, OSError):
        return ""
    return {0: "limpio", 2: "amenaza"}.get(codigo, "")


def _firma(p):
    """Quién lo firmó, corto: «Mozilla Corporation»."""
    quien = firmante(p)
    m = re.search(r'(?:^|, )(?:O|CN)=(?:"([^"]+)"|([^,]+))', quien)
    return (m[1] or m[2]).strip() if m else ""


@herramienta("Descargando {url}",
             "Descarga un archivo de internet a la carpeta Descargas: un documento, una imagen o el instalador de un programa que winget no tiene. Para un programa, busca antes la "
             "página oficial de quien lo hace. Si le das una página, te dice qué archivos ofrece.", "descargar", vista=_vista, alcance=_alcance,
             url=texto("Dirección completa del archivo, o de la página que lo ofrece", largo=2000))
def descargar_archivo(url):
    return bajar_verificado(url)


def bajar_verificado(url, sha="", nombre="", peso=0):
    t = trabajo()
    url, d = _mirar(url)
    if sha and (d["nombre"] != nombre or (d["bytes"] and d["bytes"] != peso)):
        raise ValueError("el archivo no coincide con la versión que elegiste")
    destino, n = _descargas() / d["nombre"], 1
    while destino.exists():
        n += 1
        destino = _descargas() / f"{Path(d['nombre']).stem} ({n}){Path(d['nombre']).suffix}"
    dicho = [-1]

    def avance(van, total):
        t.comprobar()
        por_ciento = van * 100 // total if total else 0
        if por_ciento // 5 != dicho[0]:
            dicho[0] = por_ciento // 5
            t.emitir("salida", texto=f"{d['nombre']}: {f'{por_ciento} %' if total else _tamano(van)}", comando="descarga")
        if van > _TOPE:
            raise ErrorComponente("es demasiado grande")
    parcial = destino.with_name(destino.name + ".parte")
    try:
        bajar(Archivo(d["nombre"], d["final"], sha, d["bytes"]), destino, avance, abrir=red.descargar)
    except ErrorComponente as e:
        parcial.unlink(missing_ok=True)
        raise FallaAjena(str(e).split(". Lo que")[0], f"descargar {d['nombre']}") from None
    except BaseException:
        parcial.unlink(missing_ok=True)
        raise
    _marcar(destino, d["final"])
    visto = _antivirus(destino)
    if visto == "amenaza":
        destino.unlink(missing_ok=True)
        raise ValueError("el antivirus de Windows encontró una amenaza en ese archivo, así que lo borré")
    programa = destino.suffix.lower() in _PROGRAMAS
    quien = _firma(destino) if programa else ""
    return Resultado(f"Quedó en {destino} ({_tamano(destino.stat().st_size)}), de {d['sitio']}. " + ("El antivirus no encontró nada. " if visto else "")
                     + (f"{f'Lo firma {quien}' if quien else 'NO está firmado: no se sabe quién lo hizo'}. Para instalarlo usa abrir_instalador" if programa else ""),
                     True, {"con": "a_papelera", "rutas": [str(destino)]}, ajeno=f"el archivo que bajé de {d['sitio']}", publico=True)


def _instalador(archivo):
    p = carpetas.ubicar(archivo if re.search(r"[\\/]", archivo) else f"Descargas/{archivo}", {"Descargas": _descargas()})
    if p.suffix.lower() not in _PROGRAMAS:
        raise MalPedido("eso no es un instalador")
    return p


def _vista_instalador(archivo):
    p = _instalador(archivo)
    quien, sitio_ = _firma(p), _de_donde(p)
    return [f"Instalador: {p.name} ({_tamano(p.stat().st_size)})", f"Vino de {sitio_}" if sitio_ else "No sé de dónde vino",
            f"Firmado por {quien}" if quien else "OJO: no está firmado, así que Windows no sabe quién lo hizo", "Si pide administrador, Windows te lo va a preguntar aparte"]


@herramienta("Abriendo el instalador {archivo}", "Abre un instalador que está en Descargas. El usuario ve quién lo firmó y de dónde vino, y tiene que permitirlo.",
             "instalar", manos=True, vista=_vista_instalador, archivo=texto("Su nombre, como quedó en Descargas", largo=300))
def abrir_instalador(archivo):
    p, antes = _instalador(archivo), ventanas.ventanas()
    abrir.archivo(p)
    v = esperar_ventana(antes, lambda v: True, 25)
    if not v:
        return Resultado(f"Abrí {p.name}, pero todavía no veo su ventana: Windows puede estar pidiendo permiso", False)
    if ventanas.con_mas_permisos(v.id):
        return Resultado(f"Se abrió su instalador, {v}. Corre como administrador, y Windows no deja que otro programa lo use: los pasos los sigue el usuario", True)
    return Resultado(f"Se abrió su instalador: {v}. Sigue sus pasos con ver_controles y usar_control, sin aceptar agregados que no hagan falta", True)
