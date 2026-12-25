"""El código QR para sumar un celular. De un solo tamaño (33 por 33, hasta 78 letras): alcanza para una dirección de la casa con su código."""

_LADO, _DATOS, _CONTROL, _ENTRAN = 33, 80, 20, 78

_EXP, _LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _EXP[_i + 255] = _x
    _LOG[_x] = _i
    _x = _x << 1 ^ (0x11D if _x & 128 else 0)

_MASCARAS = (lambda f, c: (f + c) % 2 == 0, lambda f, c: f % 2 == 0, lambda f, c: c % 3 == 0, lambda f, c: (f + c) % 3 == 0,
             lambda f, c: (f // 2 + c // 3) % 2 == 0, lambda f, c: f * c % 2 + f * c % 3 == 0,
             lambda f, c: (f * c % 2 + f * c % 3) % 2 == 0, lambda f, c: ((f + c) % 2 + f * c % 3) % 2 == 0)


def _por(a, b):
    return _EXP[_LOG[a] + _LOG[b]] if a and b else 0


def _control(datos):
    """Las letras de más que permiten leerlo aunque se vea mal."""
    genera = [1]
    for i in range(_CONTROL):
        genera = [a ^ _por(b, _EXP[i]) for a, b in zip([*genera, 0], [0, *genera])]
    resto = [*datos, *[0] * _CONTROL]
    for i in range(len(datos)):
        for k, g in enumerate(genera):
            resto[i + k] ^= _por(g, resto[i]) if k else 0
    return resto[len(datos):]


def _palabras(texto):
    crudo = texto.encode()
    if len(crudo) > _ENTRAN:
        raise ValueError("no entra en el código")
    bits = f"0100{len(crudo):08b}" + "".join(f"{b:08b}" for b in crudo)
    bits += "0" * min(4, _DATOS * 8 - len(bits))
    bits += "0" * (-len(bits) % 8)
    datos = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    datos += [(0xEC, 0x11)[i % 2] for i in range(_DATOS - len(datos))]
    return datos + _control(datos)


def _formato(mascara):
    valor = (0b01000 | mascara) << 10
    resto = valor
    for i in range(14, 9, -1):
        if resto >> i & 1:
            resto ^= 0x537 << (i - 10)
    return (valor | resto) ^ 0x5412


def _fijas():
    """Las tres esquinas, la marca chica y las líneas de puntos: {(fila, columna): si va oscuro}."""
    f = {}
    for fila, col in ((0, 0), (0, _LADO - 7), (_LADO - 7, 0)):
        for y in range(-1, 8):
            for x in range(-1, 8):
                if 0 <= fila + y < _LADO and 0 <= col + x < _LADO:
                    f[fila + y, col + x] = max(abs(y - 3), abs(x - 3)) in (0, 1, 3)
    for y in range(-2, 3):
        for x in range(-2, 3):
            f[26 + y, 26 + x] = max(abs(y), abs(x)) != 1
    for i in range(8, _LADO - 8):
        f[6, i] = f[i, 6] = i % 2 == 0
    f[_LADO - 8, 8] = True
    return f


def _lugares_formato():
    """Dónde va cada uno de los 15 bits del formato, del primero al último. Está dos veces."""
    una = [(8, c) for c in (0, 1, 2, 3, 4, 5, 7, 8)] + [(f, 8) for f in (7, 5, 4, 3, 2, 1, 0)]
    otra = [(_LADO - 1 - i, 8) for i in range(7)] + [(8, _LADO - 8 + i) for i in range(8)]
    return una, otra


def _fea(m):
    """Cuánto le costaría leerlo a una cámara: tiras largas, manchas y desequilibrio."""
    n = 0
    for lineas in (m, list(zip(*m))):
        for linea in lineas:
            largo = 1
            for a, b in zip(linea, [*linea[1:], None]):
                if a == b:
                    largo += 1
                else:
                    n += largo - 2 if largo >= 5 else 0
                    largo = 1
            tira = "".join("1" if x else "0" for x in linea)
            n += 40 * (tira.count("10111010000") + tira.count("00001011101"))
    n += 3 * sum(m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1] for y in range(_LADO - 1) for x in range(_LADO - 1))
    return n + 10 * int(abs(sum(map(sum, m)) * 100 / _LADO ** 2 - 50) // 5)


def matriz(texto):
    """33 filas de verdadero (oscuro) o falso (claro), sin el borde blanco."""
    bits = "".join(f"{b:08b}" for b in _palabras(texto)) + "0" * 7
    fijas, (una, otra) = _fijas(), _lugares_formato()
    ocupado = {*fijas, *una, *otra}
    libres, sube = [], True
    for col in (*range(_LADO - 1, 6, -2), 5, 3, 1):
        for fila in range(_LADO - 1, -1, -1) if sube else range(_LADO):
            libres += [(fila, c) for c in (col, col - 1) if (fila, c) not in ocupado]
        sube = not sube
    mejor = None
    for k, mascara in enumerate(_MASCARAS):
        m = [[False] * _LADO for _ in range(_LADO)]
        for (y, x), si in fijas.items():
            m[y][x] = si
        for (y, x), bit in zip(libres, bits, strict=True):
            m[y][x] = (bit == "1") != mascara(y, x)
        formato = f"{_formato(k):015b}"
        for lugares in (una, otra):
            for (y, x), bit in zip(lugares, formato):
                m[y][x] = bit == "1"
        nota = _fea(m)
        if mejor is None or nota < mejor[0]:
            mejor = nota, m
    return mejor[1]
