"""Qué herramientas ve el modelo en cada pedido.

Todas las que ve, las tiene que leer antes de contestar: con todas juntas tarda más en empezar, ocupa más placa y elige peor. Por eso siempre ve
las de todos los días, y las demás se suman según de qué se habla. Si le falta alguna, la trae él mismo con mas_herramientas.
"""

import re
from dataclasses import dataclass

from herramientas import base
from memoria import normal

# Van primero y en este orden en todos los pedidos: así el modelo ya las tiene leídas.
SIEMPRE = tuple("""
    agregar_tarea guardar_nota crear_recordatorio programar_tarea ver_guardado quitar_guardado recordar_dato buscar_recuerdos corregir_recuerdo
    deshacer_ultimo abrir_programa ver_abiertos acomodar_ventana cerrar_programa ver_controles usar_control leer_ventana presionar_teclas escribir_texto
    usar_skill buscar_archivos ver_carpeta leer_archivo abrir_archivo crear_archivo abrir_web buscar_internet leer_pagina investigar clima mirar_pantalla
    ver_equipo poner_volumen control_multimedia calcular energia modo_gaming ver_dispositivos controlar_dispositivo""".split())


@dataclass(frozen=True)
class Grupo:
    que: str                # para qué sirven, como lo lee el modelo
    herramientas: tuple
    de_que: str             # de qué habla un pedido que las necesita
    accion: str = ""        # y qué quiere hacer con eso, si con hablar del tema no alcanza
    cerca: tuple = ()       # si se venían usando estas, ya se está hablando de eso


def _grupo(que, herramientas, de_que, accion="", cerca=""):
    return Grupo(que, tuple(herramientas.split()), rf"\b(?:{de_que})", rf"\b(?:{accion})" if accion else "", tuple(cerca.split()))


GRUPOS = {
    "github": _grupo("buscar repositorios públicos y versiones de GitHub, verificar instaladores",
                     "buscar_github version_github descargar_github", r"github|repositorio"),
    "spotify": _grupo("controlar la sesión de Spotify en Windows", "controlar_spotify", r"spotify|espotif",
                      r"musica|reprodu|play|cancion|tema|pausa|siguiente|anterior|reanuda|estado"),
    "archivos": _grupo(
        "crear carpetas, y mover, copiar, renombrar, ordenar, cambiar o borrar archivos",
        "crear_carpeta cambiar_archivo organizar_archivos ordenar_carpeta borrar_archivos descomprimir_archivo crear_word",
        r"archiv|carpet|descargas\b|escritorio\b|documentos?\b|papelera|imagen|fotos?\b|videos?\b|audios?\b|musica\b|canciones|pdfs?\b|txt\b|docx?\b|xlsx?\b|csv\b|"
        r"zip\b|jpe?g\b|png\b|mp[34]\b|word\b|excel\b|informe|duplicad|repetid|pendrive|[a-z]:\\",
        r"descompr|extra[ei]|abri|mov[eai]|muev|copi|pas[aeo]|pon[eg]?|junt|separ|orden|organi|acomod|clasific|renombr|borr|elimin|limpi|sac[ao]|mand|reempla|cambi|agreg|anot|suma|escrib|"
        r"modific|crea|arma|hace|haz\b|guard|llev|duplic|repetid|tir[ae]|vaci",
        "buscar_archivos ver_carpeta leer_archivo abrir_archivo crear_archivo"),
    "documentos": _grupo(
        "pasar archivos de un formato a otro, también audio, video y PDF, y leer entero un documento para resumirlo, traducirlo o explicarlo", "convertir_archivos procesar_documento",
        r"archiv|documento|informe|apunte|libro|contrato|pdfs?\b|words?\b|excels?\b|planilla|txt\b|docx?\b|xlsx?\b|csv\b|json\b|fotos?\b|imagen|png\b|jpe?g\b|webp\b|svg\b|"
        r"mp[34]\b|wav\b|m4a\b|audios?\b|videos?\b|cancion",
        r"convert|convier|pas[aeo]|transform|export|resum|traduc|traduz|explic|junt|un[ie]|sac[ao]|extra[ei]|de que (?:se )?trat|(?:a|en|como) (?:un )?(?:pdf|word|excel|csv|mp[34]|png|jpe?g)\b"),
    "imagenes": _grupo(
        "crear una imagen desde una descripción y cambiar con palabras lo que se ve en una; buscar imágenes por lo que se ve, en internet o entre las fotos guardadas; dibujar gráficos y diagramas; y mirar, recortar o convertir una imagen",
        "crear_imagen editar_imagen buscar_imagenes hacer_grafico hacer_diagrama mirar_imagen preparar_imagenes",
        r"imagen|fotos?\b|png\b|jpe?g\b|webp\b|gif\b|miniatura|captura|dibuj|recort|wallpaper|fondo de pantalla|logo\b|graficos?\b|grafica (?:de|con|sobre)|meme|diagrama|organigrama|"
        r"esquema|mapa (?:conceptual|mental)|flujo"),
    "videos": _grupo(
        "crear un video corto, poner una canción o un video, manejar el de YouTube que está abierto o abrir uno de la lista, y ver uno para contar qué dice o qué muestra",
        "crear_video reproducir controlar_youtube abrir_resultado ver_video",
        r"videos?\b|youtube|youtu\.be|subtitulos?\b|resultados?\b|tutorial|clips?\b|twitch|transcri|reproduc|"
        r"(?:pon(?:e|eme|er|me|gas)?|escuchar) (?:(?:un|el|algun) tema|(?:una|la|alguna) cancion|musica|algo|temas|canciones) de\b|escuchar a\b"),
    "programacion": _grupo(
        "proyectos de programación del usuario: leer, escribir y probar código, y correr sus comandos; y tus guías de programación y ciberseguridad",
        "ver_proyecto cambiar_proyecto buscar_codigo leer_codigo editar_codigo probar_pagina ejecutar_comando detener_comando respaldar_proyecto consultar_guia",
        r"proyecto|codigo|program(?:ar|acion|ador|emos|es|ame)\b|funcion\b|script|python|javascript|typescript|html\b|css\b|java\b|rust\b|sql\b|bugs?\b|compil|"
        r"c\+\+|c#|\bcsharp|kotlin|\bphp\b|golang|\blua\b|\bflutter|\breact\b|\bdjango|\bflask\b|\bunity\b|\bgodot\b|arduino|\broblox\b|\bapi\b|backend|frontend|powershell|"
        r"\b(?:cre|hac|hag|haz|arm|desarroll|escrib)\w* .*\b(?:app|aplicacion|juego|bot|pagina web|sitio|calculadora|plugin|extension)\b|"
        r"pytest|npm\b|git\b|github|repositorio|(?:corr[ei]\w*|pas[ae]\w*) (?:las |los )?(?:pruebas|tests)|\w+\.(?:py|jsx?|tsx?|html|css|json|java|c|cpp|cs|rs|go|php|sql|lua|bat|ps1)\b"),
    "misiones": _grupo(
        "trabajos largos por tu cuenta, estudiar un tema durante un rato, avisar cuando pase algo, y rutinas",
        "crear_mision avisar_cuando estudiar ver_misiones controlar_mision crear_rutina ejecutar_rutina",
        r"misi|rutina|estudi|aprend|vigil|supervis|monitore|encarg|segundo plano|de fondo|sin parar|por tu cuenta|mientras (?:tanto|yo|duermo|juego|no estoy)|"
        r"durante (?:\d|un|una|media|la noche|toda)|cuando (?:termin|baj|sub|lleg|pas|hay|se |est|acab|complet|cierr|abr)|avis\w* (?:si|cuando)"),
    "salud": _grupo(
        "por qué la PC anda lenta o falla, cuánto rinde, y qué ocupa lugar en los discos", "diagnosticar_pc medir_rendimiento ver_espacio",
        r"lent[ao]|pesad[ao]|tild|colg|cuelg|trab[ao]|lagg?|rendimiento|diagnos|salud|espacio|lugar|llen[ao]\b|fps\b|calient|temperatura|pantallazo|pantalla azul|pedal|"
        r"anda (?:mal|raro)|sol[ao]\b.*(?:apaga|reinicia)|(?:apaga|reinicia|cierra) sol[ao]|optimi|aceler|ocupa|problemas?\b|"
        r"revis\w* (?:la |mi |el |mis |los )?(?:pc|compu|equipo|disco|conexion|internet)"),
    "instalar": _grupo(
        "buscar, descargar e instalar programas, y descargar cualquier archivo de internet", "buscar_instalable instalar_programa descargar_archivo abrir_instalador",
        r"instal|desinstal|descarg[aou]|winget|actualiz|baj(?:a|ar|ame|ate|alo)\b.*(?:programa|app|aplicacion|juego|navegador)|"
        r"(?:quiero|necesito|pone\w*) (?:el |la |un |una )?[\w ]{2,30} en (?:la|mi) (?:pc|compu)"),
    "administracion": _grupo(
        "adentro de Windows: correr comandos en la consola para consultar, reparar o configurar cualquier cosa, el Registro, el antivirus y los controladores",
        "consola ver_registro cambiar_registro antivirus controladores",
        r"consola|powershell|cmd\b|terminal\b|comandos?\b|registro (?:de windows|del sistema)|regedit|hkcu|hklm|antivirus|virus|defender|malware|driver|controlador|servicios?\b|firewall|"
        r"\bip\b|dns\b|puertos?\b|proceso|administrador|wi-?fi|\bred\b|sfc\b|dism\b|chkdsk|repar|arregl|configura|actualizaciones|temporales|punto de restauracion|"
        r"(?:se abren?|arranca\w*|inicia\w*) (?:sol[oa]s? )?(?:con|al|cuando) "),
    "ajustes": _grupo(
        "ajustes de Windows (modo oscuro, fondo, brillo, resolución, por dónde suena, micrófono, Wi-Fi, Bluetooth, energía, qué se abre al iniciar, servicios, impresora), actualizarlo, "
        "desinstalar programas, cerrar a la fuerza, liberar espacio, el portapapeles y guardar capturas",
        "ver_windows cambiar_windows terminar_proceso desinstalar_programa liberar_espacio actualizar_windows portapapeles guardar_captura",
        r"(?:modo|tema) (?:oscuro|claro|noche)|tema de windows|fondo (?:de pantalla|de escritorio|del? (?:la )?(?:pc|compu))|wallpaper|brillo|resolucion|\d+ ?hz\b|hercios|frecuencia|bluetooth|wi-?fi|"
        r"parlante|auricular|microfono|salida de (?:sonido|audio)|impresora|energia\b|suspend|papelera|temporales|liber[ae]|portapapeles|lo que copie|capturas?\b|desinstal|servicios?\b|"
        r"(?:al|del) inicio\b|se (?:abren?|inician?|arrancan?) (?:sol[oa]s?|con|al)|inici\w* con windows|a la fuerza|no responde|colgad|tildad|proceso|actualiza\w*|windows update|(?:configuracion|ajustes?|opciones) de|"
        r"duplica\w* (?:la )?pantalla|extender|segunda pantalla|velocidad del (?:mouse|raton)|programas (?:que )?(?:tengo |hay )?instalados|que (?:tengo|hay) instalad|\bred\b|\bip\b"),
    "crear": _grupo(
        "escribir y correr un programa para crear, convertir o calcular lo que sea: presentaciones, PDF, planillas con fórmulas, imágenes, sonidos, páginas, juegos",
        "correr_programa",
        r"presentacion|diapositiva|power ?point|pptx?\b|slides?\b|pdfs?\b|excel|xlsx?\b|planilla|word\b|docx?\b|epub|folleto|curriculum|\bcv\b|factura|calendario|certificado|afiche|poster|"
        r"logo|icono|imagen|dibuj|animacion|gif\b|sonido|melodia|musica|juego|pagina web|sitio web|simula|calcul|codigo qr|\bqr\b|codigo de barras|mapa|"
        r"datos|estadistic|script|\b(?:un|otro) programa (?:que|para)\b|zip\b|marca de agua|unir|separar",
        r"cre[ae]|hac[eé]|haz\b|hag|arm[aeo]|gener|dise|dibuj|escrib|program|convert|convier|calcul|simul|un[ie]|junt|separ|saca|pas[aeo]|prepar|constru|quiero|necesito"),
    "sumar": _grupo(
        "sumarte skills, que son guías para hacer mejor algo, y conectores (MCP) con servicios como Notion, GitHub, Canva, Todoist o Figma; buscarlos, escribir una skill propia y quitarlos",
        "buscar_skills instalar_skill crear_skill quitar_skill buscar_conectores conectar_servicio desconectar_servicio",
        r"skills?\b|conector|\bmcp\b|conect(?:a|ate|ar|arte|ame|emos)\b.*\b(?:con|a|mi)\b|^\W*(?:orion\W+)?conecta(?:te|me)? \w+\W*$|integra|notion|github|canva|todoist|linear\b|monday|clickup|jira|confluence|airtable|figma|vercel|supabase|"
        r"cloudflare|webflow|sentry|google (?:drive|calendar|docs)|gmail|slack|trello|hugging ?face|(?:como quiero|la forma en) que (?:hagas|escribas)|siempre que te pida|aprend\w+ a hacer"),
    "claves": _grupo(
        "escribir una contraseña o un dato que el usuario guardó, y pedirle lo que solo puede hacer una persona", "usar_clave pedir_ayuda",
        r"contrasen|clave|password|pass\b|iniciar? sesion|loguea|login|tarjeta|captcha|robot\b|codigo (?:que|de verificacion)|cuenta de|formulario|registr(?:ame|arme|ate)"),
    "orion": _grupo(
        "programarte una herramienta nueva para algo que ninguna de las tuyas sabe hacer, o arreglar una que programaste; cambiar tu propio código; mejorarte a ti mismo; cambiar tus permisos, y borrar lo que hablaron; "
        "saber dónde estás instalado, cuánto ocupas y qué modelo usas; cambiar tu voz, mudarte de carpeta o de disco, cerrarte o reiniciarte",
        "crear_herramienta mi_codigo mejorarse cambiar_permiso cambiar_autonomia borrar_charla ver_orion cerrar_orion mover_orion cambiar_voz",
        r"auto(?:instal|mejor|modific|actualiz)\w*|(?:estas|te encontras|te encuentras|te) (?:instalad|ubicad)|instal[ae]r?te\b|cuant\w* (?:pesas|ocupas|consumis|consumes|gastas)|"
        r"que (?:modelo|version|ia) (?:usas|utilizas|tenes|tienes|sos|eres|estas)|mud[ae]r?te\b|cambia(?:r?te)? de (?:lugar|carpeta|disco)|(?:cerr[ae]|cierra|reinici[ae]|apag[ae])r?te\b|"
        r"limitacion|limites|restriccion|autonom|(?:hace|haz|hagas) todo (?:sol[oa]|sin)|a todo que si|(?:tu|su|propio) (?:propio )?codigo|codigo (?:tuyo|propio|de orion)|(?:modific|reprogram)[ae]r?te\b|tu (?:ventana|interfaz|programa)\b|"
        r"\bvo(?:z|ces)\b(?! alta)|"
        r"(?:auto)?mejora(?:te|rte|r tu)\b|corregi(?:te| tus)|automodific|tus errores|herramienta|funcion(?:es)? nueva|nuev[ao]s? (?:funcion|habilidad|capacidad)|program(?:ate|arte|a algo|ame algo)|agregate|sumate|ensenate|(?:crea|hace|arma|programa)te\b|"
        r"(?:borr|elimin|limpi|vaci|olvid)\w* .*(?:chat|charla|conversaci|historial|lo que (?:hablamos|hablemos|te dije))|permis|autoriz|sin preguntar|no (?:me )?preguntes|deja(?:me)? de preguntar|preguntame antes|pregunta(?:me)? siempre|bloquea (?:el|la|los|las|que)\b"),
    "modelos": _grupo(
        "los modelos de IA que corren en esta PC: ver los que hay, buscar otros en Ollama y Hugging Face, instalarlos, cambiar cuál usas y quitarlos",
        "ver_modelos buscar_modelos instalar_modelo usar_modelo quitar_modelo",
        r"modelos?\b|\bias?\b|inteligencias? artificial|cerebro\b|ollama|hugging ?face|gguf|llama\.?cpp|lm ?studio|gemma|qwen|llama ?\d|mistral|deepseek|phi ?-?\d|gpt-?oss|granite|nemotron"),
    "ias": _grupo(
        "las IA propias del usuario, hechas en esta PC: crear una especialista o una versión chica tuya, preguntarle, enseñarle, mejorarla; y guardar en una carpeta lo que aprendiste",
        "crear_ia preguntar_a_ia ensenar_a_ia manejar_ia guardar_aprendido",
        r"(?:\bias?\b|inteligencias? artificial|cerebro|modelo) (?:propi|nuev|que (?:sepa|aprenda|hable|conteste|entienda)|para|especial|local)|(?:tu|su|mi|una) (?:propi[ao] )?(?:ia|inteligencia)\b|"
        r"(?:cre|entren|ensen|mejor|arm|hac)\w* .*\b(?:ias?|inteligencia artificial)\b|"
        r"(?:guard|export|dej|copi|sac)\w* .*(?:lo que (?:aprend|estudi|sab)|conocimiento|memoria)|lo que (?:aprendas|aprendes|vayas aprendiendo)"),
    "planes": _grupo(
        "armar un proyecto que no sea de código, con tareas, plazos y qué va antes de qué", "planear_proyecto",
        r"proyecto|plan(?:es|ear\w*|ific\w*)?\b|cronograma|etapas?\b|plazos?\b|mudanza|viaje|evento|fiesta|casamiento|examen|entrega\b|tareas",
        r"plan|cronograma|etapas?\b|plazos?\b|venc|depend|arm[aeo]|organi|prepar|divid|orden|crea|hace|haz\b|suma|agreg|antes de|despues de"),
    "bienestar": _grupo(
        "cuánto tiempo usó la PC y con qué programas, y guiar una pausa para respirar, estirar o descansar la vista", "ver_tiempo_de_pantalla ejercicio_de_pausa",
        r"estres|ansi(?:edad|oso)|nervios|agotad|agobiad|cansad|quemad|respir|relaj|descans|estir[aeo]|(?:la |mi )vista\b|los ojos|una pausa|bienestar|tension|contractur|"
        r"tiempo (?:de|frente|en|use|pase|estuve|llevo|jugue)\b|horas (?:llevo|lleve|estuve|pase|use|jugue)|cuanto (?:tiempo )?(?:llevo|use|estuve|pase|jugue)\b"),
    "mouse": _grupo(
        "usar el mouse mirando la pantalla: clic, clic derecho, arrastrar y la rueda, cuando usar_control no alcanza", "clic_en_pantalla arrastrar_en_pantalla mover_rueda",
        r"scroll|rueda (?:del|para)|desplaz|(?:baj|sub)\w* (?:un poco |mas |hasta )*(?:en |por |al |a )?(?:la |el )?(?:pagina|final|fin\b|principio|comienzo|ventana|lista)|solt[aá]|desliz|clic|toc[ao]|tocar|apret|presion|puls[ae]|boton|mouse|cursor|raton|puntero|arrastr|dale a", cerca="mirar_pantalla")}

_EN_GRUPO = {n for g in GRUPOS.values() for n in g.herramientas}
EXTRAS = {}      # los de cada conector que sumó el usuario: los pone conectores.py
_DE_UNO = 16     # cuántas se muestran juntas de un conector que trae muchas

# No es una acción: la resuelve el razonador, sin permisos ni registro.
MAS = base.Herramienta("mas_herramientas", "Buscando con qué hacerlo", "", None, "informacion", {}, lee=True, solo_local=True)


def actualizar():
    """Con qué se cuenta ahora. Hay que llamarla cada vez que cambien los conectores."""
    todos = {**GRUPOS, **EXTRAS}
    MAS.descripcion = ("Te da más herramientas. Úsala en cuanto veas que con las que tienes no alcanza para lo que te piden, y nunca digas que no puedes hacer algo sin haberla "
                       f"probado. Hay de: {'; '.join(f'{id}: {g.que}' for id, g in todos.items())}.")
    MAS.campos = {"para": base.texto("De cuáles", tuple(todos)),
                  **({"que": base.texto("De un conector: qué necesitas hacer ahí, con una o dos palabras en inglés", largo=80, opcional=True)} if EXTRAS else {})}


actualizar()


def _es_de_grupo(nombre):
    return nombre in _EN_GRUPO or any(nombre in g.herramientas for g in EXTRAS.values())


def grupos_de(pedido, usadas=()):
    """Qué grupos necesita: por lo que dice, y por lo que se venía usando en la charla."""
    t, usadas = normal(pedido), set(usadas)
    return [id for id, g in {**GRUPOS, **EXTRAS}.items() if usadas & set(g.herramientas)
            or (re.search(g.de_que, t) or usadas & set(g.cerca)) and (re.search(g.accion, t) if g.accion or not g.cerca else re.search(g.de_que, t))]


def nombradas(texto):
    """Los grupos de las herramientas que nombra ese texto: «para pulsar algo, usa clic_en_pantalla»."""
    nombres = set(re.findall(r"[a-z]+(?:_[a-z]+)+|\b(?:consola|antivirus|controladores)\b", texto))
    return [id for id, g in GRUPOS.items() if nombres & set(g.herramientas)]


def de_grupos(grupos, que=""):
    """que: para qué, si el grupo es de un conector con muchas."""
    hay = {h.nombre: h for h in base.disponibles(True)}
    return [h for id in dict.fromkeys(grupos) if id in GRUPOS or id in EXTRAS
            for h in (_las_que_sirven([hay[n] for n in EXTRAS[id].herramientas if n in hay], que) if id in EXTRAS else [hay[n] for n in GRUPOS[id].herramientas if n in hay])]


def _las_que_sirven(suyas, que):
    """De un conector con muchas, las que hablan de eso. Sin nada que buscar, primero las que miran: con esas se empieza."""
    if len(suyas) <= _DE_UNO:
        return suyas
    dichas = {p[:5] for p in re.findall(r"[a-z]{3,}", normal(que))}

    def puntos(h):
        return sum(3 * (p in normal(h.nombre)) + (p in normal(h.descripcion)) for p in dichas)
    return sorted(suyas, key=lambda h: (-puntos(h), not h.lee))[:_DE_UNO]


def sumadas(local=True):
    """Las que no venían con ORION: las de las extensiones, y las que programó él."""
    return [h for h in base.disponibles(local) if h.nombre not in SIEMPRE and not _es_de_grupo(h.nombre) and not h.interna]


def a_la_vista(grupos=()):
    """Las de siempre, las sumadas, y las de esos grupos."""
    hay = {h.nombre: h for h in base.disponibles(True)}
    return [*(hay[n] for n in SIEMPRE if n in hay), MAS, *sumadas(), *de_grupos(grupos)]


def fijas(herramientas):
    """Cuántas de esas, desde la primera, van en todos los pedidos."""
    return sum(not _es_de_grupo(h.nombre) for h in herramientas)
