"""La bolita: dónde se pone, qué hace el mouse y cuándo aparece. No mueve el mouse del usuario, y lo que dibuja casi no se ve."""

import re
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

import comun  # noqa: F401  primero: aparta los datos del usuario

import principal
from ajustes import Ajustes
from cerebro import decision
from windows import bolita, ventanas
from windows.ventanas import Monitor, user32

UNO = Monitor(1, True, (0, 0, 1920, 1080), (0, 0, 1920, 1040))
DOS = Monitor(2, False, (1920, -200, 4480, 1240), (1920, -200, 4480, 1200))   # más grande y más arriba
IZQ = Monitor(3, False, (-1366, 0, 0, 768), (-1366, 0, 0, 728))


class Lugares(unittest.TestCase):
    def test_nunca_queda_afuera(self):
        for x, y in ((-9000, -9000), (99999, 500), (1919, 1079), (1920, -199), (3000, 1300), (-700, 760), (960, 540)):
            cx, cy, m = bolita.acercar(x, y, 50, [UNO, DOS, IZQ])
            a, b, c, d = m.trabajo
            self.assertTrue(a + 50 <= cx <= c - 50 and b + 50 <= cy <= d - 50, (x, y, cx, cy))

    def test_queda_en_el_monitor_donde_la_soltaron(self):
        self.assertEqual(bolita.acercar(3000, 300, 50, [UNO, DOS, IZQ]), (3000, 300, DOS))
        self.assertEqual(bolita.acercar(-700, 300, 50, [UNO, DOS, IZQ]), (-700, 300, IZQ))
        self.assertEqual(bolita.acercar(1935, 300, 50, [UNO, DOS, IZQ])[2], DOS)   # entre dos: se corre al más cercano

    def test_si_desenchufan_ese_monitor_vuelve_a_uno_que_este(self):
        self.assertEqual(bolita.acercar(3000, 300, 50, [UNO]), (1870, 300, UNO))

    def test_de_entrada_abajo_a_la_derecha(self):
        x, y = bolita.de_entrada([DOS, UNO], 50)
        self.assertTrue(1700 < x < 1870 and 900 < y < 990, (x, y))


class EnPantalla(unittest.TestCase):
    """La ventana de verdad, con un dibujo casi transparente y el mouse de mentira."""

    def setUp(self):
        self.hizo, self.avisos, self.guardado, self.mouse = [], [], [], (0, 0)
        self.b = bolita.Bolita(lambda modo: self.hizo.append(("clic", modo)), lambda: self.hizo.append("doble"), lambda n: self.hizo.append(("rueda", n)),
                               lambda: [], self.avisos.append, self.guardado.append)
        self.b._mouse = lambda: self.mouse
        self.b.empezar()
        self.addCleanup(self.b.terminar)

    def hasta(self, condicion, que):
        limite = time.monotonic() + 3
        while not condicion():
            self.assertLess(time.monotonic(), limite, que)
            time.sleep(0.01)

    def cuadro(self, lado=136, **mas):
        self.b.cuadro(b"\0\0\0\1" * lado * lado, "bola", lado, lado, **mas)

    def mensaje(self, *cual):
        user32.PostMessageW(self.b._bola.id, *cual)

    def tocar(self, *puntos):
        """Aprieta en el primero, pasa por los demás y suelta."""
        for n, p in enumerate(puntos):
            self.mouse = p
            self.mensaje(0x200 if n else 0x201, 0, 0)
            time.sleep(0.05)
        self.mensaje(0x202, 0, 0)

    def test_aparece_sin_quitar_el_teclado(self):
        adelante = user32.GetForegroundWindow()
        self.cuadro(modo="escucha")
        self.hasta(lambda: self.b.visible, "no apareció")
        marcas = user32.GetWindowLongW(self.b._bola.id, -20)
        self.assertEqual(marcas & 0x08080088, 0x08080088)   # sin foco, en capas, sin botón en la barra y siempre adelante
        self.assertNotEqual(user32.GetForegroundWindow(), self.b._bola.id)
        self.assertEqual(self.b._bola.medida, (136, 136))
        self.assertTrue(adelante is None or adelante != self.b._bola.id)
        self.assertNotIn(self.b._bola.id, [v.id for v in ventanas.ventanas()])   # no cuenta como un programa abierto
        self.b.cuadro(b"", "bola", 0, 0)
        self.hasta(lambda: not self.b.visible, "no se escondió")

    def test_un_clic_dos_y_la_rueda(self):
        self.cuadro(modo="habla")
        self.hasta(lambda: self.b.visible, "no apareció")
        self.tocar((10, 10))
        self.hasta(lambda: self.hizo == [("clic", "habla")], self.hizo)
        self.tocar((10, 10))
        self.tocar((10, 10))
        self.hasta(lambda: len(self.hizo) == 2, self.hizo)
        time.sleep(0.4)
        self.assertEqual(self.hizo[1:], ["doble"])
        self.mensaje(0x20A, 120 << 16, 0)
        self.mensaje(0x20A, (-120 & 0xFFFF) << 16, 0)
        self.hasta(lambda: len(self.hizo) == 4, self.hizo)
        self.assertEqual({x[1] for x in self.hizo[2:]}, {1, -1})

    def test_se_arrastra_y_se_acuerda(self):
        self.cuadro()
        self.hasta(lambda: self.b.visible, "no apareció")
        x, y = self.b._lugar
        self.tocar((500, 500), (450, 480), (300, 350))
        self.hasta(lambda: self.guardado, "no guardó dónde quedó")
        self.assertEqual(self.guardado, [(x - 200, y - 150)])
        self.assertEqual(self.hizo, [])   # arrastrar no es un clic
        lleva = [a["lleva"] for a in self.avisos if "lleva" in a]
        self.assertEqual(sorted(lleva), [False, True])

    def test_deja_pasar_el_clic_cuando_orion_usa_el_mouse(self):
        self.cuadro()
        self.hasta(lambda: self.b.visible, "no apareció")
        atraviesa = lambda: bool(user32.GetWindowLongW(self.b._bola.id, -20) & 0x20)
        self.assertFalse(atraviesa())
        self.b.apartar()
        self.assertTrue(atraviesa())
        self.hasta(lambda: not atraviesa(), "no volvió a atender el mouse")

    def test_cuenta_donde_esta_el_mouse(self):
        self.cuadro()
        self.hasta(lambda: self.b.visible, "no apareció")
        (x, y), radio = self.b._lugar, self.b._radio
        self.mouse = (x + 2 * radio, y - radio)
        dice = self.b.cuadro(b"\0\0\0\1" * 136 * 136, "bola", 136, 136)
        self.assertEqual((dice["lugar"], [round(v) for v in dice["mouse"]]), ([x, y], [2, -1]))

    def test_dormida(self):
        self.b.dormir()
        self.cuadro(dormida=True)
        time.sleep(0.1)
        self.assertFalse(self.b.visible)
        self.b.dormir()
        self.hasta(lambda: self.b.visible, "no quedó a la vista")

    def test_dibujos_que_no_sirven(self):
        for puntos, que, ancho, alto in ((b"1234", "bola", 2, 2), (b"1234", "otra", 1, 1), (b"", "bola", -1, 0), (b"1234", "globo", 1, True), (b"1234", "bola", "1", 1), (b"", "bola", 901, 901)):
            with self.assertRaises(ValueError):
                self.b.cuadro(puntos, que, ancho, alto)


class Cuando(unittest.TestCase):
    """Qué hace el programa con cada gesto."""

    def programa(self, tapada=True, abierta=True, gaming=False, **ajustes):
        p, self.avisos = object.__new__(principal.Programa), []
        p.canal, p.ventana, p.servidor, p.orion, p.bolita = mock.Mock(avisar=self.avisos.append), mock.Mock(id=7 if abierta else None, a_la_vista=False), mock.Mock(escuchando=1), mock.Mock(), mock.Mock()
        p.orion.ajustes = {"bolita.cuando": "hablar", "bolita.clic": "hablar", "bolita.tamano": 104, **ajustes}
        p.orion.privacidad.sin_microfono, p.orion.gaming.activo, p._tapada = False, gaming, tapada
        return p

    def test_hablarle_en_segundo_plano(self):
        self.programa().hablar()
        self.assertEqual(self.avisos, [{"tipo": "hablar", "fondo": True}])

    def test_con_la_ventana_cerrada_la_abre_sin_ponerla_adelante(self):
        p = self.programa(abierta=False)
        p.hablar()
        p.ventana.mostrar.assert_called_once_with(minimizada=True)

    def test_apagada_o_con_un_juego_no_aparece(self):
        for mas in ({"bolita.cuando": "nunca"}, {"gaming": True}):
            p = self.programa(abierta=False, **mas)
            p.hablar()
            self.assertEqual(self.avisos, [{"tipo": "hablar"}])
            p.ventana.mostrar.assert_called_once_with(minimizada=False)

    def test_el_clic(self):
        p = self.programa()
        p._clic_en_la_bolita("habla")
        p._clic_en_la_bolita("escucha")
        self.assertEqual(self.avisos, [{"tipo": "hablar", "fondo": True}, {"tipo": "bolita", "gesto": "dejar"}])
        p.ventana.mostrar.assert_not_called()

    def test_un_permiso_se_contesta_viendo_que_es(self):
        for modo in ("permiso", "pregunta"):
            p = self.programa()
            p._clic_en_la_bolita(modo)
            p.ventana.mostrar.assert_called_once_with()
            self.assertEqual(self.avisos, [])
            p.orion.permisos.responder.assert_not_called()

    def test_la_rueda_tiene_tope(self):
        p = self.programa()
        p._rueda_en_la_bolita(1)
        p.orion.poner.assert_called_once_with("bolita.tamano", 114)
        p = self.programa(**{"bolita.tamano": 180})
        p._rueda_en_la_bolita(1)
        p.orion.poner.assert_not_called()

    def test_el_menu(self):
        p = self.programa()
        menu = {o[0]: o[1] for o in p._menu_de_la_bolita() if o}
        menu["Detener lo que está haciendo"]()
        p.orion.trabajos.cancelar.assert_called_once_with(None)
        menu["Configurar la bolita"]()
        self.assertEqual(self.avisos[-1], {"tipo": "abrir", "panel": "ajustes", "vista": "bolita"})
        p.orion.ajustes = mock.MagicMock(opciones=lambda c: ["sola", "circulo", "gota"], __getitem__=lambda s, c: "gota")
        menu["Cambiar de forma"]()
        p.orion.poner.assert_called_once_with("bolita.forma", "sola")   # después de la última, la primera
        menu["Ocultar la bolita"]()
        self.assertEqual(self.avisos[-1], {"tipo": "bolita", "gesto": "ocultar"})


class Pidiendolo(unittest.TestCase):
    def test_se_configura_hablando(self):
        for dicho, espera in {"Mostrá siempre la bolita": ("bolita.cuando", "siempre"), "dejá la bolita siempre a la vista": ("bolita.cuando", "siempre"),
                              "Quitá la bolita": ("bolita.cuando", "nunca"), "no quiero ver más la bolita": ("bolita.cuando", "nunca"),
                              "que la bolita aparezca solo cuando te hablo": ("bolita.cuando", "hablar"), "volvé a mostrar la bolita": ("bolita.cuando", "hablar"),
                              "hacé la bolita más grande": ("bolita.tamano", 24), "Quiero la bolita más chica": ("bolita.tamano", -24), "agrandá la bolita": ("bolita.tamano", 24),
                              "que la bolita sea un corazón": ("bolita.forma", "corazon"), "poné la bolita en forma de estrella": ("bolita.forma", "estrella"),
                              "convertí la bolita en un cubo": ("bolita.forma", "cuadrado"), "que la bolita cambie de forma sola": ("bolita.forma", "sola"),
                              "poné la bolita más transparente": ("bolita.transparencia", 20)}.items():
            self.assertEqual(decision.modo(dicho), espera, dicho)
        for no in ("dibujá una bolita roja", "¿qué es la bolita?", "hacé un juego con una bolita más grande", "borrá la carpeta bolita"):
            self.assertIsNone(decision.modo(no), no)

    def test_las_formas_son_las_mismas_en_los_dos_lados(self):
        dibujo = (Path(principal.__file__).parent / "ventana" / "formas.js").read_text("utf-8")
        lista = re.findall(r'^  (\w+): \["', dibujo, re.M)
        self.assertEqual(["sola", *lista], Ajustes.opciones("bolita.forma"))
        self.assertEqual(set(re.findall(r': "(\w+)"', dibujo.split("POR_MODO = {")[1].split("};")[0])) - set(lista), set())
        self.assertEqual(set(decision._FORMAS.values()), set(lista))

    def test_cambia_en_el_momento(self):
        e = comun.Laboratorio(guion=[], respuesta=None)
        self.assertIn("más grande", e.pedir("hacé la bolita más grande")["respuesta"])
        self.assertEqual(e.ajustes["bolita.tamano"], 128)
        for _ in range(5):
            ultima = e.pedir("hacé la bolita más grande")["respuesta"]
        self.assertEqual((e.ajustes["bolita.tamano"], "no puede" in ultima), (180, True))
        self.assertIn("siempre", e.pedir("mostrá siempre la bolita")["respuesta"])


if __name__ == "__main__":
    unittest.main()
