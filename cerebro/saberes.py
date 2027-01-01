"""Lo que sabe de desarrollo de software y de ciberseguridad, en guías cortas.

Son muchas y no se mandan todas: cada una ocupa lugar y tiempo de lectura en cada pedido. Con el pedido van las que vienen al caso, una o dos, y las
demás se leen con consultar_guia. Para sumar una alcanza con agregarla acá.
"""

import re
from dataclasses import dataclass

from memoria import normal, raices

_A_LA_VEZ = 2


@dataclass(frozen=True)
class Guia:
    titulo: str
    de_que: str      # de qué habla un pedido que la necesita, sin acentos
    texto: str
    seguridad: bool = False  # también sirve sin programar: «¿cómo sé si mi contraseña se filtró?»


GUIAS = {
    # ---------- Qué se arma ----------
    "juegos": Guia("Juegos", r"juegos?\b|videojuego|viborita|snake|tetris|pong\b|arkanoid|flappy|plataformas\b|ajedrez|ta-?te-?ti|memotest|buscaminas|naves\b|laberinto|pacman|sprites?\b|colision",
        "Un juego simple para la PC: un solo index.html con canvas, que se abre con doble clic. "
        "Bucle con requestAnimationFrame y dt = min((ahora - antes) / 1000, 0.05); todo se mueve por velocidad * dt, nunca por cuadro. "
        "Separa estado, actualizar(dt) y dibujar(). Estados: inicio, jugando, pausa, perdiste; siempre se puede volver a empezar sin recargar. "
        "Teclado con un conjunto de teclas apretadas en keydown y keyup, preventDefault en flechas y espacio, y botones táctiles si hay pantalla táctil. "
        "Choques: rectángulos con x < b.x + b.w && x + w > b.x (y lo mismo en y); círculos con la distancia al cuadrado. "
        "Lo que se crea seguido, como balas o partículas, se saca de la lista al salir de la pantalla. "
        "Lo que lo hace divertido: dificultad que sube, puntaje y récord en localStorage, sonidos hechos con AudioContext después del primer clic, partículas y un temblor corto al chocar, y transiciones suaves. "
        "Dibuja con formas, degradés y emojis: no nombres imágenes ni sonidos que no existen. Ajusta el canvas a la ventana y a devicePixelRatio. "
        "En una grilla, como la viborita, avanza por pasos de tiempo fijos y guarda la próxima dirección para que no se dé vuelta sobre sí misma."),
    "diseno_web": Guia("Diseño de páginas", r"paginas?\b|sitios?\b|landing|web\b|portfolio|porfolio|diseno|interfaz|\bui\b|\bcss\b|estilos?\b|responsive|menu\b",
        "Decide un carácter según de qué se trata, no una plantilla genérica: una paleta de un color de marca, un neutro y un acento, en variables de :root. "
        "Tipografía con clamp() para que el título crezca con la pantalla, line-height 1.5 en el texto y no más de 70 letras por renglón. Espacios de una misma escala: 4, 8, 16, 24, 40, 64. "
        "Estructura con header, nav, main, section y footer, y un solo h1. Primero celular: grid con repeat(auto-fit, minmax(min(100%, 16rem), 1fr)), y gap en vez de márgenes sueltos. "
        "Contenido de verdad para ese negocio, con nombres, precios y horarios creíbles, nunca «lorem ipsum»; avisa cuáles son de ejemplo. "
        "Una portada con qué es, para quién y un botón principal; después lo que ofrece, por qué elegirlo y cómo contactarlo. "
        "Detalles: :focus-visible notorio, hover con transición de 150 a 250 ms, prefers-reduced-motion, contraste de 4.5 a 1, campos con label. "
        "Sin fotos a mano: degradés, SVG propio o emojis grandes, nunca una imagen que no existe. Que no aparezca una barra para correr de costado en 360 px de ancho."),
    "app_web": Guia("Aplicaciones web", r"\bapps?\b|aplicacion|calculadora|lista de|tareas\b|to-?do|dashboard|tablero|panel\b|inventario|turnos|presupuesto|gastos|crud\b|\bpwa\b|formulario",
        "Para uso personal alcanza con una página que guarda en localStorage y anda sin internet; un servidor solo si varias personas comparten datos. "
        "Un solo objeto con el estado, una función guardar() y una dibujar() que arma la pantalla desde ese estado: así nunca quedan distintos. "
        "Al leer lo guardado, JSON.parse dentro de try y valores por defecto. Cada elemento con id propio (crypto.randomUUID), nunca su posición en la lista. "
        "Que traiga lo que se espera sin que lo pidan: agregar con Enter, editar, borrar con deshacer, buscar o filtrar, un mensaje cuando está vacío, y exportar e importar los datos. "
        "Valida al enviar y muestra el error al lado del campo. Números y dinero con Intl.NumberFormat, fechas con Intl.DateTimeFormat; el dinero, en centavos enteros. "
        "Una calculadora no usa eval: separa los números de las operaciones y respeta la precedencia, con el teclado y sin dividir por cero. "
        "Lo que escribe el usuario se muestra con textContent. Un clic en una lista se escucha una vez en el contenedor, con closest()."),
    "api": Guia("Servidores y API", r"\bapis?\b|backend|servidor|endpoint|\brest\b|graphql|express|fastapi|flask|django|webhook|microservicio",
        "Rutas con sustantivos en plural: GET /pedidos, POST /pedidos, GET /pedidos/12. Códigos: 200, 201 al crear, 204 sin contenido, 400 si está mal pedido, 401 sin sesión, 403 sin permiso, 404, 409 si choca, 422 si no valida, 500 sin detalles internos. "
        "Todo error con la misma forma: {\"error\": {\"codigo\", \"mensaje\"}}. Valida lo que entra en el borde, con un esquema (pydantic, zod), y adentro ya confía en eso. "
        "Tres capas: ruta, que entiende el pedido; servicio, con las reglas; y datos. Las listas, paginadas y con un máximo. "
        "Límite de tamaño y de cantidad de pedidos, tiempos máximos hacia afuera, y reintentos con espera creciente solo si repetir no hace daño. "
        "Cobrar o crear dos veces se evita con una clave de idempotencia. Un webhook se verifica por su firma, contesta rápido y trabaja después. "
        "Configuración por variables de entorno, con un .env.example y el .env fuera de git. Un /salud para saber si anda. Registros con fecha, ruta, código y duración, sin claves ni datos personales. "
        "Escucha en 127.0.0.1 mientras se desarrolla."),
    "datos": Guia("Bases de datos", r"base de datos|bases de datos|\bsql\b|sqlite|postgres|mysql|mongo|redis|tabla[s]?\b|consulta|\borm\b|migracion|\bindices?\b",
        "Para un programa de una sola PC, SQLite: un archivo, sin instalar nada. Con varios usuarios escribiendo a la vez, PostgreSQL. "
        "Una tabla por cosa, clave primaria, claves foráneas activas (en SQLite, PRAGMA foreign_keys = ON) y NOT NULL, UNIQUE y CHECK: las reglas que cuida la base no se rompen. "
        "No guardes listas separadas por comas: va otra tabla. Fechas en UTC y formato ISO; dinero en enteros. "
        "Parámetros siempre, nunca pegar textos. Varios cambios que van juntos, en una transacción. "
        "Índices en lo que se filtra, se une y se ordena; el orden de las columnas importa, y cada índice hace más lento escribir. Mira el plan con EXPLAIN antes de agregar uno. "
        "El error clásico es pedir una lista y después una consulta por cada elemento: se trae todo junto con JOIN o IN. "
        "Los cambios de estructura van en migraciones numeradas; en producción, primero agregar, después copiar y recién al final sacar lo viejo. "
        "Copia de seguridad antes de tocar datos, y probar que se puede restaurar."),
    "escritorio": Guia("Programas de escritorio", r"escritorio\b|ventanas?\b|tkinter|pyqt|pyside|electron|tauri|\bwpf\b|winforms|\.exe\b|ejecutable|pyinstaller|instalador",
        "En Python, tkinter con ttk alcanza para algo simple; PySide6 para algo más pulido. En C#, WPF o WinForms. Una página propia dentro de una ventana sirve si importa el diseño. "
        "Nada lento en el hilo de la ventana, porque se congela: va en otro hilo y vuelve con after() en tkinter, señales en Qt o Dispatcher en WPF. Solo el hilo principal toca la pantalla. "
        "Separa la lógica de la ventana, así se puede probar sin abrirla. Guarda los datos en %APPDATA%\\NombreDelPrograma, no al lado del ejecutable. "
        "Nitidez en pantallas con escala: SetProcessDpiAwareness antes de crear la ventana. "
        "Para hacer un .exe: pyinstaller --onefile --windowed programa.py; los archivos que lleva adentro se buscan con sys._MEIPASS. Sin firma, Windows avisa la primera vez: es esperable, y no se desactiva ninguna protección por eso. "
        "Atajos de teclado, Enter y Escape, tamaño mínimo, recordar la posición y preguntar antes de cerrar con cambios sin guardar."),
    "movil": Guia("Aplicaciones para celular", r"android|\bios\b|iphone|celular|movil|flutter|react native|expo\b|jetpack|swiftui|\bapk\b",
        "Lo más rápido para uso propio es una página que se instala (PWA): manifest.json, íconos y service worker; necesita https o localhost. "
        "Para una app de verdad en los dos sistemas, Flutter o React Native con Expo; solo Android, Kotlin con Jetpack Compose. La versión de iPhone se compila en una Mac o en la nube de Expo. "
        "El estado vive fuera de la pantalla (ViewModel, Riverpod), porque girar el teléfono la destruye. La lista larga se dibuja de a partes: LazyColumn, ListView.builder, FlatList. "
        "Todo pedido tiene tres pantallas: cargando, error con botón de reintentar, y vacío. Guarda lo último para que abra sin señal. "
        "Pide cada permiso cuando hace falta y explica para qué. Botones de 48 dp como mínimo, respetar los bordes seguros y el teclado abierto, modo oscuro. "
        "Las claves de una API no van adentro de la app: cualquiera las saca. Van en un servidor propio."),
    "bots": Guia("Bots", r"\bbots?\b|discord|telegram|twitch|whatsapp|slash command",
        "El token va en una variable de entorno o en .env, nunca en el código: quien lo tiene maneja el bot. Si se filtró, se regenera en el portal. "
        "Discord: discord.py o discord.js con comandos de barra; pide solo los intents que usa, y message_content se activa aparte en el portal. Contesta antes de 3 segundos, o avisa con defer() y completa después. "
        "Telegram: python-telegram-bot, con ApplicationBuilder y run_polling() para la PC; webhook para un servidor. "
        "No bloquees: nada de time.sleep ni requests dentro de async, va asyncio.sleep y aiohttp. "
        "Un manejador de errores general que lo anote y le diga algo al usuario. Límites de uso por persona, y respetar los topes de la plataforma en vez de insistir. "
        "Los comandos de administración comprueban el permiso de quien los pide. Guarda los datos en SQLite para que sobrevivan a un reinicio. "
        "WhatsApp solo se automatiza bien con su API oficial de empresas: las librerías no oficiales pueden terminar en el bloqueo del número."),
    "discord": Guia("Discord y sus servidores", r"discord|\bserver de\b|canal(?:es)? de (?:voz|texto)|webhooks?\b|\bembeds?\b|moderador|mediador",
        "Moverse: Ctrl+K y el nombre lleva a cualquier servidor, canal o persona; Ctrl+/ muestra todos los atajos; Shift+Enter baja de renglón sin mandar; Ctrl+R recarga. Antes de escribir, comprobar en el título de la ventana que sea ese canal. "
        "Mandar, publicar, sancionar o borrar lo ve todo el mundo: se prepara, se muestra y se manda solo si el usuario lo pidió. Una cuenta de persona no se automatiza: Discord la cierra. "
        "Cómo funciona un bot de servidor: una aplicación con su token, un programa que tiene que estar encendido, los intents que pide, y un rol. "
        "Si no contesta, en este orden: ¿está en línea?, ¿ve el canal y puede escribir?, ¿tiene activado Message Content Intent?, ¿cambió el prefijo?, ¿qué dice su registro? "
        "Missing Permissions (50013): su rol está por debajo del que quiere tocar, o le falta ese permiso. Missing Access (50001): no ve ese canal. 4014: faltan los intents en el portal. Los comandos / nuevos pueden tardar una hora. "
        "Revisar un servidor: quién tiene Administrador, qué canales del equipo ve @everyone, el lugar del rol del bot, roles que no usa nadie y webhooks viejos. "
        "Los permisos se suman por rol, y en un canal lo negado a un rol pierde contra lo permitido a otro."),
    "programas": Guia("Google, YouTube, Spotify y Word", r"\b(?:en|con) (?:el |un )?(?:google|you ?tube|spotify|word)\b",
        "Cada búsqueda tiene su dirección, y abrirla con abrir_web es más rápido y seguro que escribir en la página: google.com/search?q=…, con udm=2 para imágenes; google.com/maps/search/…; youtube.com/results?search_query=…; open.spotify.com/search/…. "
        "Google: «frase exacta» entre comillas, -palabra para sacarla, site:sitio.com para buscar en uno solo, filetype:pdf para documentos. "
        "YouTube: reproducir pone un video directamente. Con el video adelante: k o espacio pausa, j y l atrasan y adelantan 10 segundos, f es pantalla completa, m silencia, c subtítulos, Shift+N el siguiente, Shift+punto más rápido. "
        "Spotify: desde afuera se abre la búsqueda, y la canción la elige el usuario. Con la sesión abierta, controlar_spotify pausa, sigue y cambia de tema. No pongas en YouTube lo que pidió en Spotify sin decírselo. "
        "Word: para un documento nuevo, crear_word con el texto completo y los títulos con #. En uno abierto, escribir_texto escribe donde está el cursor: antes comprueba en el título de la ventana que sea ese. "
        "Ctrl+Inicio y Ctrl+Fin van al principio y al final, y F12 es Guardar como; en Word en español, guardar es Ctrl+G, no Ctrl+S. "
        "Si Word o Spotify no están instalados, dilo y usa lo que hay: los .docx se abren con WordPad, y Spotify en el navegador.", True),
    "automatizar": Guia("Automatizar y juntar datos", r"automatiz|scrap|scrapp|extraer datos|renombr|organiz\w* archivos|carpetas?\b|excel|\bcsv\b|planilla|\bpdfs?\b|tarea programada|macro",
        "Con archivos, pathlib. Primero muestra qué haría y recién con --aplicar lo hace; nunca pisa uno que existe: agrega (2). Lo que borra va a la papelera. "
        "Lee los CSV con el módulo csv y encoding utf-8-sig; en países de habla hispana el separador suele ser punto y coma. Excel con openpyxl; los cálculos, como fórmulas y no como números sueltos. "
        "Antes de sacar datos de una página, busca si tiene API o descarga. Si no: requests con BeautifulSoup; Playwright solo si la página se arma con JavaScript. "
        "Respeta robots.txt y los términos, espera entre pedidos, guarda lo bajado para no repetirlo, y no pases por alto un captcha ni un inicio de sesión ajeno. "
        "Elige elementos por algo estable, no por clases generadas, y avisa si vino vacío: seguro cambió la página. "
        "Que se pueda correr dos veces sin duplicar nada. Un registro de qué hizo con cada archivo, y un resumen final con cuántos salieron bien y cuáles no. "
        "Para repetirlo solo, el Programador de tareas de Windows con la ruta completa a python.exe y la carpeta de inicio puesta."),
    "extension": Guia("Extensiones del navegador", r"extension(?:es)? (?:de|para) (?:chrome|edge|firefox|brave|navegador)|manifest\.json|userscript|tampermonkey|content script",
        "Manifest V3: manifest.json con name, version, manifest_version 3 y los permisos mínimos; activeTab en vez de todos los sitios si alcanza. "
        "Partes: content script, que ve la página; service worker, que se duerme y no guarda variables (usa chrome.storage); y popup, que muere al cerrarse. Se hablan con chrome.runtime.sendMessage; si contestas después, devuelve true. "
        "Nada de código traído de internet ni eval: no se permite. Los botones se conectan con addEventListener, no con onclick en el HTML. "
        "Lo que viene de la página no es confiable: textContent, nunca innerHTML. Las páginas que cambian sin recargar se siguen con MutationObserver. "
        "Para probarla: chrome://extensions, modo desarrollador, Cargar descomprimida; después de cada cambio, recargar la extensión y la página."),
    "hardware": Guia("Arduino, ESP32 y electrónica", r"arduino|esp32|esp8266|raspberry|sensor|\bled\b|\breles?\b|servo|mqtt|\bi2c\b|domotica|esphome|microcontrolador",
        "Antes del código, la lista de conexiones pin por pin y los voltajes: el ESP32 es de 3,3 V y no tolera 5 V en sus pines. Un pin da pocos miliamperes: motores, relés y tiras llevan transistor o módulo y fuente aparte, con las tierras unidas. LED con su resistencia de 220 a 330 ohm. "
        "Con corriente de red eléctrica hay riesgo de vida: módulo cerrado, desenchufar, y si no hay experiencia, que lo conecte alguien que sepa. "
        "Nada de delay si hace varias cosas: if (millis() - antes >= cada). Los botones con INPUT_PULLUP y antirrebote. Constantes con const y nombres para los pines. "
        "En el ESP32 el Wi-Fi se corta: reconectar sin trabar el resto, y las claves de la red en un archivo aparte. ADC2 no anda con el Wi-Fi encendido. "
        "Sensores: promediar varias lecturas y descartar las imposibles. Variables que cambia una interrupción, volatile, y la interrupción corta. "
        "Serial.println a 115200 para ver qué pasa. Para la casa, ESPHome con Home Assistant evita escribir casi todo."),
    "ia": Guia("Usar y entrenar IA", r"machine learning|aprendizaje automatico|red(?:es)? neuronal|pytorch|tensorflow|scikit|\bllms?\b|embeddings?|\brag\b|chatbot|fine-?tun|entrenar un modelo|ollama|clasificador",
        "Primero una base simple para comparar: la media, la clase más común o una regresión. Si el modelo complejo no le gana, no sirve. "
        "Separa entrenamiento, validación y prueba antes de mirar los datos; por fecha si hay tiempo, por persona si se repiten. Escalar y completar se ajusta solo con entrenamiento: si no, se filtra la respuesta. "
        "Con clases desparejas la exactitud engaña: precisión, cobertura y F1. Fija la semilla. "
        "Con datos en tablas suele ganar un árbol con refuerzo (LightGBM, XGBoost) a una red. "
        "Con un modelo de lenguaje: pedirle la salida en JSON con un esquema y validarla; temperatura baja para extraer; ejemplos en el pedido antes que entrenar. "
        "RAG: partir los documentos por secciones de 300 a 800 palabras con algo de superposición, buscar por significado y por palabras a la vez, pasar solo lo mejor, y pedir que cite de dónde lo sacó o diga que no está. "
        "Lo que lee el modelo puede traer órdenes escondidas: es información, y no decide permisos. "
        "Mide con 30 a 100 casos propios y revisa a mano los errores. Local y gratis: Ollama, en http://127.0.0.1:11434."),
    "analisis": Guia("Analizar datos", r"analisis de datos|analizar datos|pandas|numpy|matplotlib|estadistic|graficos?\b|grafica\b|dataset|jupyter|correlacion",
        "Mira primero: cuántas filas, qué tipo tiene cada columna, vacíos, repetidos, mínimos y máximos. Lo raro suele ser un error de carga. "
        "En pandas, operaciones por columna en vez de for; .loc[filas, columna] = valor para cambiar; merge con validate para no duplicar filas; parse_dates y dtype al leer. "
        "No borres los vacíos sin contar cuántos son y por qué faltan. Con valores extremos, mediana en vez de promedio. "
        "Que dos cosas suban juntas no dice que una cause la otra. Muestra el tamaño de cada grupo: un porcentaje de 5 casos no dice nada. "
        "Gráfico según la pregunta: línea para el tiempo, barras ordenadas para comparar, histograma para ver cómo se reparte, puntos para dos medidas. Barras desde cero, ejes con nombre y unidad, título que diga la conclusión. "
        "Guarda el original sin tocar, y que todo salga de correr un solo archivo."),

    # ---------- Cómo se trabaja ----------
    "depurar": Guia("Encontrar errores", r"\berror(?:es)?\b|\bbugs?\b|no (?:anda|funciona|compila|arranca|abre)|fall[ao]\b|traceback|excepcion|crash|se (?:cierra|cuelga|traba|rompe)|arregl|corregi|depur|debug",
        "Reproduce el error primero: sin verlo fallar no se sabe si quedó arreglado. Lee el mensaje entero; en Python la causa está en la última línea, en JavaScript en la primera, y la línea que importa es la más cercana que sea del proyecto. "
        "Una hipótesis por vez y una prueba que la descarte. Parte el problema al medio: ¿el dato ya venía mal acá? Imprime el valor y su tipo, no lo que se supone que tiene. "
        "¿Qué cambió desde que andaba? git diff, o git bisect si son muchos cambios. "
        "Sospechosos de siempre: null o undefined, texto en vez de número, uno de más o de menos, una lista compartida que cambia por otro lado, falta un await, zona horaria, ruta relativa a otra carpeta, codificación, versión de la librería, caché vieja. "
        "Si falla a veces: orden entre hilos, dato que depende de la hora, o algo sin inicializar. "
        "Arregla la causa: un try vacío la esconde. Busca si el mismo error está en otros lados, y deja una prueba que falle sin el arreglo. "
        "Si después de tres intentos sigue igual, la hipótesis de base está mal: vuelve a leer el código desde el principio."),
    "pruebas": Guia("Pruebas", r"\btests?\b|testing|pruebas (?:unitarias|automaticas|de integracion)|unittest|pytest|jest\b|vitest|playwright|cobertura|\btdd\b|\bmocks?\b",
        "Prueba lo que hace, no cómo lo hace: entra esto, sale esto. Si cambiar el código por dentro rompe la prueba, la prueba está mal. "
        "Cada una en tres partes: preparar, hacer, comprobar; con un nombre que diga qué pasa y cuándo. "
        "Casos: el normal, vacío, uno, muchos, el límite justo y el siguiente, dato inválido, repetido, y con acentos y espacios. "
        "Muchas chicas y rápidas, algunas que junten las partes y pocas de punta a punta. Imita solo lo de afuera (red, reloj, azar), no lo propio. "
        "Independientes: cada una con su carpeta temporal y su base en memoria, en cualquier orden. Nada de esperas fijas: espera a que pase la condición. "
        "Mira que falle antes de arreglar: una que nunca falló no prueba nada. Todo error corregido deja la suya. "
        "Python: python -m pytest -q, o unittest sin instalar nada. JavaScript: node --test ya viene, o vitest."),
    "arquitectura": Guia("Organizar y mejorar el código", r"arquitectura|refactor|codigo limpio|clean code|patron(?:es)? de diseno|\bsolid\b|estructura(?:r)? (?:de |del |el |un )?(?:proyecto|codigo)|modular|deuda tecnica|mejor(?:a|ar|ame) (?:el |este |mi )?codigo",
        "Empieza simple: un archivo está bien hasta que cuesta encontrar las cosas. Divide por tema (pedidos, usuarios) antes que por tipo (modelos, utilidades). "
        "Las reglas del negocio no conocen la pantalla, la base ni la red: reciben datos y devuelven datos. Lo que toca el mundo va en los bordes. "
        "Una función hace una cosa y su nombre dice cuál. Datos que viajan juntos, en un objeto. Salir temprano en vez de anidar condiciones. Sin números mágicos. "
        "Que un estado imposible no se pueda escribir: un campo estado en vez de tres booleanos. "
        "No abstraigas hasta la tercera repetición: una abstracción equivocada cuesta más que copiar. "
        "Para mejorar lo que existe: primero pruebas que fijen lo que hace hoy, después pasos chicos que siempre dejan todo andando, y nunca mezclar mejorar con agregar algo. "
        "Los comentarios dicen por qué, no qué. Los errores se manejan donde se puede hacer algo con ellos; si no, se dejan subir con contexto. "
        "Antes de sumar una librería: si son diez líneas propias, no hace falta; si es fechas, criptografía o leer un formato, sí."),
    "rendimiento": Guia("Que ande rápido", r"rendimiento|optimiz|lent[oa]\b|mas rapido|acelerar|performance|consume (?:mucha )?(?:memoria|ram|cpu)|fuga de memoria|memory leak|complejidad",
        "Mide antes de tocar: cProfile o py-spy en Python, la pestaña Rendimiento del navegador, EXPLAIN en la base. Casi todo el tiempo se va en un solo lugar, y rara vez es el que se sospecha. "
        "En orden de cuánto rinde: no hacerlo, hacerlo una vez y guardarlo, hacerlo todo junto, un mejor algoritmo, y recién al final afinar líneas. "
        "Buscar en una lista dentro de un bucle es cuadrático: con un set o un diccionario es inmediato. Pegar textos en un bucle: junta en una lista y une al final. "
        "Red y disco cuestan miles de veces más que la memoria: agrupa pedidos, hazlos a la vez con un tope, y guarda lo repetido. Una caché necesita un máximo y una regla de cuándo deja de valer. "
        "Memoria: recorre de a partes en vez de cargar todo. Fugas típicas: listeners y temporizadores que no se sacan, y listas que solo crecen. "
        "En la web: imágenes del tamaño justo con loading=lazy, animar solo transform y opacity, no leer y escribir medidas mezcladas, y listas largas dibujadas de a partes. "
        "Compara con los mismos datos, varias veces, y di cuánto mejoró."),
    "concurrencia": Guia("Varias cosas a la vez", r"concurren|paralel|hilos?\b|threads?\b|async|await|asincron|carrera|deadlock|bloqueo mutuo|corrutina|worker",
        "Esperar (red, disco) se resuelve con async o hilos; calcular, con procesos: en Python común los hilos no aceleran cuentas. "
        "Lo compartido y modificable es el problema: mejor pasar mensajes por una cola que compartir variables. Si hay que compartir, un candado corto, y nunca esperar algo lento con el candado tomado. Dos candados, siempre en el mismo orden. "
        "Leer, sumar y escribir son tres pasos: otro se puede meter en el medio. En una base, UPDATE x = x + 1 o una transacción. "
        "En async, una función bloqueante traba todo: asyncio.to_thread. No dejes una tarea sin dueño: guárdala, espérala y mira su error; TaskGroup o gather. En JavaScript, un forEach con async no espera: for...of, o Promise.all. "
        "Pon tope a cuántas van juntas (Semaphore), un tiempo máximo a cada espera, y una forma de cancelar. Cierra ordenado: avisar, esperar y recién ahí cortar. "
        "En una pantalla, si se piden dos búsquedas, vale la última: AbortController o un número de turno."),
    "algoritmos": Guia("Algoritmos y estructuras de datos", r"algoritmo|estructuras? de datos|\bpilas?\b|\bcolas?\b|listas enlazadas|recursi|grafos?\b|arbol(?:es)?\b|ordenamiento|busqueda binaria|programacion dinamica|backtracking|leetcode|big ?o\b|dijkstra",
        "Aclara qué entra, qué sale, los límites y los casos raros; resuelve uno a mano y recién después escribe. El tamaño dice qué sirve: hasta 20, probar todo; hasta 5 mil, cuadrático; hasta un millón, n log n o lineal. "
        "Qué usar: diccionario o set para «¿ya lo vi?» y contar; pila para lo que se abre y se cierra; cola para ir por niveles; montículo (heapq) para el más chico una y otra vez; dos índices o ventana corrediza para tramos seguidos; sumas acumuladas para sumas de rangos. "
        "Búsqueda binaria también sobre la respuesta, si de un punto en adelante siempre se cumple. "
        "Camino más corto: sin pesos, por niveles (BFS); con pesos positivos, Dijkstra. Orden con dependencias: orden topológico. ¿Están unidos?: union-find. "
        "Programación dinámica: di en palabras qué guarda cada casilla, de cuáles depende, los casos de base y el orden. "
        "Backtracking: elegir, seguir, deshacer, y cortar temprano. Recursión con caso base; en Python, más de mil niveles se hace con una pila. "
        "Explica cuánto tarda y cuánta memoria usa, y pruébalo contra la versión simple con datos al azar."),
    "textos": Guia("Textos, fechas y expresiones regulares", r"\bregex\b|expresion(?:es)? regular|\bparsear\b|fechas?\b|zona horaria|unicode|utf-?8|codificacion|validar (?:un )?(?:mail|correo|telefono)",
        "Todo en UTF-8, dicho a mano al abrir. Si aparece «Ã¡», se leyó UTF-8 como si fuera otra codificación. Para comparar sin acentos: normalizar en NFD y sacar las marcas. "
        "Expresiones regulares: ancla con ^ y $ o fullmatch, clases concretas en vez de .*, y nada de repeticiones adentro de repeticiones, porque se cuelgan con un texto preparado. No sirven para HTML ni JSON: para eso hay lectores. "
        "Un correo se valida con algo simple y mandando un mensaje; un teléfono, con libphonenumber. "
        "Fechas: guarda en UTC, muestra en la zona del usuario, y usa zonas con nombre (America/Montevideo) y no «-3», por los cambios de hora. Un cumpleaños es un día, sin hora ni zona. Sumar un mes no es sumar 30 días. "
        "En JavaScript, new Date('2026-03-05') es medianoche UTC: puede mostrar el día anterior. "
        "Los números con coma decimal dependen del país: al leer, decide el formato y no lo adivines."),
    "git": Guia("Git y GitHub", r"\bgit\b|github|gitlab|commits?\b|\bmerge\b|rebase|\bbranch\b|\brama\b|pull request|repositorio|conflictos? de",
        "Antes de nada, git status y git diff. Un commit por idea, con un título en imperativo de hasta 60 letras y, si hace falta, el porqué abajo. "
        "Primero el .gitignore: node_modules, .venv, __pycache__, .env, lo compilado. "
        "Deshacer: cambios sin guardar de un archivo, git restore; sacar de lo preparado, git restore --staged; el último commit que nadie bajó, git commit --amend; uno ya subido, git revert, que no reescribe la historia. "
        "Lo que parece perdido casi siempre está en git reflog. git reset --hard, clean -fd y push --force borran trabajo: solo si el usuario lo pide sabiendo qué pierde, y mejor --force-with-lease. "
        "Conflicto: quédate con lo que quieren las dos partes, no con una al azar; saca las marcas y prueba antes de seguir. "
        "Una clave que se subió está perdida aunque se borre: primero se cambia la clave, y después se limpia la historia. "
        "Ramas cortas, y pedidos de cambio chicos que digan qué, por qué y cómo probarlo."),
    "publicar": Guia("Docker, servidores y publicar", r"docker|kubernetes|despleg|deploy|publicar|hosting|\bvps\b|nginx|ci/?cd|github actions|produccion|dominio|servidor linux",
        "Una página sin servidor va gratis en GitHub Pages, Cloudflare Pages o Netlify. Con servidor, una plataforma administrada antes que mantener una máquina propia. "
        "Dockerfile: imagen chica con versión fija, primero las dependencias y después el código para aprovechar la caché, dos etapas si se compila, usuario sin privilegios, .dockerignore, y un solo proceso. Los datos, en un volumen. "
        "Configuración por variables de entorno, claves en el gestor del proveedor, nunca en la imagen. "
        "Cada cambio pasa solo por: revisar estilo, probar, armar y publicar lo mismo que se probó. En GitHub Actions, permisos mínimos y acciones de terceros fijadas a una versión. "
        "Publica de forma que se pueda volver atrás en un minuto; la base cambia primero de un modo que sirva a las dos versiones. "
        "HTTPS siempre (Caddy lo resuelve solo). Una máquina propia: entrar por SSH con clave y sin contraseña, solo los puertos necesarios, actualizaciones automáticas y copias fuera de esa máquina. "
        "Ten a mano registros, un aviso si se cae, y qué hacer cuando pasa."),
    "documentar": Guia("Documentar y compartir", r"readme|documentacion|documentar|licencia|open source|codigo abierto|changelog|manual de",
        "Un README contesta en orden: qué es en una frase, cómo se ve (una captura), cómo se instala, cómo se usa con un ejemplo que se pueda copiar, cómo se configura y qué hacer si falla. Prueba los pasos en una carpeta limpia. "
        "Documenta lo que no se ve en el código: por qué se eligió esto, qué supone, qué no hace. En una función pública, qué recibe, qué devuelve y qué errores da. "
        "Versiones con tres números: arreglo, agregado, cambio que rompe. En las novedades, qué cambia para quien lo usa. "
        "Sin licencia, nadie puede usarlo legalmente: MIT permite todo citando al autor; GPL pide que lo derivado también sea abierto. Revisa la de cada librería y cada imagen que incluyas. "
        "Un ejemplo corto que anda vale más que tres párrafos."),

    "ensenar": Guia("Enseñar a programar", r"(?:ensena|explica)\w* (?:a |como )?(?:se )?program|aprend\w* (?:a program|programacion|python|javascript|java\b|sql|c#|html|css)|"
        r"ensena\w* (?:\w+ ){0,3}(?:python|javascript|java\b|sql|c#|html|css|codigo)|(?:ejercicios?|clases?|lecciones|leccion|curso|practicar|retos?) (?:de |para |en )?(?:\w+ ){0,2}(?:program\w*|python|javascript|sql|c#|html)|"
        r"(?:soy|es) (?:un |una )?principiante",
        "Una idea por vez, con algo de todos los días: un carrito, un turno, un marcador; nunca foo y bar. Cada lección tiene siempre lo mismo: qué se aprende en una frase; dos pasos que dicen qué hacer y por qué; "
        "un ejemplo completo de 3 a 15 líneas que se copia y anda; el resultado exacto que tiene que salir; y un reto que cambia una sola cosa y dice qué debería dar, para que se corrija solo. "
        "Corre el ejemplo antes de darlo, y muestra lo que salió de verdad. "
        "El orden: variables y cuentas, textos, listas, if, bucles, funciones, diccionarios, errores, archivos, clases; después un proyecto chico propio, que enseña más que diez ejercicios. "
        "Haz probar los bordes: justo en el límite, uno menos, la lista vacía. "
        "Si se equivoca, no le des la solución: dile qué mirar, con una pista más clara cada vez. Que lea el mensaje de error antes que tú se lo expliques. "
        "Pregunta qué quiere llegar a hacer y elige los ejemplos de ahí. No des la lección siguiente hasta que la anterior le salga.", seguridad=True),

    # ---------- Ciberseguridad ----------
    "codigo_seguro": Guia("Código seguro", r"codigo seguro|vulnerabilidad|inyeccion|\bxss\b|\bcsrf\b|\bssrf\b|owasp|sanitiz|segur(?:o|idad) (?:de|en|del) (?:la |mi |el )?(?:app|aplicacion|web|codigo|sitio|pagina|api)|revis\w* (?:la )?seguridad|auditar",
        "Todo lo que viene de afuera es sospechoso: formularios, direcciones, cabeceras, archivos, y lo que contesta otra API. Se valida al entrar por lo que se permite, no por lo prohibido, y se adapta al salir según a dónde va. "
        "SQL: parámetros. Consola: lista de argumentos, nunca un texto con shell=True. HTML: el escape del motor de plantillas o textContent; innerHTML solo con DOMPurify. Rutas: resolver y comprobar que siga adentro de la carpeta. "
        "El control de acceso es la falla más común: en cada pedido, el servidor comprueba que ese dato sea de ese usuario. Esconder el botón no alcanza. "
        "CSRF: cookies SameSite=Lax y token en lo que cambia algo. SSRF: si el servidor abre direcciones que manda el usuario, bloquear las internas. "
        "Subir archivos: tope de tamaño, tipo por contenido, nombre nuevo y carpeta que no ejecuta. Nada de pickle, eval ni yaml.load con datos ajenos. "
        "Cabeceras: Content-Security-Policy, HSTS, X-Content-Type-Options. CORS con la lista de sitios propios, nunca * con credenciales. "
        "Errores sin detalles hacia afuera. Dependencias: pip-audit, npm audit, versiones fijadas, y mirar el nombre antes de instalar porque hay copias maliciosas. "
        "Al revisar un código, cuenta cada falla con dónde está, qué podría pasar, qué tan grave es y cómo se arregla.", True),
    "cuentas": Guia("Inicio de sesión y permisos en un programa", r"\blogin\b|inicio de sesion|iniciar sesion|autentica|autoriza|registro de usuarios|\bjwt\b|oauth|sesiones|roles\b|hash(?:ear)?\b.*contrasen|contrasen\w* .*(?:base|guardar|hash)",
        "Si se puede, no la escribas: usa la del framework o un servicio (Auth.js, Supabase, Keycloak), o entrar con Google. "
        "Contraseñas con Argon2id, o bcrypt o scrypt; nunca MD5 ni SHA solo, y nunca reversibles. Mínimo 12 letras, sin obligar símbolos, rechazando las filtradas, y permitiendo pegarla. "
        "El mismo mensaje exista o no la cuenta. Tope de intentos por cuenta y por dirección, con espera creciente. "
        "Sesión: identificador al azar en una cookie HttpOnly, Secure y SameSite; cambia al entrar y se borra en el servidor al salir. "
        "JWT solo si hace falta entre servicios: corto, fijando el algoritmo, sin datos privados adentro, y no en localStorage. "
        "Recuperar la contraseña: enlace al azar, de un solo uso, que vence en menos de una hora, y cerrar las otras sesiones. "
        "Segundo factor: app de códigos o, mejor, llaves de acceso. "
        "OAuth: código con PKCE, comprobar state, y direcciones de vuelta exactas. "
        "Permisos en el servidor, negando por defecto, y pruebas de que uno no puede ver lo de otro.", True),
    "cripto": Guia("Criptografía", r"criptograf|cifrar|encriptar|cifrado|encriptacion|\baes\b|\brsa\b|firma digital|certificado (?:ssl|tls|digital)|\bhash\b|sha-?256",
        "No inventes ni armes algoritmos: usa una librería que ya decida bien, como libsodium, cryptography (Fernet o AESGCM) o Web Crypto. "
        "Cifrar un dato: AES-256-GCM o ChaCha20-Poly1305, que además detectan cambios. Un nonce nuevo por mensaje: repetirlo rompe todo. ECB, DES, RC4 y MD5, nunca. "
        "Si la clave sale de una contraseña, Argon2id o scrypt con sal al azar guardada al lado. "
        "Azar de verdad: secrets en Python, crypto.getRandomValues en el navegador; nunca random. "
        "Hash no es cifrar: no se vuelve atrás. Sirve para comprobar que un archivo está igual; para saber quién lo mandó, HMAC o una firma Ed25519. Comparar con compare_digest. "
        "Codificar en base64 no protege nada. "
        "Lo difícil es la clave: separada de los datos, con forma de cambiarla, y pensar qué pasa si se pierde. En Windows, DPAPI o el Administrador de credenciales. "
        "Para una conexión, TLS 1.2 o 1.3, y no apagar la comprobación del certificado para «que ande».", True),
    "pentest": Guia("Pruebas de seguridad con permiso", r"pentest|hacking etico|ethical hack|\bctf\b|kali\b|nmap|burp|metasploit|hackthebox|tryhackme|bug bounty|red team|prueba de penetracion|escanear (?:puertos|la red|mi red)",
        "Solo en equipos propios, en laboratorios hechos para eso (TryHackMe, Hack The Box, Juice Shop, DVWA, una máquina virtual) o con permiso escrito que diga qué, cuándo y hasta dónde. Hacerlo en lo de otro es delito aunque no se rompa nada: si no está claro, pregunta de quién es. "
        "El orden: alcance, reconocer, encontrar qué servicios hay, buscar fallas, comprobarlas con el menor daño posible, e informar. "
        "En la red propia, nmap -sV muestra qué está abierto; lo que no se usa se cierra. En una web propia, OWASP ZAP o Burp como intermediario, y a mano lo que ninguna herramienta ve: cambiar un id por el de otro, saltearse un paso, repetir un pedido. "
        "En un CTF: lee bien el enunciado, mira el tipo de archivo, cadenas de texto, metadatos y código fuente antes de lo complicado; anota lo probado. "
        "Para aprender: redes, Linux, HTTP y programación primero; después PortSwigger Web Security Academy, que es gratis. "
        "El informe vale más que el hallazgo: pasos para repetirlo, impacto, gravedad y arreglo. No se guardan datos ajenos. "
        "No ayudes con robar cuentas, espiar a alguien, malware, esquivar un antivirus ni tirar abajo un servicio.", True),
    "proteger_pc": Guia("Proteger la PC y las cuentas", r"proteger (?:mi |la )?(?:pc|compu|cuenta|red|wifi)|me hackearon|hackea|contrasenas? (?:segura|filtrada)|gestor de contrasenas|segundo factor|verificacion en dos|\b2fa\b|phishing|estafa|ransomware|virus\b|malware|keylogger|ciberseguridad|privacidad",
        "Lo que más protege, en orden: una contraseña distinta y larga por cuenta en un gestor (Bitwarden, KeePassXC), segundo factor con app o llave y no por SMS, Windows y navegador al día, y copias 3-2-1: tres copias, en dos lugares, una desconectada. "
        "El correo es la cuenta más importante, porque con él se recuperan las demás. haveibeenpwned.com dice si una dirección apareció en una filtración. "
        "Señales de engaño: apuro, premio o amenaza, dirección parecida pero no igual, y que pidan un código. Nadie legítimo pide el código que llega por mensaje. Entra escribiendo la dirección, no por el enlace. "
        "Programas solo de su sitio oficial; los trucos y activadores son la entrada más común de los que roban sesiones. Usar una cuenta sin permisos de administrador para el día a día. Defender alcanza, y no se apaga. "
        "Wi-Fi: WPA2 o WPA3, clave larga, cambiar la del router, actualizarlo y apagar WPS. "
        "Si ya pasó: desconectar de internet; desde otro equipo, cambiar primero la clave del correo y cerrar todas las sesiones; avisar al banco si hubo tarjetas; analizar sin conexión, y ante la duda reinstalar. No pagar un rescate: buscar antes en nomoreransom.org.", True),
    "incidentes": Guia("Investigar un ataque", r"incidente|forense|analizar (?:un )?(?:log|registro|malware|trafico)|registros? del servidor|intrusion|\bsiem\b|wireshark|ioc\b|respuesta a incidentes|blue team|me atacaron",
        "El orden: confirmar, contener, sacar la causa, recuperar y aprender. Anota cada cosa con su hora. "
        "Contener es aislar de la red sin apagar: apagar borra lo que está en memoria. Trabaja sobre copias y guarda la huella SHA-256 del original. "
        "En Windows: Visor de eventos, Seguridad 4624 (entró), 4625 (falló), 4688 (programa nuevo), 7045 (servicio nuevo); Autoruns para lo que arranca solo, Process Explorer y netstat -ano para lo que está hablando afuera. "
        "En Linux: last, /var/log/auth.log, journalctl, crontab, authorized_keys y ss -tupn. En una web: muchos 401 o 404 seguidos, direcciones raras con ../ o comillas, y archivos nuevos en la carpeta pública. "
        "Junta todo en una sola línea de tiempo en UTC, y busca el primer hecho raro, no el más ruidoso. "
        "Un archivo sospechoso no se abre: se busca su huella en VirusTotal (subirlo lo hace público) y se mira en una máquina virtual sin red. "
        "Antes de volver: cambiar todas las claves que pudo ver, tapar por dónde entró y restaurar de una copia anterior. Si había datos de otras personas, suele haber obligación legal de avisar.", True),
    "redes": Guia("Redes y HTTP", r"\btcp\b|\budp\b|\bdns\b|\bhttps?\b(?!:)|\bcors\b|websocket|\bsockets?\b|\bpuertos?\b|\bproxy\b|\bvpn\b|subred|firewall|cabeceras",
        "Diagnóstico de abajo hacia arriba: ¿hay red?, ¿resuelve el nombre? (nslookup), ¿llega al puerto? (Test-NetConnection sitio -Port 443), ¿contesta bien? (curl -v). "
        "«Rechazada» es que no hay nadie escuchando; «tardó demasiado», que algo lo tapa en el camino. "
        "127.0.0.1 es solo esta PC; 0.0.0.0 es escuchar para toda la red. "
        "CORS lo decide el servidor y lo aplica el navegador: se arregla en el servidor diciendo qué sitios pueden, no en la página; desde curl nunca se ve. Un pedido con cabeceras propias manda antes un OPTIONS. "
        "GET no cambia nada; PUT y DELETE se pueden repetir; POST no. "
        "Todo pedido con tiempo máximo; reintentar solo lo pasajero (429, 502, 503, 504), con espera creciente y algo de azar, respetando Retry-After. "
        "WebSocket para ida y vuelta en vivo, con latido y reconexión; si solo avisa el servidor, Server-Sent Events es más simple. "
        "No abras puertos del router para llegar a casa: Tailscale o WireGuard.", True),
}


def _puntos(guia, t):
    """Cuántas cosas distintas de esa guía nombra el pedido."""
    return len({m[0] for m in re.finditer(rf"(?:{guia.de_que})", t)})


def para(pedido, programando=True, cuantas=_A_LA_VEZ):
    """Los nombres de las guías que vienen al caso, la mejor primero. programando: si no, solo las que sirven sin escribir código."""
    t = normal(pedido)
    puntos = [(n, id) for id, g in GUIAS.items() if (programando or g.seguridad) and (n := _puntos(g, t))]
    return [id for n, id in sorted(puntos, key=lambda x: -x[0])][:cuantas]


def buscar(tema):
    """La que mejor contesta a ese tema: por su nombre, por de qué habla, o por las palabras que comparte. «» si ninguna."""
    t = normal(tema).replace(" ", "_")
    if t in GUIAS:
        return t
    directas = para(tema, cuantas=1)
    if directas:
        return directas[0]
    dichas = raices(tema)
    if not dichas:
        return ""
    cerca = sorted(((len(dichas & raices(f"{g.titulo} {g.texto}")), len(dichas & raices(g.titulo)), id) for id, g in GUIAS.items()), key=lambda x: (-x[1], -x[0]))
    return cerca[0][2] if cerca[0][0] >= max(1, len(dichas) * 0.6) else ""


def titulos():
    return "; ".join(g.titulo for g in GUIAS.values())
