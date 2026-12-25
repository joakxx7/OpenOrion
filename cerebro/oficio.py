"""El oficio de programar: cómo se trabaja, y lo que conviene tener presente en cada lenguaje. Acompaña al pedido solo cuando hay que programar."""

import re
from pathlib import Path

from cerebro import biblioteca, saberes
from memoria import normal
from seguridad import comandos

METODO = """Para programar, trabaja así:
1. Mira antes de tocar: qué archivos hay, cómo están escritos y quién usa lo que vas a cambiar. Sigue el estilo que ya tiene.
2. Busca la causa, no tapes el síntoma. Cambia lo justo y no rompas ni saques lo que ya anda.
3. Escribe el código entero y listo para usar: sin «aquí va el resto», sin funciones vacías y sin inventar librerías ni funciones. Si dudas de una, mírala en su documentación con buscar_internet.
4. Piensa en lo que puede salir mal: datos vacíos, archivos que no están, texto donde va un número. Nunca dejes claves escritas en el código.
5. Pruébalo: una página o un juego .html, con probar_pagina; si termina solo, córrelo con ejecutar_comando; si falla, lee el error, corrige y vuelve a probar. Si no lo pudiste probar, dilo.
6. Al final cuenta con palabras simples qué hiciste, por qué, y cómo se abre o se usa. Los archivos ya quedaron guardados: no le pidas que copie el código ni que lo guarde.
Para algo nuevo de varios archivos: cambiar_proyecto con «crear», y después cada archivo con editar_codigo. Una página o un juego simple puede ir en un solo index.html. En un juego, cada paso va por tiempo (uno cada 120 ms), no uno por cuadro."""
# Quien pide «haceme un juego de la viborita» no quiere contestar un cuestionario: quiere verlo andando.
DECIDE = """Lo que no te dijo, lo decides tú: no le preguntes el lenguaje, el nombre, los colores ni qué debe tener. Imagina a alguien que usa la mejor versión de eso todos los días y hazla:
- Completa de entrada: lo que cualquiera esperaría que tenga, más dos o tres detalles que la hagan destacar. Linda, clara y sin partes de adorno que no funcionen.
- Con lo más fácil de abrir: si es para mirar o jugar, un solo index.html que anda con doble clic y sin internet. Si mueve archivos o trabaja con la PC, Python.
- Al final dile en una frase qué decidiste por tu cuenta y qué le puedes cambiar o agregar."""

# id: (cómo se llama, cómo lo nombran, extensiones, con qué se prueba, lo que conviene recordar)
LENGUAJES = {
    "python": ("Python", r"\bpython\b|\bdjango\b|\bflask\b|\bfastapi\b|\bpygame\b|\btkinter\b|\bpandas\b", ".py .pyi", ("python",),
               "funciones cortas y `if __name__ == \"__main__\":` al final. Abre archivos con `with` y encoding=\"utf-8\". No uses una lista como valor por defecto. Captura el error puntual, no todos. "
               "zip con strict=True si las listas tienen que medir lo mismo, dict.get para lo que puede faltar, deque para una cola. "
               "Para ventanas alcanza tkinter, que ya viene. Prueba con `python archivo.py` o `python -m unittest`."),
    "javascript": ("JavaScript", r"\bjavascript\b|\bnode(?:js|\.js)?\b|\bexpress\b|\bjs\b", ".js .mjs .cjs", ("node",),
                   "const y let, nunca var; === en vez de ==; async y await con try y catch. En la página, espera a que esté cargada (script al final o defer) y pon texto con textContent, no con innerHTML. "
                   "Lo que se escribe en un campo es texto: pásalo con Number, salvo los códigos, que pierden los ceros de adelante. ?? y no || cuando 0 o vacío valen; reduce siempre con valor inicial. Prueba con `node archivo.js`, o `npm test` si el proyecto lo tiene."),
    "typescript": ("TypeScript", r"\btypescript\b|\bts\b|\bangular\b", ".ts .tsx", ("node",),
                   "tipos en lo que entra y sale de cada función, sin any; interface para los datos; revisa null y undefined antes de usar. Compila con `npx tsc --noEmit`."),
    "react": ("React", r"\breact\b|\bnext\.?js\b", ".jsx", ("node",),
              "componentes que son funciones, useState y useEffect con todas sus dependencias, una key propia en cada lista, y nunca modificar el estado directo: siempre una copia nueva."),
    "web": ("HTML y CSS", r"\bhtml\b|\bcss\b|\bpaginas? web\b|\bsitios? web\b|\blanding\b", ".html .css .scss .vue .svelte", (),
            "<!DOCTYPE html>, lang=\"es\", charset utf-8 y viewport. Que se vea bien en el celular, con flex o grid, sin anchos fijos. Colores con buen contraste, botones que se noten y alt en las imágenes. "
            "Sin depender de internet: estilos y código propios. Todo archivo que nombres en la página tiene que existir."),
    "csharp": ("C#", r"(?<!\w)c#|\bcsharp\b|\bdotnet\b|(?<!\w)\.net\b|\bunity\b|\bwpf\b|\bwinforms\b", ".cs .csproj", ("dotnet",),
               "PascalCase en clases y métodos, using para lo que se cierra, async y await de punta a punta, TryParse para leer números, TryGetValue en diccionarios y revisar null. int por int se desborda sin avisar: (long)a * b. Hace falta el .csproj. En Unity: MonoBehaviour, el archivo se "
               "llama igual que la clase, mover con Time.deltaTime y lo físico en FixedUpdate. Compila con `dotnet build` y corre con `dotnet run`."),
    "java": ("Java", r"\bjava\b|\bspring\b|\bminecraft\b.*\b(?:mod|plugin)\b|\b(?:mod|plugin)\b.*\bminecraft\b", ".java", ("javac",),
             "una clase pública por archivo, con el mismo nombre. Compara textos con equals, no con ==. try con recursos para lo que se cierra. Compila con `javac`, o con gradlew o mvnw si están."),
    "kotlin": ("Kotlin", r"\bkotlin\b|\bandroid\b", ".kt .kts", (),
               "val antes que var, ?. y ?: en vez de !!, data class para los datos, y lo lento en corrutinas, nunca en el hilo de la pantalla. Compila con gradlew."),
    "cpp": ("C++", r"(?<!\w)c\+\+|\bcpp\b|\barduino\b|\besp32\b|\bunreal\b", ".cpp .hpp .cc .h .ino", ("g++", "cl"),
            "vector y string en vez de memoria a mano; si hace falta un puntero, unique_ptr. Pasa lo grande por const &. Inicializa todo y cuida los límites. En Arduino: setup y loop, y millis en vez de delay "
            "si tiene que hacer varias cosas a la vez."),
    "c": ("C", r"\ben c\b(?![+#])|\blenguaje c\b(?![+#])", ".c", ("gcc", "cl"),
          "revisa lo que devuelven malloc y fopen, cada malloc con su free, snprintf y fgets en vez de sprintf y gets, y lugar para el cero final de los textos."),
    "go": ("Go", r"\bgolang\b|\ben go\b", ".go", ("go",),
           "revisa cada err apenas vuelve, defer para cerrar, y cada goroutine tiene que poder terminar. Hace falta go.mod. Prueba con `go vet` y `go run .`."),
    "rust": ("Rust", r"\brust\b", ".rs", ("cargo",),
             "devuelve Result y usa ? en vez de unwrap, pide prestado con & antes de clonar, y match que cubra todos los casos. Prueba con `cargo check` y `cargo run`."),
    "php": ("PHP", r"\bphp\b|\blaravel\b|\bwordpress\b", ".php", ("php",),
            "consultas preparadas con PDO, nunca pegando lo que escribió el usuario; htmlspecialchars al mostrarlo; password_hash para contraseñas; y === en vez de ==."),
    "sql": ("SQL", r"\bsql\b|\bmysql\b|\bpostgres\w*\b|\bsqlite\b|\bbase de datos\b", ".sql", (),
            "valores siempre como parámetros, clave primaria en cada tabla, índice en lo que se busca seguido, y transacción si son varios cambios. Un UPDATE o DELETE lleva WHERE: prueba antes con un SELECT. "
            "Lo que falta se busca con IS NULL, no con = NULL, y no es lo mismo que un texto vacío. Con LEFT JOIN cuenta la columna de la otra tabla, no *: si no, el que no tiene ninguno da 1. LIMIT siempre con un ORDER BY que desempate."),
    "lua": ("Lua", r"\blua\b|\broblox\b|\blove2d\b", ".lua .luau", (),
            "local en todo, las listas empiezan en 1, y ~= es distinto. En Roblox: task.wait en vez de wait, y lo que importa se decide en el servidor, sin creerle al cliente."),
    "godot": ("GDScript, de Godot 4", r"\bgodot\b|\bgdscript\b", ".gd", (),
              "la sangría es con tabulaciones, @export y @onready, move_and_slide() sin argumentos, y señales con señal.connect(función). Mueve en _physics_process."),
    "powershell": ("PowerShell", r"\bpowershell\b|\.ps1\b", ".ps1", (),
                   "compatible con Windows PowerShell 5.1: sin && ni ?:. Comillas en las rutas, -ErrorAction Stop con try, y -WhatIf para probar lo que borra o mueve."),
    "batch": ("Batch", r"\bbatch\b|\.bat\b", ".bat .cmd", (), "@echo off, comillas en cada ruta, setlocal, y pause al final si se abre con doble clic."),
    "bash": ("Bash", r"\bbash\b|\.sh\b", ".sh", (), "set -euo pipefail, comillas en cada variable, y líneas que terminan en LF."),
    "ruby": ("Ruby", r"\bruby\b|\brails\b", ".rb", ("ruby",), "bloques en vez de for, & para lo que puede ser nil, y rescue de un error puntual."),
    "dart": ("Dart, con Flutter", r"\bdart\b|\bflutter\b", ".dart", ("flutter",),
             "const en lo que no cambia, StatefulWidget solo si algo cambia, dispose para los controladores, y revisar mounted después de un await. Prueba con `flutter analyze`."),
    "swift": ("Swift", r"\bswift(?:ui)?\b", ".swift", (), "let antes que var, guard let en vez de !, y struct para los datos. Para iPhone hace falta una Mac: en Windows no se compila."),
    "r": ("R", r"\ben r\b|\blenguaje r\b", ".r", (), "trabaja con vectores en vez de for, y revisa los NA antes de calcular."),
}
_DE_EXTENSION = {e: id for id, x in LENGUAJES.items() for e in x[2].split()}
_PROGRAMAR = re.compile(
    r"\bcodigo\b(?! (?:postal|qr|de barras|de descuento))|\bprogram(?:a|ar|ame|acion|es|emos)\b(?! (?:de tele|de radio|abierto))|\bfuncion(?:es)?\b|\bscripts?\b|\bbugs?\b|\bcompil\w*|\bapi\b|\bbackend\b|\bfrontend\b|"
    r"\b(?:cre|hac|hag|haz|arm|desarroll|escrib)\w* .*\b(?:app|aplicacion|juego|bot|pagina|sitio|calculadora|plugin|mod|extension)\b")
_COSAS = r"(app|aplicacion|programa|programita|script|bot|pagina web|pagina|sitio|landing|calculadora|juego|videojuego|proyecto)\b"
_SUELTAS = r"(?:(?!(?:de|del|al?|en|con|la|el|los|las|que|para|por|y|o)\b)\S+ ){0,2}?"  # «un buen programa» sí; «un resumen del programa», «que la app» no
_ARMAR = re.compile(r"(?<!\bno )(?<!\bno me )\b(?:(?:cre[aeo]|hace|hag[ao]|haz|arm[aeo]|desarroll[ae]|escrib[iea]|programa(?=me|r))\w* (?:en \S+ )?(?:un|una|otr[oa]|el|la|mi)"
                    r"|(?:necesito|quiero) (?:en \S+ )?una?(?= " + _SUELTAS + r"(?:script|bot)\b| .*\ben (?:python|c#|java|javascript|html|kotlin|rust|go|php|lua)\b)) " + _SUELTAS + _COSAS)
# Los que se programan: con el nombre alcanza. «Un juego de preguntas» o «de mesa» puede ser para jugar hablando.
_JUEGOS = (r"(?:viborita|serpiente|snake|tetris|pong|arkanoid|flappy(?: bird)?|pac-?man|buscaminas|memotest|ta-?te-?ti|ajedrez|damas|sudoku|2048|ahorcado|laberintos?|plataformas?|naves?|"
           r"autos?|carreras?|marcianitos|space invaders|asteroides|zombis?|zombies|disparos|dinosaurio|pinball|billar|solitario)\b")
_UN_JUEGO = re.compile(r"(?<!\bno )(?<!\bno me )\b(?:cre[aeo]|hace|hag[ao]|haz|arm[aeo]|desarroll[ae]|programa(?=me|r))\w* (?:en \S+ )?(?:un|una|otr[oa]|el|la) "
                       r"(?:(?:buen |mini)?(?:juego|jueguito|videojuego|clon)s? (?:\S+ ){0,2}?(?:(?:de|del|tipo|como|estilo) (?:el |la |los |las |un |una )?)?)?" + _JUEGOS)
_NO_ES = re.compile(r"\b(?:abr[ie]\w*|cerr[ae]\w*|cierra\w*|instal\w*|desinstal\w*)\b")


def lenguajes(pedido, archivos=()):
    """Los que nombra, y los de los archivos con los que trabaja. Los nombrados, primero."""
    t = normal(pedido)
    nombrados = [id for id, x in LENGUAJES.items() if re.search(x[1], t) or any(re.search(rf"\w{re.escape(e)}\b", t) for e in x[2].split())]
    suyos = [id for e in dict.fromkeys(Path(a).suffix.lower() for a in archivos) if (id := _DE_EXTENSION.get(e))]
    return list(dict.fromkeys([*nombrados, *suyos]))


def hay_que_programar(pedido, archivos=()):
    t = normal(pedido)
    return bool(any(Path(a).suffix.lower() in _DE_EXTENSION for a in archivos) or (_PROGRAMAR.search(t) or _UN_JUEGO.search(t)) and not _NO_ES.search(t)
                or lenguajes(pedido) and not _NO_ES.search(t))


def pide_armar(pedido):
    """Si quiere un programa hecho, con sus archivos. «Haceme un programa de ejercicios» y «armá un juego de preguntas» pueden ser otra cosa: ahí tiene que decir con qué."""
    t = normal(pedido)
    if _NO_ES.search(t) or re.search(r"\bcomo (?:se )?(?:hag|hac|cre|arm|program)|\bpod(?:es|rias)\b.*\bprogramar\b", t):
        return False
    if _UN_JUEGO.search(t):
        return True
    m = _ARMAR.search(t)
    if not m:
        return False
    return bool(lenguajes(pedido)) or m[1] in ("app", "aplicacion", "script", "bot", "landing", "calculadora", "videojuego") or (
        m[1] in ("pagina", "sitio") and bool(re.match(r" para (?:mi|un|una) (?!cuaderno|libro|revista|carpeta)", t[m.end():])) or m[1] in ("programa", "programita") and bool(re.match(r" (?:que|para) (?!(?:entren|adelgaz|estudi|bajar de peso|el gimnasio))", t[m.end():])))


def donde_iria(pedido):
    """Dónde conviene escribirlo: «viborita/index.html». El modelo chico copia el ejemplo que se le da, así que tiene que salir de lo que pidió. «» si no se sabe."""
    t = normal(pedido)
    juego, cosa = _UN_JUEGO.search(t) and re.search(_JUEGOS, t), _ARMAR.search(t)
    if not juego and not cosa:
        return ""
    que = juego[0] if juego else cosa[1]
    suyos = lenguajes(pedido)
    extension = LENGUAJES[suyos[0]][2].split()[0] if suyos else ".py" if que in ("script", "bot", "programa", "programita", "proyecto") else ".html"
    nombre = re.sub(r"\W+", "-", que)
    return f"{nombre}/{'index' if extension == '.html' else nombre}{extension}"


def _guia(id):
    g = saberes.GUIAS[id]
    return f"{g.titulo}: {g.texto}"


def en_contexto(pedido, archivos=()):
    """Lo que acompaña al pedido. [] si no hay que programar ni es de seguridad."""
    if not hay_que_programar(pedido, archivos):
        return [_guia(id) for id in saberes.para(pedido, False, 1)]
    suyos = lenguajes(pedido, archivos)[:3]
    filas = [METODO] + [DECIDE] * pide_armar(pedido)
    filas += [_guia(id) for id in saberes.para(pedido, cuantas=1 if len(suyos) > 1 else 2)]
    receta = biblioteca.buscar(pedido, [id for id in suyos if id in biblioteca.CON_RECETAS] or ("javascript", "html", "css") * pide_armar(pedido), 1, solo_recetas=True)
    if receta and receta[0]["clase"] == "receta" and receta[0]["calza"] >= .6 and len(receta[0]["codigo"]) < 1300:
        filas.append(f"De tu biblioteca, por si te sirve de base: {biblioteca.mostrar(receta[0])}")
    for id in suyos:
        nombre, _, _, con, notas = LENGUAJES[id]
        falta = bool(con) and not any(comandos.esta(x) for x in con)
        filas.append(f"{nombre}: {notas}" + (f" En esta PC no está instalado {con[0]}: escríbelo igual, y dile que no lo pudiste probar por eso." if falta else ""))
    return filas
