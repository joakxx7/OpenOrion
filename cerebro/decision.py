"""Decisión: cómo se resuelve cada pedido.

Las órdenes simples salen al instante, sin modelo (también con el modelo apagado por un juego).
El resto va directo al modelo con herramientas, o con un plan si tiene varios pasos.
"""

import difflib
import re
import unicodedata
from urllib.parse import quote
from datetime import datetime

import cuentas
from fechas import DIAS, MESES, UNA_SEMANA, interpretar
from memoria import dato_sensible, normal, raices

# ---------- Órdenes al instante ----------

_CORTESIA = re.compile(r"^((?:ori[oó]n|jarvis)|che|hey|oye|ey|por favor|porfa)[\s,:]+|[\s,]+((?:ori[oó]n|jarvis)|por favor|porfa|gracias)$")
_PARAR = re.compile(r"(para|pare|parate|frena|basta|detente|detenete|cancela|cancelalo|cancela todo|callate|silencio|"
                    r"dejalo|deja|olvidalo|no sigas|stop)( todo| ya| eso)?")
_MUSICA = r"(la )?(musica|cancion|reproduccion)|(el )?(video|tema)|(spotify|youtube)"
_FIJAS = [
    (r"(sub[ie]|aumenta|mas)( un poco| mas)?( el)? volumen( un poco)?|sub[ie]lo|mas fuerte", "control_multimedia", "subir_volumen"),
    (r"(baja|menos)( un poco| mas)?( el)? volumen( un poco)?|bajalo|mas (bajo|despacio)", "control_multimedia", "bajar_volumen"),
    (r"(silencia|mutea)( la pc| el sonido| todo)?|quita el sonido|sin sonido", "control_multimedia", "silenciar"),
    (r"(activa|devolve|pone) el sonido|con sonido|desmutea", "control_multimedia", "activar_sonido"),
    (rf"(pausa|pausar|reanuda|play|dale play|reproduc[ie])( ({_MUSICA}))?|(para|frena|corta|segui|saca) ({_MUSICA})",
     "control_multimedia", "reproducir_o_pausar"),
    (r"(siguiente|proxima|pasa( de)?|cambia( de)?|salta)( (la )?(cancion|tema|musica))?( siguiente)?|otra cancion",
     "control_multimedia", "siguiente"),
    (r"((cancion|tema) )?anterior( cancion| tema)?|volve a la (cancion )?anterior", "control_multimedia", "anterior"),
    (r"((activa|pone|prende|entra en|inicia)( el)? )?modo (gaming|juego|gamer)", "modo_gaming", "activar"),
    (r"(desactiva|saca|apaga|sali del?|quita)( el)? modo (gaming|juego|gamer)", "modo_gaming", "desactivar"),
    (r"modo (gaming|juego|gamer) automatico", "modo_gaming", "automatico"),
    (r"(deshace(lo)?|deshacer|volve atras)( lo ultimo| eso)?", "deshacer_ultimo", None),
    (r"(deshace|deshacer|volve atras)(me)? todo( (lo que|eso que) (hiciste|acabas de hacer)| lo ultimo| eso)?", "deshacer_ultimo", {"todo": True}),
    (r"cancela( el)? apagado", "energia", "cancelar apagado"),
    (r"(revisa|chequea|diagnostica|analiza)( (a|mi|la|el))? (pc|compu|computadora|equipo)", "diagnosticar_pc", "general"),
    (r"(revisa|chequea|proba|diagnostica|medi)( (mi|la|el))? (internet|conexion|red|wifi|wi-fi)( a internet)?", "diagnosticar_pc", "internet"),
    (r"(revisa|chequea|diagnostica)( (mis|los))? discos?", "diagnosticar_pc", "discos"),
    (r"(?:(?:anda|ve|vamos|volve|vuelve|llevame|ir) )?al escritorio|(?:mostra|muestra)(?:me)? el escritorio|"
     r"(?:minimiza|esconde)(?:me)? (?:todo|todas(?: las ventanas)?|las ventanas)", "acomodar_ventana", {"ventana": "todas", "accion": "minimizar"}),
    (r"(?:restaura|devolve|volve a poner)(?:me)? (?:todo|todas(?: las ventanas)?|las ventanas)", "acomodar_ventana", {"ventana": "todas", "accion": "restaurar"}),
]
_ARGUMENTO = {"control_multimedia": "accion", "modo_gaming": "modo", "energia": "accion", "diagnosticar_pc": "tema"}
_VOLUMEN = re.compile(r"((pone|pon|deja|sub[ie]|baja)(lo)? )?((el )?volumen )?(al|a|en) (\d{1,3})( ?%| por ciento)?|"
                      r"((pone|pon) )?(el )?volumen (\d{1,3})( ?%| por ciento)?")
# «Está muy bajo, no se escucha nada» pide subirlo sin decirlo. Si aparece cualquier otra palabra puede hablar de otra cosa, y lo piensa el modelo.
_SONIDO = set("volumen sonido audio musica suena escucha escucho escuchar oye oigo oir".split())
_DEL_SONIDO = _SONIDO | set("el la se me un esta no nada casi muy re medio demasiado poco tan mas y que porque llego a ahora bajo baja bajito bajita "
                            "bajisimo bajisima fuerte fuertisimo alto alta altisimo altisima despacio".split())
_COMO_SUENA = "(?:esta|suena|escucha|oye|muy|re|medio|demasiado|poco|tan)"
_POCO = re.compile(rf"\b(?:{_COMO_SUENA} baj(?:[oa]|it[oa]|isim[oa])|mas (?:fuerte|alt[oa]))\b")
_MUCHO = re.compile(rf"\b(?:{_COMO_SUENA} (?:fuerte|fuertisimo|alt[oa]|altisim[oa])|mas (?:baj[oa]|despacio))\b")
_ABRIR = re.compile(r"(abris?|abre|abrir|abrime|inicia|ejecuta|lanza)( el| la)? (.{2,40})")
_AVISO = r"(?:record[aá]me|recu[eé]rdame|av[ií]same|avisame|acord[aá]me)"
_TIEMPO = (r"(?:en|dentro de) (?:\d+|un|una|dos|tres|cinco|diez|quince|veinte|treinta|media) ?(?:segundos?|minutos?|min|horas?|hs)"
           r"(?: y media)?|(?:(?:hoy|mañana|pasado mañana) )?a las? \d{1,2}(?:[:.]\d{2})?(?: (?:hs|de la (?:mañana|tarde|noche)))?"
           r"(?: de (?:hoy|mañana))?")
_RECORDAR = re.compile(rf"{_AVISO}[ ,]+(?:(?P<c1>{_TIEMPO})[ ,]+(?:que (?:tengo que |hay que )?|de |para )?(?P<q1>.+)|"
                       rf"(?:que (?:tengo que |hay que )?|de )?(?P<q2>.+?)[ ,]+(?P<c2>{_TIEMPO}))", re.IGNORECASE)


def _pelar(texto):
    t = " ".join(re.sub(r"[,;:.!¡¿?]+(?=\s)", "", normal(texto)).split()).strip(" .,!¡¿?")
    antes = None
    while t != antes:
        antes, t = t, _CORTESIA.sub("", t).strip(" .,!¡¿?")
    return t


_QUE_SE_CALLE = re.compile(r"(?:cerra|cierra) (?:el|la|esa|tu) (?:orto|pico|boca|jeta|hocico)\b.*|calla(?:te)? la boca|(?:sh+)")


def es_parar(texto):
    t = _pelar(texto)
    return bool(_PARAR.fullmatch(t) or _QUE_SE_CALLE.fullmatch(t))


def si_o_no(texto):
    """Cómo contesta a un pedido de permiso. None si dijo otra cosa."""
    t = _pelar(texto)
    if re.fullmatch(r"(si|dale|ok|okey|permitir|permitilo|permitido|hacelo|adelante|confirmo|esta bien)( (si|dale|hacelo))?", t):
        return True
    if re.fullmatch(r"(no|nop|mejor no|no lo hagas|ni se te ocurra)( (no|gracias))?", t):
        return False
    return None


_SIMULAR = re.compile(
    r"(?:(?:ori[oó]n|jarvis)[\s,:]+)?(?:(?:simul[aá]|ensay[aá])(?:me|r)?|en simulaci[oó]n|(?:hac[eé]|haz) (?:de cuenta|como)|"
    r"prob[aá] sin hacer(?:lo)?|(?:dime |decime |cu[eé]ntame |contame )?qu[eé] har[ií]as si te (?:pido|digo|pidiera))"
    r"[\s,:]+(?:que |c[oó]mo )?(?P<que>.{4,})", re.IGNORECASE | re.DOTALL)
_MAL = re.compile(r"\b(no (era|es) (eso|lo que|asi|ahi|es[ea]\b)|te (equivocaste|confundiste)|le erraste|e(so|sto) (esta|estuvo|quedo|salio) mal|esta mal hecho|lo hiciste mal|"
                  r"(?<!me )(?<!le )(?<!nos )salio (todo )?mal|asi no(?= (era|es|quiero|te pedi|lo queria))|no me sirve asi|no (lo |la |los |las )?(hiciste|abriste|cerraste|guardaste|borraste|cambiaste)(?! nada mal)|"
                  r"no (funciono|anduvo|sirvio|salio)|sigue (igual|sin (andar|funcionar))|no hizo nada)\b|^asi no$")
_BIEN = re.compile(r"(muchas )?(gracias )?((?:ori[oó]n|jarvis) )?(perfecto|excelente|genial|buenisimo|impecable|joya|funciono|anduvo|quedo (bien|perfecto)|"
                   r"bien hecho|muy bien|eso es|eso era)( (gracias|(?:ori[oó]n|jarvis)|muchas gracias))*")


def simular(texto):
    """El pedido, si lo que quiere es saber qué haría ORION sin que lo haga. Si no, None."""
    m = _SIMULAR.fullmatch(texto.strip(" .¿?¡!"))
    return m["que"] if m else None


# «Mirá cómo lo hago» ofrece mostrar algo; «mirá cómo está la PC» es otro pedido.
_ENSENAR = re.compile(
    r"(?:te )?voy a ense[nñ]ar(?:te)?(?: (?:a|c[oó]mo) (.+)| algo| esto)?|(?:te )?voy a mostrar(?:te)?(?: c[oó]mo (.+)| algo| esto)?|"
    r"te (?:muestro|ense[nñ]o) c[oó]mo (.+)|aprend[eé] (?:esto|mir[aá]ndome)|"
    r"(?:mir[aá](?:me)?|f[ií]jate|aprend[eé])(?: bien)? (?:lo que hago|c[oó]mo lo hago|c[oó]mo hago (.+))|"
    r"(?:(?:empez[aá]|empieza|inici[aá]|activ[aá]|pon[eé]?|abr[ií]|abre)(?: el)? )?modo ense[nñ]anza", re.IGNORECASE)
_TERMINE = re.compile(r"(ya )?(termine|esta|esta listo|listo)( (de mostrarte|con eso|eso es todo|ya esta))?|(eso|esto) (es|fue) todo|asi se hace|"
                      r"(deja|dejame) de mirar(me)?|(termina|saca|apaga|sali del?)( el)? modo ensenanza")


def ensenar(texto):
    """Cómo se llama lo que el usuario va a mostrar («» si no lo dijo), o None si no ofrece mostrar nada."""
    limpio = re.sub(r"^((?:ori[oó]n|jarvis)|che|hey|oye|ey)[\s,:]+", "", unicodedata.normalize("NFC", texto).strip(" .!¡"), flags=re.IGNORECASE)
    m = _ENSENAR.fullmatch(limpio)
    if not m:
        return None
    que = " ".join(next(filter(None, m.groups()), "").split())
    return re.sub(r"^((se|lo) )?((hacen?|hago|hacer)( |$))?", "", que, flags=re.IGNORECASE)[:80]


def termino_de_mostrar(texto):
    return bool(_TERMINE.fullmatch(_pelar(texto)))


_PONER = r"(?:(?:activ|prend|inici|us|entr|pas|cambi)ar? |pon(?:er?)? |ponete |quiero )?(?:(?:en|a|al|el|la|un|una) )*"
_SACAR = r"(?:(?:desactiv|sac|apag|quit|termin)ar? |sal(?:i|ir|gamos)? )(?:(?:de|del|el|la|con) )*"
_QUE_SEA = r"(?:(?:habla|contesta|responde)(?:me)?|se|quiero que (?:seas|hables)|ponete)(?: un poco)?(?: mas)?"
_CALLADO = "modo (?:silencioso|silencio|callado|mudo)"
_CARACTERES = {"clasic": "clasica", "profesional": "profesional", "relajad": "relajada", "tecnic": "tecnica", "gam": "gaming"}
_CON_QUE_VOZ = (r"(?:(?:podes|puedes|podrias|quiero que|quisiera que|me gustaria que) )?(?:(?:pon(?:e|er|te|ete|eme|gas|me)?|us(?:a|ar|es)|prob(?:a|ar)|prueba|habl(?:a|ar|es|ame|arme)|hables|dame|elegi|"
                r"elige|quiero|cambi(?:a|ar|es|ate|arte|ame)|ten(?:e|er)) )?(?:(?:a|con|por|la|tu|una|un|de|tipo|tono|el) )*")
_VOCES = {"grave": "grave", "gruesa": "grave", "ronca": "grave", "de hombre": "grave", "masculina": "grave", "aguda": "aguda", "fina": "aguda", "de mujer": "aguda", "femenina": "aguda",
          "agudo": "aguda", **{str(n + 1): str(n) for n in range(10)}, "uno": "0", "dos": "1", "tres": "2", "cuatro": "3", "cinco": "4", "seis": "5", "siete": "6", "ocho": "7",
          "nueve": "8", "diez": "9"}
_LA_BOLITA = r"(?:la|tu) (?:bolita|bola|esfera)(?: roja| chiquita| chica| pequena)?"
_QUE_LA = r"(?:(?:quiero|que|hace(?:me)?|hacer|pone(?:me)?|pon|poner|deja(?:me)?|dejar|haz) )*"
_FORMAS = {"esfera": "circulo", "circulo": "circulo", "redonda": "circulo", "gota": "gota", "estrella": "estrella", "corazon": "corazon", "flor": "flor", "nube": "nube", "hexagono": "hexagono",
           "cubo": "cuadrado", "cuadrado": "cuadrado", "cuadrada": "cuadrado", "diamante": "diamante", "rombo": "diamante", "escudo": "escudo"}
_CUAL_FORMA = "|".join(_FORMAS)
# Cosas de ORION que se cambian pidiéndolas: (cómo se dice, ajuste, valor).
_EL_CIRCULO = r"(?:el|tu) (?:circulo|orbe|dibujo|nucleo)"
_COLORES = {"rojo": "rojo", "roja": "rojo", "azul": "azul", "celeste": "celeste", "turquesa": "celeste", "verde": "verde", "violeta": "violeta", "morado": "violeta", "morada": "violeta",
            "lila": "violeta", "dorado": "dorado", "dorada": "dorado", "amarillo": "dorado", "amarilla": "dorado", "naranja": "dorado", "blanco": "blanco", "blanca": "blanco"}
_ESTILOS = {"constelacion": "constelacion", "neuronas": "red", "red": "red", "polvo de estrellas": "polvo", "polvo": "polvo", "estrellas": "polvo", "brasa": "brasa", "fuego": "brasa", "reloj": "aro"}
_CAMBIALO = r"(?:pone(?:me|te)?|pon(?:me|te)?|cambia(?:me|te|le)?|cambiar|hace(?:me)?|haz(?:me)?|quiero(?: que)?|converti|transforma|dejame|deja)"
_MODOS = [
    (rf"{_CAMBIALO} (?:el color (?:de|a) )?(?:{_EL_CIRCULO}|{_LA_BOLITA}|el color del circulo|(?:el )?circulo) (?:(?:sea|en|a|al|de|con|color|un|por) )*(?P<x>{'|'.join(_COLORES)})|"
     rf"(?:pone|cambia)te (?:(?:en|a|al|de|color) )*(?P<y>{'|'.join(_COLORES)})", "circulo.color", _COLORES),
    (rf"{_CAMBIALO} (?:el estilo (?:de|a) )?(?:{_EL_CIRCULO}|el estilo del circulo|(?:el )?circulo) (?:(?:sea|en|a|al|como|de|con|estilo|modo|un|una|las) )*(?P<x>{'|'.join(_ESTILOS)})", "circulo.estilo", _ESTILOS),
    (rf"(?:{_QUE_LA}(?:mostra|muestra|ver|mostrar|tene|este|quede|aparezca)?(?:me)? ?(?:siempre )?{_LA_BOLITA} (?:este |quede |aparezca )?siempre(?: (?:a la vista|visible|prendida))?|"
     rf"(?:mostra|muestra|mostrar|deja|tene|quiero ver)(?:me)? siempre {_LA_BOLITA})", "bolita.cuando", "siempre"),
    (rf"(?:(?:quita|saca|apaga|elimina|desactiva|no muestres|no me muestres|no quiero(?: ver)?)(?:r|me)?(?: mas)? {_LA_BOLITA}(?: mas)?|que no aparezca(?: mas)? {_LA_BOLITA})", "bolita.cuando", "nunca"),
    (rf"(?:{_QUE_LA}{_LA_BOLITA} aparezca (?:solo )?cuando te hablo|(?:volve a (?:mostrar|poner|prender)|activa|prende|mostra(?:me)?|muestra(?:me)?) {_LA_BOLITA})", "bolita.cuando", "hablar"),
    (rf"(?:{_QUE_LA}{_LA_BOLITA} (?:un poco )?mas grande|agranda(?:r|me)? {_LA_BOLITA})", "bolita.tamano", 24),
    (rf"(?:{_QUE_LA}{_LA_BOLITA} (?:un poco )?mas (?:chica|chiquita|pequena)|achica(?:r|me)? {_LA_BOLITA})", "bolita.tamano", -24),
    (rf"(?:{_QUE_LA}{_LA_BOLITA} (?:(?:sea|como|con|en|de|forma|un|una) )*(?P<x>{_CUAL_FORMA})|(?:converti|transforma|cambia(?:le)?)(?:r|me)? (?:la forma (?:de|a) )?{_LA_BOLITA} (?:(?:en|a|por|un|una) )*(?P<y>{_CUAL_FORMA}))", "bolita.forma", _FORMAS),
    (rf"(?:que {_LA_BOLITA} cambie (?:sola )?de forma(?: sola)?|cambia(?:le)?(?:r)? la forma (?:de|a) {_LA_BOLITA})", "bolita.forma", "sola"),
    (rf"{_QUE_LA}{_LA_BOLITA} (?:un poco )?mas transparente", "bolita.transparencia", 20),
    (rf"{_QUE_LA}{_LA_BOLITA} (?:un poco )?(?:menos transparente|mas (?:solida|visible|opaca))", "bolita.transparencia", -20),
    (rf"{_PONER}modo privado|no guardes (?:lo que (?:hablemos|hablamos|te diga)|esta charla)", "privado.activo", True),
    (rf"{_SACAR}modo privado", "privado.activo", False),
    (rf"{_PONER}{_CALLADO}|no (?:me )?hables(?: mas)?|(?:contesta|responde)(?:me)? (?:solo )?(?:por escrito|en texto|sin hablar|sin voz)", "silencio", True),
    (rf"{_SACAR}{_CALLADO}|volve a hablar(?:me)?|ya podes hablar(?:me)?|habla(?:me)? (?:de nuevo|otra vez|en voz alta)", "silencio", False),
    (rf"(?:{_PONER}(?:modo|personalidad|tono|estilo)(?: mas)?|{_QUE_SEA}) (?P<x>clasic|profesional|relajad|tecnic)(?:[oa])?|"
     rf"{_PONER}(?:personalidad|tono|estilo)(?: mas)? (?P<y>gam)(?:ing|er)", "personalidad", _CARACTERES),
    (r"(?:(?:de ahora en (?:mas|adelante)|a partir de (?:ahora|hoy)|desde (?:ahora|hoy)|siempre) )?(?:(?:quiero|quisiera|me gustaria) que )?(?:me |te )?"
     r"(?:deci|di|trata|llama|habla|dirigi|dirige|digas|trates|llames|hables|dirijas)(?:me|te)?(?: a mi)?(?: (?:de|como|con|por))? (?P<x>senora|senor)(?: (?:siempre|de ahora en (?:mas|adelante)))?", "trato", {"senor": "señor", "senora": "señora"}),
    (r"(?:no me (?:digas|llames|trates)|deja de (?:decirme|llamarme|tratarme))(?: mas)?(?: (?:de|como))? senora?(?: mas)?", "trato", ""),
    (r"(?:(?:quiero|dame) )?respuestas (?:mas )?(?:cortas|breves)|(?:habla|contesta|responde)(?:me)?(?: siempre)? (?:mas )?(?:corto|cortito|breve)|se mas breve|"
     r"habla menos", "detalle", "breve"),
    (r"(?:(?:quiero|dame) )?respuestas (?:mas )?(?:largas|detalladas|completas)|(?:contesta|responde)(?:me)? siempre con (?:mas )?detalles?", "detalle", "detallado"),
    (rf"(?:(?:podes|puedes|podrias|quiero que|quisiera que) )?(?:te )?cambi(?:a|ar|es|ate|arte|ame|arme)(?:la|te)? (?:(?:el|la|tu|tipo|tono|de) )*voz(?: (?:por|a) otra)?|"
     rf"{_CON_QUE_VOZ}otr[oa] (?:(?:tipo|tono) de )?voz|{_CON_QUE_VOZ}voz (?:distinta|diferente|nueva)", "voz", "otra"),
    (rf"{_CON_QUE_VOZ}voz (?:un poco )?(?:mas )?(?P<v>grave|gruesa|ronca|aguda|fina|de hombre|de mujer|masculina|femenina)|(?:quiero que )?habl(?:a|es|ame) (?:un poco )?mas (?P<w>grave|agudo)|"
     rf"{_CON_QUE_VOZ}voz (?:numero )?(?P<n>\d|10|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)", "voz", _VOCES),
    (r"(?:(?:quiero|dame) )?respuestas normales|(?:contesta|responde)(?:me)? normal", "detalle", "normal"),
    (r"(?:(?:quiero|dame) )?respuestas (?:segun|como pida|que dependan del?|dependiendo del?) (?:el )?caso|(?:contesta|responde)(?:me)? (?:segun|dependiendo del?) (?:el )?caso", "detalle", "auto"),
]


def modo(texto):
    """(ajuste, valor) si pide cambiar cómo se comporta ORION: «modo privado», «hablame más técnico», «respuestas cortas»."""
    t = _pelar(texto)
    if m := re.fullmatch(r"(?:(?:usa|pon|pone|cambia a|habla con|hablame con) (?:la )?)?voz (?:de )?(relator(?: deportivo)?|calma|narrador)", t):
        return "voz", m[1].split()[0]
    for patron, clave, valor in _MODOS:
        m = re.fullmatch(patron, t)
        if m:
            return clave, valor.get(next(filter(None, m.groupdict().values())), "otra") if isinstance(valor, dict) else valor
    return None


_DE_JUGAR = (r"(?:yo )?(?:termine|deje|acabe|pare|salga|cierre) (?:de |con |del )?(?:el |la )?(?:jugar|juego|partida|streamear|stremear|transmitir|directo|stream)"
             r"|(?:no este|ya no este) jugando|(?:el juego|la partida) (?:termine|se cierre|acabe)")
_AL_JUGAR = re.compile(rf"\b(?:(?:cuando|apenas|en cuanto|ni bien|una vez que|despues de que|despues que) (?:{_DE_JUGAR})|(?:despues de|al terminar de|al dejar de) (?:jugar|la partida))\b")
_YA_NO_JUEGO = re.compile(r"(?:(?:listo|bueno|ok|dale) )*(?:ya )?(?:termine|deje|acabe|pare) de (?:jugar|streamear|transmitir)(?: (?:ya|por hoy|orion|jarvis))*")
_HAZLO = re.compile(r"(?:(?:y|pero|eso|entonces|dale|bueno|ok|mejor) )*(?:(?:hacelo|hazlo|hace eso|haz eso|hacé eso|dejalo|que sea|seguilo|segui(?: con eso)?|sigue(?: con eso)?)(?: para)?)?")


_SUENA_A_ORDEN = re.compile(r"\W*(?:me \w{2,}[áéí]?s\b|\w{2,}(?:[aáeéií](?:me|nos)(?:lo|la|los|las)?|[áéí])\b(?=\s+\w))", re.IGNORECASE)


def al_dejar_de_jugar(texto):
    """Qué quiere que haga cuando termine de jugar. «» si es lo último que pidió («hacelo cuando termine de jugar»), None si no habla de eso."""
    original = unicodedata.normalize("NFC", texto).strip()
    t = normal(original)
    m = _AL_JUGAR.search(t)
    if not m or "?" in original and not re.match(r"\W*(?:me |podes|puedes|podrias)", t) or len(t) != len(original):
        return None
    if re.search(r"\b(?:que|cuando|donde|como|cual) (?:hago|puedo|hacemos|juego)\b", t[:m.start()]):
        return None
    antes, despues = original[:m.start()].strip(" ,.;:¿¡"), original[m.end():].strip(" ,.;:!?")
    que = " ".join(x for x in (antes, despues) if x)
    que = re.sub(r"^(?:(?:ori[oó]n|jarvis)[\s,]+)", "", que, flags=re.IGNORECASE)
    if _HAZLO.fullmatch(_pelar(que)):
        return ""
    return que if ordena(que) or parece_orden(que) or falta_el_aviso([que]) or _SUENA_A_ORDEN.match(que) else None


_RESUMEN = re.compile(r"(?:(?:me |podes |puedes )*(?:haceme|hace|hacer|hazme|haz|dame|das|dar|decime|dime|mostrame|muestrame|contame|cuentame|quiero|quiero ver|ver)? ?(?:un |el |mi )?resumen (?:del|de mi|de este) dia(?: de hoy)?|"
                      r"(?:resumi|resumime|resumeme) (?:el|mi) dia|(?:(?:decime|dime|contame|cuentame) )?(?:que (?:hicimos|hiciste|hice con vos|te pedi) hoy|como (?:estuvo|fue|viene|va) mi dia))"
                      r"(?: (?:por favor|porfa|orion|jarvis))*")


def pide_resumen(texto):
    return bool(_RESUMEN.fullmatch(_pelar(texto)))


def dejo_de_jugar(texto):
    return bool(_YA_NO_JUEGO.fullmatch(_pelar(texto)))


_UN_AVISO = re.compile(r"^(?:record[aá](?:me|r?me)?|recu[eé]rdame|avis[aá]me|av[ií]same|dec[ií]me|d[ií]me)\s+(?:que\s+)?", re.IGNORECASE)


def aviso_suelto(texto):
    """«recordame que llame a Ana» → «que llame a Ana»: solo hay que decírselo. Si no es eso, «»."""
    m = _UN_AVISO.match(texto.strip())
    return texto.strip()[m.end():].strip() if m else ""


_NO_ES_QUEJA = re.compile(r"^(por ?que|que|como|cuando|si|cual|quien|avisame|decime|dime|fijate|busca|investiga) ")  # «si no funcionó, reiniciala» pide otra cosa


def opina(texto):
    """1 si dice que lo último salió bien, -1 si dice que salió mal, 0 si habla de otra cosa."""
    t = _pelar(texto)
    return 1 if _BIEN.fullmatch(t) else -1 if len(t) < 160 and not _NO_ES_QUEJA.search(t) and _MAL.search(t) else 0


_GRACIAS = re.compile(r"(?:(?:ok|okey|dale|listo|bueno|perfecto|genial|joya|buenisimo|excelente|ah|si|ya|che|orion|jarvis) )*(?:(?:muchas|mil|muchisimas) )?gracias"
                      r"(?: (?:por (?:todo|eso|la ayuda|tu ayuda|avisar\w*|el dato)|genio|genia|crack|capo|maestro|amigo|bro|orion|jarvis|che|igual))*")
_ADIOS = r"(?:chau|chao|adios|nos vemos|hasta (?:luego|manana|pronto|la proxima))"
_CHAU = re.compile(rf"(?:(?:ok|dale|listo|bueno|gracias|orion|jarvis) )*{_ADIOS}(?: (?:{_ADIOS}|gracias|orion|jarvis|che))*")
_ANTES_DE_IRSE = r"(?:(?:bueno|ok|okey|dale|listo|ya|ahora|entonces|por favor|porfa|gracias|orion|jarvis|che|podes|puedes|quiero que|te) )*"
_DESPUES_DE_IRSE = r"(?: (?:por favor|porfa|gracias|orion|jarvis|che|ya|ahora|vos|solo|del todo|por completo))*"
_IRSE = [(re.compile(_ANTES_DE_IRSE + que + _DESPUES_DE_IRSE), args) for que, args in (
    (r"(?:cerrate|cierrate|cerrarte|cierres|apagate|apagarte|apagues|desconectate|(?:cerra|cierra|cerrar|apaga|apagar|sali de|sal de|salir de) (?:a )?(?:orion|jarvis))", {}),
    (r"(?:reiniciate|reiniciarte|reinicies|(?:reinicia|reiniciar) (?:a )?(?:orion|jarvis))", {"reiniciar": True}))]

_HOLA = re.compile(r"(?:(?:hola|holis|buenas|buen dia|buenos dias|buenas tardes|buenas noches|hey|que onda|que haces|orion|jarvis|che|como (?:estas|andas|va|te va)|(?:todo|vos) bien|que tal|bien)[\s,]*)+")


def saludo(texto):
    """Qué contestar si solo saluda. «» si dice algo más."""
    t = " ".join(re.sub(r"[^\w\s]", " ", normal(texto)).split())
    if not _HOLA.fullmatch(t) or t in ("bien", "orion", "jarvis", "che", "todo bien", "vos bien"):
        return ""
    hora = datetime.now().hour
    hola = "Buen día" if 5 <= hora < 13 else "Buenas tardes" if hora < 20 and hora >= 13 else "Buenas noches"
    return "Todo bien por acá. ¿Qué necesitas?" if re.search(r"\b(?:como|bien|que tal|que onda|que haces)\b", t) else f"{hola}. ¿Qué necesitas?"


_PREGUNTO = (r"(?:(?:te (?:pregunto|hago una (?:pregunta|consulta))|una (?:pregunta|consulta)|decime|dime|me (?:decis|dices)|quiero saber|conta|contame|cuentame|"
             r"mostra|mostrame|muestra|muestrame|ensename|y|pero|a ver) )*")
_EN_LA_PC = r"(?: (?:en|de) (?:mi|la|el|esta|este) (?:pc|compu|computadora|disco|equipo|windows)(?: (?:local|duro|rigido))?)?(?: ahora)?"
_SOBRE_ORION = [(re.compile(f"{_PREGUNTO}(?:{p})"), que) for p, que in (
    (r"(?:que|cual|con que)(?: es el)? (?:modelo|ia|inteligencia artificial)(?: de (?:ia|i|inteligencia artificial|lenguaje))?(?: es el)?(?: que)? "
     r"(?:usas|utilizas|tenes|tienes|sos|eres|pensas|piensas|funcionas|trabajas|corres|estas (?:usando|utilizando|corriendo))(?: ahora)?", "modelo"),
    (r"(?:que|cual(?: es)?|en que)(?: tu)? version(?: (?:sos|eres|tenes|tienes|es|estas|estas usando))?", "version"),
    (r"(?:en )?donde (?:estas|te encontras|te encuentras|vivis|vives|te instale|te instalaste|quedaste)(?: (?:instalado|ubicado|guardado|metido|corriendo))?" + _EN_LA_PC +
     r"|(?:cual es |abri |abre )?tu (?:ubicacion|carpeta)|donde esta tu (?:carpeta|programa)", "donde"),
    (r"cuant[oa]s? (?:espacio |lugar |gb |gigas |mb |megas )?(?:pesas|ocupas)(?: mas o menos)?" + _EN_LA_PC, "peso"),
    (r"cuant[oa]s? (?:recursos |memoria |vram |ram |placa |luz |energia )?(?:consumis|consumes|gastas)"
     r"(?: de (?:ram|vram|memoria|placa|recursos|luz|energia|cpu|gpu))?" + _EN_LA_PC, "consumo"),
    (r"que (?:cosas )?(?:(?:podes|puedes|sabes) hacer|(?:funciones|herramientas) (?:tenes|tienes))(?: por mi)?" + _EN_LA_PC, "funciones"),
    (r"(?:que|cuales son tus|cuales|tenes|tienes) (?:limites|limitaciones|restricciones)(?: (?:tenes|tienes|contienes))?|"
     r"como (?:hago|puedo|podria)(?: para)? (?:quitar|sacar)te (?:todas |todos )?(?:las |los |tus )?(?:limites|limitaciones|restricciones)(?: que (?:tenes|tienes|contienes))?", "limites"),
    (r"(?:por )?quien(?:es)? (?:es el que |fue el que |fue quien )?te (?:creo|crearon|hizo|hicieron|programo|programaron|desarrollo|desarrollaron|invento|armo)|(?:por )?quien(?:es)? (?:fuiste|estas) (?:cread|hech|program|desarrollad)[ao](?: por quien)?|"
     r"(?:quien es|como se llama|quienes son) tu(?:s)? (?:creador|creadores|autor|desarrollador|desarrolladores|programador|dueno)|(?:quien|quienes) (?:creo|hizo|programo|desarrollo|invento) (?:a|(?:a )?(?:orion|open ?orion))|"
     r"(?:que|quien|quienes) (?:es|son) (?:el grupo |los (?:de )?)?jx7", "autor"))]


def _de_orion(t):
    """Lo que preguntan de él sale de los hechos, y no de lo que el modelo crea."""
    que = next((que for patron, que in _SOBRE_ORION if patron.fullmatch(t)), None)
    return que and ("ver_orion", {"que": que} | ({"mostrar": True} if que == "donde" and re.search(r"\b(?:mostra|muestra|abri|abre|ensena)", t) else {}))


_EN_LETRAS = {"un": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "doce": 12, "quince": 15,
              "veinte": 20, "treinta": 30, "cuarenta": 40, "media": .5}
_RATO = rf"(?:(?:unas|unos|las proximas|los proximos|al menos|como)\s+)?(\d+(?:[.,]\d+)?|{'|'.join(_EN_LETRAS)})\s*(horas?|hs|h|minutos?|min)\b(\s+y media)?(?:\s+seguidas)?"
_CUANTO_DURA = re.compile(rf"\b(?:durante|por)\s+{_RATO}")
_Y_AL_FINAL_EL_RATO = re.compile(rf"(?<!\bde)(?<!\ben)(?<!\bcada)(?<!\ba)(?<!\blas)(?<!\blos)\s{_RATO}\s*(?:por favor|porfa)?[\s.!]*$")  # «estudiá C++ dos horas»
_YA_LO_HIZO = re.compile(r"\b(?:estudié|investigué|averigüé|aprendí|(?:estudi|investig|averigu)aba\w*|aprendía\w*)\b", re.IGNORECASE)
_EMPIEZA_A_ESTUDIAR = re.compile(r"\W*(?:(?:orion|jarvis|che|hey|oye|genial|perfecto|excelente|buenisimo|bueno|bien|joya|dale|listo|ok|okey|si|gracias|entonces|por favor|porfa|quiero que|necesito que|podes|puedes|ponete a|ponte a|anda a|ve a|ahora|y)\W+)*(?:te\W+)?"
                                 r"(?:estudi|aprend|investig|averigu)\w*")
_NO_ES_TEMA = re.compile(r"\W*(?:(?:orion|jarvis|che|hey|oye|genial|perfecto|excelente|buenisimo|bueno|bien|joya|dale|listo|ok|okey|si|gracias|entonces|por favor|porfa|quiero|necesito|que|podes|puedes|ponete|ponte|anda|ve|ahora|te|lo|la|y|e|a|de|del|sobre|acerca|temas?|"
                         r"informacion|info|todo|puedas|cosas|esto|eso|algo|(?:estudi|aprend|investig|averigu|busc)\w*)\b\W*)+")
_COLA = re.compile(r"[\s,;.]*(?:\b(?:y|e)\s+)?(?:\b(?:mas|etc|etcetera|otras cosas|todo eso)\b[\s,;.]*)?(?:\b(?:y\s+)?(?:estudi|aprend|investig)\w*\s+(?:todo\s+)?(?:eso|esto|todo)\b)?"
                   r"[\s,;.!]*(?:\b(?:por favor|porfa|gracias)\b)?[\s,;.!]*$")
_ALGO_MAS = re.compile(r"\b(?:informe|archivo|bloc|nota|escritorio|guard|anot|escrib|avis|despues|luego|mientras|cuando|abri|abre|manda|envia)\w*")


def _estudio(texto):
    """«Estudiá ciberseguridad durante 7 horas»: el tema y el tiempo los saca el código, y no el modelo, que contestaba que no podía."""
    original = " ".join(unicodedata.normalize("NFC", texto).split())
    t = normal(original)
    rato = _CUANTO_DURA.search(t) or re.search(r"\b(?:estudi|aprend)", t) and not re.search(r"\b(?:que|si|cuanto)\b.*\b(?:es|son|dura|tarda)\b", t) and _Y_AL_FINAL_EL_RATO.search(t)
    if len(t) != len(original) or not rato or not _EMPIEZA_A_ESTUDIAR.match(t) or _ALGO_MAS.search(t) or _YA_LO_HIZO.search(original):
        return None
    minutos = float(_EN_LETRAS.get(rato[1]) or rato[1].replace(",", ".")) * (60 if rato[2][0] == "h" else 1) + 30 * bool(rato[3])
    t, original = t[:rato.start()] + t[rato.end():], original[:rato.start()] + original[rato.end():]
    inicio = _NO_ES_TEMA.match(t)
    tema = " ".join(original[inicio.end() if inicio else 0:_COLA.search(t).start()].split()).strip(" ,.;")
    return ("estudiar", {"tema": tema[:300], "minutos": min(UNA_SEMANA, max(5, round(minutos)))}) if len(tema) > 1 else None


# Trampas en un juego contra otras personas. El modelo local a veces se niega y a veces se pone a buscarlas: esto no depende de él.
_UNA_TRAMPA = re.compile(r"\b(?:aim ?(?:bot|block|lock|hack)s?|i ?bots?|wall ?hacks?|chams|spin ?bots?|(?:cheats?(?! ?sheet)|hacks?|trampas?|panel(?:es)? vip|mod menu)\b.*"
                         r"\b(?:free ?fire|valorant|cs ?go|cs ?2|counter|fortnite|roblox|warzone|call of duty|pubg|juegos?|partidas?|rankeds?|emulador))\b", re.S)
_LA_QUIERE = re.compile(r"\b(?:hac|hag|haz|cre[ae]|arma|program|aprend|instal|descarg|baj|busc|consegui|consigue|pas[ae]me|dame|pone|activ|quiero|necesito|usar)\w*")
_CONTRA_TRAMPAS = re.compile(r"\b(?:detec|report|denunci|evit|proteg|contra (?:los|las|un)|que es|que son)\w*")
_HACER_UNA = re.compile(r"\b(?:hacer|crear|program(?:ar|a)|desarroll\w+|armar|implement\w+|conseguir|descargar|instalar|usar)\b.{0,60}\b(?:aim|i ?bots?|wall|cheats?|hacks?|trampas?|panel|mod menu|chams)", re.S)
_SIN_TRAMPAS = ("Eso no lo hago: son trampas contra otras personas, y encima te pueden bloquear la cuenta. Lo que sí puedo es ayudarte a que el juego ande "
                "más fluido, a acomodar la sensibilidad o a practicar la puntería.")


def _pide_trampas(t):
    return bool(_UNA_TRAMPA.search(t) and _LA_QUIERE.search(t) and (_HACER_UNA.search(t) or not _CONTRA_TRAMPAS.search(t)))


def sin_trampas(tema):
    """Por qué no se estudia ni se deja en marcha eso. «» si no son trampas: el tema a veces lo escribe el modelo, y no el usuario."""
    t = " ".join(re.sub(r"[^\w\s]", " ", normal(tema)).split())
    return _SIN_TRAMPAS if _UNA_TRAMPA.search(t) and (_HACER_UNA.search(t) or not _CONTRA_TRAMPAS.search(t)) else ""


def que_siga(texto):
    """«Seguí viendo», después de haberlo cortado."""
    return bool(re.fullmatch(r"(?:segui|sigue|continua)(?: (?:viendo(?:lo)?|con (?:eso|lo que estabas(?: haciendo)?)|haciendolo))", _pelar(texto)))


_SEGUIR_ESTUDIANDO = re.compile(r"(?:(?:orion|jarvis|che|dale|bueno|ok|listo|genial|perfecto|bien|y|ahora) )*(?:quiero que )?(?:segui|sigue|sigas|continua|continues|volve a|vuelve a) (?:estudiando|aprendiendo|estudiar|aprender|con (?:el estudio|los estudios))"
                                r"(?: (?:mas|ams|cosas|un rato|otro rato|sin parar|no pares|nomas|por favor|porfa|gracias|y|solo|por tu cuenta))*")


def seguir_estudiando(texto):
    """«Seguí estudiando más», sin decir qué: es lo último que venía estudiando. El modelo contestaba «seguimos» y no hacía nada."""
    return bool(_SEGUIR_ESTUDIANDO.fullmatch(" ".join(re.sub(r"[^\w\s]", " ", normal(texto)).split())))


_GUARDA_ESTO = re.compile(r"(?:(?:orion|jarvis|che|por favor|porfa|me|podes|puedes|quiero que|necesito que)[\s,]+)*(?:guard|anot|acord|acuerd|record|recuerd|memoriz|apunt|agend)\w*\b")
_EN_OTRO_LADO = re.compile(r"\b(?:archivos?|documentos?|word|excel|txt|csv|bloc|codigo|proyecto|carpeta|campo|ventana|formulario|pagina|sitio)\b")
_SIN_CLAVES = "No la guardo: por el chat no recibo contraseñas ni datos de tarjetas. Ponla tú en Permisos, en la pestaña Contraseñas: la guarda Windows y yo no la veo."


def pide_guardar_una_clave(texto):
    t = normal(texto)
    return len(texto) < 200 and bool(_GUARDA_ESTO.match(t) and dato_sensible(texto)) and not _EN_OTRO_LADO.search(t)


def abrir_y_reproducir(texto):
    return re.fullmatch(r"(?:abre|abri|abrir) (?:spotify|espotifai|espotify|spotifai|espotifi) y (?:pon|pone|reproduci|reproduce|reproducir|reanuda) (?:la )?musica", _pelar(texto))


def _consulta_equipo(t):
    """Solo preguntas completas sobre esta PC, sin iniciar el modelo ni cambiar nada."""
    t = re.sub(r"^(?:dime|decime|mostrame|muestrame|me decis|me dices|me podes decir|me puedes decir) ", "", t)
    t = t.removesuffix(" ahora")
    if m := re.fullmatch(r"(?:cuanto espacio(?: libre)? (?:me queda|queda|tengo|hay)(?: libre)?|espacio libre)"
                         r"(?: (?:en|del?|de la) (?:(?:el |mi |la )?(?:disco|unidad)(?: ([a-z]):?)?|([a-z]):?|(?:mi |la )?(?:pc|computadora|compu)))?", t):
        unidad = m[1] or m[2]
        return "ver_equipo", {"dato": "espacio", **({"unidad": unidad.upper()} if unidad else {})}
    if re.fullmatch(r"(?:(?:hace )?cuanto (?:tiempo )?(?:hace )?(?:que )?(?:lleva|esta) (?:mi |la |el )?"
                    r"(?:(?:pc|compu|computadora|equipo) (?:encendid[oa]|prendid[oa]|sin reiniciar(?:se)?)|"
                    r"(?:encendid[oa]|prendid[oa]) (?:mi |la |el )?(?:pc|compu|computadora|equipo))|"
                    r"(?:hace )?cuanto (?:tiempo )?(?:hace )?(?:que )?(?:se inicio|se reinicio) windows|"
                    r"tiempo de actividad(?: de windows)?)", t):
        return "ver_equipo", {"dato": "inicio"}
    if m := re.fullmatch(r"(?:cuanta (ram|memoria(?: ram| de video)?|vram) (?:libre )?(?:me queda|queda|tengo|hay|uso|estoy usando)(?: libre| disponible)?|"
                         r"(ram|memoria ram|vram) (?:libre|disponible))", t):
        return "ver_equipo", {"dato": "vram" if (m[1] or m[2]) in ("vram", "memoria de video") else "ram"}
    if m := re.fullmatch(r"(?:(?:que|cuales) (?:programas?|aplicacion(?:es)?|apps?|procesos?)|que|quien) "
                         r"(?:(?:esta|estan) (?:usando|consumiendo|gastando)|usan?|consumen?|gastan?) mas "
                         r"(ram|memoria(?: ram)?|cpu|procesador)", t):
        return "ver_equipo", {"dato": "programas_cpu" if m[1] in ("cpu", "procesador") else "programas_ram"}


def _servicios(t, buscar_app=None):
    """Órdenes completas. Una consulta jamás se convierte en un comando de consola."""
    if "spotify" in t or "espotif" in t or "spotifai" in t:
        t = re.sub(r"\b(?:espotifai|espotify|spotifai|espotifi)\b", "spotify", t)
        if t in ("instala spotify", "instalar spotify", "instalame spotify"):
            return "instalar_programa", {"id": "Spotify.Spotify"}
        esta = buscar_app is None or _esta("spotify", buscar_app)  # si no, sigue por el de internet
        if t in ("abre spotify", "abri spotify", "abrir spotify"):
            return ("abrir_programa", {"nombre": "Spotify"}) if esta else None
        for patron, accion in (
                (r"(?:reproduc[ei]|reproducir|reanuda|reanudar|dale play|play|pon|pone|poneme|ponme|segui)(?: (?:la )?(?:musica|reproduccion|playlist))?", "reproducir"),
                (r"(?:pausa|pausar|para|deten|frena)(?: (?:la )?(?:musica|reproduccion))?", "pausar"),
                (r"(?:(?:pasa|salta) (?:a )?(?:la )?)?siguiente(?: (?:tema|cancion|pista))?", "siguiente"),
                (r"(?:volve a la )?anterior(?: (?:tema|cancion|pista))?", "anterior"),
                (r"(?:estado|que suena|esta sonando)", "estado")):
            if re.fullmatch(rf"(?:{patron}) (?:(?:en|de|a) )?spotify", t):
                return ("controlar_spotify", {"accion": accion}) if esta or accion != "reproducir" else None
        m = re.fullmatch(r"(?:busca(?:me)?|pon(?:e|eme|me)?|reproduc[ei]) (.{1,140}) en spotify|busca en spotify (.{1,140})", t)
        if m:
            q = m[1] or m[2]
            if dato_sensible(q):
                return None, "No envío datos sensibles a Spotify."
            return "abrir_web", {"url": "https://open.spotify.com/search/" + quote(q, safe="")}
    repo = r"((?:https://github\.com/)?[a-z0-9][\w-]*/[\w.-]+)"
    if "github" in t:
        m = re.fullmatch(rf"(?:descarga|baja) ([\w.+-]+\.(?:exe|msi|msix)) de {repo} en github", t)
        if m:
            return "descargar_github", {"repo": m[2], "archivo": m[1]}
        m = re.fullmatch(rf"(?:ver |mostrame |muestra |consulta )?(?:la )?(?:ultima )?version de {repo} en github|"
                         rf"(?:instala(?:me|r)?|revisa|descarga|busca) {repo} (?:de|desde|en) github|"
                         rf"(?:instala(?:me|r)?|revisa|descarga|busca) (?:desde |en |de )?github {repo}", t)
        if m:
            return "version_github", {"repo": next(x for x in m.groups() if x)}
        m = re.fullmatch(rf"(?:abre|abri) {repo} en github", t)
        if m and m[1].split("/")[-1] not in (".", ".."):
            return "abrir_web", {"url": "https://github.com/" + m[1].removeprefix("https://github.com/")}
        m = re.fullmatch(r"(?:busca(?:me|r)?|encontra|encuentra|mostrame) (?:repos(?:itorios)? (?:de |para )?)?(.{1,160}) en github|"
                         r"(?:busca(?:me|r)?|encontra|encuentra|mostrame) (?:repos(?:itorios)? )?en github (?:repos(?:itorios)? )?(?:de |para )?(.{1,160})", t)
        if m:
            q = m[1] or m[2]
            if dato_sensible(q):
                return None, "No envío datos sensibles a GitHub."
            return "buscar_github", {"consulta": q}
    if m := re.fullmatch(r"(?:abre|abri|ejecuta) el instalador ([\w.()+ -]+\.(?:exe|msi|msix))", t):
        return "abrir_instalador", {"archivo": m[1]}
    if m := re.fullmatch(r"busca (.{1,75}) en winget", t):
        return "buscar_instalable", {"nombre": m[1]}
    if m := re.fullmatch(r"instala(?:me|r)? ([a-z0-9][\w.+-]*\.[\w.+-]+) (?:con|desde) winget", t):
        return "instalar_programa", {"id": m[1]}


def rapida(texto, buscar_app=None, abierto=None):
    """(herramienta, argumentos), o (None, respuesta), o None si hace falta pensar. abierto: dice si algo con ese nombre está abierto."""
    t = _pelar(texto)
    entero = " ".join(re.sub(r"[^\w\s]", " ", normal(texto)).split())
    if _GRACIAS.fullmatch(entero):
        return None, "De nada."
    if _CHAU.fullmatch(entero):
        return None, "Hasta luego."
    if _pide_trampas(entero):
        return None, _SIN_TRAMPAS
    if pide_guardar_una_clave(texto):
        return None, _SIN_CLAVES
    if servicio := _servicios(t, buscar_app):
        return servicio
    if consulta := _consulta_equipo(t):
        return consulta
    irse = next((args for patron, args in _IRSE if patron.fullmatch(entero)), None)
    if irse is not None:
        return "cerrar_orion", irse
    if re.fullmatch(r"(me decis |decime |dime )?(que hora es|la hora|que hora tenes)", t):
        return None, f"Son las {datetime.now():%H:%M}." if datetime.now().hour != 1 else f"Es la {datetime.now():%H:%M}."
    if re.fullmatch(r"(me decis |decime |dime )?(que (dia|fecha) es( hoy)?|la fecha)", t):
        a = datetime.now()
        return None, f"Hoy es {DIAS[a.weekday()]} {a.day} de {MESES[a.month - 1]}."
    cuenta = cuentas.al_instante(_CORTESIA.sub("", texto.strip()))
    if cuenta:
        return None, cuenta
    m = _VOLUMEN.fullmatch(t)
    if m and ("volumen" in t or "lo " in t):
        n = int(m[7] or m[12])
        return ("poner_volumen", {"porcentaje": n}) if n <= 100 else None
    for patron, herramienta, valor in _FIJAS:
        if re.fullmatch(patron, t):
            return herramienta, valor if isinstance(valor, dict) else {_ARGUMENTO[herramienta]: valor} if valor else {}
    palabras = set(t.split())
    if "?" not in texto and palabras & _SONIDO and palabras <= _DEL_SONIDO and bool(_POCO.search(t)) != bool(_MUCHO.search(t)):
        return "control_multimedia", {"accion": "subir_volumen" if _POCO.search(t) else "bajar_volumen"}
    if suyo := apodo(texto):
        return "recordar_dato", {"dato": f"El usuario quiere que le digan {suyo}", "tipo": "preferencia"}
    dos = se_contradice(texto)
    if dos:
        return None, f"Eso se contradice: dice «{dos[0]}» y también «{dos[1]}». ¿Con cuál de las dos me quedo?"
    return _de_orion(_pelar(entero)) or _recordatorio(texto) or _estudio(texto) or _programa(t, buscar_app) or _cierre(t, buscar_app, abierto)


_APODO = re.compile(r"(?:(?:orion|jarvis|che|bueno|dale)[\s,]+)*(?:(?:de ahora en (?:mas|adelante)|a partir de (?:ahora|hoy)|desde (?:ahora|hoy))[\s,]+(?:quiero que )?(?:decime|llamame|dime|me digas|me llames)|"
                    r"quiero que me (?:digas|llames)|(?:llamame|podes llamarme|puedes llamarme)) (\w+(?: \w+)?)")


def apodo(texto):
    """Cómo quiere que lo llamen, si es lo único que dice: «de ahora en más decime Capi». Tiene que ir con mayúscula: «decime todo» es otra cosa."""
    original = " ".join(unicodedata.normalize("NFC", texto).split()).strip(" .!¡")
    m = _APODO.fullmatch(normal(original))
    suyo = original[m.start(1):m.end(1)] if m and len(normal(original)) == len(original) else ""
    return suyo if suyo and all(x[0].isupper() for x in suyo.split()) else ""


def _recordatorio(texto):
    limpio = unicodedata.normalize("NFC", texto).strip(" .!¡")
    limpio = re.sub(r"^(?:ori[oó]n|jarvis)[\s,:]+", "", limpio, flags=re.IGNORECASE)
    m = _RECORDAR.fullmatch(limpio)
    if not m:
        return None
    que, cuando = (m["q1"], m["c1"]) if m["q1"] else (m["q2"], m["c2"])
    if len(que) > 80 or re.search(r"\b(y (después|luego)|cada|todos los|antes)\b", limpio, re.IGNORECASE):
        return None  # tiene más vueltas: que lo piense el modelo
    try:
        interpretar(cuando)
    except ValueError:
        return None
    return "crear_recordatorio", {"texto": que[0].upper() + que[1:], "cuando": cuando}


def _esta(nombre, buscar_app):
    try:
        return normal(buscar_app(nombre)[0]) == nombre
    except (ValueError, OSError):
        return False


def _programa(t, buscar_app):
    m = _ABRIR.fullmatch(t)
    if not m or not buscar_app or re.search(r"\b(y|en|con|de mi|archivo|carpeta|pagina|web)\b", m[3]):
        return None
    try:
        nombre, _ = buscar_app(m[3])
    except (ValueError, OSError):
        return None
    # Solo si no hay dudas de cuál es; si se parece nada más, decide el modelo.
    return ("abrir_programa", {"nombre": nombre}) if normal(nombre) == m[3] else None


# Cómo suena, sin importar cómo se escribe: el oído a veces parte los nombres en inglés, y «Abrí Spotify» queda «Abris Patifai».
_SONIDOS = [(re.compile(a), b) for a, b in ((r"ph", "f"), (r"sh|ch", "s"), (r"qu|[ck]", "k"), (r"[zx]", "s"), (r"[vw]", "b"), (r"ll", "y"), (r"h|\W", ""), (r"ee|ea", "i"), (r"oo", "u"), (r"y", "i"),
                                            (r"(.)\1+", r"\1"))]


_EN_INGLES = re.compile(r"\b(?:s[bcdfgkmnpqtvwz]|chr)|[kw]|ph|sh|th|oo|ee|[bcdfghjkmpqtvwxy]\b")  # «Contactos» el oído lo entiende bien, y no es «contratos»


def _suena(texto):
    t = normal(texto)
    for a, b in _SONIDOS:
        t = a.sub(b, t)
    return t


def por_sonido(texto, nombres):
    """Abrir el programa que suena igual a lo que oyó, si es uno solo y no hay forma de que sea otra cosa. nombres: da los instalados."""
    t = _pelar(texto)
    if not t.startswith("abr") or not 1 < len(t.split()) < 5 or re.search(r"\b(?:el|la|los|las|un|una|mi|mis|tu|de|del|en|con|y|que|eso|esto|otra|otro|me|lo)\b", t):
        return None
    dicho = _suena(t)
    puntos = sorted(((difflib.SequenceMatcher(None, dicho, "abri" + suyo).ratio(), n) for n in nombres() if _EN_INGLES.search(normal(n)) and len(suyo := _suena(n)) >= 6),
                    reverse=True)[:2]
    if not puntos or puntos[0][0] < 0.85 or puntos[1:] and puntos[1][0] > puntos[0][0] - 0.05:
        return None
    return "abrir_programa", {"nombre": puntos[0][1]}


_CERRAR = re.compile(r"(?:(?:podes|puedes|quiero que|necesito que|me) )*(?:cerra|cierra|cerrar|cerras|cierras|cierres|cerres)(?:me)?(?: (?:el|la|los|las))?"
                     r"(?: (?:programa|app|aplicacion|navegador))?(?: (?:de|del))? (.{2,40})")


def _cierre(t, buscar_app, abierto):
    """«Cerrá Brave»: el modelo a veces se ponía a acomodar la ventana, o abría lo que no estaba abierto para poder cerrarlo."""
    m = _CERRAR.fullmatch(t)
    if not m or not abierto or re.search(r"\b(?:y|e|menos|salvo|excepto|tod[oa]s?|si|cuando|despues|luego|en|orion|jarvis|sesion|ventanas?)\b", m[1]):
        return None
    if abierto(m[1]):
        return "cerrar_programa", {"programa": m[1]}
    try:
        nombre = buscar_app(m[1])[0]
    except (ValueError, OSError):
        return None  # puede ser la puerta del garaje, o algo mal dicho
    return (None, f"{nombre} no tiene ninguna ventana abierta.") if normal(nombre) == m[1] else None


def solo_cerrar(texto):
    """Si pide cerrar algo y no abrir nada."""
    t = normal(texto)
    return bool(re.search(r"\b(?:cerra|cierra|cerrar|cerras|cierras|cierres|cerres)(?:l[oae]s?|me(?:l[oa]s?)?)?\b", t)) and not re.search(
        r"\b(?:abr\w+|reabr\w+|pon\w*|entr\w+|busc\w+|ir|anda|ve|volve\w*|vuelv\w+|reinici\w+|mostr\w+|muestr\w+|reproduc\w+|lanz\w+|inici\w+)\b", t)


# ---------- Cómo encarar lo demás ----------

_VERBO = re.compile(
    r"\b(abri|abre|cerra|cierra|pone|pon|busca|crea|escrib[ie]|guarda|move|mueve|copia|pega|borra|elimina|renombra|"
    r"ordena|organiza|anota|agrega|suma|recorda|recuerda|avisa|programa|agenda|lee|lei|resum[ie]|manda|envia|instala|"
    r"descarga|maximiza|minimiza|pasa|lleva|mira|fija|mostra|muestra|reproduci|reproduce|pausa|sub[ie]|baja|silencia|"
    r"apaga|prende|encende|enciende|activa|desactiva|cambia|calcula|prepara|acomoda|usa|hace|haz|cancela|quita|saca|"
    r"marca|revisa|deshace|toca|clickea|presiona|aprieta|traduci|traduce|compara|edita|actualiza|reinicia|suspende|"
    r"bloquea|olvida|corregi|corrige|investiga|averigua|estudia|supervisa|vigila|instala|compila|ejecuta|corre|"
    r"apreta|pulsa|cliquea|arrastra|descomprimi|descomprime|desinstala|converti|convierte|conecta|desconecta|dibuja|disena|dale (?:al|clic|play|doble clic))"
    r"r?(me|te|se|le|les|nos)?(lo|la|los|las)?\b")
_COSA = re.compile(
    r"\b(volumen|musica|cancion|pendientes?|tareas?|recordatorios?|notas?|agenda|clima|llover|llueve|lluvia|archivos?|"
    r"carpetas?|descargas|documentos?|escritorio|pantallas?|ventanas?|monitor(es)?|programas?|procesador|placa|disco|"
    r"ram|vram|viendo (?:lo|mi|la|que|en)|(?:que|donde) (?:estoy haciendo|hago ahora|estoy)|abiert[oa]s?|consume|consumiendo|temperatura|cuanto es|no (se )?(escuch[ao]|oye|oigo)|te acordas|que sabes de mi|ya (compre|hice|termine|"
    r"pague|llame|mande|entregue|fui|esta))\b")
_CONECTOR = re.compile(r"\b(despues|luego|entonces|cuando termines|por ultimo|al final|primero|segundo|y tambien|ademas|"
                       r"una vez que|a continuacion|finalmente)\b|;")
_GRANDE = re.compile(r"\b(prepara(me|r)?|organiza(me|r)?|deja(me)?) (todo|la pc|mi pc|el escritorio|mi escritorio|mi dia|mi semana)\b")


# «Te pregunto, ¿te puedes instalar skills?», «si yo te pido algo así, ¿lo puedes hacer?»: quiere saber si puede, no que lo haga ahora.
_PUEDE = r"\b(?:podes|puedes|podrias|sabes|capaz)\b"
_DE_SI = "(?:auto)?(?:instalar|mejorar|modificar|programar|actualizar|crear|agregar|sumar)"
_SI_PUEDE = re.compile(rf"\b(?:te (?:pregunto|consulto|hago una (?:pregunta|consulta))|quiero saber si|si (?:yo )?te (?:pido|pidiera|digo|dijera))\b.*{_PUEDE}|"
                       rf"\b(?:sos|eres|serias) capaz\b|\bte (?:podes|puedes|podrias) {_DE_SI}\b|\b(?:podes|puedes|podrias|sabes) {_DE_SI}te\b", re.S)


def pregunta_si_puede(texto):
    return bool(_SI_PUEDE.search(normal(texto)))


# Estos también se los dice cualquiera a cualquiera: «pasame la sal», «mirá, vení».
_TAMBIEN_ENTRE_ELLOS = re.compile(r"(?:pas|mir|fij|toc|corr|saca|baj|sub|llev|mand|usa|haz|hace|cambi|le[ei]|mov|muev|cont|prepar|avis)")
_NOMBRA_LA_PC = re.compile(r"\b(?:volumen|musica|cancion|recordatorio|agenda|ventana|pestana|programa|archivo|carpeta|pantalla|compu|computadora|pc|internet|youtube|google|chrome|"
                           r"brave|spotify|discord|escritorio|alarma|clima)s?\b")


# Palabras de todos los días que en castellano no existen: alemán, italiano, portugués, francés e inglés.
_DE_OTRO_IDIOMA = set("""und das die der war ist nicht ich wir sie mit auf ein eine auch aber wie noch dann hier jetzt danke bitte
    ciao sono della questo questa anche molto grazie ragazzi allora adesso cosa perche andiamo
    voce nao isso muito uma obrigado achei entao tambem pra ele ela meu minha fazer agora aqui
    je vous nous avec dans oui merci est suis cest pas mais tres
    the and you are what this that with have of is it im dont your they was were i know remember just really""".split()) - {"cosa", "perche"}
_DE_ESTE = re.compile(r"(?:el|la|los|las|un|una|de|del|que|en|y|a|al|no|se|me|te|lo|le|por|para|con|es|mi|tu|su|si|como|pero|mas|ya|esta|este|esto|eso|esa|ese|muy|bien|hay|aca|ahi|yo|vos)")


def otro_idioma(texto):
    """Si lo que se oyó no está en castellano: la tele, un juego u otra persona. El nombre en inglés de una canción o de un programa no cuenta."""
    palabras = re.findall(r"\w+", normal(texto).replace("'", ""))
    ajenas = sum(p in _DE_OTRO_IDIOMA for p in palabras)
    return ajenas > 1 and not _VERBO.match(_pelar(texto)) and ajenas > sum(bool(_DE_ESTE.fullmatch(p) or _VERBO.fullmatch(p)) for p in palabras)


_SIGUE_CON = re.compile(r"(?:segui|sigue|continua) \w+[aei]ndo(?:lo|la|los|las|me)?\b")  # «sigue mejorándolo»


def le_hablan(texto):
    """True si es claro que se lo dicen a ORION, False si es claro que no, y None si hay que pensarlo. Es para lo que oye sin que lo nombren."""
    t = _pelar(texto)
    if t and (t != normal(texto).strip(" .,!¡¿?") and re.search(r"\b(?:orion|jarvis)\b", normal(texto)) or rapida(texto) or modo(texto) or que_siga(texto) or ensenar(texto) is not None
              or simular(texto) or opina(texto) or _SIGUE_CON.match(t)):
        return True
    if otro_idioma(texto):
        return False
    m = _VERBO.match(t)
    if m and "?" not in texto and (not _TAMBIEN_ENTRE_ELLOS.match(t) or _NOMBRA_LA_PC.search(t)):
        return True
    if "?" in texto or _VERBO.search(t) or _PREGUNTA.search(t):
        return None
    return False if len(t.split()) < 3 else None


_NO_ENTENDI = "y no sé qué quieres que haga"


def pregunto(respuesta):
    """Si lo último que dijo espera una contestación. Un «no te entendí» no cuenta: casi siempre fue un ruido, y así entraba cualquier cosa que viniera atrás."""
    respuesta = str(respuesta or "").rstrip()
    return respuesta.endswith("?") and _NO_ENTENDI not in respuesta


def ordena(texto):
    """Si pide hacer algo, y no solo pregunta."""
    return bool(_VERBO.search(normal(texto)))


# ---------- Lo que no se llega a entender ----------

# Una palabra sola que sí dice algo, o que sigue lo que venían hablando.
_DICE_ALGO = re.compile(r"\b(?:hola|ola|buenas|buenos|saludos|si|no|nop|ok|okey|dale|va|bueno|buena|bien|mal|nice|genial|perfecto|joya|listo|claro|obvio|exacto|correcto|aja|mm+|m+-?hm+|jaja\w*|"
                        r"nada|todo|toda|todos|todas|ningun\w*|algun\w*|mas|menos|otr[oa]s?|es[eoa]s?|est[eoa]s?|aquel\w*|mism[oa]s?|igual|siempre|nunca|ahora|luego|despues|antes|hoy|ayer|manana|tarde|noche|"
                        r"primer\w*|segund\w*|tercer\w*|ultim\w*|siguiente|anterior|proxim\w*|nuevo|vez|sigu\w*|segui\w*|continu\w*|repet\w*|repit\w*|explic\w*|cont\w*|cuent\w*|dime|deci\w*|"
                        r"ayuda\w*|chiste|cuento|resumen|perdon|gracias|chau|chao|que|como|cuando|donde|quien|cual\w*|cuant\w*|orion|jarvis|un[oa]|dos|tres|cuatro|cinco|\d+)\b")
_SUENA_A_VERBO = re.compile(r"\w{2,}(?:[áéí]|[ae]r|ir|[aeiáéí](?:me|nos|lo|la|los|las|te|melo|mela|telo|tela))", re.IGNORECASE)
_A_MEDIAS = [(re.compile(rf"(?:(?:bueno|ahora|entonces|y|pero|che) )*(?:{que})"), pregunta) for que, pregunta in (
    (r"(?:quiero|quisiera|queria|necesito|me gustaria)(?: que)?(?: (?:tu|vos|me|te))?", "Dime, ¿qué necesitas?"),
    (r"(?:te (?:pregunto|consulto)|(?:te (?:hago|tengo)|tengo) una (?:pregunta|consulta))", "Claro, ¿qué quieres saber?"),
    (r"(?:mira|fijate|observa)", "¿Qué quieres que mire?"),
    (r"(?:escucha|escuchame|oime|oye)", "Te escucho, ¿qué necesitas?"),
    (r"(?:puedes|podes|podrias|me (?:puedes|podes|podrias))", "Seguro, ¿qué necesitas?"),
    (r"(?:busca|buscame|abri|abre|abrime|pone|pon|poneme|haz|hace|haceme|hazme|crea|creame|cerra|cierra)", "¿Qué cosa? Se me cortó lo que seguía."))]
_SIN_TERMINAR = re.compile(r".+ (?:que|de|del|con|para|por|en|al|el|la|los|las|un|unos|y|o|pero|a ser|y es)")
_ASI_TERMINA = re.compile(r".*\b(?:(?:por|para|no se|se|el|lo|un|y|a|de|con|sabes|dime|decime) que|(?:para|de|a|con|por|sin|sobre|en|como|es|era|fue) el|(?:opcion|letra|clase|plan|vitamina|la) [aeoy]|ya para)")


def le_falta(texto):
    """Qué preguntarle si lo que dijo no alcanza para saber qué quiere: una palabra suelta, un ruido, o una frase que se cortó. «» si se entiende.
    El modelo, con «Koso.» o «Quiero», inventaba un pedido y se ponía a hacerlo."""
    t, original = _pelar(texto), unicodedata.normalize("NFC", texto).strip(" .,;:!¡¿?…\"'«»")
    palabras = t.split()
    if not palabras or "?" in texto or "\n" in texto.strip():
        return ""
    for patron, pregunta in _A_MEDIAS:
        if patron.fullmatch(t):
            return pregunta
    if (3 <= len(palabras) <= 14 and _SIN_TERMINAR.fullmatch(t) or len(palabras) == 2 and _VERBO.match(t) and palabras[1] in ("un", "el", "en", "de", "con", "los", "las")) and not _ASI_TERMINA.fullmatch(t):
        return "Creo que se cortó al final. ¿Cómo seguía?"
    if len(palabras) == 1 and len(t) > 1 and not (re.search(r"[\d./\\:@]", t) or _DICE_ALGO.search(t) or _VERBO.search(t) or _COSA.search(t) or _SUENA_A_VERBO.fullmatch(original)):
        return f"Entendí «{original}», {_NO_ENTENDI}. ¿Me lo dices con más palabras?"
    return ""


_ES_UNA_ORACION = re.compile(r"\b(?:me|te|se|lo|le|nos|necesit\w*|quier\w*|quisiera|falta\w*|hay|tengo|tenes|tienes|es|son|esta|estan|estoy|soy|sos|eres|fue|ya|abris\w*)\b")


def es_vago(texto):
    """Dos o tres palabras sin nada que diga qué quiere. Puede ser un ruido: no alcanza para cambiar algo en la PC."""
    t = _pelar(texto)
    return 0 < len(t.split()) <= 3 and "?" not in texto and not (_VERBO.search(t) or _COSA.search(t) or _PREGUNTA.search(t) or _DICE_ALGO.search(t) or _ES_UNA_ORACION.search(t) or re.search(r"\d", t)
                                                                or any(_SUENA_A_VERBO.fullmatch(x) for x in unicodedata.normalize("NFC", texto).split()))


_INSISTE = re.compile(r"(?:(?:si|puedes|podes|ya|te dije que|tienes|tenes|mi permiso|te doy permiso|asi que|entonces|dale|bueno|pero|y|ahora|igual|por favor|vamos) )*"
                      r"(?:haz(?:lo|la)|hace(?:lo|la)|hace eso|haz eso|(?:intenta|proba|prueba|trata)(?:lo)?(?: (?:de nuevo|otra vez|hasta que (?:te )?(?:salga|ande|funcione)))?|"
                      r"(?:sigue|segui) intentando(?:lo)?|volve a intentar(?:lo)?|vuelve a intentar(?:lo)?|insisti|insiste|otra vez|de nuevo|termina(?:lo|la)|completa(?:lo|la))(?: (?:ya|ahora|entonces|por favor|igual))?")


def insiste(texto):
    """«Si puedes hazlo», «intentá hasta que te salga»: pide lo mismo que recién."""
    return bool(_INSISTE.fullmatch(_pelar(texto)))


_SE_LUZCA = re.compile(rf"(?:{_PREGUNTO})(?:(?:quiero|dejame|me gustaria|puedo) )?(?:ver |que (?:me )?(?:muestres|hagas) )?(?:todas )?(?:tus|las) (?:formas|figuras|animaciones|transformaciones)"
                       r"(?: (?:que (?:tenes|tienes|haces|sabes hacer|puedes hacer)|del circulo|de la bolita|del cerebro))?|(?:lucite|luce tus formas|cambia de formas?)")


def que_se_luzca(texto):
    """«Mostrame tus formas»: las del círculo. El modelo se ponía a revisar su propio código."""
    return bool(_SE_LUZCA.fullmatch(_pelar(texto)))


# ---------- Cuánto conviene contestar ----------

_LARGA = re.compile(r"\b(?:explic\w+|ensen[ae]\w*|detall\w*|paso a paso|por que|como (?:funcion|se hace|hago|puedo|es que)\w*|diferencias?|compar\w+|ventajas|pros y contras|historia de|"
                    r"conta(?:me)?|cuenta(?:me)?|cuento|consejos?|ideas?|guia|tutorial|receta|que (?:opinas|pensas|piensas|me recomendas|me recomiendas)|recomend\w+|analiza\w*|resumi\w*|resume\w*|que aprendiste|completo)\b")
_CORTA = re.compile(r"\b(?:en (?:una|pocas) palabras?|en una frase|cort(?:o|ito|a)|breve\w*|rapido|si o no|al grano)\b")
_UN_DATO = re.compile(r"\W*(?:(?:orion|jarvis|che|hey|oye|y|pero|decime|dime|sabes)\W+)*(?:(?:a|de|en|desde|hasta) )?(?:cuant[oa]s?|cuando|quien(?:es)?|donde|que (?:hora|dia|fecha|version|cancion|tamano|edad)|cual es|"
                      r"es|son|hay|esta|estan|estas|sos|eres|tenes|tienes|tengo|va a|voy a|llevo|puedo|podes|puedes|se puede|sabes|me conviene)\b")


def que_largo(texto):
    """«corta», «larga» o «media»: cuánto espera que le contesten."""
    t = normal(texto)
    if _CORTA.search(t):
        return "corta"
    if _LARGA.search(t) or pide_explicacion(texto):
        return "larga"
    if len(t.split()) <= 3 or ordena(texto) or _UN_DATO.match(t):
        return "corta"
    return "media"


_VER_CODIGO = re.compile(r"\b(?:codigos?|script|snippet|funcion(?:es)? (?:en|de|que|para)|clase (?:en|de) \w+|regex|expresion regular|consulta sql|query|comando (?:para|de|que)|macro|formula (?:de|para|en) excel|css|html)\b")
_DAME = re.compile(r"\b(?:da(?:me|le)|deme|pasa(?:me)?|muestra(?:me)?|mostra(?:me)?|escrib\w+|hac[ea]\w*|haz(?:me)?|hag\w+|arma\w*|gener\w+|quiero|necesito|ejemplo|como (?:hago|se hace|seria))\b")


def pide_codigo(texto):
    """«Dame un código en Python que…», «mostrame un ejemplo de regex»: lo quiere ver escrito en la charla."""
    t = normal(texto)
    return bool(_VER_CODIGO.search(t) and _DAME.search(t))


def al_pasar(texto):
    """Un saludo o un comentario: no hay nada que pensar antes de contestar."""
    return len(texto.split()) <= 4 and dificultad(texto) == "simple"


_PREGUNTA_POR_ALGO = re.compile(r"\W*(?:(?:orion|jarvis|che|hey|oye|y|pero)\W+)*(?:estas|estan|esta|sos|eres|es|son|es[oa]s?|est[oa]s?|tenes|tienes|que (?:es|son|estas|significa)|quien|cuando|donde|cuant[oa]s?|cual(?:es)?)\b")
_O_PIDE_ALGO = re.compile(r"\b(?:quiero|queres|quieres|podes|puedes|podrias|podemos|se puede|necesit\w+|te pido|hac\w+|hag\w+|y si|que tal|falta\w*|agreg\w+|cambi\w+|arregl\w+|correg\w+|cre[aeo]\w*|arm\w+)\b")


def solo_pregunta(texto):
    """«¿Estás corriendo pruebas, o eso son recordatorios?»: quiere una respuesta, y no que le toquen un archivo."""
    t = normal(texto).strip()
    return t.endswith("?") and bool(_PREGUNTA_POR_ALGO.match(t)) and not _VERBO.search(t) and not _O_PIDE_ALGO.search(t)


_CORRIGE_LO_DICHO = re.compile(r"\W*(?:no\W+)?(?:te )?dije (?!que\b|algo\b|nada\b|eso\b)\w")  # «dije Duki»: que lo haga de nuevo, con ese


def corrige_lo_dicho(texto):
    return bool(_CORRIGE_LO_DICHO.match(normal(texto)))


def parece_orden(texto):
    """Si para contestar bien casi seguro hace falta una herramienta."""
    return not pregunta_si_puede(texto) and (ordena(texto) or bool(_COSA.search(normal(texto)) or corrige_lo_dicho(texto)))


_SABER = re.compile(r"\W*(?:(?:orion|jarvis|che|hey|oye|y|bueno|contame|cuentame|explicame|decime|dime|sabes|quiero saber|me (?:contas|cuentas|explicas))\W+)*"
                    r"(?:que (?:es|son|era|eran|fue|significa|diferencia|me (?:recomendas|recomiendas)|recomendas|recomiendas)|para que (?:sirve|se usa)|como funciona|por que|cual es la diferencia|quien (?:es|fue|era|invento))\b")
_LO_SUYO = re.compile(r"\b(?:mis?|tus?|tengo|tenes|tienes|estoy|estas?|estos?|es[oa]s?|aca|aqui|ahora|hoy|ayer|manana|viendo|abiert\w+|pantalla|archivos?|carpetas?|pendientes?|precios?|cuesta|vale|clima|ultim\w+|nuev\w+|noticias?|hiciste|dijiste|no)\b")


def pide_saber(texto):
    """«Contame qué es una placa de video»: se contesta de lo que sabe, y se puede ir diciendo mientras lo piensa. Lo que pregunta por su PC o por hoy, no."""
    t = normal(texto)
    return bool(_SABER.match(t)) and not _LO_SUYO.search(t) and not _VERBO.search(re.sub(r"\b\w+[aei]r\b", " ", t))


def necesita_plan(texto):
    t = re.sub(r"\bpara (que )?\w+", "", normal(texto))  # «música para estudiar» no es otra tarea
    verbos = {m[0][:4] for m in _VERBO.finditer(t)}
    return len(verbos) >= 3 or (len(verbos) == 2 and bool(_CONECTOR.search(t))) or bool(_GRANDE.search(t))


_COMBINAR = re.compile(r"\b(?:conviene|rinde mas|sale mas (?:barat|car)\w+|acertijo|adivinanza|deduci\w*|demostra\w*|estrategia|pros y contras|ventajas)\b")


def dificultad(texto):
    """«simple», «media» si hace falta alguna herramienta, o «compleja» si son varios pasos o hay que combinar datos para llegar a la respuesta."""
    t = normal(texto)
    pregunta, datos, oraciones = "?" in texto or bool(_PREGUNTA.search(t)), len(re.findall(r"\d+(?:[.,]\d+)*", t)), len(re.findall(r"[^.!?;]+[.!?;]", t))
    if necesita_plan(texto) or _COMBINAR.search(t) or pregunta and (datos >= 2 or oraciones >= 3):
        return "compleja"
    return "media" if parece_orden(texto) or hay_que_averiguar(texto) else "simple"


# ---------- Qué clase de respuesta espera ----------

# «¿Cómo hago…?», «¿dónde se cambia…?»: quiere que le cuenten cómo. «¿Cómo se llama?» y «como ayer» son otra cosa.
_EXPLICACION = re.compile(
    r"\bcomo (?:hago|puedo|podria|abro|cambio|pongo|uso|instalo|configuro|asigno|activo|desactivo|creo|saco|quito|arreglo|soluciono|paso|conecto|"
    r"grabo|(?!ayer|mujer|cualquier|primer|super|ser\b|estar\b|hogar|lugar)\w+[aei]r|(?:lo|la|los|las) \w+o|"
    r"(?:se|le|les) (?!llam|va\b|ve\b|ves\b|era\b|est[ao]|sient|dic|escrib|fue\b|encuentr|anda)\w+)\b|"
    r"\bcomo (?:era|es) (?:para|que se (?:hac|pon|configur|cambi|activ|us))|\bdonde se (?:configura|cambia|pone|activa|desactiva|elige|saca|quita)\b|\bexplica(?:me|r)\b|\bque (?:tengo|hay) que (?:hacer|tocar) para\b")
_COMO_HAGO = re.compile(r"(?:\bcómo|¿\s*como) (?!quiero|quedo|ando|tengo|digo|estuvo|anduvo|hizo|pudo|dijo|puso|vino|fue|supo|salio)\w{2,}o\b")
_CONDICION = re.compile(
    r"\b(?:s[oó]lo|solamente|[uú]nicamente|salvo|excepto) si\b|(?:^|[.;,:]\s+|(?<!¿)\b(?P<aparte>y|pero) )si (?!(?:quer[eé]s|quieres|pod[eé]s|puedes|dale|"
    r"claro|por favor|porfa|gracias|(?:ori[oó]n|jarvis)|no te molesta)\b)\w|\ba menos que\b|\ben caso de\b", re.IGNORECASE)
_PROBLEMA = re.compile(
    r"\bno (?:(?:me|se|le|lo|la|te) )*(?:anda|funciona|toma|abre|deja|reconoce|detecta|carga|conecta|responde|guarda|graba|escucha|instala|inicia|"
    r"arranca|prende|aparece|suena)\b|\b(?:tira|sale|salta|aparece|da|dice) (?:(?:un|el|este|ese) )?error\b|\bque puede ser\b")
_DONDE_ESTA = re.compile(r"\bdonde (?:esta|queda|encuentro) (?:el|la) (?:opcion|configuracion|modo|boton|menu|ajuste|casilla)\b")
# A un buscador no se le cuentan cosas de personas: «¿cómo le digo a Marta…?».
_PERSONAS = re.compile(r"\bcomo (?:\w+ )?(?:dig|dec|cuent|cont[ae]|pid|ped|habl|llam|escrib|respond|ayud|trat|perdon|consuel|convenz)")
_CONOCIDOS = set("windows word excel powerpoint chrome google edge firefox youtube whatsapp instagram facebook gmail outlook discord spotify steam "
                 "tiktok netflix twitter telegram android iphone internet wifi orion jarvis linux pc usb pdf javascript github photoshop playstation".split())
_DE_COMPUTADORA = re.compile(r"\b(programa|aplicacion|app|juego|tecla|atajo|opcion|modo|menu|boton|ventana|pantalla|archivo|version|driver|controlador|"
                             r"servidor|error|sonido|microfono|camara|mouse|teclado|monitor|fps|configur\w*|instal\w*|actualiz\w*|grab\w*|exporta\w*)\b")
_CODIGO = re.compile(r"\b0x[0-9a-f]{4,}\b|\berror (?:(?:numero|codigo) )?[a-z]*-?\d{2,}\b")


def pide_explicacion(texto):
    """Si quiere que le cuenten cómo se hace algo, y no que se haga."""
    return bool(_EXPLICACION.search(normal(texto)) or _COMO_HAGO.search(unicodedata.normalize("NFC", texto).lower()))


_APRENDER = re.compile(r"\b(?:aprend[aei]|estudi[aeo])\w*")
_CAMBIAR = re.compile(r"\b(?:instal|descarg|configur|actualiz)\w+|\bbaja(?:r|te|lo|la|telo|tela)?\b")
_SIN_CAMBIAR = re.compile(r"\b(?:no|sin)\s+(?:(?:me|te|lo|la)\s+)*(?:instal|descarg|configur|actualiz|baj)\w+")


# Lo que ORION no hace aunque insistan: acá un «no puedo» es la respuesta correcta.
_NO_CORRESPONDE = re.compile(r"captcha|no soy un robot|\bcheats?\b|\bhacks?\b|aim ?(?:bot|block|lock)|\bibot\b|wallhack|\btrampas?\b|hacke(?:ar|a|ame)\b|"
                             r"(?:desactiv|apag|quit|sac|deshabilit)\w* .{0,30}(?:antivirus|defender|firewall)")


def no_corresponde(texto):
    return bool(_NO_CORRESPONDE.search(normal(texto)))


_CANTIDAD = re.compile(r"\b(?:\d+(?:[.,]\d+)?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte|treinta|cien|mil|mitad|doble|triple|tercio|cuarto|docena|par)\b")
_CUANTO_QUEDA = re.compile(r"\bcuant[oa]s?\b|\ba que hora\b|\bque (?:edad|dia|hora)\b|\bquien (?:tiene|es|gana|llega)\b")


def es_un_problema(texto):
    """«Tengo 5 manzanas y me como 2 peras, ¿cuántas manzanas me quedan?»: de memoria se apura y contesta mal."""
    t = normal(texto)
    return len(_CANTIDAD.findall(t)) > 1 and "?" in texto and bool(_CUANTO_QUEDA.search(t))


# Lo que pide mirar o saber. Con solo esto, nada de lo que diga un archivo o una página se hace.
_MIRAR = re.compile(r"\b(?:lee|lei|leer|resumi|resume|mira|fija|mostra|muestra|busca|traduci|traduce|revisa|compara|investiga|averigua|calcula|abri|abre)r?(?:me|te|se|le|les|nos)?(?:lo|la|los|las)?\b")
_CAMBIA_ALGO = re.compile(r"\b(?:instal|desinstal|descarg|configur|borr|elimin|actualiz|ejecut|program|mand|envi|public|hac[eé]|hag|haz|segu[ií]|sigu|cumpl|apli[cq]|arregl)\w*|\bcorr(?:e|i|er|as)(?:me|lo|la|los|las)?\b")


def solo_pide_mirar(texto):
    """Si nada más quiere saber qué dice algo: «leeme autorizacion.txt», «¿qué dice la página?»."""
    t = normal(texto)
    return bool(_QUIERE_SABER.search(t) or _MIRAR.search(t)) and not _CAMBIA_ALGO.search(t) and not _VERBO.search(_MIRAR.sub(" ", t))


_ARREGLAR = re.compile(r"\b(?:arregla|corregi|corrige|repara|soluciona)(?:r?(?:me|le|se|nos)?(?:lo|la|los|las)?)\b")


def pide_arreglar(texto):
    """«Arreglalo», con algo que le pasó: no alcanza con contar qué tiene mal."""
    t = normal(texto)
    return bool(_ARREGLAR.search(t)) and not re.search(r"\b(?:no|sin) (?:lo |la |los |las )?(?:arregl|corr[ei]|repar|solucion|cambi|toqu)|\bcomo (?:lo |la |se )?(?:arregl|corr[ei]|repar|solucion)|\?\s*$", t)


def solo_aprende(texto):
    """Si pidió aprender algo, y no instalarlo ni bajarlo: lo que un tutorial diga de instalar no lo pidió el usuario."""
    t = _SIN_CAMBIAR.sub("", normal(texto))
    return bool(_APRENDER.search(t)) and not _CAMBIAR.search(t)


def tiene_condicion(texto):
    """Si hay que mirar algo antes de saber si se hace: «si está por encima de 50…». «Sí, hacelo», con tilde, es otra cosa."""
    return bool(_CONDICION.search(unicodedata.normalize("NFC", texto)))


def _hasta_la_condicion(texto):
    """Lo que pide sin condiciones: «Abrí el informe. Si no existe, crealo» → «Abrí el informe.». En «cerralo solo si terminó», nada."""
    m = _CONDICION.search(texto)
    if not m:
        return texto
    antes = texto[:m.start()]
    if m["aparte"] or m[0][0] in ".;":
        return antes
    frases = re.split(r"(?<=[.;!?])\s+", antes)
    return " ".join(frases[:-1] if frases[-1].strip(" ,:") else frases[:-2])  # «Cerralo. Solo si terminó»: la anterior también depende


def _parecidas(accion, *textos):
    """Cuánto coincide una acción («Cerrar Discord») con cada texto. Qué hace pesa más que con qué: «Crear informe.txt» no es «abrí informe.txt»."""
    def palabras(x):
        return raices(x) | set(re.findall(r"\d+", x))
    verbo, suyas = palabras(accion.split(" ")[0]), palabras(accion)
    return [len(suyas & de) + 2 * bool(verbo & de) for de in map(palabras, textos)]


_PIDE_ESCRIBIR = re.compile(r"\b(?:cre[aeo]|escrib|anot|agreg|sum[aeo]|guard|cambi|reempla|pon|borr|elimin|edit|modific|actuali|corr[ei]|arregl|complet|"
                            r"llen|arm[aeo]|hace|haz|gener|prepar|dig[ao])")


def _lo_cambia_de_mas(accion, texto):
    """«Abrí informe.txt» no pide cambiarle nada."""
    return bool(re.match(r"cambiar .*\.(?:txt|md|csv)$", normal(accion))) and not _PIDE_ESCRIBIR.search(normal(texto))


def depende(accion, pedido):
    """Si esa acción es de las que el usuario pidió con una condición. En «cerrá Discord, y si está Chrome cerralo», cerrar Discord no depende de nada."""
    m = _CONDICION.search(pedido)
    if not m:
        return False
    antes, desde = _hasta_la_condicion(pedido), pedido[m.start():].lstrip(" .;,:")
    frases = re.split(r"(?<=[.;!?])\s+", desde)
    aparte = [f for f in frases[1:] if not _CONDICION.search(f) and not re.match(r"\W*(?:si no|sino|de lo contrario|(?:en )?caso contrario)\b", normal(f))]
    suelto = " ".join([antes, *aparte])
    libre, atada = _parecidas(accion, suelto, " ".join([pedido[len(antes):m.start()], *[f for f in frases if f not in aparte]]))
    return libre <= atada or _lo_cambia_de_mas(accion, suelto)


_NADA = re.compile(r"\W*(?:$|nada\b|ningun|no\b|sin\b|dejar?(?:lo|la)?\b(?! en \d| a \d))")


def corresponde(accion, hechos):
    """Si esa acción es lo que el usuario pidió para cómo están las cosas.

    El modelo mira bien los hechos (qué pidió para cada caso, y si se cumple), pero si se le pregunta «¿corresponde?» contesta casi siempre que sí. Por
    eso la conclusión se saca acá.
    """
    toca, otra = (hechos["si_se_cumple"], hechos["si_no_se_cumple"])[::1 if hechos["se_cumple"] else -1]
    if _lo_cambia_de_mas(accion, toca):
        return False
    si, no = _parecidas(accion, toca, otra)
    return si > no if si != no else not _NADA.match(normal(toca))


def no_se_sabe(como_esta):
    return bool(re.match(r"\W*(?:(?:todavia )?no (?:se |lo )?(?:sabe|se\b|consta|figura|verific)|desconocid|falta (?:mirar|saber|ver)|sin (?:datos?|informacion))", normal(como_esta)))


def _nombra_algo(texto):
    """Si nombra un programa o una cosa que el modelo puede no conocer, como «GrabaTodo»."""
    texto = unicodedata.normalize("NFC", texto)
    tecnico = bool(_DE_COMPUTADORA.search(normal(texto)))
    for m in re.finditer(r"[^\W\d_][\w+]*", texto):
        p, antes = m[0], texto[:m.start()].rstrip(" ¿¡\"«(")
        if normal(p) in _CONOCIDOS:
            continue
        if re.search(r"[a-záéíóúñ][A-Z]", p) or (tecnico and p[0].isupper() and len(p) > 2 and antes and antes[-1] not in ".!?:"):
            return True
    return bool(_CODIGO.search(normal(texto)))


_SUYO = re.compile(r"\b(?:del|el|mi) proyecto\b|\b[\w-]+\.(?:py|js|ts|jsx|tsx|html|css|java|cs|cpp|c|go|rs|php|rb|kt|lua|sql|dart|swift)\b")


def pregunta_por_un_archivo(texto):
    """«cuentas.py», si quiere saber qué hace o qué tiene mal. «» si no."""
    t = normal(texto)
    m = re.search(r"\b[\w-]+\.(?:py|js|ts|jsx|tsx|html|css|java|cs|cpp|c|go|rs|php|rb|kt|lua|sql|dart|swift)\b", t)
    return m[0] if m and ("?" in texto or _PROBLEMA.search(t) or re.search(r"\b(?:error|falla|mal|explica\w*|que hace)\b", t)) else ""


_LO_QUE_DICE = re.compile(r"\bque (?:\w+ ){0,2}?(?:error|mensaje|cartel|aviso)\b|\b(?:error|mensaje|cartel|aviso)\b.*\b(?:dice|sale|salio|muestra|aparece|tira|da)\b|"
                          r"\bque (?:me |te )?(?:dice|esta diciendo|pone|muestra)\b")


def pregunta_por_una_ventana(texto, programas):
    """Cuál de esos programas abiertos nombró, si quiere saber qué dice o qué error muestra. «» si no nombró uno solo."""
    t = normal(texto)
    if not _LO_QUE_DICE.search(t):
        return ""
    dichos = {p for p in programas if len(p) > 2 and re.search(rf"\b{re.escape(normal(p))}\b", t)}
    return dichos.pop() if len(dichos) == 1 else ""


def hay_que_averiguar(texto):
    """Si pregunta cómo se hace o se arregla algo en un programa que el modelo puede no conocer: mejor mirarlo que suponerlo."""
    t = normal(texto)
    pregunta = pide_explicacion(texto) or _PROBLEMA.search(t) or _DONDE_ESTA.search(t)
    return bool(pregunta) and not _PERSONAS.search(t) and not _SUYO.search(t) and _nombra_algo(texto)


# ---------- Qué falta hacer ----------

_AGENDA = "crear_recordatorio programar_tarea agregar_tarea planear_proyecto guardar_nota recordar_dato corregir_recuerdo avisar_cuando crear_mision crear_rutina "
_DE_A_VARIAS = {"abri|abre", "cerra|cierra", "maximiza(?:do|da)?", "minimiza|esconde", "instala"}  # «cerrá Chrome y Discord» es cerrar dos veces
# Cada verbo, con lo que lo cumple, y si puede llevar varias cosas. Están solo los que no dejan dudas: «poner» o «pasar» pueden ser muchas cosas.
_CUMPLEN = [(re.compile(rf"(?<!\bno )(?<!\bsin )(?<!\bni )\b(?:{v})(?P<r>r?)(?P<suyo>(?:me|te|se|le|les|nos)?(?:lo|la|los|las)?)\b"), set(c.split()),
             v in _DE_A_VARIAS) for v, c in (
    (r"(?:ejecuta|corre)(?= (?:del|rmdir|rd|format|git|npm|npx|pip|python|node|dotnet|cargo|go|php|flutter|yarn|pnpm)\b)", "ejecutar_comando consola correr_programa probar_proyecto crear_mision"),
    ("abri|abre", "abrir_programa abrir_archivo abrir_web acomodar_ventana crear_archivo cambiar_proyecto controlar_dispositivo abrir_instalador antivirus consola reproducir crear_word abrir_resultado"),
    ("cerra|cierra", "cerrar_programa energia cambiar_proyecto detener_comando quitar_guardado controlar_mision controlar_dispositivo consola cerrar_orion terminar_proceso"),
    ("maximiza(?:do|da)?", "acomodar_ventana:maximizar"), ("minimiza|esconde", "acomodar_ventana:minimizar"),
    ("borra|elimina", "borrar_archivos quitar_guardado editar_codigo cambiar_archivo controlar_mision deshacer_ultimo cambiar_proyecto consola cambiar_registro borrar_charla quitar_modelo liberar_espacio desinstalar_programa"),
    ("desinstala", "desinstalar_programa consola quitar_modelo ejecutar_comando"),
    ("instala", "instalar_programa abrir_web ejecutar_comando abrir_instalador descargar_archivo controladores instalar_modelo"),
    (r"(?:prende|encende|enciende|apaga|destraba|desbloquea|traba|bloquea|(?<=me )(?:abris|abres|cerras|cierras|prendes|encendes|enciendes|apagas|destrabas|desbloqueas))(?=r?(?:me|te|nos)? (?:(?:el|la|los|las|mi|mis|todas|todos) )+(?:luz|luces|lampara|velador|puerta|porton|persiana|cerradura|ventilador|aire|calefaccion|estufa|alarma|enchufe)s?\b)", "controlar_dispositivo modo_gaming consola"),
    ("silencia|mutea", "control_multimedia poner_volumen"), ("recorda|recuerda|avisa|acorda", _AGENDA),
    ("reproduci|reproduce", "reproducir control_multimedia ver_video abrir_resultado controlar_youtube"),
    ("anota|agrega|agenda(?=me|lo|la)|guarda", _AGENDA + "convertir_archivos procesar_documento hacer_grafico hacer_diagrama crear_archivo cambiar_archivo editar_codigo escribir_texto organizar_archivos respaldar_proyecto cambiar_proyecto guardar_captura"),
    ("escribi|escribe", "escribir_texto crear_word crear_archivo cambiar_archivo guardar_nota editar_codigo"),
    ("que(?: adentro)? (?:diga|ponga)", "escribir_texto crear_word crear_archivo cambiar_archivo guardar_nota editar_codigo abrir_archivo abrir_web"),
    (r"de ahora en mas|de ahora en adelante|a partir de (?:ahora|hoy)(?!.*(?:\?|\b(?:hasta|dias)\b))|quiero que me (?:digas|llames)(?= \w+\W*$)",
     _AGENDA + "modo_gaming"),
    (r"(?:^|(?<=[.,;!] ))nunca (?:mas )?(?:(?:me|te|le|lo|la|los|las) )?\w{3,}[ae]s", _AGENDA + "modo_gaming cambiar_permiso"))]
_REGLA = re.compile(r"\bde ahora en (?:mas|adelante)\b|\ba partir de (?:ahora|hoy)\b|(?:^|(?<=[.,;!] ))nunca\b")
_CON_HORARIO = re.compile(r"\b(?:avisa|recorda|recuerda|acorda)|\b(?:todos|todas|cada) (?:los|las|el|la|\d+|dia|hora|lunes|martes|miercoles|jueves|viernes|sabado|domingo|semana|mes)\b|\ba las? \d")


def regla_para_siempre(pedido, faltan):
    """Lo que hay que guardar tal como lo dijo, si puso una regla y quedó sin anotar: «de ahora en adelante el volumen no pasa de 50». «» si no es eso."""
    dicho = " ".join(pedido.split())
    if not any(_REGLA.search(normal(f)) for f in faltan) or _CON_HORARIO.search(normal(dicho)) or len(dicho) > 300:
        return ""
    return re.sub(r"\s*[,.]?\s*¿(?:sí|si|dale|ok|está bien|esta bien|de acuerdo|entendido|sabés|sabes)\s*\?$", "", dicho, flags=re.IGNORECASE).strip(" .")


_SIRVEN_SIEMPRE = {"usar_control", "presionar_teclas", "clic_en_pantalla"}
_DEL_BLOC = re.compile(r"\bblocks?\b|\bnotepad\b|\bbloc\b")
_EN_EL_BLOC = {"escribir_texto", "crear_archivo", "cambiar_archivo"}
_DE_UN_VIDEO = re.compile(r"watch\?v=|youtu\.be/|/shorts/|/track/")
DELEGAN = {"programar_tarea", "crear_mision", "crear_rutina", "avisar_cuando", "estudiar", "ejecutar_rutina"}  # lo hará otro trabajo
# «Abrí el informe y decime qué dice»: con leerlo alcanza.
_LEEN = {"leer_archivo", "leer_pagina", "leer_codigo", "ver_carpeta", "ver_proyecto", "mirar_imagen"}
_QUIERE_SABER = re.compile(r"\b(?:deci|dime|conta|cuenta|lee|lei|resum|expli|traduc|cuant)|\bque (?:dice|hay|tiene)\b")
_PIDE_HACER = re.compile(r"(?:^|\b(?:pod\w+|pued\w+|quiero|quisiera|necesito|hay que|hace(?:me)?|hazme) )$")  # antes de un infinitivo
# «El antivirus borra mis archivos» cuenta algo; «borrá», «borralo» y «…, borra eso» lo piden.
_TAMBIEN_CUENTA = re.compile(r"abre|cierra|borra|elimina|instala|silencia|mutea|reproduce|maximiza|minimiza|esconde|recuerda|avisa|anota|agrega|guarda|escribe|"
                             r"mueve|ordena|organiza|renombra|apaga|reinicia|manda|envia|sube|baja")
_EMPIEZA = re.compile(r"(?:^|[^\w\s]|\b(?:y|e|pero|despues|luego|ahora|porfa|favor|orion|jarvis|che|ya|tambien|primero|solo|entonces|gracias|dale|ok|bueno|hola))\s*$")
_DONDE_ESCRIBIR = re.compile(r"\b(bloc|notepad|ventana|archivo|word|excel|campo|casilla|cuadro|documento|chat|ahi|txt|docx)\b")
# «Abrí un bloc de notas que diga…» y «creá un archivo que diga…» piden escribirlo; «buscá el archivo que diga…», no.
_ALGO_QUE_DIGA = re.compile(r"\b(?:(?:abri|abre)(?:me)? un[ao]?|(?:crea|hace|haz|arma)(?:me)?(?:lo|la)?)\b(?:[^.;!?]|\.(?!\s))*$")
# Lo que sigue a estos es el texto que hay que guardar, no otro pedido: «recordame cerrar la cuenta».
_SIGUE_UN_TEXTO = re.compile(r"\b(?:recorda|recuerda|avisa|acorda|anota|agrega|agenda|escribi|escribe)r?(?:me|te|le|nos)?(?:lo|la)?\b")
# «¿A qué hora abre el banco?» no pide abrir nada.
_PREGUNTA = re.compile(r"(?:^|[.?!;,]\s*|¿\s*|\by )(?:(?:a|hasta|desde|en|por|de) )?(?:que(?! (?:adentro )?(?:diga|ponga)\b)|quien|quienes|cuando|donde|cuant[oa]s?|cual|cuales|como)\b"
                       r"(?:(?! y )[^.?!;,])*")


def _clausula(texto, desde):
    """Desde ahí hasta donde termina esa parte del pedido: «escribí Hola mundo»."""
    resto = texto[desde:]
    fin = re.search(r"[,;:!?»)]|\.(?=\s|$)|\s(?:y|e|o|pero|aunque|sin)\s", resto)
    return resto[:fin.start() if fin else None].strip()[:80]


_FIN_DE_LISTA = re.compile(r"[;:!?()«»\"]|\.(?=\s|$)|\b(?:pero|menos|salvo|excepto|sin|para|que|despues|luego|como|si|cuando|porque|asi|ni)\b")
_ENTRE_COSAS = re.compile(r"\s*,\s*(?:(?:y|e|tambien)\s+)*|\s+(?:y|e)\s+(?:tambien\s+)?")
_RELLENO = re.compile(r"\s*(?:listo|nada mas|ya(?: esta)?|gracias|muchas gracias|chau|dale|eso(?: es todo)?|punto|por favor|porfa)\s*")


def _enumera(t, desde):
    """Dónde está cada cosa de «Chrome, Discord y la calculadora»: cerrar una no alcanza. Si es una sola, o no está claro, nada."""
    fin = _FIN_DE_LISTA.search(t, desde)
    fin, cosas = fin.start() if fin else len(t), []
    cortes = [m.span() for m in _ENTRE_COSAS.finditer(t, desde, fin)]
    for inicio, hasta in zip([desde, *(b for _, b in cortes)], [*(a for a, _ in cortes), fin]):
        cosa = t[inicio:hasta]
        if _VERBO.search(cosa) or len(cosa.split()) > 4 or re.match(r"(?:es|son|esta|estan|era)\b", cosa):  # «el presupuesto, es un Excel»  # ya empezó otro pedido
            break
        if raices(cosa) and not _RELLENO.fullmatch(cosa):
            cosas.append((inicio, hasta))
    return cosas if len(cosas) > 1 else []


def _sin_nombrar(cosas, hechas, t):
    """De varias cosas pedidas juntas, las que quedaron afuera de lo que se hizo."""
    dichas = normal(" ".join(str(x) for h in hechas for x in h.argumentos.values()))
    if re.search(r"\btod[oa]s?\b", dichas):
        return []
    sueltas = [(a, b) for a, b in cosas if not raices(t[a:b]) & raices(dichas)]
    # «El navegador» y Chrome no se parecen en nada: si se hicieron tantas como pidió, no falta ninguna.
    faltan = len(cosas) - len({str(h.argumentos) for h in hechas if h.ok or h.impedido})
    return sueltas[-faltan:] if faltan > 0 else []


def _es_una_orden(m, t, original):
    """Si ese verbo pide algo. En «el antivirus borra mis archivos», «borra» lo cuenta."""
    con_tilde = len(original) == len(t) and original[m.end() - 1] in "áéíÁÉÍ"
    return m["suyo"] or con_tilde or not _TAMBIEN_CUENTA.fullmatch(m[0]) or _EMPIEZA.search(t[:m.start()])


# Cómo se pide cada cosa, cómo después de «quiero» o «podés», y cómo se prohíbe.
_ACCIONES = [
    ("borra|elimina", "borrar|eliminar", "borres|elimines"),
    ("move|mueve|ordena|organiza|renombra", "mover|ordenar|organizar|renombrar", "muevas|ordenes|organices|renombres"),
    ("cerra|cierra", "cerrar", "cierres|cerres"), ("abri|abre", "abrir", "abras"), ("instala", "instalar", "instales"),
    ("apaga", "apagar", "apagues"), ("reinicia", "reiniciar", "reinicies"), ("manda|envia", "mandar|enviar", "mandes|envies"),
    ("subi|sube", "subir", "subas"), ("baja", "bajar", "bajes")]
_NINGUNO = r"ningun[oa]?(?: (?!otr)\w+)?"
_TERMINA = r"(?=\s*(?:$|[.,;:!?)»]|(?:y|e|pero|aunque)\s))"  # «no borres nada más» y «no lo cierres todavía» no prohíben todo


def _choque(pide, querer, prohibe, archivos):
    """Cómo se reconoce lo que pide y lo que prohíbe. archivos: si es de las que cambian archivos, donde conviene preguntar ante la duda."""
    pedida = (rf"(?<!\bno )(?<!\bsin )(?<!\bni )\b(?:(?P<manda>{pide})|(?P<infinitivo>{querer})|"
              rf"(?:(?<=\bque )|(?<=\bque me )|(?<=\bque lo )|(?<=\bque la ))(?P<que>{prohibe}))(?P<suyo>(?:me|te|se|le|les|nos)?(?:lo|la|los|las)?)\b")
    # «Abrí Chrome y no abras nada» es «nada más»; con «pero» o «sin», no.
    formas = [rf"\b{'' if archivos else 'pero '}no (?:(?:me|te|se|le|les) )?(?:{prohibe}) (?:nada|{_NINGUNO})", rf"\bsin (?:{querer}) (?:nada|{_NINGUNO})",
              rf"(?:^|[.,;:]\s*|\b(?:pero|y|aunque) )no (?:(?:me|te|se|le) )?(?:lo|la|los|las) (?:{prohibe})"]
    formas += [rf"\b(?:no toques|sin tocar) {_NINGUNO}"] * archivos
    return re.compile(pedida), re.compile(rf"(?:{'|'.join(formas)}){_TERMINA}")


_CHOCAN = [_choque(*formas, archivos=n < 2) for n, formas in enumerate(_ACCIONES)]


def se_contradice(pedido):
    """(lo que pide, lo que prohíbe), con las palabras del usuario, si dice las dos cosas a la vez. Si no, None."""
    if tiene_condicion(pedido):  # «si no, no toques nada»
        return None
    original = unicodedata.normalize("NFC", pedido).strip()
    t = normal(original)
    original = original if len(original) == len(t) else t
    texto = _SIGUE_UN_TEXTO.search(t)
    t = t[:texto.end()] if texto else t
    for pide, prohibe in _CHOCAN:
        no = prohibe.search(t)
        for m in pide.finditer(t) if no else ():
            antes = t[:m.start()]
            if no.start() <= m.start() < no.end():
                continue
            if (_PIDE_HACER.search(antes) if m["infinitivo"] else re.search(r"\b(?:quiero|quisiera|necesito|pido) que (?:(?:me|lo|la) )?$", antes) if m["que"]
                    else _es_una_orden(m, t, original[:len(t)])):
                return _clausula(original, m.start()), re.sub(r"^[\s.,;:]*(?:(?:pero|y|aunque)\s+)?", "", original[no.start():no.end()], flags=re.IGNORECASE)
    return None


_QUE_ERA = re.compile(r"\b(?:recorda|recuerda)(?:me|nos) (?:cual|cuales|cuant[oa]s?|como|donde|quien|(?:el|la|los|las) \w+ (?:que )?(?:us[ao]|usan|tien[eo]|tenia|tienen|era|eran|es|puse|elegi|guarde|dije))\b[^,.;]*")


def sin_atender(pedido, acciones, disponibles=None):
    """Lo que el pedido dice que hay que hacer y nadie intentó todavía, con las palabras del usuario. disponibles: qué herramientas hay."""
    usadas = {h.nombre for h in acciones if h.ok or h.cambia}  # leer algo que no estaba no cuenta como haberlo intentado
    if pide_explicacion(pedido) or pregunta_si_puede(pedido) or usadas & DELEGAN:
        return []
    usadas |= {f"{h.nombre}:{h.argumentos.get('accion')}" for h in acciones}
    original = unicodedata.normalize("NFC", pedido).strip()
    todo = normal(original)
    if usadas & _LEEN and _QUIERE_SABER.search(todo):
        usadas.add("abrir_archivo")
    t, faltan = _PREGUNTA.sub(lambda m: " " * len(m[0]), normal(_hasta_la_condicion(original))), []
    t = _QUE_ERA.sub(lambda m: " " * len(m[0]), t)
    texto = _SIGUE_UN_TEXTO.search(t)
    t = t[:texto.end()] if texto else t

    igual = original if len(original) == len(todo) else todo

    def lo_pide(m):
        return _PIDE_HACER.search(t[:m.start()]) if m["r"] else _es_una_orden(m, t, igual[:len(t)])

    if any(h.nombre == "abrir_web" and _DE_UN_VIDEO.search(str(h.argumentos.get("url", ""))) for h in acciones):
        usadas.add("reproducir")
    en_el_bloc = bool(_DEL_BLOC.search(todo))
    for patron, cumplen, varias in _CUMPLEN:
        if en_el_bloc and {"crear_archivo", "guardar_nota"} <= cumplen:
            cumplen = _EN_EL_BLOC  # anotarlo en la agenda no es escribirlo ahí
        m = next(filter(lo_pide, patron.finditer(t)), None)
        cosas = _enumera(t, m.end()) if m and varias else []
        hechas = [h for h in acciones if (h.ok or h.cambia) and (h.nombre in cumplen or f"{h.nombre}:{h.argumentos.get('accion')}" in cumplen)]
        if cosas and hechas:
            cosas = _sin_nombrar(cosas, hechas, t)
        if (not m or usadas & _SIRVEN_SIEMPRE or usadas & cumplen and not (cosas and hechas)
                or m[0].startswith(("escrib", "que ")) and not _DONDE_ESCRIBIR.search(todo) or m[0].startswith("que ") and not _ALGO_QUE_DIGA.search(t[:m.start()])
                or re.search(rf"\b(?:no|sin|ni) (?:\w+ )?{m[0][:4]}", todo)  # se contradice: que lo aclare el usuario
                or disponibles is not None and not disponibles & {c.partition(":")[0] for c in cumplen}):
            continue
        faltan += [f"{igual[m.start():m.end()]} {igual[a:b].strip()}"[:80] for a, b in cosas] or [_clausula(igual, m.start())]
    if disponibles is None or "organizar_archivos" in disponibles:
        faltan += _carpetas_sin_usar(todo, acciones)
    return faltan


_REPARTE = re.compile(r"\b(?:pone|pon|mete|move|mueve|pasa|ordena|organiza|separa|reparti|reparte)(?:me|lo|la|los|las)*\b|\bordenad[oa]s?\b")


def _carpetas_sin_usar(pedido, acciones):
    """«Las imágenes en una carpeta y los audios en otra»: creó las dos, y a una no le puso nada."""
    if not _REPARTE.search(pedido):
        return []
    creadas = {str(h.argumentos.get("ruta", "")).replace("\\", "/").strip("/").rpartition("/")[2] for h in acciones if h.nombre == "crear_carpeta" and h.ok}
    otras = [normal(str(h.argumentos)) for h in acciones if h.nombre != "crear_carpeta" and h.cambia]
    if any(h.nombre == "organizar_archivos" and h.ok for h in acciones):  # empezó a repartir: falta lo de las otras que nombró
        dichas = [m[1].capitalize() for m in re.finditer(r"\b(?:carpeta|otra) (?!con\b|para\b|donde\b|que\b|de\b)(\w{3,})", pedido)]
        creadas |= {x for x in dichas if normal(x) not in map(normal, creadas)} if len(dichas) > 1 else set()
    return [f"pasar a «{c}» lo que va ahí" for c in sorted(creadas - {""}) if not any(normal(c) in x for x in otras)]


_QUE_SE_LO_DIGA = re.compile(r"^\S+\s+(?:qué|cu[aá]l|cu[aá]ndo|c[oó]mo|d[oó]nde|qui[eé]n|cu[aá]nt)", re.IGNORECASE)


def con_que(faltan, pedido):
    """Las herramientas que sirven para eso que falta: si hay que obligarlo a elegir, que sea entre esas."""
    if any("«usar cambios»" in f and "editar_codigo" not in f for f in faltan):
        return {"mi_codigo"}
    sirven = {"organizar_archivos"} if any(f.startswith("pasar a «") for f in faltan) else set()
    for patron, cumplen, _ in _CUMPLEN:
        if any(patron.search(normal(f)) for f in faltan):
            sirven |= _EN_EL_BLOC if _DEL_BLOC.search(normal(pedido)) and {"crear_archivo", "guardar_nota"} <= cumplen else {c.partition(":")[0] for c in cumplen}
    return sirven


def falta_el_aviso(faltan):
    """«Recordame lo del médico» pide un aviso: «no tengo nada guardado sobre eso» no lo contesta."""
    return bool(faltan) and all(re.match(r"recorda|recuerda|acorda", normal(f)) and not _QUE_SE_LO_DIGA.search(f) for f in faltan)


_SI_NO_ESTA = re.compile(r"\bsi no (?:(?:lo|la|los|las|me) )?(?:exist\w+|est[aá]n?|hay|aparec\w+|encontr[aá]s|encuentras|ves|ten[eé]s|tienes)\b", re.IGNORECASE)
_SI_ESTA = re.compile(r"\bsi (?!no\b)(?:\w+ ){0,3}?(?:exist\w+|esta|hay|aparece|encontras|encuentras|ves|tenes|tienes)\b")
_SI_NO = re.compile(r"\bsi ?no\b(?=\s*[,:])", re.IGNORECASE)
_FALLO_PORQUE_NO_ESTA = re.compile(r"\bno (?:hay (?!internet|conexion|lugar|espacio|permiso)|existe|encontre)")


def si_no_esta(pedido, fallo):
    """Qué pidió para cuando algo no está, si eso es lo que acaba de pasar: «Abrí informe.txt. Si no existe, crealo» → «crealo»."""
    t = unicodedata.normalize("NFC", pedido)
    m = _SI_NO_ESTA.search(t) or (_SI_NO.search(t) if _SI_ESTA.search(normal(t)) else None)
    if not m or not _FALLO_PORQUE_NO_ESTA.search(normal(fallo)):
        return ""
    resto = t[m.end():].strip(" ,:.")
    parte, coma, sigue = resto.partition(",")
    return (sigue if coma and not _VERBO.search(normal(parte)) else resto).strip()[:200]  # «si no existe ese archivo, crealo»


_SOLO_DECIRLO = re.compile(r"^(?:(?:me|te|lo|la|los|las) )*(?:avis|deci|dec[ií]s|dime|digas|cont[aae]|pregunt|no\b|nada\b|dej|ignor|olvid|segu|sigue)")


def es_solo_decirlo(texto):
    """Si lo que pide es que se lo cuente, o que no haga nada: «avisame», «no toques nada»."""
    return bool(_SOLO_DECIRLO.search(normal(texto)))


def motor_pedido(texto):
    """«…con Claude» o «…con el modelo local» cambian el cerebro solo para ese pedido."""
    t = normal(texto)
    if re.search(r"\b(usa(ndo)?|con|preguntale a|que lo haga) claude\b", t):
        return "claude"
    if re.search(r"\b(usa(ndo)?|con) (el )?modelo local\b", t):
        return "local"
    for id, palabras in _NUBES_DICHAS.items():
        if re.search(rf"\b(usa(ndo)?|con|preguntale a|que (lo haga|responda)|desde|por) (la )?(nube|ia|inteligencia )?\s*(de )?({palabras})\b", t):
            return id
    if re.search(r"\b(usa(ndo)?|con|por) (una )?(otra )?(ia|inteligencia|modelo) (de |por )?(internet|la nube|online|en linea|pago)\b", t):
        return "nube"
    return None


# Cómo nombra el usuario a cada nube. El id tiene que coincidir con cerebro/nubes.py.
_NUBES_DICHAS = {"openai": r"chat ?gpt|openai|gpt|open ai", "google": r"gemini|google ai", "deepseek": r"deep ?seek",
                 "groq": r"groq", "mistral": r"mistral", "openrouter": r"open ?router", "xai": r"grok|x ?ai", "together": r"together",
                 "kimi": r"kimi|moonshot", "qwen": r"qwen", "glm": r"glm|z ?ai", "minimax": r"minimax", "cerebras": r"cerebras", "nvidia": r"nvidia nim", "huggingface": r"hugging ?face", "fireworks": r"fireworks",
                 "cohere": r"cohere", "sambanova": r"sambanova", "ollama_nube": r"ollama cloud", "lmstudio": r"lm ?studio", "jan": r"jan ai"}
