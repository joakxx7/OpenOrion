"""El cuaderno: todo lo que ORION aprende y lo que se habla, también en archivos que el usuario puede abrir y leer.

Está en «Lo que aprendí», adentro de la carpeta de los datos. Es una copia de lo que hay en la base y nada más: ORION no la lee, así que lo que diga un
archivo de ahí no es una orden ni cambia lo que recuerda. Lo que no llega a la base, como lo dicho en modo privado, tampoco llega acá.

cambia algo en la base → un disparador anota qué, solo con su número → un hilo aparte reescribe ese archivo, o lo borra si eso ya no está

Lo anotado queda en la base hasta que el archivo está escrito: si se corta la luz o el disco falla, se hace después. De quién es cada archivo lo dice su
última línea, y no la base: si no, el título de algo borrado seguiría estando en la copia de respaldo.
"""

import json
import logging
import os
import re
import sqlite3
import threading
import time
import unicodedata
from datetime import datetime

from cerebro.correcciones import Correcciones
from cerebro.rutinas import por_que
from fechas import MESES
from memoria import tapar
from windows import credenciales

CARPETA = "Lo que aprendí"
FORMATO = 1            # si cambia cómo se escriben, los que ya están se hacen de nuevo
_AL_ABRIR = 20         # segundos que espera al empezar: ahí la PC ya tiene bastante que hacer
_REPASO = 600          # cada cuánto se fija si falta alguno
_REINTENTO = 15, 300   # después de una falla, cuánto espera la primera vez y cuánto como mucho
_LARGO = 80            # letras de un nombre
_PIE = re.compile(rb"\[(\w+) ([\w-]+), formato (\d+)\]\s*$")
_RESERVADO = re.compile(r"(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])\s*(?:\..*)?", re.IGNORECASE)
_DE_LA_RED = re.compile(r"internet$|lo que ya investigué en internet|la página |el video ")
_COLA = "CREATE TABLE IF NOT EXISTS cuaderno (que TEXT NOT NULL, clave TEXT NOT NULL, vez INTEGER NOT NULL DEFAULT 1, PRIMARY KEY (que, clave)) WITHOUT ROWID;"

# tabla: (qué columnas importan, [(qué archivo hay que rehacer, cuál)]). {f} es la fila de antes o la de después.
_MIRA = {
    "recuerdos": ("texto, tipo, confirmado, origen, proyecto", [("ti", "CASE WHEN {f}.proyecto IS NULL THEN 'todo' END"), ("proyecto", "{f}.proyecto")]),
    "mensajes": ("momento, rol, texto", [("charla", "substr({f}.momento, 1, 10)")]),
    "agenda": ("tipo, texto, cuando, repetir, estado, lista", [("agenda", "'todo'")]),
    "investigaciones": ("tema, estado, informe", [("estudio", "{f}.id")]),
    "habilidades": ("nombre, cuando, pasos, requisitos, riesgos, comprobar, fuentes, origen, estado, bien, mal, motivo", [("habilidad", "{f}.id")]),
    "rutinas": ("nombre, frases, pasos, cuando, activa", [("rutina", "{f}.id")]),
    "proyectos": ("nombre, carpeta, descripcion, estado", [("proyecto", "{f}.id")]),
    "proyectos_notas": ("momento, texto", [("proyecto", "{f}.proyecto")]),
    "trabajos": ("valor, nota, pedido, terminado, respuesta, datos", [  # los datos dicen si para contestar leyó algo de internet
        ("correcciones", "CASE WHEN {f}.valor = -1 THEN 'todo' END"), ("charla", "CASE WHEN {f}.datos LIKE '%\"ajeno\": %' THEN substr({f}.terminado, 1, 10) END")]),
}
# Los que tienen que estar, para notar cuál falta. Los que son uno solo se comparan siempre.
_ESTAN = {"charla": ("mensajes", "SELECT DISTINCT substr(momento, 1, 10) FROM mensajes"), "habilidad": ("habilidades", "SELECT id FROM habilidades"),
          "estudio": ("investigaciones", "SELECT id FROM investigaciones WHERE estado = 'terminada' OR tipo = 'estudio'"),
          "rutina": ("rutinas", "SELECT id FROM rutinas"), "proyecto": ("proyectos", "SELECT id FROM proyectos")}
_UNICOS = {"leeme": None, "ti": "recuerdos", "agenda": "agenda", "correcciones": "trabajos"}

_TIPOS = {"preferencia": "Lo que prefieres", "persona": "Personas", "correccion": "Cómo quieres que haga las cosas", "dato": "Datos", "proyecto": "Proyectos",
          "programa": "Programas", "leccion": "Lo que aprendí a los golpes"}
_AGENDA = {"nota": "Notas", "tarea": "Tareas", "recordatorio": "Recordatorios", "programada": "Lo que voy a hacer a su hora", "fecha": "Fechas"}
_LEEME = f"""# {CARPETA}

Aquí dejo por escrito lo que me dices y lo que voy aprendiendo, para que lo puedas leer cuando quieras. Lo mantengo al día yo solo.

- **Sobre ti**: lo que sé de ti, y de dónde lo saqué.
- **Notas y pendientes**: lo que me pediste anotar o recordarte.
- **Lo que me corregiste**: lo que me dijiste que hice mal.
- **Charlas**: lo que hablamos, un archivo por día.
- **Estudios**: lo que averigüé en internet, con los enlaces de donde salió. Puede tener errores.
- **Habilidades** y **Rutinas**: lo que aprendí a hacer, paso por paso.
- **Proyectos**: lo que sé de cada uno de tus proyectos.

Una carpeta o un archivo de estos aparece recién cuando hay algo para poner.

## Cómo se abren

Son archivos de texto que terminan en «.md». Si Windows pregunta con qué abrirlos, elige el Bloc de notas.

## Si borras o cambias algo aquí

Esto es una copia para leer. **Borrar un archivo de aquí no borra lo que recuerdo**: lo vuelvo a crear. Y si cambias uno, no me entero, y lo que \
escribiste se puede perder. Para guardar tus propias anotaciones, usa otra carpeta.

Para que me olvide de algo, usa **Memoria** en mi ventana: ahí se borra de verdad, y al rato también desaparece de aquí. Las charlas se borran solas \
cuando pasan los días que elegiste en Ajustes.

## Lo que no vas a encontrar

Lo que hablamos en modo privado no se escribe en ningún lado. Las contraseñas, las claves y los números de tarjeta quedan tapados con «•••». A veces tapo \
de más, sobre todo en los estudios de programación."""


def nombre_de_archivo(texto, largo=_LARGO):
    """Ese título, como Windows lo acepta en un nombre."""
    texto = "".join(" " if c in '<>:"/\\|?*' or unicodedata.category(c)[0] in "CZ" else c for c in unicodedata.normalize("NFC", texto))
    texto = " ".join(texto.split()).strip(" .")
    if len(texto) > largo:
        texto = (texto[:largo].rsplit(" ", 1)[0] if " " in texto[largo // 2:largo] else texto[:largo]).strip(" .")
    return f"Sobre {texto}" if _RESERVADO.fullmatch(texto) else texto or "Sin título"


class Cuaderno:
    def __init__(self, memoria, carpeta):
        """Se crea después que los demás módulos: mira las tablas que ellos ya hicieron."""
        self._m, self.lugar, self.ocupado = memoria, carpeta / CARPETA, lambda: False  # ocupado lo pone el arranque: ahí va más despacio
        self._candado, self._cortar, self._hilo = threading.Lock(), threading.Event(), None
        self._archivos = None                           # {(qué, cuál): dónde está}. None: todavía no se miró
        self._proxima, self._repaso = time.monotonic() + _AL_ABRIR, 0
        self._fallas, self._fallaron = 0, set()
        hay = {t: {c["name"] for c in memoria.filas(f"PRAGMA table_info({t})")} for t in _MIRA}
        self._hay = {t for t, columnas in hay.items() if columnas.issuperset(_MIRA[t][0].split(", "))}
        memoria.crear(_COLA + "".join(_disparadores(t) for t in self._hay))

    # ---------- Cuándo ----------

    def revisar(self):
        """Cada pocos segundos: si hay algo para escribir, lo hace en otro hilo. Que el disco tarde no demora a nadie."""
        if time.monotonic() < self._proxima or self._hilo and self._hilo.is_alive() or self._cortar.is_set():
            return
        if time.monotonic() >= self._repaso or self._pendientes():
            self._hilo = threading.Thread(target=self._trabajar, daemon=True, name="cuaderno")
            self._hilo.start()

    def _trabajar(self):
        try:
            self.ponerse_al_dia()
        except sqlite3.Error:  # se cerró ORION en el medio: lo que falta quedó anotado
            self._proxima = time.monotonic() + _REINTENTO[1]

    def cerrar(self):
        """Al salir: lo que se haya borrado recién no puede quedar a la vista hasta la próxima vez."""
        self._cortar.set()
        if self._hilo:
            self._hilo.join(3)
        try:
            if self._pendientes():
                self.ponerse_al_dia(1.5)
        except sqlite3.Error:
            pass

    def ponerse_al_dia(self, segundos=None):
        """Escribe lo que falte. segundos: apurado, y hasta cuándo. Devuelve cuántos archivos cambiaron."""
        if not self._candado.acquire(timeout=segundos or -1):
            return 0
        try:
            return self._al_dia(segundos)
        finally:
            self._candado.release()

    def _al_dia(self, segundos):
        fin, cambiaron, bien, probados = time.monotonic() + (segundos or 0), 0, True, set()
        try:
            self._mirar_el_disco()
        except OSError as e:
            return self._fallo("la carpeta", e, 0)
        while tanda := [p for p in self._pendientes() if tuple(p.values()) not in probados][:20]:  # de a pocos: lo que se borre mientras tanto va primero
            for p in tanda:
                probados.add(tuple(p.values()))
                cual = p["que"], p["clave"]
                try:
                    cambio = self._rehacer(*cual)
                    self._m.ejecutar("DELETE FROM cuaderno WHERE que = ? AND clave = ? AND vez = ?", *p.values())  # si cambió mientras tanto, sigue anotado
                    self._fallaron.discard(cual)
                    cambiaron += cambio
                except sqlite3.Error:
                    raise
                except Exception as e:  # uno que no se puede escribir, porque está abierto en otro programa, no frena a los demás
                    self._fallaron.add(cual)
                    bien, falla = False, (p["que"], e)
                if segundos and time.monotonic() > fin:
                    return cambiaron
                if not segundos and self._cortar.wait(0.2 if self.ocupado() else 0.01):
                    return cambiaron
        if not bien:
            return self._fallo(*falla, cambiaron)
        self._fallas = 0
        return cambiaron

    def _fallo(self, que, e, cambiaron):
        """Queda anotado en el registro una vez, sin el nombre del archivo, que dice de qué se habló; y se vuelve a probar, cada vez más espaciado."""
        if not self._fallas:
            logging.warning("No pude escribir en «%s» (%s): %s. Lo intento más tarde", CARPETA, que, getattr(e, "strerror", None) or type(e).__name__)
        self._fallas += 1
        self._proxima = time.monotonic() + min(_REINTENTO[1], _REINTENTO[0] * 2 ** min(self._fallas - 1, 10))
        return cambiaron

    # ---------- Qué falta ----------

    def _pendientes(self):
        """Primero lo que ya tiene archivo, porque puede ser algo que se borró; al final, lo que recién falló."""
        filas = self._m.filas("SELECT que, clave, vez FROM cuaderno")
        return sorted(filas, key=lambda f: ((c := (f["que"], f["clave"])) in self._fallaron, c not in (self._archivos or ())))

    def _anotar(self, cuales):
        for que, clave in cuales:
            self._m.ejecutar("INSERT OR IGNORE INTO cuaderno(que, clave) VALUES (?, ?)", que, str(clave))

    def _mirar_el_disco(self):
        """La primera vez, qué archivos hay y de qué son. Cada tanto, si falta alguno: es también como se escribe todo al estrenarlo."""
        if self._archivos is None:
            if not self._m.meta("cuaderno"):  # una base nueva con archivos de otra: si se perdió la memoria, son lo único que queda
                if self.lugar.is_dir() and any(self.lugar.iterdir()):
                    self.lugar.rename(_libre(self.lugar.with_name(f"{CARPETA} (de antes)")))
                self._m.meta("cuaderno", True)
            self.lugar.mkdir(parents=True, exist_ok=True)
            self._temporal.unlink(missing_ok=True)
            archivos, viejos = {}, []
            for p in sorted(self.lugar.rglob("*.md"), key=lambda p: (len(p.name), p.name)):  # de una copia que haya hecho el usuario, el que vale es el de nombre corto
                pie = _PIE.search(_final(p))
                if pie and (cual := (pie[1].decode(), pie[2].decode())) not in archivos:
                    archivos[cual] = p
                    viejos += [cual] * (int(pie[3]) != FORMATO)
            self._anotar(viejos)
            self._archivos, self._repaso = archivos, 0
        if time.monotonic() < self._repaso:
            return
        for cual in [c for c, p in self._archivos.items() if not p.is_file()]:
            del self._archivos[cual]
        self._anotar((que, "todo") for que, tabla in _UNICOS.items() if not tabla or tabla in self._hay)
        for que, (tabla, sql) in _ESTAN.items():
            if tabla in self._hay:
                self._anotar((que, clave) for f in self._m.filas(sql) for clave in f.values() if (que, str(clave)) not in self._archivos)
        self._repaso = time.monotonic() + _REPASO

    # ---------- Los archivos ----------

    @property
    def _temporal(self):
        return self.lugar / "escribiendo.tmp"

    def _rehacer(self, que, clave):
        """Deja ese archivo como está ahora la base. Devuelve si lo cambió."""
        cual, hecho = (que, clave), getattr(self, "_" + que)(clave)
        estaba = self._archivos.get(cual)
        carpeta, nombre, filas = hecho or ("", "", ())
        if hecho:
            nombre = nombre_de_archivo(tapar(nombre), max(20, min(_LARGO, 225 - len(str(self.lugar)) - len(carpeta))))
        if estaba and not (hecho and estaba.parent == self.lugar / carpeta and re.fullmatch(rf"{re.escape(nombre)}(?: \(\d+\))?", estaba.stem)):
            estaba.unlink(missing_ok=True)  # ya no está, o ahora se llama distinto
            del self._archivos[cual]
            _sin_vacias(estaba.parent, self.lugar)
        if not hecho:
            return bool(estaba)
        destino = self._archivos.get(cual) or _libre(self.lugar / carpeta / f"{nombre}.md")
        crudo = _en_papel(filas, f"[{que} {clave}, formato {FORMATO}]").encode("utf-8", "replace")
        if cual in self._archivos and destino.is_file() and destino.read_bytes() == crudo:
            return False
        self._escribir(destino, crudo)
        self._archivos[cual] = destino
        return True

    def _escribir(self, destino, crudo):
        """Entero o nada: si se corta en el medio, queda el de antes."""
        destino.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(self._temporal, "wb") as f:
                f.write(crudo)
                f.flush()
                os.fsync(f.fileno())
            os.replace(self._temporal, destino)
        except OSError:
            try:
                self._temporal.unlink(missing_ok=True)
            except OSError:
                pass  # se borra al volver a abrir
            raise

    # ---------- Qué dice cada uno: (carpeta, nombre, filas), o None si no hay nada que decir ----------

    def _una(self, tabla, id):
        return next(iter(self._m.filas(f"SELECT * FROM {tabla} WHERE id = ?", id)), None) if tabla in self._hay else None

    def _leeme(self, _):
        return "", "LEEME", [_LEEME]

    def _ti(self, _):
        filas = self._m.filas("SELECT * FROM recuerdos WHERE proyecto IS NULL ORDER BY id")
        partes = [(titulo, [_recuerdo(r) for r in filas if r["tipo"] == tipo]) for tipo, titulo in _TIPOS.items()]
        return ("", "Sobre ti", ["# Lo que sé de ti", *_partes(partes)]) if filas else None

    def _agenda(self, _):
        filas = self._m.filas("SELECT * FROM agenda WHERE estado = 'pendiente' ORDER BY cuando IS NULL, cuando, id")
        partes = [(titulo, [f"- {x['texto']}" + (f" ({', '.join(como)})" if (como := [c for c in (
            _cuando(x["cuando"]) if x["cuando"] else "", f"se repite: {x['repetir']}" if x["repetir"] != "no" else "", f"lista: {x['lista']}" if x["lista"] else "") if c]) else "")
            for x in filas if x["tipo"] == tipo]) for tipo, titulo in _AGENDA.items()]
        return ("", "Notas y pendientes", ["# Lo que me pediste anotar o recordarte", *_partes(partes)]) if filas else None

    def _correcciones(self, _):
        filas = []
        for c in Correcciones(self._m).lista(1000):
            filas += ["", f"## {_dia(c['creado'])}", "", f"Me pediste: «{c['pedido']}»", ""]
            filas += [f"- Me dijiste: «{c['nota']}»"] * bool(c["nota"]) + [f"- Yo había hecho: {'; '.join(c['hizo'])}" if c["hizo"] else "- Yo había contestado sin hacer nada"]
            filas += [f"- Lo que después sirvió: {'; '.join(c['sirvio'])}"] * bool(c["sirvio"])
        return ("", "Lo que me corregiste", ["# Lo que me dijiste que hice mal", *filas]) if filas else None

    def _charla(self, dia):
        filas, charla = [], None
        leidas = {f["respuesta"].strip() for f in self._m.filas("SELECT respuesta, datos FROM trabajos WHERE terminado >= ? AND terminado < ? AND respuesta != ''", dia, dia + "~")
                  if _DE_LA_RED.match(str(_json(f["datos"], {}).get("ajeno")))} if "trabajos" in self._hay else ()
        for m in self._m.filas("SELECT * FROM mensajes WHERE momento >= ? AND momento < ? ORDER BY coalesce(responde_a, id), id", dia, dia + "~"):
            if m["charla"] != charla:
                charla = m["charla"]
                filas += ["", f"## Charla de las {m['momento'][11:16]}"]
            filas += ["", f"**{ {'usuario': 'Tú', 'orion': 'ORION'}.get(m['rol'], m['rol'])}, {m['momento'][11:16]}**" + " (con cosas que leí en internet)" * (m["rol"] == "orion" and m["texto"][:4000].strip() in leidas), "", _entero(m["texto"])]
        return (f"Charlas/{dia[:7]}", dia, [f"# Lo que hablamos el {_dia(dia)}", *filas]) if filas else None

    def _estudio(self, id):
        f = self._una("investigaciones", id)
        if not f or f["tipo"] != "estudio" and f["estado"] != "terminada":
            return None
        d = _json(f["informe"], {})
        partes = [p for p in d.get("partes") or [{**d, "tema": ""}] if p.get("respuesta")]
        if not partes:  # no averiguó nada: no hay qué contar
            return None
        cuanto = f" en {max(1, round(d.get('usados', 0) / 60))} minutos de estudio" if f["tipo"] == "estudio" else ""
        filas = [f"# {f['tema']}", "", f"> **Esto salió de internet**, no me lo dijiste tú. Lo averigüé el {_dia(f['momento'])}{cuanto}. Puede tener errores o haber cambiado: "
                 "más abajo está de dónde lo saqué."]
        filas += ["", "Todavía no lo terminé de estudiar."] * (f["estado"] != "terminada") + ["", _entero(d.get("resumen"))] * bool(d.get("resumen"))
        filas += ["", "## Ideas clave", "", *(f"- {x}" for x in d["ideas"])] if d.get("ideas") else []
        for n, p in enumerate(partes, 1):
            filas += ["", f"## {n}. {p.get('tema')}"] * bool(p.get("tema")) + ["", _entero(p["respuesta"]), *_pasos(p.get("pasos"))]
            for titulo, campo in (("Hace falta", "requisitos"), ("Cuidado con", "riesgos"), ("Las fuentes no coinciden en", "contradicciones"), ("Ya no vale", "viejo"),
                                  ("No pude averiguar", "falta")):
                filas += _lista(titulo, p.get(campo))
            filas += ["", f"Para saber si salió bien: {p.get('comprobar')}"] * bool(p.get("comprobar"))
            fuentes = p.get("fuentes") or []
            filas += _lista("De dónde salió", [_enlace(x) for x in [x for x in fuentes if x.get("n") in (p.get("usadas") or [])] or [x for x in fuentes if x.get("notas")]])
        return "Estudios", f["tema"], filas

    def _habilidad(self, id):
        h = self._una("habilidades", id)
        if not h:
            return None
        de = {"investigación": "> **Esto salió de internet**, no me lo enseñaste tú. Puede no andar igual en tu PC.", "experiencia": "Lo aprendí haciéndolo.",
              "importada": "> **Esto lo escribió otra persona**, y lo trajiste de un archivo."}.get(h["origen"], "Me lo enseñaste tú.")
        como = {"probada": "Funciona: ya me salió bien.", "en duda": f"La última vez no salió: {h['motivo']}", "falló": f"No funcionó: {h['motivo']}",
                "desactivada": "Está desactivada: no la uso."}.get(h["estado"], "Todavía no está confirmado que funcione.")
        filas = [f"# {h['nombre']}", "", de, "", f"Sirve para: {h['cuando']}", "", f"{como} Salió bien {_veces(h['bien'])} y mal {_veces(h['mal'])}.", *_pasos(_json(h["pasos"], []))]
        filas += [*_lista("Hace falta", _json(h["requisitos"], [])), *_lista("Cuidado con", _json(h["riesgos"], []))]
        filas += ["", f"Para saber si salió bien: {h['comprobar']}"] * bool(h["comprobar"])
        return "Habilidades", h["nombre"], [*filas, *_lista("De dónde salió", [_enlace(x) for x in _json(h["fuentes"], [])])]

    def _rutina(self, id):
        r = self._una("rutinas", id)
        if not r:
            return None
        sola = por_que({**r, "cuando": _json(r["cuando"], {})})
        filas = [f"# {r['nombre']}", *["", "Está desactivada."] * (not r["activa"]), *_lista("Se lanza cuando dices", [f"«{x}»" for x in _json(r["frases"], [])])]
        return "Rutinas", r["nombre"], [*filas, *["", f"También sale sola: {sola}"] * bool(sola), *_pasos(_json(r["pasos"], []))]

    def _proyecto(self, id):
        p = self._una("proyectos", id)
        if not p:
            return None
        filas = [f"# {p['nombre']}", "", f"Está en {p['carpeta']}", *["", p["descripcion"]] * bool(p["descripcion"]), *["", f"Cómo va: {p['estado']}"] * bool(p["estado"])]
        notas = self._m.filas("SELECT momento, texto FROM proyectos_notas WHERE proyecto = ? ORDER BY id DESC", id) if "proyectos_notas" in self._hay else []
        partes = [("Lo que sé de él", [_recuerdo(r) for r in self._m.filas("SELECT * FROM recuerdos WHERE proyecto = ? ORDER BY id", id)]),
                  ("Lo que se fue haciendo", [f"- {_dia(n['momento'])}: {n['texto']}" for n in notas])]
        return "Proyectos", p["nombre"], [*filas, *_partes(partes)]


# ---------- Detalles ----------

def _disparadores(tabla):
    """Lo que anota en la base qué archivo quedó viejo. Va adentro de ella: así no depende de quién la cambie ni se pierde si ORION se cierra."""
    columnas, archivos = _MIRA[tabla]
    sql = ""
    for nombre, cuando, filas in (("alta", "INSERT", ["new"]), ("baja", "DELETE", ["old"]), ("cambio", f"UPDATE OF {columnas}", ["old", "new"])):
        anotar = "".join(f"INSERT INTO cuaderno(que, clave) SELECT '{que}', {cual} WHERE {cual} IS NOT NULL ON CONFLICT(que, clave) DO UPDATE SET vez = vez + 1; "
                         for f in filas for que, cual in ((que, c.format(f=f)) for que, c in archivos))
        sql += f"CREATE TRIGGER IF NOT EXISTS cuaderno_{tabla}_{nombre} AFTER {cuando} ON {tabla} BEGIN {anotar}END;\n"
    return sql


def _final(p):
    """Las últimas letras de un archivo, o nada si no se puede leer."""
    try:
        with open(p, "rb") as f:
            f.seek(max(0, os.path.getsize(p) - 200))
            return f.read()
    except OSError:
        return b""


def _sin_vacias(carpeta, hasta):
    """Saca esa carpeta, y las que la contienen, si no les quedó nada."""
    try:
        while carpeta != hasta and not any(carpeta.iterdir()):
            carpeta.rmdir()
            carpeta = carpeta.parent
    except OSError:
        pass  # alguien la tiene abierta: una carpeta vacía no molesta


def _libre(p):
    """Esa ruta o, si ya hay algo ahí, la misma con un número: nunca pisa un archivo que no es suyo."""
    n, libre = 1, p
    while os.path.lexists(libre):
        n += 1
        libre = p.with_name(f"{p.stem} ({n}){p.suffix}")
    return libre


def _en_papel(filas, pie):
    """El texto entero, sin claves. Se tapan de a una fila: así lo de una no se confunde con el título de la que sigue."""
    texto = "\n".join(tapar(x) for x in filas)
    return credenciales.tapar(re.sub(r"\n{3,}", "\n\n", texto).strip()) + f"\n\n---\n\nEs una copia para leer: si la cambias o la borras, no me entero y la vuelvo a hacer. {pie}\n"


def _entero(texto):
    """Un bloque de código que quedó abierto se tragaría lo que sigue."""
    texto = str(texto).strip()
    return texto + "\n```" * (len(re.findall(r"^\s*```", texto, re.MULTILINE)) % 2)


def _json(texto, vacio):
    try:
        d = json.loads(texto or "null")
    except ValueError:
        return vacio
    return d if type(d) is type(vacio) else vacio


def _partes(partes):
    return [x for titulo, suyas in partes if suyas for x in ("", f"## {titulo}", "", *suyas)]


def _lista(titulo, cosas):
    return ["", f"{titulo}:", "", *(f"- {x}" for x in cosas)] if cosas else []


def _pasos(pasos):
    return ["", *(f"{n}. {p['que'] if isinstance(p, dict) else p}" for n, p in enumerate(pasos, 1))] if pasos else []


def _enlace(f):
    url = re.sub(r"[\s<>()]", lambda m: f"%{ord(m[0]):02X}", str(f.get("url") or ""))
    titulo = " ".join(re.sub(r"[\[\]]", " ", str(f.get("titulo") or "")).split())[:120] or url
    return (f"[{titulo}]({url})" if url.startswith(("https://", "http://")) else titulo) + ", oficial" * (f.get("oficial") is True) + (f", {f['fecha']}" if f.get("fecha") else "")


def _recuerdo(r):
    de = "me lo dijiste" if r["origen"] in ("el usuario", "usuario") else r["origen"] if r["origen"].startswith("deducido") else f"lo saqué de {r['origen']}"
    return f"- {r['texto']} ({'' if r['confirmado'] else 'lo supongo, sin confirmar: '}{de}, {_dia(r['creado'])})"


def _veces(n):
    return "1 vez" if n == 1 else f"{n} veces"


def _dia(momento):
    """Con la fecha entera: «ayer», en un archivo que queda, mañana ya no sería cierto."""
    try:
        m = datetime.fromisoformat(momento)
    except (TypeError, ValueError):
        return str(momento)
    return f"{m.day} de {MESES[m.month - 1]} de {m.year}"


def _cuando(momento):
    return f"{_dia(momento)} a las {momento[11:16]}" if len(momento) > 10 else _dia(momento)
