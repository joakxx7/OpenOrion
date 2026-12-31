"""ORION en inglés y en portugués: el catálogo, las órdenes cortas y que en español no cambie nada."""
import json
import re
import unittest
from datetime import datetime
from pathlib import Path

from comun import CASA  # noqa: F401  deja listas las carpetas de prueba
import idiomas
from ajustes import Ajustes
from cerebro import decision
from fechas import interpretar
from windows import equipo

VENTANA = Path(idiomas.__file__).resolve().parent / "ventana"
_HUECO = re.compile(r"\{\d+\}")
# Lo que entra en el filtro y no se traduce: nombres propios, teclas y palabras internas.
_IGUALES = json.loads((Path(__file__).parent / "idiomas_iguales.json").read_text("utf-8"))


def _textos(codigo):
    """Los textos entre comillas de un .js que parecen una frase en español. Sin plantillas con huecos."""
    codigo = re.sub(r"(?m)^\s*(?://|\*|/\*).*$|\s//\s.*$", "", codigo)
    return {m[1] for m in re.finditer(r'"((?:[^"\\\n]|\\.)+)"', codigo)
            if re.search(r"[áéíóúñ¿¡«]", m[1]) or re.match(r"[A-Z][a-záéíóú]+(?: [a-záéíóúA-Z]|$)", m[1])}


def sin_traducir():
    en = json.loads((VENTANA.parent / "textos" / "en.json").read_text("utf-8"))
    vistos = {x.strip() for f in VENTANA.rglob("*.js") if f.name not in ("orbe.js", "idioma.js", "dibujos.js") for x in _textos(f.read_text("utf-8"))}
    return sorted(x for x in vistos if x not in en and x not in _IGUALES and x[:1].swapcase() + x[1:] not in en)


class Idiomas(unittest.TestCase):
    def tearDown(self):
        idiomas.poner("es")

    def test_los_catalogos_dicen_lo_mismo(self):
        en, pt = (json.loads((VENTANA.parent / "textos" / f"{x}.json").read_text("utf-8")) for x in ("en", "pt"))
        self.assertEqual(set(en), set(pt))
        for catalogo in (en, pt):
            for es, otro in catalogo.items():
                self.assertTrue(otro.strip(), es)
                self.assertLessEqual(set(_HUECO.findall(otro)), set(_HUECO.findall(es)), es)

    def test_a_la_ventana_no_le_falta_nada(self):
        self.assertEqual(sin_traducir(), [])

    def test_en_espanol_no_cambia_nada(self):
        idiomas.poner("es-AR")
        self.assertEqual(idiomas.t("Listo, cerré Discord."), "Listo, cerré Discord.")
        self.assertIsNone(idiomas.entender("open Chrome"))
        self.assertEqual((idiomas.indicacion(), idiomas.catalogo()["textos"]), ("", {}))

    def test_traduce_con_huecos(self):
        idiomas.poner("en-US")
        for es, en in (("Listo, cerré Discord.", "Done, I closed Discord."), ("Hoy es martes 5 de mayo.", "Today is Tuesday, May 5."), ("ajustes", "settings"),
                       ("Hoy 10:30", "Today 10:30"), ("Vence mañana", "Due tomorrow"), ("Ajustes · Modo privado", "Settings · Private mode"),
                       ("Usas 8 de 16 GB de RAM (50 %). Quedan unos 8.0 GB disponibles.", "You're using 8 of 16 GB of RAM (50 %). About 8.0 GB are available."), ("algo que no está", "algo que no está"), ("8 de 16", "8 of 16"), ("mi entorno de programación", "mi entorno de programación")):
            self.assertEqual(idiomas.t(es), en)
        idiomas.poner("pt-BR")
        self.assertEqual(idiomas.t("Listo, abrí Brave."), "Pronto, abri Brave.")

    def test_las_ordenes_cortas_van_por_el_mismo_camino(self):
        for cual, casos in {"en": (("Hey, what time is it?", None), ("turn the volume to 30 percent", "poner_volumen"), ("Please pause the music", "control_multimedia"),
                                   ("how much space is left on C?", "ver_equipo"), ("which programs are using the most RAM?", "ver_equipo"), ("close yourself", "cerrar_orion")),
                            "pt": (("que horas são?", None), ("coloque o volume em 30", "poner_volumen"), ("pause a música, por favor", "control_multimedia"),
                                   ("quanto espaço resta no C?", "ver_equipo"), ("quais programas estão usando mais memória?", "ver_equipo"), ("feche o orion", "cerrar_orion"))}.items():
            idiomas.poner(cual)
            for dicho, herramienta in casos:
                orden = idiomas.entender(dicho)
                r = decision.rapida(orden or "")
                self.assertIsNotNone(r, (dicho, orden))
                self.assertEqual(r[0], herramienta, (dicho, orden))

    def test_parar_y_confirmar(self):
        for cual, para, si, no, sigue in (("en", ("stop", "Stop!", "shut up", "cancel that"), ("yes", "go ahead"), ("no", "don't do it"), "continue"),
                                          ("pt", ("pare", "chega", "cala a boca"), ("sim", "pode fazer"), ("não", "melhor não"), "continue")):
            idiomas.poner(cual)
            self.assertTrue(all(decision.es_parar(idiomas.entender(x)) for x in para))
            self.assertTrue(all(decision.si_o_no(idiomas.entender(x)) is True for x in si))
            self.assertTrue(all(decision.si_o_no(idiomas.entender(x)) is False for x in no))
            self.assertTrue(decision.que_siga(idiomas.entender(sigue)))

    def test_modos(self):
        idiomas.poner("en")
        self.assertEqual(decision.modo(idiomas.entender("turn on private mode")), ("privado.activo", True))
        self.assertEqual(decision.modo(idiomas.entender("exit private mode")), ("privado.activo", False))
        self.assertTrue(decision.pide_resumen(idiomas.entender("give me my daily summary")))
        self.assertEqual(idiomas.ensayo("simulate deleting my downloads"), "deleting my downloads")

    def test_lo_que_no_es_una_orden_corta_lo_piensa_el_modelo(self):
        idiomas.poner("en")
        for dicho in ("open the file budget.xlsx", "close the door", "write a poem about stopping", "don't delete my files", "what do you think about chrome"):
            self.assertIsNone(idiomas.entender(dicho), dicho)

    def test_nombres_tal_cual(self):
        idiomas.poner("en")
        self.assertEqual(idiomas.entender("open Visual Studio Code"), "abrí Visual Studio Code")
        self.assertEqual(idiomas.entender("move Spotify to the other monitor"), "pasá Spotify al otro monitor")
        self.assertEqual(idiomas.entender("close Chrome and Discord"), "cerrá Chrome y Discord")

    def test_da_por_hecho(self):
        idiomas.poner("en")
        for dicho, vale in (("I've deleted the file.", True), ("Done, it's closed.", True), ("I can delete it if you want.", False), ("You closed it yesterday.", False)):
            self.assertEqual(idiomas.da_por_hecho(dicho), vale, dicho)
        for dicho, vale in (("I'll delete the file for you.", True), ("Let me check that.", True), ("I'm going to create a reminder.", True), ("You'll see a menu.", False), ("I'll be here if you need me.", False)):
            self.assertEqual(idiomas.promete(dicho), vale, dicho)
        idiomas.poner("pt")
        self.assertTrue(idiomas.promete("Vou verificar o que está na lista."))
        self.assertTrue(idiomas.da_por_hecho("Já apaguei o arquivo."))
        self.assertFalse(idiomas.da_por_hecho("Posso apagar o arquivo se quiser."))

    def test_fechas(self):
        ahora = datetime(2026, 12, 31, 10, 0)  # un jueves
        for cual, casos in {"en-US": (("in 20 minutes", "2026-12-31T10:20"), ("tomorrow at 9", "2027-01-01T09:00"), ("tomorrow at 9:30 pm", "2027-01-01T21:30"), ("in an hour", "2026-12-31T11:00"), ("in two hours", "2026-12-31T12:00"),
                                       ("on Monday at 3 pm", "2027-01-04T15:00"), ("March 14", "2027-03-14T09:00"), ("March 14th at 8 am", "2027-03-14T08:00"), ("3/5", "2027-03-05T09:00"), ("today at noon", "2026-12-31T12:00"), ("tonight at 9", "2026-12-31T21:00"),
                                       ("2027-01-02T10:00", "2027-01-02T10:00"), ("mañana a las 9", "2027-01-01T09:00")),
                            "en-GB": (("3/5", "2027-05-03T09:00"),),
                            "pt-BR": (("em 20 minutos", "2026-12-31T10:20"), ("amanhã às 9", "2027-01-01T09:00"), ("amanhã às 21h30", "2027-01-01T21:30"), ("daqui a uma hora", "2026-12-31T11:00"), ("segunda-feira às 15h", "2027-01-04T15:00"),
                                      ("14 de março", "2027-03-14T09:00"), ("hoje ao meio-dia", "2026-12-31T12:00"), ("terça às 8", "2027-01-05T08:00"), ("amanhã às 9 da noite", "2027-01-01T21:00"))}.items():
            idiomas.poner(cual)
            for dicho, sale in casos:
                self.assertEqual(interpretar(dicho, ahora).isoformat(timespec="minutes"), sale, (dicho, idiomas.fecha(dicho)))

    def test_el_ajuste(self):
        for valor, empieza in (("en", "en-"), ("pt", "pt-"), ("es", "es-")):
            Ajustes.validar("idioma", valor)
            codigo, pais = equipo.idioma(valor)
            self.assertTrue(codigo.startswith(empieza) and pais, codigo)
        with self.assertRaises(ValueError):
            Ajustes.validar("idioma", "fr")


if __name__ == "__main__":
    unittest.main()
