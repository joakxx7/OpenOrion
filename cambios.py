"""Qué le va cambiando ORION a cada archivo, para mostrarlo mientras pasa: lo que saca y lo que pone."""

import difflib

CODIGO = set(".py .pyi .js .mjs .cjs .jsx .ts .tsx .vue .svelte .json .html .css .scss .less .cs .java .kt .go .rs .c .h .cpp .hpp .php .rb .lua .dart .swift "
             ".sql .yml .yaml .toml .ini .cfg .xml .csproj .bat .ps1 .sh .luau .gd .cc .kts .ino .r .mod .vb .hs .ex .scala .jl .zig .pl".split())
_FILAS = 200       # líneas que se muestran de un archivo
_LARGO = 300       # letras de cada una
_COMPARA = 3000    # con más líneas distintas que estas, no se buscan las que coinciden
_ALREDEDOR = 2     # líneas iguales que se dejan a cada lado, para ubicarse


def comparar(antes, despues):
    """(cuántas puso, cuántas sacó, filas). Cada fila: signo («+», «-», « » o «…»), número de línea y texto. antes: None si es nuevo."""
    a, b = [] if antes is None else antes.split("\n"), despues.split("\n")
    desde = 0
    while desde < min(len(a), len(b)) and a[desde] == b[desde]:
        desde += 1
    hasta = 0
    while hasta < min(len(a), len(b)) - desde and a[-1 - hasta] == b[-1 - hasta]:
        hasta += 1
    medio_a, medio_b = a[desde:len(a) - hasta], b[desde:len(b) - hasta]
    if len(medio_a) + len(medio_b) > _COMPARA:
        partes = [("replace", 0, len(medio_a), 0, len(medio_b))]
    else:
        partes = [x for x in difflib.SequenceMatcher(None, medio_a, medio_b, False).get_opcodes() if x[0] != "equal"]
    filas, puso, saco, visto = [], 0, 0, 0
    for _, a1, a2, b1, b2 in partes:
        a1, a2, b1, b2 = a1 + desde, a2 + desde, b1 + desde, b2 + desde
        empieza = max(visto, b1 - _ALREDEDOR)
        if filas:  # lo que sigue al cambio de antes, hasta donde no se pise con este
            cola = min(visto + _ALREDEDOR, empieza)
            filas += [[" ", n + 1, b[n]] for n in range(visto, cola)]
            filas += [["…", 0, ""]] * (cola < empieza)
        filas += [[" ", n + 1, b[n]] for n in range(empieza, b1)]
        filas += [["-", n + 1, a[n]] for n in range(a1, a2)] + [["+", n + 1, b[n]] for n in range(b1, b2)]
        puso, saco, visto = puso + b2 - b1, saco + a2 - a1, b2
    if filas:
        filas += [[" ", n + 1, b[n]] for n in range(visto, min(visto + _ALREDEDOR, len(b)))]
    return puso, saco, filas


def mostrar(t, ruta, antes, despues):
    """Avisa a la ventana cómo va quedando ese archivo. Si en el mismo pedido lo cambia varias veces, se compara con cómo estaba al empezar."""
    ruta = str(ruta)
    antes = t.cambios.setdefault(ruta, (antes, 0, 0))[0]
    puso, saco, filas = comparar(antes, despues)
    t.cambios[ruta] = antes, puso, saco
    t.emitir("cambio", ruta=ruta, nombre=ruta.replace("/", "\\").rpartition("\\")[2], nuevo=antes is None, puso=puso, saco=saco,
             filas=[[s, n, x[:_LARGO]] for s, n, x in filas[:_FILAS]], mas=max(0, len(filas) - _FILAS))


def hay_que_explicar(t):
    """Si vale la pena contar qué cambió y por qué. «Agregá leche a la lista» o una nota nueva se entienden solos, y su propio código lo muestra entero antes de usarlo."""
    if any(h.nombre == "cambiar_mi_codigo" for h in t.acciones):
        return False
    de_codigo = any("." + ruta.rpartition(".")[2].lower() in CODIGO for ruta in t.cambios)
    cambio = len(t.cambios) > 1 or any(antes is not None for antes, _, _ in t.cambios.values())
    return cambio and (de_codigo or sum(puso + saco for _, puso, saco in t.cambios.values()) > 6)


def en_palabras(t):
    """Los números verdaderos, para que el modelo explique sobre eso."""
    return "; ".join(f"{ruta.replace('/', chr(92)).rpartition(chr(92))[2]} ({'nuevo, ' if antes is None else ''}{puso} líneas puestas, {saco} sacadas)"
                     for ruta, (antes, puso, saco) in t.cambios.items())
