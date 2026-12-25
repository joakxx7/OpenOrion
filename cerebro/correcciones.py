"""Lo que el usuario dijo que estuvo mal, para no repetirlo.

No hay una tabla aparte: es su opinión sobre cada trabajo (`valor` y `nota`), lo que ORION había hecho y lo que hizo
después, si sirvió. Se borra con la charla, y también de a una en Memoria. Nunca da permisos.
"""

from datetime import datetime, timedelta

from cerebro import decision
from memoria import parecido

_IGUAL = 0.7        # cuánto se tiene que parecer un pedido a otro para que la corrección venga al caso
_ENSEGUIDA = 10     # minutos: lo que pidió después de eso ya es otra cosa


class Correcciones:
    def __init__(self, memoria):
        self._m = memoria

    def lista(self, limite=60):
        """De la más nueva a la más vieja, con lo que había hecho y lo que después sirvió."""
        filas = self._m.filas("SELECT id, pedido, nota, creado, terminado FROM trabajos WHERE valor = -1 AND simulado = 0 AND pedido != '[borrado]' "
                              "ORDER BY id DESC LIMIT ?", limite)
        return [{"id": f["id"], "pedido": f["pedido"], "nota": f["nota"] or "", "creado": f["creado"], "hizo": self._hizo(f["id"]),
                 "sirvio": self._sirvio(f)} for f in filas]

    def olvidar(self, id):
        self._m.ejecutar("UPDATE trabajos SET valor = 0, nota = '' WHERE id = ? AND valor = -1", id)

    def para(self, pedido, cuantas=2):
        """Las que vienen al caso. Si después pidió lo mismo y dijo que estuvo bien, ya está resuelto."""
        salida = []
        for f in sorted(self._m.buscar("trabajos", pedido, 25), key=lambda f: -f["id"]) if pedido.strip() else ():
            if f["simulado"] or not f["valor"] or parecido(pedido, f["pedido"]) < _IGUAL:
                continue
            if f["valor"] > 0:
                break
            salida.append(f)
        return salida[:cuantas]

    def en_contexto(self, pedido):
        """Una línea por cada una, para el modelo. Si lo está corrigiendo ahora mismo, qué fue lo que hizo."""
        if decision.opina(pedido) < 0:
            u = next(iter(self._m.filas("SELECT * FROM trabajos WHERE valor = -1 AND origen = 'charla' AND simulado = 0 ORDER BY id DESC LIMIT 1")), None)
            if not u or not _hace_poco(u["terminado"], datetime.now().isoformat()):
                return []
            return [f"- Te acaba de decir que esto salió mal: pidió «{u['pedido'][:200]}» y tú {_hiciste(self._hizo(u['id']))}. No lo repitas igual ni digas que salió bien. "
                    "Si dijo qué quería, hazlo. Si no, compara lo que pidió con lo que hiciste y arréglalo; y si no ves qué estuvo mal, pregúntaselo en una frase"]
        filas = []
        for f in self.para(pedido):
            sirvio = self._sirvio(f)
            filas.append(f"- Otra vez pidió «{f['pedido'][:160]}», {_hiciste(self._hizo(f['id']))} y te dijo que estuvo mal"
                         + (f": «{f['nota'][:200]}»" if f["nota"] else "") + ". Esta vez no hagas lo mismo"
                         + (f". Lo que después sirvió: {'; '.join(sirvio)}" if sirvio else ""))
        return filas

    def _hizo(self, id):
        return [f"{a['detalle'] or a['herramienta']}{'' if a['estado'] == 'hecho' else ' (no salió)'}"[:140] for a in self._m.filas(
            "SELECT herramienta, detalle, estado FROM acciones WHERE trabajo = ? ORDER BY id LIMIT 5", id)]

    def _sirvio(self, f):
        """Lo que hizo en el pedido siguiente, si fue enseguida, salió y no lo volvió a corregir."""
        s = next(iter(self._m.filas("SELECT id, estado, valor, creado FROM trabajos WHERE id > ? AND origen = 'charla' AND simulado = 0 ORDER BY id LIMIT 1", f["id"])), None)
        if not s or s["estado"] != "hecho" or (s["valor"] or 0) < 0 or not _hace_poco(f["terminado"] or f["creado"], s["creado"]):
            return []
        return [x for x in self._hizo(s["id"]) if not x.endswith("(no salió)")]


def _hiciste(cosas):
    return f"hiciste: {'; '.join(cosas)}" if cosas else "contestaste sin hacer nada"


def _hace_poco(antes, despues):
    try:
        return timedelta(0) <= datetime.fromisoformat(despues) - datetime.fromisoformat(antes) <= timedelta(minutes=_ENSEGUIDA)
    except (TypeError, ValueError):
        return False
