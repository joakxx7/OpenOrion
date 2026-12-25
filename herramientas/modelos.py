"""Modelos de IA que corren en esta PC: ver los que hay, buscar otros, instalarlos, elegir cuál se usa y quitarlos."""

import re

import lugares
import modelos
from cerebro import llamacpp
from cerebro.trabajos import DE_FONDO
from herramientas.base import MalPedido, Resultado, herramienta, servicios, texto, trabajo
from herramientas.internet import _a_donde
from memoria import normal
from web import catalogos
from web.catalogos import AQUI_MISMO, OLLAMA, NoEsta
from windows import equipo

_PARA = [*modelos.PAPELES, modelos.COMPARAR]
_QUE_ES = ("principal: para pensar todo. ligero: en modo gaming. vision: para mirar la pantalla. pesado: para programar y para los encargos. comparar: lo prueba contra el de ahora y deja "
           "el que ande mejor")


def _fila(m, ficha):
    datos = [modelos.pesa(m.bytes) if m.bytes else "", modelos.como_entra(m.bytes, ficha), m.que_sabe, f"{m.descargas:,} descargas".replace(",", ".") if m.descargas else "",
             f"licencia {m.licencia}" if m.licencia else "", m.fecha]
    return f"{m.nombre} ({m.sitio}): {'; '.join(filter(None, datos))}{f'. {m.detalle[:160]}' if m.detalle else ''}"


@herramienta("Mirando mis modelos de IA",
             "Los modelos de IA instalados en esta PC: para qué usas cada uno, cuánto ocupa, cómo salió su prueba, y cómo van los que se están instalando.", "informacion", lee=True)
def ver_modelos():
    r = servicios.modelos.lista()
    filas = [f"{x['nombre']}: {modelos.pesa(x['bytes'])}" + (f", es el que usas {' y '.join(modelos.PAPELES[p] for p in x['usos'])}" if x["usos"] else "")
             + (f". En su prueba {x['prueba']}" if x["prueba"] else "") for x in r["instalados"]]
    filas += [f"{x['nombre']}: todavía instalándose. {x['paso']}{f', {d}' if (d := x.get('detalle')) else ''}" for x in r["cola"]]
    return "\n".join(filas) or "No hay ninguno instalado"


@herramienta(lambda que="": f"Buscando modelos de IA: {que}" if que else "Buscando modelos de IA nuevos",
             "Busca modelos de IA que se pueden instalar en esta PC, en la biblioteca de Ollama y en Hugging Face. De cada uno dice cuánto ocupa y si entra en la placa.",
             lambda que="": _a_donde(consulta=que) if que else "internet", lee=True,
             que=texto("Cómo se llama, o para qué lo quiere, en inglés y corto: gemma, coder, vision. Vacío: los que más se están usando ahora", largo=80, opcional=True))
def buscar_modelos(que=""):
    ficha, t = equipo.ficha(), trabajo()
    hallados, fallan = catalogos.buscar(que, ficha, t) if que else (catalogos.sugeridos(ficha, modelos.uso_por_dia, t), [])
    aparte = f"\n{' y '.join(fallan)} no contestó: puede haber más" if fallan else ""
    if not hallados:
        return f"No encontré ninguno. Prueba con otra palabra, en inglés{aparte}"
    return Resultado("\n".join(_fila(m, ficha) for m in hallados) + aparte + "\nPara instalar uno: instalar_modelo con su nombre tal cual", ajeno="los catálogos de modelos", publico=True)


def _elegido(nombre):
    """El modelo exacto. Se busca una sola vez: se instala el mismo que se le mostró al usuario."""
    vistos = trabajo().datos.setdefault("modelos", {})
    if nombre not in vistos:
        try:
            vistos[nombre] = catalogos.resolver(nombre, equipo.ficha(), trabajo())
        except NoEsta as e:
            raise MalPedido(f"{e}. Elige uno de esos, o busca con buscar_modelos" if e.parecidos else f"{e}. Busca otro con buscar_modelos") from None
    return vistos[nombre]


def _donde(m, carpeta):
    """(la carpeta, si pidió otra; cómo se lo cuenta en la tarjeta de permiso)."""
    if not carpeta or m.sitio == AQUI_MISMO:
        return None, "" if m.sitio == AQUI_MISMO else f"Se guarda en {lugares.ahora()}"
    from herramientas.yo import _base
    donde = lugares.elegir(_base(carpeta))
    if m.sitio != OLLAMA:
        return donde, f"Se guarda en {donde or lugares.de_siempre()['otros']}"
    if not (viajes := lugares.revisar(donde)):
        return None, f"Se guarda en {lugares.ahora()}"
    pesan = lugares.pesan()
    return donde or lugares.de_siempre()["ollama"], f"Se guarda en {donde or lugares.de_siempre()['ollama']}" + (
        f". Los de Ollama van juntos: también paso ahí los que ya tengo, {modelos.pesa(pesan)}" if viajes and pesan > 2**20 else "")


def _vista(nombre, para="", carpeta=""):
    m = _elegido(nombre)
    entra, donde = modelos.como_entra(m.bytes), _donde(m, carpeta)[1]
    return [f"{m.nombre}, de {m.sitio}", f"Pesa {modelos.pesa(m.bytes)}" + (f", y {entra}" if entra else ""), *([donde] if donde else []),
            *([f"Su licencia: {m.licencia}"] if m.licencia else []), *([m.url] if m.url else []),
            "Después de bajarlo lo pruebo" + (f" y lo dejo {modelos.PAPELES[para]}" if para in modelos.PAPELES else ", lo comparo con el de ahora y me quedo con el mejor" if para else "")
            + ". Si no anda en tu PC, lo borro"]


@herramienta(lambda nombre="", para="", carpeta="": f"Instalando el modelo {nombre}",
             "Instala un modelo de IA en esta PC, de Ollama, de Hugging Face o de un archivo .gguf. Elige solo la medida que le va a esta PC, lo baja aparte, lo prueba y avisa al terminar.",
             "instalar", vista=_vista,
             nombre=texto("Su nombre (gemma4, gemma4:12b, unsloth/Qwen3-8B-GGUF), su enlace, o la ruta de un .gguf", largo=300),
             para=texto(f"Para qué usarlo, si el usuario lo dijo. {_QUE_ES}. Vacío: solo dejarlo instalado", _PARA, opcional=True),
             carpeta=texto("Dónde guardarlo, solo si el usuario lo dijo: un disco, como D:, o una carpeta completa", largo=300, opcional=True))
def instalar_modelo(nombre, para="", carpeta=""):
    m, t = _elegido(nombre), trabajo()
    if m.nombre in (x["nombre"] for x in servicios.modelos.lista()["instalados"]):
        if para in modelos.PAPELES:
            return Resultado(f"{servicios.modelos.usar(m.nombre, para)} ya estaba instalado. Desde ahora lo uso {modelos.PAPELES[para]}", True)
        return f"{m.nombre} ya está instalado"
    servicios.modelos.instalar(m, para, carpeta=_donde(m, carpeta)[0])
    if t.origen not in DE_FONDO:
        dicho = f"Estoy instalando {m.nombre}: son {modelos.pesa(m.bytes)}. Puedes seguir usando la PC: te aviso cuando esté probado."
        return Resultado(dicho, True, dicho=dicho)
    visto = servicios.modelos.esperar(m.nombre, t)  # una misión lo necesita para seguir
    if not visto:
        raise ValueError(f"{m.nombre} no quedó instalado: no anda en esta PC, o se canceló")
    return Resultado(f"{m.nombre} quedó instalado. En la prueba {modelos.contar(visto)}", True)


_PIDE_USARLO = re.compile(r"\b(?:us[aeo]|utiliz|cambi|pon[eg]?|pas[ae]|volv|vuelv|activ|eleg|elig|prefier|quier|dej|que sea|con el)")


@herramienta(lambda nombre="", para="principal": f"Pasando a usar {nombre} {modelos.PAPELES[para or 'principal']}",
             "Cambia qué modelo de IA instalado usas, si el usuario lo pide.", lambda nombre="", para="": "instalar" if trabajo().ajeno else "informacion",
             nombre=texto("Cuál de los instalados", largo=200), para=texto("Para qué. principal, si no lo dijo", list(modelos.PAPELES), opcional=True))
def usar_modelo(nombre, para="principal"):
    if not _PIDE_USARLO.search(normal(trabajo().pedido)):
        raise MalPedido("el usuario no pidió cambiar de modelo: sigue con lo que pidió")
    antes = servicios.ajustes[f"modelos.{para}"]
    nombre = servicios.modelos.usar(nombre, para)
    pero = " Ojo: en su prueba no logró usar mis herramientas, así que con él puedo charlar pero casi no hacer cosas." if para != "vision" and (
        llamacpp.probados().get(nombre) or {}).get("herramientas") is False else ""
    dicho = f"Desde ahora uso {nombre} {modelos.PAPELES[para]}.{pero}" + (f" Si no te convence, dime «usá {antes}»." if antes and antes != nombre else "")
    return Resultado(dicho, True, dicho=dicho)


@herramienta(lambda nombre="": f"Quitando el modelo {nombre}", "Borra del disco un modelo de IA instalado. No sirve para el que estás usando.", "borrar",
             vista=lambda nombre: [f"Modelo: {servicios.modelos.cual(nombre)}", "Para volver a tenerlo hay que descargarlo de nuevo"],
             nombre=texto("Cuál de los instalados", largo=200))
def quitar_modelo(nombre):
    return Resultado(f"Borré {servicios.modelos.quitar(nombre)}", True)
