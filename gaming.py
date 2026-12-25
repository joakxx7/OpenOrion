"""Modo gaming: mientras hay un juego o un directo, la placa de video es para eso."""

import ctypes
import threading

from windows import equipo, ventanas

# Están en la misma lista porque también necesitan la placa de video, pero no son «el juego».
_DIRECTOS = {"obs64.exe", "obs32.exe", "streamlabs obs.exe", "streamlabs desktop.exe", "tiktok live studio.exe"}

class Gaming:
    def __init__(self, ajustes, motor, avisar):
        self._ajustes, self._motor, self._avisar = ajustes, motor, avisar
        self._al_cambiar = []
        self._pedido = None      # True o False si lo decidió el usuario; None: automático
        self._por_ahora = False
        self._sin_juego = 0
        self._candado = threading.Lock()
        self.activo = False
        self.motivo = ""
        self._conocidos()

    def _conocidos(self):
        conocidos = {p.lower(): p for p in self._ajustes["gaming.programas"]}
        ventanas.juegos = conocidos.keys() - _DIRECTOS
        return conocidos

    def al_cambiar(self, funcion):
        """Para los módulos que también tienen que achicarse: recibe si está activo."""
        self._al_cambiar.append(funcion)

    def en_palabras(self):
        if not self.activo:
            return "Modo gaming desactivado" + (", vuelve solo cuando detecte un juego" if self._pedido is None else "")
        como = ("el modelo queda apagado y atiendo órdenes simples" if self._motor.suspendido else
                "uso un modelo chico en el procesador y dejo libre la placa de video")
        return f"Modo gaming activo por {self.motivo}: {como}"

    def pedir(self, activo, por_ahora=False):
        """True o False lo fija el usuario; None lo deja automático. por_ahora: hasta que se cierre el juego que está abierto."""
        self._pedido, self._por_ahora = activo, por_ahora
        self.revisar()

    def _juego(self):
        """Qué juego o programa de directos está abierto, o ''."""
        conocidos = self._conocidos()
        abiertos = set(equipo.procesos().values())
        for exe in conocidos:
            if exe in abiertos:
                return conocidos[exe].rsplit(".", 1)[0]
        return "un programa a pantalla completa" if equipo.pantalla_completa() else ""

    def revisar(self):
        """Se llama cada pocos segundos."""
        with self._candado:
            juego = self._juego()
            self._sin_juego = 0 if juego else self._sin_juego + 1
            if self._por_ahora and self._sin_juego >= 4:
                self._pedido, self._por_ahora = None, False
            if self._pedido is not None:
                activo, motivo = self._pedido, "tu pedido"
            elif not self._ajustes["gaming.automatico"]:
                activo, motivo = False, ""
            else:  # al cerrar el juego espera un poco: quizá solo se está reiniciando
                activo = bool(juego) or (self.activo and self._sin_juego < 4)
                motivo = juego or self.motivo
            # El usuario pudo cambiar en Ajustes entre reducir y suspender con el modo ya activo.
            suspender = activo and self._ajustes["gaming.inferencia"] == "suspender"
            cambio = activo != self.activo or (activo and suspender != self._motor.suspendido)
            self.activo, self.motivo = activo, motivo if activo else ""
            self._motor.suspendido, self._motor.reducido = suspender, activo and not suspender
        if cambio:
            if activo:
                (self._motor.apagar if suspender else self._motor.soltar)()  # la memoria de video queda libre enseguida
            _prioridad(baja=activo)
            for funcion in self._al_cambiar:
                funcion(activo)
            self._avisar({"tipo": "gaming", **self.estado()})

    def estado(self):
        return {"activo": self.activo, "motivo": self.motivo, "elegido": self._pedido, "texto": self.en_palabras()}


def _prioridad(baja):
    """ORION cede el procesador al juego."""
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000 if baja else 0x20)
