"""Lo que ORION aprendió, en archivos que se leen con cualquier programa, dentro de la carpeta que diga el usuario."""

import json
import re
import time
from pathlib import Path

from fechas import en_palabras
from memoria import raices

CARPETA = "Lo que aprendió ORION"  # siempre adentro de una propia: así no se mezcla con los archivos del usuario
_CADA = 300                        # segundos entre una puesta al día y otra


def _nombre(texto):
    return re.sub(r'[\\/:*?"<>|\s]+', " ", texto)[:90].strip(" .") or "Sin título"


def _de_eso(texto, buscado):
    return not buscado or len(buscado & raices(texto)) >= max(1, len(buscado) * 0.6)


def _informe(f):
    """Una investigación o un estudio entero, con de dónde salió cada cosa."""
    d = json.loads(f["informe"])
    filas = [f"# {f['tema']}", "", f"Lo aprendí {en_palabras(f['momento'])}, en internet.", "", d.get("resumen") or ""]
    filas += [f"- {i}" for i in d.get("ideas") or []]
    for p in d.get("partes") or [{**d, "tema": ""}]:
        if not p.get("respuesta"):
            continue
        filas += ["", f"## {p['tema']}"] * bool(p["tema"]) + ["", p["respuesta"]]
        filas += [""] * bool(p.get("pasos")) + [f"{n}. {x['que']}" for n, x in enumerate(p.get("pasos") or [], 1)]
        usadas = [x for x in p.get("fuentes") or [] if x["n"] in (p.get("usadas") or [])]
        filas += ["", "De dónde salió:", *(f"- [{x['titulo'][:90]}]({x['url']})" for x in usadas)] if usadas else []
    return re.sub(r"\n{3,}", "\n\n", "\n".join(filas)).strip() + "\n"


def _receta(h):
    filas = [f"# {h['nombre']}", "", f"Sirve para: {h['cuando']}", f"Estado: {h['estado']}. Salió bien {h['bien']} veces y mal {h['mal']}.", ""]
    filas += [f"{n}. {p['que']}" for n, p in enumerate(h["pasos"], 1)]
    for titulo, campo in (("Hace falta", "requisitos"), ("Cuidado con", "riesgos")):
        filas += ["", f"{titulo}:", *(f"- {x}" for x in h[campo])] if h[campo] else []
    filas += ["", f"Para saber si salió bien: {h['comprobar']}"] if h["comprobar"] else []
    filas += ["", "De dónde salió:", *(f"- [{x['titulo'] or x['url']}]({x['url']})" for x in h["fuentes"])] if h["fuentes"] else []
    return "\n".join(filas) + "\n"


class Aprendido:
    def __init__(self, memoria, habilidades):
        self._memoria, self._habilidades, self._proxima = memoria, habilidades, 0

    def archivos(self, tema=""):
        """{ruta dentro de la carpeta: contenido}. tema: solo lo que tenga que ver con eso."""
        de, salida = raices(tema), {}
        recuerdos = [r for r in self._memoria.recuerdos() if _de_eso(r["texto"], de)]
        if recuerdos:
            salida["Lo que sé de ti.md"] = "\n".join(["# Lo que sé de ti", "", *(f"- {r['texto']}{'' if r['confirmado'] else ' (lo supongo)'}" for r in recuerdos)]) + "\n"
        for f in self._memoria.filas("SELECT * FROM investigaciones WHERE estado = 'terminada' ORDER BY id"):
            if _de_eso(f["tema"], de):
                salida[f"Lo que estudié/{_nombre(f['tema'])}.md"] = _informe(f)  # de un mismo tema queda lo último
        for h in reversed(self._habilidades.lista()):
            if h["estado"] != "desactivada" and _de_eso(f"{h['nombre']} {h['cuando']}", de):
                salida[f"Cómo se hacen cosas/{_nombre(h['nombre'])}.md"] = _receta(h)
        return salida

    def guardar(self, carpeta, tema=""):
        """Lo deja en esa carpeta. Devuelve (dónde, qué archivos hay, cuántos cambiaron)."""
        lugar, todos, cambiaron = Path(carpeta) / CARPETA, self.archivos(tema), 0
        for nombre, texto in todos.items():
            p = lugar / nombre
            if not p.is_file() or p.read_text("utf-8", "replace") != texto:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(texto, encoding="utf-8")
                cambiaron += 1
        return lugar, list(todos), cambiaron

    @property
    def donde(self):
        """La carpeta donde el usuario quiere tener siempre todo al día, o ''."""
        return self._memoria.meta("carpeta_aprendido") or ""

    def siempre(self, carpeta):
        self._memoria.meta("carpeta_aprendido", str(carpeta or ""))
        self._proxima = 0

    def revisar(self):
        """Cada pocos segundos: si hay algo nuevo, lo suma a esa carpeta. Si es de un disco que no está conectado, espera."""
        if time.monotonic() >= self._proxima and self.donde and self._memoria.guarda() and Path(self.donde).is_dir():
            self._proxima = time.monotonic() + _CADA
            self.guardar(self.donde)
