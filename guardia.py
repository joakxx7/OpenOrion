"""Una vez por día mira la salud de la PC, y avisa solo si apareció un problema que el usuario todavía no vio."""

import threading
import time
from datetime import date

from windows import salud

_AREAS = ("discos", "errores", "seguridad")
_AL_EMPEZAR = 180  # segundos: recién encendida, la PC tiene otras cosas que hacer


class Guardia:
    def __init__(self, memoria, ajustes, gaming, avisar):
        self._memoria, self._ajustes, self._gaming, self._avisar = memoria, ajustes, gaming, avisar
        self._desde = time.monotonic() + _AL_EMPEZAR

    def revisar(self):
        """La llama el vigilante cada pocos segundos; casi siempre no hay nada que hacer."""
        hoy = date.today().isoformat()
        if time.monotonic() < self._desde or self._gaming.activo or not self._ajustes["avisos.salud"] or self._memoria.meta("salud_dia") == hoy:
            return
        self._memoria.meta("salud_dia", hoy)
        threading.Thread(target=self.mirar, daemon=True, name="salud").start()

    def mirar(self):
        vistas = self._memoria.meta("salud_vista") or []
        nuevos = [h for area in salud.revisar(_AREAS).values() for h in area if h.clave and h.clave not in vistas]
        if not nuevos:
            return
        self._memoria.meta("salud_vista", (vistas + [h.clave for h in nuevos])[-300:])
        grave = nuevos[0]
        self._avisar({"tipo": "aviso", "titulo": "Encontré un problema en la PC" if len(nuevos) == 1 else f"Encontré {len(nuevos)} problemas en la PC",
                      "texto": f"{grave.que}. {grave.consejo}".strip(". ") + ".", "panel": "equipo"})
