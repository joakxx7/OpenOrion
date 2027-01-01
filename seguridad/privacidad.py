"""Modo privado: lo que ORION deja de escuchar, mirar y guardar mientras el usuario quiera.

Lo hace cumplir el programa, no el modelo: no hay ninguna herramienta que lo cambie. Se prende y se apaga con un clic, o
diciéndolo. La cámara no está en la lista porque ORION no la usa nunca.
"""

# Las que muestran lo que hay en las ventanas, o tienen que mirarlas para poder usarlas.
_DE_PANTALLA = {"mirar_pantalla", "clic_en_pantalla", "leer_ventana", "ver_controles", "usar_control", "escribir_texto", "presionar_teclas", "controlar_youtube", "abrir_resultado",
                "usar_clave", "guardar_captura", "portapapeles"}
_GUARDAN = {"recordar_dato", "corregir_recuerdo"}


class Privacidad:
    def __init__(self, ajustes):
        self._ajustes = ajustes

    def _apaga(self, que):
        return self._ajustes["privado.activo"] and self._ajustes[f"privado.{que}"]

    @property
    def activa(self):
        return self._ajustes["privado.activo"]

    @property
    def sin_microfono(self):
        return self._apaga("microfono")

    @property
    def sin_pantalla(self):
        return self._apaga("pantalla")

    def guarda(self):
        """Si lo que se habla queda escrito y se aprende de eso."""
        return self._ajustes["recordar"] and not self._apaga("memoria")

    def recuerda(self):
        """Si usa lo que ya sabía del usuario."""
        return self._ajustes["recordar"]

    def prohibe(self, herramienta):
        """Por qué esa herramienta no se puede usar ahora, o «»."""
        if herramienta in _DE_PANTALLA and self.sin_pantalla:
            return "en modo privado no miro las ventanas, así que tampoco puedo leerlas ni usarlas"
        if not self.recuerda() and herramienta in _GUARDAN | {"buscar_recuerdos"}:
            return "el usuario apagó mi memoria. Se enciende en el panel Memoria"
        if herramienta in _GUARDAN and not self.guarda():
            return "en modo privado no guardo nada en la memoria"
        return ""

    def que_apaga(self):
        """En palabras, para contarlo al entrar."""
        return [texto for texto, si in (("apagué el micrófono", self.sin_microfono), ("no miro la pantalla", self.sin_pantalla),
                                        ("no guardo lo que hablemos", self._apaga("memoria"))) if si]
