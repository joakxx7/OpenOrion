"""Las IA propias: crearlas, hablarles, enseñarles y mejorarlas. Y dejar lo que ORION aprende en la carpeta que diga el usuario."""

from pathlib import Path

from cerebro import aprendido
from herramientas import archivos
from herramientas.base import MalPedido, Resultado, entero, herramienta, lista, servicios, si_no, texto, trabajo
from modelos import pesa
from seguridad.permisos import Alcance
from seguridad.registro import reversion
from windows import carpetas

_NOMBRE = texto("Cómo se llama esa IA", largo=40)
_CON = texto("Solo si el usuario dijo con qué enseñarle. placa: la de video. procesador: sin usar la placa, tarda horas. nube: sin usar esta PC",
             ["placa", "procesador", "nube"], opcional=True)
_HILOS = entero("Cuántos hilos del procesador puede usar como mucho, si el usuario lo dijo", 1, 256, opcional=True)


@reversion("ia")
def _deshacer_ia(clave):
    return f"Borré la IA {servicios.ias.borrar(clave)}"


# ---------- Dónde ----------

def _lugar(carpeta):
    """(la carpeta, si está fuera de las autorizadas). El usuario puede elegir cualquiera, menos las de Windows y las de claves: fuera de las suyas, se le pregunta."""
    try:
        return archivos._ubicar(carpeta, nueva=True), False
    except MalPedido:
        raise
    except ValueError as e:
        if not Path(carpeta.strip().strip('"')).is_absolute():
            raise e from None
        return carpetas.por_crear(carpeta), True


def _permiso_de(carpeta):
    return "permisos" if carpeta and _lugar(carpeta)[1] else "ordenar"


def _alcance_de(carpeta):
    lugar, afuera = _lugar(carpeta) if carpeta else (None, True)
    return [] if afuera else [Alcance("carpeta", str(lugar), f"en la carpeta {lugar.name}")]


def _aviso_de(carpeta):
    lugar, afuera = _lugar(carpeta)
    return [f"Carpeta: {lugar}", *(["No es una de tus carpetas autorizadas: voy a escribir ahí nada más que esto"] if afuera else [])]


# ---------- Crear y hablar ----------

def _descarga():
    falta = servicios.ias.falta_bajar()
    return [f"Para poder enseñarle hay que descargar {pesa(falta)}, una sola vez: Python, PyTorch y el modelo Qwen, de sus sitios oficiales"] if falta else []


def _vista_crear(nombre, para, caracter="", saber=(), cerebro=False, con="", hilos=0):
    return [f"Se llama «{nombre}» y sirve para: {para}", *(f"Va a leer {archivos._ubicar(x)}" for x in saber), *([] if con == "nube" else _descarga()),
            "Corre en esta PC. Lo que aprende queda acá, y se borra cuando quieras"]


@herramienta("Creando la IA «{nombre}»",
             "Crea una IA propia, hecha para el usuario, que corre en esta PC: una especialista en lo que él diga, con su nombre y su carácter, que también puede leer sus archivos; o una versión "
             "chica de ti mismo. El modelo base lo elijo yo según para qué sea y la placa que haya (uno más grande para programar o idiomas, uno chico para un tema simple). Se puede usar enseguida, "
             "y después aprende sola: le escribes ejemplos, la entrenas y te quedas con la versión que mejor contesta.",
             lambda con="", **_: "instalar" if con != "nube" and servicios.ias.falta_bajar() else "programar", vista=_vista_crear,
             nombre=_NOMBRE, para=texto("Para qué sirve, con todo lo que haya dicho el usuario", largo=600),
             caracter=texto("Cómo habla y cómo es, si lo dijo", largo=600, opcional=True), saber=lista("Archivos o carpetas del usuario que tiene que leer, si los nombró", 20, opcional=True),
             cerebro=si_no("true si es tu propia IA, la que aprende a trabajar como tú. false si es para un tema", opcional=True), con=_CON, hilos=_HILOS)
def crear_ia(nombre, para, caracter="", saber=(), cerebro=False, con="", hilos=0):
    ias = servicios.ias
    f = ias.crear(nombre, para, caracter, [archivos._ubicar(x) for x in saber], cerebro)
    nombre, leyo = f["nombre"], f["leyo"]
    if con or hilos:
        ias.recursos(f["clave"], placa=con != "procesador", hilos=hilos or None)
    ias.mejorar(f["clave"], nube=carpetas.personales().get("Documentos", Path.home()) if con == "nube" else "")
    sigue = ("Ahora preparo los ejemplos, y te dejo en Documentos una carpeta con todo para enseñarle en la nube." if con == "nube" else
             "Ahora le enseño aparte, y te aviso cuando termine: puedes seguir usando la PC.")
    if cerebro:
        dicho = (f"Listo, creé {nombre}. Aprende de los pedidos que me salieron bien y de otros que practico yo. Si en las pruebas trabaja mejor que el modelo chico de ahora, "
                 f"la uso en modo gaming. {sigue}")
    else:
        sabe = [f"leyó {leyo['archivos']} archivo{'s' * (leyo['archivos'] != 1)}"] * bool(leyo["archivos"]) + [f"ya sabe lo que estudié de {' y de '.join(leyo['estudios'][:3])}"] * bool(leyo["estudios"])
        pero = f" No pude leer {', '.join(leyo['sin_leer'][:4])}." if leyo["sin_leer"] else ""
        dicho = f"Listo, creé a {nombre}{': ' + ', y '.join(sabe) if sabe else ''}.{pero} Ya le puedes hablar: dime «preguntale a {nombre}» y lo que quieras. {sigue}"
    return Resultado(dicho, True, {"con": "ia", "clave": f["clave"]}, dicho=dicho)


@herramienta("Preguntándole a {nombre}", "Le habla a una IA propia del usuario. Contesta ella, con lo que leyó y lo que le enseñaron, y su respuesta se la lees tal cual.", "informacion", repetible=True,
             nombre=_NOMBRE, pregunta=texto("Lo que le quiere decir el usuario, completo", largo=4000))
def preguntar_a_ia(nombre, pregunta):
    quien = servicios.ias.cual(nombre)["nombre"]
    dijo = servicios.ias.preguntar(nombre, pregunta, trabajo())
    return Resultado(f"{quien} contestó: {dijo}", ajeno=f"lo que contestó {quien}", dicho=f"{quien} dice: {dijo}")


# ---------- Enseñarle ----------

@herramienta("Enseñándole a {nombre}",
             "Le enseña a una IA propia: la respuesta que tendría que haber dado, o archivos para que lea. Úsala cuando el usuario diga que esa IA contestó mal, cómo tiene que contestar, o que aprenda algo.",
             "programar", nombre=_NOMBRE, respuesta=texto("Lo que tenía que contestar, con las palabras del usuario", largo=4000, opcional=True),
             pregunta=texto("A qué pregunta. Vacío: la última que le hicieron", largo=1000, opcional=True), saber=lista("Archivos o carpetas que tiene que leer", 20, opcional=True))
def ensenar_a_ia(nombre, respuesta="", pregunta="", saber=()):
    if not respuesta and not saber:
        raise MalPedido("falta qué enseñarle: la respuesta correcta, o qué archivos tiene que leer")
    partes = []
    if respuesta:
        nombre, pregunta = servicios.ias.ensenar(nombre, respuesta, pregunta)
        partes.append(f"Anotado. Si le vuelven a preguntar «{pregunta[:80]}», {nombre} ya lo tiene en cuenta, y en la próxima mejora lo aprende.")
    if saber:
        leyo = servicios.ias.sumar_saber(nombre, [archivos._ubicar(x) for x in saber])
        if not leyo["archivos"]:
            raise ValueError(f"no pude leer nada de eso: {', '.join(leyo['sin_leer'][:6]) or 'no hay archivos de texto'}")
        partes.append(f"{servicios.ias.cual(nombre)['nombre']} leyó {leyo['archivos']} archivo{'s' * (leyo['archivos'] != 1)}." + (f" No pude leer {', '.join(leyo['sin_leer'][:4])}." if leyo["sin_leer"] else ""))
    dicho = " ".join(partes)
    return Resultado(dicho, True, dicho=dicho)


# ---------- Todo lo demás ----------

_HACE = {"ver": "Mirando las IA propias", "mejorar": "Enseñándole a", "volver": "Volviendo a la versión anterior de", "recursos": "Cambiando con qué trabaja", "mudar": "Mudando a",
         "nube": "Preparando en la nube a", "traer": "Trayendo lo que aprendió", "borrar": "Borrando a"}


def _estado(x):
    va = x["trabajando"]
    aprendio = f"versión {x['version']}, aprendió de {next(v['ejemplos'] for v in x['versiones'] if v['n'] == x['version'])} ejemplos" if x["version"] else "todavía no aprendió de ejemplos"
    datos = [f"para {x['para']}", aprendio, f"tiene {x['nuevos']} cosas nuevas de las que aprender" if x["nuevos"] else "", f"leyó {x['partes']} partes de textos" if x["partes"] else "",
             "aprende con la placa" if x["recursos"]["placa"] else "aprende solo con el procesador", f"ocupa {pesa(x['ocupa'])} en {x['carpeta']}",
             f"ahora: {va['paso']} {va.get('detalle') or ''}".strip() if va else ""]
    return f"{x['nombre']}: {'; '.join(filter(None, datos))}"


def _vista(que, nombre="", carpeta="", con="", hilos=0, sola=None):
    f = servicios.ias.cual(nombre) if que != "ver" else {}
    return {"borrar": lambda: [f"IA: {f['nombre']}, {f['para']}", "Se borra lo que aprendió, lo que leyó y lo que hablaron. No se puede recuperar"],
            "mudar": lambda: [f"IA: {f['nombre']}", *_aviso_de(carpeta)], "nube": lambda: [f"IA: {f['nombre']}", *_aviso_de(carpeta), "La carpeta va a tener cosas que hablaste con ella. No se sube nada solo"],
            "mejorar": lambda: [f"IA: {f['nombre']}", *_descarga()]}.get(que, lambda: [f"IA: {f['nombre']}"] if f else [])()


def _categoria(que="ver", carpeta="", **_):
    if que in ("mudar", "nube") and carpeta:
        return _permiso_de(carpeta)
    return {"ver": "informacion", "borrar": "borrar", "mejorar": "instalar" if que == "mejorar" and servicios.ias.falta_bajar() else "programar"}.get(que, "programar")


@herramienta(lambda que="ver", nombre="", **_: f"{_HACE.get(que or 'ver')} {nombre if que != 'ver' else ''}".strip(),
             "Maneja las IA propias. ver: cuáles hay y cómo van. mejorar: entrenarla otra vez con lo nuevo; queda solo si contesta mejor. volver: a su versión anterior. recursos: con qué puede trabajar y "
             "si se mejora por su cuenta. mudar: guardarla en otra carpeta o disco. nube: preparar una carpeta para enseñarle en internet, sin usar esta PC. traer: cargar lo que aprendió ahí. borrar.",
             _categoria, vista=_vista, alcance=lambda que="", carpeta="", **_: _alcance_de(carpeta) if que in ("mudar", "nube") else [],
             que=texto("Qué hacer", list(_HACE)), nombre=texto("Cuál. Vacío si hay una sola", largo=40, opcional=True),
             carpeta=texto("Para mudar y nube, a qué carpeta. Para traer, dónde está el archivo aprendido.gguf", largo=300, opcional=True), con=_CON, hilos=_HILOS,
             sola=si_no("Para recursos: si se mejora por su cuenta cuando nadie usa la PC", opcional=True))
def manejar_ia(que, nombre="", carpeta="", con="", hilos=0, sola=None):
    ias = servicios.ias
    if que == "ver":
        return "\n".join(_estado(x) for x in ias.lista()["ias"]) or "Todavía no hay ninguna. Se hace con crear_ia"
    f = ias.cual(nombre)
    if que in ("mudar", "nube", "traer") and not carpeta:
        raise MalPedido(f"falta {'dónde está el archivo' if que == 'traer' else 'a qué carpeta'}: pregúntaselo al usuario")
    if que == "mejorar":
        if con or hilos:
            ias.recursos(f["clave"], placa=con != "procesador", hilos=hilos or None)
        ias.mejorar(f["clave"])
        dicho = f"Me pongo a enseñarle a {f['nombre']}, aparte. Te aviso si quedó mejor: si no, me quedo con la de ahora."
    elif que == "volver":
        f = ias.volver(f["clave"])
        dicho = f"{f['nombre']} volvió a {'su versión ' + str(f['version']) if f['version'] else 'como era al principio'}."
    elif que == "recursos":
        if not con and not hilos and sola is None:
            raise MalPedido("falta qué cambiar: con (placa o procesador), hilos o sola")
        f = ias.recursos(f["clave"], placa=None if con in ("", "nube") else con == "placa", hilos=hilos or None, **({} if sola is None else {"sola": sola}))
        r = f["recursos"]
        dicho = (f"{f['nombre']} usa {'la placa de video' if r['placa'] else 'solo el procesador'}{', y hasta ' + str(r['hilos']) + ' hilos' if r['hilos'] else ''}. "
                 f"{'Se mejora por su cuenta cuando no usas la PC.' if f['sola'] else 'Se mejora solo cuando tú lo pides.'}")
    elif que == "mudar":
        dicho = f"{f['nombre']} ahora vive en {ias.mudar(f['clave'], _crear(carpeta))}."
    elif que == "nube":
        ias.mejorar(f["clave"], nube=_crear(carpeta))
        dicho = f"Preparo los ejemplos para enseñarle a {f['nombre']} en la nube, y te aviso cuando la carpeta esté lista."
    elif que == "traer":
        ias.traer(f["clave"], archivos._ubicar(carpeta))
        dicho = f"Cargué lo que aprendió {f['nombre']}. Ahora compruebo si contesta mejor que antes, y te aviso."
    else:
        dicho = f"Borré a {ias.borrar(f['clave'])}."
    return Resultado(dicho, True, dicho=dicho)


def _crear(carpeta):
    lugar = _lugar(carpeta)[0]
    lugar.mkdir(parents=True, exist_ok=True)
    return lugar


# ---------- Lo que aprende ORION ----------

@herramienta(lambda carpeta="", tema="", **_: f"Guardando lo que aprendí{f' de {tema}' if tema else ''}",
             "Guarda en la carpeta que diga el usuario lo que aprendiste, en archivos que se pueden leer: lo que sabes de él, lo que estudiaste con sus fuentes, y cómo se hacen las cosas.",
             lambda carpeta="", siempre="", **_: "informacion" if siempre == "no" else _permiso_de(carpeta),
             vista=lambda carpeta="", tema="", siempre="": ["Dejo de guardar ahí lo nuevo" if siempre == "no" else f"Lo que aprendí{f' de {tema}' if tema else ''}", *(_aviso_de(carpeta) if carpeta else []),
                                                            *(["Desde ahora, lo nuevo que aprenda también queda ahí"] if siempre == "si" else [])],
             alcance=lambda carpeta="", **_: _alcance_de(carpeta),
             carpeta=texto("Dónde, como lo dijo el usuario: Documentos, D:\\Cosas", largo=300, opcional=True), tema=texto("Solo lo de ese tema, si lo dijo", largo=200, opcional=True),
             siempre=texto("si: desde ahora, todo lo que aprendas también queda ahí. no: dejar de hacerlo", ["si", "no"], opcional=True))
def guardar_aprendido(carpeta="", tema="", siempre=""):
    a = servicios.aprendido
    if siempre == "no":
        antes = a.donde
        a.siempre("")
        dicho = f"Listo, ya no guardo lo que aprendo en {antes}. Lo que hay ahí queda." if antes else "No estaba guardando lo que aprendo en ninguna carpeta aparte."
        return Resultado(dicho, True, dicho=dicho)
    if not carpeta:
        raise MalPedido("falta en qué carpeta: pregúntaselo al usuario")
    if servicios.memoria.guarda() is False:
        raise ValueError("en modo privado no uso la memoria")
    donde = _crear(carpeta)
    estaba = (donde / aprendido.CARPETA).exists()
    lugar, todos, _ = a.guardar(donde, tema)
    if not todos:
        raise ValueError(f"todavía no aprendí nada{f' de {tema}' if tema else ''}")
    if siempre == "si":
        a.siempre(lugar.parent)
    dicho = f"Guardé lo que aprendí en {lugar}: {len(todos)} archivo{'s' * (len(todos) != 1)}.{' Desde ahora, lo nuevo también queda ahí.' if siempre == 'si' else ''}"
    return Resultado(dicho, True, None if estaba or siempre == "si" else {"con": "a_papelera", "rutas": [str(lugar)]}, dicho=dicho)
