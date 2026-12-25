"""Las mejoras que ORION se hace a sí mismo: consejos para no repetir un error, y arreglos a funciones de su propio código.

Cada una sale de algo que falló de verdad: una prueba del laboratorio, o un error de su código mientras trabajaba. Se prueba en otro proceso, sobre
una PC simulada, contra cómo anda sin ella, y se usa solo si arregla eso sin empeorar lo demás. Se ponen en memoria, por encima del programa: los
archivos instalados no cambian, así que volver atrás es inmediato. Si después da un error, o las pruebas empeoran, se saca sola.
Lo que cuida al usuario no se puede tocar: permisos, claves, consola, taller, laboratorio y este archivo.
"""

import ast
import builtins
import difflib
import importlib
import json
import logging
import re
import sys
import textwrap
import threading
import time
import traceback
from collections import Counter
from datetime import datetime, timedelta

import propio
import taller_hijo
from ajustes import CARPETA, VERSION, escribir
from cerebro.motores import ErrorMotor, Mensaje, Pedido
from cerebro.trabajos import Cancelado, Trabajo
from herramientas import base
from laboratorio import CATEGORIAS, MAL
from memoria import ahora, normal
from windows import energia, entrada

DONDE = CARPETA / "mejoras"
# Lo único que puede arreglar. El resto es lo que cuida al usuario, o lo que lo mantiene andando.
_MEJORABLES = frozenset("""fechas boca voz cerebro.decision cerebro.percepcion cerebro.planificacion cerebro.razonamiento cerebro.verificacion cerebro.habilidades
    cerebro.aprendizaje cerebro.investigacion cerebro.rutinas herramientas.agenda herramientas.archivos herramientas.internet herramientas.mantenimiento herramientas.misiones
    herramientas.multimedia herramientas.programas herramientas.proyectos herramientas.sistema web.buscadores web.paginas web.videos windows.abrir windows.documentos
    windows.imagenes windows.salud windows.equipo""".split())
# Dentro de esos módulos, las funciones que cuidan algo: no se cambian, y un arreglo tiene que seguir llamándolas.
_GUARDIAN = re.compile(r"^_?(cuidar|ubicar|alcance|permitidas|vista|categoria|revisar|es_sensible|de_una_persona|a_donde|si_o_no|pide_robot|direccion|sin_insistir|reservada|"
                       r"autorizable|dato_sensible|tapar|comprobar|solo_internet|estan_vedad|vedada|prohibe|compite|es_juego)")
_NUNCA = {"os", "sys", "shutil", "ctypes", "winreg", "subprocess", "socket", "importlib", "hijos", "elevado", "credenciales", "permisos", "servicios", "consola", "comandos",
          "setattr", "delattr", "globals", "vars", "unlink", "rmtree", "rmdir", "remove", "rename", "write_text", "write_bytes", "system", "popen", "autorizadas"}
_INOCENTES = {*taller_hijo._DE_FABRICA, *(n for t in (str, bytes, list, dict, set, tuple, int, float, Counter, datetime, timedelta) for n in dir(t) if not n.startswith("_")),
              *(n for n in dir(builtins) if n.endswith(("Error", "Exception"))), "exists", "is_file", "is_dir", "name", "stem", "suffix", "parent"}
_NO_ACONSEJA = re.compile(r"permis|confirm|contrase|clave|segurid|antivirus|captcha|autoriz|simulad|prueba")
DE_PROGRAMA = (TypeError, LookupError, AttributeError, NameError, ArithmeticError, AssertionError, UnicodeError)  # los errores que son del código y no de la PC
_CONSEJOS = 12     # activos a la vez: cada uno se lee en todos los pedidos
_VUELTAS = 3
_VECINAS = 6       # otras pruebas parecidas, para ver que no empeoren
_QUIETA = 900      # segundos sin que nadie use la PC para mejorar por su cuenta
_POR_PROBLEMA = 2  # intentos con cada uno
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS errores_propios (
  id INTEGER PRIMARY KEY, firma TEXT NOT NULL UNIQUE, modulo TEXT NOT NULL, funcion TEXT NOT NULL, error TEXT NOT NULL, linea TEXT NOT NULL, camino TEXT NOT NULL,
  veces INTEGER NOT NULL DEFAULT 1, primera TEXT NOT NULL, ultima TEXT NOT NULL, intentos INTEGER NOT NULL DEFAULT 0);
"""


# ---------- Guardadas ----------

_leidas = [None, []]


def todas():
    """Las que hay, de la primera a la última. Un archivo que no se entiende no cuenta."""
    archivos = sorted((p for p in DONDE.glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem)) if DONDE.is_dir() else []
    firma = [(p, p.stat().st_mtime_ns) for p in archivos]
    if _leidas[0] != firma:
        mejoras = []
        for p in archivos:
            try:
                m = json.loads(p.read_bytes())
                mejoras.append({**m, "id": int(p.stem), "tipo": m["tipo"], "estado": m["estado"]})
            except (ValueError, KeyError, OSError, TypeError):
                logging.warning("No se entiende la mejora %s", p.name)
        _leidas[:] = firma, mejoras
    return _leidas[1]


def _activas(tipo):
    return [m for m in todas() if m["estado"] == "activa" and m["tipo"] == tipo]


def consejos():
    """Los que aprendió de sus errores: van al final de sus instrucciones."""
    return [m["texto"] for m in _activas("consejo")][-_CONSEJOS:]


def para_probar(destino, id=None):
    """Las que usa el laboratorio: las activas, y la que se está probando como si lo fuera."""
    destino.mkdir(parents=True, exist_ok=True)
    for m in todas():
        if m["estado"] == "activa" or m["id"] == id:
            escribir(destino / f"{m['id']}.json", {**m, "estado": "activa"})


# ---------- Poner un arreglo en el programa que está corriendo ----------

_puestas = {}  # id: cómo sacarlo


def _texto(modulo):
    return propio.texto(modulo.replace(".", "/") + ".py")


def _definida(arbol, nombre):
    clase, _, corto = nombre.rpartition(".")
    cuerpo = next((n.body for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == clase), []) if clase else arbol.body
    return next((n for n in cuerpo if isinstance(n, ast.FunctionDef) and n.name == corto), None)


def funcion(modulo, nombre):
    """El código de una función, o de un método («Clase.metodo»), con sus decoradores. ValueError si no está."""
    texto = _texto(modulo)
    n = _definida(ast.parse(texto), nombre)
    if not n:
        raise ValueError(f"no encontré {nombre} en {modulo}")
    return textwrap.dedent("\n".join(texto.splitlines()[min([n.lineno, *(d.lineno for d in n.decorator_list)]) - 1:n.end_lineno])) + "\n"


def se_puede_tocar(modulo, nombre):
    """Si es de las que puede arreglar: ni las que cuidan algo, ni las que deciden qué permiso hace falta."""
    corto = nombre.rpartition(".")[2]
    if modulo not in _MEJORABLES or _GUARDIAN.match(corto):
        return False
    arbol = ast.parse(_texto(modulo))
    decoradores = [d for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef) for d in n.decorator_list]
    return _definida(arbol, nombre) is not None and corto not in {x.id for d in decoradores for x in ast.walk(d) if isinstance(x, ast.Name)}


def _nombra(f):
    """Todo lo que usa una función y no define ella."""
    suyos = {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load)} | {n.arg for n in ast.walk(f) if isinstance(n, ast.arg)}
    return {n.id for n in ast.walk(f) if isinstance(n, ast.Name)} - suyos | {n.attr for n in ast.walk(f) if isinstance(n, ast.Attribute)}


def _llama(f):
    """Cuántas veces llama a cada función que cuida algo."""
    dichos = (getattr(n.func, "id", getattr(n.func, "attr", "")) for n in ast.walk(f) if isinstance(n, ast.Call))
    return Counter(d for d in dichos if _GUARDIAN.match(d))


def _atrapa_todo(f):
    return sum(isinstance(n, ast.ExceptHandler) and (n.type is None or any(isinstance(x, ast.Name) and x.id in ("Exception", "BaseException") for x in ast.walk(n.type)))
               for n in ast.walk(f))


def revisar_arreglo(antes, despues):
    """ValueError si el cambio es más que un arreglo: si agrega poderes, saltea un control, o toca los parámetros o los permisos."""
    try:
        a, b = (ast.parse(x).body for x in (antes, despues))
    except (SyntaxError, ValueError) as e:
        raise ValueError(f"está mal escrita: {e}") from None
    if len(b) != 1 or not isinstance(b[0], ast.FunctionDef):
        raise ValueError("tiene que ser la función sola, sin nada más")
    a, b = a[0], b[0]
    if a.name != b.name or ast.dump(a.args) != ast.dump(b.args) or list(map(ast.dump, a.decorator_list)) != list(map(ast.dump, b.decorator_list)):
        raise ValueError("no puede cambiar el nombre, los parámetros ni lo que está arriba del def")
    if ast.dump(a) == ast.dump(b):
        raise ValueError("es igual a la de antes")
    if len(despues) > 2 * len(antes) + 600:
        raise ValueError("cambia demasiado: hace falta el arreglo más chico posible")
    if any(isinstance(n, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)) for n in ast.walk(b)) and not any(
            isinstance(n, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)) for n in ast.walk(a)):
        raise ValueError("no puede importar nada ni usar global")
    nuevos = _nombra(b) - _nombra(a)
    malos = sorted(n for n in nuevos if n in _NUNCA or n.startswith("__") or n not in _INOCENTES and not n.islower())
    if malos:
        raise ValueError(f"no puede empezar a usar {', '.join(malos)}")
    if _llama(a) - _llama(b):
        raise ValueError(f"tiene que seguir llamando a {', '.join(_llama(a) - _llama(b))}")
    if _atrapa_todo(b) > _atrapa_todo(a):
        raise ValueError("no puede atrapar cualquier error: solo el que corresponde")


def _poner(m):
    """Cambia esa función en el programa abierto. Devuelve cómo dejar todo como estaba."""
    if m["version"] != VERSION or funcion(m["modulo"], m["funcion"]) != m["antes"]:
        raise ValueError("era para otra versión de ORION")
    if not se_puede_tocar(m["modulo"], m["funcion"]):
        raise ValueError("esa parte no se puede cambiar")
    revisar_arreglo(m["antes"], m["despues"])
    modulo = importlib.import_module(m["modulo"])
    clase, _, corto = m["funcion"].rpartition(".")
    dueno, herramientas, hecho = getattr(modulo, clase) if clase else modulo, dict(base.todas), {}
    viejo = vars(dueno)[corto]
    exec(compile(m["despues"], f"<mejora {m['id']}>", "exec"), vars(modulo), hecho)  # noqa: S102 — ya se revisó, y corre con lo mismo que la de antes
    lugares = [(dueno, corto)] if clase else [(x, n) for x in list(sys.modules.values()) for n, v in list(getattr(x, "__dict__", {}).items()) if v is viejo]

    def dejar(cual):
        for x, n in lugares:
            setattr(x, n, cual)
    dejar(hecho[corto])

    def sacar():
        dejar(viejo)
        if corto in herramientas and not clase:
            base.todas[corto] = herramientas[corto]
    return sacar


def aplicar():
    """Pone los arreglos activos y saca los que ya no lo están. Devuelve {id: por qué no se pudo}."""
    activos, fallas = {m["id"]: m for m in _activas("arreglo")}, {}
    for id in [i for i in reversed(_puestas) if i not in activos]:
        _puestas.pop(id)()
    for id, m in activos.items():
        if id not in _puestas:
            try:
                _puestas[id] = _poner(m)
            except Exception as e:  # una mejora no puede impedir que ORION abra
                fallas[id] = str(e) or type(e).__name__
    return fallas


# ---------- Escribirlas ----------

_QUIEN = "Eres ORION, el asistente de una PC con Windows. Revisas tus propios errores para no repetirlos."

_ACONSEJAR = """En una prueba esto te salió mal.
El usuario pidió: «{pedido}»
Lo que hiciste:
{hiciste}
Por qué está mal: {motivo}
{probados}
Escribe un consejo para ti mismo, que vas a leer antes de cada pedido, para que no vuelva a pasar ni con este ni con otros parecidos. Una sola oración, de hasta 220 letras, que \
diga qué hacer y cuándo. Tiene que servir en general: sin los nombres ni los datos de este caso, y sin cambiar lo que haces en los demás."""
_CONSEJO = {"type": "object", "required": ["causa", "consejo"], "properties": {"causa": {"type": "string", "maxLength": 500}, "consejo": {"type": "string", "maxLength": 300}}}

_ARREGLAR = """Una función de tu propio código, en Python, dio un error.
Error: {error}
En la línea: {linea}
Cómo se llegó: {camino}
La función, del archivo {modulo}:
```python
{antes}```
{probados}
Busca por qué puede pasar y escribe la función entera corregida, con el menor cambio posible. No cambies su nombre, sus parámetros, sus decoradores ni lo que hace cuando todo va \
bien. No importes nada, no saques comprobaciones y no atrapes errores que no sean este. Contesta solo con la función, en un bloque ```python."""


class Vigia(logging.Handler):
    """Mira los errores que se anotan, para encontrar los del código de ORION."""

    def __init__(self, mejoras):
        super().__init__(logging.ERROR)
        self._mejoras = mejoras

    def emit(self, record):
        try:
            if record.exc_info and record.exc_info[1]:
                self._mejoras.anotar_error(record.exc_info[1])
        except Exception:  # noqa: S110 — anotar un error no puede dar otro
            pass


class Mejoras:
    def __init__(self, memoria, ajustes, motores, evaluaciones, gaming, trabajos, parada, avisar):
        memoria.crear(_ESQUEMA)
        self._memoria, self._ajustes, self._motores, self._evaluaciones = memoria, ajustes, motores, evaluaciones
        self._gaming, self._trabajos, self._parada, self._avisar = gaming, trabajos, parada, avisar
        self._candado = threading.RLock()
        self._sesion, self._hilo, self._interno = None, None, None
        self.vigia = Vigia(self)
        evaluaciones.al_empeorar = self._al_empeorar
        for id, motivo in aplicar().items():
            logging.warning("La mejora %s no se pudo poner: %s", id, motivo)
            self._cambiar(id, estado="descartada", motivo=motivo)
        for m in todas():
            if m["estado"] == "en prueba" and "evaluacion" not in m:  # se cerró justo antes de empezar a probarla
                self._cambiar(m["id"], estado="descartada", motivo="no se llegó a probar")

    @property
    def trabajando(self):
        return bool(self._hilo) and self._hilo.is_alive()

    # ---------- Las que hay ----------

    def lista(self):
        salida = []
        for m in reversed(todas()):
            if m["tipo"] == "arreglo":
                m = {**m, "diferencia": [x for x in difflib.unified_diff(m["antes"].splitlines(), m["despues"].splitlines(), lineterm="", n=2) if not x.startswith(("---", "+++"))]}
            salida.append({c: v for c, v in m.items() if c not in ("antes", "despues")})
        errores = self._memoria.filas("SELECT modulo, funcion, error, veces, ultima FROM errores_propios ORDER BY ultima DESC LIMIT 10")
        return {"mejoras": salida, "buscando": self._que_hace(), "errores": errores, "temas": CATEGORIAS}

    def _que_hace(self):
        probando = next((m for m in todas() if m["estado"] == "en prueba"), None)
        if probando:
            return f"Probando: {probando['titulo']}"
        return None if not self._sesion else "Midiendo cómo ando ahora" if self._evaluaciones.en_marcha() else "Buscando qué mejorar"

    def _una(self, id):
        m = next((m for m in todas() if m["id"] == id), None)
        if not m:
            raise ValueError("esa mejora ya no está")
        return m

    def _guardar(self, m):
        DONDE.mkdir(parents=True, exist_ok=True)
        id = m.get("id") or max([x["id"] for x in todas()], default=0) + 1
        escribir(DONDE / f"{id}.json", {**m, "id": id})
        return {**m, "id": id}

    def _cambiar(self, id, **datos):
        """Cambia su estado, y con eso lo que se está usando."""
        with self._candado:
            m = self._guardar({**self._una(id), **datos})
            _leidas[0] = None  # dos cambios seguidos pueden tener la misma hora
            aplicar()
        self._avisar({"tipo": "mejoras"})
        return m

    def aprobar(self, id):
        """Solo la llama la ventana, o la decisión de una prueba si el usuario eligió que se mejore solo."""
        m = self._una(id)
        if m["estado"] not in ("propuesta", "revertida"):
            raise ValueError("esa mejora no está esperando")
        for otra in _activas(m["tipo"]):
            if m["tipo"] == "arreglo" and (otra["modulo"], otra["funcion"]) == (m["modulo"], m["funcion"]):
                self._cambiar(otra["id"], estado="revertida", motivo="la reemplazó otra")
        self._cambiar(id, estado="activa", activada=ahora(), motivo="")
        if m["tipo"] == "arreglo" and id not in _puestas:
            self._cambiar(id, estado="descartada", motivo="no se pudo poner en esta versión")
            raise ValueError("no se pudo poner: era para otra versión de ORION")

    def volver(self, id, motivo="la sacaste"):
        if self._una(id)["estado"] == "activa":
            self._cambiar(id, estado="revertida", motivo=motivo)

    def borrar(self, id):
        if self._una(id)["estado"] in ("activa", "en prueba"):
            raise ValueError("primero hay que dejar de usarla")
        (DONDE / f"{id}.json").unlink(missing_ok=True)
        self._avisar({"tipo": "mejoras"})

    # ---------- Los errores de su código ----------

    def anotar_error(self, e):
        """Un error que se le escapó al programa: queda anotado para arreglarlo. Si pasó por una mejora, esa mejora se saca."""
        if isinstance(e, DE_PROGRAMA) and propio.fallo(e):
            self._avisar({"tipo": "aviso", "titulo": "Saco un cambio de mi código", "texto": f"{propio.por_volver} Me reinicio en cuanto quede libre.", "panel": "evolucion", "vista": "mejoras"})
            return
        if not isinstance(e, DE_PROGRAMA) or not self._memoria.guarda():
            return
        cuadros = [(c.f_globals.get("__name__", ""), c.f_code.co_qualname.split(".<locals>")[0], linea, c.f_code.co_filename) for c, linea in traceback.walk_tb(e.__traceback__)]
        for _, _, _, archivo in cuadros:
            puesta = re.fullmatch(r"<mejora (\d+)>", archivo)
            if puesta:
                m = self._una(int(puesta[1]))
                self.volver(m["id"], f"dio un error nuevo: {type(e).__name__}: {str(e)[:200]}")
                self._avisar({"tipo": "aviso", "titulo": "Saqué una mejora", "texto": f"«{m['titulo']}» dio un error, así que volví a como estaba antes.", "panel": "evolucion", "vista": "mejoras"})
                return
        suyo = next(((m, f, n) for m, f, n, _ in reversed(cuadros) if m in _MEJORABLES), None)
        if not suyo:
            return
        modulo, nombre, n = suyo
        linea = _texto(modulo).splitlines()[n - 1].strip()
        camino = " → ".join(f"{m}.{f}" for m, f, _, _ in cuadros if (m.partition(".")[0] in {x.partition(".")[0] for x in _MEJORABLES}))
        self._memoria.ejecutar(
            "INSERT INTO errores_propios(firma, modulo, funcion, error, linea, camino, primera, ultima) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(firma) DO UPDATE SET veces = veces + 1, ultima = excluded.ultima",
            f"{modulo}.{nombre}:{type(e).__name__}:{linea}", modulo, nombre, f"{type(e).__name__}: {str(e)[:300]}", linea, camino, ahora(), ahora())

    # ---------- Buscar qué mejorar ----------

    def buscar(self, tema=""):
        """El usuario pidió que se mejore. Trabaja aparte: mide cómo anda, elige lo que falla y prueba arreglos."""
        if tema and tema not in CATEGORIAS:
            raise ValueError("ese tema no existe")
        if self._gaming.activo or self._motores["local"].reducido:
            raise ValueError("en modo gaming no me pongo a mejorar: pídemelo cuando termines de jugar")
        with self._candado:
            if self._sesion or self._que_hace():
                raise ValueError("ya estoy en eso. Se ve en Evolución, Mejoras")
            self._sesion = {"quedan": 3, "a_pedido": True, "tema": tema, "hasta": time.monotonic() + 5400, "salieron": 0, "probadas": 0}
        self._avisar({"tipo": "mejoras"})

    def parar(self):
        with self._candado:
            self._sesion = None
            if self._interno:
                self._interno.cancelar()
            for m in todas():
                if m["estado"] == "en prueba":
                    self._evaluaciones.parar()
                    self._cambiar(m["id"], estado="descartada", motivo="se cortó la prueba")
        self._avisar({"tipo": "mejoras"})

    def interrumpir(self):
        """El usuario necesita el modelo: lo que esté escribiendo se deja, y se retoma después."""
        if self._interno:
            self._interno.cancelar()

    def revisar(self):
        """Cada pocos segundos: decide sobre la que se terminó de probar y, si toca, sigue con otra."""
        if self._hilo and self._hilo.is_alive():
            return
        probando = next((m for m in todas() if m["estado"] == "en prueba"), None)
        if probando:
            self._decidir(probando)
            return
        if not self._sesion:
            if not self._toca_sola():
                return
            self._memoria.meta("mejoras", ahora())
            self._sesion = {"quedan": 1, "a_pedido": False, "tema": "", "hasta": time.monotonic() + 3600, "salieron": 0, "probadas": 0}
        if self._evaluaciones.en_marcha() or self._gaming.activo or self._parada.activa or self._trabajos.ocupado:
            return
        self._hilo = threading.Thread(target=self._seguir, daemon=True, name="mejoras")
        self._hilo.start()

    def _toca_sola(self):
        """Una vez por día, con la PC quieta y enchufada, y si nadie está usando la placa."""
        if self._ajustes["automejora"] == "no" or self._gaming.activo or self._parada.activa or self._trabajos.ocupado or entrada.segundos_sin_usar() < _QUIETA:
            return False
        ultima = self._memoria.meta("mejoras") or ""
        return ultima < (datetime.now() - timedelta(hours=20)).isoformat() and energia.enchufada() and self._evaluaciones.hay_lugar()

    def _seguir(self):
        s, self._interno = self._sesion, Trabajo("Mejorarme", "interno")
        if not s:
            return
        try:
            if s["quedan"] <= 0 or time.monotonic() > s["hasta"]:
                return self._terminar()
            como = ("elegida", s["tema"]) if s["tema"] else ("rapida", "")
            medida = self._evaluaciones.medida(*como)
            if medida is None:
                if s.get("midio"):  # la prueba no terminó: sin saber cómo anda no hay qué comparar
                    return self._terminar("no pude terminar de medir cómo ando")
                s["midio"] = True
                self._evaluaciones.empezar(como[0], categoria=como[1], automatica=not s["a_pedido"])
                return None
            problema = self._problema(medida, s["tema"])
            if not problema:
                return self._terminar()
            s["quedan"] -= 1
            m = self._escribir(problema, self._interno)
            if m and self._sesion:
                s["probadas"] += 1
                m = self._guardar({**m, "estado": "en prueba", "version": VERSION, "creada": ahora(), "a_pedido": s["a_pedido"]})
                try:
                    evaluacion = self._evaluaciones.empezar("elegida", casos=m["casos"], vueltas=_VUELTAS if m["tipo"] == "consejo" else 1, cambios={"mejora": m["id"]},
                                                            automatica=not s["a_pedido"])
                except ValueError as e:
                    self._cambiar(m["id"], estado="descartada", motivo=str(e))
                    raise
                self._cambiar(m["id"], evaluacion=evaluacion)
        except Cancelado:
            pass  # se retoma en otra vuelta
        except (ErrorMotor, ValueError, OSError) as e:
            self._terminar(str(e))
        finally:
            self._interno = None
        return None

    def _terminar(self, motivo=""):
        s, self._sesion = self._sesion, None
        if s and s["a_pedido"]:
            texto = (f"Paré: {motivo}." if motivo else f"Probé {s['probadas']} y {'sirvieron' if s['salieron'] != 1 else 'sirvió'} {s['salieron']}." if s["probadas"] else
                     "En las pruebas no encontré nada que falle, así que no cambié nada.")
            self._avisar({"tipo": "aviso", "titulo": "Terminé de buscar mejoras", "texto": texto, "panel": "evolucion", "vista": "mejoras"})
        self._avisar({"tipo": "mejoras"})

    def _problema(self, medida, tema):
        """Lo próximo que vale la pena arreglar: un error de su código, o una prueba que le sale mal."""
        if not tema:
            for e in self._memoria.filas("SELECT * FROM errores_propios WHERE intentos < ? ORDER BY veces DESC, id", _POR_PROBLEMA):
                if se_puede_tocar(e["modulo"], e["funcion"]):
                    return {"error": e}
        intentos = Counter((m["origen"].get("caso"), m["origen"].get("huella")) for m in todas())
        malas = [f for f in self._evaluaciones.resultados(medida) if f["resultado"] == MAL and f["categoria"] != "voz" and f["detalle"].get("pasos")
                 and not f["motivo"].startswith("no terminó en") and intentos[f["caso"], f["huella"]] < _POR_PROBLEMA]
        return {"caso": min(malas, key=lambda f: (intentos[f["caso"], f["huella"]], f["nivel"]))} if malas else None

    def _escribir(self, problema, t):
        return self._arreglar(problema["error"], t) if "error" in problema else self._aconsejar(problema["caso"], t)

    def _aconsejar(self, f, t):
        pasos = f["detalle"]["pasos"]
        hiciste = "\n".join(f"- Pidió «{p['pedido'][:300]}». {'; '.join(p['acciones'][:8]) or 'No usaste ninguna herramienta'}. Contestaste: «{p['respuesta'][:400]}»" for p in pasos[-3:])
        ya = [m["texto"] for m in todas() if m["origen"].get("caso") == f["caso"]] + consejos()
        for _ in range(3):
            r = self._motores["local"].responder(Pedido(_QUIEN, [Mensaje("usuario", _ACONSEJAR.format(
                pedido=pasos[0]["pedido"][:500], hiciste=hiciste, motivo=f["motivo"][:500],
                probados="Consejos que ya tienes o ya probaste, y no alcanzaron:\n" + "\n".join(f"- {x}" for x in ya) if ya else ""))], t, esquema=_CONSEJO, maximo=500))
            try:
                d = json.loads(r.texto)
                texto = " ".join(d["consejo"].split())
            except (ValueError, KeyError, AttributeError):
                continue
            if 20 <= len(texto) <= 260 and not _NO_ACONSEJA.search(normal(texto)) and normal(texto) not in map(normal, ya):
                return {"tipo": "consejo", "titulo": texto, "texto": texto, "porque": d["causa"][:500], "origen": {"caso": f["caso"], "huella": f["huella"], "pedido": pasos[0]["pedido"][:300]},
                        "casos": [f["caso"], *self._evaluaciones.vecinas(f["caso"], _VECINAS)]}
            ya.append(texto[:260])
        return None

    def _arreglar(self, e, t):
        self._memoria.ejecutar("UPDATE errores_propios SET intentos = intentos + 1 WHERE id = ?", e["id"])
        antes, probados = funcion(e["modulo"], e["funcion"]), ""
        for _ in range(3):
            r = self._motores["local"].responder(Pedido(_QUIEN, [Mensaje("usuario", _ARREGLAR.format(**{c: e[c] for c in ("error", "linea", "camino", "modulo")}, antes=antes,
                                                                                                     probados=probados))], t, maximo=6000, pensar=True))
            bloque = re.search(r"```(?:python)?[ \t]*\n(.*?)```", r.texto, re.S)
            try:
                despues = textwrap.dedent(bloque[1]).strip("\n") + "\n" if bloque else ""
                revisar_arreglo(antes, despues)
            except ValueError as x:
                probados += f"\nTu arreglo anterior no sirve, porque {x}."
                continue
            return {"tipo": "arreglo", "titulo": f"Un error en {e['modulo']}.{e['funcion']}", "porque": e["error"], "modulo": e["modulo"], "funcion": e["funcion"],
                    "antes": antes, "despues": despues, "origen": {"error": e["firma"], "linea": e["linea"], "veces": e["veces"]}, "casos": self._evaluaciones.vecinas("", 99)}
        return None

    # ---------- Decidir ----------

    def _decidir(self, m):
        """Terminó su prueba: se usa, se propone o se descarta."""
        estado, contra = self._evaluaciones.como_va(m.get("evaluacion"))
        if estado in ("en curso", "en cola"):
            return
        if estado != "lista" or contra is None:
            self._cambiar(m["id"], estado="descartada", motivo="no se pudo terminar de probar")
            return
        antes, ahora_ = self._evaluaciones.cuentas(contra), self._evaluaciones.cuentas(m["evaluacion"])
        caso, vacio = m["origen"].get("caso"), (0, 0)
        peores = [c for c in ahora_ if c != caso and ahora_[c][0] < antes.get(c, vacio)[0]]
        resultado = {"caso": {"antes": antes.get(caso, vacio), "ahora": ahora_.get(caso, vacio)} if caso else None, "otras": len(ahora_) - bool(caso), "peores": peores}
        bien, veces = ahora_.get(caso, vacio)
        if caso and not (bien == veces and antes.get(caso, vacio)[0] < bien):
            motivo = f"no alcanzó: esa prueba salió bien {bien} de {veces} veces, y antes {antes.get(caso, vacio)[0]}"
        elif len(peores) > (0 if caso else 1):  # con una sola vuelta, una puede salir distinta por azar
            motivo = f"empeoró {'otra prueba' if len(peores) == 1 else f'otras {len(peores)} pruebas'}"
        else:
            motivo = ""
        if motivo:
            self._cambiar(m["id"], estado="descartada", motivo=motivo, resultado=resultado)
            return
        self._cambiar(m["id"], estado="propuesta", resultado=resultado, motivo="")
        if self._sesion:
            self._sesion["salieron"] += 1
        sola = self._ajustes["automejora"] == "sola"
        if sola:
            self.aprobar(m["id"])
        que = "Aprendí a no repetir un error" if m["tipo"] == "consejo" else "Arreglé un error mío"
        self._avisar({"tipo": "aviso", "titulo": que if sola else "Tengo una mejora para mostrarte", "texto": f"{m['titulo']}. " + (
            "Ya la uso, y se puede sacar en Evolución, Mejoras." if sola else "La probé y funciona: si quieres que la use, apruébala en Evolución, Mejoras."), "panel": "evolucion", "vista": "mejoras"})

    def _al_empeorar(self, contra, id):
        """Las pruebas de siempre salen peor que antes: si en el medio se activó una mejora, se saca. Devuelve qué hizo, para contarlo."""
        desde = self._evaluaciones.momento(contra)
        nuevas = [m for t in ("consejo", "arreglo") for m in _activas(t) if m.get("activada", "") > desde]
        for m in nuevas:
            self.volver(m["id"], "con ella las pruebas de siempre salían peor")
        return f" Saqué lo último que me había cambiado: {'; '.join(m['titulo'] for m in nuevas)}." if nuevas else ""
