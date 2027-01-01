"""En qué idioma habla ORION: español, inglés o portugués.

Los textos del programa están escritos en español. Para los otros idiomas hay un catálogo, textos/en.json y textos/pt.json: {texto en español: traducción}.
Los huecos se escriben {0}, {1}… Lo que falte en el catálogo sale en español. La ventana usa el mismo catálogo, con las mismas reglas (ventana/idioma.js).

Las órdenes cortas dichas en otro idioma se pasan a la orden en español que ORION ya entiende (`entender`): así siguen por el mismo camino y los mismos permisos.
Lo que no está ahí lo piensa el modelo, que entiende los tres idiomas.
"""

import json
import re
import unicodedata

from ajustes import AQUI

CODIGOS = ("es", "en", "pt")
_NOMBRES = {"en": "English", "pt": "Brazilian Portuguese (português do Brasil)"}
_HUECO = re.compile(r"\{\d+\}")
_actual, _exactos, _moldes, _ya, _eeuu = "es", {}, [], {}, False


def actual():
    return _actual


def poner(codigo):
    """codigo: es, en o pt, o uno con país como en-US."""
    global _actual, _exactos, _moldes, _ya, _eeuu
    _eeuu = str(codigo).lower() in ("en", "en-us")
    nuevo = str(codigo).lower().split("-")[0]
    nuevo = nuevo if nuevo in CODIGOS else "es"
    exactos = {} if nuevo == "es" else json.loads((AQUI / "textos" / f"{nuevo}.json").read_text("utf-8"))
    _moldes = sorted((_molde(es, otro) for es, otro in exactos.items() if _HUECO.search(es) and re.search(r"[^\W\d_]{2}", _HUECO.sub("", es))), key=lambda m: -m[3])
    _actual, _exactos, _ya = nuevo, exactos, {}


def _molde(es, otro):
    fijos = _HUECO.split(es)
    # «{0} de {1}» encajaría en cualquier frase del usuario: con tan poco texto propio, los huecos son solo números.
    hueco = "([\\d.,]+)" if not fijos[0] and len(re.findall(r"[^\W\d_]", es)) <= 2 else "(.+?)"
    patron = re.compile(hueco.join(re.escape(x) for x in fijos), re.DOTALL)
    return max(fijos, key=len), patron, (_HUECO.findall(es), otro), sum(map(len, fijos))


def catalogo():
    """Para la ventana."""
    return {"idioma": _actual, "textos": _exactos}


def _uno(texto):
    """La traducción de un texto entero, o None."""
    if texto in _exactos:
        return _exactos[texto]
    otro = texto[:1].swapcase() + texto[1:]  # «hoy» y «Hoy» son la misma entrada
    if otro in _exactos:
        r = _exactos[otro]
        return (r[:1].lower() if texto[:1].islower() else r[:1].upper()) + r[1:]
    for fijo, patron, (huecos, otro), _ in _moldes:
        if fijo in texto and all(x not in texto or x in patron.pattern.replace("\\", "") for x in (" · ", "\n")) and (m := patron.fullmatch(texto)):
            dentro = {h: _uno(x) or x for h, x in zip(huecos, m.groups())}
            return _HUECO.sub(lambda h: dentro.get(h[0], ""), otro)
    if texto.endswith(".") and texto[:-1] and not texto.endswith(".."):
        r = _uno(texto[:-1])
        if r is not None:
            return r + "."
    return None


def t(texto):
    """Un texto del programa en el idioma elegido. Lo que no conoce vuelve igual."""
    if _actual == "es" or not isinstance(texto, str) or not re.search(r"[^\W\d_]{2}", texto):
        return texto
    if texto not in _ya:
        if len(_ya) > 4000:
            _ya.clear()
        _ya[texto] = _entero(texto)
    return _ya[texto]


def _entero(texto):
    limpio = texto.strip()
    oraciones = re.split(r"((?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡]))", limpio)
    if len(oraciones) > 1 and limpio not in _exactos and None not in (cada := [_uno(x) if i % 2 == 0 else x for i, x in enumerate(oraciones)]):
        return texto.replace(limpio, "".join(cada), 1)  # si cada una tiene la suya, ningún hueco se come dos
    r = _uno(limpio)
    if r is not None:
        return texto.replace(limpio, r, 1)
    for corte in ("\n", " · ", None):  # por renglones, por partes o por oraciones
        partes = re.split(r"((?<=[.!?…])\s+)", texto) if corte is None else re.split(f"({corte})", texto)
        if len(partes) > 1:
            return "".join(p if i % 2 or not p.strip() else _entero(p) for i, p in enumerate(partes))
    return texto


def indicacion():
    """Lo que se le agrega a las instrucciones del modelo."""
    if _actual == "es":
        return ""
    return (f"\n\nIMPORTANT: the user's language is {_NOMBRES[_actual]}. Always write your whole answer in {_NOMBRES[_actual]}, even though these instructions, the tools and their results are in "
            "Spanish. Translate what the results say. Never translate file names, program names, paths, code or text the user asked to keep. Tool arguments that expect one of a list of values "
            "keep the exact Spanish value of that list.")


def recuerda():
    """Al final de cada resultado que lee el modelo: vienen en español, y sin esto contesta en español."""
    return "" if _actual == "es" else f"\n\n[Result in Spanish. Tell the user about it in {_NOMBRES[_actual]}.]"


# ---------- Órdenes cortas ----------

_CORTESIA = {"en": (r"(?:(?:hey|hi|ok|okay|please|orion|can you|could you|would you|will you|i want you to|i need you to|just|now)[\s,]+)+", r"(?:[\s,]+(?:please|now|right now|orion|for me|thanks|thank you))+"),
             "pt": (r"(?:(?:ei|oi|ok|por favor|orion|órion|você pode|voce pode|pode|poderia|dá para|quero que você|quero que voce|agora)[\s,]+)+", r"(?:[\s,]+(?:por favor|agora|já|orion|órion|para mim|pra mim|obrigado|obrigada))+")}
_NO_ES_PROGRAMA = r"(?!(?:the |a |an |my |this |that |o |a |os |as |um |uma |meu |minha |este |esta )?(?:files?|folders?|doors?|windows?$|tabs?|page|link|project|arquivos?|pastas?|portas?|janelas?|abas?|página|pagina|projeto)\b)"
_SITIOS = "youtube music|youtube|google maps|google (?:images|imagens)|google|spotify|wikipedia|amazon|reddit|tiktok|twitch|netflix|facebook|pinterest|twitter"
_LUGARES = "primer segundo tercer cuarto quinto sexto séptimo octavo noveno décimo".split()
_ORDENES = {
    "en": [  # Lo que se está viendo en YouTube
        (r"(?:(?:go|make it|put it|switch to|enter|play it|watch it)(?: in| to)? )?full ?screen(?: (?:mode|the video))?|(?:make|put) the video (?:in )?full ?screen", "pantalla completa"),
        (r"(?:exit|leave|quit|close|get out of) full ?screen(?: mode)?", "salí de pantalla completa"),
        (r"(?:skip|fast forward|forward|go forward|jump|jump forward|skip ahead|skip forward)(?: ahead| forward)?(?: by)? (\d{1,4}) (?:seconds?|secs?)", "adelantá {0} segundos"),
        (r"(?:skip|fast forward|forward|go forward|jump|jump forward|skip ahead|skip forward)(?: ahead| forward)?(?: by)? (\d{1,3}) (?:minutes?|mins?)", "adelantá {0} minutos"),
        (r"fast forward|skip ahead|skip forward", "adelantá el video"),
        (r"(?:go back|rewind|jump back|skip back)(?: by)? (\d{1,4}) (?:seconds?|secs?)", "retrocedé {0} segundos"),
        (r"(?:go back|rewind|jump back|skip back)(?: by)? (\d{1,3}) (?:minutes?|mins?)", "retrocedé {0} minutos"),
        (r"rewind(?: (?:the video|a bit|a little))?", "retrocedé el video"),
        (r"(?:go|skip|jump) to minute (\d{1,3})", "andá al minuto {0}"),
        (r"(?:go|skip|jump) to (\d{1,2}:\d\d(?::\d\d)?)", "andá al {0}"),
        (r"(?:restart|replay) the video|(?:play|start) (?:it|the video) (?:again )?from the (?:beginning|start)|(?:go )?back to the (?:beginning|start)(?: of the video)?", "volvé al principio del video"),
        (r"(?:play |go to |skip to )?(?:the )?next video|skip (?:this|the) video|another video", "siguiente video"),
        (r"(?:play |go (?:back )?to )?(?:the )?previous video|(?:go )?back to the (?:results|search|list)|(?:go (?:back )?to )?(?:the )?previous page", "volvé a los resultados"),
        (r"(?:turn on|enable|show|put on|add)(?: the)? (?:subtitles|captions)|(?:subtitles|captions) on", "poné subtítulos"),
        (r"(?:turn off|disable|hide|remove)(?: the)? (?:subtitles|captions)|(?:subtitles|captions) off", "sacá los subtítulos"),
        *[(rf"(?:open|play|watch|click(?: on)?|show(?: me)?|go to) (?:the )?{en} (?:result|video|link|one)", f"abrí el {es} resultado") for en, es in zip("first second third fourth fifth sixth seventh eighth ninth tenth".split(), _LUGARES)],
        (r"(?:open|play|watch|click(?: on)?) (?:result|video|link)(?: number)? (\d{1,2})", "abrí el resultado {0}"),
        (rf"(?:open|launch|start) (.{{2,30}}?) and (?:search|look)(?: up)?(?: for)? (.+?) (?:on|in) ({_SITIOS})", "abrí {0} y buscá {1} en {2}"),
        (rf"(?:open|launch|start|go to) (.{{2,30}}?) and (?:search|look)(?: up)?(?: for)? (.+)", "abrí {0} y buscá {1}"),
        (r"(?:open|go to) (youtube|spotify|youtube music) and (?:play|put on) (.+)", "abrí {0} y poné {1}"),
        (rf"(?:search|look up|find)(?: for)? (.+?) (?:on|in) ({_SITIOS})", "buscá {0} en {1}"),
        (rf"(?:search|look on|look in)(?: on| in)? ({_SITIOS}) for (.+)", "buscá {1} en {0}"),
        (r"google (?!chrome\b|maps\b|images\b|drive\b|docs\b|photos\b|translate\b|news\b|calendar\b)(.+)", "googleá {0}"),
        (r"(?:play|put on) (.+?) (?:on|in) (youtube music|youtube|spotify)", "poné {0} en {1}"),
        (r"(?:play|put on)(?: me)? (?:a |some |the |any )?(?:songs?|music|tracks?|videos?) (?:by|from|of) (.+)", "poné una canción de {0}"),
        (r"(?:create|make|start|open)(?: me)? (?:a |an )?(?:new |blank |empty )*word (?:document|doc|file)", "creá un documento de Word"),
        (r"(?:create|make|write|start)(?: me)? (?:a |an )?(?:new )?word (?:document|doc|file) (?:called|named|titled) (.+?) (?:that says|saying|with the text)[:\s]+(.+)", "creá un documento de Word llamado {0} que diga: {1}"),
        (r"(?:create|make|write|start)(?: me)? (?:a |an )?(?:new )?word (?:document|doc|file) (?:that says|saying|with the text)[:\s]+(.+)", "creá un documento de Word que diga: {0}"),
        (r"(?:open word and )?(?:write|type) (?!(?:a|an|the|my|some|about|me|something|it|this|that)\b)(.+) in (?:microsoft )?word", "escribí en Word: {0}"),
        (r"(?:open|show)(?: me)? (?:my |the )?(downloads|documents|desktop|pictures|videos)(?: folder)?", "abrí la carpeta {}"),
        (r"(?:go to|visit|browse to) (.{2,60})", "entrá a {0}"),
        (r"stop|stop it|stop talking|be quiet|quiet|shut up|silence|cancel|cancel (?:it|that)|enough|that's enough", "pará"),
        (r"(?:stop|cancel) (?:everything|all)", "pará todo"),
        (r"yes|yeah|yep|yup|sure|ok|okay|go ahead|do it|allow|allow it|i confirm|confirm|yes,? (?:do it|go ahead|please)", "sí"),
        (r"no|nope|no,? thanks|no,? thank you|don'?t|don'?t do it|better not|deny", "no"),
        (r"continue|go on|keep going|carry on|resume", "seguí con eso"),
        (r"i'?m done|done|finished|that'?s it|i finished", "terminé"),
        (r"thanks|thank you|thank you very much|thanks a lot|many thanks", "gracias"),
        (r"bye|goodbye|good bye|see you|see you later|see you tomorrow", "chau"),
        (r"hello|hi|hey|good morning|good afternoon|good evening", "hola"),
        (r"how are you|how'?s it going|hi,? how are you|hello,? how are you", "¿cómo estás?"),
        (r"what time is it|what'?s the time|tell me the time|the time", "¿qué hora es?"),
        (r"what(?:'?s| is) (?:the date|today'?s date|the date today)|what day is (?:it|today)|what day is it today", "¿qué día es hoy?"),
        (r"(?:turn|set|put) (?:the )?volume (?:to|at) (\d{1,3})(?: ?%| percent)?|volume (?:to |at )?(\d{1,3})(?: ?%| percent)?", "poné el volumen al {}"),
        (r"(?:turn|crank) (?:the )?(?:volume|music|sound|it) up|(?:turn up|raise|increase) (?:the )?(?:volume|music|sound)|(?:volume up|louder)", "subí el volumen"),
        (r"turn(?:ed)? (?:the )?(?:volume|music|sound|it) down|(?:turned|turn) down the volume|(?:turn down|lower|decrease|reduce) (?:the )?(?:volume|music|sound)|(?:volume down|quieter|softer)", "bajá el volumen"),
        (r"mute|mute (?:the )?(?:sound|pc|computer|volume)|turn (?:the )?sound off", "silenciá"),
        (r"unmute|unmute (?:the )?(?:sound|pc|computer)|turn (?:the )?sound (?:back )?on", "activá el sonido"),
        (r"pause|pause (?:the )?(?:music|song|video)", "pausá la música"),
        (r"play|resume (?:the )?(?:music|song)|play (?:the )?music", "reanudá la música"),
        (r"(?:next|skip)(?: (?:the |this )?(?:song|track))?|(?:play |go to )?the next (?:song|track)", "siguiente canción"),
        (r"(?:previous|last) (?:song|track)|(?:play |go to )?the previous (?:song|track)", "canción anterior"),
        (r"(?:turn on|enable|activate|enter|start) gaming mode|gaming mode(?: on)?", "activá el modo gaming"),
        (r"(?:turn off|disable|deactivate|exit|leave|stop) gaming mode|gaming mode off", "desactivá el modo gaming"),
        (r"(?:turn on|enable|activate|enter) private mode|private mode(?: on)?", "modo privado"),
        (r"(?:turn off|disable|deactivate|exit|leave) private mode|private mode off", "salir del modo privado"),
        (r"how much (?:disk )?space (?:do i have|is) (?:left|free|available)(?: (?:on|in) (?:drive |disk )?([a-z])(?: drive)?:?)?|free (?:disk )?space", "¿cuánto espacio libre hay en {}?"),
        (r"how much (?:free )?(ram|vram|video memory|memory) (?:do i have|is|am i using)(?: left| free| available)?", "¿cuánta {} tengo libre?"),
        (r"(?:what|which) (?:programs?|apps?|processes) (?:is|are) using (?:the )?most (ram|memory|cpu|processor)|what'?s using (?:the )?most (ram|memory|cpu)", "¿qué programas usan más {}?"),
        (r"how long has (?:my |the )?(?:pc|computer) been (?:on|running)|uptime", "¿cuánto lleva la PC encendida?"),
        (r"what can you do(?: for me)?|what are you able to do", "¿qué puedes hacer?"),
        (r"(?:what|which) version are you(?: using)?|what(?:'?s| is) your version", "¿qué versión eres?"),
        (r"(?:what|which) (?:ai )?model (?:are you using|do you use)", "¿qué modelo usas?"),
        (r"who (?:made|created|built|programmed) you|who(?:'?s| is) your creator", "¿quién te creó?"),
        (r"(?:close|quit|exit) yourself|(?:close|quit) orion", "cerrate"),
        (r"restart yourself|restart orion", "reiniciate"),
        (r"(?:give me |tell me |show me )?(?:the |my |a )?(?:summary of (?:the|my) day|daily summary|day'?s summary)", "resumen del día"),
        (rf"(?:open|launch|start) {_NO_ES_PROGRAMA}(.{{2,50}})", "abrí {}"),
        (rf"(?:close) {_NO_ES_PROGRAMA}(.{{2,50}})", "cerrá {}"),
        (rf"minimi[sz]e {_NO_ES_PROGRAMA}(.{{2,50}})", "minimizá {}"),
        (rf"maximi[sz]e {_NO_ES_PROGRAMA}(.{{2,50}})", "maximizá {}"),
        (rf"(?:move|send|put|take) {_NO_ES_PROGRAMA}(.{{2,50}}?) (?:to|on) (?:the |my )?other (?:monitor|screen|display)", "pasá {} al otro monitor"),
    ],
    "pt": [  # Lo que se está viendo en YouTube
        (r"(?:(?:coloque|coloca|ponha|põe|bote|bota|deixe|deixa)(?: (?:o vídeo|o video|isso))? )?(?:em |na )?tela cheia", "pantalla completa"),
        (r"(?:saia|sai|sair|tire|tira) (?:da |de |a )?tela cheia", "salí de pantalla completa"),
        (r"(?:avance|avança|avançar|adiante|adianta|adiantar|pule|pula|pular)(?: o vídeo| o video)? (\d{1,4}) segundos?", "adelantá {0} segundos"),
        (r"(?:avance|avança|avançar|adiante|adianta|adiantar|pule|pula|pular)(?: o vídeo| o video)? (\d{1,3}) minutos?", "adelantá {0} minutos"),
        (r"(?:avance|avança|avançar|adiante|adianta|adiantar)(?: o vídeo| o video| um pouco)?", "adelantá el video"),
        (r"(?:volte|volta|voltar|retroceda|retrocede|retroceder)(?: o vídeo| o video)? (\d{1,4}) segundos?", "retrocedé {0} segundos"),
        (r"(?:volte|volta|voltar|retroceda|retrocede|retroceder)(?: o vídeo| o video)? (\d{1,3}) minutos?", "retrocedé {0} minutos"),
        (r"(?:retroceda|retrocede|retroceder|rebobine|rebobina)(?: o vídeo| o video| um pouco)?", "retrocedé el video"),
        (r"(?:vá|va|vai|ir|pule|pula|volte|volta) (?:para o|pro|ao|até o) minuto (\d{1,3})", "andá al minuto {0}"),
        (r"(?:vá|va|vai|ir|pule|pula|volte|volta) (?:para|pra|até) (?:o )?(\d{1,2}:\d\d(?::\d\d)?)", "andá al {0}"),
        (r"(?:reinicie|reinicia) o v[íi]deo|(?:volte|volta|voltar) (?:ao|para o|pro) (?:começo|início|inicio)(?: do v[íi]deo)?|(?:coloque|coloca|ponha|põe) o v[íi]deo do (?:começo|início|inicio)", "volvé al principio del video"),
        (r"(?:(?:toque|toca|coloque|coloca|ponha|põe|vá para|vai para|pule para|passe para) )?(?:o )?pr[óo]ximo v[íi]deo|(?:pule|pula|pular) (?:este|esse|o) v[íi]deo|outro v[íi]deo", "siguiente video"),
        (r"(?:(?:volte|volta|voltar) (?:ao|para o|pro) |(?:o )?)v[íi]deo anterior|(?:volte|volta|voltar) (?:aos|para os|pros) resultados|(?:volte|volta|voltar) (?:à|a|para a|pra) (?:busca|pesquisa|lista|página anterior|pagina anterior)", "volvé a los resultados"),
        (r"(?:ative|ativa|ativar|ligue|liga|coloque|coloca|ponha|põe|mostre|mostra)(?: as)? legendas?", "poné subtítulos"),
        (r"(?:desative|desativa|desativar|desligue|desliga|tire|tira|remova|remove)(?: as)? legendas?", "sacá los subtítulos"),
        *[(rf"(?:abra|abre|abrir|toque|toca|coloque|coloca|ponha|põe|clique n|clica n) ?o {pt} (?:resultado|v[íi]deo|link)", f"abrí el {es} resultado") for pt, es in zip("primeiro segundo terceiro quarto quinto sexto sétimo oitavo nono décimo".split(), _LUGARES)],
        (r"(?:abra|abre|abrir|toque|toca) o (?:resultado|v[íi]deo|link)(?: número)? (\d{1,2})", "abrí el resultado {0}"),
        (rf"(?:abra|abre|abrir|inicie|inicia) (?:o |a )?(.{{2,30}}?) e (?:procure|procura|pesquise|pesquisa|busque|busca)(?: por)? (.+?) n[oa] ({_SITIOS})", "abrí {0} y buscá {1} en {2}"),
        (r"(?:abra|abre|abrir|inicie|inicia) (?:o |a )?(.{2,30}?) e (?:procure|procura|pesquise|pesquisa|busque|busca)(?: por)? (.+)", "abrí {0} y buscá {1}"),
        (r"(?:abra|abre|abrir) (?:o )?(youtube music|youtube|spotify) e (?:toque|toca|coloque|coloca|ponha|põe|bote|bota) (.+)", "abrí {0} y poné {1}"),
        (rf"(?:procure|procura|procurar|pesquise|pesquisa|pesquisar|busque|busca|buscar)(?: por)? (.+?) n[oa] ({_SITIOS})", "buscá {0} en {1}"),
        (rf"(?:procure|procura|pesquise|pesquisa|busque|busca) n[oa] ({_SITIOS})(?: por)? (.+)", "buscá {1} en {0}"),
        (r"(?:toque|toca|tocar|coloque|coloca|ponha|põe|bote|bota) (.+?) n[oa] (youtube music|youtube|spotify)", "poné {0} en {1}"),
        (r"(?:toque|toca|tocar|coloque|coloca|ponha|põe|bote|bota) (?:uma |um |a |o |alguma )?(?:músicas?|musicas?|canção|cancao|vídeos?|videos?) d[aeo] (.+)", "poné una canción de {0}"),
        (r"(?:crie|cria|criar|faça|faz|abra) (?:um )?(?:novo )?(?:documento|arquivo) (?:novo |em branco )?(?:do |de |no )?word(?: novo| em branco)?", "creá un documento de Word"),
        (r"(?:crie|cria|criar|faça|faz) (?:um )?(?:novo )?(?:documento|arquivo) (?:do |de |no )?word (?:chamado|com o nome(?: de)?) (.+?) (?:que diga|dizendo|com o texto|escrito)[:\s]+(.+)", "creá un documento de Word llamado {0} que diga: {1}"),
        (r"(?:crie|cria|criar|faça|faz) (?:um )?(?:novo )?(?:documento|arquivo) (?:do |de |no )?word (?:que diga|dizendo|com o texto|escrito)[:\s]+(.+)", "creá un documento de Word que diga: {0}"),
        (r"(?:escreva|escreve|digite|digita) (?!(?:um|uma|o|a|os|as|meu|minha|sobre|algo|isso)\b)(.+) no word", "escribí en Word: {0}"),
        (r"(?:abra|abre|abrir|mostre|mostra) (?:a |as |os |o |meus |minhas )?(?:pasta (?:de |dos? |das? )?)?(downloads|documentos|área de trabalho|imagens|vídeos)", "abrí la carpeta {}"),
        (r"(?:vá para|va para|vai para|entre no|entra no|entre na|entra na|acesse|acessa) (?:o |a )?(?!modo\b)(.{2,60})", "entrá a {0}"),
        (r"pare|para|pari|parar|chega|silêncio|silencio|quieto|cala a boca|cancele?|cancela(?: isso)?|pare com isso|basta", "pará"),
        (r"(?:pare|para|parar|cancele?|cancela) tudo", "pará todo"),
        (r"sim|claro|ok|okay|pode|pode fazer|vai em frente|permitir|permito|confirmo|faça|faz isso|isso mesmo|sim,? (?:pode|faça|por favor)", "sí"),
        (r"não|nao|no|melhor não|melhor nao|não,? obrigad[oa]|nao,? obrigad[oa]|não faça(?: isso)?|nao faca(?: isso)?|negar", "no"),
        (r"continue|continua|continuar|siga|segue|vai|prossiga", "seguí con eso"),
        (r"terminei|acabei|pronto,? terminei|já terminei", "terminé"),
        (r"obrigad[oa]|muito obrigad[oa]|valeu", "gracias"),
        (r"tchau|até logo|ate logo|até mais|ate mais|até amanhã|ate amanha", "chau"),
        (r"olá|ola|oi|bom dia|boa tarde|boa noite|e aí|e ai", "hola"),
        (r"(?:oi,? |olá,? )?(?:como vai|como você está|como voce esta|tudo bem|como está|como esta)(?: você| voce)?", "¿cómo estás?"),
        (r"que horas são|que horas sao|que horas são agora|me diga as horas|as horas", "¿qué hora es?"),
        (r"que dia é hoje|que dia e hoje|qual (?:é )?a data(?: de hoje)?|que dia é|qual a data", "¿qué día es hoy?"),
        (r"(?:ponha|põe|poe|coloque|coloca|deixe|deixa|bote|bota) (?:o )?volume (?:em|a|no|para) (\d{1,3})(?: ?%| por cento)?|volume (?:em |a |no )?(\d{1,3})(?: ?%| por cento)?", "poné el volumen al {}"),
        (r"(?:aumente|aumenta|aumentar|suba|sobe|subir) (?:o )?(?:volume|som)|(?:aumente|aumenta) a música|mais alto", "subí el volumen"),
        (r"(?:abaixe|abaixa|abaixo|abaixar|baixe|baixa|baixar|diminua|diminui|reduza) (?:o )?(?:volume|som)|(?:abaixe|abaixa) a música|mais baixo", "bajá el volumen"),
        (r"(?:silencie|silencia|mudo|mute|tire o som|tira o som)(?: (?:o )?(?:som|pc|computador))?", "silenciá"),
        (r"(?:ative|ativa|ligue|liga) o som|tire do mudo|tira do mudo", "activá el sonido"),
        (r"(?:pause|pausa|pausar)(?: (?:a |o )?(?:música|musica|vídeo|video))?", "pausá la música"),
        (r"(?:toque|toca|tocar|retome|retoma|continue|dê play|da play|play)(?: (?:a )?(?:música|musica))?", "reanudá la música"),
        (r"(?:próxima|proxima)(?: (?:música|musica|faixa))?|(?:pule|pula)(?: (?:essa|a) (?:música|musica|faixa))?", "siguiente canción"),
        (r"(?:música|musica|faixa) anterior|(?:volte|volta) a (?:música|musica|faixa)", "canción anterior"),
        (r"(?:ative|ativa|ativar|ligue|liga|ligar|entre no|entra no) (?:o )?modo gam(?:ing|er)|modo gam(?:ing|er)", "activá el modo gaming"),
        (r"(?:desative|desativa|desativar|desligue|desliga|desligar|saia do|sai do|sair do) (?:o )?modo gam(?:ing|er)", "desactivá el modo gaming"),
        (r"(?:ative|ativa|ativar|ligue|liga|entre no|entra no) (?:o )?modo privado|modo privado", "modo privado"),
        (r"(?:desative|desativa|desativar|desligue|desliga|saia do|sai do|sair do) (?:o )?modo privado", "salir del modo privado"),
        (r"quanto espaço (?:livre )?(?:me resta|resta|tenho|há|tem|sobra)(?: livre)?(?: (?:em|no|na) (?:disco |unidade )?([a-z]):?)?|espaço livre", "¿cuánto espacio libre hay en {}?"),
        (r"quant[ao] (?:de )?(ram|vram|memória de vídeo|memoria de video|memória|memoria) (?:livre )?(?:me resta|resta|tenho|há|tem|estou usando)(?: livre| disponível)?", "¿cuánta {} tengo libre?"),
        (r"(?:que|quais) (?:programas?|aplicativos?|apps?|processos?) (?:está|estão|esta|estao) (?:usando|consumindo) mais (ram|memória|memoria|cpu|processador)|(?:que|quais) (?:programas?|apps?) usam mais (ram|memória|memoria|cpu|processador)", "¿qué programas usan más {}?"),
        (r"há quanto tempo (?:o |meu )?(?:pc|computador) está ligado", "¿cuánto lleva la PC encendida?"),
        (r"o que (?:você|voce) (?:pode|sabe) fazer(?: por mim)?", "¿qué puedes hacer?"),
        (r"(?:que|qual) (?:é a sua |a sua |sua )?versão(?: você é| você usa)?", "¿qué versión eres?"),
        (r"(?:que|qual) modelo (?:de ia )?você (?:usa|está usando)", "¿qué modelo usas?"),
        (r"quem (?:te|o|lhe) (?:criou|fez|programou)|quem (?:criou|fez) você|quem é (?:o )?seu criador", "¿quién te creó?"),
        (r"(?:feche-se|se feche|feche|fecha|encerre|encerra)(?: o)? orion", "cerrate"),
        (r"(?:reinicie-se|se reinicie)|(?:reinicie|reinicia)(?: o)? orion", "reiniciate"),
        (r"(?:me dê |me de |mostre |me mostre )?(?:o |um )?resumo do (?:meu )?dia", "resumen del día"),
        (rf"(?:abra|abre|abrir|inicie|inicia|execute) (?:o |a )?{_NO_ES_PROGRAMA}(.{{2,50}})", "abrí {}"),
        (rf"(?:feche|fecha|fechar) (?:o |a )?{_NO_ES_PROGRAMA}(.{{2,50}})", "cerrá {}"),
        (rf"(?:minimize|minimiza|minimizar) (?:o |a )?{_NO_ES_PROGRAMA}(.{{2,50}})", "minimizá {}"),
        (rf"(?:maximize|maximiza|maximizar) (?:o |a )?{_NO_ES_PROGRAMA}(.{{2,50}})", "maximizá {}"),
        (rf"(?:mova|move|passe|passa|mande|manda|leve|leva) (?:o |a )?{_NO_ES_PROGRAMA}(.{{2,50}}?) (?:para|pra|ao) (?:o |a )?outr[oa] (?:monitor|tela)", "pasá {} al otro monitor"),
    ]}
_ORDENES = {i: [(re.compile(patron, re.IGNORECASE), orden) for patron, orden in filas] for i, filas in _ORDENES.items()}
_VALOR = {"memory": "ram", "video memory": "vram", "processor": "cpu", "memória": "ram", "memoria": "ram", "memória de vídeo": "vram", "memoria de video": "vram", "processador": "cpu",
          "downloads": "descargas", "documents": "documentos", "desktop": "escritorio", "área de trabalho": "escritorio", "pictures": "imágenes", "imagens": "imágenes", "vídeos": "videos",
          "google images": "google imágenes", "google imagens": "google imágenes"}
_ENSAYO = {"en": re.compile(r"(?:orion[\s,:]+)?(?:simulate|rehearse|dry run|what would you do if i asked you to|pretend to)[\s,:]+(.{4,})", re.I | re.S),
           "pt": re.compile(r"(?:orion[\s,:]+)?(?:simule|simula|ensaie|ensaia|o que você faria se eu pedisse para|faça de conta que vai)[\s,:]+(.{4,})", re.I | re.S)}


def entender(texto):
    """La misma orden, en español, si es una de las cortas. None si no: la piensa el modelo."""
    if _actual == "es" or not texto or len(texto) > 120:
        return None
    antes, despues = _CORTESIA[_actual]
    limpio = " ".join(unicodedata.normalize("NFC", texto).replace("’", "'").split()).strip(" .,!?¡¿")
    for t_ in dict.fromkeys((limpio, re.sub(f"^{antes}", "", limpio + " ", flags=re.I).strip(" ,"), re.sub(f"{despues}$", "", re.sub(f"^{antes}", "", limpio + " ", flags=re.I).strip(" ,"), flags=re.I).strip(" ,"))):
        for patron, orden in _ORDENES[_actual]:
            if m := patron.fullmatch(t_):
                if "{0}" in orden:
                    return re.sub(r"\{(\d)\}", lambda h: _VALOR.get(m[int(h[1]) + 1].lower(), m[int(h[1]) + 1]), orden)
                que = next((x for x in m.groups() if x), "")
                que = _VALOR.get(que.lower(), que)
                if "{}" in orden and not que:
                    return orden.replace(" en {}", "")
                return orden.replace("{}", re.sub(r"\s+(?:and|e)\s+", " y ", que) if orden.startswith(("abrí", "cerrá")) else que)
    return None


def ensayo(texto):
    """«Simulate opening Chrome»: qué hay que simular, o None."""
    m = _ENSAYO[_actual].fullmatch(texto.strip()) if _actual != "es" else None
    return m[1].strip() if m else None


# ---------- Fechas ----------

_MESES = {"en": "january february march april may june july august september october november december".split(),
          "pt": "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()}
_ESPANOL = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
_DIAS = {"en": "monday tuesday wednesday thursday friday saturday sunday".split(), "pt": "segunda terça quarta quinta sexta sábado domingo".split()}
_LOS_DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
_NUMERO = {"en": dict(zip("one two three four five six seven eight nine ten fifteen twenty thirty".split(), (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 30))),
           "pt": dict(zip("dois duas três tres quatro cinco seis sete oito nove dez quinze vinte trinta".split(), (2, 2, 3, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 30)))}


def _de_12_a_24(m):
    hora = int(m[1]) % 12 + 12 * (m[3].lower().startswith("p"))
    return f"a las {hora}:{m[2] or '00'}"


def _de_noche(m):
    hora = int(m[1])
    return f"{'hoy ' if 'tonight' in m[0].lower() else ''}a las {hora + 12 if hora < 12 else hora}:{m[2] or '00'}"


_FECHA = {"en": [
    (r"\btonight at (\d{1,2})(?::(\d{2}))?(?!\s*[ap]\.?m)\b", _de_noche),
    (r"\b(?:at )?(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?!\w)", _de_12_a_24),
    (r"\b(?:at )?noon\b|\bmidday\b", "a las 12:00"), (r"\b(?:at )?midnight\b", "a las 00:00"),
    (r"\b(?:the )?day after tomorrow\b", "pasado mañana"), (r"\btomorrow\b", "mañana"), (r"\btonight\b", "hoy a la noche"), (r"\btoday\b", "hoy"),
    (r"\bhalf an hour\b", "media hora"), (r"\ban? hour and a half\b", "una hora y media"), (r"\bwithin\b|\bin(?= (?:an?|\d+|media|una)\b)", "en"), (r"\b(?:an?)(?= (?:minute|hour|day|week|month))", "una"),
    (r"\bseconds?\b", "segundos"), (r"\bmin(?:ute)?s?\b", "minutos"), (r"\bhours?\b", "horas"), (r"\bdays?\b", "días"), (r"\bweeks?\b", "semanas"), (r"\bmonths?\b", "meses"),
    (r"\bin the morning\b|\bmorning\b", "a la mañana"), (r"\bin the afternoon\b|\bafternoon\b", "a la tarde"), (r"\bin the evening\b|\bat night\b|\bevening\b", "a la noche"),
    (r"\b(?:on |next |this )*(LOSDIAS)\b", lambda m: "el " + _LOS_DIAS[_DIAS["en"].index(m[1].lower())]),
    (r"\b(?:on )?(?:the )?(LOSMESES) (\d{1,2})(?:st|nd|rd|th)?\b(?:,? (\d{4}))?", lambda m: f"el {m[2]} de {_ESPANOL[_MESES['en'].index(m[1].lower())]}" + (f" de {m[3]}" if m[3] else "")),
    (r"\b(?:on )?(?:the )?(\d{1,2})(?:st|nd|rd|th)?(?: of)? (LOSMESES)\b(?:,? (\d{4}))?", lambda m: f"el {m[1]} de {_ESPANOL[_MESES['en'].index(m[2].lower())]}" + (f" de {m[3]}" if m[3] else "")),
    (r"\bat (?=\d)", "a las "), (r"\bbefore\b", "antes de"), (r"\bafter\b", "después de"), (r"\band\b", "y")],
    "pt": [
    (r"\b(?:às|as) (\d{1,2})(?:[h:](\d{2})?)? da (?:noite|tarde)\b", _de_noche),
    (r"\b(?:ao |às |as )?meio[- ]dia\b", "a las 12:00"), (r"\b(?:à )?meia[- ]noite\b", "a las 00:00"), (r"\bdepois de amanhã\b", "pasado mañana"), (r"\bamanhã\b", "mañana"), (r"\bhoje\b", "hoy"),
    (r"\bmeia hora\b", "media hora"), (r"\be meia\b", "y media"), (r"\buma hora\b", "una hora"), (r"\buma\b", "una"), (r"\bum\b", "un"), (r"\b(?:daqui a|dentro de|em)(?= (?:una?|\d|media))", "en"),
    (r"\bminutos?\b", "minutos"), (r"\bdias?\b", "días"), (r"\bsemanas?\b", "semanas"), (r"\bm[êe]s(?:es)?\b", "meses"),
    (r"\b(?:às|as) (\d{1,2})(?:h|:)(\d{2})\b", r"a las \1:\2"), (r"\b(?:às|as) (\d{1,2})(?: ?h(?:oras)?)?\b", r"a las \1"),
    (r"\b(?:de|da|pela) manhã\b|\bmanhã\b", "a la mañana"), (r"\b(?:de|da|à|pela) tarde\b", "a la tarde"), (r"\b(?:de|da|à|pela) noite\b", "a la noche"),
    (r"\b(?:na |no |próxima |próximo |nesta |neste )*(LOSDIAS)(?:-feira)?\b", lambda m: "el " + _LOS_DIAS[_DIAS["pt"].index(m[1].lower())]),
    (r"\b(?:no |em )?(?:dia )?(\d{1,2})º? de (LOSMESES)\b(?: de (\d{4}))?", lambda m: f"el {m[1]} de {_ESPANOL[_MESES['pt'].index(m[2].lower())]}" + (f" de {m[3]}" if m[3] else "")),
    (r"\bantes d[aoe]s?\b", "antes de"), (r"\bdepois d[aoe]s?\b", "después de"), (r"\be\b", "y")]}
_FECHA = {i: [(re.compile(p.replace("LOSDIAS", "|".join(_DIAS[i])).replace("LOSMESES", "|".join(_MESES[i])), re.I), a) for p, a in filas] for i, filas in _FECHA.items()}


def fecha(texto):
    """«tomorrow at 9 pm», «em 20 minutos», como los entiende fechas.py. Lo que ya viene en español queda igual."""
    if _actual == "es":
        return texto
    t_ = unicodedata.normalize("NFC", texto).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", t_):
        return texto
    if _eeuu:
        t_ = re.sub(r"\b(\d{1,2})/(\d{1,2})(?=/\d{4}|\b)", lambda m: f"{m[2]}/{m[1]}" if int(m[1]) <= 12 else m[0], t_)  # en Estados Unidos el mes va primero
    for palabra, n in _NUMERO[_actual].items():
        t_ = re.sub(rf"\b{palabra}\b", str(n), t_, flags=re.I)
    for patron, a in _FECHA[_actual]:
        t_ = patron.sub(a, t_)
    return " ".join(t_.split())


# ---------- Contar algo que no pasó ----------

_HECHO = {"en": re.compile(r"\b(?:I(?:'ve| have)?|it(?:'s| is| has been)) (?:just |already |now |successfully )*(?:opened|closed|deleted|removed|created|saved|sent|installed|uninstalled|moved|copied|renamed|"
                           r"changed|set|turned|enabled|disabled|scheduled|added|updated|downloaded|published|paused|played|muted|written|wrote|edited|restarted|done)\b|^\W*(?:done|all set)\b[.!,:]", re.I),
          "pt": re.compile(r"\b(?:já |eu )?(?:abri|fechei|apaguei|excluí|removi|criei|salvei|guardei|enviei|mandei|instalei|desinstalei|movi|copiei|renomeei|mudei|alterei|configurei|ajustei|liguei|desliguei|"
                           r"ativei|desativei|agendei|programei|adicionei|atualizei|baixei|publiquei|pausei|toquei|escrevi|editei|reiniciei)\b|^\W*(?:pronto|feito)\b[.!,:]", re.I)}


_PROMETE = {"en": re.compile(r"\b(?:I'?ll|I will|I'?m going to|I am going to|let me|I'?m (?:now )?(?=\w+ing\b))\s*(?:now |just |first |quickly |go ahead and )*(?:open|clos|delet|remov|creat|sav|send|install|uninstall|mov|copy|"
                           r"renam|chang|set|turn|enabl|disabl|schedul|add|updat|download|publish|paus|play|writ|edit|restart|check|look|search|find|read|review|see|run|start|fix)", re.I),
            "pt": re.compile(r"\b(?:vou|irei|deixe-me|deixa eu|estou)\s+(?:agora |já |primeiro )*(?:abr|fech|apag|exclu|remov|cri|salv|guard|envi|mand|instal|desinstal|mov|copi|renome|mud|alter|configur|ajust|lig|deslig|"
                             r"ativ|desativ|agend|program|adicion|atualiz|baix|public|paus|toc|escrev|edit|reinici|verific|olh|busc|procur|ler|lend|ver\b|revis|execut|consert)", re.I)}


def promete(texto):
    """«I'll delete it», «vou verificar»: anuncia algo que va a hacer. Si ahí termina, no lo hizo."""
    return _actual != "es" and bool(_PROMETE[_actual].search(texto))


def da_por_hecho(texto):
    """Si dice que hizo algo, en inglés o en portugués. En español lo mira cerebro/verificacion.py."""
    return _actual != "es" and bool(_HECHO[_actual].search(texto))
