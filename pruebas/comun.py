"""Un ORION de prueba: datos en una carpeta temporal, que se borra al terminar, y un «usuario» que responde los permisos."""

import atexit
import os
import shutil
import sys
import tempfile
import time
import uuid
import weakref
from pathlib import Path

CASA = Path(os.environ.get("ORION_PRUEBA") or tempfile.mkdtemp(prefix="orion-prueba-"))
os.environ["ORION_HOME"] = str(CASA)
os.environ.setdefault("ORION_MOTOR", "no")  # ninguna abre Ollama de verdad sin querer
if os.environ["ORION_MOTOR"] == "no":
    os.environ["OLLAMA_MODELS"] = str(CASA / "ollama")  # ni puede mover o borrar los modelos del usuario
sys.path.insert(0, str(Path(__file__).parent.parent))

from laboratorio.escenario import Ensayo, Escenario, Guion, usa  # noqa: E402, F401
from windows import abrir, apagado, credenciales, elevado, entrada, habla, inicio, ollama, reproductor, sonido, spotify, ventanas  # noqa: E402

_abiertos, _reales, _intentos = weakref.WeakSet(), {}, []


@atexit.register
def _limpiar():
    if "ORION_PRUEBA" in os.environ:
        return
    for _ in range(20):  # puede quedar un hilo a punto de terminar
        for e in list(_abiertos):
            e.memoria.cerrar()
        shutil.rmtree(CASA, ignore_errors=True)
        if not CASA.exists():
            break
        time.sleep(0.1)
    if _intentos:
        sys.stdout.flush()
        print("Estas pruebas iban a tocar la PC de verdad sin avisar:", ", ".join(sorted(set(_intentos))), file=sys.stderr, flush=True)
        os._exit(1)


_ficticias = {}


def apartar(*funciones):
    """(setUpModule, tearDownModule): esas herramientas de mentira existen solo mientras corre ese archivo. Si quedaran puestas, las verían las pruebas de los demás."""
    from herramientas import base
    for f in funciones:
        if f not in _ficticias:
            _ficticias[f] = base.todas.pop(f.__name__)

    def poner():
        base.todas.update({f.__name__: _ficticias[f] for f in funciones})

    def sacar():
        for f in funciones:
            base.todas.pop(f.__name__, None)
    return poner, sacar


def _cuidar(modulo, nombre):
    """La PC es de alguien: ninguna prueba le cambia el volumen, le abre programas o le mueve el mouse si no lo pide con de_verdad()."""
    def no(*_, **__):
        _intentos.append(f"{modulo.__name__}.{nombre}")
        raise RuntimeError(f"esta prueba no puede usar {modulo.__name__}.{nombre} de verdad")
    _reales[modulo, nombre] = getattr(modulo, nombre)
    setattr(modulo, nombre, no)


if "ORION_PRUEBA" not in os.environ:
    for _modulo, _nombres in ((sonido, "poner_volumen silenciar tecla_de_musica"), (apagado, "bloquear suspender programar"), (entrada, "teclas escribir clic apuntar arrastrar rueda"),
                              (abrir, "programa archivo archivo_con con_programa en_su_carpeta pagina en_spotify"), (inicio, "poner"), (ollama, "_poner_variable"), (ventanas, "activar acomodar cerrar"), (elevado, "correr"),
                              (credenciales, "guardar lista valor borrar llave guardar_llave borrar_llave borrar_llaves"), (habla, "sonar decir"), (spotify, "controlar"),
                              (reproductor, "mover ir_a pantalla_completa subtitulos siguiente volver enlaces seguir")):
        for _nombre in _nombres.split():
            _cuidar(_modulo, _nombre)


def de_verdad(*modulos):
    """Para las pruebas que sí usan la PC, que son las de los grupos que esperan a que nadie la esté usando. Tienen que dejar todo como estaba."""
    for (modulo, nombre), real in _reales.items():
        if modulo in modulos:
            setattr(modulo, nombre, real)


class Laboratorio(Escenario):
    def __init__(self, respuesta="si", guion=None, canal=None, carpeta=None):
        """carpeta: la misma que otro es como volver a abrir ORION."""
        super().__init__(carpeta or CASA / uuid.uuid4().hex[:8], respuesta, guion, canal)
        _abiertos.add(self)


def ensayo(caso, respuesta="si", guion=()):
    """Un ORION adentro de un Windows y un internet simulados, mientras dure esa prueba."""
    return caso.enterContext(Ensayo(CASA / uuid.uuid4().hex[:8], respuesta, guion=[*guion]))


class CarpetaDePrueba:
    """Una carpeta propia dentro de Documentos, que se borra al terminar."""

    def __enter__(self):
        from windows import carpetas
        self.ruta = carpetas.personales()["Documentos"] / f"ORION prueba {uuid.uuid4().hex[:6]}"
        self.ruta.mkdir()
        return self.ruta

    def __exit__(self, *_):
        shutil.rmtree(self.ruta, ignore_errors=not self.ruta.exists())
