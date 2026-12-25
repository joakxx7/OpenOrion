"""ORION desde el celular: quién entra, qué puede pedir y qué no, también con trampas. No sale de esta PC: atiende en 127.0.0.1."""

import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from comun import Laboratorio

import celular
import qr
from windows import credenciales


class Celular(unittest.TestCase):
    def setUp(self):
        self.caja = {}
        for nombre, hace in (("guardar_llave", self.caja.__setitem__), ("llave", lambda n: self.caja.get(n, "")), ("borrar_llave", lambda n: self.caja.pop(n, None))):
            self.reemplaza(credenciales, nombre, hace)
        self.reemplaza(celular, "mi_direccion", lambda: "127.0.0.1")
        self.reemplaza(celular, "es_privada", lambda ip: self.privada)
        self.reemplaza(celular, "PUERTO", 0)
        self.privada, self.n = True, 0
        self.lab = Laboratorio(guion=["Tienes que llamar a Ana."] * 4)
        self.c = self.lab.celular
        self.addCleanup(self.c.terminar)

    def reemplaza(self, donde, nombre, que):
        m = mock.patch.object(donde, nombre, que)
        m.start()
        self.addCleanup(m.stop)

    def encender(self):
        # El puerto 0 es «cualquiera libre»: se fija acá, porque PUERTO ya quedó como valor de fábrica.
        real = celular._Servidor
        self.reemplaza(celular, "_Servidor", lambda c, ip: real(c, ip, 0))
        self.lab.poner("celular.activo", True)
        self.lugar = self.c._servidor.lugar

    def sumado(self):
        self.encender()
        self.secreto = self.c.sumar()["codigo"].replace("-", "").encode()
        self.assertIn("charla", self.pide("estado", nombre="Mi <b>Moto</b>"))
        return self.secreto

    def manda(self, cuerpo, ruta="/orion", **cabeceras):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"http://{self.lugar}{ruta}", cuerpo, cabeceras), timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def sobre(self, que, secreto=None, n=None, **datos):
        self.n += 1
        secreto = secreto or self.secreto
        return celular.quien(secreto) + celular.cerrar(secreto, "ida", json.dumps({"que": que, "n": n or self.n, **datos}).encode())

    def pide(self, que, **datos):
        va = self.sobre(que, **datos)
        codigo, cuerpo = self.manda(va)
        self.assertEqual(codigo, 200)
        return json.loads(celular.abrir(self.secreto, "vuelta", cuerpo, va[8:24]))

    def test_apagado_de_fabrica_y_solo_en_red_privada(self):
        self.c.revisar(ya=True)
        self.assertFalse(self.c.anda)
        with self.assertRaises(ValueError):
            self.c.sumar()
        self.privada = False
        self.lab.poner("celular.activo", True)
        self.assertFalse(self.c.anda)
        self.assertIn("pública", self.c.estado()["problema"])
        self.privada = True
        self.encender()
        self.assertTrue(self.c.anda)
        self.privada = False  # se fue a un bar con la notebook
        self.c.revisar(ya=True)
        self.assertFalse(self.c.anda)
        self.lab.poner("celular.activo", False)
        self.assertEqual(self.c.estado()["problema"], "")

    def test_se_suma_y_pide(self):
        self.sumado()
        [c] = self.c.lista()
        self.assertNotIn("<", c["nombre"])
        self.assertNotIn(self.secreto.decode(), json.dumps(self.lab.memoria.meta("celulares")))  # el código queda con las claves, en Windows
        self.assertEqual(self.pide("pedir", texto="¿qué tengo pendiente?"), {"respuesta": ""})
        t = self.lab.trabajos.historial(1, "charla")[0]
        self.assertEqual(t["pedido"], "¿qué tengo pendiente?")
        self.lab.hasta(lambda: not self.lab.trabajos.activos())
        self.assertIn("¿qué tengo pendiente?", [m["texto"] for m in self.pide("estado")["charla"]])

    def test_el_codigo_sirve_una_vez_y_vence(self):
        usado = self.sumado()
        self.assertEqual(self.manda(self.sobre("estado", b"ABCDEFGHJKLMNPQR"))[0], 403)
        self.secreto = self.c.sumar()["codigo"].replace("-", "").encode()
        self.c._nuevo = self.c._nuevo[0], 0  # pasaron los cinco minutos
        self.assertEqual(self.manda(self.sobre("estado"))[0], 403)
        self.c.quitar(self.c.lista()[0]["id"])
        self.assertEqual(self.manda(self.sobre("estado", usado))[0], 403)
        self.assertEqual(self.caja, {})

    def test_trampas(self):
        self.sumado()
        bueno = self.sobre("pedir", texto="contame algo")
        self.assertEqual(self.manda(bueno)[0], 200)
        self.assertEqual(self.manda(bueno)[0], 403, "repitió un pedido viejo")
        self.assertEqual(self.manda(self.sobre("estado", n=1))[0], 403, "un número de antes")
        otro = bytearray(self.sobre("estado"))
        otro[30] ^= 1
        self.assertEqual(self.manda(bytes(otro))[0], 403, "lo tocaron en el camino")
        for basura in (b"", b"x", b"x" * 200, b'{"que": "pedir"}'):
            self.assertEqual(self.manda(basura)[0], 403)
        self.assertEqual(self.manda(b"x" * 30_000)[0], 403)
        self.assertEqual(self.manda(self.sobre("estado"), Host="malo.com")[0], 403, "otro nombre que apunta acá")
        self.assertEqual(self.manda(self.sobre("estado"), Origin="http://malo.com")[0], 403, "otra página")
        for ruta in ("/estado", "/confirmar", "/ajuste", "/orion/../ajuste"):
            self.assertEqual(self.manda(self.sobre("estado"), ruta)[0], 403, ruta)
        for ruta in ("/index.html", "/nucleo.js", "/../claves.env", "/sesion.json", "/?llave=x"):
            self.assertEqual(self.manda(None, ruta)[0], 404, ruta)
        for que in ("confirmar", "ajuste", "atender", "__init__"):
            self.assertIn("no existe", self.pide(que)["error"])

    def test_no_escucha_a_los_de_afuera(self):
        self.encender()
        s = self.c._servidor
        self.assertTrue(s.verify_request(None, ("192.168.1.30", 5)))
        for ip in ("8.8.8.8", "100.64.0.3", "169.254.3.3"):
            self.assertFalse(s.verify_request(None, (ip, 5)), ip)

    def test_muchos_intentos_cierran_la_puerta(self):
        self.sumado()
        for _ in range(celular._MALOS):
            self.manda(b"x" * 100)
        self.assertEqual(self.manda(self.sobre("estado"))[0], 403)
        self.c._cerrado = 0
        self.assertIn("charla", self.pide("estado"))

    def test_desde_el_celular_no_se_aprueba(self):
        self.sumado()
        pregunta = {"id": 1, "categoria": "archivos"}
        with mock.patch.object(self.lab.permisos, "pendientes", return_value=[pregunta]), mock.patch.object(self.lab.permisos, "responder") as responder:
            self.assertTrue(self.pide("estado")["espera_clic"])
            for si in ("sí", "dale", "ok, hacelo"):
                self.assertNotEqual(self.pide("pedir", texto=si)["respuesta"], "", si)
            responder.assert_not_called()
            self.pide("pedir", texto="no")  # decir que no, siempre se puede
            responder.assert_called_once_with(1, "no")

    def test_no_toca_lo_privado(self):
        self.sumado()
        self.assertIn("en la PC", self.pide("pedir", texto="modo privado")["respuesta"])
        self.lab.poner("privado.activo", True)
        for que in ("estado", "pedir", "parar"):
            self.assertEqual(self.pide(que, texto="hola"), {"privado": True})

    def test_el_modelo_no_puede_encenderlo(self):
        from cerebro import decision
        from herramientas import base
        for dicho in ("encendé el celular", "activá lo del celular", "dejá que te hable desde el celular"):
            self.assertNotEqual((decision.modo(dicho) or ("",))[0], "celular.activo")
        self.assertFalse([n for n, h in base.todas.items() if "celular.activo" in str(h.__dict__)])


class Dibujo(unittest.TestCase):
    def test_partes_fijas(self):
        m = qr.matriz("http://192.168.100.100:8766/#ABCD-EFGH-JKLM-NPQR")
        self.assertEqual({len(m), *map(len, m)}, {33})
        esquina = ["1111111", "1000001", "1011101", "1011101", "1011101", "1000001", "1111111"]
        for y, x in ((0, 0), (0, 26), (26, 0)):
            self.assertEqual(["".join("1" if v else "0" for v in fila[x:x + 7]) for fila in m[y:y + 7]], esquina)
        with self.assertRaises(ValueError):
            qr.matriz("x" * 79)

    def test_se_vuelve_a_leer(self):
        """Lo lee como lo haría un celular: el formato, la máscara, el recorrido y las letras de control."""
        for texto in ("http://192.168.1.34:8766/#ABCD-EFGH-JKLM-NPQR", "hola", "ñandú " * 9):
            m = qr.matriz(texto)
            una, otra = qr._lugares_formato()
            formatos = {"".join("1" if m[y][x] else "0" for y, x in lugares) for lugares in (una, otra)}
            self.assertEqual(len(formatos), 1)
            mascara = next(k for k in range(8) if f"{qr._formato(k):015b}" in formatos)
            fijas = {*qr._fijas(), *una, *otra}
            bits, sube = "", True
            for col in [c for c in range(32, 0, -2) if c > 6] + [5, 3, 1]:
                for f in range(32, -1, -1) if sube else range(33):
                    for c in (col, col - 1):
                        if (f, c) not in fijas:
                            bits += "1" if m[f][c] != qr._MASCARAS[mascara](f, c) else "0"
                sube = not sube
            todo = [int(bits[i:i + 8], 2) for i in range(0, 800, 8)]
            for i in range(20):  # con las letras de control bien puestas, todas estas cuentas dan cero
                suma = 0
                for d in todo:
                    suma = qr._por(suma, qr._EXP[i]) ^ d
                self.assertEqual(suma, 0)
            largo = int(bits[4:12], 2)
            self.assertEqual((bits[:4], bytes(int(bits[12 + i * 8:20 + i * 8], 2) for i in range(largo)).decode()), ("0100", texto))
