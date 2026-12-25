"""Planificación: dividir un pedido complejo, hacer cada paso, comprobarlo y corregir el rumbo.

Un plan también puede venir hecho: una rutina, una habilidad ya aprendida o una misión que quedó a medias.
"""

import json
import re
from dataclasses import asdict, dataclass, field

from cerebro import condiciones
from cerebro.motores import Llamada, Mensaje
from cerebro.razonamiento import AVISO
from cerebro.trabajos import Cancelado
from cerebro.verificacion import Dicho, lo_que_paso
from fechas import UNA_SEMANA
from herramientas import base
from memoria import ahora, dato_sensible, normal, parecido, tapar

_PLAN = {"type": "object", "required": ["pasos"], "properties": {"pasos": {
    "type": "array", "items": {"type": "string"}}}}
_REPLAN = {"type": "object", "required": ["pasos", "averiguar"], "properties": {
    "pasos": _PLAN["properties"]["pasos"], "averiguar": {"type": "string"}}}
_JUICIO = {"type": "object", "required": ["cumplido", "motivo"], "properties": {
    "cumplido": {"type": "boolean"}, "motivo": {"type": "string"}}}

_ARMAR = AVISO + """Este pedido tiene varias partes. Antes de actuar, divídelo en los pasos mínimos, en el orden en que \
se hacen. Cada paso es una frase corta en español que se cumple con tus herramientas, como «Leer notas.txt de \
Documentos/Facultad»: siempre con los nombres, las carpetas y los datos exactos del pedido, y sin nombres de \
herramientas. No agregues nada que no te hayan pedido, ni pasos para verificar, avisar o despedirte. Contesta con un \
JSON: {"pasos": ["…", "…"]}"""

_PASO = AVISO + """El usuario pidió: «{pedido}»
Plan:
{plan}
Haz ahora solo el paso {n}: {que}
Usa los resultados de los pasos anteriores. Cuando termine, di en una frase qué obtuviste."""

_JUZGAR = AVISO + """¿Se cumplió el paso «{que}»? Decide solo con estos hechos:
{hechos}
Contesta con un JSON: {{"cumplido": true o false, "motivo": "en pocas palabras"}}"""

_REPLANIFICAR = AVISO + """El paso «{que}» no salió: {motivo}
Pedido original: {pedido}
Ya está hecho: {hechos}
Faltaba: {faltan}
Escribe la lista corregida de lo que queda por hacer: otra forma de lograr ese paso, si existe, y después lo que \
faltaba y todavía tenga sentido. No repitas lo que ya está hecho ni lo que ya falló. Si no queda nada posible, deja la \
lista vacía. Si no sabes cómo lograrlo y podría estar explicado en internet, como un error desconocido o cómo se hace algo en \
un programa, pon en «averiguar» qué habría que investigar, con los nombres y el error exactos; si no, déjalo vacío. Contesta \
con un JSON: {{"pasos": ["…"], "averiguar": ""}}"""

_INFORME = AVISO + """Se terminó el plan. Esto es lo que pasó de verdad:
{pasos}
Cuéntale al usuario en una a tres frases cómo salió su pedido «{pedido}», con los datos que quería saber. Si algo no \
se hizo, dilo y por qué. No menciones pasos ni planes."""

_A_MEDIAS = AVISO + """Se terminó el plan y salió a medias. Esto es lo que pasó de verdad:
{pasos}
Ya le dijiste al usuario qué faltó y por qué: no lo repitas. Cuéntale en una o dos frases qué sí quedó hecho de su pedido «{pedido}» y los \
datos que quería saber. No digas que salió bien ni que está completo. No menciones pasos ni planes."""

_QUE_FALTA = AVISO + """El usuario pidió: «{pedido}»
Esto es lo que se hizo:
{pasos}
¿Quedó algo de lo que pidió sin hacer? Mira solo lo que pidió: no agregues ideas nuevas, ni pasos para verificar o avisar. Contesta con un JSON \
con los pasos que faltan, en orden, o con la lista vacía si está todo: {{"pasos": ["…"]}}"""

_PASOS = 20    # los que se arman de una vez: si hacen falta más, se suman al llegar
_LARGO = 4     # desde cuántos pasos se muestra el plan antes de empezar
_SEGUIDAS = 3  # cuántas veces seguidas se corrige el rumbo sin haber logrado nada en el medio
_REPASOS = 6   # cuántas veces una misión se fija si quedó algo sin hacer

TIPOS = ("pedido", "accion", "decir", "esperar", "confirmar")
_PIENSAN = {"investigar", "estudiar", "ver_video", "mirar_pantalla", "mirar_imagen", "clic_en_pantalla", "procesar_documento", "buscar_imagenes", "preguntar_a_ia"}  # usan el modelo por dentro
_TERMINADOS = ("hecho", "reemplazado")


@dataclass
class Paso:
    que: str
    estado: str = "pendiente"   # pendiente, en curso, hecho, falló, reemplazado (se logró de otra forma) u omitido
    nota: str = ""
    tipo: str = "pedido"        # «pedido» lo resuelve el modelo; los demás salen sin él
    herramienta: str = ""
    argumentos: dict = field(default_factory=dict)
    seguir: bool = False        # si no sale, se sigue igual con lo demás
    desde: str = ""             # cuándo empezó: después de un corte, sirve para saber qué se llegó a hacer


@dataclass
class Plan:
    objetivo: str
    pasos: list = field(default_factory=list)
    cambios: int = 0            # cuántas veces hubo que corregirlo
    fijo: bool = False          # los pasos los eligió el usuario: el modelo no los cambia
    seguidas: int = 0           # de esas, las últimas sin haber logrado ningún paso en el medio
    repasos: int = 0            # cuántas veces se fijó si faltaba algo

    @classmethod
    def leer(cls, texto):
        d = json.loads(texto)
        return cls(d["objetivo"], [Paso(**p) for p in d["pasos"]], d.get("cambios", 0), d.get("fijo", False), d.get("seguidas", 0), d.get("repasos", 0))

    def como_json(self):
        """Para guardarlo."""
        return json.dumps(tapar(asdict(self)), ensure_ascii=False)

    def en_texto(self, actual=0):
        """actual: el paso que toca. De los que quedaron lejos alcanza con el principio de lo que pasó."""
        return "\n".join(f"{n}. {p.que} [{p.estado}] {p.nota if actual - n < 4 else p.nota[:120]}".rstrip() for n, p in enumerate(self.pasos, 1))

    @property
    def faltan(self):
        return [p for p in self.pasos if p.estado not in _TERMINADOS]

    @property
    def liviano(self):
        """Si lo que falta se hace sin el modelo."""
        return all(p.tipo != "pedido" and p.herramienta not in _PIENSAN for p in self.faltan)

    def mostrar(self, trabajo):
        trabajo.plan = self
        trabajo.emitir("plan", **asdict(self))


# ---------- Pasos escritos a mano ----------

def revisar_pasos(crudos, maximo=30):
    """Los pasos de una rutina o una habilidad, comprobados uno por uno. ValueError si alguno no se podría hacer."""
    if not isinstance(crudos, list) or not 0 < len(crudos) <= maximo:
        raise ValueError(f"tiene que haber entre 1 y {maximo} pasos")
    pasos = []
    for n, p in enumerate(crudos, 1):
        try:
            pasos.append(_revisar(p if isinstance(p, dict) else {"que": p}))
        except (ValueError, TypeError) as e:
            raise ValueError(f"paso {n}: {e}") from None
    return pasos


def _revisar(p):
    tipo, que = p.get("tipo") or "pedido", " ".join(str(p.get("que") or "").split())[:400]
    argumentos = p.get("argumentos") or {}
    if tipo not in TIPOS or not isinstance(argumentos, dict):
        raise ValueError("ese tipo de paso no existe")
    if tipo == "accion":
        h = base.todas.get(p.get("herramienta"))
        if not h:
            raise ValueError(f"no existe la acción «{p.get('herramienta')}»")
        argumentos = h.validar(argumentos)
        que = que or base.en_infinitivo(h.accion(argumentos))
    elif tipo == "esperar":
        argumentos, que = _revisar_espera(argumentos, que)
    if not que:
        raise ValueError("está vacío")
    motivo = dato_sensible(que + json.dumps(argumentos, ensure_ascii=False))
    if motivo:
        raise ValueError(f"no lo guardo porque {motivo}")
    return Paso(que, tipo=tipo, herramienta=p.get("herramienta") or "" if tipo == "accion" else "",
                argumentos=argumentos if tipo in ("accion", "esperar") else {}, seguir=p.get("seguir") is True)


def _revisar_espera(a, que):
    if a.get("condicion"):
        if a["condicion"] not in condiciones.CONDICIONES or not str(a.get("valor") or "").strip():
            raise ValueError("falta qué hay que esperar")
        minutos = float(a.get("minutos") or 60)
        if not 0 < minutos <= UNA_SEMANA:
            raise ValueError("se puede esperar hasta una semana")
        limpia = {"condicion": a["condicion"], "valor": str(a["valor"]).strip()[:200], "minutos": minutos}
        return limpia, que or f"Esperar {condiciones.en_palabras(limpia['condicion'], limpia['valor'])}"
    segundos = float(a.get("segundos") or 0)
    if not 0 < segundos <= 3600:
        raise ValueError("la pausa va de 1 segundo a una hora")
    return {"segundos": segundos}, que or f"Esperar {segundos:g} segundos"


# ---------- Hacerlo ----------

_DA_POR_TERMINADO = re.compile(r"\b(?:termin(?:o|e|aron|ada?s?|ados)|finaliz\w+|complet(?:o|ada?s?|ados)|acab(?:o|e|ada?s?|ados)|list[oa]s?|ya (?:esta|estan|quedo))\b")


def _sin_afirmarlo(plan, n):
    """Lo que hay que decir. Si lo único que se sabe es que un programa dejó de tener actividad, no se cuenta como terminado."""
    antes = next((p for p in reversed(plan.pasos[:n]) if p.tipo != "decir"), None)
    if not antes or antes.argumentos.get("condicion") != "programa_quieto" or not _DA_POR_TERMINADO.search(normal(plan.pasos[n].que)):
        return plan.pasos[n].que
    return f"{antes.nota or 'Ya no tiene actividad, pero ' + condiciones.NO_CONFIRMA}. Fíjate cómo quedó.".replace("..", ".")


class Planificador:
    """El razonador hace los pasos que hay que pensar; el ejecutor, los que ya son una acción concreta."""

    def __init__(self, razonador, ajustes, ejecutor):
        self._razonador, self._ajustes, self._ejecutor = razonador, ajustes, ejecutor

    def armar(self, c):
        """Devuelve un Plan, o None si con un solo paso alcanza."""
        with c.trabajo.midiendo("planificar"):
            c.trabajo.poner_estado("planificando")
            pasos = self._limpios((c.pedir_json(_ARMAR, _PLAN) or {}).get("pasos") or [])
        return Plan(c.trabajo.pedido, pasos) if len(pasos) > 1 else None

    @staticmethod
    def _limpios(pasos):
        return [Paso(" ".join(str(p).split())) for p in pasos if str(p).strip()][:_PASOS]

    def mostrar_antes(self, plan, t):
        """Antes de un encargo largo, qué va a hacer, todo junto y con un solo clic. Si nadie contesta queda en pausa, y seguirlo es aceptarlo. No da permiso para lo delicado: eso se sigue preguntando."""
        if t.simulado or len(plan.pasos) < _LARGO or self._ejecutor.libre():
            return
        plan.mostrar(t)
        t.al_avanzar(t)
        vista = [f"{n}. {p.que}" for n, p in enumerate(plan.pasos, 1)] + ["Lo delicado, como borrar o instalar, te lo sigo preguntando en el momento"]
        if not self._ejecutor.preguntar(f"Empezar este encargo de {len(plan.pasos)} pasos", vista, t):
            raise Cancelado

    def cumplir(self, plan, t, dicho, charla):
        """Hace los pasos que falten y le cuenta al usuario cómo salió. charla(): para hablar con el modelo, si hace falta."""
        self._retomar(plan, t)
        plan.mostrar(t)
        self._avanzar(plan, t, dicho, charla)
        while self._quedo_algo(plan, t, charla):
            plan.mostrar(t)
            self._avanzar(plan, t, dicho, charla)
        plan.mostrar(t)
        self._informar(plan, t, dicho, charla)

    def _quedo_algo(self, plan, t, charla):
        """Una misión termina cuando está todo lo que se pidió, no cuando se acaban los pasos. Suma los que falten."""
        if (t.origen != "mision" or plan.fijo or plan.faltan or t.simulado or plan.repasos >= _REPASOS or not t.queda_tiempo()
                or all(p.tipo != "pedido" for p in plan.pasos)):
            return False
        plan.repasos += 1
        t.poner_estado("pensando", "Viendo si quedó algo sin hacer")
        with t.midiendo("verificar"):
            d = charla().pedir_json(_QUE_FALTA.format(pedido=t.pedido, pasos=self._como_salio(plan)), _PLAN) or {}
        nuevos = [p for p in self._limpios(d.get("pasos") or []) if all(parecido(p.que, x.que) < 0.75 for x in plan.pasos)]
        plan.pasos += nuevos
        return bool(nuevos)

    def _avanzar(self, plan, t, dicho, charla):
        n = 0
        while n < len(plan.pasos):
            paso = plan.pasos[n]
            if paso.estado == "pendiente":
                t.punto_de_control()
                if not t.queda_tiempo():
                    self._omitir(plan, n, "se acabó el tiempo")
                    break
                paso.estado, paso.desde = "en curso", ahora()
                plan.mostrar(t)
                t.al_avanzar(t)
                bien, paso.nota = self._hacer(plan, n, t, dicho, charla)
                paso.estado = "hecho" if bien else "falló"
                plan.seguidas = 0 if bien else plan.seguidas
                if not bien and not paso.seguir:
                    if not plan.fijo and self._corregir(plan, n, charla()):
                        paso.estado = "reemplazado"
                    else:  # sin otra forma de seguir, no se intenta a ciegas
                        self._omitir(plan, n + 1)
                plan.mostrar(t)
                t.al_avanzar(t)
            n += 1

    @staticmethod
    def _omitir(plan, desde, nota=""):
        for p in plan.pasos[desde:]:
            if p.estado == "pendiente":
                p.estado, p.nota = "omitido", nota

    def _retomar(self, plan, t):
        """Si viene de un corte: lo que ya se hizo no se repite, y lo que falló se vuelve a intentar."""
        for p in plan.pasos:
            if p.estado in ("falló", "omitido"):
                p.estado, p.nota = "pendiente", ""
            if p.estado != "en curso":
                continue
            p.estado, hechas = "pendiente", self._ejecutor.hechas(t, p.desde)
            if p.tipo == "accion":
                ultima = next((a for a in reversed(hechas) if a["herramienta"] == p.herramienta), None)
                if ultima and ultima["estado"] == "hecho":
                    p.estado, p.nota = "hecho", "Ya estaba hecho antes del corte"
                elif ultima and ultima["estado"] == "interrumpido" and not base.todas[p.herramienta].repetible:
                    if not self._ejecutor.preguntar(f"Volver a hacer esto: {p.que}", [
                            "Se cortó justo en ese momento y no sé si llegó a hacerse"], t):
                        p.estado, p.nota = "hecho", "Se cortó en ese momento y no quisiste repetirlo"
            elif hechas:
                p.nota = "Antes de un corte ya se hizo, no lo repitas: " + "; ".join(
                    f"{a['detalle']} ({a['estado']})" for a in hechas[-15:])[-600:] + (f". Tus apuntes: {t.datos['apuntes']}" if t.datos.get("apuntes") else "")

    def _hacer(self, plan, n, t, dicho, charla):
        """Devuelve (si salió, qué pasó)."""
        paso = plan.pasos[n]
        if paso.tipo == "pedido":
            return self._pensar(plan, n, charla())
        if paso.tipo == "decir":
            dicho.decir(_sin_afirmarlo(plan, n))
            return True, ""
        if paso.tipo == "accion":
            t.paso_fijo = plan.fijo
            try:
                r = self._ejecutor.ejecutar(Llamada(paso.herramienta, paso.argumentos, f"call_{t.id}_{n}"), t)
            finally:
                t.paso_fijo = False
            if r.ok and r.dicho and not any(p.tipo == "pedido" for p in plan.pasos):  # si no, lo cuenta el modelo
                dicho.decir(r.dicho)
            return r.ok and r.comprobado is not False, r.texto.removeprefix("Error: ")[:600]
        if t.simulado:
            return True, "En la simulación no se espera"
        if paso.tipo == "confirmar":
            if not self._ejecutor.preguntar(paso.que, [f"Es parte de «{plan.objetivo}»"], t):
                raise Cancelado
            return True, ""
        a = paso.argumentos
        with t.midiendo("esperar"):
            if "segundos" in a:
                t.poner_estado("esperando", paso.que)
                t.dormir(a["segundos"])
                return True, ""
            return condiciones.esperar(a["condicion"], a["valor"], t, a["minutos"])

    def _pensar(self, plan, n, c):
        paso, t = plan.pasos[n], c.trabajo
        desde = len(t.acciones)
        c.mensajes.append(Mensaje("usuario", _PASO.format(
            pedido=t.pedido, plan=plan.en_texto(n + 1), n=n + 1, que=paso.que), interno=True))
        borrador = Dicho(t, en_voz=False)  # lo que diga en el medio no se lee en voz alta
        self._razonador.resolver(c, borrador, self._ajustes["limites.pasos"], True, paso.que)
        hechos, cortado = t.acciones[desde:], t.datos.pop("limite", "")
        if hechos and hechos[-1].ok and hechos[-1].comprobado is not False and not cortado:
            return True, borrador.texto[:300]
        if hechos and not any(h.ok for h in hechos):
            return False, hechos[-1].texto[:300]
        # Sin una comprobación clara, se juzga con los hechos a la vista.
        with t.midiendo("verificar"):
            juicio = c.pedir_json(_JUZGAR.format(que=paso.que, hechos=lo_que_paso(t, desde)), _JUICIO, 200)
        if not juicio:
            return False, cortado or "No se pudo comprobar"
        return juicio.get("cumplido") is True, str(juicio.get("motivo", ""))[:300]

    def _corregir(self, plan, n, c):
        """Un paso falló: busca otro camino para lo que falta. Devuelve si lo hay. No insiste si ya corrigió varias veces seguidas sin lograr nada."""
        if plan.seguidas >= _SEGUIDAS:
            return False
        plan.cambios, plan.seguidas = plan.cambios + 1, plan.seguidas + 1
        nota = _REPLANIFICAR.format(
            que=plan.pasos[n].que, motivo=plan.pasos[n].nota, pedido=c.trabajo.pedido,
            hechos="; ".join(p.que for p in plan.pasos[:n] if p.estado == "hecho") or "nada",
            faltan="; ".join(p.que for p in plan.pasos[n + 1:]) or "nada más")
        with c.trabajo.midiendo("planificar"):
            c.trabajo.poner_estado("planificando")
            otro = c.pedir_json(nota, _REPLAN) or {}
            if str(otro.get("averiguar") or "").strip() and self._razonador.puede_averiguar(c):
                self._razonador.averiguar(c, otro["averiguar"].strip())
                c.trabajo.poner_estado("planificando")
                otro = c.pedir_json(nota, _REPLAN) or {}
        intentados = {p.que for p in plan.pasos[:n + 1]}
        nuevos = [p for p in self._limpios(otro.get("pasos") or []) if p.que not in intentados]
        if nuevos:
            plan.pasos[n + 1:] = nuevos
        return bool(nuevos)

    @staticmethod
    def _como_salio(plan):
        como = {"hecho": "hecho", "reemplazado": "no salió así, pero se siguió de otra forma"}
        return "\n".join(f"- {p.que}: {como.get(p.estado, 'NO se hizo')}. {p.nota}" for p in plan.pasos)

    @classmethod
    def _informar(cls, plan, t, dicho, charla):
        if t.simulado:
            return  # lo cuenta el cerebro, sin el modelo
        malos, pensado = plan.faltan, any(p.tipo == "pedido" for p in plan.pasos)
        if malos:  # primero lo que faltó, y lo dice el programa: el modelo tiende a empezar por «salió bien»
            motivo = f": {base.para_el_usuario(malos[0].nota).rstrip('.')}" if malos[0].nota else ""
            hechos = len(plan.pasos) - len(malos)
            como = "Salió a medias." if pensado and hechos else f"Hice {hechos} de {len(plan.pasos)} pasos." if hechos else "No lo pude hacer."
            otras = len(malos) - 1
            dicho.decir(f"{como} No salió «{malos[0].que}»{motivo}." + ("" if not otras else " Tampoco hice otra cosa." if otras == 1 else f" Tampoco hice otras {otras} cosas."))
            dicho.a_medias = True
            if not pensado or not any(p.estado == "hecho" for p in plan.pasos):
                return
        if pensado:
            charla().contar((_A_MEDIAS if malos else _INFORME).format(pasos=cls._como_salio(plan), pedido=t.pedido), dicho)
            if dicho.retenido:
                dicho.descartar() if malos else dicho.decir("Listo.")
        elif not dicho.texto:
            dicho.decir(f"Listo: {plan.objetivo[:80].rstrip('.')}.")
