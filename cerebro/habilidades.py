"""Habilidades: los procedimientos que ORION aprendió, con el resultado de haberlos usado de verdad.

Salen de trabajos que salieron bien, de investigaciones y de lo que el usuario le enseña o escribe. Empiezan como
hipótesis y pasan a probadas cuando funcionan más de una vez. Una habilidad nunca da permisos: cada una de sus acciones
pasa igual por el gestor de permisos.
"""

import json
import os
import re
from dataclasses import asdict
from datetime import datetime, timedelta

from cerebro.correcciones import Correcciones
from cerebro.planificacion import Plan, revisar_pasos
from herramientas import base
from memoria import ahora, dato_sensible, indice, normal, parecido
from seguridad.permisos import CATEGORIAS, PERMITIDA
from windows import ventanas

ESTADOS = ("hipótesis", "probada", "en duda", "falló", "desactivada")
ESPECIALIDADES = ("programación", "investigación", "windows", "gaming", "organización", "multimedia", "archivos", "casa", "otras")
_ESQUEMA = """
CREATE TABLE IF NOT EXISTS habilidades (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, cuando TEXT NOT NULL, categoria TEXT NOT NULL,
  pasos TEXT NOT NULL, requisitos TEXT NOT NULL DEFAULT '[]', riesgos TEXT NOT NULL DEFAULT '[]', comprobar TEXT NOT NULL DEFAULT '',
  fuentes TEXT NOT NULL DEFAULT '[]', origen TEXT NOT NULL, estado TEXT NOT NULL, autorizada INTEGER NOT NULL DEFAULT 0,
  bien INTEGER NOT NULL DEFAULT 0, mal INTEGER NOT NULL DEFAULT 0, racha INTEGER NOT NULL DEFAULT 0, motivo TEXT NOT NULL DEFAULT '',
  programa TEXT NOT NULL DEFAULT '', programa_version TEXT NOT NULL DEFAULT '', grupo INTEGER, trabajo INTEGER, proyecto INTEGER,
  version INTEGER NOT NULL DEFAULT 1, creada TEXT NOT NULL, cambiada TEXT NOT NULL, usada TEXT, texto TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS habilidades_versiones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, habilidad INTEGER NOT NULL, version INTEGER NOT NULL, momento TEXT NOT NULL,
  motivo TEXT NOT NULL, datos TEXT NOT NULL);
""" + indice("habilidades") + indice("trabajos", "pedido")
_JSON = ("pasos", "requisitos", "riesgos", "fuentes")
_EDITABLES = ("nombre", "cuando", "categoria", "pasos", "requisitos", "riesgos", "comprobar", "fuentes")
# De estos módulos sale un procedimiento que se puede repetir. Anotar una tarea o subir el volumen no enseña nada.
_ENSENAN = ("herramientas.programas", "herramientas.casa", "herramientas.proyectos")
_SUELTAS = {"ver_abiertos", "ver_controles", "leer_ventana", "buscar_instalable", "deshacer_ultimo"}
_VIEJA = 180  # días: lo que se averiguó en internet hace más que esto, conviene revisarlo


class Habilidades:
    def __init__(self, memoria, avisar):
        self._m, self._avisar = memoria, avisar
        memoria.crear(_ESQUEMA)
        self.correcciones = Correcciones(memoria)

    # ---------- Catálogo ----------

    def lista(self, texto="", limite=200):
        filas = (self._m.buscar("habilidades", texto, limite) if texto.strip() else
                 self._m.filas("SELECT * FROM habilidades ORDER BY estado = 'desactivada', cambiada DESC LIMIT ?", limite))
        return [_leida(f) for f in filas]

    def una(self, id):
        filas = self._m.filas("SELECT * FROM habilidades WHERE id = ?", id)
        if not filas:
            raise ValueError("esa habilidad no existe")
        return _leida(filas[0])

    def guardar(self, datos, id=None, origen="usuario", motivo="la editaste", **extra):
        """Crea una, o cambia una que ya está y conserva la versión anterior. Devuelve su número."""
        antes = self.una(id) if id else None
        d = {**({c: antes[c] for c in _EDITABLES} if antes else {}), **{c: v for c, v in datos.items() if c in _EDITABLES}}
        d = _revisada(d)
        fila = {**d, **extra, "texto": f"{d['nombre']}. {d['cuando']}. " + " ".join(p["que"] for p in d["pasos"]), "cambiada": ahora()}
        if antes and all(antes[c] == d[c] for c in _EDITABLES):
            return id
        if antes:
            self._guardar_version(antes, motivo)
            fila["version"] = antes["version"] + 1
            if d["pasos"] != antes["pasos"]:  # otro procedimiento: lo que se probó era el anterior
                fila |= {"estado": "hipótesis", "bien": 0, "mal": 0, "racha": 0, "motivo": ""}
            self._poner(id, **fila)
        else:
            fila = {"origen": origen, "estado": "hipótesis", "creada": ahora(), **fila}
            id = self._m.ejecutar(f"INSERT INTO habilidades({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})",
                                  *(_escrita(c, v) for c, v in fila.items())).lastrowid
        self._avisar({"tipo": "habilidades", "id": id, "nombre": d["nombre"], "nueva": not antes, "origen": origen})
        return id

    def _poner(self, id, **campos):
        self._m.ejecutar(f"UPDATE habilidades SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?",
                         *(_escrita(c, v) for c, v in campos.items()), id)

    def _guardar_version(self, h, motivo):
        self._m.ejecutar("INSERT INTO habilidades_versiones(habilidad, version, momento, motivo, datos) VALUES (?, ?, ?, ?, ?)",
                         h["id"], h["version"], ahora(), motivo, json.dumps(
                             {c: h[c] for c in (*_EDITABLES, "estado", "bien", "mal", "racha")}, ensure_ascii=False))

    def versiones(self, id):
        return [{**f, "datos": json.loads(f["datos"])} for f in self._m.filas(
            "SELECT * FROM habilidades_versiones WHERE habilidad = ? ORDER BY id DESC", id)]

    def restaurar(self, id, version):
        """Vuelve a una versión anterior, con lo que se había comprobado de ella."""
        filas = [v for v in self.versiones(id) if v["version"] == version]
        if not filas:
            raise ValueError("esa versión no existe")
        datos = filas[0]["datos"]
        self.guardar(datos, id, motivo=f"volviste a la versión {version}")
        self._poner(id, **{c: datos[c] for c in ("estado", "bien", "mal", "racha")})

    def activar(self, id, activa):
        h = self.una(id)
        estado = "desactivada" if not activa else "probada" if h["bien"] >= 2 and h["racha"] > 0 else "hipótesis"
        self._poner(id, estado=estado, cambiada=ahora())

    def autorizar(self, id, si):
        """Autorizada: si el pedido es el mismo, se hace directo con estos pasos, sin que el modelo los piense de nuevo."""
        h = self.una(id)
        if si and not all(p["tipo"] != "pedido" for p in h["pasos"]):
            raise ValueError("tiene pasos escritos en palabras: esos los tiene que pensar el modelo cada vez")
        self._poner(id, autorizada=int(bool(si)))

    def borrar(self, id):
        self.una(id)
        self._m.ejecutar("DELETE FROM habilidades WHERE id = ?", id)
        self._m.ejecutar("DELETE FROM habilidades_versiones WHERE habilidad = ?", id)

    # ---------- Usarlas ----------

    def para(self, pedido, cuantas=2, minimo=0.6, proyecto=None):
        """Las que sirven para ese pedido, la mejor primero: por parecido y por cómo salieron. Las de otro proyecto, no."""
        elegidas = []
        for h in self.lista(pedido, 20) if pedido.strip() else []:
            igual = max(parecido(pedido, h["cuando"]), parecido(pedido, h["nombre"]))
            if h["estado"] != "desactivada" and h["proyecto"] in (None, proyecto) and igual >= minimo:
                exito = (h["bien"] + 1) / (h["bien"] + h["mal"] + 2)
                elegidas.append((igual * 0.6 + exito * 0.4, h))
        return [h for _, h in sorted(elegidas, key=lambda x: -x[0])[:cuantas]]

    def en_contexto(self, t):
        """Lo que ya sabe hacer y viene al caso, para que el modelo lo aproveche. Deja anotado qué ofreció."""
        sirven = self.para(t.pedido, proyecto=_su_proyecto(t))
        filas = [self._en_una_linea(h) for h in sirven]
        if sirven:
            t.datos["ofrecidas"] = ",".join(str(h["id"]) for h in sirven)
            t.datos["ya_sabe"] = any(h["estado"] not in ("falló", "en duda") for h in sirven)
        corregido = self.correcciones.en_contexto(t.pedido)
        filas += corregido
        ultima = self._ultima_vez(t.pedido)
        if ultima and ultima["estado"] in ("falló", "parcial") and not corregido:
            filas.append(f"- La última vez que pidió algo así no salió: {ultima['motivo'][:200]}. No repitas ese camino")
        return "\n[Lo que aprendiste de otras veces. Úsalo si corresponde a este pedido, y comprueba el resultado.\n" + \
            "\n".join(filas) + "]" if filas else ""

    def _en_una_linea(self, h):
        if h["estado"] == "falló":
            return f"- Para «{h['cuando'][:120]}» esto NO funcionó ({h['motivo'][:120]}): " + "; ".join(p["que"] for p in h["pasos"])[:300]
        como = {"probada": f"funcionó {h['bien']} veces", "en duda": f"la última vez falló: {h['motivo'][:100]}"}.get(
            h["estado"], "todavía sin confirmar")
        cambio = self._otra_version(h)
        pasos = "; ".join(f"{n}. {_paso_corto(p)}" for n, p in enumerate(h["pasos"], 1))
        return (f"- «{h['nombre']}» ({como}{f'; {cambio}, puede haber cambiado' if cambio else ''}): {pasos[:900]}"
                + (f". Se comprueba: {h['comprobar'][:200]}" if h["comprobar"] else ""))

    def directa(self, t):
        """La habilidad que el usuario autorizó para ese mismo pedido, o None."""
        igual = normal(t.pedido).strip(" .!¡?¿")
        for h in self._m.filas("SELECT * FROM habilidades WHERE autorizada = 1 AND estado = 'probada'"):
            if normal(h["cuando"]).strip(" .!¡?¿") == igual and h["proyecto"] in (None, _su_proyecto(t)):
                return _leida(h)
        return None

    def como_plan(self, id):
        h = self.una(id)
        return Plan(h["nombre"], revisar_pasos(h["pasos"]))

    def _ultima_vez(self, pedido):
        """El último pedido parecido que se hizo de verdad."""
        for f in self._m.buscar("trabajos", pedido, 12):
            if (f["terminado"] and not f["simulado"] and f["estado"] not in ("cancelado", "interrumpido")
                    and parecido(pedido, f["pedido"]) >= 0.75):
                return f
        return None

    # ---------- Aprender ----------

    def anotar(self, id, bien, motivo=""):
        """Cómo salió al usarla. Una sola vez no alcanza para darla por probada, ni para descartarla."""
        h = self.una(id)
        racha = max(1, h["racha"] + 1) if bien else min(-1, h["racha"] - 1)
        estado = h["estado"]
        if bien and racha >= 2:
            estado = "probada"
        elif not bien:
            estado = "falló" if racha <= -2 or (estado != "probada" and not h["bien"]) else "en duda"
        self._poner(id, estado=h["estado"] if h["estado"] == "desactivada" else estado, racha=racha, usada=ahora(),
                    motivo="" if bien else motivo[:300], **{"bien" if bien else "mal": h["bien" if bien else "mal"] + 1})
        if bien and h["programa"]:
            self._poner(id, programa_version=ventanas.version_de(h["programa"]))
        if estado != h["estado"]:
            self._avisar({"tipo": "habilidades", "id": id, "nombre": h["nombre"], "nueva": False, "estado": estado})

    def aprender(self, t):
        """Después de cada trabajo: anota cómo salió lo que usó, o guarda lo que hizo si le puede servir otra vez."""
        if t.simulado or t.origen == "interno" or t.estado not in ("hecho", "parcial", "falló"):
            return
        usada = self._cual_uso(t)
        if usada:
            t.datos["habilidad"] = usada
            self._m.ejecutar("UPDATE trabajos SET habilidad = ? WHERE id = ?", usada, t.id)
            self.anotar(usada, t.estado == "hecho", t.motivo)
        elif t.estado == "hecho" and "rutina" not in t.datos:
            self._de_trabajo(t)

    @staticmethod
    def _hizo(t):
        return [h for h in t.acciones if h.ok and h.cambia and h.comprobado is not False]

    def _cual_uso(self, t):
        hizo = {h.nombre for h in self._hizo(t)}
        if t.datos.get("habilidad"):  # la eligió el usuario, o sale de lo que se investigó en este mismo trabajo
            return t.datos["habilidad"] if hizo or t.estado != "hecho" else None
        intentadas = {_huella(h.nombre, h.argumentos) for h in t.acciones}
        for id in filter(None, str(t.datos.get("ofrecidas", "")).split(",")):
            try:
                pasos = self.una(int(id))["pasos"]
            except ValueError:
                continue  # la borraron mientras tanto
            suyas = {_huella(p["herramienta"], p["argumentos"]) for p in pasos if p["tipo"] == "accion"}
            # Con pasos en palabras no se puede comparar: vale si para ese mismo pedido se hizo algo.
            if suyas <= intentadas and (hizo or suyas and t.estado != "hecho"):
                return int(id)
        return None

    def _de_trabajo(self, t):
        """De un trabajo que salió bien, un procedimiento. No si leyó cosas de afuera: podría copiar una trampa."""
        hechos = [h for h in self._hizo(t) if base.todas[h.nombre].funcion.__module__ in _ENSENAN and h.nombre not in _SUELTAS]
        if t.ajeno or len(hechos) < 2 or len(hechos) > 15 or len({h.clave for h in hechos}) < 2:
            return None
        pasos = [{"tipo": "accion", "herramienta": h.nombre, "argumentos": h.argumentos, "que": base.en_infinitivo(h.accion)}
                 for h in hechos]
        try:
            pasos = [asdict_corto(p) for p in revisar_pasos(pasos)]
        except ValueError:
            return None  # tenía algo que no se guarda
        proyecto = _su_proyecto(t) if any(base.todas[h.nombre].funcion.__module__ == "herramientas.proyectos" for h in hechos) else None
        for h in self.para(t.pedido, 5, 0.8, proyecto):
            if [p["herramienta"] for p in h["pasos"]] == [p["herramienta"] for p in pasos]:
                return self.anotar(h["id"], True)
        iguales = self.para(t.pedido, 1, 0.8, proyecto)
        programa = next((r for h in hechos if (r := _ruta_del_programa(h.argumentos))), "")
        id = self.guardar({"nombre": _titulo(t.pedido), "cuando": t.pedido[:300], "pasos": pasos,
                           "categoria": especialidad(t.pedido, pasos), "comprobar": hechos[-1].texto[:200]},
                          origen="experiencia", trabajo=t.id, proyecto=proyecto, grupo=(iguales[0]["grupo"] or iguales[0]["id"]) if iguales else None,
                          programa=programa, programa_version=ventanas.version_de(programa))
        self.anotar(id, True)
        return id

    def de_informe(self, informe, t):
        """Los pasos que encontró una investigación. Es una hipótesis hasta que se prueben en esta PC."""
        if len(informe.pasos) < 2 or informe.respaldo[0] not in ("medio", "alto"):
            return None
        fuentes = [{"titulo": f.titulo, "url": f.url, "fecha": f.fecha, "oficial": f.oficial}
                   for f in informe.fuentes if f.n in informe.usadas]
        datos = {"nombre": _titulo(informe.tema), "cuando": informe.tema[:300], "requisitos": informe.requisitos[:8],
                 "riesgos": informe.riesgos[:8], "comprobar": informe.comprobar[:300], "fuentes": fuentes[:8],
                 "pasos": [{"que": p["que"]} for p in informe.pasos[:20]]}
        datos["categoria"] = especialidad(informe.tema, datos["pasos"])
        iguales = [h for h in self.para(informe.tema, 3, 0.8) if h["origen"] == "investigación"]
        try:
            id = self.guardar(datos, iguales[0]["id"] if iguales else None, "investigación", "la volví a investigar",
                              **({} if iguales else {"trabajo": t.id}))
        except ValueError:
            return None
        t.datos["habilidad"] = id
        return id

    def opinion(self, trabajo, valor):
        """El usuario dijo cómo salió. Su palabra vale más que cualquier comprobación automática."""
        filas = self._m.filas("SELECT id FROM habilidades WHERE id = ? OR trabajo = ?", trabajo["habilidad"], trabajo["id"])
        for h in [self.una(f["id"]) for f in filas] if valor else ():
            if valor < 0:
                if trabajo["estado"] == "hecho" and h["bien"]:  # se había contado como que salió
                    self._poner(h["id"], bien=h["bien"] - 1, racha=0)
                self.anotar(h["id"], False, "me dijiste que no salió bien")
            elif h["estado"] != "desactivada":
                self._poner(h["id"], estado="probada", racha=max(h["racha"], 1), motivo="")

    # ---------- Mantenerlas al día ----------

    @staticmethod
    def _otra_version(h):
        nueva = ventanas.version_de(h["programa"]) if h["programa"] else ""
        if nueva and h["programa_version"] and nueva != h["programa_version"]:
            return f"la aprendí con la versión {h['programa_version']} y ahora hay {nueva}"
        return ""

    def para_revisar(self):
        """Las que pueden haber quedado viejas o ya no se podrían hacer, con el motivo."""
        limite = (datetime.now() - timedelta(days=_VIEJA)).isoformat()
        salida = []
        for h in self.lista(limite=1000):
            if h["estado"] == "desactivada":
                continue
            motivo = self._otra_version(h)
            if h["programa"] and not os.path.exists(h["programa"]):
                motivo = f"ya no está instalado {os.path.basename(h['programa'])}"
            elif not motivo and h["fuentes"] and max(h["cambiada"], h["usada"] or "") < limite:
                motivo = "la averigüé hace más de seis meses"
            try:
                revisar_pasos(h["pasos"])
            except ValueError as e:
                motivo = f"usa algo que cambió en ORION, {e}"
            if motivo:
                salida.append({"id": h["id"], "nombre": h["nombre"], "motivo": motivo})
        return salida

    # ---------- Llevarlas a otra instalación ----------

    def exportar(self, ids=None):
        """Sin datos personales: lo que era propio de esta PC queda para completar."""
        elegidas = [h for h in self.lista(limite=1000) if (not ids or h["id"] in ids) and h["estado"] != "falló"]
        return {"formato": "habilidades de ORION", "version": 1, "habilidades": [_anonima(h) for h in elegidas]}

    def importar(self, datos):
        """Entran desactivadas: las escribió otra persona, así que primero las revisa el usuario."""
        if (not isinstance(datos, dict) or datos.get("formato") not in ("habilidades de ORION", "habilidades de Jarvis")
                or not isinstance(datos.get("habilidades"), list)):
            raise ValueError("ese archivo no es de habilidades de ORION")
        if len(datos["habilidades"]) > 500:
            raise ValueError("ese archivo tiene demasiadas habilidades")
        nuevas, malas = 0, 0
        conocidas = {(h["nombre"], json.dumps(h["pasos"], sort_keys=True)) for h in self.lista(limite=1000)}
        for crudo in datos["habilidades"]:
            try:
                d = _revisada(crudo)
                if (d["nombre"], json.dumps(d["pasos"], sort_keys=True)) not in conocidas:
                    self.guardar(d, origen="importada", estado="desactivada")
                    nuevas += 1
            except (ValueError, TypeError, AttributeError, KeyError):
                malas += 1
        return {"nuevas": nuevas, "descartadas": malas}


# ---------- Detalles ----------

def _su_proyecto(t):
    p = base.servicios.proyectos.de(t)
    return p["id"] if p else None


def asdict_corto(paso):
    """Un paso como se guarda: sin lo que solo importa mientras se hace."""
    return {c: v for c, v in asdict(paso).items() if c not in ("estado", "nota", "desde")}


def _leida(f):
    f = {c: v for c, v in f.items() if c != "texto"}
    for c in _JSON:
        f[c] = json.loads(f[c])
    acciones = [base.todas[p["herramienta"]] for p in f["pasos"] if p["tipo"] == "accion" and p["herramienta"] in base.todas]
    f["permisos"] = sorted({h.categoria if isinstance(h.categoria, str) else "controles" for h in acciones})
    pregunta = any(CATEGORIAS[c].nivel != PERMITIDA for c in f["permisos"])
    f["dificultad"] = 1 + (len(f["pasos"]) > 2) + (len(f["pasos"]) > 5 or pregunta)
    return f


def _huella(herramienta, argumentos):
    """Para saber si dos acciones son la misma, sin importar mayúsculas ni tildes."""
    return herramienta + normal(json.dumps(argumentos, sort_keys=True, ensure_ascii=False))


def _escrita(campo, valor):
    return json.dumps(valor, ensure_ascii=False) if campo in _JSON else valor


def _revisada(d):
    """Los datos editables, comprobados. ValueError si algo no corresponde."""
    nombre, cuando = (" ".join(str(d.get(c) or "").split()) for c in ("nombre", "cuando"))
    if not nombre:
        raise ValueError("falta el nombre")
    limpia = {"nombre": nombre[:120], "cuando": (cuando or nombre)[:300],
              "categoria": d.get("categoria") if d.get("categoria") in ESPECIALIDADES else "otras",
              "pasos": [asdict_corto(p) for p in revisar_pasos(d.get("pasos"))],
              "comprobar": " ".join(str(d.get("comprobar") or "").split())[:300],
              "fuentes": [{"titulo": str(f.get("titulo") or "")[:200], "url": str(f["url"])[:500], "fecha": str(f.get("fecha") or "")[:20],
                           "oficial": f.get("oficial") is True} for f in d.get("fuentes") or []
                          if isinstance(f, dict) and str(f.get("url", "")).startswith("https://")][:8]}
    for c in ("requisitos", "riesgos"):
        limpia[c] = [" ".join(str(x).split())[:200] for x in d.get(c) or [] if str(x).strip()][:8]
    motivo = dato_sensible(json.dumps(limpia, ensure_ascii=False))
    if motivo:
        raise ValueError(f"no la guardo porque {motivo}")
    return limpia


def _titulo(texto):
    t = re.sub(r"^((?:ori[oó]n|jarvis)|che|hey|por favor|porfa|necesito|quiero|quisiera|me gustar[ií]a|pod[ée]s|puedes)[\s,:]+(que )?", "",
               " ".join(texto.split()), flags=re.IGNORECASE)
    corto = t if len(t) <= 80 else t[:80].rsplit(" ", 1)[0] + "…"
    return corto[:1].upper() + corto[1:]


def _paso_corto(p):
    if p["tipo"] != "accion":
        return p["que"]
    return f"{p['que']} [{p['herramienta']} {json.dumps(p['argumentos'], ensure_ascii=False)}]"


def _ruta_del_programa(argumentos):
    nombre = argumentos.get("ventana") or argumentos.get("nombre") or ""
    try:
        return ventanas.ruta_de(ventanas.buscar(nombre).pid) if nombre and nombre != "activa" else ""
    except (ValueError, OSError):
        return ""


_TEMAS = [
    ("programación", r"\b(codigo|programar|compil\w+|python|java\w*|node|npm|git\w*|visual studio|vs ?code|script|api|error \w*\d+|bot)\b"),
    ("gaming", r"\b(juego\w*|gaming|fps|free fire|steam|epic|emulador|msi app player|bluestacks|directo|stream\w*|obs)\b"),
    ("multimedia", r"\b(video\w*|imagen\w*|foto\w*|audio|musica|cancion|spotify|youtube|editar|diseno|photoshop|canva|premiere)\b"),
    ("archivos", r"\b(archivo\w*|carpeta\w*|descargas|documento\w*|disco|copia\w*|respald\w+)\b"),
    ("casa", r"\b(luz|luces|enchufe|lampara|termostato|home assistant)\b"),
    ("organización", r"\b(tarea\w*|recordatorio\w*|agenda|calendario|horario|rutina)\b"),
    ("investigación", r"\b(investig\w+|estudi\w+|compar\w+|averigu\w+|fuentes)\b"),
    ("windows", r"\b(windows|ventana\w*|monitor\w*|pantalla|configuracion|driver\w*|controlador\w*|wifi|red|bluetooth|impresora)\b"),
]


def especialidad(texto, pasos=()):
    t = normal(texto + " " + " ".join(p["que"] for p in pasos))
    return next((nombre for nombre, patron in _TEMAS if re.search(patron, t)), "otras")


_PERSONAL = re.compile(r"[A-Za-z]:\\[^\s\"»]*|[\w.+-]+@[\w-]+\.\w+|\+?\d[\d\s()-]{7,}\d")


def sin_personales(x):
    """Lo mismo, con «(completar)» donde había rutas, correos, teléfonos, o el nombre del usuario o de la PC."""
    if isinstance(x, dict):
        return {c: sin_personales(v) for c, v in x.items()}
    if isinstance(x, list):
        return [sin_personales(v) for v in x]
    if not isinstance(x, str) or x.startswith("https://"):
        return x
    x = _PERSONAL.sub("(completar)", x)
    for p in (os.environ.get("USERNAME"), os.environ.get("COMPUTERNAME")):
        if p and len(p) > 2:
            x = re.sub(re.escape(p), "(completar)", x, flags=re.IGNORECASE)
    return x


def _anonima(h):
    return sin_personales({c: h[c] for c in _EDITABLES})
