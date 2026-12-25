"""Cuidar la PC: encontrar problemas, medir si un cambio sirvió y ver qué ocupa lugar. Lo que haya que cambiar está en control.py."""

import hashlib
import os
import re
import stat
import time
from pathlib import Path

from fechas import en_palabras
from herramientas import archivos
from herramientas.base import Resultado, entero, herramienta, servicios, texto, trabajo
from memoria import normal
from windows import carpetas, medicion, salud

_TEMAS = {
    "general": tuple(salud.AREAS), "rendimiento": ("rendimiento", "memoria", "energia", "pantallas", "arranque"),
    "errores": ("errores",), "discos": ("discos",), "internet": ("internet",), "arranque": ("arranque", "servicios"),
    "seguridad": ("seguridad",), "servicios": (), "procesos": ()}


@herramienta(lambda tema, buscar: "Revisando la PC" if tema in ("", "general") else f"Revisando la PC: {tema} {buscar}",
             "Busca problemas en la PC y dice cómo resolverlos: lentitud, errores y pantallas azules que anotó Windows, salud y espacio de los "
             "discos, internet inestable, programas que se abren solos. También explica un servicio o un proceso por su nombre.", "informacion",
             lee=True, tema=texto("Qué revisar", list(_TEMAS)),
             buscar=texto("Con servicios o procesos: el nombre", largo=80, opcional=True))
def diagnosticar_pc(tema, buscar=""):
    if tema == "procesos" and not buscar:
        raise ValueError("falta el nombre del proceso. Para ver cuáles usan más, está ver_equipo")
    if tema == "servicios":
        hallados = salud.servicios(buscar)
    elif tema == "procesos":
        hallados = salud.procesos(buscar)
    else:
        todo = salud.revisar(_TEMAS[tema])
        trabajo().comprobar()
        hallados = sorted((h for area in todo.values() for h in area), key=lambda h: (salud.GRAVE, salud.ATENCION, salud.BIEN).index(h.nivel))
        faltan = [a for a in _TEMAS[tema] if a not in todo]
        if not hallados:
            raise RuntimeError("Windows no dejó revisar eso")
        if faltan:
            hallados.append(salud.Hallazgo(salud.ATENCION, f"No pude revisar: {', '.join(faltan)}"))
    problemas = [h for h in hallados if h.nivel != salud.BIEN]
    filas = [f"{h.nivel.upper()}: {h.que}." + (f" Qué hacer: {h.consejo}." if h.consejo else "") for h in hallados]
    if buscar:
        return "\n".join(h.que for h in hallados)
    if problemas:
        dicho = f"Encontré {len(problemas)} cosa{'s' * (len(problemas) > 1)} para mirar. Lo principal: {problemas[0].que}. {problemas[0].consejo}".strip(". ") + "."
    else:
        dicho = "Todo en orden. " + ". ".join(h.que for h in hallados[:2]) + "."
    return Resultado("\n".join(filas) + "\n(Si quiere que lo arregles tú: cambiar_windows, liberar_espacio, desinstalar_programa, actualizar_windows o consola.)" * bool(problemas), dicho=dicho)


# ---------- Medir y comparar ----------

@herramienta("Midiendo la PC: {nombre}",
             "Mide la velocidad real de la PC y la guarda con un nombre, para comparar antes y después de un cambio. «carga» da un trabajo fijo "
             "al procesador, la memoria y el disco (15 s); «uso» anota qué pasa mientras el usuario juega o trabaja.", "informacion",
             repetible=True, nombre=texto("Cómo llamarla, por ejemplo «antes» o «con el plan nuevo»", largo=60),
             tipo=texto("carga o uso", list(medicion.TIPOS)),
             segundos=entero("Para «uso», cuánto mirar", 10, 900, opcional=True),
             comparar_con=texto("Nombre de una medición anterior. Vacío: la última del mismo tipo", largo=60, opcional=True))
def medir_rendimiento(nombre, tipo, segundos=60, comparar_con=""):
    guardadas = servicios.mediciones
    anteriores = guardadas.lista(tipo)
    if comparar_con:
        previa = next((m for m in anteriores if normal(m["nombre"]) == normal(comparar_con)), None)
        if not previa:
            raise ValueError(f"no hay una medición de {tipo} que se llame «{comparar_con}»" + (
                f". Están: {', '.join(m['nombre'] for m in anteriores[:8])}" if anteriores else ""))
    else:
        previa = anteriores[0] if anteriores else None
    hecha = guardadas.medir(nombre, tipo, segundos, trabajo().comprobar)
    dicho = f"Medición «{hecha['nombre']}» guardada:\n{medicion.en_texto(hecha['datos'])}"
    if not previa:
        return Resultado(dicho + "\nHaz el cambio y vuelve a medir: ahí te digo si sirvió.", True)
    r = guardadas.comparar(previa["id"], hecha["id"])
    return Resultado(f"{dicho}\n\nComparada con «{previa['nombre']}» ({en_palabras(previa['momento'])}):\n{medicion.comparacion_en_texto(r['filas'])}"
                     + ("" if any(f["clara"] for f in r["filas"]) else "\nNo hay diferencias claras: lo que cambió es lo que varía siempre.")
                     + (f"\nEntre una y otra cambió {'; '.join(r['cambios'])}." if r["cambios"] else ""), True)


# ---------- Qué ocupa lugar ----------

_COPIA = re.compile(r"\(\d+\)(?=\.\w+$|$)|\b(copia|copy)\b", re.IGNORECASE)
_EN_LA_NUBE = 0x400000 | 0x40000 | 0x1000  # todavía no está en el disco: leerlo lo descargaría


def _de(base):
    """(ruta, datos) de cada archivo de verdad, sin seguir accesos a otras carpetas."""
    vedadas, pendientes, n = servicios.permisos.vedadas(), [base], 0
    while pendientes:
        try:
            with os.scandir(pendientes.pop()) as cosas:
                for x in cosas:
                    n += 1
                    if n % 500 == 0:
                        trabajo().comprobar()
                    s = x.stat(follow_symlinks=False)
                    if s.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT and not s.st_file_attributes & _EN_LA_NUBE:
                        continue
                    if x.is_dir(follow_symlinks=False):
                        if Path(x.path) not in vedadas and not carpetas.reservada(Path(x.name)):
                            pendientes.append(x.path)
                    else:
                        yield Path(x.path), s
        except OSError:
            continue  # sin permiso, o se borró recién


def _huella(p, entera):
    h = hashlib.blake2b(digest_size=16)
    with open(p, "rb") as f:
        if entera:
            while trozo := f.read(2**20):
                trabajo().comprobar()
                h.update(trozo)
        else:
            h.update(f.read(65536))
            f.seek(-65536, os.SEEK_END)
            h.update(f.read(65536))
    return h.digest()


def _distintos(rutas):
    """Dos nombres del mismo archivo no ocupan el doble: queda uno."""
    vistos = {}
    for p in rutas:
        try:
            s = p.stat()
            vistos.setdefault((s.st_dev, s.st_ino), p)
        except OSError:
            continue
    return list(vistos.values())


def duplicados(base, minimo=100_000, segundos=90):
    """([[iguales...]], si llegó a mirar todo). Iguales de verdad: byte por byte, según su huella completa."""
    por_tamano, limite, completa = {}, time.monotonic() + segundos, True
    for p, s in _de(base):
        if s.st_size >= minimo and not s.st_file_attributes & _EN_LA_NUBE:
            por_tamano.setdefault(s.st_size, []).append(p)
    grupos = []
    for tamano, iguales in sorted(por_tamano.items(), reverse=True):
        if len(iguales) < 2:
            continue
        candidatos = [_distintos(iguales)]
        for entera in (False, True) if tamano > 131072 else (True,):
            nuevos = []
            for grupo in candidatos:
                por_huella = {}
                for p in grupo:
                    if time.monotonic() > limite:
                        completa = False
                        break
                    try:
                        por_huella.setdefault(_huella(p, entera), []).append(p)
                    except OSError:
                        continue  # lo tiene abierto otro programa
                nuevos += [g for g in por_huella.values() if len(g) > 1]
            candidatos = nuevos
        grupos += [sorted(g, key=_cual_conservar) for g in candidatos]
        if not completa:
            break
    return grupos, completa


def _cual_conservar(p):
    """El original suele ser el más viejo, sin «copia» en el nombre y fuera de Descargas."""
    return bool(_COPIA.search(p.name)), "descargas" in normal(str(p.parent)) or "downloads" in normal(str(p.parent)), p.stat().st_mtime


@herramienta("Mirando qué ocupa lugar en {carpeta}",
             "Dice qué ocupa más espacio en una carpeta: los archivos y carpetas más grandes, o los archivos repetidos.", "leer", lee=True,
             alcance=archivos._alcance, carpeta=texto("Nombre o ruta, por ejemplo Descargas"),
             buscar=texto("Qué buscar", ["grandes", "repetidos"]))
def ver_espacio(carpeta, buscar):
    base = archivos._ubicar(carpeta)
    if not base.is_dir():
        raise ValueError(f"{base.name} no es una carpeta")
    if buscar == "repetidos":
        grupos, completa = duplicados(base)
        aviso = "" if completa else "\n(Hay muchos archivos y no llegué a comparar todos.)"
        if not grupos:
            return f"No hay archivos repetidos en {base}" + aviso
        sobra = sum(g[0].stat().st_size * (len(g) - 1) for g in grupos)
        filas = [f"- {archivos._tamano(g[0].stat().st_size)} cada uno: conservaría {g[0]}; iguales: {'; '.join(map(str, g[1:5]))}" + (
            f" y {len(g) - 5} más" if len(g) > 5 else "") for g in grupos[:12]]
        return Resultado(f"{len(grupos)} archivos están repetidos en {base}. Borrando las copias se liberan {archivos._tamano(sobra)}:\n" + "\n".join(filas)
                         + ("\n(y más)" if len(grupos) > 12 else "") + aviso)
    carpetas_, sueltos, total, cuantos = {}, [], 0, 0
    for p, s in _de(base):
        if s.st_file_attributes & _EN_LA_NUBE:
            continue
        total, cuantos = total + s.st_size, cuantos + 1
        relativa = p.relative_to(base).parts
        if len(relativa) > 1:
            carpetas_[relativa[0]] = carpetas_.get(relativa[0], 0) + s.st_size
        sueltos.append((s.st_size, p))
        if len(sueltos) > 2000:
            sueltos = sorted(sueltos, reverse=True, key=lambda x: x[0])[:20]
    if not cuantos:
        return f"{base} está vacía"
    filas = [f"- {n}\\: {archivos._tamano(b)}" for n, b in sorted(carpetas_.items(), key=lambda x: -x[1])[:10]]
    grandes = [f"- {p.relative_to(base)}: {archivos._tamano(b)}" for b, p in sorted(sueltos, reverse=True, key=lambda x: x[0])[:12]]
    return Resultado(f"{base} ocupa {archivos._tamano(total)} en {cuantos} archivos.\n" + ("Carpetas más grandes:\n" + "\n".join(filas) + "\n" if filas else "")
                     + "Archivos más grandes:\n" + "\n".join(grandes))
