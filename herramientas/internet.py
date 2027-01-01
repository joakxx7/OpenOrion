"""Internet: buscar, leer páginas, ver videos, investigar y consultar el clima."""

import re
import time
import urllib.parse
from pathlib import Path

import red
from cerebro.investigacion import PROFUNDIDAD
from herramientas.base import MalPedido, Resultado, entero, herramienta, lo_dijo_el_usuario, servicios, si_no, texto, trabajo
from herramientas.programas import NAVEGADORES, con_resultados, con_youtube, es_programa, esperar_ventana, revisar_ventana, sin_abrir_para_cerrar
from memoria import normal
from seguridad.permisos import Alcance
from web import videos
from web.buscadores import DONDE
from web.paginas import direccion, pasajes, sitio
from windows import abrir, controles, equipo, reproductor, ventanas

_PARTE = 7000


def _a_donde(**args):
    """Que nada privado se escape en una dirección o en una búsqueda armada con lo que ORION leyó."""
    t = trabajo()
    if "url" in args:
        url = direccion(args["url"])
        dicha = sitio(url) in normal(" ".join([t.pedido, *servicios.memoria.dicho_por_el_usuario()])) and "?" not in url
        return "internet" if not t.ajeno or dicha or url in t.datos.get("enlaces", ()) else "internet_dudoso"
    que = args.get("consulta") or args.get("tema") or ""
    return "internet" if not t.privado or lo_dijo_el_usuario(que, 0.8) else "internet_dudoso"


def _alcance(url, **_):
    return [Alcance("sitio", sitio(direccion(url)), f"en {sitio(direccion(url))}")]


def _conocidos(urls):
    """Direcciones que salieron de un buscador o de una página: esas no las armó el modelo."""
    trabajo().datos.setdefault("enlaces", set()).update(urls)


_DE_MARCA = set("google microsoft mozilla internet explorer stable browser navegador web".split())
_CUAL = texto("En cuál, solo si nombró uno: Brave, Chrome, Edge", largo=40, opcional=True)


def _en_cual(navegador):
    """(nombre, programa) del navegador que nombró el usuario. Vacío: el de siempre."""
    hay = abrir.navegadores()
    for dicho in (trabajo().pedido, navegador):
        palabras = set(re.findall(r"\w+", normal(dicho or "")))
        for nombre, exe in hay.items():
            if (set(re.findall(r"\w+", normal(nombre))) - _DE_MARCA) & palabras:
                return nombre, exe
    return "", None


def _mostrar(url, exe):
    """La abre, y espera a ver la ventana del navegador."""
    antes = ventanas.ventanas()
    abrir.pagina(url, exe)
    titulos, cuales = {v.id: v.titulo for v in antes}, {Path(exe).name.lower()} if exe else NAVEGADORES
    return esperar_ventana(antes, lambda v: v.exe in cuales and titulos.get(v.id) != v.titulo, 8)


@herramienta("Abriendo {url}",
             "Abre una página web en el navegador del usuario, para que él la vea. Para buscar algo en un sitio, usa su dirección de "
             "búsqueda, como https://www.youtube.com/results?search_query=jazz. Para poner a sonar una canción o un video usa reproducir.",
             "abrir", manos=True, vista=lambda url, navegador="": [f"Página: {direccion(url)}"], alcance=_alcance,
             url=texto("Dirección completa, con https://", largo=2000), navegador=_CUAL)
def abrir_web(url, navegador=""):
    sin_abrir_para_cerrar()
    url = direccion(url)
    nombre, exe = _en_cual(navegador)
    if url.startswith("https://open.spotify.com/") and not exe and not navegador and es_programa("Spotify"):  # si tiene el programa, ahí
        antes = ventanas.ventanas()
        abrir.en_spotify(url)
        v = esperar_ventana(antes, lambda v: v.exe == "spotify.exe", 8) or next((v for v in ventanas.ventanas() if v.exe == "spotify.exe"), None)
        return Resultado(f"Abrí eso en Spotify{f': {v}' if v else ''}", True if v else None)
    v = _mostrar(url, exe)
    falta = f". {navegador} no está instalado, así que usé el de siempre" if navegador and not exe else ""
    return Resultado(f"Abrí {sitio(url)} en {nombre or 'el navegador'}{f': {v}' if v else ''}{falta}", True if v else None, preciso={"navegador": nombre} if nombre else None)


@herramienta("Poniendo «{que}»", "Pone a sonar una canción o un video en YouTube. Si no dijo cuál, elige tú uno y no preguntes.",
             lambda que="", navegador="": "internet_dudoso" if _a_donde(consulta=que) == "internet_dudoso" else "abrir",
             manos=True, vista=lambda que, navegador="": [f"Búsqueda: {que}"],
             que=texto("Qué poner: el artista, y el tema solo si lo nombró", largo=200), navegador=_CUAL)
def reproducir(que, navegador=""):
    v = next((h for h in servicios.buscador.buscar(que, "videos", 6, trabajo()) if "watch?v=" in h.url), None)
    if v is None:
        raise ValueError(f"no encontré ningún video de {que}")
    _conocidos([v.url])
    nombre, exe = _en_cual(navegador)
    w = _mostrar(v.url, exe)
    return Resultado(f"Puse «{v.titulo}» en {nombre or 'el navegador'}: {v.url}", True if w else None, ajeno="internet", publico=True,
                     preciso={"navegador": nombre} if nombre else None, dicho=f"Te puse «{v.titulo}».")


def _a_la_vista(hallar, falta):
    """La ventana que hace falta. Si la página se abrió recién, en este mismo pedido, se la espera."""
    t = trabajo()
    fin = time.monotonic() + (10 if any(h.nombre in ("abrir_web", "reproducir", "abrir_resultado") for h in t.acciones[-2:]) else 0)
    while not (v := hallar()):
        if time.monotonic() > fin:
            raise ValueError(falta)
        t.dormir(0.3)
    return v


def _youtube():
    return _a_la_vista(con_youtube, "no veo ningún video de YouTube a la vista")


def _lista():
    return _a_la_vista(con_resultados, "no veo resultados de YouTube ni de Google para elegir")


def _cuando_cargue(hacer):
    """Con la página recién abierta, el video tarda en aparecer."""
    t = trabajo()
    fin = time.monotonic() + (10 if t.acciones else 0)
    while True:
        try:
            return hacer()
        except reproductor.SinVideo:
            if time.monotonic() > fin:
                raise
        except controles.Error:
            if time.monotonic() > fin:
                raise RuntimeError("esa página no contesta") from None
        t.dormir(0.5)


_MANEJAN = ["pantalla completa", "salir de pantalla completa", "adelantar", "atrasar", "ir a", "siguiente", "volver", "poner subtitulos", "sacar subtitulos"]


@herramienta("Manejando YouTube",
             "Maneja el video de YouTube que está a la vista: pantalla completa, adelantar, atrasar, ir a un momento, el siguiente, subtítulos, o volver a la página anterior. "
             "Para pausarlo usa control_multimedia.", lambda accion, segundos=10: revisar_ventana(_youtube()), manos=True, repetible=True,
             vista=lambda accion, segundos=10: [f"Ventana: {_youtube()}", f"Qué hace: {accion}"], alcance=lambda **_: [Alcance("programa", _youtube().exe, f"en {_youtube().programa}")],
             accion=texto("Qué hacer", _MANEJAN), segundos=entero("Cuántos segundos adelantar o atrasar, o a qué segundo ir", 0, 36000, opcional=True))
def controlar_youtube(accion, segundos=10):
    v = _youtube()
    if accion in ("pantalla completa", "salir de pantalla completa"):
        si = accion == "pantalla completa"
        quedo, ya = _cuando_cargue(lambda: reproductor.pantalla_completa(v.id, si))
        if si and not ya:
            ventanas.activar(v.id)
        dicho = ("Ya estaba en pantalla completa." if ya else "Listo, en pantalla completa.") if si else "No estaba en pantalla completa." if ya else "Listo, salí de la pantalla completa."
        return Resultado(dicho if quedo else f"Apreté el botón y el video {'no quedó en' if si else 'sigue en'} pantalla completa", quedo, dicho=dicho if quedo else "")
    if accion in ("poner subtitulos", "sacar subtitulos"):
        si = accion == "poner subtitulos"
        quedo, ya = _cuando_cargue(lambda: reproductor.subtitulos(v.id, si))
        dicho = f"{'Ya estaba' if ya else 'Listo,'} {'con' if si else 'sin'} subtítulos."
        return Resultado(dicho if quedo else "Apreté el botón de los subtítulos y no cambió nada", quedo, dicho=dicho if quedo else "")
    if accion in ("adelantar", "atrasar"):
        if not 5 <= segundos <= 1800:
            raise ValueError("puedo adelantar o atrasar entre 5 segundos y media hora. Para ir más lejos, dime a qué minuto")
        va = _cuando_cargue(lambda: reproductor.mover(v.id, segundos if accion == "adelantar" else -segundos))
        return _va_por("Listo, lo adelanté." if accion == "adelantar" else "Listo, lo atrasé.", va)
    if accion == "ir a":
        va = _cuando_cargue(lambda: reproductor.ir_a(v.id, segundos))
        return _va_por("Listo, desde el principio." if not segundos else "Listo.", va if segundos else None if va is None else -1)
    titulo = _cuando_cargue(lambda: reproductor.siguiente(v.id)) if accion == "siguiente" else reproductor.volver(v.id)
    if not titulo:
        raise ValueError("no cambió el video" if accion == "siguiente" else "esa pestaña no tiene una página anterior")
    titulo = reproductor.sin_navegador(titulo)
    return Resultado(f"{'Puse' if accion == 'siguiente' else 'Volví a'} «{titulo}»", True, ajeno="internet", publico=True,
                     dicho=f"Te puse «{titulo}»." if accion == "siguiente" else f"Listo, volví a «{titulo}».")


def _va_por(dicho, va):
    """va: el segundo por el que quedó, None si no se pudo ver, o -1 si no hace falta decirlo."""
    dicho += f" Va por {reproductor.reloj(va)}." if va is not None and va >= 0 else ""
    return Resultado(dicho, None if va is None else True, dicho=dicho)


@herramienta(lambda numero=1: f"Abriendo el resultado {numero}",
             "Abre uno de los videos o resultados que se ven ahora en YouTube o en una búsqueda de Google, por su lugar en la lista, sin contar los anuncios.",
             lambda numero=1: revisar_ventana(_lista()), manos=True, vista=lambda numero=1: [f"Ventana: {_lista()}", f"Cuál: el {numero}"],
             alcance=lambda **_: [Alcance("programa", _lista().exe, f"en {_lista().programa}")], numero=entero("Cuál: 1 es el primero", 1, 50))
def abrir_resultado(numero):
    v = _lista()

    def cuales():
        hay = reproductor.enlaces(v.id)
        if not hay:
            raise reproductor.SinVideo("no encontré resultados en esa página")
        return hay
    hay = _cuando_cargue(cuales)
    if numero > len(hay):
        raise ValueError(f"en esa página solo veo {len(hay)}")
    titulo = reproductor.seguir(v.id, hay[numero - 1][1])
    cual = reproductor.sin_navegador(titulo) or hay[numero - 1][0]
    return Resultado(f"Abrí «{cual}»" if titulo else f"Apreté «{cual}», pero la página no cambió", bool(titulo) or None, ajeno="internet", publico=True,
                     dicho=f"Listo, abrí «{cual}»." if titulo else "")


@herramienta("Buscando «{consulta}» en internet",
             "Busca en internet y devuelve títulos, direcciones y resúmenes. Sirve para datos rápidos o actuales. Para "
             "resolver un problema o aprender a hacer algo, usa investigar.",
             _a_donde, lee=True, solo_local=True, vista=lambda consulta, donde="": [f"Búsqueda: {consulta}"],
             consulta=texto("Qué buscar, corto, como en un buscador. Sin datos personales", largo=300),
             donde=texto("Dónde: general, wikipedia (personas, historia, ciencia), microsoft (Windows), programacion "
                         "(errores de código), github o videos", DONDE, opcional=True))
def buscar_internet(consulta, donde="general"):
    hallados = servicios.buscador.buscar(consulta, donde, 7, trabajo())
    if not hallados:
        return "Sin resultados. Prueba con otras palabras."
    _conocidos(h.url for h in hallados)
    largo = 900 if donde == "wikipedia" else 350
    filas = [f"{n}. {h.titulo} ({h.sitio}{', oficial' * h.oficial}{f', {h.fecha}' if h.fecha else ''}) {h.url}\n{h.resumen[:largo]}"
             for n, h in enumerate(hallados, 1)]
    return Resultado("\n".join(filas), ajeno="internet", publico=True)


@herramienta("Leyendo {url}",
             "Lee el texto de una página web pública o un PDF en línea, sin abrirlo en el navegador del usuario.", _a_donde, lee=True,
             vista=lambda url, buscar="", parte=1: [f"Página: {direccion(url)}"], alcance=_alcance,
             url=texto("Dirección completa", largo=2000),
             buscar=texto("Qué te interesa de la página, si es larga", largo=200, opcional=True),
             parte=entero("Si es larga viene en partes: cuál leer", 1, 50, opcional=True))
def leer_pagina(url, buscar="", parte=1):
    p = servicios.lector.leer(url, trabajo())
    _conocidos(p.enlaces)
    partes = max(1, -(-len(p.texto) // _PARTE))
    if buscar and partes > 1:
        trozo, cual = pasajes(p.texto, buscar, _PARTE), f"lo que habla de «{buscar}»"
    else:
        trozo, cual = p.texto[(parte - 1) * _PARTE:parte * _PARTE], f"parte {parte} de {partes}"
    fecha = f", actualizada el {p.fecha}" if p.fecha else ""
    return Resultado(f"{p.titulo} ({p.sitio}{fecha}), {cual}:\n{trozo}", ajeno=f"la página {p.sitio}", publico=True)


@herramienta("Viendo el video {url}",
             "Ve un video de YouTube: lee lo que se dice y, si hace falta, mira la imagen. Dice qué pudo ver de verdad.",
             _a_donde, lee=True, vista=lambda url, pregunta="", mirar=False, minuto="": [f"Video: {direccion(url)}"], alcance=_alcance,
             url=texto("Dirección del video", largo=300),
             pregunta=texto("Qué quieres saber del video", largo=300, opcional=True),
             mirar=si_no("true si importa lo que se ve y no solo lo que se dice", opcional=True),
             minuto=texto("Si interesa un momento: cuál, como 3:25", largo=10, opcional=True))
def ver_video(url, pregunta="", mirar=False, minuto=""):
    from herramientas.pantalla import describir
    t = trabajo()
    if minuto and not re.fullmatch(r"(\d{1,2}:)?\d{1,3}:\d{2}", minuto):
        raise ValueError("el minuto se escribe como 3:25")
    v = videos.ver(url, servicios.navegador, t)
    if mirar or minuto or not v.transcripcion:
        videos.mirar(v, servicios.navegador, t, [videos.segundos(minuto)] if minuto else ())
    filas = [f"«{v.titulo}», de {v.canal}, {videos.reloj(v.segundos)}, publicado el {v.fecha or '?'}.", f"Lo que pude ver: {v.visto}."]
    if v.capitulos:
        filas.append("Capítulos: " + "; ".join(f"{videos.reloj(s)} {c}" for s, c in v.capitulos[:15]))
    for momentos, imagen in v.cuadros:
        filas.append(f"En la imagen (minutos {', '.join(videos.reloj(s) for s in momentos)}): "
                     + describir(pregunta or "Qué se ve en cada cuadro y qué pasos muestra", imagen))
    filas.append(f"Lo que se dice:\n{pasajes(v.en_texto(), pregunta or v.titulo, _PARTE)}" if v.transcripcion
                 else f"Descripción que escribió el autor: {v.descripcion[:1500]}")
    return Resultado("\n".join(filas), ajeno=f"el video «{v.titulo[:60]}»", publico=True)


@herramienta("Investigando «{tema}»",
             "Investiga en internet cómo resolver un problema, hacer algo que no sabes o contestar algo que hay que comprobar: busca, "
             "lee y compara varias fuentes, incluidos videos, y devuelve la respuesta, los pasos y las fuentes. Tarda uno o dos minutos.",
             _a_donde, lee=True, vista=lambda tema, profundidad="": [f"Tema: {tema}"],
             tema=texto("Qué averiguar, completo y concreto: con el programa, la versión y el mensaje de error exacto si los hay", largo=400),
             profundidad=texto("rapida, normal o profunda", list(PROFUNDIDAD), opcional=True))
def investigar(tema, profundidad="normal"):
    inf = servicios.investigador.investigar(tema, trabajo(), profundidad)
    trabajo().datos["investigacion"] = inf.id
    if inf.id:  # en modo privado no queda guardada
        servicios.habilidades.de_informe(inf, trabajo())
    _conocidos(f.url for f in inf.fuentes)
    return Resultado(inf.en_texto(), ajeno="internet", publico=True, ok=bool(inf.respuesta), dicho=inf.respuesta)


# ---------- Clima ----------

_CIELO = {0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado", 3: "nublado", 45: "niebla",
          48: "niebla con escarcha", 51: "llovizna leve", 53: "llovizna", 55: "llovizna intensa",
          56: "llovizna helada", 57: "llovizna helada", 61: "lluvia leve", 63: "lluvia", 65: "lluvia fuerte",
          66: "lluvia helada", 67: "lluvia helada", 71: "nevada leve", 73: "nieve", 75: "nevada fuerte",
          77: "granizo fino", 80: "chaparrones leves", 81: "chaparrones", 82: "chaparrones fuertes",
          85: "chaparrones de nieve", 86: "chaparrones de nieve", 95: "tormenta", 96: "tormenta con granizo",
          99: "tormenta con granizo fuerte"}


_DE_DONDE_ES = re.compile(r"\b(?:es|soy|vive|vivo|está|esta|estoy|reside) (?:de|en) (?!(?:River|Boca|Racing|Independiente|San Lorenzo|Aries|Tauro|Leo|Virgo|Libra|Acuario|Piscis)\b)"
                          r"([A-ZÁÉÍÓÚÑ]\w+(?:,? (?:de |del |la |las |los |el )*[A-ZÁÉÍÓÚÑ]\w+)*)")
_LUGAR = re.compile(r"\b(?:en|de|para|por) (?!(?:mi|la|el|los|las|este|esta|estos|un|una|unos|casa|aca|aqui|hoy|manana|pasado|ahora|noche|tarde|lunes|martes|miercoles|jueves|viernes|sabado|domingo|"
                    r"verdad|nuevo|dia|que|si|favor)\b)\w+")


_VIVE_AHI = re.compile(r"\b(?:soy|vivo|estoy viviendo) (?:de|en)\b|\bmi ciudad (?:es|se llama)\b")
_falta_saber = [False]  # si le acaba de preguntar dónde vive


def _anotar_ciudad(l):
    """La próxima vez no se la pregunta de nuevo."""
    t, m = trabajo(), servicios.memoria
    contesta = _falta_saber[0] and "?" not in t.pedido and len(t.pedido.split()) < 9
    if t.origen == "charla" and (contesta or _VIVE_AHI.search(normal(t.pedido))) and lo_dijo_el_usuario(l["name"], 0.5) and m.guarda():
        suya = ", ".join(str(l[c]) for c in ("name", "admin1", "country") if l.get(c))
        if not any(l["name"] in r["texto"] for r in m.recuerdos()):
            m.recordar(f"El usuario vive en {suya}")
        _falta_saber[0] = False


def _en_que_ciudad(ciudad):
    """La que dijo; si no dijo ninguna, la suya. Cuando no la sabe, el modelo supone la capital."""
    t, m = trabajo(), servicios.memoria
    recuerdos = m.filas("SELECT texto FROM recuerdos ORDER BY confirmado DESC, id DESC") if m.recuerda() else ()
    suya = next((s[1] for s in map(_DE_DONDE_ES.search, (r["texto"] for r in recuerdos)) if s), "")
    if ciudad and (t.paso_fijo or lo_dijo_el_usuario(ciudad, 0.5) or _LUGAR.search(normal(t.pedido))):
        return suya if normal(ciudad) == normal(suya.partition(",")[0]) else ciudad  # «¿llueve en Concepción?»: el suyo
    if suya:
        return suya
    _falta_saber[0] = True
    raise MalPedido("no sé en qué ciudad vive. Pregúntaselo en vez de suponerlo; cuando te lo diga, consulta otra vez con esa")


def _cual(lugares, aclarado):
    """Hay un Concepción en cada provincia: el que aclaró o, si no aclaró nada, el más conocido de su país."""
    partes = [normal(p).strip() for p in aclarado.split(",") if p.strip()]
    if partes:
        return max(lugares, key=lambda l: sum(p in normal(" ".join(str(l.get(c) or "") for c in ("admin1", "admin2", "country"))) for p in partes))
    # «Soy de Concepción, Tucumán, no Buenos Aires», y el modelo pasó solo «Concepción».
    dijo = normal(trabajo().pedido)
    for l in lugares:
        provincia = normal(str(l.get("admin1") or ""))
        if provincia and provincia != normal(l["name"]) and re.search(rf"\b{re.escape(provincia)}\b", dijo) and not re.search(rf"\bno (?:\w+ ){{0,2}}{re.escape(provincia)}\b", dijo):
            return l
    suyo, primero = normal(equipo.idioma(servicios.ajustes["idioma"])[1]), lugares[0]
    # Londres es la de Inglaterra, aunque haya otra en Catamarca.
    return next((l for l in lugares if normal(l.get("country") or "") == suyo and (l.get("population") or 0) * 50 >= (primero.get("population") or 0)), primero)


@herramienta("Mirando el clima", "Clima actual y pronóstico de tres días. Si no nombró ninguna ciudad, es la suya.",
             "informacion", lee=True, ciudad=texto("Solo si nombró una: su nombre", largo=80, opcional=True))
def clima(ciudad=""):
    t = trabajo()
    nombre, _, aclarado = _en_que_ciudad(ciudad).partition(",")
    q = urllib.parse.urlencode({"name": nombre.strip(), "count": 20, "language": "es"})
    lugares = red.traer_json(f"https://geocoding-api.open-meteo.com/v1/search?{q}", trabajo=t).get("results")
    if not lugares:
        raise ValueError(f"no encontré la ciudad {nombre}")
    l = _cual(lugares, aclarado)
    _anotar_ciudad(l)
    q = urllib.parse.urlencode({
        "latitude": l["latitude"], "longitude": l["longitude"], "timezone": "auto", "forecast_days": 3,
        "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"})
    d = red.traer_json(f"https://api.open-meteo.com/v1/forecast?{q}", trabajo=t)
    a, dias = d["current"], d["daily"]
    filas = [f"{l['name']}, {l.get('admin1', '')}, {l.get('country', '')}. Ahora: {a['temperature_2m']:.0f} °C, "
             f"sensación {a['apparent_temperature']:.0f} °C, {_CIELO.get(a['weather_code'], 'variable')}, humedad "
             f"{a['relative_humidity_2m']} %, viento {a['wind_speed_10m']:.0f} km/h"]
    for i, nombre in enumerate(("Hoy", "Mañana", "Pasado mañana")):
        filas.append(f"{nombre}: de {dias['temperature_2m_min'][i]:.0f} a {dias['temperature_2m_max'][i]:.0f} °C, "
                     f"{_CIELO.get(dias['weather_code'][i], 'variable')}, probabilidad de lluvia "
                     f"{dias['precipitation_probability_max'][i] or 0} %")
    return Resultado("\n".join(filas), dicho=(
        f"En {l['name']} hay {a['temperature_2m']:.0f} grados y está {_CIELO.get(a['weather_code'], 'variable')}. Hoy va de "
        f"{dias['temperature_2m_min'][0]:.0f} a {dias['temperature_2m_max'][0]:.0f}, con {dias['precipitation_probability_max'][0] or 0} % "
        "de probabilidad de lluvia."))
