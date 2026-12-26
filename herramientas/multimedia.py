"""Imágenes: encontrarlas por lo que se ve, y hacer miniaturas, recortes, tamaños y formatos. Siempre es una copia; la original no se toca."""

import base64
import json
import tempfile
from pathlib import Path

from herramientas import archivos as de_archivos
from herramientas import graficos, pantalla
from herramientas.base import Resultado, herramienta, lista, servicios, texto, trabajo
from memoria import normal
from web import fotos
from windows import imagenes

_MEDIDAS = {"igual": None, "mitad": 0.5, "miniatura de video": (1280, 720), "cuadrada": (1080, 1080), "vertical": (1080, 1920),
            "fondo de pantalla": (1920, 1080), "chica para enviar": 1600}


def _cuanto(medida, ancho, alto):
    m = _MEDIDAS[medida]
    if isinstance(m, tuple):
        return m
    parte = 1 if m is None else m if m < 1 else min(1, m / max(ancho, alto))
    return max(1, round(ancho * parte)), max(1, round(alto * parte))


@herramienta("Preparando {archivos}",
             "Hace una copia de imágenes con otra medida o formato: miniatura de video (1280×720), cuadrada, vertical para celular "
             "(1080×1920), fondo de pantalla, más chica para enviar, o de PNG a JPG. Recorta sin deformar y no toca la original.",
             "ordenar", alcance=de_archivos._alcance, archivos=lista("Rutas o nombres de las imágenes", 30),
             medida=texto("Qué medida", list(_MEDIDAS)), formato=texto("Vacío: el mismo", ["jpg", "png"], opcional=True))
def preparar_imagenes(archivos, medida, formato=""):
    hechas = []
    for p in [de_archivos._ubicar(n) for n in archivos]:
        trabajo().comprobar()
        if p.suffix.lower() not in imagenes.ABRIBLES:
            raise ValueError(f"no puedo abrir {p.name}. Sirven {', '.join(sorted(imagenes.ABRIBLES))}")
        antes = imagenes.medidas(p)
        final = _cuanto(medida, *antes)
        tipo = f".{formato}" if formato else ".jpg" if p.suffix.lower() in (".jpg", ".jpeg") else ".png"
        nueva = de_archivos._libre(p.with_name(f"{p.stem} {final[0]}x{final[1]}{tipo}" if final != antes else p.stem + tipo))
        de_archivos._cuidar(nueva)
        imagenes.guardar_como(p, nueva, *final)
        hechas.append((nueva, imagenes.medidas(nueva) == final))
    return Resultado("Hice " + "; ".join(f"{p} ({de_archivos._tamano(p.stat().st_size)})" for p, _ in hechas), all(bien for _, bien in hechas),
                     {"con": "a_papelera", "rutas": [str(p) for p, _ in hechas]})


# ---------- Encontrar una imagen por lo que se ve ----------

_POR_LAMINA, _FOTOS, _DE_CERCA = 12, 144, 10
_LAMINA = ("<style>body { margin: 0; display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; background: #fff } div { position: relative; height: 290px } "
           "img { width: 100%; height: 100%; object-fit: contain } b { position: absolute; left: 4px; top: 4px; padding: 2px 12px; background: #000; color: #fff; "
           "font: 700 30px 'Segoe UI' }</style>")
_ELEGIR = "Ves fotos numeradas: el número blanco sobre negro está arriba a la izquierda de cada una. Di en cuáles se ve lo que se busca, también las que podrían ser. Si en ninguna, deja la lista vacía."
_CUALES = {"type": "object", "properties": {"numeros": {"type": "array", "items": {"type": "integer"}, "maxItems": _POR_LAMINA}}, "required": ["numeros"]}
_CONFIRMAR = "Mira la foto y di en pocas palabras, en español, qué se ve. Después di si es de verdad lo que se busca."
_ES = {"type": "object", "properties": {"se_ve": {"type": "string"}, "es": {"type": "boolean"}}, "required": ["se_ve", "es"]}


def _de_internet(donde):
    return normal(donde).strip(" .") in ("", "internet", "en internet", "la web", "web", "google")


def _que_mira(que, donde="internet", en_ingles=""):
    return "internet" if _de_internet(donde) else "sensible" if pantalla._sale_de_la_pc() else "leer"


@herramienta("Buscando imágenes de {que}",
             "Busca imágenes por lo que se ve en ellas y las muestra en la charla: en internet, fotos y dibujos que se pueden usar; o entre las fotos guardadas en una carpeta "
             "de la PC, mirándolas aunque el nombre no diga nada, como «la foto del perro en la playa».", _que_mira, lee=True,
             en_realidad=lambda que, **_: de_archivos.es_una_foto(que),
             vista=lambda que, donde="internet", en_ingles="": [f"Miro las fotos de {donde}", "Las vería Claude, fuera de tu PC"],
             que=texto("Qué tiene que verse", largo=200), donde=texto("Vacío: internet. O la carpeta de la PC, como Imágenes o Descargas", opcional=True),
             en_ingles=texto("Para internet: lo mismo en inglés, en una a tres palabras. Casi todas tienen el nombre en inglés", largo=80, opcional=True))
def buscar_imagenes(que, donde="internet", en_ingles=""):
    return _en_la_web(que, en_ingles) if _de_internet(donde) else _en_la_pc(que, donde)


def _en_la_web(que, en_ingles):
    t, vistas = trabajo(), []
    for f, crudo, tipo in fotos.miniaturas(fotos.buscar(en_ingles or que, 8, t) or fotos.buscar(que, 8, t), t):
        graficos.mostrar(f.titulo, crudo, tipo, url=f.pagina, nota=" · ".join(x for x in (f.autor, f.licencia) if x))
        vistas.append(f)
    if not vistas:
        return f"No encontré imágenes de {que} para usar libremente. Prueba con otras palabras, o abre la búsqueda de imágenes con abrir_web"
    return Resultado("Mostré en la charla, cada una con su página: " + "; ".join(f"«{f.titulo}» ({f.licencia or 'ver licencia'}) {f.pagina}" for f in vistas), True,
                     ajeno="sitios de imágenes", publico=True,
                     dicho=f"Ahí tienes {'una imagen' if len(vistas) == 1 else f'{len(vistas)} imágenes'} de {que}. Con un clic se abre su página, donde está en grande y dice cómo se puede usar.")


def _en_la_pc(que, donde):
    t, carpeta = trabajo(), de_archivos._ubicar(donde)
    if servicios.gaming.activo:
        raise ValueError("en modo gaming no miro imágenes, para no frenar el juego")
    todas = sorted((p for p in de_archivos._recorrer(carpeta) if p.suffix.lower() in imagenes.ABRIBLES and p.is_file()), key=lambda p: -p.stat().st_mtime)
    if not todas:
        return f"No hay fotos en {carpeta.name}"
    miradas, elegidas = todas[:_FOTOS], []
    with tempfile.TemporaryDirectory() as lugar:
        def chica(p, lado):
            ancho, alto = imagenes.medidas(p)
            parte, copia = min(1, lado / max(ancho, alto)), Path(lugar, "x.jpg")
            imagenes.guardar_como(p, copia, max(1, round(ancho * parte)), max(1, round(alto * parte)))
            return copia.read_bytes()
        for n in range(0, len(miradas), _POR_LAMINA):
            t.emitir("avance", hecho=n, total=len(miradas), texto=f"Miro las fotos de {carpeta.name}")
            tanda, celdas = miradas[n:n + _POR_LAMINA], []
            for k, p in enumerate(tanda, 1):
                t.comprobar()
                try:
                    celdas.append(f'<div><img src="data:image/jpeg;base64,{base64.b64encode(chica(p, 420)).decode()}"><b>{k}</b></div>')
                except (ValueError, OSError):  # una foto rota no frena la búsqueda
                    continue
            if celdas:
                with servicios.navegador.hoja(_LAMINA + "".join(celdas), t, ancho=1280, alto=900) as pagina:
                    lamina = pagina.foto()
                numeros = json.loads(pantalla._ver(_ELEGIR, f"Se busca: {que}", lamina, _CUALES, 200))["numeros"]
                elegidas += [tanda[k - 1] for k in dict.fromkeys(numeros) if 0 < k <= len(tanda)]
        halladas = []
        for p in elegidas[:_DE_CERCA]:  # de cerca: en una miniatura es fácil confundirse
            crudo = chica(p, 900)
            r = json.loads(pantalla._ver(_CONFIRMAR, f"Se busca: {que}", crudo, _ES, 200))
            if r["es"]:
                halladas.append((p, r["se_ve"]))
                graficos.mostrar(p.name, crudo, "image/jpeg", ruta=str(p), nota=f"{p.parent.name} · {r['se_ve'][:120]}")
    falta = f" Miré las {len(miradas)} más nuevas de {len(todas)}." if len(todas) > len(miradas) else ""
    if not halladas:
        return Resultado(f"No encontré ninguna foto así en {carpeta.name}.{falta}", True, ajeno="tus fotos", dicho=f"No encontré ninguna foto así en {carpeta.name}.{falta}")
    return Resultado("Mostré en la charla: " + "; ".join(f"{p} ({ve})" for p, ve in halladas) + falta, True, ajeno="tus fotos",
                     dicho=f"Encontré {'esta' if len(halladas) == 1 else f'estas {len(halladas)}'} en {carpeta.name}. Con un clic la ves en grande.{falta}")
