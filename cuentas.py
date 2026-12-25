"""Cuentas con números, horarios y fechas: «21% de 4500», «22:00 - 1h30m - 25 min», «1 de marzo - hoy»."""

import ast
import operator
import re
from datetime import date, datetime, timedelta

from fechas import DIAS, MESES, dia
from memoria import normal

_OPERACIONES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
                ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg}
_PALABRAS = [(r"\bmultiplicado por\b|×|(?<=[\d)])\s*x\s*(?=[\d(])", "*"), (r"\bdividido( (por|entre|en))?\b|÷", "/"), (r"\bpor ciento\b", "%"),
             (r"\bpor\b", "*"), (r"\bmas\b", "+"), (r"\bmenos\b|−|–", "-"), (r"\^", "**"), (r"\bal cuadrado\b", "**2")]
_UNIDADES = {"semana": 604800, "dia": 86400, "hora": 3600, "hs": 3600, "h": 3600, "minuto": 60, "min": 60, "m": 60, "segundo": 1, "seg": 1, "s": 1}
_CUANTO = r"\d+(?:[.,]\d+)?\s*(?:semanas?|dias?|horas?|hs|h|minutos?|min|m|segundos?|seg|s)(?![a-z])"
_FECHA = (r"\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{4}|(?:el )?(?:\d{1,2}|primero) de (?:" + "|".join(MESES) + r")(?: del? \d{4})?|"
          r"\bhoy\b|\bmanana\b|\bayer\b|\bnavidad\b|\bnochebuena\b|\bano nuevo\b")
_PIEZAS = re.compile(
    rf"(?P<momento>\d{{4}}-\d\d-\d\d[t ]\d\d:\d\d|\bahora\b)|(?P<fecha>{_FECHA})|(?P<hora>\d{{1,2}}:\d\d)(?:\s*(?P<mitad>am|pm)\b)?|"
    rf"(?P<cuanto>{_CUANTO}(?:[\s,]*(?:y\s+)?{_CUANTO})*(?P<suelto>\d+(?![\d:./%]))?(?P<media>\s+y media\b)?)|(?P<numero>\d[\d.,]*\d|\d)|"
    r"(?P<signo>\*\*|[-+*/%()])|(?P<de>\bde\b)")


class _Hora(timedelta):
    """Una hora del día, contada desde la medianoche."""


def resolver(cuenta, ahora=None):
    """El resultado, escrito: «391», «20:05», «69 días». ValueError explicado si no se puede."""
    return en_texto(_calcular(cuenta, ahora or datetime.now()))


def _calcular(cuenta, ahora):
    t = normal(cuenta).strip(" =¿?")
    m = re.fullmatch(r"(?:los )?(?:dias|diferencia|tiempo)? ?(?:que hay )?(?:entre|desde|de) (.+) (?:y|hasta|a) (.+)", t)
    t = f"({m[2]}) - ({m[1]})" if m else t
    for patron, signo in _PALABRAS:
        t = re.sub(patron, f" {signo} ", t)
    valores, escrita, fin = {}, "", 0
    for m in _PIEZAS.finditer(t):
        if t[fin:m.start()].strip():
            break
        fin = m.end()
        if m["signo"]:
            # «21%» es una parte de cien, salvo que le siga un número: ahí es el resto de dividir.
            parte = m[0] == "%" and not re.match(r"\s*[\d(]", t[fin:])
            escrita += "/100" if parte else m[0]
        elif m["de"]:
            escrita += "*" if escrita.endswith("/100") else "¿"  # solo tiene sentido en «21% de 4500»
        else:
            nombre = f"v{len(valores)}"
            valores[nombre] = _leer(m, ahora)
            escrita += f" {nombre} "
    if t[fin:].strip() or not valores:
        raise ValueError("no entendí esa cuenta. Escríbela así: (12+3)*0.21, 22:00 - 1h30m - 25min, o 1 de marzo - hoy")
    try:
        return _valor(ast.parse(escrita.strip(), mode="eval").body, valores)
    except SyntaxError:
        raise ValueError("no entendí esa cuenta. Escríbela así: (12+3)*0.21, 22:00 - 1h30m - 25min, o 1 de marzo - hoy") from None
    except ZeroDivisionError:
        raise ValueError("no se puede dividir por cero") from None
    except OverflowError:
        raise ValueError("ese resultado es demasiado grande") from None


def _leer(m, ahora):
    if m["numero"]:
        return _numero(m["numero"])
    if m["momento"]:
        return ahora.replace(second=0, microsecond=0) if m["momento"] == "ahora" else datetime.fromisoformat(m["momento"].upper().replace(" ", "T"))
    if m["fecha"]:
        d = dia(m["fecha"], ahora)
        if not d:
            raise ValueError(f"esa fecha no existe: {m['fecha']}")
        return d
    if m["hora"]:
        horas, minutos = map(int, m["hora"].split(":"))
        horas += 12 if m["mitad"] == "pm" and horas < 12 else -12 if m["mitad"] == "am" and horas == 12 else 0
        if horas > 24 or minutos > 59:
            raise ValueError(f"esa hora no existe: {m['hora']}")
        return _Hora(hours=horas, minutes=minutos)
    segundos = [(float(n.replace(",", ".")), next(s for u, s in _UNIDADES.items() if re.fullmatch(u + "s?", unidad)))
                for n, unidad in re.findall(r"(\d+(?:[.,]\d+)?)\s*([a-z]+)", m["cuanto"].removesuffix("y media"))]
    total = sum(n * s for n, s in segundos)
    total += float(m["suelto"]) * 60 if m["suelto"] else 0       # «1h30»
    return timedelta(seconds=total + (segundos[-1][1] / 2 if m["media"] else 0))


def _numero(texto):
    """1500, 1.5 o 1,5. «1.500» podría ser mil quinientos o uno y medio: no se adivina."""
    if re.fullmatch(r"[1-9]\d{0,2}([.,]\d{3})+", texto):
        junto = re.sub(r"\D", "", texto)
        if len(texto) - len(junto) == 1:
            raise ValueError(f"«{texto}» se puede leer de dos formas. Escríbelo sin puntos de miles: {junto}")
        return int(junto)
    try:
        return int(texto) if texto.isdigit() else float(texto.replace(",", "."))
    except ValueError:
        raise ValueError(f"no entendí el número «{texto}»") from None


def _valor(nodo, valores):
    if isinstance(nodo, ast.Name):
        return valores[nodo.id]
    if isinstance(nodo, ast.Constant) and type(nodo.value) is int:
        return nodo.value  # el 100 de los porcentajes y el 2 de los cuadrados
    if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in _OPERACIONES:
        return -_valor(nodo.operand, valores)
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERACIONES:
        a, b = _valor(nodo.left, valores), _valor(nodo.right, valores)
        if isinstance(nodo.op, ast.Pow) and all(type(x) in (int, float) for x in (a, b)) and (abs(a) > 1e6 or abs(b) > 100):
            raise ValueError("ese número es demasiado grande")
        try:
            return _operar(type(nodo.op), a, b)
        except TypeError:
            raise ValueError("esas dos cosas no se pueden combinar así") from None
    raise ValueError("solo sé sumar, restar, multiplicar, dividir y elevar")


def _operar(op, a, b):
    suma, resta = op is ast.Add, op is ast.Sub
    if suma and isinstance(b, _Hora) and not isinstance(a, date):
        a, b = b, a
    if not (suma or resta) and (isinstance(a, _Hora) or isinstance(b, _Hora)):
        raise TypeError
    if isinstance(a, _Hora) and isinstance(b, timedelta) and (suma or resta):
        if isinstance(b, _Hora):  # de las 22:00 a las 6:00 van ocho horas; «1:30 + 0:45» son duraciones
            return timedelta(seconds=(a.total_seconds() - b.total_seconds()) % 86400 if resta else a.total_seconds() + b.total_seconds())
        return _Hora(seconds=(a.total_seconds() + (b if suma else -b).total_seconds()) % 86400)
    if isinstance(a, date) and isinstance(b, date) and isinstance(a, datetime) != isinstance(b, datetime):
        a, b = (x if isinstance(x, datetime) else datetime(x.year, x.month, x.day) for x in (a, b))
    if isinstance(a, date) and not isinstance(a, datetime) and isinstance(b, timedelta) and b.seconds:
        a = datetime(a.year, a.month, a.day)
    if isinstance(a, date) and type(b) in (int, float):
        b = timedelta(days=b)  # «hoy + 45» son días
    return _OPERACIONES[op](a, b)


# ---------- Cómo se dice ----------

def en_texto(x):
    if isinstance(x, _Hora):
        minutos = round(x.total_seconds() / 60)
        return f"{minutos // 60 % 24:02}:{minutos % 60:02}"
    if isinstance(x, timedelta):
        return duracion(x)
    if isinstance(x, date):
        return f"{DIAS[x.weekday()]} {x.day} de {MESES[x.month - 1]} de {x.year}" + (f" a las {x:%H:%M}" if isinstance(x, datetime) else "")
    if isinstance(x, complex):
        raise ValueError("eso no tiene un resultado real")
    x = round(x, 6)
    return str(int(x) if x == int(x) else x)


def duracion(x):
    """«2 horas y 5 minutos», «69 días»."""
    segundos = round(abs(x.total_seconds()))
    partes, dias = [], segundos // 86400
    for nombre, n in (("día", dias), ("hora", segundos // 3600 % 24), ("minuto", segundos // 60 % 60), ("segundo", segundos % 60)):
        if n and not (nombre == "segundo" and segundos >= 3600):
            partes.append(f"{n} {nombre}{'s' * (n != 1)}")
    dicho = " y ".join(filter(None, [", ".join(partes[:-1]), partes[-1]])) if partes else "0 días" if not segundos else "menos de un segundo"
    return ("menos " if x.total_seconds() < 0 else "") + dicho


def _como_se_escribe(texto):
    """Un número, como se escribe en la Argentina: 388.000 o 0,5."""
    if not re.fullmatch(r"-?\d+(\.\d+)?", texto):
        return texto
    entero, _, decimales = texto.partition(".")
    return (f"{int(entero):,}".replace(",", ".") if len(entero.strip("-")) > 4 else entero) + (f",{decimales}" if decimales else "")


# ---------- Preguntas que se contestan sin pensar ----------

_PEDIR = r"(?:(?:me )?(?:podes |puedes )?(?:decir(?:me)?|decis|decime|dime|calcula(?:r|me)?|saca(?:me)?|resolve(?:me)?) )?(?:la cuenta |cuentas? )?"
_CUENTA = re.compile(_PEDIR + r"(?:cuanto (?:es|da|son|seria|hace) )?(?:el |la )?(?P<c>[\d(][\d\s.,()+\-*/x×÷^%]*(?:(?:mas|menos|por(?: ciento)?|multiplicado por|"
                     r"dividido(?: (?:por|entre|en))?|de|al cuadrado)[\d\s.,()+\-*/x×÷^%]*)*)")
_FALTA = re.compile(_PEDIR + rf"cuant[oa]s? (?:dias )?(?:falta|faltan|queda|quedan)(?: en dias)? (?:para|hasta) (?:(?P<d>{_FECHA})|las? (?P<h>\d{{1,2}}(?::\d\d)?)(?: hs)?)(?:,? en dias)?")
_QUE_DIA = re.compile(_PEDIR + rf"que dia (?:de la semana )?(?:es|cae|va a ser|fue|sera) (?P<d>{_FECHA})")


def al_instante(texto, ahora=None):
    """La respuesta, si es una cuenta o una fecha y se entiende sin dudas. Si no, None: que la piense el modelo."""
    ahora = ahora or datetime.now()
    t = " ".join(re.sub(r"[¿?¡!:;]+(?=\s|$)|^[¿¡\s]+", " ", normal(texto)).split()).rstrip(" .,=")
    try:
        if m := _FALTA.fullmatch(t):
            if m["h"]:
                hora = _calcular(m["h"] if ":" in m["h"] else m["h"] + ":00", ahora)
                falta = duracion(_operar(ast.Sub, hora, _Hora(hours=ahora.hour, minutes=ahora.minute)))
                return f"Falta{'' if falta.startswith('1 ') else 'n'} {falta}."
            dias = (dia(m["d"], ahora) - ahora.date()).days
            return f"Falta{'n' * (dias != 1)} {dias} día{'s' * (dias != 1)}." if dias > 0 else "Es hoy." if not dias else None
        if m := _QUE_DIA.fullmatch(t):
            d = dia(m["d"], ahora)
            return f"El {d.day} de {MESES[d.month - 1]}{f' de {d.year}' * (d.year != ahora.year)} cae {DIAS[d.weekday()]}."
        m = _CUENTA.fullmatch(t)
        if m and re.search(r"[\d)]\s*([-+*/x×÷^%]|mas|menos|por|multiplicado|dividido|al cuadrado)", m["c"]) and not _es_otra_cosa(m["c"]):
            sin_miles = re.sub(r"(?<![\d.,])[1-9]\d{0,2}(?:\.\d{3})+(?![\d,.])", lambda n: n[0].replace(".", ""), m["c"])
            return f"Da {_como_se_escribe(en_texto(_calcular(sin_miles, ahora)))}."
    except (ValueError, TypeError, AttributeError):
        pass
    return None


def _es_otra_cosa(t):
    """«24/7», «11-4567-8901», «2026-12-22» y «50%» no son cuentas."""
    return re.fullmatch(r"\d+([-/])\d+(\1\d+)*|[\d.,\s]+(%|por ciento)", t.strip()) is not None
