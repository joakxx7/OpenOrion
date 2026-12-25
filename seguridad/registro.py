"""Registro de todo lo que ORION hizo o intentó, y cómo deshacerlo."""

import json
from pathlib import Path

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


    def deshacibles(self, trabajo):
        """Lo que hizo ese trabajo y todavía se puede deshacer, de lo último a lo primero."""
        return self._m.filas("SELECT id, detalle, deshacer FROM acciones WHERE trabajo = ? AND deshacer IS NOT NULL AND deshecho IS NULL "
                             "AND estado = 'hecho' ORDER BY id DESC", trabajo)

    def deshacer_trabajo(self, trabajo):
        """Deshace todo lo de un trabajo, de atrás para adelante. Devuelve (lo que volvió, [(lo que no, por qué)])."""
        bien, mal, trabadas = [], [], []
        for a in self.deshacibles(trabajo):
            rutas = _rutas(json.loads(a["deshacer"]))
            if any(_se_tocan(x, y) for x in rutas for y in trabadas):  # lo de antes contaba con lo que no se pudo volver atrás
                mal.append((a["detalle"], "depende de algo que no pude deshacer"))
                trabadas += rutas
                continue
            try:
                self.deshacer(a["id"])
                bien.append(a["detalle"])
            except Exception as e:  # lo demás se intenta igual
                mal.append((a["detalle"], str(e) or type(e).__name__))
                trabadas += rutas
        if not bien and not mal:
            raise ValueError("de eso no queda nada que se pueda deshacer")
        return bien, mal


def _rutas(datos):
    """Las carpetas y los archivos que toca una vuelta atrás."""
    if isinstance(datos, dict):
        datos = list(datos.values())
    if isinstance(datos, list):
        return [r for x in datos for r in _rutas(x)]
    return [Path(datos)] if isinstance(datos, str) and len(datos) < 400 and datos[1:3] in (":\\", ":/") else []


def _se_tocan(una, otra):
    return una == otra or una in otra.parents or otra in una.parents


def en_palabras(bien, mal):
    """Cómo salió deshacer un trabajo entero, primero lo que no se pudo."""
    cosas = lambda n: "1 cosa" if n == 1 else f"{n} cosas"
    if not mal:
        return f"Deshice {cosas(len(bien))}: quedó como antes de ese encargo, salvo lo que no tiene vuelta atrás"
    que, por = mal[0]
    return (f"No pude deshacer {cosas(len(mal))}. «{que}»: {por.rstrip('.')}." if len(mal) == 1 else
            f"No pude deshacer {cosas(len(mal))}. La primera, «{que}»: {por.rstrip('.')}.") + (f" Sí deshice {cosas(len(bien))}" if bien else "")


def _limpia(fila):
    fila["se_puede_deshacer"] = bool(fila.pop("deshacer")) and not fila["deshecho"]
    return fila
