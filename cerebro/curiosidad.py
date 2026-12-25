"""Estudiar por su cuenta: cuando nadie usa la PC, elige un tema que le sirva para ayudar mejor al usuario y lo aprende.

Es el mismo estudio que se le puede pedir, con sus fuentes y sus citas comprobadas: lo único distinto es quién elige el tema. Lo que aprende queda a
la vista en Habilidades y se puede borrar. Si el usuario vuelve, lo deja y sigue otro día. El tema sale a internet en las búsquedas, y por eso nunca
puede tratar de una persona ni de algo privado, lo haya elegido el modelo o no.
"""

import json
import logging
import re
import threading
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import red
from cerebro import decision, proyectos, saberes
from cerebro.motores import ErrorMotor, Mensaje, Pedido
from cerebro.planificacion import Paso, Plan
from cerebro.trabajos import SIGUEN_SOLAS, Cancelado, Trabajo
from memoria import ahora, dato_sensible, normal, parecido
from windows import energia, entrada

_QUIETA = 900        # segundos sin tocar la PC antes de empezar
_VOLVIO = 30         # con menos que esto, el usuario está
_CADA = 20           # horas entre un estudio y otro
_MINUTOS = 25
_DIAS = 14           # de cuánto para atrás mira lo que le pidieron
VOLVISTE = "volviste a usar la PC"
_ANOTADO = "curiosidad"

_ELEGIR = """Eres ORION, el asistente de esta PC, y tienes un rato libre para aprender. Elige tres temas para estudiar en internet, del que más te serviría para ayudar mejor a \
este usuario al que menos.

Lo último que te pidió:
{pedidos}

Lo que te salió mal o no supiste:
{fallas}

Con qué programa: {usa}
Lo que ya estudiaste, y no hay que repetir:
{estudiado}

Cada tema tiene que ser algo que se aprende y sirve muchas veces: cómo se hace algo, cómo funciona, técnicas, errores comunes. Concreto, de 4 a 12 palabras, y que se entienda solo. \
Nunca sobre el usuario ni sobre otra persona, ni sobre salud, dinero, pareja, familia o trabajo de alguien, y sin nombres de personas, empresas chicas, proyectos ni archivos suyos. \
JSON: {{"temas": ["…", "…", "…"]}}"""
_TEMAS = {"type": "object", "required": ["temas"], "properties": {"temas": {"type": "array", "maxItems": 3, "items": {"type": "string"}}}}

# Lo que no sale nunca en una búsqueda que nadie pidió.
_PRIVADO = re.compile(
    r"\b(?:salud|enferm\w*|medic\w*|sintoma\w*|dolor\w*|diagnost\w* medic\w*|terapia|psic\w*|depres\w*|ansiedad|suicid\w*|embaraz\w*|adicc\w*|drogas?|sex\w*|parejas?|novi[oa]s?|espos[oa]s?|"
    r"divorcio|infidel\w*|hij[oa]s?|familia\w*|sueldo|salario|deudas?|prestamo\w*|banco\w*|inversion\w*|abogad\w*|juicio|denuncia\w*|religi\w*|politic\w*|partido politico|"
    r"despid\w*|curriculum|usuario|mi|mis|su jefe)\b|@|\d{5,}|[a-z]:\\")


class Curiosidad:
    def __init__(self, memoria, ajustes, motores, investigador, suyos, gaming, trabajos, parada):
        self._memoria, self._ajustes, self._motores, self._investigador = memoria, ajustes, motores, investigador
        self._proyectos, self._gaming, self._trabajos, self._parada = suyos, gaming, trabajos, parada
        self.otro_trabaja = lambda: False   # lo pone el arranque: si se está probando un modelo o una mejora
        self._hilo = self._interno = None

    def ceder(self):
        """Empieza un pedido: el modelo es para él."""
        if self._interno:
            self._interno.cancelar()

    def revisar(self):
        """Cada pocos segundos: si el usuario volvió, se aparta; si se fue otra vez, sigue; y si toca, elige un tema."""
        if self._hilo and self._hilo.is_alive():
            if entrada.segundos_sin_usar() < _VOLVIO:
                self.ceder()
            return
        suyo = self._en_marcha()
        if suyo:
            if suyo["estado"] in ("en curso", "en cola"):
                if entrada.segundos_sin_usar() < _VOLVIO:
                    self._trabajos.pausar(suyo["id"], VOLVISTE, ya=True)
            elif not self._ajustes["estudiar_solo"]:
                self._trabajos.cancelar(suyo["id"])
            elif suyo["motivo"] == VOLVISTE and self._libre():
                self._trabajos.seguir(suyo["id"])
            return
        if self._toca():
            self._hilo = threading.Thread(target=self._empezar, daemon=True, name="curiosidad")
            self._hilo.start()

    def _en_marcha(self):
        id = self._memoria.meta(_ANOTADO + "_trabajo")
        filas = self._memoria.filas("SELECT id, estado, motivo FROM trabajos WHERE id = ?", id) if id else []
        anda = filas and (filas[0]["estado"] in ("en curso", "en cola") or filas[0]["estado"] == "en pausa" and filas[0]["motivo"] in (VOLVISTE, *SIGUEN_SOLAS))
        return filas[0] if anda else None  # si lo pausó el usuario, es cosa suya: otro día, otro tema

    def _libre(self):
        """Nadie está usando la PC, la placa ni el modelo."""
        return not (self._gaming.activo or self._parada.activa or self._trabajos.ocupado or self.otro_trabaja()) and entrada.segundos_sin_usar() >= _QUIETA and energia.enchufada()

    def _toca(self):
        if not self._ajustes["estudiar_solo"] or not (self._memoria.guarda() and self._memoria.recuerda()):
            return False
        ultima = self._memoria.meta(_ANOTADO) or ""
        return ultima < (datetime.now() - timedelta(hours=_CADA)).isoformat() and self._libre()

    def _empezar(self):
        self._interno = Trabajo("Elegir qué estudiar", "interno")
        try:
            if not red.hay_internet():
                return
            tema = self.elegir(self._interno)
            self._interno.comprobar()
            self._memoria.meta(_ANOTADO, ahora())
            if tema:
                plan = Plan(f"Estudiar {tema}", [Paso(f"Estudiar {tema}", tipo="accion", herramienta="estudiar", argumentos={"tema": tema, "minutos": _MINUTOS})], fijo=True)
                self._memoria.meta(_ANOTADO + "_trabajo", self._trabajos.encolar(f"Estudiar {tema}", "estudio", plan, callado=True))
        except Cancelado:
            pass  # volvió: elige otra vez cuando la deje
        except (ErrorMotor, ValueError, OSError) as e:
            logging.info("Eligiendo qué estudiar: %s", e)
            self._memoria.meta(_ANOTADO, (datetime.now() - timedelta(hours=_CADA - 2)).isoformat())  # en un par de horas prueba de nuevo
        finally:
            self._interno = None

    # ---------- Qué estudiar ----------

    def elegir(self, t):
        """El primero que sirva de los que propone el modelo o, si ninguno, uno de los suyos que todavía no repasó."""
        sabidos = [x["tema"] for x in self._investigador.lista(limite=80)]
        for tema in self._propuestos(t, sabidos):
            if self._sirve(tema, sabidos):
                return tema
        de_oficio = [f"lo último y las buenas prácticas de {g.titulo[0].lower()}{g.titulo[1:]}" for g in saberes.GUIAS.values()]
        return next((x for x in de_oficio if normal(x) not in map(normal, sabidos)), "")

    def _propuestos(self, t, sabidos):
        desde = (datetime.now() - timedelta(days=_DIAS)).isoformat()
        filas = self._memoria.filas("SELECT pedido, estado, valor FROM trabajos WHERE origen = 'charla' AND simulado = 0 AND creado > ? ORDER BY id DESC LIMIT 60", desde)
        pedidos = [(" ".join(f["pedido"].split())[:140], f["estado"] in ("falló", "bloqueado", "parcial") or f["valor"] == -1) for f in filas
                   if not f["pedido"].startswith("[") and not dato_sensible(f["pedido"]) and not _PRIVADO.search(re.sub(r"\bmis?\b", "", normal(f["pedido"])))]
        if not pedidos:
            return []
        motor = self._motores["local"]  # lo que se habló no sale de esta PC para esto, aunque piense con una IA de internet
        r = motor.responder(Pedido("Contestas únicamente con un JSON, en español.", [Mensaje("usuario", _ELEGIR.format(
            pedidos=_filas([p for p, _ in pedidos][:25]), fallas=_filas([p for p, mal in pedidos if mal][:8]), usa=", ".join(self._con_que_programa()) or "no se sabe",
            estudiado=_filas(sabidos[:25])))], t, esquema=_TEMAS, maximo=300))
        try:
            return [" ".join(str(x).split()).strip(" .") for x in json.loads(r.texto).get("temas") or []]
        except (ValueError, AttributeError):
            return []

    def _con_que_programa(self):
        usa = Counter()
        for p in self._proyectos.lista()[:6]:
            if Path(p["carpeta"]).is_dir():
                usa.update(proyectos.mirar(Path(p["carpeta"]))["tecnologias"])
        return [x for x, _ in usa.most_common(8)]

    def _sirve(self, tema, sabidos):
        t = normal(tema)
        suyos = [normal(p["nombre"]) for p in self._proyectos.lista()] + [normal(self._ajustes["nombre"])]
        return (2 < len(tema.split()) <= 16 and len(tema) <= 140 and not _PRIVADO.search(t) and not dato_sensible(tema) and not decision.sin_trampas(tema)
                and not any(len(n) > 2 and re.search(rf"\b{re.escape(n)}\b", t) for n in suyos) and all(parecido(tema, x) < 0.6 for x in sabidos))


def _filas(cosas):
    return "\n".join(f"- {c}" for c in cosas) or "- nada"
