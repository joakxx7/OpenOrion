"""Dónde viven los datos, y cómo se mudan.

De Jarvis a ORION: hasta la versión 2 se llamaba así. La primera vez que se abre con el nombre nuevo, los datos del
usuario pasan enteros de ~\\.jarvis a ~\\.orion. Si algo los tiene ocupados, se sigue usando la carpeta vieja: no se pierde nada.
Y si el usuario los quiere en otro disco, van ahí, y en el lugar de siempre queda un enlace.
"""

import _winapi
import ctypes
import json
import logging
import os
import shutil
import sqlite3
import time
from pathlib import Path

NUEVA, VIEJA = Path.home() / ".orion", Path.home() / ".jarvis"
SIN_MUDAR = {"--mirar", "--comprobar", "--cerrar", "--laboratorio"}  # con estas opciones, el programa solo mira o cierra


def carpeta(vieja=VIEJA, nueva=NUEVA):
    """Dónde están los datos hoy."""
    quedaron = any((vieja / f"{nombre}.db").exists() for nombre in ("jarvis", "orion"))
    return vieja if quedaron and not (nueva / "orion.db").exists() else nueva


def mudar(vieja=VIEJA, nueva=NUEVA, espera=10):
    """Devuelve qué lo impidió, si no se puede seguir así. Se puede llamar siempre: si no hay nada que mudar, no hace nada."""
    if carpeta(vieja, nueva) != vieja:
        return ""
    try:
        _insistir(lambda: _renombrar_la_base(vieja), espera)
    except OSError:
        return "Jarvis, la versión anterior, sigue abierto. Ciérralo desde su ícono junto al reloj y vuelve a abrir ORION"
    try:
        _insistir(lambda: _pasar(vieja, nueva), espera)
    except OSError:  # algún programa mira esa carpeta: será la próxima vez
        logging.warning("Los datos siguen en %s: no se pudo renombrar la carpeta", vieja)
        return ""
    try:
        _adaptar(nueva)
    except (sqlite3.Error, OSError, ValueError):  # son detalles: los datos ya están en su lugar
        logging.exception("Al adaptar los datos de Jarvis")
    return ""


def _insistir(hacer, espera):
    limite = time.monotonic() + espera
    while True:
        try:
            return hacer()
        except OSError:
            if time.monotonic() > limite:
                raise
            time.sleep(0.25)


def _renombrar_la_base(donde):
    """La principal va última: si está ocupada no se toca nada más, y con el nombre viejo sus auxiliares siguen siendo suyos."""
    hechos = []
    try:
        for resto in ("-respaldo.db", ".db-shm", ".db-wal", ".db"):
            viejo, nuevo = donde / f"jarvis{resto}", donde / f"orion{resto}"
            if viejo.exists():
                viejo.replace(nuevo)
                hechos.append((viejo, nuevo))
    except OSError:
        for viejo, nuevo in hechos:
            nuevo.replace(viejo)
        raise


def _pasar(vieja, nueva):
    """Renombrar la carpeta es todo o nada. Lo que el instalador ya haya dejado en la nueva se suma primero a la vieja."""
    if nueva.exists():
        for cosa in sorted(nueva.rglob("*"), reverse=True):  # lo de más adentro, primero
            destino = vieja / cosa.relative_to(nueva)
            if cosa.is_dir():
                cosa.rmdir()
            elif destino.exists():
                cosa.unlink()
            else:
                destino.parent.mkdir(parents=True, exist_ok=True)
                cosa.replace(destino)
        nueva.rmdir()
    vieja.rename(nueva)


def _adaptar(donde):
    """Lo que nombraba a Jarvis por dentro: quién habló en cada charla y dónde están las copias para deshacer."""
    base = sqlite3.connect(donde / "orion.db")
    try:
        tablas = [t for t, sql in base.execute("SELECT name, sql FROM sqlite_master WHERE type = 'table'") if "_idx" not in t and "VIRTUAL" not in (sql or "")]
        for t in tablas:
            for c in [f[1] for f in base.execute(f"PRAGMA table_info({t})") if f[2] == "TEXT"]:
                base.execute(f"UPDATE {t} SET {c} = replace({c}, '.jarvis\\', '.orion\\') WHERE instr({c}, '.jarvis\\')")
        if "mensajes" in tablas:
            base.execute("UPDATE mensajes SET rol = 'orion' WHERE rol = 'jarvis'")
        base.commit()
    finally:
        base.close()
    archivo = donde / "config.json"
    ajustes = json.loads(archivo.read_text(encoding="utf-8-sig")) if archivo.exists() else {}
    if ajustes.get("contexto", 0) > 16384:  # lo eligió el instalador viejo: en la placa ocupa 2 GB más y no contesta mejor
        del ajustes["contexto"]
        archivo.write_text(json.dumps(ajustes, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- Cambiar de lugar ----------

_MARCA, _ANOTADO = "copia-a-medias", "mudanza.json"


def esperar(pid, segundos=90):
    """Hasta que termine ese ORION: recién ahí suelta sus archivos."""
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype, k.WaitForSingleObject.argtypes, k.CloseHandle.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint32], [ctypes.c_void_p]
    proceso = k.OpenProcess(0x100000, False, pid)
    if proceso:
        k.WaitForSingleObject(proceso, int(segundos * 1000))
        k.CloseHandle(proceso)


def _adentro(carpeta, tolera=False):
    """(carpetas, [(archivo, tamaño)]) que hay adentro, sin seguir enlaces. tolera: lo que no se puede leer no cuenta."""
    carpetas, archivos, por_ver = [], [], [carpeta]
    while por_ver:
        try:
            with os.scandir(por_ver.pop()) as cosas:
                for c in cosas:
                    if c.is_junction() or c.is_symlink():
                        continue
                    if c.is_dir():
                        carpetas.append(Path(c.path))
                        por_ver.append(c.path)
                    else:
                        archivos.append((Path(c.path), c.stat().st_size))
        except OSError:
            if not tolera:
                raise
    return carpetas, archivos


def _enlaces(carpeta):
    """Las carpetas de adentro que en verdad están en otro lado, como la de los modelos."""
    return [Path(c.path) for d in (carpeta, *_adentro(carpeta)[0]) for c in os.scandir(d) if c.is_junction()]


def pesa(carpeta):
    return sum(tamano for _, tamano in _adentro(carpeta, True)[1])


def igual(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def ya_esta(enlace, destino):
    return not enlace.is_junction() if igual(enlace, destino) else destino.exists() and igual(destino.resolve(), enlace.resolve())


def _copiar(de, a, avance, comprobar):
    carpetas, archivos = _adentro(de)
    total, hecho = sum(t for _, t in archivos), 0
    for c in carpetas:
        (a / c.relative_to(de)).mkdir(parents=True, exist_ok=True)
    for origen, tamano in archivos:
        copia = a / origen.relative_to(de)
        with open(origen, "rb") as x, open(copia, "wb") as y:
            while trozo := x.read(8 << 20):
                comprobar()
                y.write(trozo)
                hecho += len(trozo)
                avance(hecho, total)
        shutil.copystat(origen, copia)
        if copia.stat().st_size < tamano:
            raise OSError(f"no se copió entero {origen.name}")
    for enlace in _enlaces(de):  # lo que ya vivía en otro disco se queda ahí: solo se vuelve a poner el enlace
        real = enlace.resolve()
        _winapi.CreateJunction(str(a / real.relative_to(de) if de in real.parents else real), str(a / enlace.relative_to(de)))


def trasladar(enlace, destino, avance=lambda hecho, total: None, comprobar=lambda: None, espera=15, soltar=lambda: None):
    """Pasa una carpeta a otro lugar, aunque sea otro disco. En el de antes queda un enlace: todo lo que la usa la sigue encontrando.

    Hasta tener la copia completa no se toca nada de lo que había. soltar: cierra lo que la esté usando, justo antes del cambio.
    Devuelve dónde quedó de verdad.
    """
    enlace, destino = Path(enlace), Path(destino)
    if ya_esta(enlace, destino):
        raise ValueError("ya está ahí")
    real, vuelve, era_enlace = enlace.resolve(), igual(enlace, destino), enlace.is_junction()
    nueva, aparte = enlace.with_name(enlace.name + ".nueva") if vuelve else destino, enlace.with_name(enlace.name + ".antes")
    if real in nueva.resolve().parents:
        raise ValueError("no puede ir adentro de sí misma")
    if nueva.exists() and any(nueva.iterdir()) and not (nueva / _MARCA).exists():
        raise ValueError(f"en {nueva} ya hay otra cosa")
    shutil.rmtree(nueva, ignore_errors=True)  # vacía, o de una vez que se cortó a la mitad
    nueva.mkdir(parents=True)
    (nueva / _MARCA).touch()
    try:
        _copiar(real, nueva, avance, comprobar)
        soltar()
        (nueva / _MARCA).unlink()
        if era_enlace:
            os.rmdir(enlace)  # saca el enlace, no lo que hay adentro
        else:
            _insistir(lambda: enlace.rename(aparte), espera)
        try:
            nueva.rename(enlace) if vuelve else _winapi.CreateJunction(str(nueva), str(enlace))
        except OSError:
            _winapi.CreateJunction(str(real), str(enlace)) if era_enlace else aparte.rename(enlace)
            raise
    except BaseException:
        shutil.rmtree(nueva, ignore_errors=True)
        raise
    shutil.rmtree(real if era_enlace else aparte, ignore_errors=True)
    return enlace.resolve()


def anotar(destino, donde):
    """Que al volver a abrirse pase los datos ahí: con ORION abierto no se puede."""
    (Path(donde) / _ANOTADO).write_text(json.dumps({"a": str(destino)}), encoding="utf-8")


def cumplir(donde=None):
    """Al abrirse, antes de tocar los datos: los pasa a donde pidió el usuario. Devuelve cómo salió, para contárselo."""
    donde = Path(donde or os.environ.get("ORION_HOME") or carpeta())
    for resto in (".antes", ".nueva"):  # se cortó la luz justo al cambiar una por otra
        otra = donde.with_name(donde.name + resto)
        if not donde.exists() and (otra / "orion.db").exists() and not (otra / _MARCA).exists():
            otra.rename(donde)
    anotado = donde / _ANOTADO
    if not anotado.exists():
        return ""
    try:
        destino = json.loads(anotado.read_text(encoding="utf-8"))["a"]
        anotado.unlink()  # una sola vez: si falla, no lo intenta cada vez que se abre
        return f"Listo, mis datos ya están en {trasladar(donde, destino)}."
    except (OSError, ValueError, KeyError) as e:
        logging.warning("No se pudieron pasar los datos: %s", e)
        return f"No pude pasar mis datos, así que siguen donde estaban: {e}."
