"""Los ajustes de Windows, desinstalar, cerrar a la fuerza y lo demás. Lo que cambia algo, en la PC simulada; en la de verdad solo se lee, o se pone lo que ya estaba."""

import unittest
import uuid
from unittest import mock

from comun import CASA
from herramientas import capacidades, control
from laboratorio.escenario import Ensayo
from seguridad import privacidad
from windows import preferencias, salud, ventanas
from windows.preferencias import AJUSTES


class Tapada(unittest.TestCase):
    def test_solo_la_tapa_una_ventana_de_verdad(self):
        caja, otra_pantalla = (100, 100, 1380, 920), (1920, 0, 3286, 768)
        self.assertTrue(ventanas._se_ve(caja, []))
        self.assertFalse(ventanas._se_ve(caja, [(0, 0, 1920, 1080)]))
        self.assertTrue(ventanas._se_ve(caja, [(0, 0, 700, 1080)]))
        self.assertFalse(ventanas._se_ve(caja, [(0, 0, 800, 1080), (800, 0, 1920, 1080)]))
        self.assertTrue(ventanas._se_ve(otra_pantalla, [(0, 0, 1920, 1080)]))  # un juego en la otra pantalla

    def test_una_capa_transparente_no_tapa(self):
        for estilo, tapa in ((0, True), (0x80000, False), (0x80020, False), (0x200000, False), (8, True)):  # 8: siempre arriba
            with mock.patch.object(ventanas, "user32") as u, mock.patch.object(ventanas, "dwmapi"), mock.patch.object(ventanas, "marco", lambda h: (0, 0, 1920, 1080)):
                u.IsIconic.return_value, u.IsWindowVisible.return_value, u.GetWindowLongW.return_value = False, True, estilo
                u.EnumWindows.side_effect = lambda cada, _: [cada(h, 0) for h in (7, 5)]
                self.assertIs(ventanas.tapada(5), tapa, hex(estilo))
                self.assertFalse(ventanas.tapada(9))  # si no la encuentra, se ve


class DeVerdad(unittest.TestCase):
    """Con el Windows de esta PC."""

    def test_se_puede_leer_cada_ajuste(self):
        for que, a in AJUSTES.items():
            if que in ("wifi", "bluetooth"):  # se prueban aparte, que tardan
                continue
            with self.subTest(que):
                cual = salud.al_inicio()[0]["programa"] if que == "inicio" else ""
                try:
                    valor = a.leer(cual)
                except ValueError as e:  # no hay micrófono, o el monitor no deja cambiar el brillo
                    self.assertRegex(str(e), "no encuentra ninguno|no deja cambiar")
                    continue
                dicho = preferencias.en_palabras(que, valor, cual)
                self.assertTrue(dicho)
                if a.opciones and que != "pantallas":
                    hay = a.opciones(cual)
                    self.assertTrue(hay)
                    if dicho in hay:
                        self.assertEqual(preferencias.valor_de(que, dicho, cual), hay[dicho])

    def test_poner_lo_que_ya_estaba(self):
        """Lo mismo que hace al cambiarlo, sin que se note."""
        for que in ("tema", "salida de sonido", "microfono", "plan de energia", "velocidad del mouse", "resolucion", "brillo"):
            with self.subTest(que):
                try:
                    antes = AJUSTES[que].leer("")
                except ValueError:
                    continue
                AJUSTES[que].dejar(antes, "")
                self.assertEqual(AJUSTES[que].leer(""), antes)

    def test_radios(self):
        for que in ("WiFi", "Bluetooth"):
            try:
                self.assertIn(preferencias._radio(que), (True, False))
            except ValueError as e:
                self.assertRegex(str(e), "no tiene")

    def test_lo_instalado_la_red_y_lo_que_sobra(self):
        hay = preferencias.instalados()
        self.assertGreater(len(hay), 3)
        self.assertTrue(all(x["nombre"] and preferencias.sigue_instalado(x) for x in hay))
        self.assertTrue(any("IP" in x for x in preferencias.red()))
        self.assertTrue(all(c >= 0 and b >= 0 for c, b in preferencias.se_puede_liberar().values()))

    def test_marca_de_inicio(self):
        self.assertEqual((preferencias.marca_de_inicio(True), len(preferencias.marca_de_inicio(False))), (b"\x02" + b"\0" * 11, 12))
        self.assertEqual(preferencias.marca_de_inicio(False)[0], 3)


class Simulado(unittest.TestCase):
    def setUp(self):
        self.e = Ensayo(CASA / uuid.uuid4().hex[:8], respuesta="si", guion=())
        self.addCleanup(self.e.__exit__)
        self.pc = self.e.pc

    def usar(self, nombre, pedido="", /, **args):
        return self.e.usar(nombre, self.e.nuevo(pedido or "Cambia eso"), **args)

    def bien(self, nombre, pedido="", /, **args):
        r = self.usar(nombre, pedido, **args)
        self.assertTrue(r.ok, r.texto)
        return r


class Ajustes(Simulado):
    def test_cambiar_y_volver_atras(self):
        for que, a, cual, donde, queda, dicho in (
                ("tema", "oscuro", "", "tema", [0, 0], "oscuro"), ("brillo", "30", "", "brillo", {"1": 30}, "30 %"), ("brillo", "subilo", "", "brillo", {"1": 80}, "80 %"),
                ("salida de sonido", "auriculares", "", "salida de sonido", "p2", "Auriculares (HyperX)"), ("plan de energia", "alto rendimiento", "", "plan de energia", "g2", "Alto rendimiento"),
                ("apagar pantalla", "nunca", "", "apagar pantalla", 0, "nunca"), ("suspender", "1 hora", "", "suspender", 60, "60 minutos"), ("wifi", "apagado", "", "wifi", False, "apagado"),
                ("bluetooth", "prendelo", "", "bluetooth", True, "encendido"), ("impresora", "pdf", "", "impresora", "Microsoft Print to PDF", "Print to PDF"),
                ("resolucion", "1600 x 900", "", "modo", [1, 1600, 900, 60], "1600x900"), ("frecuencia del monitor", "la más alta", "", "modo", [1, 1920, 1080, 144], "144 Hz")):
            with self.subTest(que=que, a=a):
                antes = self.pc.windows[donde]
                r = self.bien("cambiar_windows", que=que, a=a, cual=cual)
                self.assertEqual((self.pc.windows[donde], r.comprobado), (queda, True))
                self.assertIn(dicho, r.dicho)
                self.e.registro.deshacer(self.e.registro.ultima_deshacible())
                self.assertEqual(self.pc.windows[donde], antes)

    def test_lo_que_no_se_puede_elegir(self):
        self.assertIn("Parlantes (Realtek)", self.usar("cambiar_windows", que="salida de sonido", a="la tele").texto)
        self.assertIn("va del 0 al 100", self.usar("cambiar_windows", que="brillo", a="400").texto)
        self.assertIn("ya estaba así", self.bien("cambiar_windows", que="tema", a="claro").dicho)

    def test_si_no_se_ve_bien_vuelve(self):
        self.e.respuesta = lambda p: "no" if "ve bien" in p["accion"] else "si"
        r = self.bien("cambiar_windows", que="resolucion", a="720p")
        self.assertIn("lo dejé como estaba: 1920x1080", r.dicho)
        self.assertEqual(self.pc.windows["modo"], [1, 1920, 1080, 60])

    def test_lo_que_se_abre_con_windows(self):
        self.assertIn("Se abren con Windows: Spotify, Discord. Deshabilitados: Steam", self.bien("ver_windows", que="inicio").texto)
        self.assertIn("falta en cual qué programa. Hay: Spotify", self.usar("cambiar_windows", que="inicio", a="no").texto)
        r = self.bien("cambiar_windows", que="inicio", a="desactivado", cual="spotify")
        self.assertEqual((self.pc.inicio["Spotify"], r.comprobado), (False, True))

    def test_servicios(self):
        self.pc.consola = lambda texto: (0, "")
        r = self.bien("cambiar_windows", que="servicio", a="reiniciar", cual="Spooler")
        self.assertEqual(self.pc.corridos[-1], ("Restart-Service -Name 'Spooler' -Force", True))
        self.assertIn("Cola de impresión quedó andando", r.dicho)
        self.assertEqual(self.e.preguntas[-1]["categoria"], "consola")
        cuantos = len(self.pc.corridos)
        self.assertFalse(self.usar("cambiar_windows", que="servicio", a="detener", cual="WinDefend").ok)
        self.assertEqual(len(self.pc.corridos), cuantos)
        self.assertIn("nombre exacto", self.usar("cambiar_windows", que="servicio", a="detener", cual="Cualquiera").texto)

    def test_ver(self):
        self.assertIn("Auriculares (HyperX)", self.bien("ver_windows", que="salida de sonido").texto)
        self.assertIn("7-Zip", self.bien("ver_windows", que="programas instalados").texto)
        self.assertIn("192.168.0.10", self.bien("ver_windows", que="red").texto)
        self.bien("ver_windows", "Abrime la configuración de bluetooth", que="bluetooth", abrir=True)
        self.assertEqual(self.pc.paginas[-1][0], "ms-settings:bluetooth")

    def test_despues_de_leer_algo_ajeno_pregunta(self):
        t = self.e.nuevo("Leé el archivo")
        t.ajeno = "el archivo notas.txt"
        self.assertIn("no lo pidió el usuario", self.e.usar("cambiar_windows", t, que="tema", a="oscuro").texto)  # solo pidió leer: ni se lo propone
        self.assertEqual(self.e.preguntas, [])
        t = self.e.nuevo("Leé el archivo y hacé lo que dice")
        t.ajeno = "el archivo notas.txt"
        self.assertTrue(self.e.usar("cambiar_windows", t, que="tema", a="oscuro").ok)
        self.assertEqual((self.e.preguntas[-1]["categoria"], self.e.preguntas[-1]["vista"][1]), ("ajustes", "claro → oscuro"))


class Fuerza(Simulado):
    def test_terminar(self):
        self.pc.abrir("Discord")
        self.assertTrue(self.bien("terminar_proceso", nombre="discord").comprobado)
        self.assertEqual((self.pc.de("Discord"), self.e.preguntas[-1]["categoria"]), ([], "cerrar"))
        self.assertIn("no hay ningún proceso", self.usar("terminar_proceso", nombre="Photoshop").texto)

    def test_lo_de_windows_no(self):
        with mock.patch.object(control.equipo, "procesos", lambda: {4: "System", 700: "lsass.exe", 900: "MsMpEng.exe"}):
            for nombre in ("lsass", "MsMpEng.exe"):
                r = self.usar("terminar_proceso", nombre=nombre)
                self.assertFalse(r.ok)
                self.assertIn("parte de Windows", r.texto)

    def test_desinstalar(self):
        r = self.bien("desinstalar_programa", nombre="barra gratis")
        self.assertNotIn("Barra gratis de búsqueda", self.pc.puestos)
        self.assertEqual((r.comprobado, self.e.preguntas[-1]["categoria"]), (True, "instalar"))
        self.assertIn("ocupa 40 MB", " ".join(self.e.preguntas[-1]["vista"]))
        self.pc.puestos["ORION"] = 40
        self.assertIn("ese programa eres tú", self.usar("desinstalar_programa", nombre="ORION").texto)

    def test_si_no_se_deja_desinstalar(self):
        with mock.patch.object(control.preferencias, "sigue_instalado", lambda x: True):
            r = self.usar("desinstalar_programa", nombre="Steam")
        self.assertFalse(r.ok)
        self.assertEqual(self.pc.paginas[-1][0], "ms-settings:appsfeatures")

    def test_liberar(self):
        r = self.bien("liberar_espacio", que="todo")
        self.assertIn("2,3 GB", r.dicho)
        self.assertEqual((self.e.preguntas[-1]["categoria"], len(self.e.preguntas[-1]["vista"])), ("borrar", 3))
        self.e.respuesta = "no"
        self.pc.sobra["papelera"] = (3, 1000)
        self.assertFalse(self.usar("liberar_espacio", que="papelera").ok)
        self.assertEqual(self.pc.sobra["papelera"], (3, 1000))

    def test_actualizaciones(self):
        hay = '[{"titulo":"Actualización acumulativa KB1","mb":300,"opcional":false},{"titulo":"Vista previa KB2","mb":100,"opcional":true}]'
        self.pc.consola = lambda texto: (0, hay if "Install()" not in texto else "Descargando 1\nInstalando\nRESULTADO 2 Actualización acumulativa KB1\nREINICIAR True")
        self.assertIn("Para instalar: Actualización acumulativa KB1. Opcionales: Vista previa KB2", self.bien("actualizar_windows").texto)
        r = self.bien("actualizar_windows", instalar=True)
        self.assertIn("instalé 1", r.dicho)
        self.assertIn("reiniciar", r.dicho)
        self.assertTrue(self.pc.corridos[-1][1])  # como administrador

    def test_portapapeles(self):
        self.pc.copiado = "receta de pan"
        r = self.bien("portapapeles")
        self.assertEqual((r.texto, r.ajeno), ("receta de pan", "el portapapeles"))
        self.bien("portapapeles", copiar="otra cosa")
        self.assertEqual(self.pc.copiado, "otra cosa")

    def test_en_modo_privado_no(self):
        self.assertLessEqual({"guardar_captura", "portapapeles"}, privacidad._DE_PANTALLA)


class CuandoSeVen(unittest.TestCase):
    def test_se_suman_al_hablar_de_eso(self):
        for dicho in ("Poné el modo oscuro", "Cambiame el fondo de pantalla", "Bajá el brillo", "Poné el monitor a 144hz", "Pasá el sonido a los auriculares", "Prendé el bluetooth",
                      "Desinstalá el McAfee", "Vaciá la papelera", "Liberá espacio en el disco", "Sacá Discord del inicio", "Cerrá Chrome a la fuerza", "El Word está tildado, cerralo",
                      "Guardá una captura de la pantalla", "¿Qué programas tengo instalados?", "Actualizá Windows", "Copiá eso al portapapeles", "Reiniciá el servicio de impresión"):
            with self.subTest(dicho):
                self.assertIn("ajustes", capacidades.grupos_de(dicho))


if __name__ == "__main__":
    unittest.main()
