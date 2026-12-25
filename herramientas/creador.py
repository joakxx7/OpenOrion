"""Crear imágenes, cambiarlas con palabras y hacer videos cortos, todo en esta PC. Lo que sale es siempre un archivo nuevo: el original no se toca."""

import tempfile
from pathlib import Path

import creador
from herramientas import archivos as de_archivos
from herramientas import graficos
from herramientas.base import Resultado, entero, herramienta, servicios, texto, trabajo
from windows import carpetas, imagenes

_PERSONA = "Si se vería a una persona real y conocida, o a alguien que no es el usuario haciendo algo que no hizo, su nombre. Vacío: ninguna"
_SEMILLA = "Solo para repetir una anterior con cambios: el número que dio esa vez"


def _donde(que):
    """La carpeta de ORION dentro de Imágenes o de Videos."""
    return next(p for n, p in sorted(carpetas.personales().items(), key=lambda x: x[0] != que)) / "ORION"


def _como_va(que):
    """Cuenta cómo sigue, sin repetir el mismo número."""
    t, dicho = trabajo(), None

    def avance(parte, paso):
        nonlocal dicho
        if (ahora := (round(100 * parte), paso)) != dicho:
            dicho = ahora
            t.emitir("avance", hecho=ahora[0], total=100, texto=f"{que}: {paso[0].lower()}{paso[1:]}")
    return avance


def _crear(hacer, que, pedido, **datos):
    """Con el trabajo cancelado se corta en el acto, y no queda nada a medias."""
    t = trabajo()
    with t.mientras(servicios.creador.cortar):
        return hacer(pedido, avance=_como_va(que), comprobar=t.comprobar, dichos=(t.pedido,), **datos)


def _foto(ruta):
    p = de_archivos._ubicar(ruta)
    if p.suffix.lower() not in imagenes.ABRIBLES:
        raise ValueError(f"no puedo abrir {p.name}. Sirven {', '.join(sorted(imagenes.ABRIBLES))}")
    return p


def _mostrar(p, nota):
    """En la charla va una copia liviana; con un clic se abre la de verdad."""
    ancho, alto = imagenes.medidas(p)
    with tempfile.TemporaryDirectory() as lugar:
        copia = Path(lugar, "x.jpg")
        imagenes.guardar_como(p, copia, ancho, alto)
        graficos.mostrar(p.name, copia.read_bytes(), "image/jpeg", ruta=str(p), nota=nota)


def _imagenes_listas(hechas, semilla, verbo):
    for n, p in enumerate(hechas):
        _mostrar(p, f"Creada por ORION · semilla {semilla + n}")
    una = len(hechas) == 1
    return Resultado(f"{verbo} {'la imagen' if una else f'{len(hechas)} imágenes'} y ya {'está' if una else 'están'} a la vista en la charla: {'; '.join(map(str, hechas))}. Semilla {semilla}",
                     all(imagenes.de_un_color(p)[3] > 1 for p in hechas), {"con": "a_papelera", "rutas": [str(p) for p in hechas]},
                     dicho=f"Listo, ahí {'está' if una else 'están'}. {'La' if una else 'Las'} guardé en Imágenes, en la carpeta ORION.")


@herramienta("Creando una imagen: {que}",
             "Crea una imagen nueva desde una descripción: una foto, un dibujo, un fondo, un logo. La hace un modelo de esta PC, la muestra y la guarda en Imágenes. No es para gráficos con números "
             "ni para buscar imágenes que ya existen.", "ordenar", repetible=True,
             que=texto("Qué tiene que verse, corto y como lo dijo el usuario. Es también el nombre del archivo", largo=300),
             en_ingles=texto("Lo mismo en inglés y con detalle, en una a cuatro oraciones: qué se ve, dónde, la luz, el estilo. Lo que tenga que decir escrito, entre comillas y en su idioma", largo=1500),
             medida=texto("Vacío: cuadrada", list(creador.MEDIDAS), opcional=True), cuantas=entero("Cuántas distintas. Vacío: una", 1, 4, opcional=True),
             semilla=entero(_SEMILLA, 0, 2**31 - 1, opcional=True), persona=texto(_PERSONA, largo=100, opcional=True))
def crear_imagen(que, en_ingles, medida="cuadrada", cuantas=1, semilla=None, persona=""):
    hechas, semilla = _crear(servicios.creador.imagen, "Creo la imagen", en_ingles, destino=_donde("Imágenes"), nombre=que, medida=medida, cuantas=cuantas, semilla=semilla, persona=persona)
    return _imagenes_listas(hechas, semilla, "Creé")


@herramienta("Cambiando {ruta}: {cambio}",
             "Cambia lo que se ve en una imagen siguiendo una indicación: otro fondo, agregar o sacar algo, otro estilo o color. Hace una copia nueva y no toca la original. Para recortar, achicar o "
             "pasar de formato está preparar_imagenes.", "ordenar", repetible=True, alcance=lambda ruta, **_: de_archivos._alcance(ruta),
             ruta=texto("La imagen: su ruta o su nombre"), cambio=texto("Qué hay que cambiar, corto y como lo dijo el usuario", largo=300),
             en_ingles=texto("El cambio en inglés, como una orden, y qué tiene que quedar igual: «Replace the background with a beach. Keep the dog unchanged»", largo=1500),
             semilla=entero(_SEMILLA, 0, 2**31 - 1, opcional=True), persona=texto(_PERSONA, largo=100, opcional=True))
def editar_imagen(ruta, cambio, en_ingles, semilla=None, persona=""):
    p = _foto(ruta)
    hechas, semilla = _crear(servicios.creador.imagen, f"Cambio {p.name}", en_ingles, destino=_donde("Imágenes"), nombre=f"{p.stem[:35]}, {cambio}", original=p, semilla=semilla, persona=persona)
    return _imagenes_listas(hechas, semilla, f"Cambié una copia de {p.name}:")


@herramienta("Creando un video: {que}",
             "Crea un video corto y sin sonido, de 2 a 5 segundos, desde una descripción o dándole movimiento a una foto. Lo hace un modelo de esta PC, lo muestra y lo guarda en Videos. Tarda varios "
             "minutos. No es para buscar ni para ver videos que ya existen.", "ordenar", repetible=True, alcance=lambda que, en_ingles, ruta="", **_: de_archivos._alcance(ruta) if ruta else [],
             que=texto("Qué tiene que verse, corto y como lo dijo el usuario. Es también el nombre del archivo", largo=300),
             en_ingles=texto("Lo mismo en inglés y con detalle, en una a cuatro oraciones: qué se ve, qué se mueve y cómo, la cámara, la luz", largo=1500),
             ruta=texto("La foto con la que empieza, si el usuario dio una", opcional=True), medida=texto("Vacío: horizontal, o la forma de la foto", list(creador.MEDIDAS_VIDEO), opcional=True),
             segundos=entero("Vacío: 5", 2, 5, opcional=True), semilla=entero(_SEMILLA, 0, 2**31 - 1, opcional=True), persona=texto(_PERSONA, largo=100, opcional=True))
def crear_video(que, en_ingles, ruta="", medida="", segundos=5, semilla=None, persona=""):
    p, semilla = _crear(servicios.creador.video, "Creo el video", en_ingles, destino=_donde("Videos"), nombre=que, medida=medida, segundos=segundos, semilla=semilla, persona=persona,
                        original=_foto(ruta) if ruta else None)
    trabajo().emitir("video", titulo=p.name, ruta=str(p), nota=f"Creado por ORION · {segundos} segundos · semilla {semilla}")
    return Resultado(f"Creé el video de {segundos} segundos y ya está a la vista en la charla: {p}. No tiene sonido. Semilla {semilla}", p.stat().st_size > 0, {"con": "a_papelera", "rutas": [str(p)]},
                     dicho="Listo, ahí está el video. Lo guardé en Videos, en la carpeta ORION.")
