"""Parada de emergencia: un interruptor que corta todo lo que ORION esté haciendo."""

import threading


class Parada:
    def __init__(self, avisar):
        self._avisar = avisar
        self._activa = threading.Event()
        self._al_parar, self._al_reanudar = [], []

    @property
    def activa(self):
        return self._activa.is_set()

    def al_parar(self, funcion):
        """Cada módulo que hace cosas registra acá cómo se corta."""
        self._al_parar.append(funcion)

    def al_reanudar(self, funcion):
        self._al_reanudar.append(funcion)

    def detener(self, origen):
        self._activa.set()
        for funcion in self._al_parar:
            try:
                funcion()
            except Exception as e:  # un módulo que falla no impide cortar los demás
                self._avisar({"tipo": "aviso_interno", "texto": f"Al detener: {e}"})
        self._avisar({"tipo": "parada", "activa": True, "origen": origen})

    def reanudar(self):
        self._activa.clear()
        self._avisar({"tipo": "parada", "activa": False})
        for funcion in self._al_reanudar:
            funcion()
