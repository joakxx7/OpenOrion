"""Dibuja icono.ico: el orbe en medio de la constelación de Orión, dentro de un aro rojo. No necesita otras bibliotecas."""

import math
import struct
import zlib
from pathlib import Path

LADOS = (16, 20, 24, 32, 40, 48, 64, 256)
_FONDO, _ROJO, _ESTRELLA = (20, 7, 9), (232, 36, 50), (255, 232, 228)
# (x, y, radio), de -1 a 1. Son las mismas estrellas que el símbolo «i-orion» de la ventana.
_ESTRELLAS = [(-.34, -.44, .105), (.29, -.37, .08), (-.2, .1, .05), (0, .02, .05), (.2, -.06, .05), (-.25, .46, .08), (.34, .385, .115)]
_LINEAS = [(0, 2), (2, 3), (3, 4), (4, 1), (2, 5), (4, 6), (0, 1)]
_ORBE = (0, .02, .115, .215)  # x, y, radio, y el de su halo
_CHICAS = [(-.5, -.42, .13), (.5, .42, .15)]  # en los tamaños chicos solo se distinguen el orbe y dos estrellas
_ORBE_CHICO = (0, 0, .27, .27)


def _hasta(px, py, a, b):
    """La distancia de un punto a un segmento."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def _pixeles(lado):
    """Filas de (rojo, verde, azul, opacidad)."""
    chico, px = lado < 32, 2 / lado
    estrellas, (ox, oy, orbe, halo) = (_CHICAS, _ORBE_CHICO) if chico else (_ESTRELLAS, _ORBE)
    lineas = [] if chico else [(estrellas[a], estrellas[b]) for a, b in _LINEAS]
    grueso, aro = max(px * .9, .022), max(px * 1.5, .075)

    def dentro(distancia, radio):
        """Cuánto del píxel cae dentro de algo de ese radio: así los bordes quedan suaves."""
        return max(0, min(1, (radio - distancia) / px + .5))
    for y in range(lado):
        fila = []
        for x in range(lado):
            dx, dy = (x + .5) * px - 1, (y + .5) * px - 1
            r = math.hypot(dx, dy)
            rojo = max(dentro(abs(r - (.97 - aro / 2)), aro / 2), .3 * math.exp(-(r / .55) ** 2),
                       *(.85 * dentro(_hasta(dx, dy, a, b), grueso / 2 + px * .25) for a, b in lineas), *(.75 * math.exp(-(math.hypot(dx - a, dy - b) / (c * 1.9)) ** 2) for a, b, c in estrellas))
            al_orbe = math.hypot(dx - ox, dy - oy)
            rojo = max(rojo, .9 * math.exp(-(al_orbe / (orbe * 1.9)) ** 2), 0 if chico else .7 * dentro(abs(al_orbe - halo), grueso / 2 + px * .1))
            luz = max(dentro(al_orbe, orbe), *(dentro(math.hypot(dx - a, dy - b), c) for a, b, c in estrellas))
            color = [f + (c - f) * rojo for f, c in zip(_FONDO, _ROJO)]
            fila.append((*(round(f + (c - f) * luz) for f, c in zip(color, _ESTRELLA)), round(255 * dentro(r, .97))))
        yield fila


def _png(lado):
    def parte(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    filas = b"".join(b"\0" + bytes(c for p in fila for c in p) for fila in _pixeles(lado))
    return (b"\x89PNG\r\n\x1a\n" + parte(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 6, 0, 0, 0))
            + parte(b"IDAT", zlib.compress(filas, 9)) + parte(b"IEND", b""))


def _mapa(lado):
    """Sin comprimir: varios programas de Windows no entienden un ícono chico guardado como PNG."""
    filas = [bytes(c for r, g, b, a in fila for c in (b, g, r, a)) for fila in _pixeles(lado)]
    mascara = bytes((lado + 31) // 32 * 4 * lado)
    return struct.pack("<IiiHHIIiiII", 40, lado, lado * 2, 1, 32, 0, 0, 0, 0, 0, 0) + b"".join(reversed(filas)) + mascara


def main():
    imagenes = [(lado, _png(lado) if lado == 256 else _mapa(lado)) for lado in LADOS]
    cabecera, posicion = struct.pack("<HHH", 0, 1, len(imagenes)), 6 + 16 * len(imagenes)
    for lado, datos in imagenes:
        cabecera += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(datos), posicion)
        posicion += len(datos)
    (Path(__file__).resolve().parent.parent / "icono.ico").write_bytes(cabecera + b"".join(d for _, d in imagenes))


if __name__ == "__main__":
    main()
