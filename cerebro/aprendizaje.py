"""Aprendizaje y autorreflexión, después de cada pedido.

Lo único que cambia son recuerdos y habilidades, que el usuario puede ver, corregir y borrar. Nunca toca el
código, los ajustes ni los permisos.
"""

import json
import re
import threading

from cerebro.motores import ErrorMotor, Mensaje, Pedido
from cerebro.trabajos import Cancelado, Trabajo
from memoria import dato_sensible, normal

_PISTAS = re.compile(
    r"\b(siempre|nunca|prefiero|me gusta|no me gusta|odio|de ahora en (mas|adelante)|la proxima|te dije|no era|eso no|"
    r"te equivocaste|esta mal|mal hecho|cuando te (pida|diga)|acostumbrate|en vez de|mi [\w ]{2,25} (es|se llama)|"
    r"trabajo (en|de|como)|estudio|me llamo|vivo en|estoy (haciendo|armando|preparando)|mi proyecto)\b")

_QUE_GUARDAR = {"type": "object", "required": ["guardar", "texto", "tipo"], "properties": {
    "guardar": {"type": "boolean"}, "texto": {"type": "string"},
    "tipo": {"type": "string", "enum": ["preferencia", "correccion", "persona", "proyecto", "programa", "dato"]}}}

_EXTRAER = """El usuario le habló a su asistente. Decide si dijo algo sobre sí mismo que convenga recordar por mucho \
tiempo: una preferencia, una corrección a cómo se hacen las cosas, una persona, un proyecto o un programa que usa. No \
sirven los pedidos de una sola vez, las tareas ni lo que solo valía en ese momento. Nunca contraseñas ni claves. Si \
sirve, escríbelo como una frase completa sobre «el usuario», sin agregar nada que no haya dicho. Contesta con un JSON."""


class Aprendizaje:
    def __init__(self, memoria, motor, ajustes, habilidades, avisar):
        self._memoria, self._motor, self._ajustes, self._avisar = memoria, motor, ajustes, avisar
        self._habilidades = habilidades
        self._interno = None

    def interrumpir(self):
        """Llega un pedido del usuario: el modelo es para él."""
        if self._interno:
            self._interno.cancelar()

    def despues(self, trabajo):
        """Lo llama Trabajos cuando uno termina, haya salido bien o mal."""
        if trabajo.simulado:
            return None
        self._habilidades.aprender(trabajo)
        self._lecciones(trabajo)
        if trabajo.estado in ("cancelado", "en pausa"):
            return None
        quiso_guardar = any(h.nombre in ("recordar_dato", "corregir_recuerdo") for h in trabajo.acciones)
        if (quiso_guardar or trabajo.origen != "charla" or trabajo.ajeno or not self._ajustes["segundo_plano"]
                or self._motor.reducido or self._motor.suspendido or not _PISTAS.search(normal(trabajo.pedido))
                or dato_sensible(trabajo.pedido)):  # el pedido también quedaría escrito en el origen del recuerdo
            return None
        self._interno = Trabajo(trabajo.pedido, "interno")
        self._interno.datos["proyecto"] = trabajo.datos.get("proyecto") or None
        hilo = threading.Thread(target=self._extraer, args=(self._interno,), daemon=True)
        hilo.start()
        return hilo

    def _extraer(self, t):
        try:
            r = self._motor.responder(Pedido(_EXTRAER, [Mensaje("usuario", t.pedido)], t, esquema=_QUE_GUARDAR, maximo=200))
            dato = json.loads(r.texto)
            if dato["guardar"] and len(dato["texto"]) > 8:
                # Lo dedujo el modelo: queda como suposición hasta que el usuario lo confirme.
                id = self._memoria.recordar(dato["texto"], dato["tipo"], False, f"deducido de «{t.pedido[:80]}»",
                                            t.datos.get("proyecto") if dato["tipo"] == "proyecto" else None)
                self._avisar({"tipo": "recuerdo_nuevo", "id": id, "texto": dato["texto"]})
        except (Cancelado, ErrorMotor, ValueError, KeyError, TypeError):
            pass  # aprender es un extra: si no se puede, no se molesta a nadie

    def _lecciones(self, trabajo):
        """Si algo falló y después salió de otra forma, la próxima vez conviene empezar por la que sirvió."""
        fallidas = {}
        for h in trabajo.acciones:
            if h.nombre not in ("abrir_programa", "acomodar_ventana", "abrir_archivo", "leer_archivo", "clima"):
                continue
            if not h.ok:
                fallidas[h.nombre] = h
            elif h.nombre in fallidas:
                for campo, dicho in fallidas.pop(h.nombre).argumentos.items():
                    if isinstance(dicho, str) and h.argumentos.get(campo) not in (None, dicho):
                        try:
                            self._memoria.recordar(f"Cuando el usuario dice «{dicho}», lo que funciona es «{h.argumentos[campo]}»",
                                                   "leccion", False, "lo aprendí al corregir un error")
                        except ValueError:
                            pass  # tenía un dato que no se guarda


def tropiezos(memoria, dias=30):
    """Qué acciones fallan más, para saber qué mejorar."""
    return memoria.filas(
        "SELECT herramienta, count(*) veces, sum(estado = 'falló') fallas, max(CASE WHEN estado = 'falló' THEN resultado END) "
        "ultimo_motivo FROM acciones WHERE momento > datetime('now', 'localtime', ?) GROUP BY herramienta "
        "HAVING fallas > 0 ORDER BY fallas DESC LIMIT 10", f"-{dias} days")
