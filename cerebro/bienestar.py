"""El tiempo frente a la pantalla: cuánto y con qué programas, cuándo viene bien una pausa y cuándo se nota que el usuario está cargado.

Cuenta qué programa está adelante mientras se usa la PC, nunca qué dice ni qué se escribe, y no sale de acá. No diagnostica nada: dice lo que vio y
ofrece una pausa. En modo privado no anota, y mientras se juega o hay algo a pantalla completa no interrumpe.
"""

import re
import time
from collections import deque
from datetime import date, datetime, timedelta

from memoria import normal
from windows import entrada, equipo, ventanas

_QUIETO = 90        # segundos sin tocar nada: ya no cuenta como uso
_PAUSA = 5 * 60     # segundos sin usarla que valen como descanso
_CADA = 2 * 3600    # entre una propuesta de aflojar y la siguiente
_RATO = 30 * 60     # hasta cuándo pesa algo que salió mal
_ENOJO = re.compile(r"\b(?:la puta|mierda|carajo|no (?:doy|aguanto|puedo) mas|estoy (?:muy |re ?|tan )?(?:hart|podrid|quemad|agotad|estresad|nervios|ansios|agobiad|sacad)\w*|"
                    r"me tiene (?:hart|podrid)\w*|que (?:bronca|odio)|odio (?:esto|todo)|me (?:estresa|vuelve loc\w)|insoportable)\b")


def en_horas(segundos):
    h, m = divmod(round(segundos / 60), 60)
    return " y ".join([f"{h} hora{'s' * (h != 1)}"] * bool(h) + [f"{m} minuto{'s' * (m != 1)}"] * bool(m or not h))


class Bienestar:
    def __init__(self, memoria, ajustes, gaming, avisar):
        self._memoria, self._ajustes, self._gaming, self._avisar = memoria, ajustes, gaming, avisar
        memoria.ejecutar("CREATE TABLE IF NOT EXISTS uso (dia TEXT NOT NULL, programa TEXT NOT NULL, segundos REAL NOT NULL, PRIMARY KEY (dia, programa))")
        self._antes = None        # cuándo se miró por última vez
        self._sumado = {}         # lo que falta anotar
        self.seguido = 0          # segundos de uso desde el último descanso
        self._proximo = 0         # con cuántos segundos seguidos toca volver a avisar
        self._malos = deque(maxlen=20)  # (cuándo, cuánto pesa) lo que salió mal, o que se lo notó enojado
        self._ofrecio = -_CADA    # cuándo le propuso aflojar
        self._basta = ""          # el día en que pidió que no le avise más

    # ---------- Mirar ----------

    def revisar(self):
        """Cada pocos segundos, mientras ORION está abierto."""
        ahora, antes = time.monotonic(), self._antes
        self._antes = ahora
        if antes is None or ahora - antes > 60:  # la PC estuvo suspendida
            return
        v = ventanas.activa()
        self.pasar(ahora - antes, entrada.segundos_sin_usar(), v.programa if v else "", equipo.pantalla_completa(), datetime.now(), ahora)

    def pasar(self, paso, quieto, programa, llena, momento, reloj):
        """Pasó un rato: paso segundos con ese programa adelante. quieto: hace cuánto que nadie toca nada. llena: si hay algo a pantalla completa."""
        if quieto >= _QUIETO and not llena:
            if quieto >= _PAUSA:
                self.seguido = self._proximo = 0
            return
        self.seguido += paso
        if programa and self._ajustes["bienestar.tiempo"] and self._memoria.guarda():
            clave = momento.date().isoformat(), programa
            self._sumado[clave] = self._sumado.get(clave, 0) + paso
            if sum(self._sumado.values()) >= 60:
                self.asentar()
        if not llena and not self._gaming.activo and self._basta != momento.date().isoformat():
            self._quizas_pausa(momento, reloj)

    def asentar(self):
        sumado, self._sumado = self._sumado, {}
        for (dia, programa), segundos in sumado.items():
            self._memoria.ejecutar("INSERT INTO uso VALUES (?, ?, ?) ON CONFLICT(dia, programa) DO UPDATE SET segundos = segundos + excluded.segundos",
                                   dia, programa, segundos)

    def _quizas_pausa(self, momento, reloj):
        cada = self._ajustes["bienestar.pausas"] * 60
        por_que = self.senales(momento, reloj) if self._ajustes["bienestar.animo"] and reloj - self._ofrecio >= _CADA else ""
        if por_que:
            self._ofrecio, self._proximo = reloj, self.seguido + (cada or _CADA)
            self._malos.clear()
            self._avisar({"tipo": "pausa", "ejercicio": "respirar", "titulo": "¿Paramos un minuto?", "si": "Respirar un minuto",
                          "texto": f"{por_que}. Si quieres, hacemos un minuto de respiración y después sigues."})
        elif cada and self.seguido >= max(cada, self._proximo):
            self._proximo = self.seguido + cada
            self._avisar({"tipo": "pausa", "ejercicio": "vista" if (self.seguido // cada) % 2 else "estirar", "titulo": "Un descanso corto", "si": "Hacer una pausa",
                          "texto": f"Llevas {en_horas(self.seguido)} sin parar. Levántate un momento, toma agua y mira algo que esté lejos."})

    def senales(self, momento, reloj):
        """Qué se nota, en palabras, o «». Una sola señal floja no alcanza: tiene que haber dos, o una bien clara."""
        malos = sum(p for cuando, p in self._malos if reloj - cuando <= _RATO)
        dichas = [f"Llevas {en_horas(self.seguido)} sin parar"] * (self.seguido >= 3 * 3600)
        if momento.hour * 60 + momento.minute in range(30, 300) and self.seguido >= 3600:
            dichas.append(f"son las {momento:%H:%M} de la madrugada")
        if malos >= 2:
            dichas.append("en la última media hora hubo varias cosas que no salieron")
        return (dichas[0][0].upper() + dichas[0][1:] + "".join(f" y {x}" for x in dichas[1:2])) if len(dichas) > 1 or malos >= 4 else ""

    # ---------- Lo que se nota en la charla ----------

    def oir(self, texto):
        if self._memoria.guarda() and _ENOJO.search(normal(texto)):
            self._malos.append((time.monotonic(), 2))

    def salio(self, trabajo):
        if trabajo.origen == "charla" and trabajo.estado in ("falló", "bloqueado"):
            self._malos.append((time.monotonic(), 1))

    def basta_por_hoy(self):
        self._basta = date.today().isoformat()

    # ---------- Contarlo ----------

    def dias(self, cuantos=7):
        """[(día, segundos)] de los últimos días, también los que no la usó."""
        self.asentar()
        hoy = date.today()
        desde = (hoy - timedelta(days=cuantos - 1)).isoformat()
        hay = {f["dia"]: f["total"] for f in self._memoria.filas("SELECT dia, SUM(segundos) AS total FROM uso WHERE dia >= ? GROUP BY dia", desde)}
        return [(d, hay.get(d.isoformat(), 0)) for d in (hoy - timedelta(days=n) for n in range(cuantos - 1, -1, -1))]

    def programas(self, desde, hasta, cuantos=8):
        """[(programa, segundos)], los que más usó entre esos dos días."""
        self.asentar()
        return [(f["programa"], f["total"]) for f in self._memoria.filas(
            "SELECT programa, SUM(segundos) AS total FROM uso WHERE dia BETWEEN ? AND ? GROUP BY programa ORDER BY total DESC LIMIT ?",
            desde.isoformat(), hasta.isoformat(), cuantos)]

    def olvidar(self):
        self._sumado = {}
        self._memoria.ejecutar("DELETE FROM uso")
