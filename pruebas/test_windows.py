"""Pruebas reales sobre Windows, con ventanas propias que se abren y se cierran solas.

Se ven unos segundos en la pantalla. No tocan ninguna otra ventana.
"""

import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from windows import captura, controles, entrada, equipo, ventanas
from windows.bandeja import Bandeja, como_atajo


def abrir_formulario(titulo, cual="formulario.ps1"):
    p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                          str(Path(__file__).with_name(cual)), "-Titulo", titulo],
                         creationflags=subprocess.CREATE_NO_WINDOW)
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        for v in ventanas.ventanas():
            if v.titulo == titulo:
                time.sleep(0.3)
                return p, v
        time.sleep(0.1)
    p.kill()
    raise RuntimeError("no se abrió el formulario de prueba")


class Atajos(unittest.TestCase):
    ICONO = Path(__file__).parent.parent / "icono.ico"

    def test_uno_de_verdad(self):
        tocado, combinacion = threading.Event(), "ctrl+alt+shift+f11"
        una, otra = (Bandeja(self.ICONO, lambda: [("Abrir", lambda: None, False)]) for _ in range(2))
        una.empezar()
        otra.empezar()
        try:
            sigue = []

            def tocar(mantenido):
                sigue.append(mantenido)
                tocado.set()
            una.poner_atajo(1, combinacion, tocar)
            with self.assertRaisesRegex(ValueError, "otro programa ya usa"):
                otra.poner_atajo(1, combinacion, tocar)
            codigos = entrada.interpretar(combinacion)
            entrada._enviar(*[entrada._tecla(c) for c in codigos])
            try:
                self.assertTrue(tocado.wait(3), "el atajo no llegó")
                self.assertTrue(sigue[0](), "todavía estaba apretado")
            finally:
                entrada._enviar(*[entrada._tecla(c, soltar=True) for c in reversed(codigos)])
            time.sleep(0.1)
            self.assertFalse(sigue[0](), "ya estaba suelto")
            una.poner_atajo(1, "", tocar)  # sin atajo: queda libre para otro
            otra.poner_atajo(1, combinacion, tocar)
        finally:
            una.terminar()
            otra.terminar()

    def test_cuales_sirven(self):
        self.assertEqual(como_atajo("ctrl+alt+j"), (3, ord("J")))
        self.assertEqual(como_atajo("ctrl+shift+f12"), (6, 0x7B))
        for malo in ("j", "f12", "shift+a", "ctrl", "ctrl+alt", "win+r", "ctrl+nada"):
            with self.assertRaises(ValueError, msg=malo):
                como_atajo(malo)


class Puertos(unittest.TestCase):
    def test_quien_llega(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.assertEqual(equipo.escuchan(s.getsockname()[1]), ["127.0.0.1"])
            self.assertFalse(equipo.expuesto(s.getsockname()[1]))
        self.assertTrue(equipo.expuesto(135))  # el servicio RPC de Windows siempre atiende a la red


class Ventanas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proceso, cls.v = abrir_formulario("Prueba de ventanas de ORION")
        cls.id = cls.v.id

    @classmethod
    def tearDownClass(cls):
        cls.proceso.kill()

    def test_monitores(self):
        todos = ventanas.monitores()
        self.assertEqual(len([m for m in todos if m.principal]), 1)
        self.assertEqual(ventanas.monitor(todos[-1].numero), todos[-1])
        with self.assertRaisesRegex(ValueError, "no hay monitor 9"):
            ventanas.monitor(9)

    def test_buscar(self):
        self.assertEqual(ventanas.buscar("prueba de ventanas").id, self.id)
        self.assertEqual(ventanas.buscar(str(self.id)).id, self.id)
        self.assertIn("PowerShell", self.v.programa)
        with self.assertRaisesRegex(ValueError, "Abiertas:"):
            ventanas.buscar("programa que no existe jamás")
        self.assertIn("-Titulo", ventanas.orden_de(self.v.pid))
        self.assertEqual(ventanas.orden_de(0), "")
        antes, ventanas.juegos = ventanas.juegos, {self.v.exe}
        try:
            self.assertEqual(ventanas.buscar("el juego").exe, self.v.exe)
        finally:
            ventanas.juegos = antes

    def test_acomodar_en_cada_monitor(self):
        inicial = ventanas.lugar_de(self.id)
        for m in ventanas.monitores():
            for accion in ("izquierda", "abajo derecha", "maximizar", "restaurar", "minimizar"):
                with self.subTest(monitor=m.numero, accion=accion):
                    self.assertTrue(ventanas.acomodar(self.id, accion, m.numero))
                    if accion != "minimizar":
                        self.assertEqual(ventanas.monitor_de(self.id).numero, m.numero)
        izquierda = ventanas.monitor().trabajo
        ventanas.acomodar(self.id, "izquierda", ventanas.monitor().numero)
        marco = ventanas.marco(self.id)
        self.assertAlmostEqual(marco[2] - marco[0], (izquierda[2] - izquierda[0]) / 2, delta=16)
        self.assertTrue(ventanas.volver_a(self.id, inicial))
        self.assertEqual(ventanas.lugar_de(self.id)[1:], inicial[1:])

    def test_activar(self):
        entrada.esperar_al_usuario(lambda: None, 30)
        ventanas.acomodar(self.id, "minimizar")
        self.assertTrue(ventanas.activar(self.id))
        self.assertEqual(ventanas.activa().id, self.id)


class Controles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proceso, v = abrir_formulario("Prueba de controles de ORION")
        cls.id = v.id

    @classmethod
    def tearDownClass(cls):
        cls.proceso.kill()

    def estado(self):
        return next(c.nombre for c in controles.leer(self.id)[0] if c.id == "estado")

    def test_leer(self):
        lista, total = controles.leer(self.id)
        dichos = [str(c) for c in lista]
        self.assertGreater(total, 6)
        self.assertTrue(any(d.startswith("botón «Guardar»") for d in dichos), dichos)
        self.assertTrue(any("casilla «Recibir avisos», " in d and "marcado" in d for d in dichos), dichos)
        self.assertTrue(any("es una contraseña" in d for d in dichos), dichos)
        solo, _ = controles.leer(self.id, "enviar")
        self.assertEqual([c.nombre for c in solo], ["Enviar mensaje"])

    def test_completar_y_guardar(self):
        campo = controles.encontrar(self.id, "Nombre")
        self.assertEqual(controles.escribir(self.id, campo, "Ana Pérez ñandú")[0], True)
        self.assertEqual(controles.valor(campo), "Ana Pérez ñandú")
        casilla = controles.encontrar(self.id, "avisos")
        self.assertTrue(controles.marcar(casilla, False))
        self.assertIs(controles.encontrar(self.id, "avisos").marcado, False)
        self.assertTrue(controles.marcar(casilla, True))
        entrada.esperar_al_usuario(lambda: None, 30)
        self.assertTrue(controles.elegir(self.id, controles.encontrar(self.id, "Ciudad"), "mendoza"))
        with self.assertRaisesRegex(ValueError, "no pude elegir «Tokio»"):
            controles.elegir(self.id, controles.encontrar(self.id, "Ciudad"), "Tokio")
        self.assertEqual(controles.pulsar(self.id, controles.encontrar(self.id, "Guardar")), "control")
        time.sleep(0.3)
        self.assertEqual(self.estado(), "Guardado: Ana Pérez ñandú, Mendoza, avisos True")

    def test_no_escribe_contrasenas(self):
        with self.assertRaisesRegex(ValueError, "contraseña"):
            controles.escribir(self.id, controles.encontrar(self.id, "Clave"), "secreto")

    def test_no_existe(self):
        with self.assertRaisesRegex(ValueError, "no encontré «Botón fantasma»"):
            controles.encontrar(self.id, "Botón fantasma")

    def test_teclado_y_mouse(self):
        entrada.esperar_al_usuario(lambda: None, 30)
        campo = controles.encontrar(self.id, "Nombre")
        controles.escribir(self.id, campo, "")
        self.assertTrue(ventanas.activar(self.id))
        campo.elemento.SetFocus()
        entrada.escribir(self.id, "Con teclado: áéí ñ @ 100%")
        time.sleep(0.2)
        self.assertEqual(controles.valor(campo), "Con teclado: áéí ñ @ 100%")
        entrada.teclas(self.id, "ctrl+a")
        entrada.teclas(self.id, "suprimir")
        time.sleep(0.2)
        self.assertEqual(controles.valor(campo), "")
        controles.clic_en(self.id, controles.encontrar(self.id, "Enviar mensaje"))
        time.sleep(0.3)
        self.assertEqual(self.estado(), "Mensaje enviado")

    def test_no_escribe_en_otra_ventana(self):
        with self.assertRaisesRegex(RuntimeError, "dejó de estar adelante"):
            entrada.escribir(1, "esto no debe escribirse")

    def test_teclas_prohibidas(self):
        for mala in ("win+r", "win+x", "ctrl+inventada", ""):
            with self.assertRaises(ValueError):
                entrada.interpretar(mala)
        self.assertEqual(entrada.interpretar("Ctrl + S"), [0x11, ord("S")])

    def test_captura(self):
        foto = captura.de_ventana(self.id)
        self.assertTrue(foto.png.startswith(b"\x89PNG"))
        self.assertGreater(len(foto.png), 1000)
        # El centro del botón, llevado a coordenadas de la imagen y de vuelta, cae en el mismo botón.
        boton = controles.encontrar(self.id, "Guardar")
        i, a, d, b = foto.area
        x, y = (boton.area[0] + boton.area[2]) / 2, (boton.area[1] + boton.area[3]) / 2
        vuelta = foto.punto((x - i) * 1000 / (d - i), (y - a) * 1000 / (b - a))
        self.assertAlmostEqual(vuelta[0], x, delta=2)
        self.assertAlmostEqual(vuelta[1], y, delta=2)
        for m in ventanas.monitores():
            self.assertLessEqual(captura.de_monitor(m.numero, 800).ancho, 800)
        # Un pedazo, y agrandado: el mismo botón sigue en su lugar.
        parte = captura.de_ventana(self.id, minimo=1280, parte=(i + 5, a + 60, d - 20, b - 30))
        self.assertEqual(max(parte.ancho, parte.alto), 1280)
        self.assertEqual(parte.area, (i + 5, a + 60, d - 20, b - 30))

    def test_nota_los_cambios(self):
        antes = captura.miniatura(self.id)
        self.assertFalse(captura.distintas(antes, captura.miniatura(self.id)))
        controles.escribir(self.id, controles.encontrar(self.id, "Nombre"), "Algo largo para que se note en la imagen")
        controles.pulsar(self.id, controles.encontrar(self.id, "Enviar mensaje"))
        time.sleep(0.3)
        self.assertTrue(captura.distintas(antes, captura.miniatura(self.id)))


if __name__ == "__main__":
    unittest.main()
