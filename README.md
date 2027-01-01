<div align="center">

<img src="docs/logo.png" width="96" alt="Logo de ORION">

# OpenOrion

**Tu propio asistente de IA para Windows. Le hablas, y hace las cosas en tu PC.**

Abre programas, ordena archivos, programa, investiga y recuerda lo que le enseñas.<br>Gratis, de código abierto y con la IA corriendo en tu computadora, no en la nube.

[**Descargar**](https://github.com/joakxx7/OpenOrion/releases/latest) · [Guía de uso](GUIA.md) · [Cómo está hecho](ARQUITECTURA.md) · [Novedades](NOVEDADES.md) · [English](#in-english)

`Windows 10 y 11` · `Español · English · Português` · `Licencia MIT` · `Creado por Joakxx7 · Jx7`

<img src="docs/inicio.png" width="860" alt="Inicio de ORION con el espacio Trabajo en dos monitores">

</div>

## Qué es

**ORION** es el asistente que instalas. **OpenOrion** es su proyecto de código abierto: todo lo que lo hace funcionar está acá, para leerlo, cambiarlo o mejorarlo.

Un chat de IA te explica cómo se hace algo. ORION lo hace: le dices «abre Discord y ponlo en el otro monitor», lo hace, mira si salió bien y te cuenta qué pasó. Si algo falló, te lo dice.

- **Corre en tu PC.** Usa modelos de IA locales, así que no necesita cuenta, no tiene cuotas y sigue andando sin internet. Si tu computadora se queda corta, puedes sumarle una IA de internet con tu propia clave.
- **Se maneja con la voz.** Dices «ORION» y tu pedido, y te contesta hablando. También puedes escribirle, o usarlo desde el celular en tu misma red.
- **Aprende contigo.** Recuerda lo que le cuentas y le puedes mostrar una tarea para que la repita. Todo lo que sabe de ti lo ves, lo corriges o lo borras.
- **Tú decides.** Antes de borrar, instalar o mandar algo en tu nombre te muestra qué va a hacer y espera tu clic.

## Qué puede hacer

**Nuevo en la 3.6.9** · [Maneja el video de YouTube y elige resultados sin esperar a la IA](GUIA.md#sin-esperar-a-la-ia)

| Pídele | Qué hace |
|---|---|
| «Abre Brave y busca recetas en YouTube» | Abre la búsqueda en ese navegador |
| «Googlea cuánto mide la Torre Eiffel» | Abre los resultados de Google |
| «Pon una canción de Queen» | Pone un video de YouTube |
| «Crea un documento de Word que diga Hola» | Lo guarda en Documentos y lo abre, también si no tienes Word |

**Desde la 3.6.7** · [ORION en inglés y en portugués](GUIA.md#en-inglés-o-en-portugués)

Elige el idioma en Ajustes → General. Cambian la ventana, las respuestas, la voz y lo que entiende al escucharte. Prueba «what time is it?», «open Spotify» o «abaixe o volume».

![ORION en inglés](docs/idiomas.png)

**Desde la 3.6.6** · [Controlar la lectura](GUIA.md#controlar-la-lectura)

Prueba «habla más despacio», «habla más rápido», «habla a velocidad normal» o «repite lo último». ORION puede volver a leer una respuesta sin volver a ejecutar la tarea. También reconoce mejor su propio eco al decir números y siglas.

**Desde la 3.6.5** · [Menos trabajo en reposo](GUIA.md#consumo)

ORION evita actualizar controles que siguen iguales y consulta la cola de tareas sin recorrer el historial de encargos terminados. También abre más rápido la lista de charlas largas.

**Desde la 3.6.4** · [Dos pedidos a la vez](GUIA.md#dos-pedidos-a-la-vez)

Si haces otra pregunta mientras ORION trabaja, cada respuesta queda junto a su pedido en el chat. La voz da prioridad al último y lee mejor las fechas, los decimales y las siglas.

**Desde la 3.6.3** · [Consultas rápidas sobre tu PC](GUIA.md#consumo)

Prueba «¿Qué programas usan más RAM?» o «¿Cuánto espacio me queda en C?». ORION lee el dato en Windows sin cargar la IA. También revisa menos registros para avisarte a tiempo y reconocer tus hábitos.

<details><summary>Ver cuatro consultas con datos de ejemplo</summary>

![Consultas rápidas de memoria, disco y tiempo desde el inicio](docs/consultas-pc.png)

</details>

**En la 3.6.2** el historial se abre más rápido, ORION agrupa las consultas de [consumo](GUIA.md#consumo) y puede recuperar la voz predeterminada si falta un perfil importado.

**Desde la 3.6.1** · [GitHub, Spotify y voces locales](GUIA.md#github-spotify-y-voces)

| Pídele | Qué ocurre |
|---|---|
| «Busca repositorios de dibujo en GitHub» | Muestra proyectos públicos. Puedes consultar una versión estable, elegir un instalador con huella y decidir si lo abres. |
| «Abre Spotify y pon música» | Intenta reanudar la sesión de Spotify para Windows. Para un título concreto puedes abrir la búsqueda y elegir el resultado. |
| «Usa la voz de relator deportivo» | Cambia a un perfil local. En Ajustes también puedes combinar dos voces y elegir la proporción. |

<details><summary>Ver el mezclador de voces</summary>

![Perfiles y mezcla en Ajustes](docs/voces.png)

</details>

En el [panel de inicio](GUIA.md#panel-de-inicio) puedes guardar un espacio para trabajar o estudiar. Por ejemplo, deja el editor en un monitor y reparte el otro entre el navegador y el chat. Con las aplicaciones abiertas, una frase vuelve a colocarlas. También puedes revisar qué archivos mover en Descargas y dejar una nota para retomar tu proyecto.

| | Por ejemplo |
|---|---|
| **Manejar la PC** | «Quiero Chrome en la segunda pantalla, maximizado» · «¿Por qué anda lenta la PC?» |
| **Archivos y documentos** | «Busca la factura de la luz» · «Resume este PDF» · «Haz un gráfico con los gastos del Excel» |
| **Programar** | «Hazme un juego de la viborita»: lo escribe, lo abre para probarlo y corrige lo que falle |
| **Encargos largos** | «Ordena la carpeta del viaje y arma un álbum en PDF»: te muestra el plan, lo hace y se puede deshacer entero |
| **Investigar** | «Averigua cómo grabar solo el juego en OBS» |
| **Recordar y avisar** | «Recuérdame mañana a las 9 pagar la luz» · «Avísame cuando termine de exportar» |
| **Aprender** | «Te voy a mostrar cómo cargo el formulario»: lo mira y después lo repite |
| **Crear imágenes y videos** | En tu PC y sin internet. Se instala aparte, y es nuevo y está poco probado |

La lista completa está en la [guía de uso](GUIA.md).

## Cómo se ve

**Sabes en qué anda con solo mirarlo.** La bola cambia cuando te escucha, piensa, habla o termina. Sigue el mouse y la puedes girar.

<p align="center"><img src="docs/bola.webp" width="360" alt="La bola de ORION en movimiento: en reposo, escuchando, pensando, hablando y terminando"></p>

**Programa y prueba lo que hizo.** Ves cada paso, también los que fallaron, y el archivo se abre y se edita al costado.

<img src="docs/chat.png" width="820" alt="El chat: ORION escribió un juego, encontró un error al probarlo y lo corrigió. El código está abierto al costado">

**Primero el plan.** Antes de un encargo largo te muestra qué va a hacer.

<img src="docs/plan.png" width="820" alt="El plan de un encargo de cinco pasos, esperando un Sí o un No">

**Y si algo no salió, te lo dice.** Puedes seguirlo, o deshacer todo lo que hizo.

<img src="docs/encargos.png" width="820" alt="Un encargo que quedó a medias, con el motivo y los botones Seguir y Deshacer todo">

**Ves y controlas lo que sabe de ti, y cuánto hace solo.**

<p>
<img src="docs/memoria.png" width="400" alt="La memoria: lo que sabe, para confirmarlo, corregirlo u olvidarlo">
<img src="docs/permisos.png" width="400" alt="Los permisos: cuánto hace solo y qué pregunta siempre">
</p>

*Las capturas son de la ventana de ORION, con datos y pedidos inventados para mostrarla.*

## Instalarlo

1. Descarga `ORION-Setup` de la [última versión](https://github.com/joakxx7/OpenOrion/releases/latest).
2. Ábrelo. Revisa tu PC, te recomienda un perfil y descarga lo que falte.
3. Dile hola.

Después te avisa cuando hay una versión nueva, y la instalas con un clic.

Como el instalador todavía no tiene firma digital, Windows puede avisar «Windows protegió su PC». Se sigue con *Más información → Ejecutar de todas formas*. En cada versión está su huella `sha256`, para comprobar que el archivo es el mismo. Cómo se arma y quién lo aprueba está en la [política de firma](FIRMA.md).

| Perfil | Para una PC con | Descarga |
|---|---|---|
| Ligera | 8 GB de memoria | 5 GB |
| Equilibrada | 16 GB de memoria, o placa de 6 GB | 8 a 11 GB |
| Avanzada | 16 GB de memoria y placa de 10 GB o más | 11,5 GB |

## Privacidad y seguridad

- **Tus charlas, recuerdos y archivos se quedan en tu PC.** Sale lo necesario cuando le pides algo de internet. Por su cuenta mira si hay versiones y modelos nuevos, y estudia un tema por día: se apaga al instalarlo o después. La [política de privacidad](PRIVACIDAD.md) dice qué, cuándo y a quién.
- **Siempre pregunta** antes de borrar, instalar, usar la consola o mandar algo en tu nombre.
- **Lo que lee no le da órdenes.** Una página o un archivo es información, nada más.
- **Nunca** apaga el antivirus ni el firewall, y no resuelve los «no soy un robot».
- **«Detener todo»** frena lo que esté haciendo: el botón, o `Ctrl + Mayús + F12`.

## Antes de usarlo

Lo hace una sola persona, con ayuda de IA para programar, y se probó en una sola PC: Windows 10, Ryzen 7 5700X y RTX 3060 de 12 GB. En otras puede fallar algo. Como maneja tu computadora de verdad, lee lo que te pregunta antes de decirle que sí, y ten copias de lo importante.

## En qué se inspira

ORION toma ideas de dos proyectos abiertos. **No copia su código**, no es una versión de ninguno ni está afiliado a ellos, pero sin ellos sería distinto:

- [**OpenJarvis**](https://github.com/open-jarvis/OpenJarvis), un marco para agentes personales que corren en tu equipo.
- [**OpenUltron**](https://github.com/codeWithNitish01/OpenUltron), un asistente de voz para Windows.

De ahí vienen ideas como registrar cada paso de un trabajo, elegir el modelo según el pedido, declarar los permisos, probar cada mejora antes de usarla y mostrar el estado con un orbe. Lo demás que usa, con su autor y su licencia, está en [CREDITOS.md](CREDITOS.md).

## Participar

- **¿Te sirve?** Déjale una estrella al repositorio: ayuda a que más gente lo encuentre.
- **¿Algo falla?** Abre un [issue](https://github.com/joakxx7/OpenOrion/issues) y cuenta qué versión usas, qué le pediste y qué pasó. No pegues claves ni datos tuyos.
- **¿Es de seguridad?** Mira [SECURITY.md](SECURITY.md) antes de contarlo en público.
- **¿Quieres cambiar algo?** Empieza por [ARQUITECTURA.md](ARQUITECTURA.md): explica cómo está hecho, cómo correr las pruebas y cómo armar el instalador.

## In English

OpenOrion is the open source project behind **ORION**, a free voice assistant that gets things done on your own Windows PC. It runs local AI models through Ollama and llama.cpp, so there is no account and your chats stay on your machine. It opens and arranges programs, finds and organizes files, writes code, researches the web and remembers what you teach it, and it always asks before deleting, installing or sending anything. Since version 3.6.7 it speaks **English and Brazilian Portuguese** as well as Spanish: open *Ajustes → General → Idioma* and choose *English*. The installer and the documentation are still in Spanish, and a few rare messages may show up in Spanish too. It has only been tested on one PC, so expect rough edges.

## Code signing policy

Releases are not signed yet. What will be signed, how it is built and who approves it: [code signing policy](FIRMA.md). Privacy policy: [PRIVACIDAD.md](PRIVACIDAD.md#english).

## Autor y licencia

Creado por [**@Joakxx7**](https://github.com/joakxx7), de **Jx7**, un grupo de desarrolladores.

Licencia [MIT](LICENSE): puedes usarlo, cambiarlo y compartirlo, conservando el nombre del autor. Los modelos y programas de terceros conservan la suya.
