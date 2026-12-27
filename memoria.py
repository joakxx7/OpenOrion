"""Memoria persistente: una base SQLite local con recuerdos, charlas, agenda, trabajos y acciones."""

import json
import re
import shutil
import sqlite3
import threading
import time
import unicodedata
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

TIPOS = ("preferencia", "persona", "proyecto", "programa", "correccion", "dato", "leccion")
LETRAS = {"tarea": "T", "nota": "N", "recordatorio": "R", "programada": "P", "fecha": "F"}


def indice(tabla, campo="texto"):
    """El buscador de palabras de un campo de una tabla que tenga id. Se mantiene solo."""
    return f"""
CREATE VIRTUAL TABLE IF NOT EXISTS {tabla}_idx USING fts5(
  {campo}, content='{tabla}', content_rowid='id', tokenize='unicode61 remove_diacritics 2');
CREATE TRIGGER IF NOT EXISTS {tabla}_alta AFTER INSERT ON {tabla} BEGIN
  INSERT INTO {tabla}_idx(rowid, {campo}) VALUES (new.id, new.{campo}); END;
CREATE TRIGGER IF NOT EXISTS {tabla}_baja AFTER DELETE ON {tabla} BEGIN
  INSERT INTO {tabla}_idx({tabla}_idx, rowid, {campo}) VALUES ('delete', old.id, old.{campo}); END;
CREATE TRIGGER IF NOT EXISTS {tabla}_cambio AFTER UPDATE OF {campo} ON {tabla} BEGIN
  INSERT INTO {tabla}_idx({tabla}_idx, rowid, {campo}) VALUES ('delete', old.id, old.{campo});
  INSERT INTO {tabla}_idx(rowid, {campo}) VALUES (new.id, new.{campo}); END;
INSERT INTO {tabla}_idx({tabla}_idx, rank) VALUES ('secure-delete', 1);
"""


_ESQUEMA = """
CREATE TABLE IF NOT EXISTS recuerdos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT NOT NULL, tipo TEXT NOT NULL,
  confirmado INTEGER NOT NULL, origen TEXT NOT NULL, creado TEXT NOT NULL,
  cambiado TEXT NOT NULL, usado TEXT, veces INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS mensajes (
  id INTEGER PRIMARY KEY AUTOINCREMENT, charla INTEGER NOT NULL, momento TEXT NOT NULL,
  rol TEXT NOT NULL, texto TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS mensajes_por_charla ON mensajes(charla, id);
CREATE TABLE IF NOT EXISTS agenda (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tipo TEXT NOT NULL, texto TEXT NOT NULL, cuando TEXT,
  repetir TEXT NOT NULL DEFAULT 'no', estado TEXT NOT NULL DEFAULT 'pendiente',
  creado TEXT NOT NULL, terminado TEXT, resultado TEXT);
CREATE INDEX IF NOT EXISTS agenda_pendiente ON agenda(cuando) WHERE estado = 'pendiente';
CREATE INDEX IF NOT EXISTS agenda_recordatorios ON agenda(cuando)
  WHERE tipo = 'recordatorio' AND repetir = 'no' AND estado != 'cancelada';
CREATE TABLE IF NOT EXISTS trabajos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, pedido TEXT NOT NULL, origen TEXT NOT NULL,
  estado TEXT NOT NULL, creado TEXT NOT NULL, terminado TEXT, respuesta TEXT, plan TEXT);
CREATE TABLE IF NOT EXISTS acciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, trabajo INTEGER, momento TEXT NOT NULL,
  herramienta TEXT NOT NULL, detalle TEXT NOT NULL, argumentos TEXT NOT NULL,
  permiso TEXT NOT NULL, estado TEXT NOT NULL, resultado TEXT NOT NULL,
  comprobado INTEGER, deshacer TEXT, deshecho TEXT);
CREATE INDEX IF NOT EXISTS acciones_por_trabajo ON acciones(trabajo);
CREATE INDEX IF NOT EXISTS trabajos_de_charla ON trabajos(creado) WHERE origen = 'charla' AND estado = 'hecho';
CREATE TABLE IF NOT EXISTS meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
""" + indice("recuerdos") + indice("mensajes")

_COMUNES = set("que para con por los las una uno unos unas del este esta esto ese esa eso como "
               "cual cuando donde quien pero mas muy hay son soy esta estan fue ser the and mis "
               "tus sus nos les algo todo toda todos todas favor orion jarvis quiero puedes podes decime dime contame".split())


def normal(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn").strip()


def ahora():
    return datetime.now().isoformat(timespec="seconds")


# ---------- Palabras que dicen lo mismo ----------

# El comienzo de cada palabra: con eso alcanza para «abrí», «abrir» y «abrime».
_GRUPOS = [g.split() for g in (
    "abri abre inic empi empe lanz ejec arra", "cerr cier", "borr elim supr", "pone pong ajus conf camb", "busc encu hall", "move muev pasa llev tras",
    "copi dupl", "guar salv", "crea hace hago arma gene", "arre solu repa corr", "prob test ensa", "comp cons compra", "baja desc", "prep list",
    "foto imag pict", "vide peli clip", "musi canc tema", "carp dire", "arch docu fich", "pant moni", "prog apli soft", "jueg part",
    "grab capt", "tecl ataj", "inte red wifi cone", "soni audi volu", "nota apun", "tare pend", "corr mail emai", "cont clav pass",
    "rapi velo rend", "lent demo tard", "erro fall prob", "pc comp orde maqu", "trab labu empl", "casa hoga", "mama madr", "papa padr",
    "espo muje mari novi pare", "llam nomb diga", "herm", "cumple naci", "gust pref encan favo")]
_COMO = {inicio[:4]: grupo[0] for grupo in _GRUPOS for inicio in grupo}


def _palabras(texto):
    return [p for p in re.findall(r"\w+", normal(texto)) if len(p) > 2 and p not in _COMUNES]


def raices(texto):
    """Las palabras que importan, sin su terminación y con los sinónimos unidos."""
    return {_COMO.get(p[:4], p[:5]) for p in _palabras(texto)}


def parecido(a, b):
    """De 0 a 1, cuánto se parecen dos textos por las palabras que importan."""
    a, b = raices(a), raices(b)
    return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0


# ---------- Datos que no se guardan ----------

# El valor puede tener varias palabras: sigue hasta un signo o hasta que la oración cambia de tema.
_VALOR = r"\S{3,}(?:(?<![,.;:!?]) (?!(?:y|e|o|para|pero|en|de|del|que|por|a|con|la|el|no|se)\b)\S+)*"
_SECRETO = re.compile(
    r"\b(?:contrasen\w+|password|passwd|pin|token|api ?key|codigo de seguridad|cvv|cvc|frase semilla|"
    r"seed phrase|cbu|numero de (?:tarjeta|cuenta))\b.{0,40}?(?:\bes\b|[:=])\s*(?P<a>" + _VALOR + ")|"
    r"\bclave\b.{0,40}?(?:\bes\s+(?=\S*\d)|[:=]\s*)(?P<b>" + _VALOR + ")|"  # «es clave para el proyecto» no es un secreto
    r"\b(?:clave|contrasen\w+|password|pin|token)\s+(?P<c>(?!wpa|wep|rsa|aes|api)(?=\S*[\d#$%&@!*_])\S{4,})")
_FORMA_SECRETA = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?:[\s\S]*?-----END[^\n]*|[\s\S]*)|\bsk-[\w-]{16,}|\bgh[pousr]_\w{20,}|\bAKIA[0-9A-Z]{16}\b|"
    r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]*|\b\d{22}\b")
_TARJETA = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_vistos = []  # las claves que aparecieron, solo en la memoria de la PC: si vuelven sin decir qué son, también se tapan


def _tarjetas(texto):
    return [m for m in _TARJETA.finditer(texto) if _luhn(re.sub(r"\D", "", m[0]))]


def dato_sensible(texto):
    """Por qué ese texto no se debe guardar, o None si se puede."""
    if _FORMA_SECRETA.search(texto):
        return "parece una clave o un número de cuenta"
    if _tarjetas(texto):
        return "parece un número de tarjeta"
    if _claves(unicodedata.normalize("NFC", texto)):
        return "parece una contraseña o un código"
    return None


def _claves(x):
    """Dónde están las contraseñas de un texto, las que dice que lo son y las que ya se vieron: [(desde, hasta)]."""
    plano = "".join((unicodedata.normalize("NFD", c)[0].lower() or c)[0] for c in x)  # cada letra sigue en su lugar
    lugares = [m.span(m.lastgroup) for m in _SECRETO.finditer(plano)]
    for desde, hasta in lugares:
        clave = plano[desde:hasta].strip(" .,;:!?\"'«»()")
        if len(clave) >= 5 and re.search(r"[^a-z ]", clave) and clave not in _vistos:
            _vistos.append(clave)
            del _vistos[:-50]
    return lugares + [(m.start(), m.end()) for clave in _vistos for m in re.finditer(rf"(?<!\w){re.escape(clave)}(?!\w)", plano)]


def tapar(x):
    """Lo mismo, como se puede guardar: con las claves y los números de tarjeta tapados. También listas y diccionarios."""
    if isinstance(x, dict):
        return {k: tapar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [tapar(v) for v in x]
    if not isinstance(x, str):
        return x
    x = unicodedata.normalize("NFC", x)
    partes, corte = sorted([m.span() for m in (*_FORMA_SECRETA.finditer(x), *_tarjetas(x))] + _claves(x)), 0
    listo = []
    for desde, hasta in partes:
        if desde >= corte:
            listo += [x[corte:desde], "•••"]
        corte = max(corte, hasta)
    return "".join(listo) + x[corte:]


def _luhn(numero):
    suma = 0
    for i, d in enumerate(reversed(numero)):
        n = int(d) * (2 if i % 2 else 1)
        suma += n - 9 if n > 9 else n
    return len(numero) >= 13 and suma % 10 == 0


def _respaldo(ruta):
    return ruta.with_name(ruta.stem + "-respaldo.db")


def abrir(ruta, avisar=lambda texto: None):
    """La memoria del usuario. Si el archivo se dañó, lo aparta y sigue con la copia del último día."""
    try:
        return Memoria(ruta)
    except sqlite3.DatabaseError:
        for resto in ("", "-wal", "-shm"):
            viejo = ruta.with_name(ruta.name + resto)
            if viejo.exists():
                viejo.replace(ruta.with_name(f"{ruta.stem}-danada{ruta.suffix}{resto}"))
        copia = _respaldo(ruta)
        if copia.exists():
            shutil.copy2(copia, ruta)
        avisar("La memoria estaba dañada: " + ("recuperé la copia del último día" if copia.exists() else "empecé una nueva")
               + f". El archivo original quedó como {ruta.stem}-danada{ruta.suffix}")
        return Memoria(ruta)


class Memoria:
    def __init__(self, ruta):
        self._candado = threading.RLock()
        self._ruta = Path(ruta)
        self._base = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self._base.row_factory = sqlite3.Row
        try:
            if self._base.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("la base está dañada")
            self._base.execute("PRAGMA journal_mode=WAL")
            self._base.execute("PRAGMA synchronous=NORMAL")
            self._base.execute("PRAGMA secure_delete=ON")  # lo que se borra, se borra: si no, queda en el archivo hasta que se pise
            self._base.executescript(_ESQUEMA)
            self.columna("mensajes", "responde_a", "INTEGER")
            self._base.execute("CREATE INDEX IF NOT EXISTS mensajes_por_turno ON mensajes(charla, coalesce(responde_a, id), id)")
            self.columna("recuerdos", "proyecto", "INTEGER")  # de cuál es; vacío: del usuario en general
            self.columna("agenda", "lista", "TEXT")    # de qué proyecto es una tarea, si es de alguno
            self.columna("agenda", "depende", "TEXT")  # las que hay que terminar antes
        except sqlite3.DatabaseError:
            self._base.close()  # si queda abierta, Windows no deja apartar el archivo
            raise
        self.charla = (self._uno("SELECT max(charla) m FROM mensajes")["m"] or 0) + 1
        self._de_paso = deque(maxlen=60)  # la charla en modo privado: solo en memoria, y hasta que empiece otra
        # Los pone el modo privado: si lo que se habla queda guardado, y si se usa lo que ya se sabía.
        self.guarda = self.recuerda = lambda: True

    def cerrar(self):
        with self._candado:
            self._base.close()

    def asentar(self):
        """Pasa todo al archivo principal y vacía el auxiliar: si no, ahí seguiría estando lo que se borró."""
        self.ejecutar("PRAGMA wal_checkpoint(TRUNCATE)")

    def respaldar(self, ya=False):
        """Una copia por día, por si se daña el archivo. ya: después de borrar algo, para que no siga estando en la copia."""
        copia = _respaldo(self._ruta)
        if ya:
            self.asentar()
        if not ya and copia.exists() and time.time() - copia.stat().st_mtime < 86400:
            return
        nueva = copia.with_suffix(".tmp")
        nueva.unlink(missing_ok=True)
        self.ejecutar("VACUUM INTO ?", str(nueva))
        nueva.replace(copia)

    def crear(self, sql):
        """Las tablas propias de un módulo. Si ya están, no cambia nada."""
        with self._candado:
            self._base.executescript(sql)

    def columna(self, tabla, nombre, tipo):
        """Suma una columna a una tabla de una versión anterior, si le falta."""
        with self._candado:
            if nombre not in [f["name"] for f in self.filas(f"PRAGMA table_info({tabla})")]:
                self.ejecutar(f"ALTER TABLE {tabla} ADD COLUMN {nombre} {tipo}")

    def ejecutar(self, sql, *valores):
        with self._candado:
            return self._base.execute(sql, valores)

    def filas(self, sql, *valores):
        with self._candado:
            return [dict(f) for f in self._base.execute(sql, valores)]

    def _uno(self, sql, *valores):
        filas = self.filas(sql, *valores)
        return filas[0] if filas else None

    def meta(self, clave, valor=None):
        if valor is not None:
            self.ejecutar("INSERT OR REPLACE INTO meta VALUES (?, ?)", clave, json.dumps(valor))
            return valor
        fila = self._uno("SELECT valor FROM meta WHERE clave = ?", clave)
        return json.loads(fila["valor"]) if fila else None

    # ---------- Recuerdos ----------

    def recordar(self, texto, tipo="dato", confirmado=True, origen="el usuario", proyecto=None):
        texto = " ".join(texto.split())
        if not texto:
            raise ValueError("el recuerdo está vacío")
        if tipo not in TIPOS:
            raise ValueError(f"tipo de recuerdo desconocido: {tipo}")
        motivo = dato_sensible(texto)
        if motivo:
            raise ValueError(f"no lo guardo porque {motivo}")
        with self._candado:
            buscado = normal(texto)
            for r in self.filas("SELECT id, texto FROM recuerdos WHERE proyecto IS ?", proyecto):
                if normal(r["texto"]) == buscado:  # ya lo sabía: a lo sumo, queda confirmado
                    self.ejecutar("UPDATE recuerdos SET confirmado = max(confirmado, ?), "
                                  "cambiado = ? WHERE id = ?", int(confirmado), ahora(), r["id"])
                    return r["id"]
            return self.ejecutar(
                "INSERT INTO recuerdos(texto, tipo, confirmado, origen, creado, cambiado, proyecto) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                texto, tipo, int(confirmado), origen, ahora(), ahora(), proyecto).lastrowid

    def recuerdos(self, texto="", limite=200, de=None):
        """de: los generales y los de ese proyecto; con 0, solo los generales. None: todos, de cualquier proyecto."""
        donde, valores = ("", ()) if de is None else ("(t.proyecto IS NULL OR t.proyecto = ?)", (de,))
        if not texto.strip():
            return self.filas(f"SELECT * FROM recuerdos t {'WHERE ' + donde if donde else ''} ORDER BY cambiado DESC, id DESC LIMIT ?",
                              *valores, limite)
        return self.buscar("recuerdos", texto, limite, donde, *valores)

    def corregir(self, id, texto=None, confirmado=None, tipo=None):
        actual = self._uno("SELECT * FROM recuerdos WHERE id = ?", id)
        if not actual:
            raise ValueError("ese recuerdo no existe")
        texto = " ".join((texto if texto is not None else actual["texto"]).split())
        motivo = dato_sensible(texto)
        if motivo or not texto:
            raise ValueError(f"no lo guardo porque {motivo or 'está vacío'}")
        if tipo is not None and tipo not in TIPOS:
            raise ValueError(f"tipo de recuerdo desconocido: {tipo}")
        self.ejecutar("UPDATE recuerdos SET texto = ?, tipo = ?, confirmado = ?, cambiado = ? "
                      "WHERE id = ?", texto, tipo or actual["tipo"],
                      int(actual["confirmado"] if confirmado is None else confirmado), ahora(), id)
        return actual

    def olvidar(self, id):
        actual = self._uno("SELECT * FROM recuerdos WHERE id = ?", id)
        if not actual:
            raise ValueError("ese recuerdo no existe")
        self.ejecutar("DELETE FROM recuerdos WHERE id = ?", id)
        return actual

    def reponer_recuerdo(self, fila):
        """Deshace un olvido o una corrección."""
        campos = ("id", "texto", "tipo", "confirmado", "origen", "creado", "cambiado", "usado", "veces", "proyecto")
        with self._candado:
            self.ejecutar("DELETE FROM recuerdos WHERE id = ?", fila["id"])
            self.ejecutar(f"INSERT INTO recuerdos({', '.join(campos)}) "
                          f"VALUES ({', '.join('?' * len(campos))})", *(fila.get(c) for c in campos))

    def para_este_pedido(self, texto, limite=8, proyecto=0):
        """Lo que conviene tener presente: correcciones y preferencias, y lo que se relaciona. De otros proyectos, nada."""
        if not self.recuerda():
            return []
        fijos = self.filas("SELECT * FROM recuerdos WHERE tipo IN ('correccion', 'preferencia') AND confirmado = 1 "
                           "AND (proyecto IS NULL OR proyecto = ?) ORDER BY veces DESC, cambiado DESC LIMIT 5", proyecto)
        elegidos = {r["id"]: r for r in fijos}
        for r in self.recuerdos(texto, limite, proyecto) if texto.strip() else ():
            elegidos.setdefault(r["id"], r)
        elegidos = list(elegidos.values())[:limite]
        if elegidos and self.guarda():
            marcas = ", ".join("?" * len(elegidos))
            self.ejecutar(f"UPDATE recuerdos SET usado = ?, veces = veces + 1 WHERE id IN ({marcas})",
                          ahora(), *(r["id"] for r in elegidos))
        return elegidos

    def buscar(self, tabla, texto, limite, donde="", *valores):
        """Lo más parecido a ese texto, primero. La tabla tiene que tener su indice(). donde: otra condición, sobre t."""
        palabras = _palabras(texto)[:12]
        if not palabras:
            return []
        # Cada palabra vale por su raíz aproximada, y también por sus sinónimos: «fotos» encuentra «imagen».
        comienzos = {p[:-1] if len(p) > 5 else p for p in palabras}
        comienzos |= {x for p in palabras for g in _GRUPOS if g[0] == _COMO.get(p[:4]) for x in g}
        consulta = " OR ".join(f'"{p}"*' for p in sorted(comienzos))
        return self.filas(
            f"SELECT t.* FROM {tabla}_idx i JOIN {tabla} t ON t.id = i.rowid "
            f"WHERE {tabla}_idx MATCH ? {'AND ' + donde if donde else ''} ORDER BY bm25({tabla}_idx) LIMIT ?",
            consulta, *valores, limite)

    # ---------- Charlas ----------

    def anotar_mensaje(self, rol, texto, responde_a=None):
        """Devuelve la referencia del mensaje para mantener juntas pregunta y respuesta."""
        with self._candado:
            if not self.guarda():
                mensaje = {"rol": rol, "texto": tapar(texto), "momento": ahora()}
                if responde_a is None:
                    self._de_paso.append(mensaje)
                else:
                    for i, anterior in enumerate(self._de_paso):
                        if anterior is responde_a:
                            filas = list(self._de_paso)
                            filas.insert(i + 1, mensaje)
                            self._de_paso.clear()
                            self._de_paso.extend(filas)
                            break
                return mensaje
            if isinstance(responde_a, dict):
                return None  # venía de una charla privada
            return self.ejecutar("INSERT INTO mensajes(charla, momento, rol, texto, responde_a) VALUES (?, ?, ?, ?, ?)",
                                 self.charla, ahora(), rol, tapar(texto), responde_a).lastrowid

    def dicho_por_el_usuario(self, limite=8):
        """Lo último que dijo en esta charla."""
        return [m["texto"] for m in self.esta_charla(60)[::-1] if m["rol"] == "usuario"][:limite]

    def esta_charla(self, limite=60):
        """Los últimos mensajes de la charla en curso, para volver a mostrarlos."""
        with self._candado:
            return [*self._ultimos(self.charla, limite), *self._de_paso][-limite:]

    def _ultimos(self, charla, limite):
        return self.filas("SELECT rol, texto, momento FROM mensajes WHERE charla = ? "
                          "ORDER BY coalesce(responde_a, id) DESC, id DESC LIMIT ?", charla, limite)[::-1]

    def charlas(self, texto="", limite=60):
        """Las conversaciones guardadas, de la última a la primera. Con un texto, solo las que hablan de eso."""
        cuales = [str(int(c)) for c in {m["charla"] for m in self.buscar("mensajes", texto, 300)}] if texto.strip() else None
        donde = "" if cuales is None else f"WHERE charla IN ({', '.join(cuales) or 'NULL'})"
        # Busca el primer pedido por id, sin ordenar todos los mensajes de cada charla por rol.
        return self.filas(
            "SELECT charla id, min(momento) desde, max(momento) hasta, count(*) mensajes, "
            "coalesce((SELECT texto FROM mensajes x WHERE x.charla = m.charla AND x.rol = 'usuario' ORDER BY x.id LIMIT 1), "
            "(SELECT texto FROM mensajes x WHERE x.charla = m.charla ORDER BY x.id LIMIT 1)) primero "
            f"FROM mensajes m {donde} GROUP BY charla ORDER BY charla DESC LIMIT ?", limite)

    def una_charla(self, id):
        return self._ultimos(id, 500)

    def borrar_charla(self, id):
        self.ejecutar("DELETE FROM mensajes WHERE charla = ?", id)

    def buscar_charlas(self, texto, limite=6):
        return [m for m in self.buscar("mensajes", texto, limite + 10)
                if m["charla"] != self.charla][:limite]

    def charla_nueva(self):
        self.charla = max(self.charla, self._uno("SELECT max(charla) m FROM mensajes")["m"] or 0) + 1  # puede venir de seguir una vieja
        self._de_paso.clear()

    def seguir_charla(self, id):
        """Lo próximo que se diga queda en esa charla."""
        self.charla = int(id)
        self._de_paso.clear()

    def limpiar_charlas(self, dias):
        limite = (datetime.now() - timedelta(days=dias)).isoformat(timespec="seconds")
        self.ejecutar("DELETE FROM mensajes WHERE momento < ?", limite)

    # ---------- Agenda ----------

    def agendar(self, tipo, texto, cuando=None, repetir="no", lista=None):
        texto = " ".join(texto.split())
        if not texto:
            raise ValueError("falta el texto")
        motivo = dato_sensible(texto)
        if motivo:
            raise ValueError(f"no lo guardo porque {motivo}")
        return self.ejecutar(
            "INSERT INTO agenda(tipo, texto, cuando, repetir, creado, lista) VALUES (?, ?, ?, ?, ?, ?)",
            tipo, texto, cuando, repetir, ahora(), lista).lastrowid

    def agenda(self, *tipos, estado="pendiente", limite=200):
        marcas = ", ".join("?" * len(tipos))
        orden = "cuando IS NULL, cuando, id" if estado == "pendiente" else "terminado DESC, id DESC"
        filas = self.filas(f"SELECT * FROM agenda WHERE tipo IN ({marcas}) AND estado = ? "
                           f"ORDER BY {orden} LIMIT ?", *tipos, estado, limite)
        return [{**f, "codigo": LETRAS[f["tipo"]] + str(f["id"])} for f in filas]

    def de_agenda(self, codigo):
        fila = self._uno("SELECT * FROM agenda WHERE id = ?", int(re.sub(r"\D", "", codigo) or 0))
        if not fila or codigo[:1].upper() not in (LETRAS[fila["tipo"]], *"0123456789"):
            raise ValueError(f"no hay nada en la agenda con el código {codigo}")
        return fila

    def poner_estado(self, id, estado, resultado=None):
        self.ejecutar("UPDATE agenda SET estado = ?, terminado = ?, resultado = ? WHERE id = ?",
                      estado, None if estado == "pendiente" else ahora(), resultado, id)

    def reprogramar(self, id, cuando):
        self.ejecutar("UPDATE agenda SET cuando = ? WHERE id = ?", cuando, id)

    def vencidas(self):
        """Recordatorios y tareas programadas cuya hora ya llegó."""
        return self.filas("SELECT * FROM agenda WHERE tipo IN ('recordatorio', 'programada') "
                          "AND estado = 'pendiente' AND cuando <= ? ORDER BY cuando", ahora())

    # ---------- Datos de versiones anteriores ----------

    def importar(self, archivo):
        """Trae datos.json de la primera versión. El archivo original queda como respaldo."""
        if self.meta("importado") or not archivo.exists():
            return 0
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        cuantos = 0
        for lista, tipo in (("tareas", "tarea"), ("notas", "nota"), ("recordatorios", "recordatorio")):
            for x in datos.get(lista, []):
                self.agendar(tipo, x["texto"], x.get("cuando"))
                cuantos += 1
        for x in datos.get("memoria", []):
            self.recordar(x["texto"])
            cuantos += 1
        self.meta("importado", True)
        archivo.replace(archivo.with_name("datos-version-anterior.json"))
        return cuantos
