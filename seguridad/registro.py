"""Registro de todo lo que ORION hizo o intentó, y cómo deshacerlo."""

import json

from memoria import ahora, dato_sensible, tapar

_reversiones = {}
_LARGO = 4000  # lo que se guarda de cada acción


def reversion(nombre):
    """Registra una función que deshace algo. Recibe los datos que guardó la herramienta."""
    def registrar(f):
        _reversiones[nombre] = f
        return f
    return registrar


def _que_entre(args):
    """Como texto, y nunca cortado a la mitad: de lo largo queda el comienzo, y se tiene que poder volver a leer."""
    def corto(x, hasta):
        if isinstance(x, dict):
            return {k: corto(v, hasta) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [corto(v, hasta) for v in x]
        return f"{x[:hasta]}…" if isinstance(x, str) and len(x) > hasta else x
    for hasta in (_LARGO, 1500, 300, 60):
        texto = json.dumps(corto(args, hasta), ensure_ascii=False, default=str)
        if len(texto) <= _LARGO:
            return texto
    return '"[demasiado largo]"'


class Registro:
    def __init__(self, memoria, avisar):
        self._m = memoria
        self._avisar = avisar
        memoria.ejecutar("UPDATE acciones SET estado = 'interrumpido', resultado = 'ORION se cerró en ese momento' "
                         "WHERE estado = 'en curso'")

    def empezar(self, trabajo, herramienta, detalle, args, permiso):
        """Antes de actuar: si se corta la luz en el medio, queda anotado que esto se había empezado."""
        limpios = "[privado]" if trabajo.reservado else tapar(args)
        # Lo sensible se busca en todo, y no solo en la parte que queda.
        argumentos = '"[dato sensible]"' if dato_sensible(json.dumps(limpios, ensure_ascii=False, default=str)) else _que_entre(limpios)
        return self._m.ejecutar(
            "INSERT INTO acciones(trabajo, momento, herramienta, detalle, argumentos, permiso, estado, resultado) "
            "VALUES (?, ?, ?, ?, ?, ?, 'en curso', '')",
            trabajo.id, ahora(), herramienta, tapar(detalle), argumentos, permiso).lastrowid

    def terminar(self, id, estado, resultado, comprobado=None, deshacer=None):
        self._m.ejecutar(
            "UPDATE acciones SET estado = ?, resultado = ?, comprobado = ?, deshacer = ? WHERE id = ?",
            estado, tapar(resultado)[:1000], None if comprobado is None else int(comprobado),
            json.dumps(deshacer, ensure_ascii=False) if deshacer else None, id)
        self._avisar({"tipo": "accion_registrada", **self.una(id)})

    def anotar(self, trabajo, herramienta, detalle, args, permiso, estado, resultado):
        """Algo que no llegó a hacerse. En modo privado no se anota: no cambió nada en la PC que haya que poder deshacer."""
        if trabajo.reservado:
            return
        self.terminar(self.empezar(trabajo, herramienta, detalle, args, permiso), estado, resultado)

    def desde(self, trabajo, momento):
        """Lo que hizo ese trabajo desde entonces, en orden."""
        return self._m.filas("SELECT herramienta, detalle, argumentos, estado, resultado FROM acciones "
                             "WHERE trabajo = ? AND momento >= ? ORDER BY id", trabajo.id, momento)

    def una(self, id):
        filas = self._m.filas("SELECT * FROM acciones WHERE id = ?", id)
        if not filas:
            raise ValueError("esa acción no está en el registro")
        return _limpia(filas[0])

    def lista(self, limite=100, texto="", estados=()):
        """estados: solo las que terminaron así. Sin eso, todas."""
        donde = f" AND estado IN ({', '.join('?' * len(estados))})" if estados else ""
        return [_limpia(f) for f in self._m.filas(
            f"SELECT * FROM acciones WHERE (detalle LIKE ? OR resultado LIKE ?){donde} ORDER BY id DESC LIMIT ?",
            f"%{texto}%", f"%{texto}%", *estados, limite)]

    def ultima_deshacible(self):
        filas = self._m.filas("SELECT id FROM acciones WHERE deshacer IS NOT NULL AND deshecho IS NULL "
                              "AND estado = 'hecho' ORDER BY id DESC LIMIT 1")
        return filas[0]["id"] if filas else None

    def deshacer(self, id):
        filas = self._m.filas("SELECT * FROM acciones WHERE id = ?", id)
        if not filas or not filas[0]["deshacer"]:
            raise ValueError("esa acción no se puede deshacer")
        if filas[0]["deshecho"]:
            raise ValueError("esa acción ya se deshizo")
        datos = json.loads(filas[0]["deshacer"])
        resultado = _reversiones[datos.pop("con")](**datos)
        self._m.ejecutar("UPDATE acciones SET deshecho = ? WHERE id = ?", ahora(), id)
        self._avisar({"tipo": "accion_registrada", **self.una(id)})
        return resultado


def _limpia(fila):
    fila["se_puede_deshacer"] = bool(fila.pop("deshacer")) and not fila["deshecho"]
    return fila
