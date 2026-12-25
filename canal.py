"""Canal: todo lo que pasa en ORION llega a la ventana por acá, en orden y sin perderse nada."""

import threading
from collections import deque


class Canal:
    def __init__(self, guarda=3000):
        self._nuevo = threading.Condition()
        self._eventos = deque(maxlen=guarda)  # para una ventana que se reconecta
        self._escuchas = []
        self.numero = 0

    def avisar(self, evento):
        with self._nuevo:
            self.numero += 1
            evento = {**evento, "n": self.numero}
            self._eventos.append(evento)
            self._nuevo.notify_all()
        for funcion in self._escuchas:
            funcion(evento)

    def al_avisar(self, funcion):
        """Para otros módulos de este programa, como el ícono junto al reloj."""
        self._escuchas.append(funcion)

    def desde(self, n, espera):
        """Los eventos posteriores al n; si no hay, espera a que llegue uno. None si alguno ya se perdió."""
        with self._nuevo:
            if n <= self.numero:
                self._nuevo.wait_for(lambda: self.numero > n, espera)
            if n > self.numero or (self.numero > n and self._eventos[0]["n"] > n + 1):
                return None
            return [e for e in self._eventos if e["n"] > n]