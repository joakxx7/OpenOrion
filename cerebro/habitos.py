"""Hábitos: lo que el usuario pide casi siempre a la misma hora, para ofrecerle hacerlo solo. Sale de contar lo que ya está en el
historial: no usa el modelo, y no programa nada hasta que el usuario dice que sí."""

import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import median

from cerebro import decision
from fechas import siguiente
from memoria import normal, parecido, raices

_DIAS, _VECES, _MARGEN = 30, 4, 60  # cuántos días mira, en cuántos distintos tuvo que pasar y cuántos minutos puede variar la hora
# Lo que puede ofrecer hacer solo: se ve enseguida y se deshace fácil.
_SIRVEN = {"abrir_programa", "abrir_web", "abrir_archivo", "poner_volumen", "modo_gaming", "control_multimedia", "ejecutar_rutina", "controlar_dispositivo"}
_CADA = {"diario": "todos los días", "laborables": "de lunes a viernes", "semanal": "todas las semanas"}
_AVISO = "recordatorio:"


class Habitos:
    def __init__(self, memoria, avisar):
        self._memoria, self._avisar = memoria, avisar
        self._ofertas = {}  # las que esperan que el usuario conteste

    def despues(self, trabajo):
        """Terminó un pedido de la charla. Si ya es costumbre, ofrece hacerlo solo: una oferta por día, y nunca dos veces la misma."""
        hoy = date.today().isoformat()
        if trabajo.origen != "charla" or self._memoria.meta("habito_ofrecido") == hoy:
            return
        vistas = self._memoria.meta("habitos_vistos") or []
        oferta = next((o for o in self.costumbres() if o["clave"] not in vistas), None)
        if oferta:
            self._memoria.meta("habito_ofrecido", hoy)
            self._memoria.meta("habitos_vistos", [*vistas, oferta["clave"]][-200:])
            self._ofertas[oferta["clave"]] = oferta
            self._avisar({"tipo": "habito", **{c: oferta[c] for c in ("clave", "texto", "si")}})

    def contestar(self, clave, acepta):
        oferta = self._ofertas.pop(clave, None)
        if not acepta:
            return
        if not oferta:
            raise ValueError("esa propuesta ya no está: pídemelo y lo programo")
        self._memoria.agendar(oferta["tipo"], oferta["pedido"], siguiente(oferta["ultima"], oferta["repetir"]), oferta["repetir"])

    def costumbres(self):
        """Lo que pide casi siempre a la misma hora y todavía no está programado, lo más repetido primero."""
        fijas = [x["texto"] for x in self._memoria.agenda("programada", "recordatorio") if x["repetir"] != "no"]
        salida = []
        for clave, veces in self._grupos().items():
            dicho, patron = veces[-1][1], _patron([m for m, _ in veces])
            if not patron or any(parecido(dicho, x) > 0.6 for x in fijas):
                continue
            hora, repetir, dias, ultimo = patron
            aviso = clave.startswith(_AVISO)
            salida.append({"clave": clave, "tipo": "recordatorio" if aviso else "programada", "pedido": dicho, "repetir": repetir, "dias": dias,
                           "ultima": f"{ultimo}T{hora}:00", "si": f"Sí, {_CADA[repetir]}",
                           "texto": f"Ya te recordé «{dicho}» {dias} días a eso de las {hora}. ¿Lo dejo fijo?" if aviso else
                           f"Casi siempre me pides «{dicho}» a eso de las {hora}. ¿Quieres que lo haga solo?"})
        return sorted(salida, key=lambda x: -x["dias"])

    def frecuentes(self, cuantas=2):
        """Lo que más pide, como lo dijo la última vez: la ventana lo ofrece con un clic."""
        if not self._memoria.recuerda():
            return []
        veces = [(len({m.date() for m, _ in v}), v[-1][1]) for clave, v in self._grupos().items() if not clave.startswith(_AVISO)]
        return [dicho for n, dicho in sorted(veces, key=lambda x: -x[0]) if n >= 3 and len(dicho) < 60][:cuantas]

    def temprano(self):
        """A qué hora suele empezar el día en la PC, para lo que tiene día y no hora: a las 9 estaría apagada. Sin datos, las 9."""
        primeros = [m for f in self._memoria.filas(
            "SELECT min(creado) AS primero FROM trabajos WHERE origen = 'charla' AND substr(creado, 12, 2) >= '05' AND creado > ? GROUP BY substr(creado, 1, 10)", _desde())
            if (m := _fecha(f["primero"]))]
        if len(primeros) < _VECES or not self._memoria.recuerda():
            return 9, 0
        minutos = min(14 * 60, max(6 * 60, 5 * round(median(m.hour * 60 + m.minute for m in primeros) / 5)))
        return divmod(minutos, 60)

    def _grupos(self):
        """Cada cosa que pidió, con cuándo y con qué palabras: {clave: [(momento, pedido), …]}, de la más vieja a la última."""
        acciones, grupos, desde = defaultdict(list), defaultdict(list), _desde()
        # Partimos de las charlas recientes. Sin este orden SQLite recorre todo el
        # historial de acciones para devolverlas por id, incluso las de años atrás.
        for a in self._memoria.filas(
                "SELECT a.trabajo, a.herramienta, a.argumentos FROM trabajos t CROSS JOIN acciones a ON a.trabajo = t.id "
                "WHERE t.origen = 'charla' AND t.estado = 'hecho' AND t.creado > ? "
                "AND a.estado = 'hecho' AND a.deshecho IS NULL AND a.momento > ? ORDER BY a.id", desde, desde):
            acciones[a["trabajo"]].append((a["herramienta"], _argumentos(a["argumentos"])))
        for t in self._memoria.filas("SELECT id, pedido, creado FROM trabajos INDEXED BY trabajos_de_charla "
                                     "WHERE origen = 'charla' AND estado = 'hecho' AND creado > ? ORDER BY id", desde):
            hizo = acciones.get(t["id"])
            if hizo and all(_se_puede(*x) for x in hizo):
                clave = "accion:" + json.dumps(hizo, sort_keys=True, ensure_ascii=False)
            elif not hizo and decision.parece_orden(t["pedido"]) and raices(t["pedido"]):  # solo miró algo: el clima, los pendientes
                clave = "pregunta:" + " ".join(sorted(raices(t["pedido"])))
            else:
                continue
            if momento := _fecha(t["creado"]):
                grupos[clave].append((momento, t["pedido"]))
        for a in self._memoria.filas("SELECT texto, cuando FROM agenda WHERE tipo = 'recordatorio' AND repetir = 'no' AND estado != 'cancelada' AND cuando > ? ORDER BY cuando", desde):
            if momento := _fecha(a["cuando"]):
                grupos[_AVISO + normal(a["texto"])].append((momento, a["texto"]))
        return grupos


def _fecha(valor):
    try:
        return datetime.fromisoformat(valor)
    except (ValueError, TypeError):
        return None


def _argumentos(guardados):
    """Los de una acción del registro. {} si están tapados o quedaron cortados: hasta la 3.5.2 los largos se guardaban a la mitad, y por uno solo no abría la ventana."""
    try:
        d = json.loads(guardados or "{}")
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _desde():
    return (datetime.now() - timedelta(days=_DIAS)).isoformat()


def _se_puede(herramienta, args):
    return herramienta in _SIRVEN and (herramienta != "controlar_dispositivo" or args.get("accion") in ("encender", "apagar"))


def _patron(momentos):
    """(hora, cada cuánto, cuántos días, el último día) si pasa casi siempre a la misma hora. Si no, None."""
    minutos = [(m.hour * 60 + m.minute, m.date()) for m in momentos]
    if len(minutos) < _VECES:
        return None
    # Cuenta días una sola vez por minuto de inicio. En un empate gana el primero
    # del historial. Para la mediana sí cuentan todas las repeticiones.
    por_minuto = defaultdict(set)
    for minuto, dia in minutos:
        por_minuto[minuto].add(dia)

    def cuantos(desde):
        dias = set()
        for x in range(desde, desde + _MARGEN + 1):
            if x in por_minuto:
                dias.update(por_minuto[x])
        return len(dias)

    inicio = max(por_minuto, key=cuantos)
    juntos = [(x, d) for x, d in minutos if inicio <= x <= inicio + _MARGEN]
    dias = sorted({d for _, d in juntos})
    if len(dias) < _VECES:
        return None
    semana = {d.weekday() for d in dias}
    if len(semana) == 1:
        repetir = "semanal"
    else:
        repetir = "laborables" if max(semana) < 5 else "diario"
        pudo = [d for d in (dias[0] + timedelta(days=n) for n in range((dias[-1] - dias[0]).days + 1)) if repetir == "diario" or d.weekday() < 5]
        if len(dias) < len(pudo) / 2:  # de vez en cuando no es una costumbre
            return None
    cuando = min(23 * 60 + 55, 5 * round(median(x for x, _ in juntos) / 5))
    return f"{cuando // 60:02}:{cuando % 60:02}", repetir, len(dias), dias[-1]
