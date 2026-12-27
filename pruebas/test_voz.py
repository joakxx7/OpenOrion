"""El oído: las reglas sobre el texto, y el motor de verdad con frases dichas por la voz de Windows."""

import math
import random
import subprocess
import unittest
from array import array
from unittest import mock

import comun  # primero: aparta los datos de prueba

import voz
from ajustes import Ajustes
from windows import habla
from windows.habla import en_memoria as decir


def lista(funcion, segundos=2):
    return array("h", [max(-32768, min(32767, int(funcion(i)))) for i in range(voz.RITMO * segundos)]).tobytes()


class Texto(unittest.TestCase):
    def test_nombre(self):
        for dicho, nombrado, resto in [
            ("Orión, ¿qué hora es?", True, "qué hora es?"), ("Oryón abrí Spotify.", True, "abrí Spotify"),
            ("Hey Orion, pará.", True, "pará"), ("¿Qué hora es, Orión?", True, "¿Qué hora es?"), ("ORION.", True, ""),
            # Así lo escribe el modelo cuando va pegado a otra palabra.
            ("Gerrion, baja el volumen.", True, "baja el volumen"), ("Chéorión, recordame llamar a mamá.", True, "recordame llamar a mamá"),
            ("G orion, baja el volumen.", True, "baja el volumen"), ("O Ryan, abrí Spotify.", True, "abrí Spotify"),
            ("Abrí Spotify.", False, "Abrí Spotify."), ("La oración terminó.", False, "La oración terminó."), ("Orina en frasco.", False, "Orina en frasco."),
            ("Tengo una reunión.", False, "Tengo una reunión."), ("Oriente y occidente.", False, "Oriente y occidente."),
            ("Quiero otra porción.", False, "Quiero otra porción."), ("¿Dónde queda el cinturón de Orión?", False, "¿Dónde queda el cinturón de Orión?"),
            ("Hola, ¿cómo va?", False, "Hola, ¿cómo va?"), ("Gracias a todos.", False, "Gracias a todos."),
        ]:
            with self.subTest(dicho):
                self.assertEqual(voz.separar_nombre(dicho), (nombrado, resto))

    def test_limpiar(self):
        for crudo, espera in {
            "Paré. Paré. Paré.": "Paré.", "Sí, dale. Sí, dale.": "Sí, dale.", "[Música]": "", "(risas)": "",
            "Subtítulos por la comunidad de Amara.org": "", "¡Suscríbete!": "", " ... ": "",
            "Abrí el bloc de notas.": "Abrí el bloc de notas."}.items():
            self.assertEqual(voz.limpiar(crudo), espera, crudo)

    def test_eco(self):
        diciendo = "Mañana va a llover en Rosario, con una máxima de veintidós grados."
        self.assertTrue(voz.es_eco("va a llover en Rosario con una máxima", diciendo))
        self.assertFalse(voz.es_eco("¿y el fin de semana?", diciendo))
        self.assertFalse(voz.es_eco("pará", diciendo + " Pará de contar."))  # cortar siempre se obedece

    def test_eco_de_cifras_cortas_y_siglas(self):
        for oido, dicho in (("24,5 GB.", "24,5 GB."), ("3.6.5", "3.6.5."), ("Quince por ciento.", "15 %."),
                            ("Son veinticinco.", "Son 25."), ("A las nueve y treinta.", "A las 9:30."),
                            ("La ge pe u.", "La GPU."), ("La GP.", "La GPU."), ("El 15 %", "El quince por ciento.")):
            with self.subTest(oido):
                self.assertTrue(voz.es_eco(oido, dicho))

    def test_no_descarta_correcciones_ni_ordenes_de_parar(self):
        for oido, dicho in (("Pon el volumen al 50 %", "Pon el volumen al 30 %."), ("Son 10.", "Son 25."),
                            ("No lo hagas", "Si no lo hagas es tu respuesta, cancelo."), ("Pará", "Pará un momento."),
                            ("No", "No queda espacio."), ("¿Y mañana?", "Hoy es lunes.")):
            with self.subTest(oido):
                self.assertFalse(voz.es_eco(oido, dicho))

    def test_si_dice_su_nombre_no_se_llama_a_si_mismo(self):
        diciendo = "Soy ORION, y tengo diez voces para elegir."
        for oido, propio in {"Orión y tengo diez voces": True, "Soy Orión.": True, "Orión.": True, "Orión, pará.": False, "Orión, abrí Spotify": False,
                             "¿Y el clima?": False}.items():
            nombrado, resto = voz.separar_nombre(oido)
            self.assertIs(voz.se_oyo(oido, nombrado, resto, diciendo), propio, oido)
        for dicho in ("", "Tengo diez voces para elegir."):  # si no lo está diciendo él, lo llaman
            self.assertFalse(voz.se_oyo("Orión, tengo diez voces", True, "tengo diez voces", dicho), dicho)

    def test_parar_mal_escrito(self):
        for dicho in ("Vara.", "Paray.", "Pare", "¡Pará!"):
            self.assertEqual(voz._aclarar(dicho), "Pará.", dicho)
        for otro in ("Nada.", "Sí.", "Dale.", "Barra", "Para mañana no."):
            self.assertEqual(voz._aclarar(otro), otro)

    def test_cuando_termino_de_hablar(self):
        with mock.patch("herramientas.programas.cual", lambda x: "Brave" if x == "brave" else None), mock.patch("herramientas.programas.cual_abierto", lambda x: None):
            for dicho, espera in {"abrí Brave": "ya", "¿Me abrís el Brave?": "ya", "¿qué hora es?": "ya", "pará": "ya", "abrí el": "espera", "quiero que": "espera", "buscame un video de": "espera",
                                  "abrí Brave y": "espera", "contame un chiste": "", "abrí algo raro": "", "": ""}.items():
                self.assertEqual(voz.como_termina(dicho), espera, dicho)

    def test_ruido_no_es_voz(self):
        r, grave = random.Random(3), [0.0]

        def ventilador(i):
            grave[0] = 0.97 * grave[0] + r.gauss(0, 1500)
            return grave[0]
        for que, audio in {
            "silencio": lista(lambda i: 0), "ruido": lista(lambda i: r.gauss(0, 3000)), "ventilador": lista(ventilador),
            "teclado": lista(lambda i: r.gauss(0, 9000) * math.exp(-(i % 2400) / 60)),
            "zumbido": lista(lambda i: 2000 * math.sin(i * math.tau * 50 / voz.RITMO)), "nada": b""}.items():
            self.assertFalse(voz.hay_voz(audio), que)


@unittest.skipUnless(voz.Oido(Ajustes(), "es-AR").disponible and habla.boca(), "falta el oído local o una voz en español")
class Oido(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.oido = voz.Oido(Ajustes(), "es-AR")
        cls.oido.preparar()

    def setUp(self):
        self.oido.preparar()  # la prueba del modo gaming lo suelta, y volver a leerlo del disco tarda

    @classmethod
    def tearDownClass(cls):
        procesos = [w._proceso for w in cls.oido._abiertos.values() if isinstance(w, voz._Whisper)]
        cls.oido.cerrar()
        for p in procesos:
            p.wait(5)

    def test_solo_si_lo_llaman(self):
        r = self.oido.oir(decir("ORION, ¿cuánta memoria de video estoy usando?"), llamar=True)
        self.assertTrue(r["nombrado"])
        self.assertRegex(r["texto"], "(?i)^cuánta memoria de v[ií]deo")
        self.assertLess(r["segundos"], 5)
        self.assertEqual(self.oido.oir(decir("Poné la lista de reproducción de trabajo."), llamar=True)["texto"], "")

    def test_por_adelantado(self):
        r = self.oido.oir(decir("Bajá el volumen."), adelanto=True)
        self.assertEqual((r["fin"], r["duda"]), ("ya", False))
        self.assertLess(r["segundos"], 2)

    def test_su_propia_voz_no_cuenta(self):
        frase = "La reunión con el contador quedó para el jueves a las cuatro de la tarde."
        self.assertTrue(self.oido.oir(decir(frase), diciendo=frase)["eco"])
        r = self.oido.oir(decir("Poné el navegador en el segundo monitor."), diciendo=frase)
        self.assertFalse(r["eco"])
        self.assertIn("segundo monitor", r["texto"])

    def test_ruido(self):
        r = random.Random(1)
        self.assertEqual(self.oido.oir(lista(lambda i: r.gauss(0, 2000)))["texto"], "")

    def test_modo_gaming(self):
        self.oido.reducir(True)
        try:
            self.assertIn("volumen", self.oido.oir(decir("Bajá el volumen a la mitad."))["texto"])
            self.assertEqual(list(self.oido._abiertos), ["rapido"])
        finally:
            self.oido.reducir(False)

    def test_no_queda_abierto(self):
        chico = voz.Oido(Ajustes(), "es-AR")
        with mock.patch("voz.neuronal.sirve", return_value=False):  # si el de fábrica falta o no anda, escucha el chico de whisper
            chico.preparar()
        id = chico._abiertos["rapido"]._proceso.pid
        chico.cerrar()
        self.assertNotIn(str(id), subprocess.run(["tasklist", "/FI", f"PID eq {id}", "/NH"], capture_output=True, text=True, errors="replace").stdout)


if __name__ == "__main__":
    unittest.main()
