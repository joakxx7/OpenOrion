"""Configuración: los valores de fábrica están en config.json; los cambios del usuario, en su carpeta.

En la carpeta del usuario se guarda solo lo que cambió, para que una versión nueva pueda mejorar
los demás valores.
"""

import json
import os
import re
import threading
from pathlib import Path

import mudanza
from cerebro import nubes

VERSION = "3.6.9"
AQUI = Path(__file__).parent
CARPETA = Path(os.environ.get("ORION_HOME") or mudanza.carpeta())
OIDO = Path(os.environ.get("ORION_OIDO") or CARPETA / "oido")  # el programa y los modelos de voz

# Lo que se puede tocar desde la ventana, con sus límites. El resto solo cambia a mano en el archivo.
_REGLAS = {
    "nombre": str,
    "motor": str,
    "nubes": list,
    "modelos.principal": str, "modelos.ligero": str, "modelos.vision": str,
    "modelos.pesado": str, "modelos.oido": str, "modelos.oido_preciso": str,
    "perfil": ["", "ligera", "equilibrada", "avanzada"],
    "contexto": (4096, 131072),
    "temperatura": [0.0, 0.2, 0.4, 0.7],
    "pensar": ["nunca", "auto", "siempre"],
    "idioma": ["auto", "es", "en", "pt"],
    "personalidad": ["clasica", "profesional", "relajada", "tecnica", "gaming"],
    "trato": ["", "señor", "señora"],
    "detalle": ["auto", "breve", "normal", "detallado"],
    "silencio": bool,
    "recordar": bool,
    "privado.activo": bool, "privado.microfono": bool, "privado.pantalla": bool, "privado.memoria": bool,
    "limites.trabajos": (1, 4),
    "limites.hilos": (1, 64),
    "limites.minutos_cargado": (0, 120),
    "limites.cuadros": (10, 144),
    "limites.pasos": (0, 1000),  # 0: los que hagan falta
    "gaming.automatico": bool,
    "gaming.inferencia": ["reducir", "suspender"],
    "gaming.escuchar": bool,
    "gaming.hilos": (1, 32),
    "gaming.programas": list,
    "avisos.salud": bool,
    "avisos.versiones": bool,
    "encargos.mostrar_plan": bool,
    "bienestar.tiempo": bool,
    "bienestar.pausas": (0, 180),
    "bienestar.animo": bool,
    "celular.activo": bool,
    "resumen.hora": ["no", "18", "19", "20", "21", "22", "23"],
    "circulo.estilo": ["constelacion", "red", "polvo", "brasa", "aro"],
    "circulo.color": ["rojo", "azul", "celeste", "verde", "violeta", "dorado", "blanco"],
    "laboratorio.automatico": bool,
    "automejora": ["no", "proponer", "sola"],
    "modelos_solo": ["no", "proponer", "sola"],
    "especialistas_apagados": list,
    "segundo_plano": bool,
    "estudiar_solo": bool,
    "buscador": ["auto", "Ollama", "Brave", "Parallel", "Firecrawl"],
    "oido": ["local", "microsoft"],
    "voz": [*map(str, range(10)), "windows", "relator", "calma", "narrador", "importada"],
    "atajo_parada": str,
    "atajo_hablar": str,
    "seguir_al_cerrar": bool,
    "bolita.cuando": ["hablar", "siempre", "nunca"], "bolita.clic": ["hablar", "abrir"],
    "bolita.forma": ["sola", "circulo", "gota", "estrella", "corazon", "flor", "nube", "hexagono", "cuadrado", "diamante", "escudo"],
    "bolita.tamano": (64, 180), "bolita.transparencia": (0, 70), "bolita.texto": bool,
    "carpetas": list,
    "programas.propios": list,            # [{nombre, ruta}]: los que no están en el menú Inicio y sumó el usuario
    "dias_charlas": (1, 3650),
    "home_assistant_url": str,
    "actualizaciones_url": str,
}


# Todo lo que hace por internet sin que se lo pidan. Al instalarlo se puede apagar junto.
SIN_SALIR_SOLO = {"avisos.versiones": False, "estudiar_solo": False, "modelos_solo": "no"}


class Ajustes:
    def __init__(self, carpeta=CARPETA):
        self._candado = threading.RLock()
        self._archivo = carpeta / "config.json"
        self.perfil_voz = carpeta / "perfil-voz.json"
        self._fabrica = _aplanar(json.loads((AQUI / "config.json").read_text(encoding="utf-8")))
        carpeta.mkdir(parents=True, exist_ok=True)
        # Cada ensayo del laboratorio tiene su carpeta: empieza con los ajustes generales, y lo que cambia no le llega a los demás.
        leidos = leer(self._archivo if self._archivo.exists() else CARPETA / "config.json")
        self._cambios = {c: v for c, v in _aplanar(leidos).items() if c in self._fabrica}
        # Un límite roto puede bloquear todos los pedidos. Conserva los demás ajustes.
        for c in ("limites.trabajos", "limites.hilos", "limites.cuadros", "gaming.hilos", "voz"):
            if c in self._cambios:
                try:
                    self.validar(c, self._cambios[c])
                    if c == "voz" and self._cambios[c] == "importada":
                        from perfiles_voz import leer as leer_perfil
                        leer_perfil(self.perfil_voz)
                except ValueError:
                    del self._cambios[c]

    def __getitem__(self, clave):
        """ajustes["gaming.inferencia"], o ajustes["gaming"] para el grupo completo."""
        with self._candado:
            if clave in self._fabrica:
                return self._cambios.get(clave, self._fabrica[clave])
            prefijo = clave + "."
            grupo = {c[len(prefijo):]: self._cambios.get(c, v) for c, v in self._fabrica.items() if c.startswith(prefijo)}
            if not grupo:
                raise KeyError(clave)
            return grupo

    def editables(self):
        with self._candado:
            return {c: self._cambios.get(c, self._fabrica[c]) for c in _REGLAS}

    @staticmethod
    def opciones(clave):
        """Los valores que acepta, si es de los que tienen una lista."""
        return list(_REGLAS[clave])

    @staticmethod
    def validar(clave, valor):
        if clave == "voz" and isinstance(valor, str) and valor.startswith("mezcla:"):
            from perfiles_voz import combinacion
            if combinacion(valor):
                return
        regla = _REGLAS.get(clave)
        if regla is None:
            raise ValueError(f"ese ajuste no se puede cambiar desde acá: {clave}")
        if isinstance(regla, list) and (isinstance(valor, bool) or valor not in regla):
            raise ValueError(f"{clave} debe ser uno de {', '.join(map(str, regla))}")
        if isinstance(regla, tuple) and (type(valor) is not int or not regla[0] <= valor <= regla[1]):
            raise ValueError(f"{clave} debe ser un número entre {regla[0]} y {regla[1]}")
        if isinstance(regla, type) and type(valor) is not regla:
            raise ValueError(f"{clave} tiene un tipo de dato equivocado")
        if clave == "nubes":
            if not all(isinstance(x, dict) and isinstance(x.get("id"), str) and x["id"] for x in valor):
                raise ValueError("nubes debe ser una lista de IA, cada una con su id")
            return
        if clave == "programas.propios":
            if not all(isinstance(x, dict) and set(x) == {"nombre", "ruta"} and all(isinstance(v, str) and v for v in x.values()) and Path(x["ruta"]).is_absolute() and x["ruta"].lower().endswith(".exe") for x in valor):
                raise ValueError("cada programa lleva su nombre y dónde está")
            return
        if regla is list and not all(isinstance(x, str) for x in valor):
            raise ValueError(f"{clave} debe ser una lista de textos")

    def cambiar(self, clave, valor):
        """Cambio pedido por el usuario desde la ventana. Valida antes de guardar."""
        self.validar(clave, valor)
        if clave == "motor" and valor not in ("local", "claude", *nubes.CONOCIDAS, *(x["id"] for x in self["nubes"])):
            raise ValueError(f"no conozco esa IA: {valor}")
        with self._candado:
            cambios = self._cambios.copy()
            if valor == self._fabrica[clave]:
                cambios.pop(clave, None)
            else:
                cambios[clave] = valor
            escribir(self._archivo, _anidar(cambios))
            self._cambios = cambios


def _aplanar(datos, prefijo=""):
    planos = {}
    for clave, valor in datos.items():
        if isinstance(valor, dict):
            planos.update(_aplanar(valor, prefijo + clave + "."))
        else:
            planos[prefijo + clave] = valor
    return planos


def _anidar(planos):
    datos = {}
    for clave, valor in planos.items():
        *grupos, ultima = clave.split(".")
        lugar = datos
        for g in grupos:
            lugar = lugar.setdefault(g, {})
        lugar[ultima] = valor
    return datos


def leer(archivo):
    """El diccionario guardado ahí. Si el archivo está dañado, lo aparta y sigue con los valores de fábrica."""
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8-sig"))
        if isinstance(datos, dict):
            return datos
    except FileNotFoundError:
        return {}
    except ValueError:
        pass
    archivo.replace(archivo.with_suffix(".danado"))
    return {}


def escribir(archivo, datos):
    temporal = archivo.with_suffix(".tmp")
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(archivo)


PLANTILLA_CLAVES = """# Claves de ORION. No compartas este archivo.
# Pega cada clave después del signo = y reinicia ORION.
ANTHROPIC_API_KEY=
HOME_ASSISTANT_TOKEN=
# Opcionales, para buscar en internet sin los topes de los buscadores gratuitos. Alcanza con una.
OLLAMA_API_KEY=
BRAVE_API_KEY=
FIRECRAWL_API_KEY=
# Opcionales, otras IA por internet: piensan ellas y no usan tu placa. Ponlas también desde Ajustes, Inteligencia.
OPENAI_API_KEY=
GEMINI_API_KEY=
DEEPSEEK_API_KEY=
GROQ_API_KEY=
MISTRAL_API_KEY=
OPENROUTER_API_KEY=
XAI_API_KEY=
TOGETHER_API_KEY=
"""


_claves = {}


def cargar_claves():
    archivo = CARPETA / "claves.env"
    if not archivo.exists():
        archivo.write_text(PLANTILLA_CLAVES, encoding="utf-8")
    _claves.clear()
    for linea in archivo.read_text(encoding="utf-8-sig").splitlines():
        nombre, igual, valor = linea.partition("=")
        nombre, valor = nombre.strip(), valor.strip().strip('"')
        if igual and valor and not nombre.startswith("#"):
            _claves[nombre] = valor


def clave(nombre):
    """La del archivo del usuario, o la de Windows. No se pasa al entorno: la heredaría cada programa que ORION abre."""
    return _claves.get(nombre) or os.environ.get(nombre, "")


def guardar_clave(nombre, valor):
    """Escribe una clave en claves.env sin tocar las demás. valor vacío la borra. No vuelve en ninguna respuesta."""
    nombre, valor = str(nombre).strip(), str(valor).strip()
    if not re.fullmatch(r"[A-Z0-9_]+", nombre):
        raise ValueError("ese nombre de clave no vale")
    archivo = CARPETA / "claves.env"
    if not archivo.exists():
        archivo.write_text(PLANTILLA_CLAVES, encoding="utf-8")
    lineas, puesta = archivo.read_text(encoding="utf-8-sig").splitlines(), False
    for i, linea in enumerate(lineas):
        if linea.split("=")[0].strip() == nombre and not linea.lstrip().startswith("#"):
            lineas[i], puesta = f"{nombre}={valor}", True
            break
    if not puesta:
        lineas.append(f"{nombre}={valor}")
    archivo.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    cargar_claves()
