"""Fechas como las dice la gente: «en 20 minutos», «mañana a las 9», «el viernes 20:30»."""

import re
from datetime import date, datetime, timedelta

import idiomas
from memoria import normal

DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
MESES = ("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre "
         "diciembre").split()
UNA_SEMANA = 7 * 24 * 60  # en minutos: lo más que se le puede poner a algo que hace por su cuenta
REPETIR = ["no", "diario", "laborables", "semanal", "mensual", "anual"]
_NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
            "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "quince": 15, "veinte": 20, "treinta": 30,
            "media": .5, "medio": .5}
_UNIDADES = {"segundo": 1, "minuto": 60, "min": 60, "hora": 3600, "hs": 3600, "h": 3600,
             "dia": 86400, "semana": 604800}


_NUMERO, _UNIDAD = r"\d+(?:[.,]\d+)?|" + "|".join(_NUMEROS), "|".join(_UNIDADES)
_CORRIDA = (re.compile(r"(?P<cuanto>.+?) (?P<lado>antes|despues) del? (?P<que>.+)"),  # «una hora antes del jueves a las 15»
            re.compile(rf"(?P<que>.+?)[, ]+(?P<cuanto>(?:{_NUMERO})\s*(?:{_UNIDAD})\w*(?: y media)?) (?P<lado>antes|despues)"))
_FIESTAS = {"navidad": (25, 12), "nochebuena": (24, 12), "ano nuevo": (1, 1)}
# Es amplio a propósito: importa solo cuando no aparece nada de esto.
_ALGUN_MOMENTO = re.compile(
    r"\b\d|\ba las? (?:" + "|".join(_NUMEROS) + r"|once|doce)\b|\b(?:todos los|todas las|ni bien|al (?:rato|llegar|salir|volver|terminar|despertar\w*)|"
    r"hoy|manana|pasado|noche|tarde|tardecita|mediodia|medianoche|madrugada|temprano|ahora|luego|despues|antes|cuando|apenas|siempre|cada|diari\w+|"
    r"segundos?|minut\w+|min|horas?|hs|dias?|semanas?|finde|quincena|mes|meses|anos?|rato|ratos|ratito|"
    + "|".join([*map(normal, DIAS), *MESES, *_FIESTAS]) + r")\b")


def dia(texto, ahora=None):
    """Un día sin hora: «hoy», «1 de marzo», «25/5», «25/5/2027», «navidad». Sin año, el próximo. None si no lo es."""
    hoy, t = (ahora or datetime.now()).date(), normal(texto).strip(" .")
    if t in ("hoy", "manana", "ayer", "pasado manana"):
        return hoy + timedelta(days={"hoy": 0, "manana": 1, "ayer": -1, "pasado manana": 2}[t])
    m = re.fullmatch(r"(?:el )?(\d{1,2}|primero) de (" + "|".join(MESES) + r")(?: del? (\d{4}))?", t)
    n = re.fullmatch(r"(?:el )?(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", t)
    try:
        if m or n or t in _FIESTAS:
            d, mes = (1 if m[1] == "primero" else int(m[1]), MESES.index(m[2]) + 1) if m else (int(n[1]), int(n[2])) if n else _FIESTAS[t]
            ano = (m or n or {3: None})[3]
            este = date(int(ano or hoy.year), mes, d)
            return este if este >= hoy or ano else este.replace(year=hoy.year + 1)
        return date.fromisoformat(t) if re.fullmatch(r"\d{4}-\d\d-\d\d", t) else None
    except ValueError:
        return None


def dice_cuando(texto):
    """Si habla de algún momento, con las palabras que sea: «el jueves», «en un rato», «cuando llegue», «a las 9»."""
    return bool(_ALGUN_MOMENTO.search(normal(texto)))


def ahora_en_palabras(a=None):
    a = a or datetime.now()
    return (f"{DIAS[a.weekday()]} {a.day} de {MESES[a.month - 1]} de {a.year}, {a:%H:%M} "
            f"({a:%Y-%m-%dT%H:%M})")


def en_dia(momento):
    if isinstance(momento, str):
        momento = datetime.fromisoformat(momento)
    dias = (momento.date() - datetime.now().date()).days
    return ("hoy" if dias == 0 else "mañana" if dias == 1 else "ayer" if dias == -1 else
            f"el {DIAS[momento.weekday()]}" if 1 < dias < 7 else
            f"el {momento.day} de {MESES[momento.month - 1]}" + f" de {momento.year}" * (abs(dias) > 300))


def en_palabras(momento):
    if isinstance(momento, str):
        momento = datetime.fromisoformat(momento)
    return f"{en_dia(momento)} a las {momento:%H:%M}"


def interpretar(texto, ahora=None, repetir="no", temprano=(9, 0)):
    """Devuelve un datetime futuro, o explica por qué no puede. Si se repite, es la primera vez que toca desde ahora.
    temprano: a qué hora, si dice el día y no la hora."""
    ahora = ahora or datetime.now()
    t = normal(idiomas.fecha(texto)).strip(" .")
    momento = _corrida(t, ahora, temprano) if re.search(r"\b(antes|despues)\b", t) else _momento(t, ahora, temprano)
    if momento is None:
        raise ValueError(f"no entendí la fecha «{texto}». Usa AAAA-MM-DDTHH:MM o «en 20 minutos»")
    if repetir != "no":
        momento = datetime.fromisoformat(siguiente(momento.isoformat(), repetir, ahora))
    if momento <= ahora:
        raise ValueError(f"esa hora ya pasó: {momento:%Y-%m-%d %H:%M} es antes que ahora, {ahora:%Y-%m-%d %H:%M}")
    if momento > ahora + timedelta(days=3660):
        raise ValueError("esa fecha está demasiado lejos")
    return momento.replace(microsecond=0)


def _momento(t, ahora, temprano):
    return _iso(t, temprano) or _en_numeros(t, ahora, temprano) or _relativo(t, ahora) or _de_calendario(t, ahora, temprano)


def _en_numeros(t, ahora, temprano):
    """«5/3», «05-03 18:30», «5/3/2027»: el día y el mes."""
    m = re.fullmatch(r"(?:el )?(\d{1,2})[-/](\d{1,2})(?:[-/](\d{4}))?(?:(?: a las)?[t ]+(\d{1,2}):(\d{2}))?", t)
    if not m:
        return None
    dia, mes, hora = int(m[1]), int(m[2]), (int(m[4]), int(m[5])) if m[4] else temprano
    if mes > 12 >= dia:
        dia, mes = mes, dia
    for anio in [int(m[3])] if m[3] else range(ahora.year, ahora.year + 5):  # el 29 de febrero no está todos los años
        try:
            momento = datetime(anio, mes, dia, *hora)
        except ValueError:
            continue
        if m[3] or momento > ahora:
            return momento
    return None


def _corrida(t, ahora, temprano):
    """«Media hora antes de las 20», «el jueves a las 15, una hora antes»: la cuenta la hace el código, y no el modelo."""
    m = next(filter(None, (forma.fullmatch(t) for forma in _CORRIDA)), None)
    cuanto = _segundos(m["cuanto"]) if m else 0
    momento = _momento(re.sub(r"^(las? \d)", r"a \1", m["que"]), ahora, temprano) if cuanto else None
    return momento and momento + timedelta(seconds=cuanto if m["lado"] == "despues" else -cuanto)


def _segundos(t):
    total = sum(float(_NUMEROS.get(n) or n.replace(",", ".")) * _UNIDADES[u] for n, u in re.findall(rf"({_NUMERO})\s*({_UNIDAD})", t))
    return total + 1800 if total and re.search(r"y media\b", t) else total


def _iso(t, temprano):
    try:
        m = datetime.fromisoformat(t.upper().replace(" ", "T"))
    except ValueError:
        return None
    if m.tzinfo:
        m = m.astimezone().replace(tzinfo=None)
    return m.replace(hour=temprano[0], minute=temprano[1]) if len(t) == 10 else m


def _relativo(t, ahora):
    if not re.match(r"(en|dentro de|de aca a)\b", t):
        return None
    segundos = _segundos(t)
    return ahora + timedelta(seconds=segundos) if segundos else None


def _hora(t):
    m = (re.search(r"\b(\d{1,2})[:.h](\d{2})\b", t) or re.search(r"\b(?:a las?|tipo)\s+(\d{1,2})()\b", t)
         or re.search(r"\b(\d{1,2})()\s*(?:hs|horas|am|pm|de la)\b", t))
    if not m:
        return (12, 0) if "mediodia" in t else (0, 0) if "medianoche" in t else None
    hora, minuto = int(m[1]), int(m[2] or 0)
    if "y media" in t and not m[2]:
        minuto = 30
    if "y cuarto" in t and not m[2]:
        minuto = 15
    if re.search(r"\bpm\b|de la tarde|de la noche", t) and hora < 12:
        hora += 12
    if re.search(r"\bam\b|de la (manana|madrugada)", t) and hora == 12:
        hora = 0
    return (hora, minuto) if hora < 24 and minuto < 60 else None


def _de_calendario(t, ahora, temprano):
    sin_hora = re.sub(r"de la manana", "", t)
    dia = None
    if "pasado manana" in sin_hora:
        dia = ahora + timedelta(days=2)
    elif re.search(r"\bmanana\b", sin_hora):
        dia = ahora + timedelta(days=1)
    elif re.search(r"\b(hoy|esta (tarde|noche))\b", t):
        dia = ahora
    else:
        for n, nombre in enumerate(DIAS):
            if re.search(rf"\b{normal(nombre)}\b", t):
                dia = ahora + timedelta(days=(n - ahora.weekday()) % 7 or 7)
        m, n = (re.search(forma, t) for forma in (r"\b(\d{1,2}|primero) de (" + "|".join(MESES) + r")(?: del? (\d{4}))?", r"\b(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b"))
        if m or n:
            d, mes, ano = 1 if (m or n)[1] == "primero" else int((m or n)[1]), MESES.index(m[2]) + 1 if m else int(n[2]), (m or n)[3]
            try:
                dia = datetime(int(ano or ahora.year), mes, 28 if (d, mes, ano) == (29, 2, None) else d)
                if not ano and dia.date() < ahora.date():
                    dia = dia.replace(year=dia.year + 1)
            except ValueError:
                return None
        elif n := re.search(r"\b(?:el|dia|" + "|".join(map(normal, DIAS)) + r") (\d{1,2})\b(?!\s*(?:hs?\b|horas|[ap]m\b|de la|y (?:media|cuarto)|[:./]\d))", t):
            suelto = _ese_numero(int(n[1]), ahora)  # «el 14», «el jueves 7»
            if suelto and (dia is None or suelto.weekday() == dia.weekday()):
                dia = suelto
    hora = _hora(t)
    if hora is None:
        if dia is None:
            return None
        hora = (20, 0) if "noche" in t else (16, 0) if "tarde" in t else temprano
    momento = (dia or ahora).replace(hour=hora[0], minute=hora[1], second=0, microsecond=0)
    if dia is None and momento <= ahora:
        momento += timedelta(days=1)  # «a las 8», dicho a las 10, es mañana
    return momento


def _ese_numero(d, ahora):
    """El próximo día del mes con ese número."""
    mes = ahora.replace(day=1)
    for _ in range(12):
        try:
            if mes.replace(day=d).date() >= ahora.date():
                return mes.replace(day=d)
        except ValueError:
            pass  # ese mes no lo tiene
        mes = (mes + timedelta(days=32)).replace(day=1)
    return None


def siguiente(cuando, repetir, ahora=None):
    """La próxima vez de algo que se repite, siempre en el futuro."""
    ahora = ahora or datetime.now()
    momento, dia_original = datetime.fromisoformat(cuando), None
    if repetir == "no":
        return None
    while momento <= ahora or (repetir == "laborables" and momento.weekday() > 4):
        if repetir == "semanal":
            momento += timedelta(days=7)
        elif repetir in ("mensual", "anual"):
            dia_original = dia_original or momento.day
            mes = momento.month % 12 + 1 if repetir == "mensual" else momento.month
            ano = momento.year + (momento.month == 12 or repetir == "anual")
            for dia in range(dia_original, 0, -1):  # el 31 pasa al último día si el mes es corto
                try:
                    momento = momento.replace(year=ano, month=mes, day=dia)
                    break
                except ValueError:
                    continue
        else:
            momento += timedelta(days=1)
    return momento.isoformat(timespec="seconds")
