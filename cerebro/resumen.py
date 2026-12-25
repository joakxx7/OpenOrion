"""El resumen del día: qué pidió el usuario, qué salió y qué no, qué terminó, qué le queda y qué viene mañana.

Sale de lo que ya está anotado en esta PC, sin que piense ningún modelo: no puede inventar nada. Se pide hablando, o llega solo a la hora que
el usuario elija. Lo que se hizo en modo privado no aparece.
"""

from datetime import date, datetime, timedelta

from cerebro.bienestar import en_horas
from herramientas import base

_MAXIMO = 4  # cosas por renglón: es para leerlo de un vistazo


def _juntar(cosas, maximo=_MAXIMO):
    cosas = list(dict.fromkeys(c.strip(" .") for c in cosas if c and c.strip(" .")))
    sobran = len(cosas) - maximo
    cosas = cosas[:maximo] + ([f"{sobran} más"] if sobran > 0 else [])
    return " y ".join(filter(None, (", ".join(cosas[:-1]), cosas[-1]))) if cosas else ""


def _corto(texto, largo=70):
    return texto if len(texto) <= largo else texto[:largo].rsplit(" ", 1)[0] + "…"


class Resumen:
    def __init__(self, memoria, ajustes, gaming, bienestar, avisar):
        self._m, self._ajustes, self._gaming, self._bienestar, self._avisar = memoria, ajustes, gaming, bienestar, avisar

    def del_dia(self, dia=None):
        dia = dia or date.today()
        hoy, manana, filas = dia.isoformat(), (dia + timedelta(days=1)).isoformat(), []
        pedidos = self._m.filas("SELECT id, pedido, estado, motivo, valor FROM trabajos WHERE substr(creado, 1, 10) = ? AND origen != 'interno' AND simulado = 0 "
                                "AND pedido NOT LIKE '[%' ORDER BY id", hoy)
        bien = [t for t in pedidos if t["estado"] == "hecho" and (t["valor"] or 0) >= 0]
        mal = [t for t in pedidos if t["estado"] in ("falló", "parcial", "bloqueado") or (t["valor"] or 0) < 0]
        if pedidos:
            n = len(pedidos)
            filas.append(f"Me pediste {'una cosa' if n == 1 else f'{n} cosas'}" + (f" y salieron {len(bien)}." if n > 1 else " y salió bien." if bien else "."))
        hizo = [a["detalle"] for a in self._m.filas("SELECT herramienta, detalle FROM acciones WHERE substr(momento, 1, 10) = ? AND estado = 'hecho' ORDER BY id DESC LIMIT 80", hoy)
                if (h := base.todas.get(a["herramienta"])) and not h.lee]
        if hizo:
            filas.append(f"**Estuve** {_juntar(_corto(h[:1].lower() + h[1:]) for h in hizo)}.")
        if mal:
            filas.append(f"**No salió bien:** {_juntar(f'«{_corto(t['pedido'])}»' for t in mal)}.")
        hechas = [x["texto"] for x in self._m.agenda("tarea", "recordatorio", estado="hecha", limite=60) if (x["terminado"] or "")[:10] == hoy]
        if hechas:
            filas.append(f"**Terminaste:** {_juntar(map(_corto, hechas))}.")
        pendientes = self._m.agenda("tarea", "recordatorio", "programada", "fecha")
        quedan = [x["texto"] for x in pendientes if x["tipo"] != "fecha" and x["cuando"] and x["cuando"][:10] <= hoy]
        if quedan:
            filas.append(f"**Te quedó pendiente:** {_juntar(map(_corto, quedan))}.")
        viene = [_corto(x["texto"]) + (f" a las {x['cuando'][11:16]}" if x["tipo"] != "fecha" and x["cuando"][11:16] not in ("", "00:00") else "")
                 for x in pendientes if (x["cuando"] or "")[:10] == manana]
        if viene:
            filas.append(f"**Mañana:** {_juntar(viene)}.")
        if self._ajustes["bienestar.tiempo"]:
            programas = self._bienestar.programas(dia, dia, 3)
            total = sum(f["segundos"] for f in self._m.filas("SELECT segundos FROM uso WHERE dia = ?", hoy))
            if total >= 600:
                filas.append(f"**En la PC:** {en_horas(total)}. Lo que más usaste: {_juntar(f'{p} ({en_horas(s)})' for p, s in programas if s >= 60)}.")
        if not filas:
            return "Hoy todavía no hicimos nada juntos, y no tienes nada anotado para mañana."
        return "\n".join(f"- {f}" for f in filas)

    def revisar(self, momento=None):
        """Cada pocos segundos: si llegó la hora elegida y hoy no lo mostró, lo muestra. Mientras juega, espera."""
        hora, momento = self._ajustes["resumen.hora"], momento or datetime.now()
        if hora == "no" or momento.hour < int(hora) or self._gaming.activo or not self._m.guarda():
            return False
        hoy = momento.date().isoformat()
        if self._m.meta("resumen_dia") == hoy:
            return False
        self._m.meta("resumen_dia", hoy)
        self._avisar({"tipo": "resumen_dia", "texto": self.del_dia(momento.date())})
        return True
