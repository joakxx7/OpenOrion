"""Trabajos: cada pedido es uno, y una misión es uno largo que va por su cuenta.

Se pueden cancelar, pausar y seguir; tienen prioridad y pueden ir varios a la vez. Cada paso terminado queda
guardado: si se corta la luz, se retoma desde ahí sin repetir lo que ya se hizo.
"""

import json
import threading
import time
from contextlib import contextmanager

from cerebro.verificacion import como_termino
from memoria import ahora, tapar


class Cancelado(Exception):
    """El usuario cortó el trabajo."""


class EnPausa(Cancelado):
    """Se detuvo con todo guardado, para seguir después."""


class Ocupado(ValueError):
    """Ya hay demasiadas cosas en marcha: se puede probar más tarde."""


FINALES = ("hecho", "parcial", "bloqueado", "falló", "cancelado", "interrumpido", "en pausa")
# Quién pasa primero cuando dos trabajos necesitan el modelo.
PRIORIDAD = {"charla": 0, "rutina": 1, "programada": 1, "mision": 2, "estudio": 3, "interno": 4}
DE_FONDO = ("mision", "estudio")  # esperan su turno en la cola y van por su cuenta
URGENCIA = {"alta": 1, "normal": 2, "baja": 3}  # de las misiones, en las palabras del usuario
PEDIDA = "me lo pediste"  # por qué salió una rutina, cuando no salió sola
_LARGO = 120  # segundos: lo que se pidió en la charla y ya lleva más, sigue por su cuenta después de un corte
_CIERRE = "se cerró ORION"
PRIVADO = "[privado]"  # lo que queda escrito de un pedido hecho en modo privado
SIN_INTERNET = "se cortó internet"
CORTADO = "quedó a medias cuando se cerró ORION: dime si sigo"  # un encargo no vuelve a empezar solo: lo decide el usuario
AL_DEJAR_DE_JUGAR = "lo hago cuando termines de jugar"
SIGUEN_SOLAS = ("modo gaming", _CIERRE, SIN_INTERNET)  # las pausas que no pidió el usuario: al volver, se retoman sin preguntar
_DESHACIBLES = ("(SELECT count(*) FROM acciones a WHERE a.trabajo = trabajos.id AND a.deshacer IS NOT NULL AND a.deshecho IS NULL "
                "AND a.estado = 'hecho') deshacibles")
_COLUMNAS = {
    "motivo": "TEXT", "tiempos": "TEXT", "modelo": "TEXT", "velocidad": "REAL", "herramientas": "TEXT",
    "habilidad": "INTEGER", "rutina": "INTEGER", "valor": "INTEGER", "nota": "TEXT",
    "prioridad": "INTEGER NOT NULL DEFAULT 0", "minutos": "REAL NOT NULL DEFAULT 0", "usados": "REAL NOT NULL DEFAULT 0",
    "datos": "TEXT NOT NULL DEFAULT '{}'", "visto": "INTEGER NOT NULL DEFAULT 0", "simulado": "INTEGER NOT NULL DEFAULT 0",
    "retomas": "INTEGER NOT NULL DEFAULT 0"}


class Trabajo:
    def __init__(self, pedido, origen="charla", id=0, avisar=lambda evento: None):
        self.id, self.pedido, self.origen = id, pedido, origen
        self.prioridad = PRIORIDAD[origen]
        self.estado = "en cola"
        self.motivo = ""         # por qué no terminó del todo
        self.respuesta = ""
        self.plan = None
        self.si_se_corta = None  # sin plan: con cuál se retoma
        self.acciones = []       # todo lo que se ejecutó en este trabajo
        self.autorizadas = set()  # categorías que el usuario permitió mientras dure
        self.previas = set()     # las que ya venían dadas en la rutina: valen para sus pasos, no para lo que se le ocurra al modelo
        self.paso_fijo = False   # si lo que se está haciendo es un paso que escribió el usuario
        self.ajeno = ""          # de dónde leyó contenido que no escribió el usuario
        self.privado = ""        # lo mismo, si eran archivos, ventanas o pantallas suyas
        self.web = ""            # lo mismo, si eran páginas de internet
        self.simulado = False    # contar qué haría, sin tocar nada
        self.reservado = False   # en modo privado: no queda escrito qué se pidió ni qué contestó
        self.datos = {}          # lo que cada módulo necesite recordar mientras dure
        self.cambios = {}        # ruta: (cómo estaba al empezar, líneas que puso, líneas que sacó)
        self.uso = {}            # del modelo: cuál, cuánto leyó y escribió, y a qué velocidad
        self.tiempos = {}        # etapa: segundos
        self.minutos = 0         # cuánto puede tardar en total; 0 es sin límite
        self.usados = 0          # segundos que ya llevaba antes de una pausa
        self.empezo = time.monotonic()
        self.al_avanzar = lambda trabajo: None
        self._etapa, self._desde = "otros", self.empezo
        self._avisar = avisar
        self._cancelado, self._pausa = threading.Event(), threading.Event()
        self._cortes = []
        self._candado = threading.Lock()

    @property
    def cancelado(self):
        return self._cancelado.is_set()

    @property
    def vivo(self):
        return self.estado not in FINALES

    @property
    def solo(self):
        """Si salió por su cuenta: nadie se lo pidió recién."""
        return self.origen in (*DE_FONDO, "programada") or self.origen == "rutina" and self.datos.get("por") != PEDIDA

    @property
    def largo(self):
        """Si lo pidió en la charla y ya lleva un buen rato: cerrar ORION no lo pierde."""
        return self.origen == "charla" and bool(self.plan or self.si_se_corta) and not (self.simulado or self.reservado) and self.segundos() > _LARGO

    def emitir(self, tipo, **datos):
        self._avisar({"tipo": tipo, "trabajo": self.id, **datos})

    def poner_estado(self, estado, detalle=""):
        self.estado = estado
        self.emitir("estado", estado=estado, detalle=detalle)

    # ---------- Tiempo ----------

    @contextmanager
    def midiendo(self, etapa):
        """Suma lo que tarda el bloque a esa etapa. Lo que se mida adentro se cuenta aparte."""
        antes = self._etapa
        self.pasar_a(etapa)
        try:
            yield
        finally:
            self.pasar_a(antes)

    @property
    def etapa(self):
        return self._etapa

    def pasar_a(self, etapa):
        t = time.monotonic()
        self.tiempos[self._etapa] = self.tiempos.get(self._etapa, 0) + t - self._desde
        cambia, self._etapa, self._desde = etapa != self._etapa, etapa, t
        if cambia:
            self.emitir("etapa", etapa=etapa, tiempos={k: round(v, 2) for k, v in self.tiempos.items() if v >= 0.05})

    def segundos(self):
        return self.usados + time.monotonic() - self.empezo

    def queda_tiempo(self):
        return not self.minutos or self.segundos() < self.minutos * 60

    # ---------- Cortar y pausar ----------

    def comprobar(self):
        """Se llama seguido: es el punto donde un trabajo cancelado se detiene."""
        if self._cancelado.is_set():
            raise EnPausa if self._pausa.is_set() else Cancelado

    def punto_de_control(self):
        """Entre un paso y otro: guarda por dónde va y, si se pidió una pausa, se detiene acá."""
        self.al_avanzar(self)
        self.comprobar()
        if self._pausa.is_set():
            raise EnPausa

    def pausar(self, motivo="", ya=False):
        """Se detiene al terminar el paso, o enseguida."""
        self.motivo = motivo
        self._pausa.set()
        if ya:
            self._cortar()

    def cancelar(self):
        self._pausa.clear()
        self._cortar()

    def _cortar(self):
        with self._candado:
            self._cancelado.set()
            cortes = list(self._cortes)
        for cortar in cortes:
            try:
                cortar()
            except Exception:
                pass  # ya se había cerrado solo

    def dormir(self, segundos):
        self._cancelado.wait(segundos)
        self.comprobar()

    @contextmanager
    def mientras(self, cortar):
        """Mientras dure el bloque, cancelar el trabajo también llama a cortar()."""
        with self._candado:
            self._cortes.append(cortar)
        try:
            self.comprobar()
            yield
        finally:
            with self._candado:
                self._cortes.remove(cortar)

    @contextmanager
    def esperando_permiso(self):
        antes = self.estado
        self.poner_estado("esperando permiso")
        try:
            with self.midiendo("esperar permiso"):
                yield
        finally:
            self.poner_estado(antes)


class Fila:
    """Deja pasar de a uno, por prioridad y orden de llegada."""

    def __init__(self):
        self._condicion = threading.Condition()
        self._esperan = []
        self._dueno = None
        self._numero = 0

    @property
    def libre(self):
        return self._dueno is None

    @contextmanager
    def turno(self, trabajo):
        with self._condicion:
            if self._dueno is trabajo:  # ya lo tenía
                propio = False
            else:
                self._numero += 1
                lugar = (trabajo.prioridad, self._numero, trabajo.id)
                self._esperan.append(lugar)
                try:
                    while self._dueno is not None or min(self._esperan) != lugar:
                        self._condicion.wait(0.1)
                        trabajo.comprobar()
                finally:
                    self._esperan.remove(lugar)
                    self._condicion.notify_all()
                self._dueno = trabajo
                propio = True
        try:
            yield
        finally:
            if propio:
                with self._condicion:
                    self._dueno = None
                    self._condicion.notify_all()


class Trabajos:
    """Lanza y sigue los trabajos. atender(trabajo) lo pone el cerebro."""

    def __init__(self, memoria, ajustes, parada, avisar):
        self._memoria, self._ajustes, self._parada = memoria, ajustes, parada
        self._avisar = avisar
        self._candado = threading.RLock()
        self._activos = {}
        self._cerrando = False
        self.atender = None
        self.preparar_charla = lambda t: None
        self.al_cerrar = lambda trabajo: None    # lo pone el aprendizaje
        self.leer_plan = lambda datos: None      # lo pone la planificación: de JSON a Plan
        self.hay_que_esperar = lambda: False     # lo pone el modo gaming: la cola se detiene
        self.al_empezar = lambda: None           # lo pone el laboratorio: deja libre el modelo
        for nombre, tipo in _COLUMNAS.items():
            memoria.columna("trabajos", nombre, tipo)
        # Solo los pendientes. Incluso con años de historial, la cola se recorre por prioridad y luego por id.
        memoria.ejecutar("CREATE INDEX IF NOT EXISTS trabajos_pendientes ON trabajos(estado, prioridad) "
                         "WHERE estado = 'en cola' OR estado = 'en pausa' OR estado = 'en curso'")
        memoria.ejecutar("CREATE INDEX IF NOT EXISTS trabajos_sin_ver ON trabajos(id) WHERE visto = 0 AND simulado = 0")
        self._despues_de_un_corte()

    def _despues_de_un_corte(self):
        """ORION se apagó a mitad de algo. Un estudio, que solo lee, vuelve a la cola; un encargo espera a que el usuario diga si sigue; lo demás queda anotado."""
        m = self._memoria
        m.ejecutar("UPDATE trabajos SET origen = 'mision', prioridad = ? WHERE origen = 'charla' AND plan IS NOT NULL AND simulado = 0 AND "
                   "(estado = 'en curso' AND usados > ? OR estado = 'en pausa' AND motivo = ?)", PRIORIDAD["mision"], _LARGO, _CIERRE)
        for f in m.filas("SELECT id, plan FROM trabajos WHERE origen = 'mision' AND (estado = 'en curso' OR estado = 'en cola' OR estado = 'en pausa' AND "
                         f"motivo IN ({', '.join('?' * len(SIGUEN_SOLAS))}))", *SIGUEN_SOLAS):
            if not _solo_espera(f["plan"]):
                m.ejecutar("UPDATE trabajos SET estado = 'en pausa', motivo = ?, visto = 0 WHERE id = ?", CORTADO, f["id"])
        suyos = f"origen IN ({', '.join('?' * len(DE_FONDO))})"
        m.ejecutar(f"UPDATE trabajos SET estado = 'en pausa', motivo = 'se cortó varias veces en el mismo lugar' "
                   f"WHERE estado = 'en curso' AND retomas >= 3 AND {suyos}", *DE_FONDO)
        m.ejecutar(f"UPDATE trabajos SET estado = 'en cola', motivo = 'se cortó y lo retomé', retomas = retomas + 1 "
                   f"WHERE estado = 'en curso' AND {suyos}", *DE_FONDO)
        m.ejecutar(f"UPDATE trabajos SET estado = 'en cola' WHERE estado = 'en pausa' AND motivo IN ({', '.join('?' * len(SIGUEN_SOLAS))})",
                   *SIGUEN_SOLAS)
        m.ejecutar("UPDATE trabajos SET estado = 'interrumpido', terminado = ?, motivo = 'ORION se cerró en ese momento' "
                   "WHERE estado = 'en curso'", ahora())

    # ---------- Empezar ----------

    @property
    def detenido(self):
        return self._parada.activa

    def lanzar(self, pedido, origen="charla", al_terminar=None, plan=None, simulado=False, permisos=(), ajeno="", **datos):
        """Empieza ya, u Ocupado. permisos: categorías que el usuario dejó dadas para esto. ajeno: si algo no lo escribió él."""
        self._puede()
        envio = datos.pop("envio", None)  # solo enlaza este pedido con los adjuntos de la ventana
        datos |= {c: v for c, v in (("ajeno", ajeno), ("permisos", ",".join(permisos))) if v}
        with self._candado:
            if len(self._ocupados()) >= self._ajustes["limites.trabajos"]:
                raise Ocupado("Ya tengo varias cosas en marcha. Espera a que termine una o cancélala.")
            reservado = not self._memoria.guarda()
            id = self._anotar(PRIVADO, origen, "en curso", None, {}, simulado=simulado) if reservado else \
                self._anotar(pedido, origen, "en curso", plan, datos, simulado=simulado)
            t = self._armar(id, pedido, origen, plan, datos)
            t.simulado, t.reservado = simulado, reservado
            if envio is not None:
                t.datos["envio"] = envio
            if origen == "charla":
                self.preparar_charla(t)
            self._activos[id] = t
        self._empezar(t, al_terminar)
        return t

    def encolar(self, pedido, origen="mision", plan=None, minutos=0, prioridad=None, **datos):
        """Lo hará por su cuenta cuando haya lugar. Devuelve su número."""
        self._puede()
        id = self._anotar(pedido, origen, "en cola", plan, datos, minutos, prioridad)
        self._avisar({"tipo": "misiones"})
        self.despachar()
        return id

    def postergar(self, pedido, motivo, plan=None, **datos):
        """Lo deja anotado sin empezarlo, hasta que alguien llame a seguir(motivo=…). Devuelve su número."""
        self._puede()
        id = self._anotar(pedido, "mision", "en pausa", plan, datos)
        self._memoria.ejecutar("UPDATE trabajos SET motivo = ? WHERE id = ?", motivo, id)
        self._avisar({"tipo": "misiones"})
        return id

    def _puede(self):
        if self._parada.activa:
            raise ValueError("ORION está detenido. Reanúdalo para seguir.")

    def _ocupados(self):
        """Los que están haciendo algo: vigilar una descarga no le quita el lugar a nadie."""
        return [t for t in self._activos.values() if t.estado != "esperando"]

    @property
    def ocupado(self):
        with self._candado:
            return bool(self._ocupados())

    def _anotar(self, pedido, origen, estado, plan, datos, minutos=0, prioridad=None, simulado=False):
        return self._memoria.ejecutar(
            "INSERT INTO trabajos(pedido, origen, estado, creado, plan, minutos, prioridad, datos, simulado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            tapar(pedido)[:4000], origen, estado, ahora(), plan.como_json() if plan else None, minutos,
            PRIORIDAD[origen] if prioridad is None else prioridad, _simples(datos), int(simulado)).lastrowid

    def _armar(self, id, pedido, origen, plan, datos):
        t, datos = Trabajo(pedido, origen, id, self._avisar), dict(datos)
        t.plan, t.al_avanzar = plan, self._guardar_avance
        t.ajeno, t.privado = datos.pop("ajeno", ""), datos.pop("privado", "")
        if "oido" in datos:  # lo que tardó en entender el audio, antes de que existiera el trabajo
            t.tiempos["escuchar"] = datos.pop("oido")
        t.previas = set(filter(None, datos.pop("permisos", "").split(",")))
        t.datos.update(datos)
        return t

    def despachar(self):
        """Pone en marcha lo que espera, por prioridad, dejando siempre un lugar libre para el usuario."""
        while True:
            with self._candado:
                f, plan = (None, None) if self._parada.activa or self._cerrando else self._proximo()
                if not f:
                    return
                t = self._activos[f["id"]] = self._armar(f["id"], f["pedido"], f["origen"], plan, json.loads(f["datos"]))
                t.prioridad, t.minutos, t.usados = f["prioridad"], f["minutos"], f["usados"]
                self._memoria.ejecutar("UPDATE trabajos SET estado = 'en curso', terminado = NULL WHERE id = ?", t.id)
            self._empezar(t)

    def _proximo(self):
        lugar = (len(self._ocupados()) < max(1, self._ajustes["limites.trabajos"] - 1)) and not self.hay_que_esperar()
        if not lugar and len(self._activos) >= 12:
            return None, None
        # Con lugar basta el primero. Sin él, un plan liviano puede adelantarse a los que necesitan el modelo.
        consulta = "SELECT * FROM trabajos WHERE estado = 'en cola'"
        if not lugar:
            consulta += " AND plan IS NOT NULL"
        consulta += " ORDER BY prioridad, id" + (" LIMIT 1" if lugar else "")
        for f in self._memoria.filas(consulta):
            plan = self.leer_plan(f["plan"]) if f["plan"] else None
            if lugar or (plan and plan.liviano and len(self._activos) < 12):
                return f, plan
        return None, None

    def _empezar(self, t, al_terminar=None):
        self.al_empezar()
        t.emitir("trabajo", pedido=t.pedido, origen=t.origen, simulado=t.simulado, solo=t.solo,
                 **{k: v for k, v in t.datos.items() if isinstance(v, (str, int, bool))})
        t.datos.pop("envio", None)
        threading.Thread(target=self._correr, args=(t, al_terminar), daemon=True, name=f"trabajo-{t.id}").start()

    def _correr(self, t, al_terminar):
        try:
            t.respuesta = self.atender(t)
            estado, t.motivo = como_termino(t)
        except EnPausa:
            estado = "en pausa"
        except Cancelado:
            estado = "cancelado"
        except Exception as e:
            estado, t.respuesta = "falló", str(e) or type(e).__name__
            t.motivo = t.respuesta
            t.emitir("error", texto=t.respuesta)
        t.pasar_a("otros")
        t.estado = estado
        with self._candado:
            self._activos.pop(t.id, None)
            self._guardar(t)
        try:
            self.al_cerrar(t)
        except Exception as e:  # aprender es un extra
            self._avisar({"tipo": "aviso_interno", "texto": f"Aprendizaje: {e}"})
        if al_terminar:
            al_terminar(t)
        t.emitir("fin", estado=estado, respuesta=t.respuesta, motivo=t.motivo, origen=t.origen, pedido=t.pedido, solo=t.solo and not t.simulado)
        if t.origen in DE_FONDO:
            self._avisar({"tipo": "misiones"})
        self.despachar()

    # ---------- Guardar ----------

    def _guardar(self, t):
        if t.origen not in DE_FONDO and not self._memoria.guarda():
            t.reservado = True  # entró en modo privado mientras tanto
        plan = t.plan or (t.si_se_corta if t.estado == "en pausa" else None)
        motivo, respuesta, plan, datos = ("", "", None, "{}") if t.reservado else (
            tapar(t.motivo)[:500], tapar(t.respuesta)[:4000], plan.como_json() if plan else None, _sus_datos(t))
        self._memoria.ejecutar(
            "UPDATE trabajos SET estado = ?, motivo = ?, terminado = ?, respuesta = ?, plan = ?, tiempos = ?, modelo = ?, "
            "velocidad = ?, herramientas = ?, habilidad = ?, rutina = ?, usados = ?, datos = ?, visto = ? WHERE id = ?",
            t.estado, motivo, None if t.estado == "en pausa" else ahora(), respuesta, plan,
            json.dumps({k: round(v, 2) for k, v in t.tiempos.items() if v >= 0.01}),
            t.uso.get("modelo"), t.uso.get("por_segundo"), " ".join(h.nombre for h in t.acciones if h.ok),
            t.datos.get("habilidad"), t.datos.get("rutina"), t.segundos(), datos, int(t.reservado or not t.solo), t.id)

    def _guardar_avance(self, t):
        if t.reservado:
            return
        plan = t.plan or t.si_se_corta
        self._memoria.ejecutar("UPDATE trabajos SET plan = ?, usados = ?, datos = ? WHERE id = ?",
                               plan.como_json() if plan else None, t.segundos(), _sus_datos(t), t.id)

    # ---------- Seguirlos ----------

    def activos(self):
        with self._candado:
            return list(self._activos.values())

    def andando(self, id):
        return any(t.id == id for t in self.activos())

    def cancelar(self, id=None):
        """Cancela uno, esté andando o esperando; o todos los que están andando si no se dice cuál."""
        elegidos = [t for t in self.activos() if id in (None, t.id)]
        for t in elegidos:
            t.cancelar()
        if id is None or elegidos:
            return len(elegidos)
        n = self._memoria.ejecutar("UPDATE trabajos SET estado = 'cancelado', terminado = ?, motivo = '' WHERE id = ? AND estado IN "
                                   "('en cola', 'en pausa')", ahora(), id).rowcount
        self._avisar({"tipo": "misiones"})
        return n

    def cerrar(self, espera=3):
        """Se cierra ORION: lo que iba por su cuenta se guarda para seguir la próxima vez, y lo demás se corta."""
        self._cerrando = True
        for t in self.activos():
            if t.origen in DE_FONDO or t.largo:
                t.pausar(_CIERRE, ya=True)
            else:
                t.cancelar()
        limite = time.monotonic() + espera
        while self.activos() and time.monotonic() < limite:
            time.sleep(0.02)

    def cancelar_charla(self):
        """Corta lo que el usuario está esperando. Lo que va por su cuenta sigue."""
        elegidos = [t for t in self.activos() if t.origen not in DE_FONDO]
        for t in elegidos:
            t.cancelar()
        return len(elegidos)

    def pausar(self, id=None, motivo="la pausaste", ya=False, livianos=True):
        """Pausa uno, o todo lo que va por su cuenta. livianos: también lo que solo espera o avisa."""
        elegidos = [t for t in self.activos() if (t.id == id if id else t.origen in DE_FONDO)
                    and (livianos or not (t.plan and t.plan.liviano))]
        for t in elegidos:
            t.pausar(motivo, ya)
        n = len(elegidos)
        if id and not elegidos:
            n = self._memoria.ejecutar("UPDATE trabajos SET estado = 'en pausa', motivo = ? WHERE id = ? AND estado = 'en cola'",
                                       motivo, id).rowcount
        self._avisar({"tipo": "misiones"})
        return n

    def seguir(self, id=None, motivo=None):
        """Devuelve a la cola lo que estaba en pausa o quedó a medias: sigue desde donde quedó."""
        self._puede()
        filas = ([self.uno(id)] if id else
                 self._memoria.filas("SELECT id FROM trabajos WHERE estado = 'en pausa' AND motivo = ?", motivo))
        if id and not filas[0]["se_puede_seguir"]:
            raise ValueError("eso no se puede retomar: pídemelo de nuevo")
        for f in filas:
            self._memoria.ejecutar("UPDATE trabajos SET estado = 'en cola', terminado = NULL, motivo = '', visto = 0 WHERE id = ?", f["id"])
        if filas:
            self._avisar({"tipo": "misiones"})
            self.despachar()
        return len(filas)

    def en_pausa(self, motivo):
        """Cuántos esperan por eso."""
        return self._memoria.filas("SELECT count(*) n FROM trabajos WHERE estado = 'en pausa' AND motivo = ?", motivo)[0]["n"]

    def valorar(self, id, valor, nota=""):
        """La opinión del usuario sobre cómo salió: 1 bien, -1 mal, 0 sin opinión."""
        if valor not in (-1, 0, 1):
            raise ValueError("esa valoración no existe")
        self._memoria.ejecutar("UPDATE trabajos SET valor = ?, nota = ? WHERE id = ?", valor, nota[:500], id)
        return self.uno(id)

    def uno(self, id):
        filas = self._memoria.filas("SELECT * FROM trabajos WHERE id = ?", id)
        if not filas:
            raise ValueError("ese trabajo no existe")
        return _para_ver(filas[0])

    def historial(self, limite=50, *origenes):
        donde = f"WHERE origen IN ({', '.join('?' * len(origenes))})" if origenes else ""
        return [_para_ver(f) for f in self._memoria.filas(
            f"SELECT *, {_DESHACIBLES} FROM trabajos {donde} ORDER BY id DESC LIMIT ?", *origenes, limite)]

    def sin_ver(self):
        """Lo último que terminó por su cuenta y el usuario todavía no vio."""
        filas = self._memoria.filas(
            "SELECT id, pedido, origen, estado, motivo, respuesta, terminado FROM trabajos WHERE visto = 0 AND simulado = 0 AND "
            "origen NOT IN ('charla', 'interno') AND (terminado IS NOT NULL OR estado = 'en pausa') AND estado != 'cancelado' "
            "ORDER BY id DESC LIMIT 20")[::-1]
        return [{**f, "cortado": f["estado"] == "en pausa" and f["motivo"] == CORTADO} for f in filas]

    def marcar_vistos(self):
        self._memoria.ejecutar("UPDATE trabajos SET visto = 1 WHERE visto = 0 AND estado NOT IN ('en curso', 'en cola')")


def _solo_espera(plan):
    """Si lo que falta es esperar algo y avisar: seguir con eso no cambia nada en la PC."""
    faltan = [p for p in json.loads(plan)["pasos"] if p.get("estado") in (None, "pendiente", "en curso", "falló", "omitido")] if plan else []
    return bool(faltan) and all(p.get("tipo") in ("esperar", "decir") for p in faltan)


def _simples(datos):
    return json.dumps(tapar({k: v for k, v in datos.items() if isinstance(v, (str, int, float, bool))}), ensure_ascii=False)


def _sus_datos(t):
    """Lo que tiene que sobrevivir a una pausa, también de dónde leyó y qué tenía permitido."""
    propios = {"ajeno": t.ajeno, "privado": t.privado, "permisos": ",".join(sorted(t.previas))}
    return _simples({**t.datos, **{c: v for c, v in propios.items() if v}})


def _para_ver(f):
    f["plan"], f["tiempos"] = json.loads(f["plan"] or "null"), json.loads(f["tiempos"] or "{}")
    f["apuntes"] = json.loads(f.pop("datos") or "{}").get("apuntes", "")
    f["se_puede_seguir"] = f["estado"] == "en pausa" or (
        f["estado"] in ("interrumpido", "cancelado", "parcial", "bloqueado") and bool(f["plan"]))
    return f
