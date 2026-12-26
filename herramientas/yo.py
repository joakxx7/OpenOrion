"""Lo que ORION sabe de sí mismo: con qué piensa, dónde está, cuánto ocupa. Y cerrarse, reiniciarse o mudarse de lugar."""

import os
import re
import shutil
import sys
from pathlib import Path

import lugares
import mudanza
from ajustes import AQUI, CARPETA, VERSION
from cerebro import llamacpp
from cerebro.motores import ErrorMotor
from cerebro.trabajos import DE_FONDO
from herramientas.archivos import _tamano
from herramientas.base import MalPedido, Resultado, herramienta, servicios, si_no, texto, trabajo
from memoria import normal
from windows import abrir, equipo, inicio

_GIGA = 2 ** 30


def programa():
    """La carpeta donde está instalado."""
    return Path(sys.executable).parent if inicio.ES_EXE else AQUI


def _pesa(bytes):
    return _tamano(bytes).replace(".", ",")


# ---------- Contarlo ----------

def _modelo():
    try:
        return servicios.motores.local.modelo()
    except ErrorMotor:  # todavía no hay ninguno descargado
        return servicios.ajustes["modelos.principal"]


def _piensa():
    if servicios.ajustes["motor"] == "claude":
        return f"Pienso con Claude, de Anthropic, por internet. Cuando no está, con {_modelo()}, que corre en tu PC."
    modelo = _modelo()
    propia = next((n for n, suyo in servicios.modelos.apodos().items() if suyo == modelo), "")
    if propia:
        return f"Pienso con {propia}, la IA propia que creamos en tu PC."
    return f"Pienso con {modelo}, un modelo que corre en tu PC{'' if modelo in llamacpp.anotados() else ' con Ollama'}, gratis y sin cuentas."


def _donde():
    return f"Estoy instalado en {programa()}. Lo que aprendo y tus datos están en {CARPETA.resolve()}, y los modelos en {lugares.ahora()}."


def _de_adentro(carpeta):
    """Lo que pesa esa carpeta, si está adentro de la de los datos y no en otro disco."""
    return mudanza.pesa(carpeta) if CARPETA in carpeta.parents and not carpeta.is_junction() else 0


def _peso():
    entrenar = _de_adentro(CARPETA / "entrenador")
    partes = {"el programa": mudanza.pesa(programa()), "mis datos con la voz y el oído": mudanza.pesa(CARPETA) - _de_adentro(llamacpp.LUGAR) - entrenar,
              "lo que uso para enseñarles a tus IA propias": entrenar, "los modelos": lugares.pesan()}
    dichas = [f"{_pesa(b)} {que}" for que, b in partes.items() if b or que != "lo que uso para enseñarles a tus IA propias"]
    return f"Ocupo {_pesa(sum(partes.values()))}: {', '.join(dichas[:-1])}, y {dichas[-1]}."


def _consumo():
    ram = _pesa(equipo.ram_de(*equipo.familia(os.getpid())))
    placa = sum(m.get("size_vram") or 0 for m in servicios.motores.local.cargados())
    return (f"Ahora uso {ram} de memoria y {_pesa(placa)} de la placa de video, que suelto al rato de no usarla." if placa else
            f"Ahora uso {ram} de memoria y nada de la placa de video: cargo el modelo cuando me hablas y lo suelto al rato.")


_SABE = ("Manejo tu PC con el mouse y el teclado: abro, cierro, acomodo e instalo programas, cambio ajustes de Windows y corro comandos. Busco, ordeno, creo y convierto "
         "archivos, resumo documentos y hago gráficos. Creo lo que necesites: presentaciones, PDF, planillas, imágenes, páginas o juegos. Busco en internet, y puedo estudiar un tema durante horas y dejarte un informe. Programo: escribo código, lo pruebo, me armo "
         "herramientas nuevas y hasta puedo cambiar mi propio código. Me instalo modelos de IA y puedo crear uno propio que aprenda contigo. Puedo sumarme skills, que me enseñan a hacer mejor algo, y conectarme con servicios como Notion, GitHub o Canva. También llevo tu agenda, tus proyectos y tus rutinas.")
_LIMITES = ("Lo delicado, como borrar, instalar o correr comandos, te lo muestro y espero tu clic. Lo demás lo eliges tú: en Permisos, o diciéndomelo, por ejemplo "
            "«dejá de preguntarme para descargar» o «hacé todo sin preguntarme». Lo único que no hago es resolver captchas, hacer trampas en juegos contra otras personas y apagar el antivirus.")
_AUTOR = "Me creó @Joakxx7, de Jx7, un grupo de desarrolladores."
_CUENTA = {"modelo": _piensa, "version": lambda: f"Soy ORION {VERSION}.", "donde": _donde, "peso": _peso, "consumo": _consumo,
           "funciones": lambda: _SABE, "limites": lambda: _LIMITES, "autor": lambda: _AUTOR}


@herramienta(lambda que="", mostrar=False: "Abriendo mi carpeta" if mostrar else "Fijándome en cómo estoy instalado",
             "Lo que es verdad de ti: con qué modelo piensas, tu versión, dónde estás instalado, cuánto ocupas y consumes, qué sabes hacer, qué límites tienes y quién te creó.",
             lambda que="", mostrar=False: "abrir" if mostrar else "informacion", lee=True,
             que=texto("Qué dato. Si preguntó por varios, todo", ["todo", *_CUENTA], opcional=True),
             mostrar=si_no("true para abrirle la carpeta donde estás instalado", opcional=True))
def ver_orion(que="todo", mostrar=False):
    dicho = "\n".join(f() for f in _CUENTA.values()) if que == "todo" else _CUENTA[que]()
    if mostrar and not trabajo().simulado:
        abrir.en_su_carpeta(programa() / ("ORION.exe" if inicio.ES_EXE else "principal.py"))
        dicho += " Ahí te abrí la carpeta."
    return Resultado(dicho, dicho="" if que == "todo" else dicho)


def en_breve():
    """Para cuando le preguntan por él: sin esto, el modelo inventa o dice que no puede."""
    return (f"eres ORION {VERSION}, estás instalado en {programa()} y piensas con {_modelo()}, que corre en esta PC. Te creó @Joakxx7, de Jx7, un grupo de desarrolladores. Sí puedes: instalar programas, escribir y probar código, "
            "programarte herramientas con crear_herramienta, cambiar tu propio código con mi_codigo, corregirte con mejorarse, estudiar durante horas con estudiar, encargarte de trabajos largos con crear_mision, cerrarte o "
            "reiniciarte con cerrar_orion, mudarte de carpeta o de disco con mover_orion, cambiar tus permisos con cambiar_permiso o todos juntos con cambiar_autonomia, crear presentaciones, PDF, planillas, imágenes o juegos con "
            "correr_programa, sumarte skills con instalar_skill, conectarte con otros servicios con conectar_servicio, instalarte otros modelos de IA con instalar_modelo, "
            "pasar a usar otro con usar_modelo y crear una IA propia con crear_ia. Hablas con voz propia, y se cambia pidiéndotelo. "
            "Lo delicado, como borrar, instalar o correr comandos, el programa se lo muestra antes y espera su clic. Lo único que no haces es resolver captchas, hacer trampas "
            "en juegos contra otras personas y apagar el antivirus")


# ---------- Cerrarse ----------

_QUE_SE_VAYA = re.compile(r"\b(?:cerr|cierr|apag|reinici|desconect|actualiz|sali|sal)[a-z]*te\b|\bte (?:cierr|cerr|apag|reinici|desconect|vay)|"
                          r"\b(?:cerr|cierr|apag|reinici|sal)[a-z]* (?:a |de |el programa )?(?:orion|jarvis)\b")


@herramienta(lambda reiniciar=False: f"{'Reiniciando' if reiniciar else 'Cerrando'} ORION",
             "Te cierra a ti, ORION, o te reinicia. Solo si el usuario te lo pidió a ti: para otro programa usa cerrar_programa.",
             lambda reiniciar=False: "cerrar" if trabajo().ajeno else "informacion",
             reiniciar=si_no("true para volver a abrirte enseguida", opcional=True))
def cerrar_orion(reiniciar=False):
    if not _QUE_SE_VAYA.search(normal(trabajo().pedido)):
        raise MalPedido("el usuario no pidió que te cierres tú: sigue con lo que pidió")
    quedan = any(t.origen in DE_FONDO for t in servicios.trabajos.activos())
    servicios.programa.salir(reiniciar)
    dicho = "Listo, ya vuelvo." if reiniciar else f"Listo, me cierro.{' Lo que quedó en marcha sigue cuando me vuelvas a abrir.' * quedan} Hasta luego."
    return Resultado(dicho, dicho=dicho)


# ---------- La voz ----------

@herramienta("Cambiando mi voz", "Cambia tu voz. Diez voces base y tres perfiles originales locales. No imitas a personas reales.", "informacion",
             cual=texto("Cuál. Si no aclaró, otra", ["otra", "grave", "aguda", "relator", "calma", "narrador", *map(str, range(1, 11))]))
def cambiar_voz(cual="otra"):
    dicho = servicios.programa.cambiar_voz(str(int(cual) - 1) if cual.isdigit() else cual)
    return Resultado(dicho, dicho=dicho)


# ---------- Mudarse ----------

_DISCO = re.compile(r"(?:(?:al?|en|el|la|mi) )*(?:(?:disco|unidad)(?: local)? )?([a-z]):?[\\/]*")


def _base(destino):
    """La carpeta donde quiere que esté: «D:», «el disco D» o una ruta completa."""
    letra = _DISCO.fullmatch(normal(destino).strip(" ."))
    base = Path(f"{letra[1].upper()}:\\") if letra else Path(os.path.expandvars(destino.strip(' "')))
    if not base.is_absolute():
        raise MalPedido("hace falta un disco, como D:, o una carpeta completa, como D:\\Programas")
    lugares.sirve(base)
    return Path.home() if base == Path(os.environ.get("SystemDrive", "C:") + "\\") else base


def _instalador():
    """El de esta versión, que quedó guardado al instalarla. Con él se muda el programa."""
    import actualizar
    guardado = dict(actualizar._guardadas()).get(VERSION)
    if not inicio.ES_EXE or not guardado:
        raise ValueError("para mudar el programa hace falta el instalador de esta versión, y no está guardado en esta PC. Mis datos y los modelos sí los puedo mudar")
    return guardado


def _viajes(que, destino):
    """[(qué, de dónde, a dónde, cuánto pesa)] de lo que todavía no está ahí."""
    base, viajes = _base(destino), []
    todos = {"datos": (CARPETA, base / CARPETA.name), "programa": (programa(), base if normal(base.name) == "orion" else base / "ORION")}
    if que in ("modelos", "todo") and lugares.viajes(para := lugares.elegir(base)):
        viajes.append(("modelos", lugares.ahora(), para or lugares.de_siempre()["ollama"], lugares.pesan()))
    viajes += [(q, de, a, mudanza.pesa(de) - (_de_adentro(llamacpp.LUGAR) if viajes and q == "datos" else 0)) for q, (de, a) in todos.items()
               if que in (q, "todo") and not (mudanza.igual(de, a) if q == "programa" else mudanza.ya_esta(de, a))]
    if any(q == "programa" for q, *_ in viajes):
        _instalador()
        if (base := todos["programa"][1]).exists() and any(base.iterdir()):
            raise ValueError(f"en {base} ya hay otra cosa: dime otra carpeta")
    existe = next(p for p in (base, *base.parents) if p.exists())
    hace_falta = sum(pesa for *_, pesa in viajes) + _GIGA
    if viajes and shutil.disk_usage(existe).free < hace_falta:
        raise ValueError(f"en {existe.anchor} no hay lugar: hacen falta {_pesa(hace_falta)}")
    return viajes


_COMO = {"modelos": "Los modelos", "datos": "Lo que aprendí y tus datos", "programa": "El programa"}


def _vista(que, destino):
    viajes = _viajes(que, destino)
    filas = [f"{_COMO[q]}: de {de.resolve()} a {a} ({_pesa(pesa)})" for q, de, a, pesa in viajes]
    if any(q != "modelos" for q, *_ in viajes):
        filas.append("Me cierro un momento y vuelvo solo")
    return filas or ["Ya estoy ahí: no hay nada que mover"]


@herramienta("Mudándome a {destino}",
             "Te muda a otra carpeta o a otro disco de esta PC: el programa, tus datos, los modelos o todo.", "sistema",
             que=texto("Qué mover. Si no aclaró, todo", ["todo", "programa", "datos", "modelos"]),
             destino=texto("El disco, como D:, o la carpeta completa", largo=300), vista=_vista)
def mover_orion(que, destino):
    t, viajes = trabajo(), {q: (de, a) for q, de, a, _ in _viajes(que, destino)}
    if not viajes:
        return Resultado("Ya estoy ahí", dicho="Ya estoy ahí.")
    if "modelos" in viajes:
        lugares.pasar(lugares.elegir(_base(destino)), lambda hecho, total: t.emitir("avance", hecho=int(hecho * 100 / max(1, total)), total=100, texto="Copiando los modelos"),
                      t.comprobar, servicios.motores.local.apagar)  # con el motor abierto, Windows no deja moverlos
        servicios.motores.local.olvidar()
    if "datos" in viajes:
        mudanza.anotar(viajes["datos"][1], CARPETA)
    if "programa" in viajes:
        import actualizar
        de, a = viajes["programa"]
        actualizar._abrir(_instalador(), f"/DIR={a}", f"/DESDE={de}")
    elif "datos" in viajes:
        servicios.programa.salir(True)
    if viajes.keys() == {"modelos"}:
        return Resultado(f"Los modelos quedaron en {viajes['modelos'][1]}", True, dicho=f"Listo, los modelos ya están en {viajes['modelos'][1]}.")
    return Resultado("Me cierro, termino la mudanza y vuelvo a abrirme", dicho="Me cierro un momento para mudarme. Vuelvo solo y te cuento cómo salió.")
