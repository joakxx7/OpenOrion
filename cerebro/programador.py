"""Autonomía: recordatorios, cumpleaños, plazos, pedidos programados y rutinas, a su hora o cuando pasa algo, con historial."""

import re
import threading
import time
from datetime import datetime, timedelta

from cerebro import decision
from cerebro.planes import Planes
from fechas import en_palabras, siguiente
from memoria import normal
from windows import entrada

_TARDE = 15 * 60  # si pasó más que esto, la PC estaba apagada: se avisa en vez de hacerlo a destiempo


_EL = re.compile(r"(?:cumple|aniversario|dia |feriado|examen|casamiento|bautismo|estreno|vencimiento)")  # «es el cumpleaños de Ana»


def _anuncio(dias, texto, cuando):
    """«Mañana es el cumpleaños de Ana. Cumple 37 años», «Hoy: Renovar el seguro». El año entre paréntesis es en el que empezó."""
    cual = "Mañana" if dias == 1 else "Hoy" if not dias else "Ayer" if dias == -1 else f"Hace {-dias} días"
    m = re.fullmatch(r"(.+?)\s*\(((?:19|20)\d\d)\)", texto.strip())
    que, anos = (m[1], cuando.year - int(m[2])) if m else (texto.strip(), 0)
    frase = f"{cual} {'es' if dias >= 0 else 'fue'} el {que[0].lower()}{que[1:]}" if _EL.match(normal(que)) else f"{cual}: {que}"
    if anos <= 0:
        return frase
    return frase + f". {'Van' if not normal(que).startswith('cumple') else 'Cumple' if dias >= 0 else 'Cumplió'} {anos} año{'s' * (anos != 1)}"


class Programador:
    def __init__(self, memoria, trabajos, rutinas, avisar):
        self._memoria, self._trabajos, self._rutinas, self._avisar = memoria, trabajos, rutinas, avisar
        self._planes = Planes(memoria)
        self.temprano = lambda: (9, 0)  # desde qué hora se le habla de lo que pasa ese día
        self._en_curso = set()
        self._fechas_invalidas = set()
        self._se_fue = None  # desde cuándo no se tocan el mouse ni el teclado
        self._cortar = threading.Event()

    def empezar(self):
        threading.Thread(target=self._vigilar, daemon=True, name="programador").start()

    def terminar(self):
        self._cortar.set()

    def _vigilar(self):
        vuelta = 0
        while not self._cortar.wait(1):
            for hacer in (self.revisar, *[self.mirar] * (vuelta % 5 == 0), *[self.fechas] * (vuelta % 60 == 20)):  # no apenas se abre, para no pisar el saludo
                try:
                    hacer()
                except Exception as e:  # un problema con una tarea no apaga los recordatorios
                    self._avisar({"tipo": "aviso_interno", "texto": f"Programador: {e}"})
            vuelta += 1

    def mirar(self):
        """Cada cinco segundos: si el usuario volvió, y qué rutinas tienen que salir."""
        quieto, volvio = entrada.segundos_sin_usar(), 0
        if quieto >= 5:
            self._se_fue = self._se_fue or time.monotonic() - quieto
        elif self._se_fue:
            volvio, self._se_fue = (time.monotonic() - self._se_fue) / 60, None
        if volvio >= 5:
            desde = (datetime.now() - timedelta(minutes=volvio)).isoformat(timespec="seconds")
            hecho = [x for x in self._trabajos.sin_ver() if (x["terminado"] or desde) >= desde]
            if hecho:
                self._avisar({"tipo": "resumen", "minutos": round(volvio), "trabajos": hecho})
        self._rutinas.revisar(volvio)

    def _cuando(self, x):
        """Una fecha local dañada no debe bloquear la agenda ni lanzar un pedido a destiempo."""
        try:
            fecha = datetime.fromisoformat(x["cuando"])
            if fecha.tzinfo is None:
                self._fechas_invalidas.discard(x["id"])
                return fecha
        except (ValueError, TypeError):
            pass
        if x["id"] not in self._fechas_invalidas:
            self._fechas_invalidas.add(x["id"])
            self._avisar({"tipo": "aviso_interno", "texto": f"Revisa la fecha de la entrada {x['id']} de la agenda. No pude interpretarla."})
        return None

    def revisar(self):
        for x in self._memoria.vencidas():
            if x["id"] in self._en_curso:
                continue
            cuando = self._cuando(x)
            if cuando is None:
                continue
            tarde = (datetime.now() - cuando).total_seconds() > _TARDE
            if x["tipo"] == "recordatorio":
                self._avisar({"tipo": "recordatorio", "id": x["id"], "texto": x["texto"],
                              "cuando": en_palabras(x["cuando"]) if tarde else ""})
                self._cerrar(x, "avisado")
            elif tarde:
                self._avisar({"tipo": "recordatorio", "id": x["id"], "cuando": en_palabras(x["cuando"]),
                              "texto": f"Quedó sin hacer porque la PC estaba apagada: {x['texto']}"})
                self._cerrar(x, "no se hizo: la PC estaba apagada", "vencida")
            elif self._trabajos.hay_que_esperar() and not decision.rapida(x["texto"]):
                continue  # necesita el modelo: espera a que termine el juego, o a que el usuario termine de mostrar algo
            else:
                self._lanzar(x)

    def fechas(self, ahora=None):
        """Los cumpleaños y demás fechas, el día antes y ese día; y las tareas, cuando están por vencer y cuando vencieron. De cada cosa avisa una sola vez."""
        ahora = ahora or datetime.now()
        for x in self._memoria.agenda("fecha"):
            cuando = self._cuando(x)
            if cuando is None:
                continue
            dias = (cuando.date() - ahora.date()).days
            if dias == 1 and x["resultado"] != "antes" and ahora.time() >= cuando.time():
                self._recordar(x, _anuncio(dias, x["texto"], cuando))
                self._memoria.poner_estado(x["id"], "pendiente", "antes")
            elif dias < 0 or dias == 0 and ahora >= cuando:
                if dias >= -3:
                    self._recordar(x, _anuncio(dias, x["texto"], cuando))
                self._cerrar(x, "avisado" if dias >= -3 else "la PC estaba apagada", ahora=ahora)
        if (ahora.hour, ahora.minute) < tuple(self.temprano()):
            return
        for x in self._memoria.agenda("tarea"):
            if not x["cuando"]:
                continue
            vence = self._cuando(x)
            if vence is None:
                continue
            dias = (vence.date() - ahora.date()).days
            marca = "venció" if dias < 0 else "hoy" if not dias else "antes" if dias == 1 else ""
            if not marca or x["resultado"] == marca:
                continue
            falta = self._planes.espera(x)
            hora = f" a las {vence:%H:%M}" * ((vence.hour, vence.minute) != (20, 0))
            self._recordar(x, {"venció": "Ya venció", "hoy": "Vence hoy", "antes": "Vence mañana"}[marca] + f"{hora * (dias >= 0)}: {x['texto']}"
                           + (f". Antes falta: {', '.join(falta)}" if falta else ""))
            self._memoria.poner_estado(x["id"], "pendiente", marca)

    def _recordar(self, x, texto):
        self._avisar({"tipo": "recordatorio", "id": x["id"], "texto": texto, "cuando": ""})

    def _lanzar(self, x):
        def al_terminar(t):
            self._cerrar(x, t.estado if t.reservado else f"{t.estado}: {t.respuesta}"[:1000])
            self._en_curso.discard(x["id"])
        self._en_curso.add(x["id"])
        try:
            self._trabajos.lanzar(x["texto"], "programada", al_terminar, agenda=x["id"])
        except ValueError:  # hay demasiadas cosas en marcha o está detenido: se prueba de nuevo enseguida
            self._en_curso.discard(x["id"])

    def _cerrar(self, x, resultado, estado="hecha", ahora=None):
        """Termina esta vez. Si se repite, deja anotada la próxima."""
        proxima = siguiente(x["cuando"], x["repetir"], ahora)
        self._memoria.poner_estado(x["id"], estado, resultado)
        if proxima:
            self._memoria.agendar(x["tipo"], x["texto"], proxima, x["repetir"])
        self._avisar({"tipo": "agenda"})
