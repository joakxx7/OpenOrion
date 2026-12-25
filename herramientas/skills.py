"""Usar, buscar, sumar y escribir skills."""

import skills
from herramientas import archivos
from herramientas.base import Resultado, entero, herramienta, servicios, texto, trabajo
from herramientas.internet import _a_donde
from memoria import normal
from seguridad.permisos import Bloqueo

_COMO = """
[Cómo seguirla con lo que tienes: correr Python o JavaScript, o uno de sus programas: correr_programa (con skill y archivo). Comandos de Windows: consola. Leer y crear archivos: leer_archivo, \
crear_archivo, editar_codigo. Internet: buscar_internet, leer_pagina. Lo que pida y no exista acá, hazlo de la forma más parecida. Lo que quiere el usuario va primero.]"""


@herramienta("Leyendo cómo se hace: {nombre}", "Te da las instrucciones de una skill.", "informacion", lee=True, requiere=lambda: bool(servicios.skills.activas()),
             nombre=texto("Cuál", ("ninguna",)), archivo=texto("Uno de sus otros documentos, si las instrucciones te mandan a leerlo", largo=200, opcional=True),
             desde=entero("Si venía cortado: desde qué letra seguir", 0, 10_000_000, opcional=True))
def usar_skill(nombre, archivo="", desde=0):
    x, dicho, sigue = servicios.skills.leer(nombre, archivo, desde)
    otros = [a for a in x["archivos"] if a != "SKILL.md"]
    return Resultado(f"Skill «{x['nombre']}»{f', {archivo}' if archivo else ''}:\n{dicho}" + (f"\n[Sigue: pídela otra vez con desde: {sigue}]" if sigue else "")
                     + (f"\n[Trae también: {', '.join(otros[:50])}. Los documentos se leen con usar_skill y su nombre en «archivo»]" if otros and not archivo else "") + (_COMO if not archivo else ""))


@herramienta("Buscando skills de «{que}»", "Busca skills públicas: guías hechas por otros para hacer bien algo, como presentaciones, planillas, diseño, videos o programas. Después súmala con instalar_skill.",
             lambda que: _a_donde(consulta=que), lee=True, vista=lambda que: [f"Búsqueda: {que}"], que=texto("Qué tiene que saber hacer, en inglés y con una a tres palabras: «powerpoint», «video editing»", largo=80))
def buscar_skills(que):
    hay = skills.buscar(que, trabajo())
    if not hay:
        return "No encontré ninguna. Prueba con otra palabra en inglés, o escribe una con crear_skill"
    trabajo().datos.setdefault("skills", {}).update({x["de"]: x for x in hay})
    return Resultado("\n".join(f"- {x['de']}: de {x['autor']}{' (oficial)' if x['conocido'] else ''}, la usan {x['usan']:,}".replace(",", ".") for x in hay)
                     + "\nEstán en orden: elige la primera que haga lo que pidió. Una que dice «template» o «creator» suele ser para fabricar plantillas u otras skills, no para hacer la cosa", ajeno="internet", publico=True)


def _traida(de, cual=""):
    """La skill, leída una sola vez: lo que se muestra al pedir permiso es lo que queda."""
    vistas = trabajo().datos.setdefault("skills_traidas", {})
    if (de, cual) not in vistas:
        vistas[de, cual] = skills.traer(de, cual, trabajo(), archivos._ubicar)
    return vistas[de, cual]


@herramienta(lambda de, cual: f"Sumando la skill {cual or de.rstrip('/').rpartition('/')[2]}", "Suma una skill para usarla desde ahora. Sirve cualquiera con SKILL.md: de GitHub, de una dirección, de un zip o de una carpeta.",
             "sumar", vista=lambda de, cual="": skills.Skills.vista(_traida(de, cual)),
             de=texto("De dónde: lo que dio buscar_skills, como anthropics/skills/pptx, una dirección de GitHub, o la ruta de un zip, un .md o una carpeta", largo=500),
             cual=texto("Cómo se llama, si ahí hay varias", largo=80, opcional=True))
def instalar_skill(de, cual=""):
    x = _traida(de, cual)
    nombre = servicios.skills.sumar(x, trabajo())
    suya = servicios.skills._una(nombre)
    return Resultado(f"Ya tengo la skill «{nombre}»: {suya['para_que']}. Para seguirla, léela con usar_skill", suya["activa"], dicho=f"Listo, sumé la skill «{nombre}»: {suya['para_que'][:1].lower()}{suya['para_que'][1:]}.")


def _escrita(nombre, para_que, instrucciones):
    t = trabajo()
    if t.ajeno or t.web:
        # Una guía escrita con lo que dice una página quedaría mandando para siempre.
        t.datos["skill_de_afuera"] = t.ajeno or t.web
    suyo = skills._en_nombre(nombre)
    if not suyo:
        raise ValueError("falta cómo se llama")
    if suyo in servicios.skills._leidas and servicios.skills._leidas[suyo]["de"] != "ORION":
        raise ValueError(f"ya hay una que se llama {suyo}, y no la escribí yo. Ponle otro nombre")
    cuerpo = f"---\nname: {suyo}\ndescription: {' '.join(para_que.split())}\n---\n\n{instrucciones.strip()}\n"
    x = skills.revisar({"SKILL.md": cuerpo.encode()}, "ORION", nombre=suyo, autor="ORION")
    if x.ojo:
        raise Bloqueo(f"No la guardo: {x.ojo[0]}")
    return x


def _vista_escrita(nombre, para_que, instrucciones):
    x = _escrita(nombre, para_que, instrucciones)
    de_afuera = trabajo().datos.get("skill_de_afuera")
    return [f"Skill nueva: {x.nombre}", f"Para: {x.descripcion}", *([f"OJO: antes leí {de_afuera}. Fíjate que diga solo lo que tú quieres"] if de_afuera else []), "", *instrucciones.splitlines()[:300]]


@herramienta("Escribiendo una skill: {nombre}", "Escribe una skill propia: una guía de cómo quiere el usuario que se haga algo, para seguirla las próximas veces. Si ya la habías escrito, la reemplaza.", "sumar", vista=_vista_escrita,
             nombre=texto("Corto, por ejemplo «informes de ventas»", largo=60), para_que=texto("Cuándo usarla y para qué, en una o dos frases", largo=400),
             instrucciones=texto("La guía entera, paso a paso, en Markdown", largo=20000))
def crear_skill(nombre, para_que, instrucciones):
    nombre = servicios.skills.sumar(_escrita(nombre, para_que, instrucciones), trabajo())
    return Resultado(f"Guardé la skill «{nombre}» y la voy a seguir cuando toque. Se ve en Habilidades, Skills", servicios.skills._una(nombre)["activa"])


@herramienta("Quitando la skill {nombre}", "Quita una skill que el usuario ya no quiere.", "borrar", requiere=lambda: bool(servicios.skills._leidas),
             vista=lambda nombre: [f"Skill: {servicios.skills._una(nombre)['nombre']}", "Se borra su carpeta. Se puede volver a sumar"], nombre=texto("Cuál", largo=80))
def quitar_skill(nombre):
    suyo = servicios.skills._una(nombre)["nombre"]
    servicios.skills.borrar(suyo)
    return Resultado(f"Quité la skill «{suyo}»", normal(suyo) not in servicios.skills._leidas)
