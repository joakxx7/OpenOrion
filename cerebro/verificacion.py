"""Verificación: que ORION diga solo lo que pasó de verdad."""

import re

import idiomas
from cerebro import decision
from herramientas import TITULOS
from herramientas.base import en_infinitivo, para_el_usuario
from memoria import normal, parecido, raices

_CORTE = re.compile(r"(?<=[.!?…:])\s+|\n+")
_ENFASIS = re.compile(r"(?<!\w)[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}(?!\w)")
_MARCA = re.compile(r"\s*([#>]+|[-*•]|\d+[.)])\s+")          # lo que abre un título, una cita o el punto de una lista
_ABRE = re.compile(r"(?:^|\n+)[ \t]*```[ \t]*([^\n`]*)\n")      # donde empieza un bloque de código
_CIERRA = re.compile(r"(?:^|(?<=\n))[ \t]*```[ \t]*(?:\n|$)")
_POR_ABRIR = re.compile(r"[ \t]*`{1,3}(?:(?<=```)[^\n`]*)?$")   # quizá sea eso: falta que llegue el resto del renglón
_UN_NUMERO = re.compile(r"(?:^|\n)\s*\d+[.)]$")                # «1.» no termina ninguna oración

# Frases que dan algo por hecho. Van con tilde a propósito: «cerré» es una acción; «cerrá», no.
_CAMBIE = re.compile(
    r"\b(cerré|puse|subí|bajé|ajusté|anoté|agregué|añadí|guardé|creé|moví|copié|borré|eliminé|renombré|ordené|"
    r"organicé|envié|mandé|instalé|programé|activé|desactivé|cambié|marqué|pausé|silencié|apagué|encendí|prendí|"
    r"escribí|minimicé|maximicé|cancelé|deshice|configuré|corregí|arreglé|reemplacé|modifiqué|actualicé|quité|saqué|solucioné|reparé|"
    r"descargué|ejecuté|corrí|compilé|armé|generé|convertí|dibujé|preparé|desinstalé|liberé|planifiqué|registré|sumé|te aviso|te avisaré|te voy a avisar|te recordaré|"
    r"acabo de (?!(?:contar|decir|explicar|mencionar|responder|contestar|ver|leer|mirar|buscar|revisar|consultar)(?:te|lo|la)*\b)\w+[aei]r(?:lo|la|los|las|te|le)*|te lo recuerdo|te voy a recordar|voy a avisarte|voy a recordarte)\b", re.IGNORECASE)
_HICE = re.compile(rf"^¡?(listo|hecho|ya está|ya quedó)\b|\b(abrí|abriendo|completé)\b|{_CAMBIE.pattern}", re.IGNORECASE)
# «Vos cerraste Spotify»: si se lo pidieron a ORION, o lo hizo él, o no pasó.
_VERBOS = ("cerr abr pus sub baj ajust anot agreg guard cre mov copi borr elimin renombr orden organiz envi mand instal desinstal program activ desactiv cambi marc paus silenci "
           "apag encend prend escrib minimiz maximiz cancel configur quit sac descarg ejecut").split()
_HICISTE = re.compile(rf"\b(?:(?:vos|t[uú])\s+)?(?P<medio>(?:(?:ya|lo|la|los|las|le|me|te)\s+)*)(?P<verbo>(?:{'|'.join(_VERBOS)})(?:aste|iste))\b", re.IGNORECASE)
_SE_HIZO = re.compile(r"\bse (?:me |te |le )?(?:cerró|abrió|puso|guardó|creó|movió|copió|borró|eliminó|instaló|desinstaló|activó|desactivó|cambió|apagó|encendió|minimizó|maximizó|"
                      r"canceló|descargó|anotó|agregó)\b", re.IGNORECASE)
_PARTICIPIO = (r"(añadid|conectad|abiert|cerrad|puest|anotad|agregad|guardad|cread|movid|copiad|borrad|eliminad|ordenad|organizad|"
               r"enviad|instalad|programad|activad|desactivad|cambiad|completad|marcad|pausad|silenciad|apagad|"
               r"encendid|escrit|minimizad|maximizad|cancelad|ajustad|configurad|agendad)[oa]s?\b")
_HAYAS_HECHO = re.compile(rf"\b(?:hayas|has|habías|se\s+han?|ha\s+sido|han\s+sido)\s+(?:(?:ya|lo|la|los|las|le|me|te)\s+)*{_PARTICIPIO}", re.IGNORECASE)
_CAPAZ = re.compile(r"\b(?:capaz|quiz[aá]s?|tal vez|a lo mejor|parece|cre[oé]|seguramente|si)\b", re.IGNORECASE)
_AL_ESCRIBIRLO = {"g": "gu", "c": "qu", "z": "c"}  # apagaste → apagué, sacaste → saqué, organizaste → organicé
# «Subo el volumen» es una promesa vacía si no usó ninguna herramienta. Las palabras que también son otra cosa
# («bajo presión», «creo que sí») cuentan solo si les sigue aquello que cambiaría.
_PROMETO = re.compile(
    r"(?:^|[,;:]\s|\b(?:y|así que|entonces|pero)\s)\W*(?:(?:(?:ya|ahora)(?: mismo)?|ahí|enseguida)\s)?(?:(?:te|se|me|lo|la|los|las|le)\s){0,2}(?:"
    r"(?:abro|cierro|pongo|subo|ajusto|anoto|agrego|añado|guardo|muevo|copio|borro|elimino|renombro|ordeno|organizo|"
    r"envío|mando|instalo|desactivo|pauso|apago|enciendo|prendo|escribo|minimizo|maximizo|cancelo|deshago|configuro|"
    r"busco|reviso|consulto|fijo)\b|"
    r"(?:bajo|activo|cambio|creo|marco|programo|silencio)\s(?:el|la|los|las|un|una|tu|tus|ese|esa|eso)\b|"
    r"(?:(?<=\blo\s)|(?<=\bla\s)|(?<=\blos\s)|(?<=\blas\s))(?:bajo|activo|cambio|creo|marco|programo|silencio|hago|armo|genero|preparo|completo|"
    r"reemplazo|modifico|actualizo|quito|saco|descargo|ejecuto|corro|arreglo|corrijo|reinicio)\b|"
    r"(?!(?:est|habl|explic|cont|d|ayud|respond|contest|resum|necesit|esper|intent|trat|segu|extrañ|qued|s|v)?[aei]?ré\b)(?:\w+[aei]|ha|pond)ré\b|"
    r"(?:voy a dar|doy)(?:le)?\s(?:un\s)?(?:doble\s)?clic\b|"
    r"voy a (?!(?:contar|decir|explicar|dar|ser|estar|hablar|ayudar|resumir|responder|contestar|extrañar|necesitar|tener|poder|"
    r"avisar|recordar)(?:te|me|se|le|lo|la|los|las){0,2}\b)\w+[aei]r(?:te|me|se|le|lo|la|los|las){0,2}\b)", re.IGNORECASE)
_QUIZAS = re.compile(
    rf"\b(quedó|quedaron|está|están|dejé) (\w+ )?{_PARTICIPIO}|"
    rf"^¡?(?!.*\b(fue|fueron|es|son|era|eran|sido)\b)(\w+ ){{0,2}}{_PARTICIPIO}", re.IGNORECASE)
# «No lo encontré» también es mentira si no buscó.
_INTENTE = re.compile(r"\b(no (lo |la |los |las |me |te )?(encontré|pude|pudo|encuentro)|busqué|revisé|consulté|intenté)\b",
                      re.IGNORECASE)
_HALLE = re.compile(r"\b(encontré|hallé|conseguí|descubrí|logré)\b", re.IGNORECASE)  # y no salió nada de lo que intentó
# Ya hizo algo y anuncia otra cosa: «ahora lo maximizo», «voy a buscarlo».
_ANUNCIO = re.compile(r"\b(ahora|enseguida|a continuación|ya mismo|voy a|procedo a|d[eé]jame)\b", re.IGNORECASE)
# «Moveré las imágenes», después de crear la carpeta: le falta. «Abriré Spotify todos los días a las 8» es una rutina que ya quedó.
_FUTURO = re.compile(r"^\W*(?:(?:ahora|entonces|primero|después|luego|y)\b,?\s+)?(?:(?:te|se|me|lo|la|los|las|le)\s){0,2}(?:mover|copiar|pasar|abrir|cerrar|crear|guardar|borrar|eliminar|renombrar|"
                     r"ordenar|organizar|instalar|descargar|escribir|agregar|cambiar|quitar|sacar|pondr|har)é\b", re.IGNORECASE)
_MAS_ADELANTE = re.compile(r"\b(?:a las? \d|todos los|todas las|cada|mañana|cuando|dentro de|en \d+ (?:min|hora|segundo)|apenas|si)\b", re.IGNORECASE)
# «Tengo que usar el mouse», y se queda ahí: si se lo pidieron, que lo use.
_ME_FALTA = re.compile(r"\b(?:tengo que|debo|necesito|hay que|habr[ií]a que|voy a tener que)\s+(?:primero\s+)?(?:usar|hacer(?:le)? clic|apretar|pulsar|tocar|mirar|buscar|leer|abrir|probar con|"
                       r"mover|escribir|llamar a)\b", re.IGNORECASE)
# Pregunta u ofrece, y no afirma nada. En cambio, un «no» vale solo para su parte de la oración: «no existe, así que lo creo».
_OFRECE = re.compile(r"\?|\b(si quer[ée]s|si quieres|pued[eo]s?|pod[ée]s|podría)\b", re.IGNORECASE)
# «Voy a abrir X para ver si puedo encontrarlo» promete abrirlo: ese «puedo» no ofrece nada.
_VOY = re.compile(r"^\W*(?:(?:ahora|primero|entonces|bien|bueno)\b,?\s+)?voy a (?!(?:contar|decir|explicar|ser|estar|hablar|ayudar|resumir|responder|contestar|necesitar|tener|poder)(?:te|me|se|le|lo|la|los|las){0,2}\b)"
                  r"\w+[aei]r(?:te|me|se|le|lo|la|los|las){0,2}\b[^?]*$", re.IGNORECASE)
_TENGO_QUE_VER = re.compile(r"\b(?:tengo|tendria|necesito|hay|falta) (?:que )?(?:leer|abrir|mirar|revisar|ver)(?:lo|la|los|las)\b[^?]*$")
_NIEGA = re.compile(r"\b(no|todavía|tampoco|falta)\b", re.IGNORECASE)
_SEGUN_CONTESTE = re.compile(r"\b(dime|dec[ií]me|cuando (me digas|quieras|me lo pidas)|p[aá]s[aá]me|m[aá]nd[aá]me|eleg[ií]|elige)\b", re.IGNORECASE)  # «dime cuál y la instalo»
_PARTES = re.compile(r"[,;:]\s|\b(?:pero|aunque|así que|entonces)\b", re.IGNORECASE)
_MULETILLA = re.compile(
    r"^\W*(y |o |si )?(queres|quieres|te gustaria|necesitas|te puedo|te ayudo|puedo)\b.*\?|algo mas|otra cosa|"
    r"(ayudarte|ayudar|servirte) (con|en) (algo|que)|en que (te |puedo |mas )|estoy (aca|aqui) para|avis[ae]me si|"
    r"decime si|dime si|no dudes en")
_DE_CHARLA = re.compile(r"\bcomo (te|le) (va|fue|sentis|sientes)\b|\bcomo (estas|andas|venis)\b|\bque tal\b|"
                       r"\bque (?:tenes|tienes|hay|hacemos|vamos a hacer)(?: \w+){0,2} (?:hoy|ahora)\b|\ben que (?:andas|estas)\b")  # no pregunta ningún dato
# «No sé» sin haberlo averiguado. «No puedo ayudarte con eso» no cuenta: puede ser que no corresponda.
_ME_RINDO = re.compile(
    r"\bno (lo )?(conozco|tengo claro|estoy segur[oa]|sabria)\b|\bdesconozco\b|"
    r"\bno (lo se\b|se(?= (bien|exactamente|con certeza|cual|como|quien|que|si|donde|cuando|cuanto|por que|nada|mucho|la respuesta|(?:de|a|para) que (?:se|es|va|sirve))\b|"
    r"\s*([.,;:!?]|$)))|"
    r"\bno (tengo|cuento con|dispongo de) (\w+ ){0,3}(informacion|datos|detalles|conocimientos?|registros?|acceso a internet)\b|"
    r"\b(mi conocimiento|mis conocimientos|mis datos|mi informacion) (\w+ ){0,3}(llega|llegan|hasta|limitad\w+)\b|"
    r"\bno (tengo|cuento con|hay) (una |ninguna )?(herramienta|forma|manera|funcion) (\w+ ){0,2}(para|de)\b|"
    r"\bla opcion correspondiente\b|\bver que opciones\b|\bbusc(o|ar|are) (como|la forma|la manera)\b")  # eso no le sirve a nadie


_DE_RELLENO = raices("según veo ahora todavía así entonces parece")
_RISA = re.compile(r"^\W*j+[aei]+h?(?:[\s,]*j+[aei]+h?)+j?\b[\s,.!¡…]*", re.IGNORECASE)  # leída en voz alta suena muy mal
# Con estas empieza el modelo local cuando no sabe cómo empezar. No dicen nada, y si se acostumbra las pone en todas las respuestas.
_ARRANQUE = re.compile(r"^\W*(?:(?:te|lo|ya|s[ií],?)\s+)?(?:entiendo|entend[ií]|entendido|comprendo|claro(?:\s+que\s+s[ií])?|por\s+supuesto|desde\s+luego|"
                       r"(?:qu[eé]\s+)?(?:muy\s+)?(?:buena|excelente|gran|interesante)\s+pregunta)\s*(?:[,.!…]+\s*|$)(?:pero,?\s+)?", re.IGNORECASE)
_PERO = re.compile(r"^\W*pero,?\s+", re.IGNORECASE)
# «Vos querés imágenes de ballenas, pero no encontré»: lo primero ya lo sabe, lo acaba de pedir.
_ECO = re.compile(r"^\W*(?:vos|t[uú])\s+(?:me\s+)?(?:quer[eé]s|quieres|ped[ií]s|pides|pediste|necesit[aá]s|necesitas|busc[aá]s|buscas|quer[ií]as)\b[^.?!…]*?"
                  r"(?:,?\s+(?:pero|as[ií] que)\s+|,\s+entonces\s+)(?=\w)", re.IGNORECASE)
# «No puedo» sin haber probado nada. Casi siempre es falso: el modelo no conoce todo lo que ORION sabe hacer.
_SE_NIEGA = re.compile(
    r"\bno (?:(?:te|lo|la|los|las|me) )?(?:puedo|podria|podre)\b(?! quejar)|\bno (?:me )?(?:es|sera|resulta) posible\b|\bno soy capaz\b|"
    r"\bno (?:tengo|cuento con|dispongo de) (?:(?:la|una|ninguna|esa) )?(?:capacidad|posibilidad|habilidad)\b|\bno (?:estoy|fui) (?:disenad|programad|hech)\w*|"
    r"\bno tengo (?:un |una )?(?:nombre de modelo|peso|ubicacion|version)\b")


# Piensa en voz alta entre una herramienta y otra, o habla del usuario como si fuera otro.
_PIENSA = re.compile(r"^\W*(?:primero |ahora |entonces )?(?:necesito|tengo que|debo|deber[ií]a) (?:calcular|usar|llamar|averiguar|convertir|pasar|poner|determinar)\b(?!.*\?)|"
                     r"^\W*(?:el usuario|la herramienta|la función (?:me |se )?(?:devolvió|devuelve un error|falló|respondió|necesita (?:un|el|los) (?:argumento|parámetro)))\b", re.IGNORECASE)
_SIGUE_PENSANDO = re.compile(r"^\W*(?:hoy es|entonces|as[ií] que|por lo tanto|perfecto\W*$|bien\W*$|ok\W*$)", re.IGNORECASE)
_DEL_USUARIO = re.compile(r"\b(?:(?P<uno>el|la)|(?P<varios>los|las)) (?P<que>\w+) del usuario\b", re.IGNORECASE)
_SU_NOMBRE = re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")  # «crear_herramienta» es un nombre para el modelo: al usuario no le dice nada


def frases(texto):
    """Sus oraciones, para comparar."""
    return [f for x in _CORTE.split(texto.strip()) if (f := normal(x).strip(" .,;:!¡¿?…"))]


def _afirma(oracion, *patrones):
    """Si alguno aparece en una parte de la oración que no está negada."""
    hay_pregunta = "¿" in oracion
    if _OFRECE.search(oracion) and not _VOY.search(oracion):
        antes, hay, _ = oracion.partition("¿")
        if not hay or not antes.strip() or _OFRECE.search(antes):
            return False
        # «Ya abrí la puerta, ¿querés algo más?»: lo dicho antes de la pregunta sigue dicho. «Lo borro, ¿dale?», en cambio, espera la respuesta.
        oracion, patrones = antes, [p for p in patrones if p in _YA_PASO]
    cortes = [0, *(m.end() for m in _PARTES.finditer(oracion)), len(oracion)]
    return any(not _NIEGA.search(oracion[max(c for c in cortes if c < m.end()):m.end()]) and not _SEGUN_CONTESTE.search(oracion[:m.start() + 1])
               for p in patrones for m in p.finditer(oracion) if not (p in _YA_PASO and hay_pregunta and m[0].lower().startswith(("te ", "voy "))))


def _alguna(texto, *patrones):
    return any(_afirma(f, *patrones) for f in _CORTE.split(texto.strip()))


def da_por_hecho(texto, dudosas=True):
    """Si el texto da alguna acción por hecha, o la promete. dudosas: contar también las que podrían ser otra cosa."""
    return _alguna(texto, _HICE, _PROMETO, *[_QUIZAS] * dudosas)


def se_rinde(texto):
    """Si dice que no sabe, o que no sabe cómo se hace, o que primero tendría que mirarlo."""
    t = normal(texto)
    return bool(_ME_RINDO.search(t) or _TENGO_QUE_VER.search(t))


def se_niega(texto):
    """Si dice que eso no lo puede hacer."""
    return bool(_SE_NIEGA.search(normal(texto)))


def respaldada(trabajo):
    """Si en este trabajo pasó algo que permita decir «listo»."""
    buenas = [h for h in trabajo.acciones if h.ok]
    if any(h.cambia for h in buenas):
        return True
    # Consultar bien algo alcanza, salvo que se haya intentado un cambio y no saliera.
    return bool(buenas) and not any(h.cambia for h in trabajo.acciones)


def en_primera(texto):
    """«Vos cerraste Spotify» → «cerré Spotify»: para cuando lo hizo ORION."""
    def yo(m):
        verbo = m["verbo"].lower()
        raiz = verbo[:-4]
        dicho = "puse" if verbo == "pusiste" else raiz + "í" if verbo.endswith("iste") else raiz[:-1] + _AL_ESCRIBIRLO.get(raiz[-1], raiz[-1]) + "é"
        dicho = m["medio"].lower() + dicho
        return dicho[:1].upper() + dicho[1:] if m[0][0].isupper() else dicho
    return texto if "?" in texto else _HICISTE.sub(yo, texto)


def _otro_lo_hizo(texto, trabajo):
    """Si le pidieron hacer algo, no hizo nada, y cuenta que lo hizo el usuario o que se hizo solo."""
    return (decision.ordena(trabajo.pedido) and not any(h.ok and h.cambia for h in trabajo.acciones)
            and any(_afirma(f, _HICISTE, _SE_HIZO, _HAYAS_HECHO) for f in _CORTE.split(texto.strip()) if not _CAPAZ.search(f)))


# Lo que deja algo hecho para después. La consola, un servicio conectado (un calendario) o algo sumado también pueden: ahí no se discute.
_PROGRAMAN = {"crear_recordatorio", "programar_tarea", "crear_mision", "avisar_cuando", "estudiar", "crear_rutina", "energia", "consola"}
_QUEDA_PROGRAMADO = re.compile(r"\b(?:dejo|dejé|queda|quedó|quedaron|está|están|tengo|tenés|tienes|fue)\s+(?:(?:todo|ya|bien)\s+)?(?:programad|agendad)[oa]s?\b|\b(?:lo|la|los|las|te|se)\s+(?:programé|agendé|programo|agendo|programó|agendó)\b|"
                               r"^\W*(?:(?:listo|dale|ok)\W+)?(?:programé|agendé|programad[oa]|agendad[oa])\b", re.IGNORECASE)
_DESPUES = re.compile(r"\b(?:mañana|a las? \d|en \d+ (?:min|hora|segundo|d[ií]a)|dentro de|esta (?:noche|tarde)|más tarde|el (?:lunes|martes|miércoles|jueves|viernes|sábado|domingo)|todos los|todas las|cada)\b", re.IGNORECASE)
_LO_HAGO = re.compile(r"\b(?:voy a (?:crear|hacer|abrir|cerrar|mandar|guardar|borrar|mover|armar|avisar|recordar|poner|apagar|bajar)\w*|(?:te |se )?(?:lo|la|los|las) (?:creo|hago|abro|cierro|mando|guardo|borro|muevo|armo|pongo|apago|bajo|preparo)|"
                      r"te (?:aviso|recuerdo)|(?:(?:te|se|lo|la|los|las) ){0,2}(?:crear|har|abrir|cerrar|mandar|guardar|borrar|mover|armar|avisar|recordar|pondr|apagar|preparar)é)\b", re.IGNORECASE)


def programo(trabajo):
    return any(h.ok and h.cambia and (h.nombre in _PROGRAMAN or h.nombre.startswith(("mcp_", "mia_", "ext_"))) for h in trabajo.acciones)


def promete_sin_respaldo(texto, trabajo):
    """«Te lo dejo programado para mañana» cuando no quedó nada programado: mañana no pasaría nada, y el usuario se confía."""
    return decision.ordena(trabajo.pedido) and not programo(trabajo) and any(
        _afirma(f, _QUEDA_PROGRAMADO) or _DESPUES.search(f) and _afirma(f, _LO_HAGO) for f in _CORTE.split(texto.strip()))


def inventa(texto, trabajo, dudosas=True):
    """Si el texto cuenta algo que en este trabajo no pasó, o anuncia algo que todavía falta."""
    if idiomas.actual() != "es":  # en otro idioma se mira lo esencial: que no cuente como hecho algo que no pasó
        cambio = any(h.ok and h.cambia for h in trabajo.acciones)
        return idiomas.da_por_hecho(texto) and not respaldada(trabajo) or idiomas.promete(texto) and not cambio
    if promete_sin_respaldo(texto, trabajo):
        return True
    if _otro_lo_hizo(texto, trabajo) or any(_PRIMERO.search(f) for f in _CORTE.split(texto.strip())):
        return True
    if decision.ordena(trabajo.pedido) and not any(h.cambia for h in trabajo.acciones) and _alguna(texto, _ME_FALTA):
        return True
    if respaldada(trabajo):
        if any(h.cambia for h in trabajo.acciones):  # «subo el volumen» puede ser lo que acaba de hacer; «ahora lo subo», no
            quedo = programo(trabajo)  # «mañana lo voy a crear», con la tarea programada, es cierto
            return any(_ANUNCIO.search(f) and _afirma(f, _PROMETO) and not (quedo and _DESPUES.search(f)) or _afirma(f, _FUTURO) and not _MAS_ADELANTE.search(f) for f in _CORTE.split(texto.strip()))
        # Solo consultó: «listo» vale, pero «te lo anoto» no, ni «cerré Discord» si le pidieron cerrarlo.
        cuenta_de_si = any(h.nombre in ("ver_orion", "ver_modelos") for h in trabajo.acciones)  # «guardo los modelos en D» describe, no promete
        return _alguna(texto, *[_PROMETO] * (not cuenta_de_si), *[_CAMBIE, _LO_ABRI] * decision.ordena(trabajo.pedido))
    nada = bool(trabajo.acciones) and not any(h.ok for h in trabajo.acciones)
    return da_por_hecho(texto, dudosas) or nada and _alguna(texto, _HALLE) or (not trabajo.acciones and bool(_INTENTE.search(texto)))


_COMO_LO_HICISTE = re.compile(r"\b\w{2,}[ai]ste\b|\bcomo (?:te|estas|vas|andas)\b")
_PARA_USARLO = re.compile(r"(?i)para (?:usar|abrir|ver)(?:l[oa]s?)?\b")
_PASO = re.compile(r"(?i)\b(busqu|puls|asign|apliqu|entr|toqu|seleccion|guard|configur|verifiqu|presion|activ|desactiv|marqu|ingres|prob|confirm|clique|cambi|pegu|copi|ejecut|cerr|agregu)é\b")
_PASOS = [(re.compile(asi, re.IGNORECASE), va) for asi, va in ((r"\bfui a\b", "andá a"), (r"\bhice clic\b", "hacé clic"), (r"\bpuse\b", "poné"), (r"\babro\b", "abrí"), (r"\bbusco\b", "buscá"), (r"\bpulso\b", "pulsá"),
                                                              (r"\basigno\b", "asigná"), (r"\baplico\b", "aplicá"), (r"\bentro (?=en\b|a\b)", "entrá "), (r"\belijo\b", "elegí"))]


def _quiere_pasos(pedido):
    return decision.pide_explicacion(pedido) or decision.hay_que_averiguar(pedido)


def _igual(antes, ahora):
    return ahora[:1].upper() + ahora[1:] if antes[:1].isupper() else ahora


_LO_ABRI = re.compile(r"\b(?:ya|te|lo|la|los|las) abrí\b", re.IGNORECASE)
_YA_PASO = (_HICE, _CAMBIE, _HICISTE, _SE_HIZO, _HAYAS_HECHO, _HALLE, _LO_ABRI)
# «Primero leo el archivo», y ahí termina: si no lo leyó, no contestó.
_PRIMERO = re.compile(r"^\W*(?:(?:mir[aá]|bien|bueno|dale|ok|a ver)\b,?\s+)?(?:primero|antes)\b,?\s+(?:voy a\s+)?(?:leo|reviso|miro|veo|busco|leer|revisar|mirar|ver|buscar)\b[^?]*$|"
                      r"^\W*(?:mir[aá]|bien|bueno|dale|ok|a ver)\b,?\s+(?:primero\s+)?voy a (?:leer|revisar|mirar|ver|buscar)\b[^?]*$", re.IGNORECASE)


def promete_hacer(texto):
    return any(_VOY.search(f) for f in _CORTE.split(texto.strip()))


def no_hallo(trabajo):
    """Si lo único que hizo fue investigar, y no encontró nada."""
    return bool(trabajo.acciones) and not any(h.ok for h in trabajo.acciones) and any(h.nombre == "investigar" for h in trabajo.acciones)


_ADMITE = re.compile(r"\bno (?:(?:lo|la|los|las|me|te|le|se) )*(?:encontr\w+|hall\w+|consegui\w*|aparec\w+|figura\w*|pude (?:encontrar|averiguar|confirmar|dar con|hallar|saber|verificar)|"
                     r"(?:hay|habia|tengo|existe\w*) (?:\w+ ){0,3}(?:informacion|fuentes?|datos|nada|registros?|documentacion|detalles)|di con|se\b|sabria|estoy segur\w+)|"
                     r"\b(?:ninguna|ningun) (?:\w+ )?(?:fuente|resultado|informacion|sitio|pagina)\b|\bsin (?:resultados|exito|suerte)\b|\bnada (?:confiable|sobre|de)\b")
_DICE_QUE_SI = re.compile(r"\b(?:segun|por) lo que (?:pude )?(?:encontr\w+|averigu\w+|vi|halle|investigue|lei)\b|(?<!no )(?<!no lo )(?<!no te )\b(?:encontre|averigue) (?:que|como|la|el|una)\b")


def admite_que_no_hallo(texto):
    """«No encontré nada de eso». Un «si no te funciona» no lo admite, y «según lo que encontré», cuando no encontró nada, es mentira."""
    t = normal(texto)
    return bool(_ADMITE.search(t)) and not _DICE_QUE_SI.search(t)


_A_LA_VISTA = 40  # hechos que se cuentan de a uno: en un trabajo de horas, los de antes se resumen


def lo_que_paso(trabajo, desde=0, a_la_vista=_A_LA_VISTA):
    """Los hechos, para que el modelo cuente eso y no otra cosa."""
    hechos, filas = trabajo.acciones[desde:], []
    if antes := hechos[:-a_la_vista]:
        filas.append(f"- Antes, {len(antes)} acciones más, {sum(h.ok for h in antes)} de ellas bien. {trabajo.datos.get('apuntes', '')[:2000]}")
    for h in hechos[-a_la_vista:]:
        como = "hecho" if h.ok and h.cambia else "consultado" if h.ok else "FALLÓ"
        if h.ok and h.comprobado is False:
            como = "sin confirmar"
        filas.append(f"- {h.accion}: {como}. {h.texto[:300]}")
    return "\n".join(filas) or "- No se hizo ninguna acción."


_YA_ESTABA = re.compile(r"\bya (?:(?:lo|la|los|las|te|se) )?(?:esta|estan|estaba|estaban|habia|hay|tenias|tenes|tienes|quedo|existe|existia)\b")


def supone(texto, trabajo):
    """Si dice que algo ya estaba así, y en este trabajo no lo miró."""
    return bool(_YA_ESTABA.search(normal(texto))) and not any(h.ok and not h.cambia for h in trabajo.acciones)


_GENERICAS = raices("archivo carpeta ventana programa")


def _nombradas(texto):
    return raices(re.sub(r"\.\w{2,4}\b", " ", texto)) - _GENERICAS


def lo_encontro(faltan, trabajo):
    """Si lo que falta hacer es con algo que recién buscó o leyó bien, y no lo intentó."""
    vistas = {x for h in trabajo.acciones if h.ok and not h.cambia for v in h.argumentos.values() for x in _nombradas(str(v))}
    return any(_nombradas(f) & vistas for f in faltan)


def reconoce_problemas(texto):
    return bool(re.search(r"\b(no|tampoco|fall\w+|error|problema)\b", normal(texto)))


def _sin_resolver(trabajo, dicho=""):
    """Lo que había que hacer, falló y no salió tampoco de otra forma. dicho: qué le contesta al usuario."""
    pregunto = pregunta(dicho)
    salieron = {h.nombre for h in trabajo.acciones if h.ok}
    ultima = max((i for i, h in enumerate(trabajo.acciones) if h.ok and h.cambia), default=-1)
    return [h for i, h in enumerate(trabajo.acciones) if h.cambia and not h.ok and h.nombre not in salieron
            and not (h.interno and (i < ultima or pregunto))]  # la había pedido mal: después encontró cuál era, o pregunta el dato que faltaba


def _por_que(fallas):
    """Por qué no salió, para contárselo al usuario: el último motivo que no sea una indicación para el modelo."""
    h = next((h for h in reversed(fallas) if not h.interno), None)
    if h:
        return para_el_usuario(h.texto).rstrip(".")
    que = en_infinitivo(re.sub(r"(?: (?:en|de|a|al|con|por|para|sobre|«»))+$", "", fallas[-1].accion))
    return f"no pude {que[:1].lower()}{que[1:]}" if " " in que else "no supe cómo hacerlo"


def _sin_hacer(trabajo):
    """Lo que pidió y nadie intentó, cuando otra parte sí se hizo. Si no se hizo nada, puede que lo preguntara o que no correspondiera."""
    if trabajo.datos.get("dictado"):  # «un Word que diga: cerrá la puerta»: eso se escribe, no se hace
        return []
    if trabajo.plan or not any(h.ok and h.cambia for h in trabajo.acciones):
        return []
    return decision.sin_atender(trabajo.pedido, trabajo.acciones)


def pregunta(texto):
    """Si le pregunta algo al usuario, y no solo se ofrece."""
    return any("?" in f and not _MULETILLA.search(normal(f)) and not _DE_CHARLA.search(normal(f)) for f in _CORTE.split(texto.strip()))


_OFRECE_LO_PEDIDO = re.compile(r"(?:^|[¿,;:.]\s*)(?:(?:queres|quieres) que\b|(?:(?:te|se) )?(?:lo|la|los|las) (?:abro|cierro|anoto|agrego|guardo|escribo|pongo|muevo|reproduzco|instalo)\b)(?!.*\bo\b)")  # «¿querés que la agregue ahora?»: ya se lo pidieron
# «Escribí Hola mundo», y pregunta qué tiene que escribir.
_PREGUNTA_LO_DICHO = re.compile(r"\bque (?:queres|quieres|te gustaria) que (?:\w+ )?(?:escriba|anote|ponga|agregue|diga|busque|guarde|haga)\b|\bque (?:queres|quieres|necesitas) hacer\b|\bque (?:escribo|anoto|pongo|agrego|busco|guardo)\b")
_UN_APODO = re.compile(r"^(?:de ahora en|a partir de|quiero que me)\b.*\b(?:decime|llamame|me digas|me llames) \w+$")
_SIN_DECIR_QUE = re.compile(r"^\S+(?: (?:algo|eso|esto|un\w*(?: \w+)?))?$")  # «escribí algo», «anotá una tarea»: ahí sí falta
_OFRECE_OTRA_COSA = re.compile(r"\b(?:queres|quieres|necesitas|precisas|te gustaria|preferis|buscamos|te sirve)\b")
_UN_DATO = re.compile(r"\b(?:cual|cuales|cuando|donde|quien|quienes|cuant[oa]s?|(?:a|en|de|con|para) que|que \w+ (?:queres|quieres|preferis)|que (?:dia|hora|nombre|archivo|carpeta|programa|version|texto|titulo|monitor|numero))\b")
_ENTRE_DOS = re.compile(r"\b(?:con|en|a|el|la|los|las|un|una) \w+(?: \w+){0,3} o (?:con|en|a|el|la|los|las|un|una) \w+")


_POR_CHARLAR = re.compile(r"\b(?:como|que tal) (?:te |les |estuvo |la |lo )*(?:sent\w+|sient\w+|fue|va|estas|anda\w*|pasaste|trat\w+)\b|\btodo bien\b")  # «¿cómo te sentiste al entrar?» no pide ningún dato
_QUE_NECESITAS = re.compile(r"\bque (?:tenes|tienes|hay|necesitas|precisas|se te ofrece|hacemos|queres hacer|quieres hacer|puedo hacer)(?: hoy| ahora)?(?: para (?:mi|hoy)| por vos| por ti)?(?: hoy)?\W*$|\ben que (?:te |puedo |andas)")


def _solo_ofrece(f):
    """Una pregunta que no pide ningún dato para hacer lo que ya le pidieron."""
    if _QUE_NECESITAS.search(f) or _POR_CHARLAR.search(f):
        return True
    return bool(_OFRECE_OTRA_COSA.search(f)) and not _UN_DATO.search(f) and not (_ENTRE_DOS.search(f) and not re.search(r"\balg(?:o|un|una)\b", f)) and not _PREGUNTA_LO_DICHO.search(f)


_DA_A_ELEGIR = re.compile(r"\b(?:queres|quieres) que\b.*\bo\b.*\?")


def atendido(faltan, respuesta):
    """Si lo que va a contestar ya se hace cargo: pregunta lo que falta, o le pidieron «recordame» en vez de «decime» y se lo dijo."""
    if any(_UN_APODO.search(normal(f)) for f in faltan):  # «Capi a la orden, ¿qué tenés para mí?», sin guardarlo
        return False
    dijo_que = any(not _SIN_DECIR_QUE.search(normal(f)) for f in faltan)
    ya_lo_dijo = lambda f: dijo_que and _PREGUNTA_LO_DICHO.search(normal(f))
    return any(not ya_lo_dijo(f) and not _solo_ofrece(normal(f)) and (pregunta(f) and not _OFRECE_LO_PEDIDO.search(normal(f)) or _DA_A_ELEGIR.search(normal(f)) or "?" in f and _ENTRE_DOS.search(normal(f))) for f in _CORTE.split(respuesta.strip())) or (all(re.match(r"recorda|recuerda|avisa", normal(f)) for f in faltan) and bool(respuesta.strip())
                                   and not reconoce_problemas(respuesta) and not da_por_hecho(respuesta))


def _no_anda(trabajo):
    """Lo primero que falla en la página que programó, si la última vez que se probó no andaba."""
    ultima = next((h for h in reversed(trabajo.acciones) if h.nombre == "probar_pagina"), None)
    if not ultima or ultima.ok or "La probé y falla" not in ultima.texto:
        return ""
    return ultima.texto.partition("\n- ")[2].split("\n")[0].strip(" .")[:200]


def sin_contar(trabajo, dicho=""):
    """Si algo que había que hacer falló o quedó sin hacer y ORION no lo dijo, la frase que falta."""
    if trabajo.datos.get("sin_usar") and "usa los cambios" not in normal(dicho):
        return "Ojo, ese cambio está en una copia: todavía no lo uso. Dime «usá los cambios» y lo pruebo."
    if (falla := _no_anda(trabajo)) and not reconoce_problemas(dicho):
        return f"Ojo, la probé y todavía falla: {falla}."
    if reconoce_problemas(dicho):
        return ""
    fallas = _sin_resolver(trabajo, dicho)
    if fallas:
        return f"Ojo, esto no salió: {_por_que(fallas)}."
    faltan = _sin_hacer(trabajo) if dicho else []
    return "" if not faltan or atendido(faltan, dicho) else f"Ojo, no llegué a hacer todo: faltó {_y([f'«{x}»' for x in faltan])}."


def _y(cosas):
    return " y ".join(filter(None, (", ".join(cosas[:-1]), cosas[-1])))


def como_termino(t):
    """(hecho, parcial, bloqueado o falló, y por qué). Sale de lo que pasó, no de lo que dijo el modelo."""
    if t.simulado:
        return "hecho", ""
    if t.plan:
        faltan = t.plan.faltan
        if not faltan:
            return "hecho", ""
        motivo, algo = f"{faltan[0].que}: {para_el_usuario(faltan[0].nota) or 'no se hizo'}", len(faltan) < len(t.plan.pasos)
    else:
        faltan, motivo = _sin_resolver(t, t.respuesta), t.datos.get("limite", "")
        if not faltan and not motivo and (falla := _no_anda(t)):
            return "parcial", f"la probé y todavía falla: {falla}"
        if not faltan and not motivo:
            if t.acciones and not any(h.ok or h.interno and pregunta(t.respuesta) for h in t.acciones):
                return "falló", _por_que(t.acciones)
            if se_rinde(t.respuesta):
                return "falló", "no supe la respuesta"
            faltan = _sin_hacer(t)
            return ("parcial", f"quedó sin hacer {_y([f'«{x}»' for x in faltan])}") if faltan else ("hecho", "")
        motivo = _por_que(faltan) if faltan else motivo
        algo = any(h.ok and h.cambia for h in t.acciones)
    if any(h.impedido for h in t.acciones):
        return "bloqueado", motivo
    return "parcial" if algo else "falló", motivo


def _con_su_nombre(frase, trabajo):
    """«Está en index.html», cuando el único archivo que hizo se llama viborita.html: se dice el que es."""
    hechos = {re.split(r"[\\/]", str(h.argumentos.get("ruta") or ""))[-1] for h in trabajo.acciones if h.ok and h.nombre in ("editar_codigo", "crear_archivo")}
    suyo = hechos.pop() if len(hechos) == 1 else ""
    if "." not in suyo or re.search(r"\b(?:llam|nombr|renombr)", normal(frase)):
        return frase
    vistos = normal(" ".join([trabajo.pedido, *(f"{h.argumentos} {h.texto}" for h in trabajo.acciones if h.ok)]))
    return re.sub(rf"(?<![\w./\\-])[\w-]+{re.escape(suyo[suyo.rindex('.'):])}\b", lambda m: m[0] if normal(m[0]) in vistos else suyo, frase)


def comienzo(frase):
    """Cómo empieza: sus dos primeras palabras. «Vos querés» y «vos cerraste» son el mismo comienzo."""
    dos = re.findall(r"\w+", normal(frase))[:2]
    return dos[0] if dos and dos[0] in ("vos", "usted") else " ".join(dos)


_TODO_BIEN = re.compile(r"\b(?:sali(?:o|eron)|quedo|quedaron|esta|fue|anduvo)\b(?: \w+){0,2} (?:bien|perfect\w+|complet\w+|sin problemas|a la perfeccion|con exito|exitos\w+)\b|\bcomplete tod\w+|\btodo listo\b|\bcon exito\b|\bexitosamente\b|\bpedido (?:cumplido|completado|terminado)\b")


class Dicho:
    """Lo que ORION va diciendo. Sale de a oraciones enteras, para que la voz empiece antes.

    Una oración que da algo por hecho cuando no pasó nada queda retenida, igual que lo que sigue. El código va aparte y
    tal como lo escribió: no se revisa como si fuera algo que cuenta. formato: conserva las listas, los renglones y las negritas.
    """

    def __init__(self, trabajo, en_voz=True, formato=False):
        self._trabajo, self._en_voz, self._formato = trabajo, en_voz, formato
        self._explica = decision.pide_explicacion(trabajo.pedido)  # «abrí el menú» es una indicación
        self._resto = ""
        self._bloque = None    # el código que está llegando: con qué se abrió y lo que ya vino
        self._espera = []      # lo retenido: (qué, con qué se separa de lo que sigue, si es código)
        self._separa = " "     # entre lo último que dijo y lo próximo
        self.texto = ""
        self.reservar = False  # retener todo: todavía no se sabe si hace falta actuar
        self.sin_rendirse = False  # retener un «no sé»: todavía puede averiguarlo
        self.sin_negarse = False   # retener un «no puedo»: todavía no probó nada
        self.omitida = ""          # la muletilla que no se dijo: si no hay nada más, vale
        self.con_cuidado = False  # retener lo que da algo por hecho aunque otra cosa sí se haya hecho: todavía falta una parte
        self.dichas = frozenset()  # oraciones con las que hace poco contestó otra cosa
        self.arranques = frozenset()  # cómo empezó varias de las últimas respuestas
        self.repetida = False  # acaba de decir una de esas
        self.a_medias = False  # ya contó que algo no salió: «¡salió todo bien!» no se dice
        self._pensando = False

    @property
    def retenido(self):
        """Lo que todavía no dijo, sin el código: es lo que se revisa."""
        return "".join("[código] " if codigo else _ENFASIS.sub("", _MARCA.sub("", que, count=1)) + separa for que, separa, codigo in self._espera)

    def agregar(self, trozo):
        self._resto += trozo
        while self._resto:
            if self._bloque is not None:
                if not self._seguir_bloque():
                    return
                continue
            abre = _ABRE.search(self._resto)
            corte = next((m for m in _CORTE.finditer(self._resto) if not (self._formato and _UN_NUMERO.search(self._resto[:m.start()]))), None)
            if abre and (not corte or abre.start() <= corte.start()):
                antes, self._resto = self._resto[:abre.start()], self._resto[abre.end():]
                if antes.strip():
                    self._frase(antes, "\n\n")
                self._separa = "\n\n"
                self._bloque = [f"```{abre[1].strip()}\n", ""]
                continue
            if not corte or not corte.start() and _POR_ABRIR.match(self._resto.lstrip("\n")):
                return
            frase, self._resto = self._resto[:corte.end()], self._resto[corte.end():]
            if self._formato and not frase.strip():  # otro renglón vacío, que llegó aparte
                self._separar("\n\n" if "\n" in (self._espera[-1][1] if self._espera else self._separa) else self._renglones(frase))
                continue
            self._frase(frase, self._renglones(corte[0]))

    def cortar(self):
        """El modelo dejó de hablar: sale lo que quedó a medias."""
        if self._bloque is not None:
            if self._resto and not _CIERRA.fullmatch(self._resto):
                self._codigo(self._resto)
            self._cerrar_bloque()
        elif self._resto.strip():
            self._frase(self._resto)
        self._resto = ""

    def _renglones(self, entre):
        """Con qué se separa una oración de la que sigue."""
        return " " if not self._formato or "\n" not in entre else "\n\n" if entre.count("\n") > 1 else "\n"

    # ---------- El código que escribe en la respuesta ----------

    def _seguir_bloque(self):
        """Pasa los renglones que ya llegaron enteros. False si hay que esperar más."""
        cierra = _CIERRA.search(self._resto)
        if cierra and (cierra[0].endswith("\n") or cierra.end() == len(self._resto)):
            antes, self._resto = self._resto[:cierra.start()], self._resto[cierra.end():]
            self._codigo(antes)
            self._cerrar_bloque()
            return True
        hasta = self._resto.rfind("\n") + 1
        if not hasta:
            return False
        listo, self._resto = self._resto[:hasta], self._resto[hasta:]
        self._codigo(listo)
        return bool(self._resto) and "\n" in self._resto

    def _codigo(self, renglones):
        if not renglones:
            return
        abre, van = self._bloque
        if self._espera or self.reservar:
            self._bloque[1] += renglones
            return
        if not van:
            self._sacar((self._separa if self.texto else "") + abre, codigo=True)
        self._bloque[1] += renglones
        self._sacar(renglones, codigo=True)

    def _cerrar_bloque(self):
        (abre, van), self._bloque = self._bloque, None
        if not van.strip():
            return
        cierre = "```" if van.endswith("\n") else "\n```"
        if self._espera or self.reservar:
            self._espera.append((abre + van + cierre, "\n\n", True))
            return
        self._sacar(cierre, codigo=True)
        self._separa = "\n\n"

    # ---------- Lo que cuenta ----------

    def _frase(self, frase, separa=" "):
        marca = _MARCA.match(frase) if self._formato else None
        limpia = re.sub(r"^\s*([#>]+|[-*•]|\d+[.)])\s+", "", frase).strip()
        if not self._formato:
            limpia = _ENFASIS.sub("", limpia).strip()
        if idiomas.actual() != "es":  # lo que sigue corrige frases en español
            return self._en_otro_idioma(marca, limpia, separa)
        limpia = _SU_NOMBRE.sub(lambda m: f"«{TITULOS[m[0]].lower()}»" if m[0] in TITULOS else m[0], limpia)
        if not self.texto and not self._espera:
            limpia = self._sin_vueltas(limpia)
        limpia = _DEL_USUARIO.sub(lambda m: ("Tu" if m[0][0].isupper() else "tu") + "s" * bool(m["varios"]) + " " + m["que"], limpia)
        limpia = _con_su_nombre(limpia, self._trabajo)
        limpia = self._al_usuario(limpia)  # antes de revisar si miente: «entré en Ajustes» es un paso mal dicho
        self._pensando = bool(_PIENSA.search(limpia) or self._pensando and _SIGUE_PENSANDO.search(limpia))
        if self._pensando or self.texto and not _ARRANQUE.sub("", limpia):  # «Entiendo.» en el medio tampoco dice nada
            self.omitida = self.omitida or limpia
            return self._separar(separa)
        if not limpia:
            return self._separar(separa)
        hizo = any(h.ok and h.cambia for h in self._trabajo.acciones)
        if hizo and decision.ordena(self._trabajo.pedido):
            limpia = en_primera(limpia)
        llana = _ENFASIS.sub("", limpia)  # se revisa lo que dice, sin las negritas
        if self.a_medias and _TODO_BIEN.search(normal(llana)):
            return self._separar(separa)
        if self.texto and (self._trabajo.acciones or _quiere_pasos(self._trabajo.pedido)) and self._no_agrega(llana):
            return self._separar(separa)
        self.repetida = self.repetida or self._ya_dicha(llana, hizo)
        retener = (self._espera or self.reservar or self.repetida or (self.con_cuidado and ("?" in llana or da_por_hecho(llana)))
                   or ((not self._explica or _VOY.search(llana) or _PRIMERO.search(llana)) and inventa(llana, self._trabajo))
                   or (self.sin_rendirse and se_rinde(llana)) or (self.sin_negarse and se_niega(llana)))
        if marca:
            limpia = f"{marca[1]} {limpia}"
        if retener:
            self._espera.append((limpia, separa, False))
        else:
            self._decir(limpia, separa)

    def _en_otro_idioma(self, marca, limpia, separa):
        limpia = _SU_NOMBRE.sub(lambda m: f"“{idiomas.t(TITULOS[m[0]])}”" if m[0] in TITULOS else m[0], limpia)
        if not limpia:
            return self._separar(separa)
        llana = _ENFASIS.sub("", limpia)
        retener = self._espera or self.reservar or self.con_cuidado and ("?" in llana or idiomas.da_por_hecho(llana) or idiomas.promete(llana)) or inventa(llana, self._trabajo)
        limpia = f"{marca[1]} {limpia}" if marca else limpia
        if retener:
            self._espera.append((limpia, separa, False))
        else:
            self._decir(limpia, separa)

    def _separar(self, separa):
        """Lo que iba acá no se dice, pero el renglón nuevo queda."""
        if self._espera:
            que, antes, codigo = self._espera[-1]
            self._espera[-1] = que, max(antes, separa, key=lambda x: x.count("\n")), codigo
        elif self.texto:
            self._separa = max(self._separa, separa, key=lambda x: x.count("\n"))

    def _no_agrega(self, frase):
        """«Veo que está cargando», después de cada paso: si no trae ninguna palabra nueva, ya lo dijo."""
        n = normal(frase)
        de_que, cifras, niega = raices(n) - _DE_RELLENO, re.findall(r"\d+", n), bool(re.search(r"\b(?:no|sin)\b", n))
        return len(de_que) >= 4 and any((de_que <= raices(x) or len(de_que) >= 5 and parecido(n, x) >= 0.8) and cifras == re.findall(r"\d+", x) and niega == bool(re.search(r"\b(?:no|sin)\b", x)) for x in frases(self.texto))

    def _ya_dicha(self, frase, hizo):
        """Si ya contestó eso hace un momento, aunque ahora cambie una palabra, o si empieza todas las respuestas igual."""
        n = normal(frase).strip(" .,;:!¡¿?…")
        if n in self.dichas:
            return True
        if hizo:  # contar dos cosas parecidas que sí hizo no es repetirse
            return False
        if not self.texto and not self._espera and comienzo(frase) in self.arranques:
            return True
        numeros = re.findall(r"\d+", n)
        return n.count(" ") >= 4 and any(parecido(n, d) >= 0.75 and re.findall(r"\d+", d) == numeros for d in self.dichas)

    def _sin_vueltas(self, frase):
        """Sin la risa ni la muletilla del principio: «Jaja, ¡te entiendo! Pero…»."""
        limpia, antes = _RISA.sub("", _PERO.sub("", frase) if self.omitida else frase), None
        entera = limpia
        while limpia != antes:
            antes, limpia = limpia, _ECO.sub("", _ARRANQUE.sub("", _RISA.sub("", limpia)))
        if limpia != entera:
            self.omitida = self.omitida or entera[:1].upper() + entera[1:]
        return limpia if limpia == frase else limpia[:1].upper() + limpia[1:]

    def _al_usuario(self, frase):
        """«Busqué la opción y pulsé Aplicar», cuando le preguntaron cómo se hace y no tocó nada: son pasos para el usuario."""
        t = self._trabajo
        pregunta = normal(t.pedido)
        if not _PARA_USARLO.match(frase) and (not _quiere_pasos(t.pedido) or _COMO_LO_HICISTE.search(pregunta) or any(h.cambia and h.ok for h in t.acciones)):
            return frase
        frase = _PASO.sub(lambda m: _igual(m[0], (m[1][:-2] + "c" if m[1].lower().endswith("qu") else m[1][:-1] if m[1].lower().endswith("gu") else m[1]) + "á"), frase)
        for asi, va in _PASOS:
            frase = asi.sub(lambda m: _igual(m[0], va), frase)
        return frase

    def _decir(self, frase, separa=" "):
        if idiomas.actual() == "es":
            frase = self._al_usuario(frase)
        if self.texto and _MULETILLA.search(normal(frase)):
            return self._separar(separa)  # «¿Querés que haga algo más?»
        self._sacar((self._separa if self.texto else "") + frase)
        self._separa = separa

    def _sacar(self, texto, codigo=False):
        """codigo: se muestra, pero no se lee en voz alta."""
        self.texto += texto
        if self._en_voz:
            if self._trabajo.estado != "hablando":
                self._trabajo.poner_estado("hablando")
                self._trabajo.pasar_a("responder")
                self._trabajo.tiempos.setdefault("hasta_hablar", self._trabajo.segundos())
            self._trabajo.emitir("texto", texto=texto, **({"codigo": True} if codigo else {}))

    def descartar(self):
        self._espera = []

    def soltar(self):
        """Lo retenido resultó cierto: se dice."""
        espera, self._espera = self._espera, []
        for que, separa, codigo in espera:
            if codigo:
                self._sacar(("\n\n" if self.texto else "") + que, codigo=True)
                self._separa = "\n\n"
            else:
                self._decir(que, separa)

    def decir(self, texto):
        """Dice algo que ya está verificado, en lugar de lo retenido."""
        self._espera, desde, texto = [], 0, idiomas.t(texto.strip())
        for corte in _CORTE.finditer(texto):
            if self._formato and _UN_NUMERO.search(texto[:corte.start()]):
                continue
            if frase := texto[desde:corte.start()].strip():
                self._espera.append((frase, self._renglones(corte[0]), False))
            desde = corte.end()
        if frase := texto[desde:].strip():
            self._espera.append((frase, " ", False))
        self.soltar()
