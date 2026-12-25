"""Dónde se guardan los modelos de IA, que son lo que más ocupa. El usuario elige una carpeta para todos, en el disco que quiera.

Adentro van los de Ollama y los que se bajan de otros lados, cada grupo en la suya. En el lugar de siempre queda un enlace: Ollama y los demás
programas los siguen encontrando. Lo usan el instalador, Ajustes y ORION cuando se lo piden hablando.
"""

import _winapi
import ctypes
import logging
import os
import shutil
import time
from pathlib import Path

import mudanza
from cerebro import llamacpp
from windows import ollama

NOMBRE = "Modelos de IA"  # la que se crea cuando eligen un disco entero, o una carpeta que ya tiene otras cosas
_DENTRO = {"ollama": "Ollama", "otros": "Otros"}
_GIGA = 2**30


def de_siempre():
    """Dónde los busca cada motor. Si se mudaron, ahí hay un enlace."""
    return {"ollama": llamacpp.de_ollama(), "otros": llamacpp.LUGAR}


def ahora():
    """La carpeta donde están de verdad. Si no los movió nadie, la de Ollama."""
    enlace = de_siempre()["ollama"]
    real = enlace.resolve()
    return real.parent if real.name == _DENTRO["ollama"] and (enlace.is_junction() or (real.parent / _DENTRO["otros"]).is_dir()) else real


def pesan():
    return sum(mudanza.pesa(c) for c in de_siempre().values())


def libre(carpeta):
    """Lo que queda en ese disco, aunque la carpeta todavía no exista."""
    carpeta = Path(carpeta).resolve()
    return shutil.disk_usage(next(p for p in (carpeta, *carpeta.parents) if p.exists())).free


def sirve(base):
    """Que sea una carpeta de un disco de esta PC donde se pueda escribir sin ser administrador."""
    if not base.is_absolute() or base.drive.startswith("\\\\"):
        raise ValueError("hace falta una carpeta completa de esta PC, como D:\\Modelos")
    if ctypes.windll.kernel32.GetDriveTypeW(base.anchor) != 3:  # un pendrive o la red son otra cosa
        raise ValueError(f"{base.anchor} no es un disco fijo de esta PC, y ahí puedo dejar de encontrar mis cosas")
    ajenas = [Path(os.environ[v]) for v in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData") if os.environ.get(v)]
    if any(mudanza.igual(a, p) for a in ajenas for p in (base, *base.parents)):
        raise ValueError(f"{base} es de Windows, y para escribir ahí hace falta ser administrador")


def elegir(carpeta):
    """La carpeta para todos los modelos según lo que eligió el usuario. None: el lugar de siempre."""
    base = Path(os.path.expandvars(str(carpeta).strip(' "')))
    sirve(base)
    del_sistema = Path(os.environ.get("SystemDrive", "C:") + "\\")
    if any(mudanza.igual(base, x) for x in (del_sistema, Path.home(), *de_siempre().values())):
        return None
    if base == Path(base.anchor) or (base.name != NOMBRE and base.is_dir() and any(base.iterdir()) and not any((base / x).is_dir() for x in _DENTRO.values())):
        base /= NOMBRE
    for de in de_siempre().values():
        if any(mudanza.igual(de, p) for p in base.parents):
            raise ValueError(f"no pueden ir adentro de {de}, que es de donde salen")
    return base


def viajes(base):
    """[(qué, de dónde, a dónde)] de lo que todavía no está ahí."""
    return [(que, de, a) for que, de in de_siempre().items() if not mudanza.ya_esta(de, a := base / _DENTRO[que] if base else de)]


def revisar(base):
    """Que entre. Devuelve los viajes que hacen falta."""
    lista = viajes(base)
    hace_falta = sum(mudanza.pesa(de) for _, de, _ in lista) + _GIGA
    donde = base or Path.home()
    if lista and libre(donde) < hace_falta:
        raise ValueError(f"en {Path(donde).anchor} no hay lugar: hacen falta {hace_falta / _GIGA:.1f} GB libres".replace(".", ","))
    return lista


def _tiene_modelos(que, carpeta):
    if que == "ollama":
        return (carpeta / "manifests").is_dir() and any((carpeta / "blobs").glob("sha256-*"))
    return any(carpeta.glob("*/*.gguf"))


def _usar_los_que_hay(que, de, a):
    """Formateó la PC o reinstaló ORION, y en esa carpeta siguen los modelos de antes: se usan esos en vez de bajarlos otra vez."""
    if mudanza.igual(de, a) or not a.is_dir() or not _tiene_modelos(que, a) or _tiene_modelos(que, de):
        return False
    os.rmdir(de) if de.is_junction() else shutil.rmtree(de)  # vacía, o con lo que se vuelve a crear solo
    _winapi.CreateJunction(str(a), str(de))
    return True


def pasar(base, avance=lambda hecho, total: None, comprobar=lambda: None, soltar=lambda: None):
    """Los lleva a esa carpeta. None: los trae de vuelta. Hasta tener cada copia completa no toca la que había.

    soltar: que cierre lo que los tenga abiertos; se llama justo antes de cambiar una carpeta por la otra. Devuelve dónde quedaron.
    """
    lista, dicho, antes = revisar(base), [0.0], de_siempre()["ollama"]
    por = [antes, antes.resolve()]
    pesos = [mudanza.pesa(de) for _, de, _ in lista]
    for n, (que, de, a) in enumerate(lista):
        if de.is_junction() and not de.exists():  # apuntaba a un disco que ya no está: se saca solo el enlace
            logging.warning("La carpeta de modelos %s ya no se puede leer", os.readlink(de))
            os.rmdir(de)
        de.mkdir(parents=True, exist_ok=True)
        if mudanza.ya_esta(de, a) or _usar_los_que_hay(que, de, a):
            continue

        def cuanto(hecho, _, antes=sum(pesos[:n])):
            if time.monotonic() - dicho[0] > 0.25:
                dicho[0] = time.monotonic()
                avance(antes + hecho, sum(pesos))
        try:
            mudanza.trasladar(de, a, cuanto, comprobar, soltar=soltar)
        except PermissionError:
            raise ValueError("otro programa está usando los modelos. Si tienes abierto Ollama, ciérralo desde su ícono junto al reloj y prueba otra vez") from None
        except ValueError as e:
            raise ValueError(f"en {a} ya hay otros modelos. Elige una carpeta vacía" if _tiene_modelos(que, a) else str(e)) from None
    ollama.apuntar(antes.resolve(), por)
    return ahora()
