"""Tareas, notas, recordatorios, pedidos programados y memoria."""

import json
import re
from datetime import datetime

from fechas import MESES, REPETIR, dice_cuando, en_dia, en_palabras, interpretar
from herramientas.base import MalPedido, Resultado, herramienta, lista, lo_dijo_el_usuario, servicios, si_no, texto, trabajo
from memoria import LETRAS, TIPOS, normal, raices
from seguridad.registro import en_palabras as como_volvio
from seguridad.registro import reversion

_CUANDO = texto("Cuándo, con palabras, sin sacar la cuenta: «en 20 minutos», «mañana a las 9», «una hora antes del jueves a las 15». "
                "O bien AAAA-MM-DDTHH:MM")
_REPETIR = texto("Cada cuánto se repite. Si no lo pidió, «no»", REPETIR, opcional=True)


@reversion("agenda")
def _volver_agenda(id, estado):
    servicios.memoria.poner_estado(id, estado)
    return "Agenda como estaba"


@reversion("tareas")
def _sacar_tareas(ids):
    for id in ids:
        servicios.memoria.poner_estado(id, "cancelada")
    return "Saqué esas tareas"


@reversion("olvidar")
def _quitar_recuerdo(id):
    servicios.memoria.olvidar(id)
    return "Ya no lo recuerdo"


@reversion("recuerdo")
def _reponer_recuerdo(fila):
    servicios.memoria.reponer_recuerdo(fila)
    return "Recuerdo como estaba"


_PIDE_AVISO = re.compile(r"\b(?:recorda|recuerda|acorda|avisa|no me olvide)")
_DE_PEDIRLO = raices("haceme acordar recordame recuerda avisame recordatorio olvide olvidar")
_LAPSO_ANTES = re.compile(r"\b(?:un|una|media|dos|tres|cuatro|cinco|diez|quince|veinte|treinta|\d+)(?: y media)? (?:horas?|hs|minutos?|min|dias?)(?: y media)? antes\b")


def _se_sabe_cuando():
    """Si el momento sale de algún lado: de lo que dijo el usuario, de lo que se sabe de eso o de algo que se acaba de mirar. Si no, es un invento."""
    t, m = trabajo(), servicios.memoria
    if t.origen != "charla" or t.paso_fijo or t.ajeno:
        return True
    de_que = raices(t.pedido) - _DE_PEDIRLO
    guardado = [x["texto"] for x in (*m.recuerdos(), *m.agenda("tarea")) if de_que & raices(x["texto"])]
    visto = [h.texto for h in t.acciones if h.ok and not h.cambia and not h.texto.startswith("No ")]  # «No encontré nada» no dice cuándo
    return any(map(dice_cuando, [t.pedido, *m.dicho_por_el_usuario(3), *guardado, *visto]))


def _momento(cuando, repetir="no", temprano=None):
    t = trabajo()
    if not _se_sabe_cuando():
        raise MalPedido("el usuario no dijo cuándo: pregúntale qué día y a qué hora, y no lo elijas tú. Si es para cuando pase algo, usa avisar_cuando")
    lapso = _LAPSO_ANTES.search(normal(t.pedido))
    # Una sola vez: si pidió dos avisos, uno puede no llevarlo.
    if lapso and not t.paso_fijo and "antes" not in normal(cuando) and not any(h.interno for h in t.acciones):
        raise MalPedido(f"el usuario dijo «{lapso[0]}»: ponlo así en «cuando», sin sacar tú la cuenta, por ejemplo «{lapso[0]} del jueves a las 15»")
    try:
        momento = interpretar(cuando, repetir=repetir, temprano=temprano or servicios.habitos.temprano())
    except ValueError as e:
        raise (MalPedido if "no entendí" in str(e) else ValueError)(f"{e}. Fíjate qué día y qué hora tenía que ser, y vuelve a llamar a crear_recordatorio o programar_tarea "
                         "con esas palabras, sin sacar tú la cuenta: «una hora antes del jueves a las 15»") from None
    if repetir == "no" and not t.paso_fijo and (paso := _ya_paso(momento, [h.texto for h in t.acciones if h.ok and not h.cambia])):
        raise ValueError(f"esa fecha ya pasó, era el {paso}")
    return momento


_CON_ANO = re.compile(r"\b(\d{1,2})(?:/(\d{1,2})/| de (" + "|".join(MESES) + r") del? )(\d{4})\b")


def _ya_paso(momento, visto):
    """La factura venció el 28/11/2026: pedirlo como «el 28 de noviembre» lo pondría para el año que viene."""
    for m in _CON_ANO.finditer(normal(" ".join(visto))):
        mes = int(m[2]) if m[2] else MESES.index(m[3]) + 1
        if (int(m[1]), mes) == (momento.day, momento.month) and int(m[4]) < momento.year and str(momento.year) not in trabajo().pedido:
            return m[0]
    return ""


def _anotar(tipo, texto, contar, momento=None, repetir="no"):
    """Lo agrega a la agenda, salvo que ya esté igual: pedir dos veces lo mismo no deja dos. contar(código): qué responder."""
    m, cuando = servicios.memoria, momento.isoformat() if momento else None
    for x in m.agenda(tipo):
        if (normal(x["texto"]), x["cuando"], x["repetir"]) == (normal(texto), cuando, repetir):
            return Resultado(f"Eso ya estaba anotado, no lo repetí: {_linea(x)}", True)
    id = m.agendar(tipo, texto, cuando, repetir)
    return Resultado(contar(LETRAS[tipo] + str(id)), True, {"con": "agenda", "id": id, "estado": "cancelada"})


_FIN_DEL_DIA = (20, 0)  # lo que vence un día, sin hora, se puede hacer hasta la noche


@herramienta("Anotando «{texto}»", "Agrega una tarea a la lista de pendientes del usuario. Si lo que quiere es que le avises, usa crear_recordatorio.", "agenda",
             texto=texto("La tarea, corta"), vence=texto("Hasta cuándo hay tiempo, si lo dijo: «el viernes»", opcional=True))
def agregar_tarea(texto, vence=""):
    momento = _momento(vence, temprano=_FIN_DEL_DIA) if vence else None
    return _anotar("tarea", texto, lambda codigo: f"Tarea {codigo} agregada: {texto}" + (f", vence {en_dia(momento)}" if momento else ""), momento)


@herramienta("Armando el proyecto {nombre}",
             "Arma un proyecto del usuario, que no sea de código: varias tareas, con sus plazos y cuáles van después de otras. O le suma tareas a uno que ya está. Si solo dijo qué "
             "quiere lograr, divídelo tú en tareas concretas. Los plazos, solo los que él dio.", "agenda",
             nombre=texto("Cómo se llama, corto", largo=80),
             tareas=lista("Cada una como «qué hacer | cuándo vence | después de cuál», vacío lo que no tenga: «Pintar | 20 de enero | Comprar pintura»", 40))
def planear_proyecto(nombre, tareas):
    if any(t.split("|")[1].strip() for t in tareas if "|" in t) and not _se_sabe_cuando():
        raise MalPedido("el usuario no dio ningún plazo: deja vacío «cuándo vence» y no lo elijas tú")
    dichos, mias = set(re.findall(r"\d+", " ".join([trabajo().pedido, *servicios.memoria.dicho_por_el_usuario()]))), []
    for i, t in enumerate(tareas):
        partes = t.split("|")
        if dichos and len(partes) > 1 and not set(re.findall(r"\d+", partes[1])) <= dichos:  # le pone a cada parte un plazo que nadie dijo
            mias.append(partes[0].strip())
            tareas[i] = "|".join([partes[0], "", *partes[2:]])
    ids, ojo = servicios.planes.armar(nombre, tareas)
    ojo += [f"el usuario no dijo para cuándo es «{x}»: quedó sin fecha" for x in mias]
    return Resultado("\n".join([servicios.planes.en_palabras(nombre), *(f"Ojo: {x}" for x in ojo)]), True, {"con": "tareas", "ids": ids})


@herramienta("Guardando la nota", "Guarda una nota de texto.", "agenda",
             texto=texto("Contenido de la nota", largo=5000))
def guardar_nota(texto):
    pide = normal(trabajo().pedido)
    if re.search(r"\bblo(?:c|cks?) de notas\b|\bnotepad\b", pide) and not re.search(r"\b(?:una|la) nota\b", pide) and not trabajo().paso_fijo:
        raise MalPedido("lo quiere en el Bloc de notas, y no en tu agenda: ábrelo con abrir_programa y escríbelo ahí con escribir_texto")
    return _anotar("nota", texto, lambda codigo: f"Nota {codigo} guardada")


# «Decime el clima» no se avisa: se hace. Es lo que diría ORION en voz alta, y no el clima.
_LO_HACE_ORION = re.compile(
    r"(?:que )?(?:(?:me )?(?:deci|di|conta|cuenta|mostra|muestra|lee|resumi|resume|abri|abre|busca|pone|pon|reproduci|reproduce)me\b|"
    r"(?:decir|contar|mostrar|leer|dar)(?:me|te|le)? (?:(?:el|la|las|los) )?(?:clima|pronostico|tiempo|noticias|temperatura|dolar|agenda|pendientes)\b|"
    r"(?:(?:el|la|las) )?(?:clima|pronostico|noticias|temperatura)\b)")


def _mejor_programado(texto, cuando, repetir="no"):
    return ("programar_tarea", {"pedido": texto, "cuando": cuando, "repetir": repetir}) if _LO_HACE_ORION.match(normal(texto)) else None


@herramienta("Creando el recordatorio «{texto}»",
             "Crea un recordatorio: a esa hora, ORION dirá ese texto en voz alta. Un cumpleaños o un aniversario es «anual»: avisa el día antes y ese día. "
             "Si a esa hora hay que averiguar o hacer algo, como contar el clima, usa programar_tarea.", "agenda", en_realidad=_mejor_programado,
             texto=texto("Qué recordar"), cuando=_CUANDO, repetir=_REPETIR)
def crear_recordatorio(texto, cuando, repetir="no"):
    momento = _momento(cuando, repetir)
    if repetir == "anual":
        nacio = re.search(r"\b(?:19|20)\d\d\b", cuando)
        dicho = f"{texto} ({nacio[0]})" if nacio and int(nacio[0]) < datetime.now().year and nacio[0] not in texto else texto
        return _anotar("fecha", dicho, lambda codigo: f"Fecha {codigo}: {dicho}, todos los años. La próxima es {en_dia(momento)}: aviso el día antes y ese día", momento, repetir)
    return _anotar("recordatorio", texto, lambda codigo: f"Recordatorio {codigo}: {texto}, {en_palabras(momento)}" + _cada(repetir), momento, repetir)


@herramienta("Programando «{pedido}»",
             "Programa algo que ORION hará solo a esa hora, por ejemplo abrir un programa o contar el "
             "clima. Para solo avisar, usa crear_recordatorio.", "programar",
             pedido=texto("Lo que hay que hacer, como una orden completa"), cuando=_CUANDO, repetir=_REPETIR)
def programar_tarea(pedido, cuando, repetir="no"):
    momento = _momento(cuando, repetir)
    return _anotar("programada", pedido, lambda codigo: f"Programado {codigo}: {pedido}, {en_palabras(momento)}" + _cada(repetir), momento, repetir)


def _cada(repetir):
    return f", se repite: {repetir}" if repetir != "no" else ""


def _linea(x):
    if not x["cuando"]:
        return f"{x['codigo']}: {x['texto']}"
    if x["tipo"] in ("fecha", "tarea"):
        return f"{x['codigo']}: {x['texto']} ({'vence ' * (x['tipo'] == 'tarea')}{en_dia(x['cuando'])})"
    cada = f", {x['repetir']}" if x["repetir"] != "no" else ""
    return f"{x['codigo']}: {x['texto']} ({en_palabras(x['cuando'])}{cada})"


@herramienta("Revisando lo que tengo guardado",
             "Muestra lo guardado, con el código de cada cosa. Los pendientes son las tareas, los "
             "recordatorios, lo programado, los cumpleaños y cómo van los proyectos.", "agenda", lee=True,
             que=texto("Qué mostrar", ["pendientes", "notas", "memoria", "historial"]))
def ver_guardado(que):
    m = servicios.memoria
    if que == "memoria":
        filas = [f"M{r['id']}: {r['texto']}" + ("" if r["confirmado"] else " (suposición)")
                 for r in m.recuerdos(limite=60)]
        return "\n".join(filas) or "La memoria está vacía"
    if que == "historial":
        hechas = m.agenda("tarea", "recordatorio", "programada", estado="hecha", limite=20)
        return "\n".join(f"{_linea(x)}, terminado {en_palabras(x['terminado'])}" for x in hechas) or "Sin historial"
    if que == "notas":
        return "\n".join(_linea(x) for x in m.agenda("nota", limite=60)) or "No hay notas"
    partes = []
    for tipo, titulo in (("tarea", "Tareas"), ("recordatorio", "Recordatorios"), ("programada", "Programado"), ("fecha", "Cumpleaños y fechas")):
        filas = [x for x in m.agenda(tipo, limite=200) if not x["lista"]]
        if filas or tipo != "fecha":
            partes.append(f"{titulo}: " + ("; ".join(map(_linea, filas[:60])) if filas else "ninguna" if tipo == "tarea" else "ninguno"))
    return "\n".join(filter(None, [*partes, servicios.planes.en_palabras()]))


def _codigo(dicho):
    """El modelo a veces pasa un archivo o el nombre de una lista: ahí no hay nada que buscar en la agenda."""
    codigo = dicho.strip().strip("[]()«»\"'").upper()
    if not re.fullmatch(r"[A-Z]?\d+", codigo):
        raise MalPedido(f"«{dicho.strip()[:60]}» no es un código de la agenda, que son como T3 o R5. Esto solo quita tareas, notas, recordatorios y recuerdos: "
                        "míralos con ver_guardado. Los archivos se cambian con editar_codigo y se borran con borrar_archivos")
    return codigo


_PIDE_QUITAR = re.compile(r"\b(?:(?:quit|borr|elimin|cancel|tach|olvid|descart|limpi|vaci)\w*|sac(?:a|alo|ala|alos|alas|ar|arlo|arla|ame|ate|o|as)|termine|terminad[oa]s?|complete|completad[oa]s?|hice|hech[oa]s?)\b")
_PIDE_VOLVER = re.compile(r"\b(?:desha|volve|volver|vuelve|revert|revier|recuper|arrepent|arrepient)\w*")


def _permiso_quitar(codigo, motivo="hecha"):
    """Un recuerdo se olvida solo con un clic. De la agenda sale sin preguntar lo que el usuario pidió quitar, o lo que nombró al contar que ya lo hizo."""
    codigo, pedido = _codigo(codigo), trabajo().pedido
    if re.fullmatch(r"M\d+", codigo):
        return "olvidar"
    suyo = _PIDE_QUITAR.search(normal(pedido)) or raices(servicios.memoria.de_agenda(codigo)["texto"]) & raices(pedido)
    return "agenda" if suyo else "olvidar"


def _vista_quitar(codigo, motivo="hecha"):
    codigo, m = _codigo(codigo), servicios.memoria
    if re.fullmatch(r"M\d+", codigo):
        return ["Olvidar: " + "".join(f["texto"] for f in m.filas("SELECT texto FROM recuerdos WHERE id = ?", int(codigo[1:])))]
    fila = m.de_agenda(codigo)
    return [_linea({**fila, "codigo": codigo}), f"Queda como {motivo if fila['tipo'] == 'tarea' else 'cancelada'}"]


@herramienta("Actualizando tu agenda",
             "Da por terminada una tarea, o cancela un recordatorio, algo programado, una nota o un "
             "recuerdo. Si no tienes el código, míralo antes con ver_guardado. Nunca quites lo que no te pidieron.", _permiso_quitar, vista=_vista_quitar,
             codigo=texto("El código, por ejemplo T3, R5 o M2"),
             motivo=texto("Si se terminó o se cancela", ["hecha", "cancelada"], opcional=True))
def quitar_guardado(codigo, motivo="hecha"):
    codigo = _codigo(codigo)
    if re.fullmatch(r"M\d+", codigo):
        fila = servicios.memoria.olvidar(int(codigo[1:]))
        return Resultado(f"Olvidado: {fila['texto']}", True, {"con": "recuerdo", "fila": fila})
    fila = servicios.memoria.de_agenda(codigo)
    if fila["estado"] != "pendiente":
        raise ValueError(f"{codigo} ya estaba {fila['estado']}")
    if fila["tipo"] != "tarea":
        motivo = "cancelada"
    servicios.memoria.poner_estado(fila["id"], motivo)
    faltaba, libres = servicios.planes.espera(fila), servicios.planes.libera(fila)
    return Resultado(f"{fila['texto']}: {motivo}" + (f". Dependía de algo que sigue sin hacerse: {', '.join(faltaba)}" if faltaba and motivo == "hecha" else "")
                     + (f". Ahora se puede hacer: {', '.join(libres)}" if libres else ""), True, {"con": "agenda", "id": fila["id"], "estado": "pendiente"})


# ---------- Memoria ----------

# «De ahora en más decime Capi» pide guardarlo, aunque la frase guardada use otras palabras.
_PARA_SIEMPRE = re.compile(r"\b(de ahora en (mas|adelante)|a partir de (ahora|hoy)|siempre|nunca|quiero que me (digas|llames))\b")


_QUIEN_ES = raices("hermana hermano madre padre mamá papá novia novio esposa esposo pareja hija hijo tía tío prima primo sobrina sobrino abuela abuelo amiga amigo jefa jefe vecina vecino compañera "
                   "compañero profesora profesor")


def _lo_dijo(dato):
    return lo_dijo_el_usuario(dato, 0.3 if _PARA_SIEMPRE.search(normal(trabajo().pedido)) else 0.6)


def _confirmado(dato):
    """Un hecho confirmado es el que dijo el usuario en esta charla. Lo demás es una suposición."""
    return not trabajo().ajeno and _lo_dijo(dato)


@herramienta("Guardando en mi memoria",
             "Guarda para siempre un dato del usuario: preferencias, personas, proyectos, programas o "
             "una corrección a cómo haces las cosas. Nunca contraseñas ni claves.", "memoria",
             dato=texto("El dato en una frase completa, con lo que dijo y nada más, por ejemplo «El usuario entrena los martes»"),
             tipo=texto("De qué se trata", [t for t in TIPOS if t != "leccion"]))
def recordar_dato(dato, tipo):
    supuesto = (_QUIEN_ES & raices(dato)) - raices(" ".join([trabajo().pedido, *servicios.memoria.dicho_por_el_usuario()]))
    if supuesto and not trabajo().ajeno:
        raise MalPedido("el usuario no dijo qué es esa persona suya: guarda solo lo que dijo, sin suponer que es su hermana, su pareja o su amigo")
    dichos = " ".join([trabajo().pedido, *servicios.memoria.dicho_por_el_usuario(), *(h.texto for h in trabajo().acciones)])
    inventados = [n for n in re.findall(r"\d{3,}", dato) if n not in re.sub(r"(?<=\d)[.\s](?=\d{3})", "", dichos)]
    if inventados and not re.search(r"(?:cien|mil|[ei]nt[ae]|ecientos)", normal(dichos)):
        raise MalPedido(f"el {inventados[0]} no lo dijo el usuario ni salió de ninguna parte: no lo inventes. Si preguntaba un dato y no lo tienes, dile que no lo sabes")
    from cerebro import decision
    seguro = _confirmado(dato)
    origen = trabajo().ajeno or ("el usuario" if seguro else "deducido por ORION")
    p = servicios.proyectos.de(trabajo()) if tipo == "proyecto" else None  # lo de un proyecto queda en su propia memoria
    id = servicios.memoria.recordar(dato, tipo, seguro, origen, p["id"] if p else None)
    return Resultado(f"Guardado como M{id}" + (f" en el proyecto {p['nombre']}" if p else "") + (
        "" if seguro else ", marcado como suposición"), True, {"con": "olvidar", "id": id}, dicho=f"Listo, {suyo}." if (suyo := decision.apodo(trabajo().pedido)) else "")


@herramienta("Haciendo memoria",
             "Busca en la memoria y en charlas de otros días.", "agenda", lee=True,
             texto=texto("Palabras clave de lo que quieres encontrar"))
def buscar_recuerdos(texto):
    m, p = servicios.memoria, servicios.proyectos.nombrado(f"{trabajo().pedido} {texto}") or servicios.proyectos.de(trabajo())
    recuerdos = [f"M{r['id']}{', del proyecto ' + p['nombre'] if p and r['proyecto'] == p['id'] else ''}: {r['texto']}" + ("" if r["confirmado"] else " (suposición)")
                 for r in m.recuerdos(texto, 10, p["id"] if p else 0)]
    charlas = [f"{en_palabras(x['momento'])}, {'el usuario' if x['rol'] == 'usuario' else 'ORION'}: "
               f"{x['texto'][:300]}" for x in m.buscar_charlas(texto)]
    if not recuerdos and not charlas:
        pide = normal(trabajo().pedido)
        return "No encontré nada sobre eso" + (". Si lo que quiere es que se lo recuerdes más adelante, pregúntale para cuándo"
                                               if _PIDE_AVISO.search(pide) and not dice_cuando(pide) else "")
    return "Recuerdos:\n" + ("\n".join(recuerdos) or "ninguno") + "\nCharlas:\n" + ("\n".join(charlas) or "ninguna")


def _numero(codigo):
    numero = re.sub(r"\D", "", codigo)
    if not numero:
        raise ValueError("falta el código del recuerdo")
    return int(numero)


def _vista_corregir(codigo, dato):
    antes = servicios.memoria.filas("SELECT texto FROM recuerdos WHERE id = ?", _numero(codigo))
    return [*(f"Decía: {f['texto']}" for f in antes), f"Va a decir: {dato}"]


@herramienta("Corrigiendo mi memoria", "Cambia un recuerdo que está mal o desactualizado.",
             lambda codigo, dato: "memoria" if _lo_dijo(dato) else "olvidar", vista=_vista_corregir,  # pisar un recuerdo con algo que no dijo el usuario es olvidarlo
             codigo=texto("El código del recuerdo, por ejemplo M4"), dato=texto("El dato correcto y completo"))
def corregir_recuerdo(codigo, dato):
    numero = _numero(codigo)
    antes = servicios.memoria.corregir(numero, dato, confirmado=_confirmado(dato))
    return Resultado(f"M{numero} ahora dice: {dato}", True, {"con": "recuerdo", "fila": antes})


# ---------- Deshacer ----------

def _ultimo_trabajo():
    """El último pedido que dejó algo para deshacer."""
    id = servicios.registro.ultima_deshacible()
    return servicios.registro.una(id)["trabajo"] if id else None


def _permiso_deshacer(todo=False):
    """Deshacer un «me acuerdo» también es olvidar: si no lo pidió el usuario, se le pregunta. Un encargo entero se muestra siempre antes."""
    if todo:
        return "borrar"
    filas = servicios.memoria.filas("SELECT deshacer FROM acciones WHERE id = ?", servicios.registro.ultima_deshacible())
    olvida = bool(filas) and json.loads(filas[0]["deshacer"]).get("con") in ("olvidar", "recuerdo", "agenda", "tareas")
    return "olvidar" if olvida and not _PIDE_VOLVER.search(normal(trabajo().pedido)) else "agenda"


def _vista_deshacer(todo=False):
    if todo:
        cosas = [a["detalle"] for a in servicios.registro.deshacibles(_ultimo_trabajo())]
        return [f"Deshacer: {x}" for x in cosas[:12]] + ([f"y {len(cosas) - 12} más"] if len(cosas) > 12 else [])
    id = servicios.registro.ultima_deshacible()
    return [f"Deshacer: {servicios.registro.una(id)['resultado']}"] if id else []


@herramienta("Deshaciendo lo último", "Deshace la última acción de ORION que se pueda revertir, o todo lo del último encargo.", _permiso_deshacer, vista=_vista_deshacer,
             todo=si_no("Sí: todo lo que hizo ORION en ese encargo, y no solo lo último", opcional=True))
def deshacer_ultimo(todo=False):
    id = servicios.registro.ultima_deshacible()
    if id is None:
        raise ValueError("no hay nada para deshacer")
    if todo:
        bien, mal = servicios.registro.deshacer_trabajo(_ultimo_trabajo())
        if not bien:
            raise ValueError(como_volvio(bien, mal))
        return Resultado(como_volvio(bien, mal), None if mal else True, dicho=f"{como_volvio(bien, mal)}.")
    accion = servicios.registro.una(id)["detalle"]
    return Resultado(f"Deshecho «{accion}»: {servicios.registro.deshacer(id)}", True)
