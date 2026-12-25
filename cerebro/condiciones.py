"""Condiciones que se comprueban mirando la PC, sin preguntarle a ningún modelo.

Sirven para esperar algo («avísame cuando termine») y para disparar rutinas. Cada una contesta (True, False o None, en palabras):
None es que no se pudo mirar. No es ni que sí ni que no, y nada se hace por eso.
"""

import re
import time

from herramientas.base import servicios
from memoria import normal
from windows import carpetas, controles, equipo, ventanas

A_MEDIAS = (".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload")


def _exes(valor):
    """Los ejecutables que corren y se llaman así, por el archivo o por el nombre con que se los conoce."""
    buscado = normal(valor).removesuffix(".exe")
    corren = {exe for exe in equipo.procesos().values() if normal(exe).removesuffix(".exe") == buscado}
    return corren or {v.exe for v in ventanas.ventanas() if buscado and buscado in normal(v.programa)}


def _ventana(valor):
    return next((v for v in ventanas.ventanas() if normal(valor) in normal(f"{v.titulo} {v.programa}")), None)


def _programa(abierto):
    def comprobar(valor):
        if not equipo.procesos():
            return None, "Windows no me dejó ver qué programas hay abiertos"
        esta = bool(_exes(valor))
        return esta == abierto, f"{valor} {'está abierto' if esta else 'está cerrado'}"
    return comprobar


NO_CONFIRMA = "eso no confirma que haya terminado bien"
# A partir de cuánto está trabajando. Un programa abierto sin usar llega a 0,2 MB por segundo hablando con sus propias partes.
_TRABAJA = (("cpu", 2, "{:.0f} % del procesador"), ("placa", 5, "{:.0f} % de la placa de video"), ("disco", 0.3, "lee y escribe {:.1f} MB por segundo"))


def _quieto(valor):
    """Si el programa y los que abrió dejaron de tener actividad, o se cerró. Que lo que hacía haya salido bien, esto no lo sabe."""
    if not equipo.procesos():
        return None, "Windows no me dejó ver qué programas hay abiertos"
    for _ in range(3):  # un respiro en el medio no es haber terminado
        suyos = _exes(valor)
        if not suyos:
            return True, f"{valor} está cerrado, pero {NO_CONFIRMA}"
        a = equipo.actividad(suyos)
        for que, tope, como in _TRABAJA:
            if a[que] > tope:
                return False, f"{valor} sigue trabajando ({como.format(a[que])})"
        if a["cambian"]:
            return False, f"{valor} sigue trabajando"
        if a["sin_medir"] or not a["procesos"]:
            return None, f"no puedo medir si {valor} está trabajando"
    return True, f"{valor} casi no tiene actividad, pero {NO_CONFIRMA}"


def _hay_ventana(valor):
    v = _ventana(valor)
    return v is not None, f"apareció {v}" if v else f"no hay ninguna ventana «{valor}»"


def _dice(valor):
    """valor: «ventana: texto»."""
    from herramientas.programas import es_sensible
    donde, _, que = (x.strip() for x in valor.partition(":"))
    if not que:
        raise ValueError("falta el texto. Va así: «Visual Studio: compilación correcta»")
    v = _ventana(donde)
    if not v:
        return False, f"no hay ninguna ventana «{donde}»"
    if es_sensible(v):
        raise ValueError("esa ventana puede tener datos sensibles, así que no la vigilo")
    esta = normal(que) in normal(controles.documento(v.id, 60000))
    return esta, f"{v} {'dice' if esta else 'todavía no dice'} «{que}»"


def _archivo(valor):
    try:
        ruta = carpetas.ubicar(valor, carpetas.autorizadas(servicios.ajustes["carpetas"]))
    except FileNotFoundError:
        return False, f"{valor} todavía no está"
    listo = ruta.is_dir() or (ruta.stat().st_size > 0 and not any(
        ruta.with_name(ruta.name + x).exists() for x in A_MEDIAS) and not carpetas.lo_escriben(ruta))
    return listo, f"{ruta.name} {'ya está' if listo else 'todavía se está escribiendo'}"


def _disco(valor):
    m = re.fullmatch(r"([a-z]):?\s+(\d+)( ?gb)?", valor.strip(), re.IGNORECASE)
    if not m:
        raise ValueError("va así: «C: 20» para menos de 20 GB libres en C")
    libre = equipo.libre(m[1].upper() + ":")
    return libre < int(m[2]), f"en {m[1].upper()}: quedan {libre:.0f} GB"


# nombre: (cómo se lee en la ventana, qué hay que completar, cómo se comprueba)
CONDICIONES = {
    "programa_abierto": ("se abra un programa", "Programa, por ejemplo Discord", _programa(True)),
    "programa_cerrado": ("se cierre un programa", "Programa, por ejemplo Steam", _programa(False)),
    "programa_quieto": ("un programa se quede sin actividad o se cierre", "Programa, por ejemplo HandBrake", _quieto),
    "ventana_abierta": ("aparezca una ventana", "Parte del título", _hay_ventana),
    "texto_en_ventana": ("una ventana muestre un texto", "Ventana: texto", _dice),
    "archivo_existe": ("exista un archivo", "Descargas/archivo.zip", _archivo),
    "disco_con_poco_lugar": ("quede poco lugar en un disco", "Unidad y GB, como C: 20", _disco),
}


_OTRA_VEZ = 10  # segundos entre la primera vez que se lo ve quieto y la que lo confirma


def se_cumple(cual, valor):
    """(si se cumple ahora, o None si no se pudo mirar; en palabras)"""
    if cual not in CONDICIONES:
        raise ValueError(f"no sé comprobar «{cual}»")
    return CONDICIONES[cual][2](str(valor).strip())


def en_palabras(cual, valor):
    return f"que {CONDICIONES[cual][0]} ({valor})"


def esperar(cual, valor, trabajo, minutos):
    """Espera a que se cumpla. Devuelve (si se cumplió, en palabras). Mira más espaciado a medida que pasa el tiempo."""
    empezo, ya_quieto = time.monotonic(), False
    trabajo.poner_estado("esperando", en_palabras(cual, valor))
    while True:
        bien, detalle = se_cumple(cual, valor)
        pasaron = time.monotonic() - empezo
        if bien and (cual != "programa_quieto" or ya_quieto):
            return True, detalle
        if bien and not ya_quieto:  # entre una parte y la siguiente también para: se vuelve a mirar un rato después
            ya_quieto = True
            trabajo.dormir(_OTRA_VEZ)
            continue
        ya_quieto = False
        if pasaron > minutos * 60:
            return False, f"pasaron {minutos:g} minutos y {detalle}"
        trabajo.dormir(min(10, max(0.5, pasaron / 30)))
