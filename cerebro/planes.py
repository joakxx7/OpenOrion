"""Proyectos con tareas, plazos y dependencias: qué se puede hacer ya, qué espera a otra cosa y qué está por vencer.

Las tareas viven en la agenda, como cualquier otra: cada una sabe de qué proyecto es y de cuáles depende.
"""

import json
import re
from datetime import datetime

from fechas import en_dia, interpretar
from memoria import normal


class Planes:
    def __init__(self, memoria):
        self._memoria = memoria

    def _tareas(self, nombre=None):
        """Todas las de ese proyecto que no se cancelaron, o las de todos."""
        filas = self._memoria.filas("SELECT * FROM agenda WHERE tipo = 'tarea' AND lista IS NOT NULL AND estado != 'cancelada' ORDER BY id")
        return [{**f, "depende": json.loads(f["depende"] or "[]")} for f in filas if nombre is None or normal(f["lista"]) == normal(nombre)]

    def armar(self, nombre, tareas):
        """tareas: «qué | cuándo vence | después de cuál». Devuelve (códigos nuevos, advertencias)."""
        nombre = " ".join(nombre.split())
        ya = {normal(f["texto"]): f for f in self._tareas(nombre)}
        nuevas = []
        for t in tareas:
            que, vence, despues = ([x.strip() for x in str(t).split("|")] + ["", ""])[:3]
            if not que:
                raise ValueError(f"a «{t}» le falta decir qué hay que hacer")
            if normal(que) in ya or normal(que) in [normal(x[0]) for x in nuevas]:
                continue
            nuevas.append((que, self._vence(vence), [x.strip() for x in despues.replace(";", ",").split(",") if x.strip()]))
        if not nuevas:
            raise ValueError(f"esas tareas ya estaban en {nombre}")
        orden = [normal(x[0]) for x in nuevas]
        esperan, sueltas = {normal(que): [] for que in [x[0] for x in nuevas]}, []
        for que, _, despues in nuevas:
            for d in despues:
                cual = self._cual(d, [*orden, *ya], que)
                esperan[normal(que)] += [cual] if cual else []
                sueltas += [] if cual else [f"no anoté que «{que}» va después de «{d}»: esa no es una de las tareas"]
        self._sin_vueltas(esperan)
        ids = {k: f["id"] for k, f in ya.items()}
        for que, vence, _ in nuevas:
            ids[normal(que)] = self._memoria.agendar("tarea", que, vence, lista=nombre)
        for k, de in esperan.items():
            if de:
                self._memoria.ejecutar("UPDATE agenda SET depende = ? WHERE id = ?", json.dumps([ids[d] for d in de]), ids[k])
        cuando = {**{k: f["cuando"] for k, f in ya.items()}, **{normal(q): v for q, v, _ in nuevas}}
        dicho = {**{k: f["texto"] for k, f in ya.items()}, **{normal(q): q for q, _, _ in nuevas}}
        ojo = [f"«{dicho[k]}» vence antes que «{dicho[d]}», de la que depende" for k, de in esperan.items() for d in de
               if cuando[k] and cuando[d] and cuando[k] < cuando[d]]
        return [ids[k] for k in orden], ojo + sueltas

    @staticmethod
    def _vence(dicho):
        if normal(dicho).strip(" .-") in ("", "no", "sin fecha", "nada", "ninguna", "no vence"):
            return None
        return interpretar(dicho.removeprefix("para ").removeprefix("antes d"), temprano=(20, 0)).isoformat()

    @staticmethod
    def _cual(dicho, hay, que):
        """La tarea de la que depende, por su nombre, una parte, o su número en la lista. None si no es ninguna."""
        k = re.sub(r"^(?:despues|luego) de(?:l| la| los| las)? ", "", normal(dicho).strip(" .«»\""))
        if k.isdigit() and 0 < int(k) <= len(hay):
            return hay[int(k) - 1]
        halladas = [x for x in hay if x == k] or [x for x in hay if k in x or x in k]
        return halladas[0] if len(halladas) == 1 and halladas[0] != normal(que) else None

    @staticmethod
    def _sin_vueltas(esperan):
        listas, faltan = set(), dict(esperan)
        while faltan:
            ahora = [k for k, de in faltan.items() if all(d in listas or d not in esperan for d in de)]
            if not ahora:
                raise ValueError(f"esas tareas se esperan entre sí y ninguna podría empezar: {', '.join(faltan)}")
            listas.update(ahora)
            for k in ahora:
                del faltan[k]

    # ---------- Cómo van ----------

    def espera(self, fila):
        """Los nombres de lo que falta terminar antes de poder hacer esa."""
        de = fila["depende"] if isinstance(fila["depende"], list) else json.loads(fila["depende"] or "[]")
        return [f["texto"] for d in de for f in self._memoria.filas("SELECT texto FROM agenda WHERE id = ? AND estado = 'pendiente'", d)]

    def libera(self, fila):
        """Lo que se puede empezar ahora que esa se terminó."""
        return [f["texto"] for f in self._tareas(fila["lista"]) if f["estado"] == "pendiente" and fila["id"] in f["depende"] and not self.espera(f)] if fila["lista"] else []

    def lista(self):
        """Los que tienen algo pendiente, cada uno con sus tareas: primero lo que se puede hacer, y dentro de eso lo que vence antes."""
        proyectos = {}
        for f in self._tareas():
            p = proyectos.setdefault(normal(f["lista"]), {"nombre": f["lista"], "hechas": 0, "total": 0, "tareas": []})
            p["total"] += 1
            if f["estado"] != "pendiente":
                p["hechas"] += 1
                continue
            p["tareas"].append({"id": f["id"], "codigo": f"T{f['id']}", "texto": f["texto"], "cuando": f["cuando"], "espera": self.espera(f),
                                "vencida": bool(f["cuando"] and datetime.fromisoformat(f["cuando"]).date() < datetime.now().date())})
        for p in proyectos.values():
            p["tareas"].sort(key=lambda t: (bool(t["espera"]), t["cuando"] or "9999", t["id"]))
        return [p for p in proyectos.values() if p["tareas"]]

    def en_palabras(self, nombre=None):
        """Todos los que tienen algo pendiente, o ese."""
        return "\n".join(f"Proyecto {p['nombre']}, {p['hechas']} de {p['total']} hechas: " + "; ".join(
            f"{t['codigo']}: {t['texto']}" + (f" ({'venció' if t['vencida'] else 'vence'} {en_dia(t['cuando'])})" if t["cuando"] else "")
            + (f", espera a {', '.join(t['espera'])}" if t["espera"] else "") for t in p["tareas"]) for p in self.lista() if nombre is None or normal(p["nombre"]) == normal(nombre))
