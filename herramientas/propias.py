"""Lo que ORION cambia de sí mismo cuando el usuario se lo pide."""

from cerebro.motores import Llamada
from herramientas.base import MalPedido, Resultado, herramienta, servicios, texto, todas, trabajo
from laboratorio import CATEGORIAS
from memoria import normal
from seguridad.permisos import BLOQUEADA, CATEGORIAS, DURACIONES, PERMITIDA, PREGUNTAR, Bloqueo
from windows import carpetas

_TITULOS = {c.titulo: id for id, c in CATEGORIAS.items() if not c.oculta}
_COMO = {"permitir": PERMITIDA, "preguntar": PREGUNTAR, "bloquear": BLOQUEADA}
_CUANTO = {"una hora": "hora", "hoy": "hoy", "siempre": "siempre"}
_DICHO = {PERMITIDA: "se hace sin preguntar", PREGUNTAR: "pregunta cada vez", BLOQUEADA: "está bloqueado"}


@herramienta(lambda que, nombre: f"Programando una herramienta: {que if len(que) < 90 else que[:90].rsplit(' ', 1)[0] + '…'}",
             "Te programas una herramienta nueva, con código Python, para algo que ninguna de las tuyas sabe hacer: calcular, convertir o analizar algo de una forma especial, o traer un "
             "dato de un sitio público. Se escribe y se prueba sola, y el usuario la aprueba. Después úsala con los datos del pedido. También sirve para arreglar una que ya programaste.",
             "informacion", solo_local=False,
             que=texto("Qué tiene que hacer, con todos los detalles que dio el usuario", largo=1500),
             nombre=texto("Solo para arreglar una que ya programaste: su nombre. Si es nueva, no lo pongas", largo=60, opcional=True))
def crear_herramienta(que, nombre=""):
    t = trabajo()
    m = servicios.taller.crear(que, t, nombre)
    r = servicios.ejecutor.ejecutar(Llamada("aprobar_herramienta", {"nombre": m["nombre"]}), t)
    if not r.ok:
        return Resultado(f"La programé y la probé, pero no quedó agregada: {r.texto.removeprefix('Error: ')}. Sigue en Habilidades, Herramientas propias, por si el usuario la quiere agregar después", ok=False)
    listo = f"Listo, ya la tienes: mia_{m['nombre']} ({', '.join(m['parametros']) or 'sin datos'}). {m['descripcion']}."
    datos = servicios.taller.estrenar(m["nombre"], t)
    if datos is None:
        return Resultado(f"{listo} Todavía no la usaste. Si el usuario pidió un resultado, úsala ahora con sus datos: no digas ninguno que no te haya dado ella", True)
    r = servicios.ejecutor.ejecutar(Llamada(f"mia_{m['nombre']}", datos), t)
    return Resultado(f"{listo} Ya la usé con lo que pidió el usuario. {'Contestó' if r.ok else 'No salió'}: {r.texto.removeprefix('Error: ')}", True)


@herramienta(lambda nombre: f"Agregando a mis herramientas «{servicios.taller.titulo(nombre)}»", "Agrega la herramienta recién programada.", "crear", interna=True,
             vista=lambda nombre: servicios.taller.vista(nombre), nombre=texto("Cuál"))
def aprobar_herramienta(nombre):
    antes = servicios.taller.aprobar(nombre)
    return Resultado("Quedó agregada", f"mia_{nombre}" in todas, {"con": "herramienta", "nombre": nombre, "version": antes})


@herramienta("Buscando qué mejorar de mí",
             "Te mejoras a ti mismo: mides cómo andas con tus propias pruebas, encuentras qué te sale mal, escribes arreglos y los pruebas aparte, sin molestar. Úsala cuando el usuario "
             "te pida que te mejores, te automejores o corrijas tus errores.", "informacion",
             tema=texto("Solo si pidió mejorar algo en particular", valores=[*CATEGORIAS], opcional=True))
def mejorarse(tema=""):
    servicios.mejoras.buscar(tema)
    despues = {"sola": "las que sirvan las empiezo a usar", "proponer": "las que sirvan te las muestro para que las apruebes"}.get(
        servicios.ajustes["automejora"], "las que sirvan te las muestro para que las apruebes")
    return Resultado("Empecé: primero mido cómo ando y después pruebo arreglos. Tarda entre diez minutos y media hora, y lo hago en los ratos en que no me necesites; "
                     f"{despues}. Se ve en Evolución, Mejoras", True)


_AUTONOMIA = {"cuidadosa": "Miro, busco y anoto solo. Antes de tocar algo de tu PC, te pregunto", "normal": "Hago solo lo de todos los días, y te pregunto lo que cambia algo importante",
              "total": "Hago todo sin preguntar, menos lo que se confirma siempre: borrar, instalar, la consola, el Registro, claves, permisos, sumar skills o conectores y mandar algo en tu nombre",
              "sin limites": "Hago todo lo que me pidas sin preguntar: también borro a la Papelera, instalo, uso la consola y me cambio el código. Solo espero tu clic en contraseñas, compras, mensajes en tu nombre, "
                             "cerraduras y lo que no tiene vuelta atrás, o si la idea salió de una página y no de ti"}


def _vista_autonomia(cual):
    t = trabajo()
    if t.ajeno or t.web:
        raise Bloqueo("No cambio mis permisos en un pedido donde leí algo de afuera: pídemelo solo, o hazlo en Permisos")
    ahora = servicios.permisos.autonomia()
    return [f"Ahora: {ahora or 'a tu medida'}", f"Queda: {cual.replace('limites', 'límites')}. {_AUTONOMIA[cual]}", "Lo que pusiste en «Nunca» sigue igual"]


@herramienta("Poniendo mi autonomía en «{cual}»", "Cambia cuánto haces sin preguntar, todo de una vez. Úsala si el usuario dice que hagas todo solo o que no le preguntes más (total), "
             "que no tengas limitaciones ni restricciones (sin limites), que vuelvas a lo de siempre (normal), o que le preguntes todo (cuidadosa). Él lo confirma.", "permisos", vista=_vista_autonomia, cual=texto("Cuánta", tuple(_AUTONOMIA)))
def cambiar_autonomia(cual):
    servicios.permisos.poner_autonomia(cual)
    return Resultado(f"Listo, autonomía {cual.replace('limites', 'límites')}. {_AUTONOMIA[cual]}", servicios.permisos.autonomia() == cual, dicho=f"Listo. {_AUTONOMIA[cual]}.")


def _lugar(donde):
    """(tipo de regla, valor) de «Chrome», «youtube.com» o una carpeta."""
    from herramientas.programas import alcance
    if any(x in donde for x in "\\/") or normal(donde) in map(normal, carpetas.personales()):
        return "carpeta", str(carpetas.ubicar(donde, carpetas.autorizadas(servicios.ajustes["carpetas"])))
    if "." in donde and not donde.lower().endswith(".exe"):
        return "sitio", donde
    return "programa", donde if donde.lower().endswith(".exe") else alcance(nombre=donde)[0].valor


def _cambio(que, como, donde="", cuanto="siempre"):
    """(categoría, nivel, regla o None), si se puede."""
    t = trabajo()
    if t.ajeno or t.web:
        raise Bloqueo("No cambio mis permisos en un pedido donde leí algo de afuera: pídemelo solo, o hazlo en Permisos")
    categoria, nivel = _TITULOS[que], _COMO[como]
    if nivel == PERMITIDA and CATEGORIAS[categoria].siempre_pregunta:
        raise Bloqueo(f"«{que}» se confirma siempre, y eso no se puede cambiar")
    if not donde:
        if cuanto != "siempre":
            raise MalPedido("por un rato solo se puede para un programa, un sitio o una carpeta: ponlo en «donde»")
        return categoria, nivel, None
    if nivel == PREGUNTAR:
        raise MalPedido("para un lugar en particular solo se puede permitir o bloquear")
    return categoria, nivel, (*_lugar(donde), _CUANTO[cuanto])


def _vista_charlas(cuales):
    m = servicios.memoria
    cuantos = len(m.una_charla(m.charla)) if cuales == "esta" else m.filas("SELECT count(*) n FROM mensajes")[0]["n"]
    return [f"Borrar {'esta charla' if cuales == 'esta' else 'todas las charlas guardadas'}: {cuantos} mensajes", "No se puede deshacer. Los recuerdos, las tareas y las notas quedan"]


@herramienta(lambda cuales: "Borrando esta charla" if cuales == "esta" else "Borrando todas las charlas", "Borra lo que hablaron: esta charla, o todas las guardadas.", "borrar",
             vista=_vista_charlas, cuales=texto("Cuáles", ["esta", "todas"]))
def borrar_charla(cuales):
    servicios.cerebro.borrar_charlas(cuales == "todas")
    trabajo().emitir("ajustes", charla_nueva=True)  # la ventana deja de mostrarla
    return Resultado("Listo, borré " + ("esta charla" if cuales == "esta" else "todas las charlas guardadas"), True)


def _vista(que, como, donde="", cuanto="siempre"):
    categoria, nivel, regla = _cambio(que, como, donde, cuanto)
    if regla:
        return [f"{que}: {'permitir' if nivel == PERMITIDA else 'bloquear'} en {regla[1]}", f"Vale {DURACIONES[regla[2]]}", CATEGORIAS[categoria].detalle]
    return [f"{que}: ahora {_DICHO[servicios.permisos.nivel(categoria)]}", f"Queda así: {_DICHO[nivel]}", CATEGORIAS[categoria].detalle]


@herramienta(lambda que, como, donde, **_: f"Cambiando el permiso «{que}» a {como}{f' en {donde}' if donde else ''}",
             "Cambia un permiso tuyo cuando el usuario lo pide: que algo se haga sin preguntar, que se pregunte, o que no se haga nunca. Él ve el cambio y lo confirma. "
             "No sirve para lo que se confirma siempre.", "permisos", vista=_vista,
             que=texto("Qué permiso", tuple(_TITULOS)), como=texto("Cómo queda", tuple(_COMO)),
             donde=texto("Solo para un programa, un sitio o una carpeta: cuál", largo=300, opcional=True),
             cuanto=texto("Por cuánto tiempo, si es para un lugar", tuple(_CUANTO), opcional=True))
def cambiar_permiso(que, como, donde="", cuanto="siempre"):
    categoria, nivel, regla = _cambio(que, como, donde, cuanto)
    if regla:
        tipo, valor, hasta = regla
        servicios.permisos.agregar_regla(nivel, categoria, tipo, valor, f"{que}: en {donde}", hasta)
        return Resultado(f"Listo: {que}, {'permitido' if nivel == PERMITIDA else 'bloqueado'} en {donde}, {DURACIONES[hasta]}", True)
    servicios.permisos.cambiar(categoria, nivel)
    return Resultado(f"Listo: «{que}» ahora {_DICHO[nivel]}", servicios.permisos.nivel(categoria) == nivel)
