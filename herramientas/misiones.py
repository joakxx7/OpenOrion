"""Lo que ORION hace por su cuenta: misiones, avisos, estudio y rutinas."""

import re

from cerebro import condiciones, conocidos, decision, rutinas
from cerebro.investigacion import en_papel
from cerebro.motores import Llamada
from cerebro.planificacion import Paso, Plan
from cerebro.trabajos import DE_FONDO, URGENCIA
from fechas import UNA_SEMANA
from herramientas import archivos, programas
from herramientas.base import Resultado, entero, herramienta, lista, servicios, si_no, texto, trabajo
from herramientas.programas import buscar_app
from seguridad.registro import reversion
from windows import carpetas, documentos

_CUANTOS = entero("Cuántos minutos puede llevarle como máximo, solo si el usuario puso un límite", 1, UNA_SEMANA, opcional=True)
_EN_COLA = 20


@reversion("mision")
def _cancelar_mision(id):
    return "Misión cancelada" if servicios.trabajos.cancelar(id) else "Ya había terminado"


@reversion("rutina")
def _borrar_rutina(id):
    servicios.rutinas.borrar(id)
    return "Rutina borrada"


def _encolar(pedido, origen="mision", plan=None, minutos=0, prioridad=None):
    if no := decision.sin_trampas(pedido):
        raise ValueError(no)
    if trabajo().origen in DE_FONDO:
        raise ValueError("ya estás dentro de una misión: hazlo ahora, como parte de ella")
    if len([f for f in servicios.trabajos.historial(60, *DE_FONDO) if f["estado"] in ("en cola", "en curso")]) >= _EN_COLA:
        raise ValueError(f"ya hay {_EN_COLA} misiones esperando")
    return servicios.trabajos.encolar(pedido, origen, plan, minutos, prioridad)


def _empezo(id, texto):
    return Resultado(f"{texto} Es la misión X{id}, va por su cuenta y le aviso al terminar", True, {"con": "mision", "id": id}, dicho=texto)


@herramienta("Preparando la misión «{objetivo}»",
             "Deja un trabajo largo o de varios pasos en marcha por su cuenta, aunque lleve horas, mientras el usuario sigue con otra cosa. Úsala si "
             "pide que lo hagas en segundo plano, mientras tanto, toda la noche o cuando puedas; si no, hazlo ahora.", "programar",
             objetivo=texto("Todo lo que hay que lograr, con sus datos, como una orden completa"), minutos=_CUANTOS,
             prioridad=texto("Si no lo dijo, normal", list(URGENCIA), opcional=True))
def crear_mision(objetivo, minutos=0, prioridad="normal"):
    return _empezo(_encolar(objetivo, minutos=minutos, prioridad=URGENCIA[prioridad]), "Me encargo de eso y te aviso.")


@herramienta("Vigilando para avisarte",
             "Avisa cuando pase algo en la PC, sin que el usuario tenga que esperar mirando: que termine una compilación, una descarga o una "
             "exportación, que un programa se abra o se cierre, que aparezca una ventana o un archivo, o que una ventana muestre un texto. Para saber "
             "que algo terminó bien, lo seguro es el archivo que deja (archivo_existe) o lo que dice su ventana (texto_en_ventana); programa_quieto "
             "solo ve que dejó de tener actividad. Para una hora fija usa crear_recordatorio.", "programar",
             condicion=texto("Qué hay que esperar", list(condiciones.CONDICIONES)),
             valor=texto("De qué: el programa, parte del título, «Descargas/archivo.zip», «ventana: texto» o «C: 20»", largo=200),
             mensaje=texto("Qué decirle cuando pase, en una frase", largo=300), minutos=_CUANTOS)
def avisar_cuando(condicion, valor, mensaje, minutos=180):
    ya, detalle = condiciones.se_cumple(condicion, valor)
    if ya:
        return f"No hace falta esperar: {detalle}"
    que = condiciones.en_palabras(condicion, valor)
    plan = Plan(f"Avisar: {mensaje}", [
        Paso(f"Esperar {que}", tipo="esperar", argumentos={"condicion": condicion, "valor": valor, "minutos": minutos}),
        Paso(mensaje, tipo="decir")], fijo=True)
    return _empezo(_encolar(f"Avisar cuando pase esto: {que.removeprefix('que ')}", plan=plan),
                   f"Lo vigilo y te aviso. Por ahora {detalle}.")


def _donde_va(informe, tema):
    """El archivo para dejar lo aprendido. Nunca pisa otro."""
    p = archivos._ubicar(informe, nueva=True)
    if p.is_dir():
        p /= "Lo que aprendí de " + re.sub(r'[\\/:*?"<>|\s]+', " ", tema)[:80].strip() + ".txt"
    return archivos._libre(p if p.suffix.lower() in documentos.CREABLES else p.with_name(p.name + ".txt"))


def _dejar_informe(e, informe, tema, t):
    """Con los mismos permisos que cualquier archivo nuevo."""
    p = _donde_va(informe, tema)
    r = servicios.ejecutor.ejecutar(Llamada("crear_archivo", {"ruta": str(p), "contenido": en_papel(e)}), t)
    carpeta = next((n for n, ruta in carpetas.personales().items() if ruta == p.parent), p.parent.name)
    return f" Te dejé el informe «{p.name}» en {carpeta}." if r.ok else f" No pude dejar el informe en {carpeta}: {r.texto}."


def _rato(minutos):
    if minutos >= 1440 and not minutos % 1440:
        return "un día" if minutos == 1440 else f"{minutos // 1440} días"
    horas, resto = divmod(minutos, 60)
    if not horas:
        return "media hora" if resto == 30 else f"{resto} minutos"
    return ("una hora" if horas == 1 else f"{horas} horas") + (" y media" if resto == 30 else f" y {resto} minutos" if resto else "")


@herramienta("Estudiando «{tema}»",
             "Estudia un tema en internet por su cuenta, todo el tiempo que el usuario diga: arma un temario, lee varias fuentes, sigue con "
             "preguntas nuevas y deja un informe. Si no dijo qué tema, elige uno que le sirva por lo que sabes de él. Para contestar algo "
             "ahora mismo usa investigar.", "programar",
             tema=texto("Qué estudiar", largo=300), minutos=entero("Cuántos minutos: 7 horas son 420. Si no lo dijo, 20", 5, UNA_SEMANA, opcional=True),
             informe=texto("Solo si pidió un archivo con lo que aprendió: dónde dejarlo, por ejemplo «Escritorio/Lo que aprendí de C++.txt»", largo=300, opcional=True),
             seguir=si_no("true para seguir con un tema que ya estudiaste, desde donde quedó", opcional=True))
def estudiar(tema, minutos=20, informe="", seguir=False):
    t = trabajo()
    if no := decision.sin_trampas(tema):  # también al retomar uno que empezó antes de esta regla
        raise ValueError(no)
    if t.origen not in DE_FONDO:
        if informe:
            _donde_va(informe, tema)  # si ahí no se puede, que se sepa ahora y no al final
        paso = Paso(f"Estudiar {tema}", tipo="accion", herramienta="estudiar",
                    argumentos={"tema": tema, "minutos": minutos} | ({"informe": informe} if informe else {}) | ({"seguir": True} if seguir else {}))
        return _empezo(_encolar(f"Estudiar {tema}", "estudio", Plan(f"Estudiar {tema}", [paso], fijo=True)),
                       f"Voy a {'seguir con lo de' if seguir else 'estudiar'} {tema} durante {_rato(minutos)}{', te dejo el informe' if informe else ''} y te cuento.")
    e = servicios.investigador.estudiar(tema, minutos, t, t.datos.get("estudio"), seguir)  # si ya venía estudiándolo, sigue desde ahí
    sabidas = [p for p in e["partes"] if p["respuesta"]]
    if not sabidas:
        raise RuntimeError("no encontré nada confiable sobre eso")
    ideas = "\n".join(f"- {i}" for i in e.get("ideas") or [])
    aparte = f" Terminé antes de tiempo: {e['corte']}." if e.get("corte") else ""
    aparte += _dejar_informe(e, informe, tema, t) if informe else ""
    return Resultado(f"Estudié «{tema}»: {len(sabidas)} de {len(e['temario'])} preguntas contestadas.{aparte}\n{e['resumen']}\n{ideas}",
                     ajeno="internet", publico=True, dicho=f"Terminé de estudiar {tema}. {e['resumen']}{aparte}")


@herramienta("Revisando mis misiones", "Muestra las misiones en marcha, en cola, en pausa y las últimas terminadas, y las rutinas del usuario.",
             "agenda", lee=True)
def ver_misiones():
    filas = [f"X{f['id']}: {f['pedido'][:120]} ({f['estado']}{': ' + f['motivo'][:120] if f['motivo'] else ''})"
             for f in servicios.trabajos.historial(15, *DE_FONDO)]
    suyas = [f"{r['nombre']}{'' if r['activa'] else ' (desactivada)'}{', ' + rutinas.por_que(r) if r['cuando'] else ''}"
             for r in servicios.rutinas.lista()]
    return f"Misiones: {'; '.join(filas) or 'ninguna'}\nRutinas: {'; '.join(suyas) or 'ninguna'}"


@herramienta(lambda codigo, accion: f"{({'pausar': 'Pausando', 'seguir': 'Siguiendo con', 'cancelar': 'Cancelando'}).get(accion, 'Cambiando')} la misión {codigo}",
             "Pausa, sigue o cancela una misión. Mira antes su código con ver_misiones.", "agenda",
             codigo=texto("El código, por ejemplo X12", largo=20), accion=texto("Qué hacer", ["pausar", "seguir", "cancelar"]))
def controlar_mision(codigo, accion):
    id = int(re.sub(r"\D", "", codigo) or 0)
    que = servicios.trabajos.uno(id)["pedido"][:120]
    if not getattr(servicios.trabajos, accion)(id):
        raise ValueError(f"X{id} ya no se puede {accion}")
    return Resultado(f"X{id}, {que}: {accion}", True)


# ---------- Rutinas ----------

def _paso_directo(orden):
    """Lo que ya es una orden simple queda como acción fija, y así la rutina no depende del modelo."""
    try:
        directa = decision.rapida(re.sub(r"^(\w+[aeiáéí])r\b", r"\1", orden.strip()), buscar_app)  # «abrir Spotify» es «abrí Spotify»
        directa = directa or conocidos.sola(orden, programas)
    except OSError:
        directa = None
    return {"tipo": "accion", "herramienta": directa[0], "argumentos": directa[1]} if directa and directa[0] in rutinas.ACCIONES else orden


@herramienta("Creando la rutina «{nombre}»",
             "Crea una rutina: un comando propio del usuario que hace varios pasos cuando él dice una frase.", "programar",
             nombre=texto("Nombre corto", largo=80), frases=lista("Las frases con las que se lanza, sin la palabra ORION", 8),
             pasos=lista("Los pasos en orden. Cada uno, una orden completa y corta, como «abrir Spotify» o «poner el volumen al 30»", 30),
             vista=lambda nombre, frases, pasos: [f"Se lanza con: {'; '.join(frases)}", *(f"{n}. {p}" for n, p in enumerate(pasos, 1))])
def crear_rutina(nombre, frases, pasos):
    id = servicios.rutinas.guardar({"nombre": nombre, "frases": frases, "pasos": [_paso_directo(p) for p in pasos]})
    return Resultado(f"Rutina «{nombre}» creada, con {len(pasos)} pasos. Se lanza diciendo «{frases[0]}». Se puede cambiar en la "
                     "ventana, en Rutinas", True, {"con": "rutina", "id": id})


@herramienta("Lanzando la rutina {nombre}", "Lanza una rutina que el usuario ya tiene.", "abrir",
             nombre=texto("El nombre de la rutina o una de sus frases", largo=200))
def ejecutar_rutina(nombre):
    if trabajo().datos.get("rutina"):
        raise ValueError("una rutina no puede lanzar otra")
    r, dichos = servicios.rutinas.por_nombre(nombre)
    servicios.rutinas.lanzar(r["id"], ajeno=trabajo().ajeno, dichos=dichos)
    return Resultado(f"La rutina «{r['nombre']}» está en marcha", True, dicho=f"En marcha: {r['nombre']}.")
