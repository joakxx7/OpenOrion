"""Escribir una contraseña guardada sin que el modelo la vea, y pedirle ayuda al usuario en lo que solo puede hacer una persona."""

from herramientas import programas
from herramientas.base import MalPedido, Resultado, herramienta, servicios, texto, trabajo
from memoria import normal
from seguridad.permisos import Bloqueo
from windows import controles, credenciales, entrada, ventanas


def _guardada(cual):
    hay = credenciales.lista()
    suyas = [x for x in hay if normal(x["nombre"]) == normal(cual)] or [x for x in hay if normal(cual) in normal(f"{x['nombre']} {x['donde']}")]
    if len(suyas) != 1:
        nombres = ", ".join(f"«{x['nombre']}» (para {x['donde']})" for x in suyas or hay)
        raise ValueError(f"{'hay varias así: ' + nombres if suyas else 'esa no está guardada. ' + ('Hay: ' + nombres if hay else 'Todavía no hay ninguna')}. "
                         "El usuario las guarda en Permisos, en la pestaña Contraseñas; por el chat no se reciben")
    return suyas[0]


def _donde(v):
    """El sitio que muestra ese navegador, o el programa."""
    return controles.sitio(v.id) if v.exe in programas.NAVEGADORES else v.exe


def _preparar(ventana, control, cual, que="contraseña"):
    v, c, _ = programas._elegir(ventana, control)
    ficha, donde = _guardada(cual), _donde(v)
    if donde != ficha["donde"] and not donde.endswith("." + ficha["donde"]):
        raise Bloqueo(f"«{ficha['nombre']}» está guardada para {ficha['donde']}, y ahí dice {donde or 'otra cosa'}. Puede ser una página que se hace pasar por la verdadera")
    if c.tipo != "campo":
        raise MalPedido("eso no es un campo donde se escribe")
    if que == "contraseña" and ficha["clase"] == "contraseña" and not c.clave:
        raise MalPedido("ese campo muestra lo que se escribe: no es el de la contraseña")
    if que == "usuario" and (c.clave or not ficha["usuario"]):
        raise MalPedido("ese campo es de contraseña" if c.clave else "no está guardado con qué usuario se entra")
    return v, c, ficha, donde


def _vista(**args):
    v, c, ficha, donde = _preparar(**args)
    return [f"Escribir {'el usuario de ' * (args.get('que') == 'usuario')}«{ficha['nombre']}» en el campo «{c.nombre or 'sin nombre'}»", f"En {donde}, ventana {v}",
            "La escribe ORION directo en el campo: el modelo no la ve, y no queda anotada"]


@herramienta(lambda cual, que, **_: f"Escribiendo {'el usuario de ' * (que == 'usuario')}«{cual}»",
             "Escribe una contraseña o un dato que el usuario guardó, en el campo que corresponde. No vas a ver su valor. Solo sirve en el sitio o el programa para el que se "
             "guardó. Nunca le pidas al usuario una contraseña por el chat.", "claves", manos=True, repetible=True, vista=_vista,
             ventana=texto("Programa o título"), control=texto("Número que dio ver_controles, o el nombre del campo"),
             cual=texto("Cómo se llama lo guardado, por ejemplo «correo»", largo=80),
             que=texto("Qué escribir. Si no lo pones, la contraseña", ["contraseña", "usuario"], opcional=True))
def usar_clave(ventana, control, cual, que="contraseña"):
    v, c, ficha, _ = _preparar(ventana, control, cual, que)
    secreto = ficha["usuario"] if que == "usuario" else credenciales.valor(ficha["nombre"])
    entrada.esperar_al_usuario(trabajo().comprobar)
    quedo, _ = controles.escribir(v.id, c, secreto, comprobar=trabajo().comprobar, clave=True)
    return Resultado(f"Escribí {'el usuario de ' * (que == 'usuario')}«{ficha['nombre']}» en su campo", None if c.clave else quedo)


# ---------- Lo que le toca a una persona ----------

@herramienta("Pidiéndote ayuda: {que}",
             "Le pide al usuario algo que solo puede hacer una persona, y espera a que lo haga para seguir: comprobar que no es un robot, escribir un código que le llegó al "
             "teléfono, elegir entre opciones personales. Úsala en vez de rendirte.", "informacion", manos=True, repetible=True,
             que=texto("Qué tiene que hacer, claro y corto", largo=300), ventana=texto("En qué ventana, si es en una", opcional=True))
def pedir_ayuda(que, ventana=""):
    t, v = trabajo(), ventanas.buscar(ventana) if ventana else None
    if v:
        entrada.esperar_al_usuario(t.comprobar)
        ventanas.al_frente(v.id, v)
    if not servicios.ejecutor.preguntar("Necesito tu ayuda", [que, *([f"En {v}"] if v else []), "Cuando esté listo, toca que sí y sigo yo"], t):
        raise ValueError("el usuario dijo que no")
    return Resultado("El usuario dice que ya está. Mira cómo quedó antes de seguir", True)
