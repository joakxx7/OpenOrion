# Cómo está hecho ORION

Para quien quiera cambiarlo. Para usarlo alcanza con [README.md](README.md).

## Qué pasa con cada pedido

1. **Entender** (`cerebro/percepcion.py`, `cerebro/decision.py`). Lo simple («sube el volumen», «¿qué hora es?») se resuelve sin modelo. Si el pedido tiene una condición («si queda poco lugar…»), primero se comprueba, y la conclusión la saca el programa, no el modelo.
2. **Planificar** (`cerebro/planificacion.py`), solo si tiene varios pasos.
3. **Investigar** (`cerebro/investigacion.py`), si no sabe o si algo falló dos veces. El modelo que lee páginas no tiene herramientas, y cada cita se compara con el texto real de la fuente.
4. **Pedir permiso, actuar y comprobar** (`cerebro/ejecutor.py`). Es el único camino por el que ORION actúa: valida los argumentos, consulta el permiso, ejecuta, mira si de verdad pasó y lo registra.
5. **Contar** (`cerebro/verificacion.py`). Compara la respuesta con lo que quedó registrado: no puede dar por hecho algo que no se hizo.
6. **Aprender** (`cerebro/aprendizaje.py`, `cerebro/habilidades.py`). Guarda preferencias, correcciones y procedimientos, con sus fuentes y sus resultados. Nunca código ni permisos.

Un pedido, una misión, una rutina y un estudio son lo mismo por dentro: un `Trabajo` con un plan (`cerebro/trabajos.py`). Por eso todos se pueden pausar, cancelar y retomar después de un reinicio, y ninguno repite una acción que ya hizo.

## Carpetas

| Dónde | Qué tiene |
|---|---|
| raíz | Arranque (`principal.py`, `arranque.py`), servidor de la ventana, memoria, voz, ajustes, componentes y actualizaciones |
| | `lugares.py` y `mudanza.py`: dónde está cada cosa, y cambiarla de disco |
| | `propio.py` y `autocodigo.py`: cambiar su propio código, con copia, prueba y vuelta atrás |
| | `adjuntos.py` y `cambios.py`: lo que le pasan a la charla, y qué le va cambiando a cada archivo |
| | `skills.py` y `conectores.py`: lo que suma el usuario |
| | `entornos.py`: el Python y el Node con los que corre lo que crea |
| | `ias.py`, `aprendido.py` y `modelos.py`: la IA propia y los modelos |
| `cerebro/` | Decidir, planificar, ejecutar, verificar, investigar, aprender, las guías para programar (`oficio.py`) y los modelos (`motores.py`) |
| `herramientas/` | Lo que sabe hacer, un archivo por especialidad |
| `seguridad/` | Permisos, comandos permitidos, modo privado, registro y parada de emergencia |
| `windows/` | Todo lo que habla con Windows, sin bibliotecas de terceros salvo `comtypes` |
| `web/` | Buscadores, lectura de páginas y videos, un navegador propio separado del tuyo, y la prueba de las páginas que programa (`prueba.py`) |
| `laboratorio/` | Banco de pruebas, el Windows y el internet simulados, evaluaciones y evolución |
| `ventana/` | La interfaz: HTML, CSS y JavaScript, sin dependencias |
| `instalador/` | Lo que arma `ORION.exe` y `ORION-Setup.exe` |
| `pruebas/` | Pruebas automáticas |

`arranque.py` crea cada módulo y lo conecta con los demás: es el mejor lugar para empezar a leer.

## Seguridad

- **Los permisos no dependen del modelo** (`seguridad/permisos.py`). Deciden mirando la acción y sus argumentos: permitida, preguntar o bloqueada. Borrar, instalar, cambiar el sistema, comunicarse por ti y ver información sensible preguntan siempre; ninguna regla puede evitarlo.
- **Lo que se lee no da órdenes.** Una página, un archivo o una ventana solo aportan datos. Después de leer algo ajeno, lo que normalmente no pregunta pasa a preguntar.
- **Las páginas no llegan a la red de tu casa.** Todo lo que pide el navegador propio sale por `web/salida.py`, que mira a qué dirección se conecta de verdad y rechaza el módem y los demás aparatos, también cuando la página redirige hacia ellos.
- **Comandos:** en un proyecto, una lista cerrada de programas de desarrollo, sin salir de su carpeta. La consola de Windows muestra el comando y espera el clic.
- **Lo que crea corre encerrado** (`windows/encerrado.py`). Es un AppContainer de Windows, lo mismo que usan las aplicaciones de la Tienda: no ve los archivos del usuario ni la red de la casa, y todo lo que abre se cierra con él. Recibe copias de los archivos que hagan falta, y lo que deja se revisa antes de guardarlo.
- **Una skill son instrucciones, no permisos.** Se guarda su huella: si cambia por fuera, se apaga. Las letras invisibles, los programas ya armados y las rutas raras no entran.
- **De un conector no se cree ni lo que dice de sí mismo.** Si manda o borra se decide también por el nombre de cada herramienta, y si su descripción cambia después de aprobada queda apagada. Las llaves van al Administrador de credenciales de Windows, y el modelo no las ve.
- **Su propio código** se cambia en una copia. `propio.py` tiene la lista de lo que no se toca: permisos, registro, claves, encierro, parada de emergencia y él mismo.
- **El servidor de la ventana** solo atiende en `127.0.0.1` y exige una llave nueva en cada arranque. Ollama tampoco se expone a la red.
- **El laboratorio** corre en un proceso aparte que no puede escribir fuera de su carpeta ni salir a internet.
- ORION corre como usuario normal. Para algo de administrador, Windows pregunta aparte. No apaga UAC, Defender ni el firewall.

## Datos

En la carpeta `.orion` del usuario, o en la que diga la variable `ORION_HOME`:

| Archivo | Qué guarda |
|---|---|
| `orion.db` | Recuerdos, charlas, agenda, trabajos, habilidades y registro (SQLite) |
| `config.json` | Solo los ajustes distintos de los de fábrica |
| `permisos.json` | Niveles y reglas |
| `claves.env` | Claves opcionales. No se copian a ningún otro lado |
| `proyectos\`, `respaldos\` | Copias de tus proyectos y de los archivos que cambió |
| `extensiones\`, `laboratorio\` | Extensiones instaladas y resultados de las evaluaciones |
| `skills\`, `conectores\`, `taller\` | Lo que sumó el usuario y las herramientas que se programó |
| `propio\` | Los cambios de su código que están en uso, y los anteriores |
| `programas\` | El Python y el Node para crear cosas. Se vuelven a bajar |
| `oido\`, `instaladores\` | El programa del oído con sus modelos, y las tres últimas versiones de ORION |

## Sumar algo

**Una extensión, sin tocar el código.** Un archivo JSON con herramientas, parámetros con tipo, permisos y pruebas. Hay dos de ejemplo en `extensiones_de_ejemplo/`. Llegan apagadas, solo pueden hacer lo que declaran y no llevan código propio, a propósito.

**Una herramienta nueva.** Una función con `@herramienta` en el módulo que corresponda de `herramientas/`: de los tipos de sus parámetros sale la validación. Suma su nombre a `TITULOS` (`herramientas/__init__.py`) y a `REVISADAS` (`laboratorio/escenario.py`); si te olvidas, una prueba lo avisa.

**Una skill o un conector.** Desde Habilidades, sin tocar el código. Los conocidos están en `conectores.json`.

**Otro modelo.** Si es de Ollama, alcanza con elegirlo en Ajustes → Modelos de IA. Para otro servicio, una clase con la misma interfaz que las de `cerebro/motores.py`.

**Un caso del banco.** Una función con `@caso` en `laboratorio/casos/`: prepara la situación, pide algo y dice qué tiene que haber pasado.

## Probar

```powershell
python pruebas\correr.py
```

Corre todos los grupos en paralelo. Se puede nombrar solo algunos: `python pruebas\correr.py nucleo cerebro`. Los grupos `ventanas`, `programas` y `ensenanza` usan el mouse y la pantalla: solo corren si nadie tocó la PC en los últimos tres minutos.

Con el modelo de verdad:

```powershell
python pruebas\evaluar.py --rapida
```

Son los 34 casos básicos, entre tres y diez minutos en una RTX 3060. Sin `--rapida` los corre todos. También se puede desde la ventana, en Evolución → Pruebas.

## Armar el instalador

```powershell
python -m pip install -r instalador\requisitos.txt
python instalador\construir.py --salida salida
```

Pide Python 3.14 de 64 bits con las bibliotecas de abajo, e Inno Setup 7. Antes de armar el instalador revisa que al programa no le falte ninguna biblioteca, que no nombre a quien lo armó y que ande sin Python instalado. El número de versión sale de `ajustes.py`, y las novedades, de `NOVEDADES.md`.

Con `--prueba` arma un «ORION de prueba» que se instala aparte y no arranca sin `ORION_HOME`: así no toca el verdadero.

Para ofrecer actualizaciones, sube `ORION-Setup.exe` y `version.json` a cualquier sitio con `https`, y pon la dirección del segundo en Ajustes → Versión y actualizaciones. ORION comprueba la huella del instalador antes de abrirlo.

## Dependencias

| Pieza | Versión | De dónde |
|---|---|---|
| Python | 3.14 | python.org |
| comtypes, truststore, anthropic | 1.5.0, 0.10.5, 2.24.0 | pypi.org |
| PyInstaller, pefile (solo para armarlo) | 6.22.3, 2024.8.26 | pypi.org |
| Inno Setup (solo para armarlo) | 7.1.1 | jrsoftware.org |
| Ollama | 0.40.25 | github.com/ollama; se comprueban la huella y la firma |
| whisper.cpp y sherpa-onnx | los de `componentes.py` | github.com; se comprueba la huella |
| Para crear cosas: uv, Python 3.13 y Node | los de `entornos.py` | github.com/astral-sh y nodejs.org; se comprueba la huella |
| Modelos Qwen, y los de oír y hablar | los de `componentes.py` | ollama.com y huggingface.co |
| Microsoft Edge | el de Windows | para la ventana, la voz natural y leer páginas |

`ORION.exe` ya trae Python y las bibliotecas. El instalador descarga solo Ollama, los modelos y el oído.
