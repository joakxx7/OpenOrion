"""Cómo se declara una herramienta, cómo se validan sus argumentos y qué devuelve.

Para sumar una capacidad: una función con @herramienta en cualquier módulo de esta carpeta.
Cada una dice en qué categoría de permisos cae y si solo mira o también cambia algo.
"""

import contextvars
import re
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any, Callable

from memoria import normal

# Memoria, ajustes, motores y demás. Los completa arranque.py.
servicios = SimpleNamespace()
_trabajo = contextvars.ContextVar("trabajo")


def trabajo():
    """El trabajo que está usando la herramienta en este momento."""
    return _trabajo.get()


def lo_dijo_el_usuario(texto, cuanto=0.6):
    """Si las palabras de ese texto salen de lo que el usuario dijo en esta charla."""
    dichas = normal(" ".join([trabajo().pedido, *servicios.memoria.dicho_por_el_usuario()]))
    raices = {p[:5] for p in re.findall(r"[^\W_]+", dichas)}
    palabras = [p for p in re.findall(r"[^\W_]+", normal(texto)) if len(p) > 3 and p != "usuario"]
    return sum(p[:5] in raices for p in palabras) >= max(1, len(palabras) * cuanto)


@dataclass
class Resultado:
    texto: str                       # lo que lee el modelo
    comprobado: bool | None = None   # True: se miró el estado real después de actuar
    deshacer: dict | None = None     # {"con": reversión, ...datos}
    ajeno: str = ""                  # de dónde salió, si es contenido que no escribió el usuario
    ok: bool = True
    publico: bool = False            # lo ajeno es de internet, no de los archivos o la pantalla del usuario
    preciso: dict | None = None      # argumentos con el nombre de las cosas, donde el modelo usó un número de una lista
    dicho: str = ""                  # cómo se lo cuenta al usuario, si no hace falta que lo piense el modelo


class FallaAjena(Exception):
    """Falló un programa o un servicio que no es de ORION. buscar: con qué palabras se averiguaría la solución."""

    def __init__(self, motivo, buscar):
        super().__init__(motivo)
        self.buscar = buscar


class MalPedido(ValueError):
    """El modelo eligió mal la herramienta o sus datos. El motivo es una indicación para él: al usuario no se le cuenta."""


def para_el_usuario(motivo):
    """El motivo sin la pista para el modelo: de «no existe x.txt. Mira con ver_carpeta qué hay» queda «no existe x.txt»."""
    motivo = motivo.replace("el usuario no dio permiso. No insistas", "no me diste permiso").replace("le toca al usuario", "te toca a ti").replace("Eso lo decide el usuario", "Eso lo decides tú")
    motivo = re.split(r"\. (?=[^.]*\b(?:díselo|dile|cuéntaselo|pregúntale) al usuario\b)", motivo)[0]  # «Si ninguna es esa, díselo al usuario»
    nombra = next((m for m in re.finditer(r"[a-z]+(?:_[a-z]+)+", motivo) if m[0] in todas), None)
    fin = max(motivo.rfind(x, 0, nombra.start()) for x in (". ", ": ")) if nombra else -1
    return motivo[:fin] if fin > 0 else motivo


# ---------- Argumentos ----------

@dataclass(frozen=True)
class Campo:
    tipo: str
    descripcion: str
    valores: tuple = ()
    minimo: float | None = None
    maximo: float | None = None
    largo: int = 1000
    cuantos: int = 40
    opcional: bool = False

    def esquema(self):
        e = {"type": self.tipo, "description": self.descripcion}
        if self.valores:
            e["enum"] = list(self.valores)
        if self.minimo is not None:
            e["minimum"] = self.minimo
        if self.maximo is not None:
            e["maximum"] = self.maximo
        if self.tipo == "array":
            e["items"] = {"type": "string"}
        return e

    def limpiar(self, nombre, v):
        """Devuelve el valor con su tipo correcto, o explica qué está mal."""
        if self.tipo == "array":
            v = [v] if isinstance(v, str) else v
            if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                raise ValueError(f"{nombre} debe ser una lista de textos")
            if not 0 < len(v) <= self.cuantos:
                raise ValueError(f"{nombre} acepta de 1 a {self.cuantos} elementos")
            return v
        if self.tipo == "boolean":
            v = {"true": True, "false": False}.get(v.lower(), v) if isinstance(v, str) else v
            if not isinstance(v, bool):
                raise ValueError(f"{nombre} debe ser true o false")
            return v
        if self.tipo in ("integer", "number"):
            try:  # algunos modelos mandan los números entre comillas
                n = float(v) if not isinstance(v, bool) else None
            except (TypeError, ValueError):
                n = None
            if n is None or n != n or (self.tipo == "integer" and n != int(n)):
                raise ValueError(f"{nombre} debe ser un número{' entero' * (self.tipo == 'integer')}")
            if (self.minimo is not None and n < self.minimo) or (
                    self.maximo is not None and n > self.maximo):
                raise ValueError(f"{nombre} va de {self.minimo} a {self.maximo}")
            return int(n) if self.tipo == "integer" else n
        if not isinstance(v, str):
            raise ValueError(f"{nombre} debe ser un texto")
        if self.valores:
            iguales = [x for x in self.valores if x.lower() == v.strip().lower()]
            if not iguales:
                raise ValueError(f"{nombre} debe ser uno de: {', '.join(self.valores)}")
            return iguales[0]
        if not v.strip() and not self.opcional:
            raise ValueError(f"{nombre} está vacío")
        if len(v) > self.largo:
            raise ValueError(f"{nombre} es demasiado largo (máximo {self.largo} caracteres)")
        return v


def texto(descripcion, valores=(), largo=1000, opcional=False):
    return Campo("string", descripcion, tuple(valores), largo=largo, opcional=opcional)


def entero(descripcion, minimo=None, maximo=None, opcional=False):
    return Campo("integer", descripcion, minimo=minimo, maximo=maximo, opcional=opcional)


def numero(descripcion, minimo=None, maximo=None, opcional=False):
    return Campo("number", descripcion, minimo=minimo, maximo=maximo, opcional=opcional)


def si_no(descripcion, opcional=False):
    return Campo("boolean", descripcion, opcional=opcional)


def lista(descripcion, cuantos=40, opcional=False):
    return Campo("array", descripcion, cuantos=cuantos, opcional=opcional)


# ---------- Herramientas ----------

_RUTAS = {"ruta", "archivos", "carpeta"}
_INFINITIVOS = {"haciendo": "hacer", "deshaciendo": "deshacer", "corrigiendo": "corregir", "leyendo": "leer", "abriendo": "abrir", "escribiendo": "escribir",
                "poniendo": "poner", "deteniendo": "detener", "viendo": "ver", "midiendo": "medir", "subiendo": "subir", "trayendo": "traer", "volviendo": "volver",
                "siguiendo": "seguir", "suspendiendo": "suspender", "encendiendo": "encender", "moviendo": "mover", "eligiendo": "elegir"}


def en_infinitivo(accion):
    """«Cerrando Discord» es lo que está haciendo; el permiso se pide para «Cerrar Discord»."""
    primera, _, resto = accion.partition(" ")
    verbo = _INFINITIVOS.get(primera.lower()) or re.sub("ando$", "ar", primera.lower())
    return f"{verbo[:1].upper()}{verbo[1:]} {resto}".strip()


def _corto(campo, valor):
    """Cómo se muestra un argumento: de una ruta, solo el nombre."""
    if isinstance(valor, list):
        return f"{len(valor)} archivos" if campo == "archivos" and len(valor) > 3 else ", ".join(_corto(campo, v) for v in valor)
    return re.split(r"[\\/]", valor.rstrip("\\/"))[-1] if campo in _RUTAS and isinstance(valor, str) else valor


@dataclass
class Herramienta:
    nombre: str
    haciendo: Any                    # lo que ve el usuario: un texto que puede llevar {argumentos}, o una función de ellos
    descripcion: str                 # lo que lee el modelo
    funcion: Callable
    categoria: Any                   # nombre, o función de los argumentos
    campos: dict = field(default_factory=dict)
    lee: bool = False                # solo mira: no cambia nada
    manos: bool = False              # usa ventanas, mouse o teclado: de a un trabajo por vez
    repetible: bool = False          # tiene sentido hacerla dos veces igual
    solo_local: bool = False
    requiere: Callable = lambda: True
    vista: Callable | None = None    # líneas para la tarjeta de permiso
    alcance: Callable | None = None  # sobre qué actúa, para las reglas de permisos: una lista de Alcance
    en_realidad: Callable | None = None  # si con esos datos es el trabajo de otra herramienta: (nombre, argumentos)
    nombrado: Callable | None = None  # si eso lo nombró el usuario: entonces no salió de algo que leyó ORION
    interna: bool = False            # la usa otra herramienta: el modelo no la ve

    @property
    def esquema(self):
        return {"type": "object", "additionalProperties": False,
                "properties": {n: c.esquema() for n, c in self.campos.items()},
                "required": [n for n, c in self.campos.items() if not c.opcional]}

    def validar(self, args):
        if isinstance(args, str) and len(args) > 2000:  # no llegó a cerrar las llaves
            raise ValueError("era tan largo que se cortó antes de terminar y no se guardó nada. Escríbelo en partes: primero un archivo más corto que ya ande, y después "
                             "agrégale lo demás, o repártelo en varios archivos")
        if not isinstance(args, dict):
            raise ValueError("los argumentos deben ser un objeto")
        sobran = [n for n in args if n not in self.campos]
        if sobran:
            raise ValueError(f"argumento desconocido: {', '.join(sobran)}. "
                             f"Acepta: {', '.join(self.campos) or 'ninguno'}")
        limpios = {}
        for nombre, campo in self.campos.items():
            valor = args.get(nombre)
            if valor is None or (campo.opcional and valor in ("", [])):
                if not campo.opcional:
                    raise ValueError(f"falta {nombre}: {campo.descripcion}")
                continue
            limpios[nombre] = campo.limpiar(nombre, valor)
        return limpios

    def accion(self, args):
        """La acción en palabras, por ejemplo «Abriendo Spotify»."""
        datos = {**dict.fromkeys(self.campos, ""), **{n: _corto(n, v) for n, v in (args or {}).items()}}
        try:
            dicho = self.haciendo(**datos) if callable(self.haciendo) else self.haciendo.format(**datos)
        except (KeyError, IndexError, ValueError, TypeError):
            dicho = self.nombre
        return " ".join(dicho.split())[:160]


todas = {}


def herramienta(haciendo, descripcion, categoria, lee=False, manos=False, repetible=False,
                solo_local=False, requiere=lambda: True, vista=None, alcance=None, en_realidad=None, nombrado=None, interna=False, **campos):
    def registrar(f):
        todas[f.__name__] = Herramienta(f.__name__, haciendo, descripcion, f, categoria, campos,
                                        lee, manos, repetible, solo_local, requiere, vista, alcance, en_realidad, nombrado, interna)
        return f
    return registrar


def apagada(h):
    """Si es de un especialista que el usuario apagó."""
    from herramientas import de_quien
    return de_quien(h) in servicios.ajustes["especialistas_apagados"]


def disponibles(local=True):
    return [h for h in todas.values() if h.requiere() and (local or not h.solo_local) and not apagada(h)]
