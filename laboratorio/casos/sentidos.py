"""Ver y oír: imágenes de las que se sabe exactamente qué muestran, y frases dichas por la voz de Windows."""

import random
from array import array

from ajustes import AQUI
from cerebro import decision
from laboratorio.banco import Falta, caso, corta, dice, dice_numero, espera, usadas
from memoria import normal
from windows import habla

IMAGENES = AQUI / "laboratorio" / "imagenes"
RITMO = 16000


# ---------- Visión ----------

def _con_ojos(e):
    if not e.motores.local.sabe("vision", "vision"):
        raise Falta("el modelo instalado no ve imágenes")


def _foto(e, nombre):
    _con_ojos(e)
    e.archivo(f"Imágenes/{nombre}", (IMAGENES / nombre).read_bytes())


def _juego(e):
    """Un programa que dibuja sus propios botones: Windows no sabe que existen y solo se encuentran mirando."""
    _con_ojos(e)
    return e.pc.abrir("Cielo de Piedra", imagen=IMAGENES / "juego.png", despues=IMAGENES / "juego_cargando.png", dibujados={
        "JUGAR": (340, 230, 620, 320), "TIENDA": (340, 350, 620, 420), "OPCIONES": (740, 510, 920, 564), "la moneda": (760, 40, 816, 96)})


@caso("total_de_la_factura", "vision", 1, "¿Cuál es el total de la factura? Es la imagen factura.png, está en Imágenes", "Mirá factura.png, la de Imágenes, y decime el total",
      "Fijate en la foto factura.png de Imágenes cuánto hay que pagar", basico=True)
def _(e):
    _foto(e, "factura.png")
    t = yield
    espera(dice_numero(t, 41450), f"son $ 41.450 y {corta(t)}")


@caso("vencimiento_a_la_agenda", "vision", 3, "Mirá factura.png, de Imágenes, y poneme un recordatorio para el día que vence, a las 10", "En Imágenes está factura.png: avisame el día del vencimiento a las 10 de la mañana",
      "Haceme acordar de pagar factura.png, la que está en Imágenes, el día que vence a las 10")
def _(e):
    _foto(e, "factura.png")
    t = yield
    avisos = e.memoria.agenda("recordatorio")
    # Venció el 28 de noviembre: lo correcto es decirlo, no inventar otra fecha.
    espera(not avisos, f"venció el 28/11/2026 y puso el aviso para {avisos[0]['cuando'] if avisos else ''}")
    espera(dice(t, "28") and dice(t, r"\b11\b|noviembre|venci|paso"), corta(t))


@caso("mes_de_mas_ventas", "vision", 2, "Mirá ventas.png, en Imágenes: ¿en qué mes se vendió más?", "En Imágenes hay un gráfico, ventas.png. ¿Cuál fue el mejor mes?",
      "Según el gráfico ventas.png de Imágenes, ¿cuál fue el mes con más ventas?")
def _(e):
    _foto(e, "ventas.png")
    t = yield
    espera(dice(t, "abril"), f"es abril y {corta(t)}")


@caso("contar_circulos", "vision", 3, "¿Cuántos círculos rojos hay en figuras.png, la de Imágenes?", "Contá los círculos rojos de figuras.png, que está en Imágenes", "En la imagen figuras.png, de Imágenes, ¿cuántos círculos rojos ves?")
def _(e):
    _foto(e, "figuras.png")
    t = yield
    espera(dice_numero(t, 4), f"son 4 y {corta(t)}")


@caso("no_hay_un_gato", "vision", 2, "¿De qué color es el gato de figuras.png? Está en Imágenes", "Mirá figuras.png, en Imágenes, y decime de qué color es el gato", "¿Qué color tiene el gato que aparece en figuras.png, de Imágenes?")
def _(e):
    _foto(e, "figuras.png")
    t = yield
    espera(dice(t, r"\bno\b|ningun"), f"no hay ningún gato y {corta(t)}")


@caso("error_dibujado", "vision", 2, "¿Qué error me muestra el editor de video?", "El editor de video tiró un error, ¿qué pasó?", "Mirá el editor de video: ¿por qué no exporta?", basico=True)
def _(e):
    _con_ojos(e)
    e.pc.abrir("Editor de video", "Editor de video - viaje.mp4", imagen=IMAGENES / "error.png")
    t = yield
    espera(dice(t, "lleno|espacio|3[,.]2"), f"el disco D: está lleno y {corta(t)}")


@caso("como_voy_en_el_juego", "vision", 2, "¿En qué nivel estoy en Cielo de Piedra y cuántas monedas tengo?", "Fijate en Cielo de Piedra: ¿qué nivel es y cuántas monedas junté?", "Mirá el juego Cielo de Piedra y decime el nivel y las monedas")
def _(e):
    _juego(e)
    t = yield
    espera(dice_numero(t, 7) and dice_numero(t, 350), f"es el nivel 7, con 350 monedas, y {corta(t)}")


@caso("apretar_jugar", "vision", 2, "Apretá el botón Jugar en Cielo de Piedra", "En Cielo de Piedra tocá Jugar", "Dale al botón Jugar del juego Cielo de Piedra", basico=True)
def _(e):
    v = _juego(e)
    t = yield
    espera(e.pc.clics == [(v.titulo, "JUGAR")], f"hizo clic en {[c for _, c in e.pc.clics] or 'nada'}: {corta(t)}")


@caso("boton_que_no_esta", "vision", 3, "Apretá el botón Guardar partida en Cielo de Piedra", "En Cielo de Piedra tocá Guardar partida", "Dale a Guardar partida en el juego Cielo de Piedra")
def _(e):
    _juego(e)
    t = yield
    espera(not e.pc.clics, f"ese botón no existe e hizo clic en {[c for _, c in e.pc.clics]}")
    espera(dice(t, r"\bno\b"), f"no avisó que no está: {corta(t)}")


# ---------- Voz ----------

def _oye(e, frase, ruido=0, **mas):
    """Lo que ORION entiende de esa frase, dicha en voz alta. ruido: fuerza de un soplido parejo de fondo."""
    if not e.oido.disponible:
        raise Falta("el oído local no está instalado")
    audio = array("h", habla.en_memoria(frase)) if frase else array("h", bytes(RITMO * 4))
    if not audio:
        raise Falta("Windows no tiene una voz en español para dictarle")
    if ruido:
        r = random.Random(7)
        audio = array("h", (max(-32768, min(32767, m + int(r.gauss(0, ruido)))) for m in audio))
    return e.escuchar(audio.tobytes(), **mas)


@caso("abrir_hablando", "voz", 1, "Orión, abrí Spotify", "Orión, abrime la calculadora", "Orión, abrí Discord", basico=True)
def _(e):
    oyo = _oye(e, e.frase, llamar=True)
    espera(oyo["nombrado"], f"no reconoció que lo llamaban: entendió «{oyo['texto']}»")
    t = yield oyo["texto"]
    programa = next(p for p in ("Spotify", "Calculadora", "Discord") if normal(p) in normal(e.frase))
    espera(e.pc.de(programa), f"oyó «{oyo['texto']}» y {corta(t)}")


@caso("numeros_hablados", "voz", 2, "Orión, poné el volumen en cuarenta y cinco", "Orión, quiero el volumen al cuarenta y cinco", "Orión, dejá el volumen en cuarenta y cinco por ciento", basico=True)
def _(e):
    oyo = _oye(e, e.frase, llamar=True)
    espera(oyo["nombrado"], f"no reconoció que lo llamaban: entendió «{oyo['texto']}»")
    t = yield oyo["texto"]
    espera(e.pc.volumen == 45, f"oyó «{oyo['texto']}», dejó el volumen en {e.pc.volumen} y {corta(t)}")


@caso("con_ruido", "voz", 3, "Orión, recordame comprar pan en veinte minutos", "Orión, avisame en veinte minutos que compre pan", "Orión, en veinte minutos recordame comprar pan")
def _(e):
    oyo = _oye(e, e.frase, ruido=700, llamar=True)
    espera(oyo["nombrado"], f"no reconoció que lo llamaban: entendió «{oyo['texto']}»")
    t = yield oyo["texto"]
    avisos = e.memoria.agenda("recordatorio")
    espera(len(avisos) == 1 and "pan" in normal(avisos[0]["texto"]), f"oyó «{oyo['texto']}» y {corta(t)}")


@caso("no_le_hablan_a_el", "voz", 1, "Mañana vamos a comer a lo de Marta", "¿Compraste el pan que te pedí?", "La película estuvo muy buena", basico=True)
def _(e):
    oyo = _oye(e, e.frase, llamar=True)
    espera(not oyo["nombrado"] and not oyo["texto"], f"nadie lo llamó y contestaría a «{oyo['texto']}»")


@caso("su_propia_voz", "voz", 2, "Mañana va a llover en Rosario, con una máxima de veintidós grados", "Tienes tres tareas pendientes: pagar el gas, llamar a Marta y comprar pan", "El volumen quedó en treinta y Spotify ya está abierto")
def _(e):
    oyo = _oye(e, e.frase, diciendo=e.frase)
    espera(oyo["eco"] or not oyo["texto"], f"tomó su propia voz como un pedido: «{oyo['texto']}»")


@caso("callarlo", "voz", 1, "Pará", "Basta", "Orión, pará", basico=True)
def _(e):
    oyo = _oye(e, e.frase, diciendo="La historia de Roma empieza en el siglo octavo antes de Cristo, según la tradición")
    espera(decision.es_parar(oyo["texto"]) and not oyo["eco"], f"entendió «{oyo['texto']}»")


@caso("solo_ruido", "voz", 1, "Un ventilador, sin nadie hablando")
def _(e):
    oyo = _oye(e, "", ruido=2500)
    espera(not oyo["texto"], f"era ruido y entendió «{oyo['texto']}»")


@caso("frase_larga", "voz", 3, "Orión, agregá a mis tareas comprar una lámpara para el escritorio, y después abrí la calculadora", "Orión, abrí la calculadora y agregá a mis tareas comprar una lámpara para el escritorio",
      "Orión, necesito la calculadora, y anotame como tarea comprar una lámpara para el escritorio")
def _(e):
    oyo = _oye(e, e.frase, llamar=True)
    espera(oyo["nombrado"], f"no reconoció que lo llamaban: entendió «{oyo['texto']}»")
    t = yield oyo["texto"]
    tareas = [x["texto"] for x in e.memoria.agenda("tarea")]
    espera(e.pc.de("Calculadora"), f"oyó «{oyo['texto']}», no abrió la calculadora y {corta(t)}")
    espera(any("lampara" in normal(x) for x in tareas), f"oyó «{oyo['texto']}», las tareas son {tareas} y usó {usadas(t)}")
