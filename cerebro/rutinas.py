"""Rutinas: órdenes que el usuario arma sin programar. Salen con una frase, a una hora o cuando pasa algo en la PC.

Los permisos que una rutina trae dados los marca el usuario en el editor, y valen solo mientras dura esa rutina.
"""

import json
import re
import time
from datetime import datetime

from cerebro import condiciones, decision
from cerebro.habilidades import asdict_corto
from cerebro.planificacion import Plan, revisar_pasos
from cerebro.trabajos import PEDIDA, Ocupado
from fechas import DIAS, en_palabras
from herramientas import base, titulo
from herramientas.base import servicios
from memoria import ahora, normal, parecido
from seguridad.permisos import CATEGORIAS, PREGUNTAR
from windows import carpetas

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS rutinas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, frases TEXT NOT NULL, pasos TEXT NOT NULL, cuando TEXT NOT NULL,
  permisos TEXT NOT NULL, activa INTEGER NOT NULL DEFAULT 1, agendada TEXT NOT NULL DEFAULT '', ultima TEXT NOT NULL DEFAULT '',
  veces INTEGER NOT NULL DEFAULT 0, aviso TEXT NOT NULL DEFAULT '', creada TEXT NOT NULL, cambiada TEXT NOT NULL);
"""
_JSON = ("frases", "pasos", "cuando", "permisos")
_TARDE = 15 * 60          # pasado esto, la PC estaba apagada: no se hace a destiempo
_ESPERA_JUEGO = 2 * 3600  # si estaba jugando, se hace al terminar

# evento: (cómo se lee, qué hay que completar)
EVENTOS = {
    "inicio": ("al abrirse ORION", ""),
    "programa_abierto": ("cuando se abra un programa", "Programa, por ejemplo OBS Studio"),
    "programa_cerrado": ("cuando se cierre un programa", "Programa, por ejemplo Steam"),
    "gaming_empieza": ("cuando empieces a jugar o transmitir", ""),
    "gaming_termina": ("cuando termines de jugar o transmitir", ""),
    "archivo_nuevo": ("cuando llegue un archivo a una carpeta", "Carpeta, por ejemplo Descargas"),
    "vuelvo": ("cuando vuelvas a usar la PC", "Minutos que estuviste sin usarla, desde 5"),
    "disco_con_poco_lugar": ("cuando quede poco lugar en un disco", "Unidad y GB, como C: 20"),
}
_HUECO = re.compile(r"\{([a-záéíóúñ]{2,20})\}")
_CORTESIA = r"(?:(?:(?:ori[oó]n|jarvis)|che|hey|oye|ey|por favor|porfa)[\s,:]+)*"
_POR_NOMBRE = re.compile(rf"{_CORTESIA}(?:(?:ejecuta|corre|lanza|inicia|hace|haz|pone|pon|activa|empeza|empieza|arranca|abri|abre)(?:r|me)? )?"
                         r"(?:la |mi )?rutina (?:de |del |para )?(.+?)(?: por favor)?")


class Rutinas:
    def __init__(self, memoria, trabajos, gaming, avisar):
        self._m, self._trabajos, self._gaming, self._avisar = memoria, trabajos, gaming, avisar
        memoria.crear(_ESQUEMA)
        self._antes = {}      # (rutina, evento, valor): cómo estaba la última vez que se miró
        self._esperan = []    # las que ya les tocaba y no pudieron salir
        self._primera = True
        self.hay_que_esperar = lambda: False  # lo pone el modo enseñanza: que nadie más mueva las ventanas

    # ---------- Guardarlas ----------

    def lista(self):
        return [_leida(f) for f in self._m.filas("SELECT * FROM rutinas ORDER BY nombre COLLATE NOCASE")]

    def una(self, id):
        filas = self._m.filas("SELECT * FROM rutinas WHERE id = ?", id)
        if not filas:
            raise ValueError("esa rutina no existe")
        return _leida(filas[0])

    def guardar(self, datos, id=None):
        """Crea o cambia una. ValueError si algo no se podría hacer. Devuelve su número."""
        if id:
            self.una(id)
        # La hora de hoy que ya pasó no cuenta como perdida.
        d = {**self._revisada(datos, id), "agendada": ahora(), "cambiada": ahora(), "aviso": ""}
        fila = {c: json.dumps(v, ensure_ascii=False) if c in _JSON else v for c, v in d.items()}
        if id:
            self._m.ejecutar(f"UPDATE rutinas SET {', '.join(f'{c} = ?' for c in fila)} WHERE id = ?", *fila.values(), id)
        else:
            fila["creada"] = ahora()
            id = self._m.ejecutar(f"INSERT INTO rutinas({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})",
                                  *fila.values()).lastrowid
        self._avisar({"tipo": "rutinas"})
        return id

    def _revisada(self, d, id):
        nombre = " ".join(str(d.get("nombre") or "").split())[:80]
        if not nombre:
            raise ValueError("falta el nombre")
        otras = [r for r in self.lista() if r["id"] != id]
        if any(normal(r["nombre"]) == normal(nombre) for r in otras):
            raise ValueError(f"ya hay una rutina llamada «{nombre}»")
        frases = list(dict.fromkeys(" ".join(str(f).split())[:80] for f in d.get("frases") or [] if str(f).strip()))[:8]
        for f in frases:
            _frase_libre(f, otras)
        cuando = _revisar_cuando(d.get("cuando") or {})
        pasos = [asdict_corto(p) for p in revisar_pasos(d.get("pasos"))]
        sabidos = set.intersection(*(set(_HUECO.findall(f)) for f in frases)) if frases else set()
        faltan = set(_HUECO.findall(json.dumps(pasos, ensure_ascii=False))) - sabidos
        if cuando.get("evento") == "archivo_nuevo":
            faltan -= {"archivo"}
        if faltan:
            raise ValueError(f"los pasos usan {{{sorted(faltan)[0]}}}, y no todas las frases lo dicen")
        permisos = list(dict.fromkeys(d.get("permisos") or []))
        if any(c not in CATEGORIAS or CATEGORIAS[c].siempre_pregunta or CATEGORIAS[c].oculta for c in permisos):
            raise ValueError("ese permiso se confirma cada vez: no se puede dejar dado")
        return {"nombre": nombre, "frases": frases, "pasos": pasos, "cuando": cuando, "permisos": permisos}

    def activar(self, id, activa):
        self.una(id)
        self._poner(id, activa=int(bool(activa)), agendada=ahora(), aviso="")
        self._avisar({"tipo": "rutinas"})

    def borrar(self, id):
        self.una(id)
        self._m.ejecutar("DELETE FROM rutinas WHERE id = ?", id)
        self._avisar({"tipo": "rutinas"})

    def _poner(self, id, **campos):
        self._m.ejecutar(f"UPDATE rutinas SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?", *campos.values(), id)

    # ---------- Lanzarlas ----------

    def por_frase(self, texto):
        """(rutina, lo que se dijo en sus huecos) si el pedido es una de sus frases o la nombra. Si no, None."""
        dicho = texto.strip(" .!¡¿?")
        activas = [r for r in self.lista() if r["activa"]]
        # Primero las más exactas: «estudiá {tema}» también encaja con «estudiá {tema} y después explicámelo».
        for f, r in sorted(((f, r) for r in activas for f in r["frases"]), key=lambda x: -len(_HUECO.sub("", x[0]))):
            m = _patron(f).fullmatch(dicho)
            if m:
                return r, m.groupdict()
        m = _POR_NOMBRE.fullmatch(normal(dicho))
        return next(((r, {}) for r in activas if m and (normal(r["nombre"]) == m[1] or parecido(r["nombre"], m[1]) >= 0.8)), None)

    def por_nombre(self, nombre):
        hallada = self.por_frase(nombre) or self.por_frase(f"rutina {nombre}")
        if not hallada:
            raise ValueError(f"no hay una rutina «{nombre}». Hay: {', '.join(r['nombre'] for r in self.lista()) or 'ninguna'}")
        return hallada

    def lanzar(self, id, por=PEDIDA, simulado=False, ajeno="", dichos=None, al_terminar=None, **datos):
        """La pone en marcha. dichos: con qué se completan los huecos de sus pasos. Devuelve el trabajo."""
        r = self.una(id)
        pasos = _completar(r["pasos"], dichos or {})
        falta = _HUECO.search(json.dumps(pasos, ensure_ascii=False))
        if falta:
            raise ValueError(f"falta {falta[0]}: lánzala con una de sus frases")
        t = self._trabajos.lanzar(r["nombre"], "rutina", al_terminar, _como_plan(r["nombre"], pasos), simulado, r["permisos"], ajeno,
                                  rutina=id, por=por, **datos)
        if not simulado:
            self._poner(id, ultima=ahora(), veces=r["veces"] + 1, aviso="")
        return t

    def probar(self, datos, id=None):
        """Simula la que está en el editor, sin guardarla ni tocar nada."""
        d = self._revisada(datos, id)
        ejemplos = {h: f"({h})" for h in _HUECO.findall(json.dumps(d["pasos"], ensure_ascii=False))}
        return self._trabajos.lanzar(d["nombre"], "rutina", None, _como_plan(d["nombre"], _completar(d["pasos"], ejemplos)), True,
                                     d["permisos"], por=PEDIDA)

    # ---------- Cuándo salen solas ----------

    def revisar(self, volvio=0, a=None):
        """Se llama cada pocos segundos. volvio: minutos que el usuario estuvo afuera, si acaba de volver."""
        a = a or datetime.now()
        if self._trabajos.detenido:
            self._esperan.clear()  # lo que pasó mientras estaba detenido no se hace después
            return
        if self.hay_que_esperar():
            return
        for r in self.lista():
            if r["activa"] and r["cuando"]:
                try:
                    for dichos in self._toca(r, a, volvio):
                        self._esperan.append({"id": r["id"], "desde": time.monotonic(), "dichos": dichos})
                except (ValueError, OSError) as e:
                    self._poner(r["id"], aviso=f"No la puedo vigilar: {e}")
        self._primera = False
        self._esperan = [x for x in self._esperan if self._sigue_esperando(x)]

    def _toca(self, r, a, volvio):
        """Una entrada por cada vez que hay que lanzarla ahora, con lo que completa sus huecos."""
        c = r["cuando"]
        if "hora" in c:
            momento = datetime.combine(a.date(), datetime.strptime(c["hora"], "%H:%M").time()).isoformat(timespec="seconds")
            if a.weekday() not in c["dias"] or a.isoformat() < momento or r["agendada"] >= momento:
                return []
            self._poner(r["id"], agendada=momento)
            if (a - datetime.fromisoformat(momento)).total_seconds() > _TARDE:
                self._poner(r["id"], aviso=f"No se hizo {en_palabras(momento)}: la PC estaba apagada o ORION detenido")
                return []
            return [{}]
        evento, valor = c["evento"], c.get("valor", "")
        reciente = r["ultima"] and (a - datetime.fromisoformat(r["ultima"])).total_seconds() < c["cada"] * 60
        if evento == "inicio":
            return [{}] * (self._primera and not reciente)
        if evento == "vuelvo":
            return [{}] * (volvio >= float(valor) and not reciente)
        clave, ve = (r["id"], evento, valor), self._mirar(evento, valor)
        antes = self._antes.get(clave)
        if ve is None:
            return []  # no se pudo mirar: ni cambió ni sigue igual
        self._antes[clave] = ve
        if antes is None or reciente:
            return []  # la primera mirada solo anota cómo está todo
        if evento == "archivo_nuevo":
            return [{"archivo": f"{valor}/{nombre}"} for nombre in sorted(ve - antes)[:5]]
        return [{}] * (ve and not antes)

    def _mirar(self, evento, valor):
        if evento.startswith("gaming_"):
            return self._gaming.activo == (evento == "gaming_empieza")
        if evento == "archivo_nuevo":
            return {p.name for p in _carpeta(valor).iterdir()
                    if p.is_file() and not p.name.lower().endswith(condiciones.A_MEDIAS) and p.stat().st_size}
        return condiciones.se_cumple(evento, valor)[0]

    def _sigue_esperando(self, x):
        """La lanza, o dice que todavía no se puede."""
        try:
            r = self.una(x["id"])
        except ValueError:
            return False  # la borraron
        c, espero = r["cuando"], time.monotonic() - x["desde"]
        juega = self._gaming.activo and not c.get("en_juego") and not c.get("evento", "").startswith("gaming_")
        if espero > (_ESPERA_JUEGO if juega else _TARDE):
            self._poner(x["id"], aviso=f"No se hizo {en_palabras(datetime.now())}: " + ("estabas jugando" if juega else "había mucho en marcha"))
            return False
        if juega:
            return True
        try:
            # El nombre de un archivo que llegó de afuera no lo escribió el usuario.
            self.lanzar(x["id"], por_que(r), ajeno="el nombre de un archivo nuevo" if x["dichos"] else "", dichos=x["dichos"])
        except Ocupado:
            return True
        except ValueError as e:
            self._poner(x["id"], aviso=f"No se pudo lanzar: {e}")
        return False


# ---------- Detalles ----------

def _como_plan(nombre, pasos):
    return Plan(nombre, revisar_pasos(pasos), fijo=True)


def _leida(f):
    return {**f, **{c: json.loads(f[c]) for c in _JSON}}


def por_que(r):
    """Cuándo sale, en palabras. '' si es solo con sus frases."""
    c = r["cuando"]
    if not c:
        return ""
    if "hora" in c:
        dias = c["dias"]
        cuales = ("todos los días" if len(dias) == 7 else "de lunes a viernes" if dias == [0, 1, 2, 3, 4] else
                  "los " + ", ".join(DIAS[d] for d in dias))
        return f"{cuales} a las {c['hora']}"
    return EVENTOS[c["evento"]][0] + (f" ({c['valor']})" if c.get("valor") else "")


def _frase_libre(f, otras):
    if len(_HUECO.sub("", f).strip()) < 3:
        raise ValueError(f"la frase «{f}» es demasiado corta")
    if decision.es_parar(f) or decision.si_o_no(f) is not None:
        raise ValueError(f"«{f}» ya sirve para detenerme o para confirmar")
    directa = decision.rapida(f)
    if directa and directa[0] != "modo_gaming":
        raise ValueError(f"«{f}» ya hace otra cosa")
    de_otra = next((r["nombre"] for r in otras if normal(f) in map(normal, r["frases"])), None)
    if de_otra:
        raise ValueError(f"«{f}» ya lanza la rutina «{de_otra}»")


def _revisar_cuando(c):
    if not c:
        return {}
    limpio = {"en_juego": c.get("en_juego") is True}
    if c.get("hora"):
        m = re.fullmatch(r"([01]?\d|2[0-3])[:.]([0-5]\d)", str(c["hora"]).strip())
        dias = sorted({d for d in c.get("dias") or range(7) if d in range(7)})
        if not m or not dias:
            raise ValueError("la hora va así: 08:30, con al menos un día")
        return {**limpio, "hora": f"{int(m[1]):02}:{m[2]}", "dias": dias}
    evento, valor = c.get("evento"), str(c.get("valor") or "").strip()[:200]
    if evento not in EVENTOS:
        raise ValueError("ese evento no existe")
    if EVENTOS[evento][1] and not valor:
        raise ValueError(f"falta completar cuándo sale. {EVENTOS[evento][1]}")
    if evento == "vuelvo" and not (valor.isdigit() and 5 <= int(valor) <= 1440):
        raise ValueError("los minutos van de 5 a 1440")
    if evento == "archivo_nuevo":
        _carpeta(valor)
    elif evento in condiciones.CONDICIONES:
        condiciones.se_cumple(evento, valor)  # avisa si está mal escrito
    cada = c.get("cada", 0 if evento == "archivo_nuevo" else 10)
    if type(cada) is not int or not 0 <= cada <= 1440:
        raise ValueError("el descanso entre una vez y otra va de 0 a 1440 minutos")
    return {**limpio, "evento": evento, "cada": cada, **({"valor": valor} if EVENTOS[evento][1] else {})}


def _carpeta(valor):
    ruta = carpetas.ubicar(valor, carpetas.autorizadas(servicios.ajustes["carpetas"]))
    if not ruta.is_dir():
        raise ValueError(f"«{valor}» no es una carpeta")
    return ruta


_TILDES = {"a": "[aáàä]", "e": "[eéèë]", "i": "[iíìï]", "o": "[oóòö]", "u": "[uúùü]", "n": "[nñ]"}


def _patron(frase):
    """La frase, sin importar tildes ni mayúsculas, con sus huecos y las cortesías de siempre."""
    partes = []
    for n, x in enumerate(_HUECO.split(frase)):
        if n % 2:
            partes.append(f"(?P<{normal(x)}>.{{2,300}}?)")
        else:
            partes.append("".join(_TILDES.get(c) or (r"[\s,]+" if c == " " else re.escape(c)) for c in " ".join(normal(f"|{x}|").split()))
                          .replace(re.escape("|"), ""))
    return re.compile(rf"{_CORTESIA}{''.join(partes)}(?:[\s,]+(?:por favor|porfa|gracias|(?:ori[oó]n|jarvis)))*", re.IGNORECASE)


def _completar(x, dichos):
    if isinstance(x, dict):
        return {c: _completar(v, dichos) for c, v in x.items()}
    if isinstance(x, list):
        return [_completar(v, dichos) for v in x]
    if not isinstance(x, str):
        return x
    return _HUECO.sub(lambda m: dichos.get(normal(m[1]), m[0]), x)


# ---------- Para el editor ----------

# Lo que se ofrece al armar una rutina, en las palabras de quien la usa.
ACCIONES = ("abrir_programa", "cerrar_programa", "acomodar_ventana", "abrir_web", "reproducir", "abrir_archivo", "usar_control", "presionar_teclas",
            "escribir_texto", "poner_volumen", "control_multimedia", "modo_gaming", "controlar_dispositivo", "agregar_tarea", "guardar_nota",
            "crear_recordatorio", "ordenar_carpeta", "organizar_archivos", "crear_carpeta", "estudiar", "investigar", "clima", "ver_equipo",
            "energia", "cambiar_windows", "guardar_captura", "ejecutar_comando")


def catalogo():
    """Todo lo que el editor necesita para mostrar cada paso con sus campos."""
    acciones = [{"nombre": h.nombre, "titulo": titulo(h), "detalle": h.descripcion,
                 "campos": {n: {**c.esquema(), "opcional": c.opcional} for n, c in h.campos.items()},
                 "permiso": h.categoria if isinstance(h.categoria, str) else ""}
                for h in base.disponibles() if h.nombre in ACCIONES or h.nombre.startswith(("ext_", "mia_"))]
    acciones.sort(key=lambda a: ACCIONES.index(a["nombre"]) if a["nombre"] in ACCIONES else 99)
    return {"acciones": acciones, "eventos": {n: {"titulo": t, "falta": f} for n, (t, f) in EVENTOS.items()},
            "condiciones": {n: {"titulo": c[0], "falta": c[1]} for n, c in condiciones.CONDICIONES.items()},
            "permisos": [{"categoria": n, "titulo": c.titulo, "detalle": c.detalle} for n, c in CATEGORIAS.items()
                         if servicios.permisos.nivel(n) == PREGUNTAR and not c.siempre_pregunta and not c.oculta],
            "plantillas": PLANTILLAS}


def _hace(herramienta, seguir=False, **argumentos):
    return {"tipo": "accion", "herramienta": herramienta, "argumentos": argumentos, "seguir": seguir}


def _dice(texto):
    return {"tipo": "decir", "que": texto}


PLANTILLAS = [
    {"nombre": "Modo gaming", "frases": ["modo gaming", "a jugar"], "pasos": [
        _hace("modo_gaming", modo="activar"), _hace("cerrar_programa", True, programa="Google Chrome"),
        _hace("poner_volumen", True, porcentaje=60), _dice("Listo el modo gaming. A jugar.")], "cuando": {}, "permisos": ["cerrar"]},
    {"nombre": "Preparar mi directo", "frases": ["prepará mi directo", "voy a transmitir"], "pasos": [
        _hace("abrir_programa", True, nombre="OBS Studio"), _hace("abrir_programa", True, nombre="Discord"),
        _hace("acomodar_ventana", True, ventana="OBS Studio", accion="izquierda", monitor=2),
        _hace("acomodar_ventana", True, ventana="Discord", accion="derecha", monitor=2),
        _hace("modo_gaming", modo="activar"), _dice("Todo listo para el directo.")], "cuando": {}, "permisos": []},
    {"nombre": "Preparar mi entorno de programación", "frases": ["prepará mi entorno de programación", "a programar"], "pasos": [
        _hace("abrir_programa", True, nombre="Visual Studio Code"), _hace("abrir_web", True, url="https://github.com"),
        _hace("acomodar_ventana", True, ventana="Visual Studio Code", accion="maximizar", monitor=1),
        _dice("Tu entorno está listo.")], "cuando": {}, "permisos": []},
    {"nombre": "Estudiar un tema", "frases": ["estudiá {tema}", "estudiá {tema} y después explicámelo"], "pasos": [
        _hace("estudiar", tema="{tema}", minutos=20)], "cuando": {}, "permisos": []},
    {"nombre": "Avisar cuando termine de compilar", "frases": ["avisame cuando termine de compilar"], "pasos": [
        {"tipo": "esperar", "argumentos": {"condicion": "programa_quieto", "valor": "devenv.exe", "minutos": 180}},
        _dice("Visual Studio ya no tiene actividad. Fíjate si compiló bien.")], "cuando": {}, "permisos": []},
    {"nombre": "Buenos días", "frases": ["buenos días"], "pasos": [
        {"tipo": "pedido", "que": "Dime el clima de hoy, mis tareas pendientes y lo próximo de mi agenda"}],
     "cuando": {"hora": "08:30", "dias": [0, 1, 2, 3, 4]}, "permisos": []},
    {"nombre": "Buenas noches", "frases": ["buenas noches"], "pasos": [
        {"tipo": "pedido", "que": "Dime qué tareas me quedaron pendientes y qué tengo mañana"},
        _hace("poner_volumen", True, porcentaje=15)], "cuando": {}, "permisos": []},
]
