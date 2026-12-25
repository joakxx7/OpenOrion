"""Gráficos y diagramas simples: ORION los dibuja, los muestra en la charla y los deja en Imágenes.

El modelo dice qué va, y el dibujo lo hace el programa: así las medidas son exactas y se ven siempre bien.
"""

import base64
import math
import re
from html import escape

from herramientas import archivos as de_archivos
from herramientas.base import MalPedido, Resultado, herramienta, lista, servicios, texto, trabajo
from memoria import normal
from windows import carpetas

# Los seis colores, en este orden, se distinguen entre sí también con daltonismo, sobre cada fondo.
_TEMAS = {
    "oscuro": dict(fondo="#140a0c", caja="#211214", tinta="#f7eeee", suave="#bba6a6", linea="#3a2125", ojo="#ffc53d",
                   colores=("#e5484d", "#3f8fd6", "#d28e05", "#00a888", "#9887ef", "#e24d8b")),
    "claro": dict(fondo="#ffffff", caja="#fbf4f4", tinta="#1f1416", suave="#6d5a5c", linea="#e3d8d9", ojo="#b26a00",
                  colores=("#d92f3a", "#257de0", "#e09a00", "#00a07f", "#6a4ce2", "#e0609a"))}
_LETRA = '"Segoe UI", system-ui, sans-serif'
_ANCHO, _ALTO = 1000, 600


def _t(x, y, dicho, tamano=16, color="tinta", ancla="start", peso=400, mas=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{tamano}" fill="{{{color}}}" text-anchor="{ancla}" font-weight="{peso}"{mas}>{_seguro(dicho)}</text>'


def _seguro(dicho):
    return escape(str(dicho)).replace("{", "&#123;").replace("}", "&#125;")  # las llaves son para los colores del tema


def _hoja(partes, titulo, tema, ancho=_ANCHO, alto=_ALTO, bajada="", pie=""):
    colores = _TEMAS[tema]
    renglones = _renglones(titulo, 62)[:2]
    encima = [_t(36, 48 + 30 * n, x, 24, peso=600) for n, x in enumerate(renglones)]
    if bajada:
        encima.append(_t(36, 48 + 30 * len(renglones) - 4, bajada, 15, "suave"))
    if pie:
        encima.append(_t(36, alto - 16, pie, 13, "suave"))
    cuerpo = "".join([f'<rect width="{ancho}" height="{alto}" fill="{{fondo}}"/>', *encima, *partes])
    for nombre, valor in colores.items():
        if nombre != "colores":
            cuerpo = cuerpo.replace(f"{{{nombre}}}", valor)
    for n, c in enumerate(colores["colores"]):
        cuerpo = cuerpo.replace(f"{{c{n}}}", c)
    return (f"<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 {ancho} {alto}\" width=\"{ancho}\" height=\"{alto}\" font-family='{_LETRA}' role=\"img\" "
            f'aria-label="{_seguro(titulo)}">{cuerpo}</svg>')


def _renglones(dicho, letras):
    salida = [""]
    for palabra in str(dicho).split():
        if len(salida[-1]) + len(palabra) + 1 > letras and salida[-1]:
            salida.append("")
        salida[-1] = f"{salida[-1]} {palabra}".strip()
        while len(salida[-1]) > letras:
            salida[-1:] = [salida[-1][:letras - 1] + "-", salida[-1][letras - 1:]]
    return salida


def _corta(dicho, letras):
    return dicho if len(dicho) <= letras else dicho[:letras - 1].rstrip() + "…"


# ---------- Los datos ----------

def leer_numero(dicho):
    """«1.234,5», «$ 1.500», «12 %» y «-3.5». None si no hay un número."""
    m = re.search(r"-?\d[\d.,]*", re.sub(r"(?<=\d)[\xa0\u202f](?=\d{3})", "", dicho).replace("−", "-"))
    if not m:
        return None
    n = m[0].rstrip(".,")
    ultimo = max(n.rfind("."), n.rfind(","))
    if "." in n and "," in n:
        n = re.sub(r"[.,]", "", n[:ultimo]) + "." + n[ultimo + 1:]
    elif ultimo >= 0:
        miles = re.fullmatch(r"-?[1-9]\d{0,2}(?:[.,]\d{3})+", n)
        n = re.sub(r"[.,]", "", n) if miles else n.replace(",", ".")
    try:
        return float(n)
    except ValueError:
        return None


def en_numero(x, decimales=None):
    """Como se escribe acá: 1.234,5."""
    if decimales is None:
        decimales = 0 if abs(x) >= 10_000 else 2 if abs(x) >= .1 or not x else min(9, 1 - math.floor(math.log10(abs(x))))
    dicho = f"{x:,.{decimales}f}"
    return (dicho.rstrip("0").rstrip(".") if "." in dicho else dicho).replace(",", "_").replace(".", ",").replace("_", ".")


def _puntos(datos, series):
    filas = []
    for d in datos:
        nombre, _, valores = str(d).rpartition(":")
        partes = re.split(r"\s*[;|]\s*|,\s+", valores.strip())
        if len(partes) == 1 and len(series) > 1:
            partes = valores.split(",")
        numeros = [leer_numero(x) for x in partes]
        if not nombre.strip() or None in numeros:
            raise MalPedido(f"no entiendo el dato «{d}». Escribe cada uno como «Enero: 120», o «Enero: 120; 90» si hay dos series")
        filas.append((nombre.strip(), numeros))
    cuantas = {len(v) for _, v in filas}
    if len(cuantas) != 1 or series and cuantas != {len(series)}:
        raise MalPedido("todos los datos tienen que traer la misma cantidad de números, uno por cada serie")
    return filas


def _salen_de_algo(filas):
    """Si los números los dijo el usuario o salieron de algo que se miró. Si no, son inventados."""
    t = trabajo()
    if t.origen != "charla" or t.paso_fijo:
        return True
    visto = " ".join([t.pedido, *servicios.memoria.dicho_por_el_usuario(8), *(h.texto for h in t.acciones if h.ok)])
    hay = {leer_numero(x) for x in re.findall(r"\d[\d.,]*", visto)}
    numeros = [v for _, valores in filas for v in valores]
    return sum(any(h is not None and math.isclose(v, h, rel_tol=.006, abs_tol=.006) for h in hay) for v in numeros) >= len(numeros) / 2


_DE_MENTIRA = re.compile(r"\b(?:ejemplo|invent\w*|al azar|cualquiera|ficticio\w*|de prueba|de mentira|simulad\w*)\b")


def _escala(menor, mayor):
    """Un tope redondo y cada cuánto va una línea."""
    menor, mayor = min(0, menor), max(0, mayor)
    paso = 10 ** math.floor(math.log10((mayor - menor) or 1))
    paso *= next(m for m in (.2, .25, .5, 1, 2, 2.5) if (mayor - menor) / (paso * m) <= 6)
    return math.floor(menor / paso + 1e-9) * paso, math.ceil(mayor / paso - 1e-9) * paso, paso


# ---------- Cada tipo de gráfico ----------

def _leyenda(series, y):
    x, partes = 36, []
    for n, s in enumerate(series):
        partes.append(f'<circle cx="{x + 6}" cy="{y - 5}" r="6" fill="{{c{n}}}"/>' + _t(x + 18, y, s, 15, "suave"))
        x += 44 + 8.2 * len(s)
    return partes


def _punta(x, y, ancho, alto, r=4):
    """Una barra apoyada en su base, con la punta redondeada. alto negativo: hacia abajo."""
    r = min(r, ancho / 2, abs(alto))
    s = 1 if alto >= 0 else -1
    return f"M{x:.1f} {y:.1f}V{y - alto + s * r:.1f}q0 {-s * r:.1f} {r:.1f} {-s * r:.1f}H{x + ancho - r:.1f}q{r:.1f} 0 {r:.1f} {s * r:.1f}V{y:.1f}Z"


def _barras(filas, series, unidad, arriba):
    izquierda, derecha, abajo = 84, _ANCHO - 36, _ALTO - 74
    todos = [v for _, valores in filas for v in valores]
    piso, techo, paso = _escala(min(todos), max(todos))
    lugar = lambda v: abajo - (v - piso) / (techo - piso) * (abajo - arriba)
    banda = (derecha - izquierda) / len(filas)
    grupo = min(banda * .72, 46 * len(series or [0]))
    una, directas, partes = grupo / len(filas[0][1]), len(todos) <= 14, []
    for n in range(round((techo - piso) / paso) + 1):
        v = piso + n * paso
        partes.append(f'<line x1="{izquierda}" x2="{derecha}" y1="{lugar(v):.1f}" y2="{lugar(v):.1f}" stroke="{{linea}}" stroke-width="{1.6 if abs(v) < paso / 1e6 else 1}"/>'
                      + _t(izquierda - 12, lugar(v) + 5, en_numero(v), 14, "suave", "end"))
    letras = max(6, int(banda / 8))
    for i, (nombre, valores) in enumerate(filas):
        x = izquierda + banda * i + (banda - grupo) / 2
        for n, v in enumerate(valores):
            partes.append(f'<path d="{_punta(x + una * n + 1, lugar(0), max(2, una - 2), lugar(0) - lugar(v))}" fill="{{c{n}}}"/>')
            if directas:
                partes.append(_t(x + una * (n + .5), lugar(v) + (-8 if v >= 0 else 20), en_numero(v), 14, ancla="middle", peso=600))
        for k, r in enumerate(_renglones(nombre, letras)[:2]):
            partes.append(_t(izquierda + banda * (i + .5), abajo + 24 + 17 * k, _corta(r, letras), 14, "suave", "middle"))
    return partes


def _acostadas(filas, unidad, arriba):
    """Con nombres largos o muchas barras se leen mejor acostadas."""
    izquierda = min(330, 46 + 8 * max(len(_corta(n, 34)) for n, _ in filas))
    derecha, alto = _ANCHO - 110, min(44, (_ALTO - 40 - arriba) / len(filas))
    mayor = max(max(v[0] for _, v in filas), 1e-9)
    partes = []
    for i, (nombre, (v,)) in enumerate(filas):
        y, largo = arriba + alto * i + alto / 2, max(0, v) / mayor * (derecha - izquierda)
        grueso = min(20, alto * .6)
        r = min(4, largo, grueso / 2)
        partes.append(_t(izquierda - 12, y + 5, _corta(nombre, 34), 14, "suave", "end"))
        partes.append(f'<path d="M{izquierda} {y - grueso / 2:.1f}h{largo - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}v{grueso - 2 * r:.1f}q0 {r:.1f} {-r:.1f} {r:.1f}h{r - largo:.1f}z" fill="{{c0}}"/>')
        partes.append(_t(izquierda + largo + 10, y + 5, en_numero(v), 14, peso=600))
    return partes


def _lineas(filas, series, unidad, arriba):
    izquierda, abajo = 84, _ALTO - 60
    derecha = _ANCHO - (40 if len(series) < 2 else 50 + 8 * max(len(_corta(s, 16)) for s in series))
    todos = [v for _, valores in filas for v in valores]
    piso, techo, paso = _escala(min(todos), max(todos))
    x = lambda i: izquierda + (derecha - izquierda) * (i / (len(filas) - 1) if len(filas) > 1 else .5)
    y = lambda v: abajo - (v - piso) / (techo - piso) * (abajo - arriba)
    partes = []
    for n in range(round((techo - piso) / paso) + 1):
        v = piso + n * paso
        partes.append(f'<line x1="{izquierda}" x2="{derecha}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{{linea}}"/>' + _t(izquierda - 12, y(v) + 5, en_numero(v), 14, "suave", "end"))
    cada = max(1, math.ceil(len(filas) / 10))
    for i, (nombre, _) in enumerate(filas):
        if i % cada == 0:
            partes.append(_t(x(i), abajo + 26, _corta(nombre, 12), 14, "suave", "middle"))
    puntas = []
    for n in range(len(filas[0][1])):
        puntos = [(x(i), y(valores[n])) for i, (_, valores) in enumerate(filas)]
        partes.append(f'<polyline points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in puntos)}" fill="none" stroke="{{c{n}}}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>')
        for i, (a, b) in enumerate(puntos):
            if len(filas) <= 24 or i == len(puntos) - 1:
                partes.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4.5" fill="{{c{n}}}" stroke="{{fondo}}" stroke-width="2"/>')
        puntas.append((puntos[-1][1], n))
    if len(series) < 2:
        cuales = {0, len(filas) - 1, max(range(len(filas)), key=lambda i: filas[i][1][0])} if len(filas) > 14 else range(len(filas))
        partes += [_t(x(i), y(filas[i][1][0]) - 13, en_numero(filas[i][1][0]), 14, ancla="middle", peso=600) for i in cuales]
    else:  # el nombre al final de cada línea, sin que se pisen
        antes = -99
        for b, n in sorted(puntas):
            antes = max(b, antes + 19)
            partes.append(_t(derecha + 14, antes + 5, f"{_corta(series[n], 16)}", 14, peso=600))
    return partes


def _torta(filas, unidad, arriba):
    filas = sorted(((n, v[0]) for n, v in filas), key=lambda x: -x[1])
    if filas[-1][1] < 0:
        raise ValueError("una torta no puede tener números negativos: pide barras")
    if len(filas) > 6:
        filas = filas[:5] + [("Otros", sum(v for _, v in filas[5:]))]
    total = sum(v for _, v in filas) or 1
    ya_son_partes = unidad.strip().lower() in ("%", "por ciento", "porcentaje") and abs(total - 100) < 1
    cx, cy, r = 290, arriba + (_ALTO - 40 - arriba) / 2, min(200, (_ALTO - 60 - arriba) / 2)
    partes, angulo = [], -math.pi / 2
    for n, (_, v) in enumerate(filas):
        hasta = angulo + v / total * 2 * math.pi
        a, b = ((cx + r * math.cos(k), cy + r * math.sin(k)) for k in (angulo, hasta))
        if v == total:
            partes.append(f'<circle cx="{cx}" cy="{cy:.1f}" r="{r:.1f}" fill="{{c{n}}}"/>')
        elif v:
            partes.append(f'<path d="M{cx} {cy:.1f}L{a[0]:.1f} {a[1]:.1f}A{r:.1f} {r:.1f} 0 {int(hasta - angulo > math.pi)} 1 {b[0]:.1f} {b[1]:.1f}Z" fill="{{c{n}}}" stroke="{{fondo}}" stroke-width="3"/>')
        angulo = hasta
    alto = min(52, (_ALTO - 60 - arriba) / len(filas))
    for n, (nombre, v) in enumerate(filas):
        y = cy - alto * len(filas) / 2 + alto * (n + .5)
        partes.append(f'<circle cx="560" cy="{y:.1f}" r="8" fill="{{c{n}}}"/>' + _t(580, y + 6, _corta(nombre, 26), 17)
                      + ("" if ya_son_partes else _t(_ANCHO - 130, y + 6, en_numero(v), 16, "suave", "end")) + _t(_ANCHO - 40, y + 6, f"{en_numero(v / total * 100, 1)} %", 17, ancla="end", peso=600))
    return partes


@herramienta("Dibujando el gráfico «{titulo}»",
             "Dibuja un gráfico de barras, de líneas (algo que cambia con el tiempo) o de torta (las partes de un total) con números que ya tienes, lo muestra y lo guarda en "
             "Imágenes. Los números salen de lo que dijo el usuario o de lo que averiguaste, nunca los inventes: si faltan, búscalos antes.", "ordenar",
             titulo=texto("De qué es, corto", largo=120), datos=lista("Cada dato, como «Enero: 120». Con dos series, «Enero: 120; 90»", 60),
             tipo=texto("Qué forma", ["barras", "lineas", "torta"]), series=lista("Con más de una serie, cómo se llama cada una", 6, opcional=True),
             unidad=texto("En qué se mide: pesos, °C, personas", largo=40, opcional=True), fondo=texto("Claro si es para imprimir o pegar en un documento", list(_TEMAS), opcional=True))
def hacer_grafico(titulo, datos, tipo, series=(), unidad="", fondo="oscuro"):
    filas = _puntos(datos, series)
    if len(filas) < 2:
        raise MalPedido("con un solo dato no hay nada que comparar: pide o busca los demás")
    de_mentira = bool(_DE_MENTIRA.search(normal(trabajo().pedido)))
    if not de_mentira and not _salen_de_algo(filas):
        raise MalPedido("esos números no los dijo el usuario ni salen de nada que hayas mirado. Búscalos con buscar_internet, o pregúntaselos")
    if tipo == "torta" and len(filas[0][1]) > 1:
        raise MalPedido("la torta es para una sola serie: usa barras")
    bajada = f"En {unidad}" if unidad else ""
    arriba, alto = 48 + 30 * len(_renglones(titulo, 62)[:2]) + (24 if bajada else 0) + (30 if len(series) > 1 else 0), _ALTO
    if tipo == "torta":
        partes = _torta(filas, unidad, arriba)
    elif tipo == "lineas":
        partes = _lineas(filas, series, unidad, arriba + 14)
    elif len(filas[0][1]) == 1 and min(v[0] for _, v in filas) >= 0 and (len(filas) > 9 or max(len(n) for n, _ in filas) > 26):
        partes, alto = _acostadas(filas, unidad, arriba), min(_ALTO, arriba + 44 * len(filas) + 40)
    else:
        partes = _barras(filas, series, unidad, arriba + 14)
    if len(series) > 1:
        partes += _leyenda(series, arriba - 6)
    return _guardar(_hoja(partes, titulo, fondo, alto=alto, bajada=bajada, pie="Datos inventados, de ejemplo" if de_mentira else ""), titulo, "Gráfico", "; ".join(f"{n}: {', '.join(map(en_numero, v))}" for n, v in filas[:12]))


# ---------- Diagramas ----------

_FLECHA = re.compile(r"\s*(?:-+>|→|=+>|⇒|➜)\s*")
_CAJA, _ENTRE, _BAJA = 210, 44, 64


def _leer_flechas(conexiones):
    nodos, flechas = {}, []
    for c in conexiones:
        partes = [x.strip() for x in _FLECHA.split(c)]
        if len(partes) < 2 or not all(partes):
            raise MalPedido(f"no entiendo «{c}». Escribe cada flecha como «Pedido -> Cocina», o «¿Hay stock? -> Enviar: sí»")
        ultimo, sep, dicho = partes[-1].rpartition(": ")
        if sep and ultimo:
            partes[-1] = ultimo.strip()
        claves = [normal(x) for x in partes]
        for k, x in zip(claves, partes):
            nodos.setdefault(k, x)
        for n, (a, b) in enumerate(zip(claves, claves[1:])):
            if a != b and (a, b) not in [f[:2] for f in flechas]:
                flechas.append((a, b, dicho.strip() if sep and ultimo and n == len(claves) - 2 else ""))
    return nodos, flechas


def _sin_vueltas(nodos, flechas):
    """Separa las que vuelven a un paso anterior: esas van por el costado."""
    salen, vueltas, vistos, camino = {n: [f for f in flechas if f[0] == n] for n in nodos}, [], set(), set()

    def seguir(n):
        vistos.add(n)
        camino.add(n)
        for f in salen[n]:
            if f[1] in camino:
                vueltas.append(f)
            elif f[1] not in vistos:
                seguir(f[1])
        camino.discard(n)
    llegan = {f[1] for f in flechas}
    for n in sorted(nodos, key=lambda n: n in llegan):  # sorted respeta el orden en que aparecieron
        if n not in vistos:
            seguir(n)
    return [f for f in flechas if f not in vueltas], vueltas


def _capas(nodos, flechas):
    """En qué renglón va cada uno, con lugares de paso para las flechas largas, ordenados para que se crucen lo menos posible."""
    nivel = dict.fromkeys(nodos, 0)
    for _ in nodos:
        for a, b, _ in flechas:
            nivel[b] = max(nivel[b], nivel[a] + 1)
    capas, tramos = [[] for _ in range(max(nivel.values()) + 1)], []
    for n in nodos:
        capas[nivel[n]].append(n)
    for k, (a, b, _) in enumerate(flechas):
        camino = [a, *((k, i) for i in range(nivel[a] + 1, nivel[b])), b]
        for paso in camino[1:-1]:
            capas[paso[1]].append(paso)
        tramos.append(camino)
    pares = [p for c in tramos for p in zip(c, c[1:])]
    for vuelta in range(6):
        for i in (range(1, len(capas)) if vuelta % 2 == 0 else range(len(capas) - 2, -1, -1)):
            vecina = {n: k for k, n in enumerate(capas[i - 1 if vuelta % 2 == 0 else i + 1])}
            donde = {}
            for n in capas[i]:
                suyos = [vecina[x] for a, b in pares for x, y in ((a, b), (b, a)) if y == n and x in vecina]
                donde[n] = sum(suyos) / len(suyos) if suyos else capas[i].index(n)
            capas[i].sort(key=donde.get)
    return capas, tramos


@herramienta("Dibujando el diagrama «{titulo}»",
             "Dibuja un diagrama de flujo, un organigrama o un mapa conceptual: cajas unidas por flechas. Lo muestra y lo guarda en Imágenes.", "ordenar",
             titulo=texto("De qué es, corto", largo=120),
             conexiones=lista("Cada flecha, como «Pedido -> Cocina». Una pregunta con dos salidas: «¿Hay stock? -> Enviar: sí» y «¿Hay stock? -> Avisar: no»", 60),
             fondo=texto("Claro si es para imprimir o pegar en un documento", list(_TEMAS), opcional=True))
def hacer_diagrama(titulo, conexiones, fondo="oscuro"):
    nodos, todas = _leer_flechas(conexiones)
    flechas, vueltas = _sin_vueltas(nodos, todas)
    capas, tramos = _capas(nodos, flechas)
    renglones = {n: [_corta(r, 26) for r in _renglones(x, 25)[:4]] for n, x in nodos.items()}
    ancho_de = lambda n: _CAJA if n in nodos else 26
    alto_de = lambda n: 26 + 20 * len(renglones[n]) if n in nodos else 0
    mayor = max(sum(map(ancho_de, c)) + _ENTRE * (len(c) - 1) for c in capas)
    ancho = max(560, mayor + 96 + 46 * bool(vueltas) + 18 * len(vueltas))
    lugar, y = {}, 48 + 30 * len(_renglones(titulo, 62)[:2])
    for capa in capas:
        alto = max(map(alto_de, capa))
        x = (ancho - 46 * bool(vueltas) - sum(map(ancho_de, capa)) - _ENTRE * (len(capa) - 1)) / 2
        for n in capa:
            lugar[n] = (x + ancho_de(n) / 2, y + (alto - alto_de(n)) / 2, y + (alto + alto_de(n)) / 2)  # el centro, dónde empieza y dónde termina
            x += ancho_de(n) + _ENTRE
        y += alto + _BAJA
    partes, dichos = [
        '<defs><marker id="p" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{suave}"/></marker></defs>'], []
    for camino, (_, _, dicho) in zip(tramos, flechas):
        x0, _, y0 = lugar[camino[0]]
        d = f"M{x0:.1f} {y0:.1f}"
        for n, paso in enumerate(camino[1:]):
            x1, y1, abajo = lugar[paso]
            y1 -= 3 * (n == len(camino) - 2)
            medio = (y1 - y0) / 2
            d += f"C{x0:.1f} {y0 + medio:.1f} {x1:.1f} {y1 - medio:.1f} {x1:.1f} {y1:.1f}"
            if not n and dicho:
                dichos.append(_t((x0 + x1) / 2, y0 + medio + 5, _corta(dicho, 24), 14, "suave", "middle", mas=' stroke="{fondo}" stroke-width="6" paint-order="stroke" stroke-linejoin="round"'))
            x0, y0 = x1, abajo
        partes.append(f'<path d="{d}" fill="none" stroke="{{suave}}" stroke-width="1.8" marker-end="url(#p)"/>')
    for n, (a, b, dicho) in enumerate(vueltas):
        (xa, aa, ab), (xb, ba, bb) = lugar[a], lugar[b]
        borde = (ancho + mayor) / 2 + 12 + 18 * n
        ya, yb = (aa + ab) / 2, (ba + bb) / 2
        partes.append(f'<path d="M{xa + _CAJA / 2:.1f} {ya:.1f}H{borde - 10:.1f}q10 0 10 -10V{yb + 10:.1f}q0 -10 -10 -10H{xb + _CAJA / 2 + 3:.1f}" fill="none" stroke="{{suave}}" '
                      'stroke-width="1.8" stroke-dasharray="6 5" marker-end="url(#p)"/>')
        if dicho:
            dichos.append(_t(borde - 8, (ya + yb) / 2, _corta(dicho, 24), 14, "suave", "end", mas=' stroke="{fondo}" stroke-width="6" paint-order="stroke" stroke-linejoin="round"'))
    llegan = {f[1] for f in flechas}
    for n, dicho in nodos.items():
        x, arriba, abajo = lugar[n]
        pregunta = dicho.startswith("¿") or dicho.endswith("?")
        borde = "{ojo}" if pregunta else "{c0}" if n not in llegan else "{linea}"
        partes.append(f'<rect x="{x - _CAJA / 2:.1f}" y="{arriba:.1f}" width="{_CAJA}" height="{abajo - arriba:.1f}" rx="{(abajo - arriba) / 2 if pregunta else 10:.1f}" '
                      f'fill="{{caja}}" stroke="{borde}" stroke-width="{1.8 if borde != "{linea}" else 1.4}"/>')
        partes += [_t(x, arriba + 29 + 20 * k, r, 15, ancla="middle") for k, r in enumerate(renglones[n])]
    return _guardar(_hoja(partes + dichos, titulo, fondo, round(ancho), round(y - _BAJA + 40)), titulo, "Diagrama", "; ".join(conexiones[:12]))


# ---------- Mostrarlo y guardarlo ----------

def mostrar(titulo, crudo, tipo, **mas):
    """Una imagen en la charla. mas: ruta si está guardada, o url de la página de donde salió."""
    trabajo().emitir("imagen", titulo=titulo, datos=f"data:{tipo};base64,{base64.b64encode(crudo).decode()}", **mas)


def _guardar(svg, titulo, que, contenido):
    svg = svg.encode()
    carpeta = next(p for n, p in sorted(carpetas.personales().items(), key=lambda x: x[0] != "Imágenes")) / "ORION"
    carpeta.mkdir(exist_ok=True)
    nombre = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", titulo).split())[:80].rstrip(". ") or que
    try:
        dibujo, tipo = servicios.navegador.imagen(svg, "image/svg+xml", "image/png", 2000, trabajo()), ".png"
    except (RuntimeError, OSError):  # sin Edge queda el dibujo tal cual, que se abre en cualquier navegador
        dibujo, tipo = svg, ".svg"
    p = de_archivos._libre(carpeta / (nombre + tipo))
    de_archivos._cuidar(p)
    p.write_bytes(dibujo)
    mostrar(titulo, svg, "image/svg+xml", ruta=str(p))
    return Resultado(f"{que} «{titulo}» listo y a la vista en la charla, guardado en {p}. Tiene: {contenido}", p.stat().st_size > 200, {"con": "a_papelera", "rutas": [str(p)]},
                     dicho=f"Listo, ahí está. Lo guardé en Imágenes, en la carpeta ORION, como «{p.name}».")
