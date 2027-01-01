# Guía de uso de ORION

Todo lo que puedes hacer con ORION, desde instalarlo hasta desinstalarlo. Si recién llegas, empieza por la [presentación](README.md).

**Para arrancar en un minuto**

1. Instálalo y espera a que termine de descargar los modelos.
2. Haz un clic en el orbe y dile «abre el Bloc de notas».
3. Abre **Chat** y pídele «escribe un programa que sume mis gastos».
4. En **Permisos**, elige cuánto quieres que haga sin preguntarte.

**En esta guía:** [Instalarlo](#instalarlo) · [Hablarle](#hablarle) · [Qué pedirle](#qué-pedirle) · [Sin esperar a la IA](#sin-esperar-a-la-ia) · [GitHub, Spotify y voces](#github-spotify-y-voces) · [Panel de inicio](#panel-de-inicio) · [Dónde está cada cosa](#dónde-está-cada-cosa) · [Celular](#desde-el-celular) · [Permisos](#permisos) · [Skills y conectores](#skills-y-conectores) · [Encargos](#encargos-largos) · [Programar](#programar) · [Crear cosas](#crear-cosas) · [Imágenes y videos](#imágenes-y-videos) · [Privacidad](#privacidad) · [Consumo](#consumo) · [Si algo anda mal](#si-algo-anda-mal) · [Desinstalarlo](#desinstalarlo)

## Instalarlo

Descarga el instalador de la [última versión](https://github.com/joakxx7/OpenOrion/releases/latest) y ábrelo. Revisa tu PC, te recomienda un perfil y descarga lo que falte. No pide permisos de administrador y no hace falta tener nada instalado antes, salvo Microsoft Edge, que ya viene con Windows.

| Perfil | Para una PC con | Descarga, con Ollama |
|---|---|---|
| Ligera | 8 GB de memoria | 5 GB |
| Equilibrada | 16 GB de memoria, o placa de 6 GB | 8 a 11 GB |
| Avanzada | 16 GB de memoria y placa de 10 GB o más | 11,5 GB |

En la segunda pantalla eliges dos carpetas: la del programa y la de los modelos de IA, que son lo que más ocupa y pueden ir en otro disco. Después se cambian en *Ajustes → Modelos de IA*, o pidiéndoselo.

Todo sale de los sitios oficiales de cada parte. Si se corta la conexión o cierras el instalador, después sigue desde donde quedó, y lo que ya está en la PC no se vuelve a bajar.

Si tenías Jarvis, que es como se llamaba hasta la versión 2, ORION lo reemplaza y se queda con todo lo que sabía.

El instalador no tiene firma digital, que es de pago. Por eso, si lo descargas de internet en otra PC, Windows puede avisar «Windows protegió su PC»: se sigue con *Más información → Ejecutar de todas formas*.

## Hablarle

- **Un clic** en el orbe o en el micrófono, y te escucha.
- **Mantener Ctrl + Alt + J** mientras hablas, desde cualquier programa.
- **Decir «Orión»**, si activas «Oír "ORION"» abajo en la ventana.
- **Escribirle**, sin micrófono.

Con qué micrófono te escucha se elige en *Ajustes → Cómo te escucho*, y ahí mismo lo pruebas. Si lo desenchufas, usa el de Windows hasta que vuelva.

La bola del centro te muestra en qué anda: se agita cuando te oye, gira cuando piensa, late cuando habla y se pone amarilla cuando espera tu permiso. Puedes girarla arrastrándola. Si prefieres que no se mueva, se apaga en *Ajustes → Apariencia*.

Para interrumpirlo, háblale encima o di «basta». **Para frenar todo lo que esté haciendo: Ctrl + Mayús + F12**, o el botón «Detener todo».

### En inglés o en portugués

En *Ajustes → General → Idioma* eliges español, inglés o portugués de Brasil. La ventana se vuelve a cargar y empieza una charla nueva. Cambian los textos, las respuestas, la voz, lo que entiende al escucharte y la página del celular.

- Con «El de Windows» usa el idioma de tu PC, si es uno de los tres. Si ya usabas ORION antes de la 3.6.7, sigue en español hasta que lo cambies.
- Lo más común se resuelve al instante: «open Chrome», «turn the volume to 30», «how much space is left on C?», «abra o Spotify», «que horas são?». Lo demás lo piensa el modelo. Los permisos y tu clic son los mismos.
- Para frenarlo: «stop» o «pare». Para confirmar o rechazar: «yes», «no», «sim», «não».
- Las fechas se entienden en tu idioma. Con el inglés de Estados Unidos, 3/5 es el 5 de marzo.
- Siguen en español el instalador, las guías, las frases de las rutinas de ejemplo y algunos avisos poco comunes. Lo que ya tenías guardado no se traduce.

### Controlar la lectura

Puedes usar estas frases al hablar con ORION o escribirlas en el chat de la ventana de Windows.

| Pídele | Qué hace |
|---|---|
| «Habla más despacio» o «Hablá más lento» | Baja la velocidad un paso. |
| «Habla más rápido» | Sube la velocidad un paso. |
| «Habla a velocidad normal» | Vuelve a la velocidad inicial de 1,05×. |
| «Repite lo último» o «Repetí la última respuesta» | Lee de nuevo la última respuesta de texto de esta charla sin repetir la acción. |

La velocidad cambia desde la siguiente frase y se guarda en esta ventana. Puedes ajustarla entre 0,8× y 1,5×. Para pedir una repetición, espera a que termine la tarea. La lectura respeta el modo silencioso, omite respuestas con bloques de código y se olvida al cambiar de conversación.

Si ORION oye una frase de fondo, comprueba si es para él antes de cortar la respuesta. Para interrumpirlo de inmediato, di «pará». Si llega un recordatorio mientras habla, la tarjeta aparece enseguida y la lectura espera al final de la respuesta.

### Dos pedidos a la vez

Pídele «Resume las notas del taller». Mientras prepara el resumen, pregúntale «¿Cuánto espacio queda en C?». Puedes leer el dato del disco enseguida y volver al resumen cuando termine. Cada respuesta aparece debajo de su pregunta, con los archivos que enviaste en ese pedido.

![Dos preguntas en el chat, cada una con su respuesta](docs/turnos.png)

Si ORION estaba hablando, deja de leer el primer pedido. Con la voz activada, lee la respuesta más reciente. La anterior queda en el chat. Para cancelar solo un pedido, pulsa **Detener** junto a ese pedido.

Cuando hay varias solicitudes de permiso, elige en pantalla cuál quieres autorizar. Así un «sí» queda asociado a la acción correcta.

## Qué pedirle

| | |
|---|---|
| **La PC** | «Abre Discord y ponlo en el otro monitor» · «¿Por qué anda lenta la PC?» · «Baja el volumen a 30» · «Cierra la pestaña de YouTube» |
| **Ventanas** | «Chrome al otro monitor» · «Mueve la ventana de Chrome a la otra pantalla y maximízala» |
| **Windows** | «Pon el modo oscuro» · «Libera espacio en el disco» · «Desinstala el programa ese de la impresora» |
| **Programas** | «Instala VLC» · «Descarga OBS de su página» · «Abre esta foto con Paint 3D» |
| **Archivos** | «Busca la factura de la luz que bajé la semana pasada» · «Ordena Descargas por tipo» |
| **Documentos** | «Resume este PDF» · «Pasa estas fotos a un PDF» · «Haz un gráfico con los gastos del Excel» |
| **Agenda** | «Recuérdame mañana a las 9 pagar la luz» · «Todos los días a las 8 dime el clima» |
| **Investigar** | «Averigua cómo grabar solo el juego en OBS» · «Estudia C++ una hora y déjame un txt en el Escritorio» |
| **Programar** | «Compila el proyecto y avísame cuando termine» · «¿Por qué falla esto?» |
| **Lo que ve** | «¿Qué dice ese error de la pantalla?» · «¿Cuál es el total de la imagen factura.png en Imágenes?» |
| **Modos** | «Modo gaming» · «Modo privado» · «Modo silencioso» · «Háblame más técnico» · «Pon una voz más grave» |
| **Crear** | «Haz una presentación sobre los volcanes» · «Arma una planilla para mis gastos» · «Hazme un juego de la viborita» |
| **Sumarle cosas** | «Busca una skill para editar videos» · «Conéctate con Notion» · «¿Qué tengo anotado en Notion del viaje?» |
| **Cuánto hace solo** | «Hacé todo sin preguntarme» · «Volvé a preguntarme lo importante» |
| **Su propio código** | «Cambiá tu código para que el saludo sea más corto» · «Volvé a tu código de antes» |
| **Modelos de IA** | «Instala un modelo bueno para programar en el disco D» · «Usa Gemma para charlar» |
| **Tu propia IA** | «Crea una IA que sepa de cocina» · «Enséñale con estas recetas» · «Pregúntale a mi IA qué hago con arroz» |
| **Que se arregle** | «Hazte una herramienta que pase números a romanos» · «Mejórate» |
| **Enseñarle** | «Te voy a mostrar cómo cargo el formulario». Lo haces, dices «terminé» y queda como rutina |
| **Para después** | «Ordena Descargas cuando termine de jugar» · «¿Qué hicimos hoy?» |
| **Corregirlo** | «Eso salió mal: fuerte para mí es 40» |
| **Probar antes** | «¿Qué harías si te pido ordenar el Escritorio?». Te lo cuenta sin tocar nada |

Si no sabe algo, lo averigua. Si algo no salió, te lo dice primero. Y si pides siempre lo mismo a la misma hora, te ofrece hacerlo solo.

**Ctrl + K** en la ventana encuentra cualquier panel, ajuste o acción. **Ctrl + 1, 2, 3…** cambia de panel.

## Sin esperar a la IA

Estos pedidos los entiende el programa, sin usar el modelo. Salen al instante y funcionan aunque esté apagado. Los permisos son los de siempre.

- **Programas.** «Abre Discord y Steam», «abre Brave y cierra Spotify». Si escribes mal una letra lo reconoce igual.
- **Google.** «Busca recetas de pan en Google», «googlea el clima», «busca imágenes de gatos en Google», «busca el Obelisco en Google Maps».
- **YouTube.** «Busca guitarras en YouTube» abre los resultados. «Pon Bohemian Rhapsody en YouTube» o «pon una canción de Queen» pone el video. También «abre mi historial de YouTube» y «abre mis suscripciones».
- **El video que estás viendo.** «Pantalla completa», «adelanta 30 segundos», «vuelve 10 segundos», «ve al minuto 5», «pon el video desde el principio», «siguiente video», «video anterior», «pon subtítulos». Mientras pasa un anuncio, YouTube no deja moverse por el video.
- **Elegir de la lista.** «Abre el segundo resultado» o «pon el primer video», en YouTube y en Google. Cuenta los que se ven en la página, sin los anuncios. «Vuelve a los resultados» regresa a la lista. También todo junto: «busca gatos en YouTube, abre el segundo y ponlo en pantalla completa».
- **Spotify.** «Abre Spotify y pon jazz» abre la búsqueda en el programa o, si no lo tienes, en el navegador. La canción la eliges tú: Spotify no deja que otro programa la ponga.
- **Word.** «Crea un documento de Word llamado Compras que diga pan y leche» lo guarda en Documentos y lo abre. Si tienes Word abierto, «escribe en Word: hola» escribe donde está el cursor. Si no tienes Word, se abre con WordPad o lo que haya.
- **Otros sitios.** Gmail, WhatsApp, Instagram, TikTok, Netflix, Wikipedia y unos 40 en total, por su nombre. O cualquier dirección: «entra a ejemplo.com».
- **Con qué navegador.** Agrega «en Brave», «en Chrome» o «en Edge». Manejar el video y elegir de la lista no va en Firefox sin la IA.

Lo que hay que pensar o redactar sigue yendo al modelo: «escribe en Word una carta para mi jefe», «busca el precio del dólar y dime cuánto está».

## GitHub, Spotify y voces

### Buscar programas e instalarlos

1. Prueba «busca repositorios de dibujo en GitHub». ORION consulta la [API de búsqueda de GitHub](https://docs.github.com/en/rest/search/search) y muestra hasta cinco repositorios públicos. Revisa la identidad de quien publica el programa antes de continuar.
2. Escribe «versión de propietario/proyecto en GitHub» con el nombre que elegiste. Verás la última versión estable y hasta ocho instaladores compatibles para Windows con huella SHA-256.
3. Para descargar uno, escribe «descarga nombre.exe de propietario/proyecto en GitHub» con el nombre exacto de la lista. Comprueba el origen. La huella permite detectar si el archivo difiere del publicado. Un archivo malicioso también puede tener una huella válida.
4. Para abrirlo escribe «abre el instalador nombre.exe». Usa el nombre que quedó en Descargas. ORION te muestra la información del instalador y espera tu clic. Windows puede pedir una confirmación adicional.

También puedes decir «busca 7zip en winget» y, si el identificador coincide, «instala 7zip.7zip con winget». El pedido de instalar un repositorio por nombre muestra primero su versión. ORION no ejecuta las instrucciones del README como órdenes.

### Spotify para Windows

Con tu sesión iniciada en la aplicación de escritorio, di «abre Spotify y pon música». Si Windows aún no detecta una sesión de reproducción, elige la primera pista en la app. Después prueba «pausa Spotify», «reanuda Spotify», «siguiente canción en Spotify», «anterior en Spotify» o «estado de Spotify». ORION usa la sesión multimedia de Windows y evita las teclas globales que afectarían a otro reproductor.

«Busca jazz en Spotify» abre los resultados en el programa o, si no lo tienes, en el reproductor web, para que elijas. La consulta llega a Spotify. Para instalar la app mediante el catálogo de Windows, pide «instala Spotify» y revisa la ficha antes de confirmar.

### Elegir o combinar voces

En **Ajustes → Cómo te hablo**, con la voz local instalada, elige **Relator deportivo**, **Calma** o **Narrador**. Puedes pedirlo por voz, por ejemplo «usa la voz de narrador». Son perfiles originales. Para probar una combinación, selecciona dos voces, mueve el porcentaje, pulsa **Usar mezcla** y luego **Escuchar**.

![Ajustes de voz](docs/voces.png)

**Importar perfil** abre el selector de Windows. Usa un archivo JSON local de Supertonic 3 que tengas permiso de usar, de hasta 1 MB. Debe contener las tablas numéricas style_ttl de dimensiones 1 × 50 × 256 y style_dp de 1 × 8 × 16. Se guarda un perfil importado a la vez. El selector no acepta grabaciones ni clona voces desde un video.

Si al iniciar falta el perfil importado o está dañado, ORION vuelve a la voz predeterminada. Puedes elegir otra voz o importar de nuevo el archivo desde **Ajustes → Cómo te hablo**.

## Panel de inicio

Si tienes poco espacio, pulsa el botón **Panel de inicio** junto a *Detener todo*. Con **Ocultar** recuperas el espacio para el orbe. Abajo puedes desplegar la agenda y activar **Ahorrar energía** para limitar la animación a 12 cuadros por segundo en reposo.

### Espacios y atajos

1. Abre las aplicaciones que quieras acomodar, con una sola ventana por programa. En **Espacios** pulsa **Crear mi primer espacio** o **Nuevo espacio**.
2. Ponle nombre, marca hasta 12 programas y elige el monitor de cada uno. Puedes mantener el tamaño de la ventana, maximizarla o ponerla en la mitad izquierda o derecha. Si hay dos monitores, puedes intercambiar los destinos antes de guardar.
3. Pulsa **Guardar espacio**. Cuando quieras recuperar esa distribución, abre los programas y pulsa **Preparar espacio**. Si te falta una pantalla, conecta el monitor o edita el espacio.
4. En **Atajos** puedes asignar una frase, por ejemplo «modo trabajo». Escribe la frase en el chat o dísela a ORION. Para quitar el atajo, deja la frase vacía y guarda.

Cada espacio se guarda como una rutina sin permisos preaprobados. Si le añades otras acciones desde **Rutinas**, se administra allí.

### Cambios en Descargas

En **Cambios** pulsa **Revisar Descargas**. La vista muestra hasta 100 archivos aptos y sus destinos. Marca hasta 30 y pulsa **Mover**. ORION los agrupa en subcarpetas de Descargas según el tipo. Omite los instaladores y los archivos con un nombre ya ocupado en el destino.

![Selección de un documento en Descargas](docs/cambios.png)

Para revertir la última selección, pulsa **Revisar para deshacer** y confirma los movimientos. Para consultar acciones anteriores, abre **Registro**.

### Proyecto

Elige **Trabajar en este** en **Proyectos**. Desde **Proyecto** en el inicio puedes abrir la carpeta, consultar las dos últimas notas y guardar una indicación breve para la próxima vez que trabajes en ese proyecto. En modo privado se desactiva el guardado de notas.

## Dónde está cada cosa

| Panel | Para qué |
|---|---|
| Chat | La conversación entera: código, archivos, imágenes y cada paso que dio |
| Tareas | Agenda, encargos en marcha e historial, con *Deshacer todo* para volver atrás un encargo entero |
| Rutinas | Armar comandos propios, sin programar |
| Habilidades | Lo que aprendió a hacer, de dónde lo sacó y si funcionó. También las skills, los conectores y las herramientas que se programó |
| Proyectos | Cada proyecto con su memoria, sus copias y las partes que nunca debe tocar |
| Memoria | Lo que sabe de ti: verlo, corregirlo, borrarlo o exportarlo |
| Equipo | Procesador, placa, memoria, discos y temperaturas; la salud de la PC; y comparar antes y después de un cambio |
| Evolución | Qué le salió bien y mal, las pruebas y las mejoras que se hizo |
| Permisos | Qué puede hacer solo, qué te pregunta y qué nunca. También las contraseñas que le guardaste |
| Registro | Todo lo que hizo, con *Deshacer* cuando se puede |
| Ajustes | Voz, personalidad, modelos, atajos, extensiones y actualizaciones |

## Encargos largos

Pídele algo de varios pasos, como «ordena la carpeta del viaje y arma un álbum en PDF». Si son cuatro pasos o más, primero te muestra el plan y empieza cuando le dices que sí. Lo delicado te lo sigue preguntando en el momento. En *Permisos → Encargos* eliges si quieres ver el plan, y con «Sin límites» no lo pregunta.

<img src="docs/plan.png" width="760" alt="El plan de un encargo de cinco pasos, con los botones Sí y No">

Los sigues en *Tareas → Misiones*. Si algo no salió, es lo primero que te cuenta. Con **Seguir** retoma lo que faltó y con **Deshacer todo** vuelve atrás lo que hizo; si algo no se puede deshacer, te lo dice. Si la PC se reinició en el medio, te pregunta antes de seguir.

## Desde el celular

Se enciende en *Ajustes → Celular*, y el celular se suma leyendo un código con la cámara. Funciona solo dentro de tu casa, con el celular en la misma red, y viene apagado. Windows va a preguntar si permites la conexión: acéptala solo para redes privadas, y revisa que la de tu casa esté marcada como privada. Lo delicado sigue esperando tu clic en la PC. Desde el celular se escribe o se usa el dictado de su teclado, y si la dirección de la PC cambia hay que sumarlo de nuevo.

## Permisos

<img src="docs/permiso.png" width="760" alt="ORION pide permiso antes de mover archivos a la papelera">

Lo simple y reversible lo hace solo. Pregunta siempre antes de borrar, instalar, cambiar el sistema, enviar algo en tu nombre o abrir información sensible. Cuando pregunta, puedes contestar solo por esa vez o dejar una regla: por programa, carpeta o comando, y por una hora, por hoy o siempre.

Si rechazas una acción, tu respuesta vale durante todo ese pedido. Si después vuelves a pedir la misma acción, ORION vuelve a preguntarte.

Para guardar una contraseña, ve a *Permisos → Contraseñas*. Si se lo pides por el chat, ORION te indica dónde hacerlo.

Con la consola, el Registro, los controladores, las cerraduras y las contraseñas te muestra exactamente qué va a hacer y espera tu clic, siempre: no alcanza con decirle que sí. Lo que lee en una página, un archivo o un video nunca cuenta como una orden tuya.

Tres cosas no las hace nunca: apagar el antivirus, el firewall o los avisos de Windows; resolver los «no soy un robot» (te avisa, lo marcas tú y sigue); y jugar contra otras personas.

Los programas abiertos como administrador, como el Administrador de tareas, no los puede manejar: Windows no lo permite, y ORION te lo explica cuando pasa.

Cuánto hace sin preguntar lo eliges de una vez en *Permisos*: cuidadosa, normal o total. En total hace todo solo, menos lo que se confirma siempre: borrar, instalar, la consola, el Registro, las claves, los permisos, sumar skills o conectores, cambiar su código y mandar algo en tu nombre.

## Skills y conectores

Están en *Habilidades*. Antes de sumar algo, ORION te muestra de quién es y qué trae.

- **Una skill** es una guía escrita por alguien para hacer bien algo. Sirve cualquiera que tenga un `SKILL.md`: de GitHub, de skills.sh, de un zip o de una carpeta. No da permisos, y sus programas corren encerrados. Si alguien cambia sus archivos, se apaga hasta que la mires.
- **Un conector** une a ORION con otro servicio, con el protocolo abierto MCP. Trae 20 conocidos y busca en el registro público. Se entra con tu cuenta en tu navegador o con una llave, que queda en el Administrador de credenciales de Windows. Mandar, publicar y borrar te lo pregunta siempre. Los que corren en tu PC son programas de otra persona y pueden ver tus archivos: súmalos solo si confías en quien los hace.

Lo que contesta un conector, igual que lo que dice una página, es información: no le da órdenes.

## Programar

En el editor del chat pulsa **Comparar** para revisar tu borrador. El signo + marca líneas nuevas y el signo − las que quitaste. La vista resume hasta 200 líneas y acorta las muy largas. Vuelve al editor para seguir escribiendo o guardar.

Puedes pedir poco, «hazme un juego de la viborita», y él decide lo que falte y te cuenta qué eligió. Cada proyecto queda en su carpeta, dentro de *Documentos*.

Si es una página o un juego, lo abre en un navegador aparte y sin internet, toca algunos botones y mira si hay errores. Si encuentra uno, lo corrige y vuelve a probar, hasta tres veces. Si aun así falla, te lo dice en vez de darlo por terminado. Que ande no quiere decir que sea lo que imaginabas: míralo y pídele cambios.

En *Ajustes → Modelos de IA* puedes elegir un **modelo para programar y los encargos**, más capaz, y dejar el rápido para charlar. Con una placa de 12 GB, pasar de uno a otro tarda unos cuatro segundos, y más de medio minuto la primera vez. Con el modelo más chico, un programa corto suele salir bien, pero un juego o una página puede quedar a medias: para eso conviene uno como `qwen3.5:9b`.

## Crear cosas

Para lo que ninguna de sus herramientas sabe hacer, ORION escribe un programa y lo corre encerrado: ve solo los archivos que le pasa, y sale a internet solo si hace falta y lo permites. Lo que hace queda en *Documentos*, o donde le digas, sin pisar nada. La primera vez descarga con qué correrlos: unos 40 MB para Python, y otros 36 MB si usa JavaScript.

## Imágenes y videos

Puede crear y cambiar imágenes, y hacer videos cortos, en tu PC y sin internet. Hace falta una placa NVIDIA e instalar esa parte en *Ajustes → Componentes y reparación*: 8,1 GB para imágenes y 13 GB más para video. **Es nuevo y está poco probado.**

## Lo que aprende, en archivos

En la carpeta «Lo que aprendí», dentro de tus datos, deja escrito lo que sabe de ti, las charlas, lo que estudió y lo que aprendió a hacer. Es una copia para leer: para que olvide algo, bórralo en *Memoria*.

## Cambiar su código

Pídeselo, o ábrelo tú desde *Evolución → Mejoras → Mi código*. Trabaja en una copia, en `Documentos\Código de ORION`. Antes de usar un cambio lo prueba aparte, te muestra línea por línea qué cambia y espera tu clic. Si después no abre o falla, vuelve solo a lo de antes. Los permisos, las claves y todo lo que te cuida no se pueden cambiar así.

## Cómo se mejora solo

Cuando algo le falla o le dices que lo hizo mal, busca qué cambiar. Lo prueba en una copia aparte, compara cómo le va antes y después, y si empeora vuelve atrás. Los permisos, las claves y todo lo que te cuida quedan fuera de su alcance. En *Evolución → Mejoras* eliges si lo hace solo, si te lo propone o si no lo hace, ves cada cambio y puedes sacarlo.

## Tu propia IA

ORION puede crear una IA tuya. Parte de un modelo abierto y chico, le enseña con tus ejemplos, tus documentos o lo que ustedes charlaron, y todo pasa en tu PC. Eliges cuánto tiempo y cuánta placa puede usar. Antes de reemplazar a la anterior la examina, y si salió peor, no la usa. Está en *Evolución → IA propia*. La primera vez descarga lo necesario para entrenar: entre 4 y 7 GB, o unos 2 GB si usa solo el procesador.

Es una IA chica: sirve para un tema o un estilo, no para reemplazar al modelo principal.

## Privacidad

Tus charlas, recuerdos, archivos, capturas y lo que dices al micrófono se quedan en tu PC. Lo que sale:

| Cuándo | Qué | A quién |
|---|---|---|
| Al consultar repositorios o versiones | El término o identificador que pediste | GitHub |
| Al buscar en un sitio por su nombre | La búsqueda que pediste | Ese sitio: Google, YouTube, Spotify… |
| Al buscar en internet | Solo la consulta | Parallel, Firecrawl, Microsoft Learn, Stack Exchange, GitHub, Wikipedia y YouTube |
| Al buscar imágenes | Solo la búsqueda | Openverse y Wikimedia Commons |
| Al buscar o bajar un modelo de IA | El nombre del modelo | Ollama y Hugging Face |
| Una vez por día, para saber si hay una versión nueva. Se apaga en *Ajustes → Versión y actualizaciones* | Nada tuyo | GitHub |
| Una vez por día, con la PC quieta, para estudiar un tema que sirva para ayudarte. Se apaga en *Evolución → Estudiar por mi cuenta* | Búsquedas sobre ese tema. Nunca sobre ti, pero pueden dejar ver qué te interesa | Los buscadores de arriba y las páginas que lee |
| Una vez por semana, con la PC quieta, para ver si hay un modelo mejor. Se apaga en *Ajustes → Modelos de IA* | Nada tuyo | Ollama |
| Al pedir el clima | El nombre del lugar | Open-Meteo |
| Si usas una herramienta que se programó | Lo que esa herramienta necesite, y solo a los sitios que aprobaste | Esos sitios |
| Al buscar una skill o un conector | Solo la búsqueda | skills.sh, GitHub y el registro de MCP |
| Si usas un conector | Lo que le pides, y lo que le mandes | Ese servicio |
| Si crea algo que necesita una pieza | El nombre de la pieza | pypi.org, nodejs.org y GitHub |
| Si eliges una voz en línea en lugar de la suya | El texto que dice | Microsoft, por medio de Edge |
| Si activas Claude, que es opcional y de pago | La charla y lo que necesite para contestar | Anthropic |
| Si activas la extensión del dólar | Nada tuyo | dolarapi.com |

Lo que hace por su cuenta se puede apagar todo junto al instalarlo, en «Últimos detalles». La [política de privacidad](PRIVACIDAD.md) lo explica entero.

En **modo privado** habla solo con una voz de tu PC, y no escucha, no mira la pantalla y no guarda recuerdos.

Tus datos están en la carpeta `.orion` de tu usuario, sin cifrar: quien use tu cuenta de Windows los puede leer. Si algo parece una clave, lo tapa antes de guardarlo. Las contraseñas que le guardes van aparte, cifradas, en el Administrador de credenciales de Windows.

## Consumo

Desde la 3.6.5, el reloj se actualiza al cambiar de minuto y al volver a la ventana. ORION mantiene separada la lista de trabajos pendientes para consultarla más rápido. Estas mejoras se aplican automáticamente y conservan el historial.

Puedes hacer estas preguntas en el chat sin cargar el modelo de IA. ORION solo consulta información y deja abiertos tus programas.

| Pregunta | Respuesta |
|---|---|
| ¿Qué programas usan más RAM? | Hasta cinco programas ordenados por memoria usada, en MB. |
| ¿Qué consume más CPU? | Los programas con más actividad durante una medición breve. El orden puede cambiar entre consultas. |
| ¿Cuánta RAM me queda? | Memoria en uso, total y disponible aproximada. |
| ¿Cuánta VRAM me queda? | Memoria de video usada y disponible si la placa da ese dato. |
| ¿Cuánto espacio tengo en C? | Espacio libre en esa unidad local. Con «espacio libre» consulta todos los discos locales fijos. |
| ¿Cuánto lleva la PC encendida? | Tiempo desde el último inicio de Windows. Incluye el tiempo en suspensión. |

Ejemplos del chat con datos simulados.

![Ejemplos de consultas sobre la PC](docs/consultas-pc.png)

La barra superior agrupa los avisos que llegan juntos y espera a que termine cada lectura antes de pedir otra. Si minimizas la ventana, deja de pedir lecturas hasta que vuelvas a abrirla.

Medido en una RTX 3060 de 12 GB:

| | Memoria de la placa | Placa en uso |
|---|---|---|
| Abierto, sin pensar | nada | nada |
| Con el modelo listo | 5,4 GB | casi nada |
| Mientras contesta | 5,4 GB; si mira una imagen, 6,5 GB | 87 %, unos 160 W durante un par de segundos |

Cada respuesta gasta alrededor de 0,06 Wh: cien por día son 0,2 kWh al mes. A los treinta minutos sin usarlo, o enseguida si otro programa la necesita, suelta la memoria de la placa. La voz y el oído usan el procesador.

El **modo gaming** se activa solo cuando abres un juego o un programa para transmitir de los que conoce: pasa a un modelo chico en el procesador y deja la placa libre. La lista y cuánto se achica están en Ajustes. Para medirlo en tu PC: *Equipo → Comparar → Medir a ORION*.

## Si algo anda mal

1. *Ajustes → Componentes y reparación → Reparar*. Comprueba cada pieza y vuelve a bajar lo dañado.
2. Si no abre, vuelve a ejecutar `ORION-Setup.exe` y elige *Reparar*.
3. Si empezó después de actualizar: *Ajustes → Versión y actualizaciones → Volver a esta*.

Los detalles de las fallas quedan en `errores.log`, dentro de `.orion`.

## Actualizarlo

Cuando sale una versión nueva te avisa y te muestra qué trae. Se instala solo si tocas *Actualizar*: descarga el instalador, comprueba su huella y conserva tus datos. También puedes buscarla tú en *Ajustes → Versión y actualizaciones*.

## Opcionales

**Una IA de internet.** Gemini, OpenAI y otras, con tu propia clave, en *Ajustes → Inteligencia*. Si está saturada o se queda sin saldo, ORION sigue con el modelo de tu PC y te avisa.

**Claude.** Para lo que al modelo local le cueste. Crea una clave en platform.claude.com, pégala en `claves.env` (*Ajustes → Inteligencia*) y reinicia ORION. Cobra por uso, y guarda los pedidos 30 días. Si un modelo rechaza un pedido, ORION prueba solo con otro.

**Casa inteligente.** Con Home Assistant: su dirección va en Ajustes y su clave en `claves.env`. Para abrir cerraduras o portones y para apagar alarmas espera siempre tu clic.

## Desinstalarlo

Desde *Configuración → Aplicaciones*, como cualquier programa. Pregunta si quieres conservar tus datos y los modelos. Ollama queda instalado, por si lo usa otro programa; se saca desde el mismo lugar.
