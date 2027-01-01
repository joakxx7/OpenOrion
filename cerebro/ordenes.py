"""Órdenes sobre programas y ventanas que se resuelven sin el modelo, dichas como las diría cualquiera.

«¿Me abrís Brave, por favor?», «cerrá Chrome y Discord», «pasá Spotify al otro monitor», «cerralo». Si hay alguna duda de cuál es, lo piensa el modelo.
"""

import re
from urllib.parse import parse_qs, urlsplit

from cerebro import decision
from memoria import normal

_ANTES = re.compile(r"^(?:(?:orion|jarvis|che|hey|oye|ey|bueno|dale|listo|ok|okey|si|perfecto|genial|ahora|entonces|a ver|por favor|porfa|gracias|te dije que|te dije|dije que|dije|digo|te pido que|agarra|anda y|"
                    r"podes|puedes|podrias|quiero que|necesito que|quiero|necesito|haceme el favor de|hazme el favor de|me|y|despues|luego|tambien)[\s,]+)+")
_DESPUES = re.compile(r"(?:[\s,]+(?:por favor|porfa|ya mismo|ya|ahora mismo|ahora|de una|de nuevo|otra vez|rapido|gracias|dale|orion|jarvis|che|un (?:toque|segundo|momento|cachito)))+$")
_ABRIR = r"(?:abr(?:i|is|e|ir|irme|ime|eme|as)|inici(?:a|ar|es|ame)|ejecut(?:a|ar|es|ame)|lanz(?:a|ar|ame)|arranc(?:a|ar|ame)|prend(?:e|er|eme)|(?:entra|entrar|metete|anda|ir|ve) (?:a|en))"
_CERRAR = r"(?:cerr(?:a|ar|as|es|ame)|cierr(?:a|as|es|ame)|(?:sali|salir|sal) de)"
_MINIMIZAR = r"(?:minimi[zc](?:a|ar|es|ame)|escond(?:e|er|eme))"
_MAXIMIZAR = r"(?:maximi[zc](?:a|ar|es|ame)|agrand(?:a|ar|ame))"
_RESTAURAR = r"(?:restaur(?:a|ar|ame))"
_TRAER = r"(?:tra(?:e|er|eme|igas)|mostr(?:a|ar|ame)|muestr(?:a|ame)|(?:cambia|volve|vuelve|pasa) (?:a|al))"
_PONER = r"(?:pon(?:e|er|eme|me|gas)?|pas(?:a|ar|ame|es)|mov(?:e|er|eme)|mueve(?:me)?|mand(?:a|ar|ame)|llev(?:a|ar|ame)|dej(?:a|ar|ame)|tra(?:e|er|eme))"
_ORDENES = [(re.compile(rf"{verbos} (.{{2,50}})"), que) for verbos, que in ((_ABRIR, "abrir"), (_CERRAR, "cerrar"), (_MINIMIZAR, "minimizar"), (_MAXIMIZAR, "maximizar"), (_RESTAURAR, "restaurar"))]
_DE_TRAER = re.compile(rf"{_TRAER} (.{{2,50}}?)(?: (?:al frente|adelante|a primer plano))?")
_MONITOR = (r"(?P<otro>otr[oa] (?:monitor|pantalla))|(?:monitor|pantalla) (?P<n>\d|uno|dos|tres|cuatro)|"
            r"(?P<cual>primer|primera|segundo|segunda|tercer|tercera) (?:monitor|pantalla)")
_DE_PONER = re.compile(rf"{_PONER} (.{{2,50}}?) (?:al |a la |en el |en la |a |en )?"
                       rf"(?:{_MONITOR}|(?P<lado>izquierda|derecha)|(?P<grande>pantalla completa|grande|maximizad[oa])|(?P<chica>minimizad[oa])|(?P<frente>frente|adelante|primer plano))")
_GRANDE = r"(?:(?:a |en )?pantalla completa(?: de ventana)?|maximizad[oa])"
_AL_MONITOR = re.compile(rf"(?:(?P<verbo>{_PONER}|pasas|moves|mueves|muevas|llevas|mandas|cambi(?:a|ar|ame|es)) )?"
                         rf"(?P<nombre>[^,]{{2,50}}?)(?: (?P<antes>{_GRANDE}))? (?P<a>al|a la|a|en el|en la|en) (?:{_MONITOR})"
                         rf"(?:,? (?:y )?(?P<despues>(?:(?:deja|pon|pone)l[oa] )?{_GRANDE}|maximizal[oa]))?")
_CON_LO = re.compile(r"(?P<verbo>cerra|cierra|cerrar|minimiza|minimizar|maximiza|maximizar|trae|mostra|muestra|pasa|pone|pon|move|mueve|manda|deja)(?:me)?l[oa](?P<resto> .+)?")
_NUMERO = {"uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "primer": 1, "primera": 1, "segundo": 2, "segunda": 2, "tercer": 3, "tercera": 3}
_ESTA = re.compile(r"(?:la|esta|esa) ventana(?: (?:activa|actual|de adelante))?|esto")
_ESO = re.compile(r"(?:eso|ese|esa|ese programa|esa app|l[oa] que (?:abriste|abri)(?: recien)?)")
_NAVEGADOR = r"(?:navegador|chrome|google chrome|brave|edge|microsoft edge|firefox|opera)"
# Lo que se ve en el navegador, sin decir cómo se llama: «la pestaña», «esa búsqueda», «lo que acabas de buscar en YouTube».
_DE_LA_WEB = re.compile(rf"(?:(?:(?:la|esa|esta|el|ese|este) )?(?:pestana|solapa|busqueda|pagina(?: web)?|sitio(?: web)?|video)(?: (?:activa|actual|abierta))?(?: que (?:abriste|buscaste|pusiste))?|"
                        rf"(?P<lo>(?:lo|eso) que (?:acabas de (?:buscar|abrir|poner)|(?:me )?(?:buscaste|abriste|pusiste))(?: (?:recien|ahora))?))(?: (?:de|del|en) (?:el )?(?:{_NAVEGADOR}|(?P<sitio>\w+)))?")
# Lo que se agrega después de una orden y no pide otra cosa: «cerrá Brave. Mirá mi pantalla y aprendé a cerrarlo».
_ACOMPANA = re.compile(r"(?:(?:y |asi |para que )?(?:(?:mira|ve|fijate en) (?:mi |la )?pantalla|mira(?: bien)?|fijate|aprend(?:e|es|as|elo)(?: (?:a|como) .+)?)(?: |$))+")
_DEPENDE = re.compile(r"\b(?:no|si|hasta|antes|despues|espera|todavia|cuando (?:termin|acab)\w+)\b")
_RELLENO = re.compile(r"(?:(?:tod[oa]s?|el|la|los|las|lo|mi|mis|tu|ventanas?|de|del|programa|app|aplicacion|navegador|juego)\s+)+")
# Lo que también se cierra y no es un programa: eso lo ve el modelo, que sabe si hay una casa conectada o un archivo con ese nombre.
_NO_ES_UN_PROGRAMA = re.compile(r"\b(?:puertas?|porton|persianas?|cortinas?|toldo|garaje|garage|llave|canilla|ventanas?|cuentas?|sesion|archivos?|carpetas?|pestanas?|solapas?|documentos?|proyectos?|caja|boca|ojos|"
                                r"todo|todos|todas|eso|esto|ese|esa|tema|trato|charla|conversacion|orion|jarvis|chat|servidor|canal|pagina|que|cuando|si|menos|salvo|excepto)\b")
_PARTES = re.compile(r"\s*,\s*(?:y\s+)?|\s+y\s+")
_DEL_SONIDO = {"control_multimedia", "poner_volumen"}
CUAL_CIERRO = "¿Cuál cierro?"


def _limpio(texto):
    """Sin acentos, signos ni cortesías. Las comas quedan: separan una cosa de otra."""
    t = " ".join(re.sub(r"[¡!¿?.;:«»\"]+", " ", normal(texto)).split()).strip(" ,")
    return _DESPUES.sub("", _ANTES.sub("", t + " ", 1).strip(" ,")).strip(" ,")


def _nombres(dicho):
    """Cómo puede llamarse lo que nombró: tal cual, y sin «el programa», «todas las ventanas de»…"""
    corto = _RELLENO.sub("", dicho + " ", 1).strip() if _RELLENO.match(dicho + " ") else dicho
    return [x for x in dict.fromkeys((dicho, corto)) if len(x) > 1]


def _abierto(dicho, pc):
    return next(filter(None, (pc.cual_abierto(x) for x in _nombres(dicho))), None)


def _instalado(dicho, pc):
    return next(filter(None, (pc.cual(x) for x in _nombres(dicho))), None)


def _no_esta(dicho, pc, como):
    hay = _instalado(dicho, pc)
    return (None, f"{hay} {como}.") if hay and not pc.en_un_titulo(hay) else None


def _donde(m):
    """Qué hacer con la ventana, según el final de «pasá Brave al otro monitor»."""
    if m["otro"]:
        return {"accion": "mover"}
    if m["n"] or m["cual"]:
        return {"accion": "mover", "monitor": _NUMERO.get(m["n"] or m["cual"]) or int(m["n"])}
    return {"accion": m["lado"] or ("maximizar" if m["grande"] else "minimizar" if m["chica"] else "activar")}


def _ventana(dicho, args, pc, ultimo):
    cual = "activa" if _ESTA.fullmatch(dicho) else ultimo if _ESO.fullmatch(dicho) else _abierto(dicho, pc)
    if cual:
        return "acomodar_ventana", {"ventana": cual, **args}
    return _no_esta(dicho, pc, "no está abierto")


def _al_monitor(t, texto, pc, ultimo):
    """«Chrome al otro monitor» o «quiero Chrome en la otra pantalla, maximizado»."""
    m = _AL_MONITOR.fullmatch(t)
    if not m or _DEPENDE.search(normal(texto)) or re.search(r"\b(?:o|y|sin|cuando|como)\b", m["nombre"]):
        return None
    nombre = m["nombre"]
    if not m["verbo"]:
        # _limpio ya quitó «quiero» o «necesito». Sin eso, «en» puede ser una pregunta.
        if re.search(r"\b(?:quiero|necesito)\b", normal(texto)):
            nombre = nombre.removeprefix("ver ").removeprefix("tener ")
        elif m["a"].startswith("en") or "?" in texto:
            return None
    mover = _ventana(nombre, _donde(m), pc, ultimo)
    if not mover:
        return None
    if not mover[0] or not (m["antes"] or m["despues"]):
        return [mover]
    return [mover, ("acomodar_ventana", {"ventana": mover[1]["ventana"], "accion": "maximizar"})]


def que_busco(args):
    """Qué se buscó al abrir esa página, o «» si no era una búsqueda."""
    if args.get("que"):
        return str(args["que"])
    pedido = parse_qs(urlsplit(str(args.get("url", ""))).query)
    return next((pedido[c][0] for c in ("search_query", "q", "query", "term", "k", "search") if pedido.get(c)), "")


def _de_la_web(m, pc, web):
    """web: lo que buscó ORION recién, «» si abrió una página sin buscar, o None si no abrió ninguna."""
    for que in (web, m["sitio"]):
        if que and pc.en_pestana(que):
            return "cerrar_programa", {"programa": f"pestaña de {que}"}
    if m["sitio"] or m["lo"] and web is None or web is None and not pc.viendo_una_pagina() or not pc.abierto("pestaña activa"):
        return None
    return "cerrar_programa", {"programa": "pestaña activa"}


def _cerrar(dicho, pc, ultimo, web=None):
    if _ESTA.fullmatch(dicho):
        return "cerrar_programa", {"programa": "activa"}
    m = _DE_LA_WEB.fullmatch(dicho)
    if m and not (m["lo"] and ultimo) and (hecho := _de_la_web(m, pc, web)):
        return hecho
    if _ESO.fullmatch(dicho):
        return ultimo and ("cerrar_programa", {"programa": ultimo})
    cual = _abierto(dicho, pc)
    if cual:
        return "cerrar_programa", {"programa": cual}
    if not _NO_ES_UN_PROGRAMA.search(dicho) and pc.abierto(dicho):  # lo que hay en una pestaña
        return "cerrar_programa", {"programa": dicho}
    return _no_esta(dicho, pc, "no tiene ninguna ventana abierta")


def _una(t, pc, ultimo, antes="", web=None):
    """(qué se resolvió, qué verbo era). antes: el verbo que venía, para «cerrá Chrome y Discord»."""
    lo = _CON_LO.fullmatch(t)
    if lo:
        if not ultimo:
            return None, ""
        t = f"{lo['verbo']} eso{lo['resto'] or ''}"
    for patron, que in _ORDENES:
        m = patron.fullmatch(t)
        if m:
            return _cumplir(que, m[1], pc, ultimo, web), que
    m = _DE_PONER.fullmatch(t)
    if m:
        return _ventana(m[1], _donde(m), pc, ultimo), ""
    m = _DE_TRAER.fullmatch(t)
    if m:
        hecho = _ventana(m[1], {"accion": "activar"}, pc, ultimo)
        return (hecho if hecho and hecho[0] else None), ""
    if antes and not decision._VERBO.match(t):
        return _cumplir(antes, t, pc, ultimo, web), antes
    hecho = decision.rapida(t) if antes else None
    return (hecho if hecho and hecho[0] in _DEL_SONIDO else None), ""


def _cumplir(que, dicho, pc, ultimo, web=None):
    if que == "abrir":
        nombre = _instalado(dicho, pc)
        return nombre and ("abrir_programa", {"nombre": nombre})
    if que == "cerrar":
        return _cerrar(dicho, pc, ultimo, web)
    return _ventana(dicho, {"accion": que}, pc, ultimo)


def resolver(texto, pc, ultimo="", dije="", hablado=False, web=None):
    """Lo mismo que _resolver, también si la orden viene con otras frases que no piden nada."""
    hecho = _resolver(texto, pc, ultimo, dije, hablado, web)
    frases = [x for x in re.split(r"(?<=[.!?;])\s+", texto.strip()) if re.search(r"\w", x)]
    if hecho or len(frases) < 2 or len(texto) > 300:
        return hecho
    if all(_ACOMPANA.fullmatch(_limpio(x)) for x in frases[1:]):
        return _resolver(frases[0], pc, ultimo, "", hablado, web)
    antes = frases[:-1]
    if any("?" in x or _DEPENDE.search(normal(x)) or any(decision._VERBO.match(_limpio(y)) for y in re.split(r"[,;]| y ", x)) for x in antes):
        return None
    hecho = _resolver(frases[-1], pc, ultimo, "", False, web)
    return hecho if hecho and all(h for h, _ in hecho) else None


def _resolver(texto, pc, ultimo, dije, hablado, web):
    """Una lista de (herramienta, argumentos) y de (None, respuesta), o None si hace falta pensar.
    pc: el módulo programas. ultimo: el programa que se usó recién. dije: lo último que contestó ORION. hablado: lo oyó, y pudo oír mal.
    web: lo que buscó recién en el navegador, «» si abrió una página, o None."""
    if len(texto) > 160:
        return None
    t = _limpio(texto)
    if mover := _al_monitor(t, texto, pc, ultimo):
        return mover
    if dije.rstrip().endswith(CUAL_CIERRO) and len(t.split()) <= 4:
        cual = _abierto(t, pc)
        if cual:
            return [("cerrar_programa", {"programa": cual})]
    hecho, que = _una(t, pc, ultimo, "", web)
    if hecho:
        return [hecho]
    partes = [_ANTES.sub("", x + " ", 1).strip() if _ANTES.match(x + " ") else x for x in _PARTES.split(t) if x.strip()]
    if 1 < len(partes) < 6:
        varias, que = [], ""
        for parte in partes:
            hecho, suyo = _una(parte, pc, ultimo, que, web)
            if not hecho and hablado and varias and que == "cerrar" and len(parte.split()) < 5 and not _NO_ES_UN_PROGRAMA.search(parte) and not decision._VERBO.match(parte):
                hecho = None, f"No veo nada abierto que se llame «{parte}»."  # oyó mal uno: que cierre los otros
            if not hecho:
                return None
            varias.append(hecho)
            que = suyo or que
            nombro = str((hecho[1] or {}).get("ventana") or hecho[1].get("nombre") or "") if hecho[0] in ("acomodar_ventana", "abrir_programa") else ""
            ultimo = nombro if nombro not in ("", "activa", "todas") else ultimo  # «pasá Chrome al otro monitor y maximizalo»
        return varias
    m = _ORDENES[1][0].fullmatch(t) if hablado else None
    if m and len(_nombres(m[1])[-1].split()) < 3 and not _NO_ES_UN_PROGRAMA.search(m[1]):  # «cerrá orayo»: oyó mal. Preguntar es mejor que ponerse a probar
        hay = pc.abiertos()
        if hay:
            return [(None, f"No veo nada abierto que se llame «{_nombres(m[1])[-1]}». Está abierto {', '.join(hay[:5])}. {CUAL_CIERRO}")]
    return None


def contar(hechas):
    """«Listo, abrí Brave y cerré Discord.» hechas: las (herramienta, argumentos) que salieron bien."""
    from cerebro import conocidos
    dichas = []
    for herramienta, args in hechas:
        dichas.append(conocidos.contar(herramienta, args) or (f"abrí {args['nombre']}" if herramienta == "abrir_programa" else f"cerré {args['programa']}" if herramienta == "cerrar_programa" else
                      f"{ {'minimizar': 'minimicé', 'maximizar': 'maximicé', 'activar': 'traje'}.get(args['accion'], 'acomodé')} {args['ventana']}" if herramienta == "acomodar_ventana" else "ajusté el sonido"))
    return f"Listo, {', '.join(dichas[:-1])}{' y ' * bool(dichas[1:])}{dichas[-1]}." if dichas else ""
