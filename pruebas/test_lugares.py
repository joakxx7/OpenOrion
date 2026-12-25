"""Dónde se guardan los modelos: elegirlo, pasarlos a otra carpeta y no perder ninguno. Siempre con carpetas de prueba."""

import contextlib
import hashlib
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from comun import CASA, Laboratorio
import componentes
import lugares
import mudanza
from cerebro import llamacpp, servidor_modelo
from cerebro.motores import MotorOllama
from herramientas import modelos as herramienta, yo
from web import catalogos
from web.catalogos import HF, OLLAMA, Modelo
from windows import equipo, ollama

G = 2**30
FICHA = {"windows": "Windows 10", "cpu": "Ryzen", "gpu": "RTX 3060", "vram": 12, "ram": 32, "hilos": 16}


class ConCarpetas(unittest.TestCase):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="orion-prueba-lugares-"))
        self.addCleanup(shutil.rmtree, self.raiz, True)
        self.ollama, self.otros = self.raiz / "usuario" / ".ollama" / "models", self.raiz / "usuario" / ".orion" / "modelos"
        self.nueva = self.raiz / "disco" / lugares.NOMBRE
        for p in (mock.patch.dict("os.environ", {"OLLAMA_MODELS": str(self.ollama)}),
                  mock.patch.multiple(llamacpp, LUGAR=self.otros, _ANOTADOS=self.otros / "modelos.json", _PROBADOS=self.otros / "probados.json")):
            p.start()
            self.addCleanup(p.stop)

    def con_modelos(self, ollama=None, otros=None):
        """Uno de Ollama y otro de Hugging Face, con contenido que se puede comprobar."""
        ollama, otros = ollama or self.ollama, otros or self.otros
        (ollama / "blobs").mkdir(parents=True)
        (ollama / "blobs" / "sha256-aaa").write_bytes(b"o" * 9_000_000)
        manifiesto = ollama / "manifests/registry.ollama.ai/library/qwen3.5/9b"
        manifiesto.parent.mkdir(parents=True)
        manifiesto.write_text("{}")
        (otros / "uno").mkdir(parents=True)
        (otros / "uno" / "uno.gguf").write_bytes(b"h" * 1_000_000)

    def enteros(self):
        """Se encuentran por el camino de siempre, estén donde estén."""
        self.assertEqual((self.ollama / "blobs" / "sha256-aaa").read_bytes(), b"o" * 9_000_000)
        self.assertTrue((self.ollama / "manifests/registry.ollama.ai/library/qwen3.5/9b").is_file())
        self.assertEqual((self.otros / "uno" / "uno.gguf").read_bytes(), b"h" * 1_000_000)


class Pasarlos(ConCarpetas):
    def test_ida_otra_y_vuelta(self):
        self.con_modelos()
        self.assertEqual(lugares.ahora(), self.ollama.resolve())
        avances, soltados = [], []
        self.assertEqual(lugares.pasar(self.nueva, lambda h, t: avances.append((h, t)), soltar=lambda: soltados.append(1)), self.nueva.resolve())
        self.assertTrue(self.ollama.is_junction() and self.otros.is_junction())
        self.enteros()
        self.assertTrue((self.nueva / "Ollama/blobs/sha256-aaa").is_file() and (self.nueva / "Otros/uno/uno.gguf").is_file())
        self.assertEqual({t for _, t in avances}, {10_000_002})
        self.assertEqual(len(soltados), 2)
        self.assertEqual(lugares.viajes(self.nueva), [])
        tercera = self.raiz / "tercero"
        lugares.pasar(tercera)
        self.enteros()
        self.assertEqual(lugares.ahora(), tercera.resolve())
        self.assertFalse(any(p.is_file() for p in self.nueva.rglob("*")))  # no quedan copias ocupando lugar
        lugares.pasar(None)
        self.assertFalse(self.ollama.is_junction() or self.otros.is_junction())
        self.enteros()
        self.assertEqual(lugares.viajes(None), [])

    def test_en_una_pc_nueva_no_hay_nada_que_copiar(self):
        lugares.pasar(self.nueva)
        (self.ollama / "blobs").mkdir()  # lo próximo que se baje ya va allá
        self.assertTrue((self.nueva / "Ollama" / "blobs").is_dir())

    def test_si_se_corta_quedan_donde_estaban(self):
        self.con_modelos()

        def corta():
            raise RuntimeError("lo cancelaron")
        with self.assertRaises(RuntimeError):
            lugares.pasar(self.nueva, comprobar=corta)
        self.assertFalse(self.ollama.is_junction())
        self.enteros()

    def test_usa_los_que_quedaron_de_antes(self):
        self.con_modelos(self.nueva / "Ollama", self.nueva / "Otros")  # formateó la PC, y estos estaban en el otro disco
        lugares.pasar(self.nueva)
        self.enteros()
        self.assertEqual(lugares.ahora(), self.nueva.resolve())

    def test_no_mezcla_con_otros(self):
        self.con_modelos()
        self.con_modelos(self.nueva / "Ollama", self.nueva / "Otros")
        with self.assertRaisesRegex(ValueError, "ya hay otros modelos"):
            lugares.pasar(self.nueva)
        self.enteros()
        self.assertTrue((self.nueva / "Ollama/blobs/sha256-aaa").is_file())

    def test_el_disco_ya_no_esta(self):
        self.con_modelos()
        lugares.pasar(self.nueva)
        self.nueva.rename(self.raiz / "desconectado")
        lugares.pasar(None)  # vuelve a empezar en el lugar de siempre
        self.assertTrue(self.ollama.is_dir() and not self.ollama.is_junction())
        self.assertTrue((self.raiz / "desconectado/Ollama/blobs/sha256-aaa").is_file())  # allá no se tocó nada

    def test_sin_lugar_no_empieza(self):
        self.con_modelos()
        with mock.patch.object(lugares.shutil, "disk_usage", return_value=SimpleNamespace(free=10)), self.assertRaisesRegex(ValueError, "no hay lugar: hacen falta 1,0 GB"):
            lugares.pasar(self.nueva)
        self.enteros()

    def test_mudar_los_datos_no_se_lleva_ni_pierde_los_modelos(self):
        self.con_modelos()
        lugares.pasar(self.nueva)
        datos, otra = self.otros.parent, self.raiz / "otro" / ".orion"
        (datos / "orion.db").write_text("mis charlas")
        mudanza.trasladar(datos, otra)
        self.assertEqual((otra / "orion.db").read_text(), "mis charlas")
        self.assertTrue((otra / "modelos").is_junction())
        self.enteros()


class AvisarleAOllama(ConCarpetas):
    """Ollama 0.40 no encuentra los modelos a través de un enlace: hay que darle la carpeta verdadera."""

    def setUp(self):
        super().setUp()
        self.local, self.puestas = self.raiz / "local", []
        for p in (mock.patch.dict("os.environ", {"LOCALAPPDATA": str(self.local), "USERPROFILE": str(self.raiz / "usuario")}),
                  mock.patch.object(ollama, "_de_prueba", lambda: False), mock.patch.object(ollama, "variable", lambda: self.puestas[-1] if self.puestas else ""),
                  mock.patch.object(ollama, "_poner_variable", self.puestas.append)):
            p.start()
            self.addCleanup(p.stop)

    def en_su_ventana(self, poner=None):
        (self.local / "Ollama").mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(self.local / "Ollama/db.sqlite")) as b:
            if poner is not None:
                b.execute("CREATE TABLE settings (id INTEGER, models TEXT)")
                b.execute("INSERT INTO settings VALUES (1, ?)", (str(poner),))
                b.commit()
            return b.execute("SELECT models FROM settings").fetchone()[0]

    def test_ida_otra_y_vuelta(self):
        self.con_modelos()
        self.en_su_ventana(self.ollama)
        for a in (self.nueva, self.raiz / "tercero"):
            lugares.pasar(a)
            real = str((a / "Ollama").resolve())
            self.assertEqual((self.puestas[-1], self.en_su_ventana()), (real, real))
            with mock.patch.dict("os.environ", {"OLLAMA_MODELS": real}):  # al volver a abrir ORION ya viene puesta
                self.assertEqual((ollama.carpeta(), lugares.ahora()), (self.ollama, a.resolve()))
                self.assertEqual(servidor_modelo.Servidor({"ollama_url": ""})._entorno(1)["OLLAMA_MODELS"], real)
        lugares.pasar(None)
        self.assertEqual((self.puestas[-1], self.en_su_ventana()), ("", str(self.ollama.resolve())))
        self.enteros()

    def test_lo_que_eligio_el_usuario_no_se_toca(self):
        self.con_modelos()
        self.en_su_ventana(r"E:\los míos")
        lugares.pasar(self.nueva)
        self.assertEqual(self.en_su_ventana(), r"E:\los míos")

    def test_uno_de_prueba_no_le_avisa(self):
        self.con_modelos()
        with mock.patch.object(ollama, "_de_prueba", lambda: True):
            lugares.pasar(self.nueva)
        self.assertEqual(self.puestas, [])

    def test_sin_su_ventana_o_con_otra_forma_sigue_igual(self):
        self.con_modelos()
        (self.local / "Ollama").mkdir(parents=True)
        (self.local / "Ollama/db.sqlite").write_bytes(b"otra cosa que no es una base de datos" * 9)
        with self.assertLogs(level="WARNING"):
            lugares.pasar(self.nueva)
        self.enteros()


class Elegir(ConCarpetas):
    def test_donde(self):
        fijo = mock.patch.object(lugares.ctypes.windll.kernel32, "GetDriveTypeW", return_value=3)
        with fijo:
            self.assertEqual(lugares.elegir("Q:\\"), Path("Q:/", lugares.NOMBRE))
            self.assertEqual(lugares.elegir('"Q:\\IA"'), Path("Q:/IA"))
            for de_siempre in (os.environ["SystemDrive"] + "\\", str(Path.home()), str(self.ollama), str(self.otros)):
                self.assertIsNone(lugares.elegir(de_siempre), de_siempre)
            for mala, motivo in ((r"C:\Windows\modelos", "administrador"), (r"C:\Program Files\X", "administrador"), ("modelos", "carpeta completa"),
                                 (r"\\otra-pc\modelos", "carpeta completa"), (str(self.ollama / "adentro"), "adentro")):
                with self.assertRaisesRegex(ValueError, motivo):
                    lugares.elegir(mala)
        with mock.patch.object(lugares.ctypes.windll.kernel32, "GetDriveTypeW", return_value=2), self.assertRaisesRegex(ValueError, "no es un disco fijo"):
            lugares.elegir("Q:\\")

    def test_en_una_con_otras_cosas_hace_la_suya(self):
        juegos = self.raiz / "Juegos"
        juegos.mkdir()
        self.assertEqual(lugares.elegir(juegos), juegos)
        (juegos / "partida.sav").write_text("x")
        self.assertEqual(lugares.elegir(juegos), juegos / lugares.NOMBRE)
        lugares.pasar(self.nueva)
        (self.nueva / "Ollama" / "x").touch()
        self.assertEqual(lugares.elegir(self.nueva), self.nueva)  # la que ya es suya, no


class ConOrion(ConCarpetas):
    """El mismo recorrido desde Ajustes y hablándole. Sin ningún motor de verdad."""

    def setUp(self):
        super().setUp()
        self.apagados = []
        for p in (mock.patch.multiple(MotorOllama, _guardados=lambda _, dato: {"qwen3.5:9b": 6 * G}, apagar=lambda _: self.apagados.append(1), soltar=lambda _, menos=None: None, cargados=lambda _: []),
                  mock.patch.object(equipo, "ficha", lambda: FICHA)):
            p.start()
            self.addCleanup(p.stop)
        self.lab = Laboratorio(guion=[])
        self.m = self.lab.modelos

    def hasta(self, condicion, segundos=8):
        limite = time.monotonic() + segundos
        while not condicion():
            self.assertLess(time.monotonic(), limite, "no llegó a pasar")
            time.sleep(0.02)

    def tarjetas(self):
        return [e for e in self.lab.eventos if e["tipo"] == "tarea"]

    def test_desde_ajustes(self):
        self.con_modelos()
        self.assertTrue(self.m.lista()["lugar"]["de_siempre"])
        self.m.mudar(self.nueva)
        self.hasta(lambda: not self.m.trabajando)
        self.enteros()
        self.assertEqual((self.tarjetas()[-1]["estado"], self.tarjetas()[-1]["titulo"]), ("listo", f"Pasar los modelos a {self.nueva}"))
        lugar = self.m.lista()["lugar"]
        self.assertEqual((lugar["carpeta"], lugar["de_siempre"]), (str(self.nueva.resolve()), False))
        self.assertTrue(self.apagados)
        self.assertRaisesRegex(ValueError, "ya están ahí", self.m.mudar, self.nueva)

    def test_jugar_lo_espera_y_cancelar_deja_todo_igual(self):
        self.con_modelos()
        self.lab.gaming.activo = True
        self.m.mudar(self.nueva)
        time.sleep(0.4)
        self.assertTrue(self.m.trabajando and not self.ollama.is_junction())
        with self.assertRaisesRegex(ValueError, "a otra carpeta"):
            self.m.instalar(Modelo("gemma4:12b", OLLAMA, bytes=7 * G))
        self.assertTrue(self.m.cancelar(self.m._mudanza["titulo"]))
        self.hasta(lambda: not self.m.trabajando)
        self.assertEqual(self.tarjetas()[-1]["estado"], "cancelado")
        self.enteros()
        self.assertFalse(self.ollama.is_junction())

    def test_uno_de_hugging_face_va_a_donde_le_dicen(self):
        crudo = b"GGUF" + b"a" * 1000
        m = Modelo("a/b:Q4", HF, "", len(crudo), archivos=(("b.gguf", "https://x/b", hashlib.sha256(crudo).hexdigest(), len(crudo)),))

        def bajar(a, destino, *_, **__):
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(crudo)
            return destino
        with mock.patch.object(componentes, "bajar", bajar), mock.patch.object(self.m, "_probar", lambda x, c: {
                "estado": "anda", "motivo": "", "velocidad": 30, "herramientas": True, "ve": False, "piensa": False, "espanol": True, "contexto": 32768, "ocupa": 0, "placa": 0}):
            self.m.instalar(m, carpeta=self.nueva)
            self.hasta(lambda: not self.m._cola and not self.m.trabajando)
        self.assertEqual(Path(llamacpp.anotados()["a/b:Q4"]["archivo"]), self.nueva / "a-b-Q4" / "b.gguf")
        with mock.patch.object(self.m, "_hay", lambda: {"a/b:Q4": 1}):
            self.m.quitar("a/b:Q4")
        self.assertFalse((self.nueva / "a-b-Q4").exists())  # y al quitarlo se va de ahí

    def test_uno_de_ollama_se_lleva_a_los_demas(self):
        self.con_modelos()
        bajados = []

        def bajar(p, nombre, megas):
            bajados.append((nombre, self.ollama.is_junction()))
        with mock.patch.object(componentes.Preparador, "bajar_modelo", bajar), mock.patch.object(self.m, "_probar", lambda x, c: {"estado": "no conversa", "motivo": "No conversa"}):
            self.m.instalar(Modelo("nomic", OLLAMA, bytes=G), carpeta=self.nueva)
            self.hasta(lambda: not self.m._cola and not self.m.trabajando)
        self.assertEqual(bajados, [("nomic", True)])  # primero se mudan, después se baja
        self.enteros()

    def test_hablandole(self):
        self.con_modelos()
        pedidos = []
        elegidos = {"gemma4": Modelo("gemma4:12b", OLLAMA, "https://ollama.com/library/gemma4", 7 * G), "uno": Modelo("a/uno:Q4", HF, "", 3 * G)}
        self.m.instalar = lambda m, para="", carpeta=None: pedidos.append((m.nombre, carpeta))
        with mock.patch.object(catalogos, "resolver", lambda nombre, ficha, trabajo=None: elegidos[nombre]):
            for nombre, carpeta, trozo, va in (("gemma4", "", f"Se guarda en {self.ollama.resolve()}", None), ("gemma4", str(self.nueva), "también paso ahí los que ya tengo, 10 MB", self.nueva),
                                               ("uno", str(self.nueva), f"Se guarda en {self.nueva}", self.nueva)):
                r = self.lab.usar("instalar_modelo", self.lab.nuevo(), nombre=nombre, **({"carpeta": carpeta} if carpeta else {}))
                self.assertTrue(r.ok, r.texto)
                self.assertIn(trozo, " ".join(self.lab.preguntas[-1]["vista"]))
                self.assertEqual(pedidos[-1][1], va)
            mal = self.lab.usar("instalar_modelo", self.lab.nuevo(), nombre="gemma4", carpeta=r"C:\Windows")
        self.assertFalse(mal.ok)
        self.assertEqual(len(pedidos), 3)

    def test_lo_que_cuenta_de_si(self):
        self.con_modelos()
        lugares.pasar(self.nueva)
        self.assertIn(f"los modelos en {self.nueva.resolve()}", yo._donde())
        with mock.patch.object(yo, "CARPETA", self.otros.parent), mock.patch.object(yo, "programa", lambda: self.raiz / "nada"):
            (self.otros.parent / "entrenador").mkdir()
            (self.otros.parent / "entrenador" / "x.bin").write_bytes(b"e" * 3_000_000)
            self.assertRegex(yo._peso(), r"enseñarles a tus IA propias, y .* los modelos\.")


class ElInstalador(ConCarpetas):
    def preparador(self):
        return componentes.Preparador({"ollama_url": "http://127.0.0.1:9", "modelos.principal": "qwen3.5:9b", "modelos.ligero": ""})

    def test_los_lleva_a_la_carpeta_elegida(self):
        self.con_modelos()
        estado = self.raiz / "estado.ini"
        self.assertEqual(componentes.desde_el_instalador({}, "", estado, modelos_en=str(self.nueva)), 0)
        self.assertIn("estado=listo", estado.read_text("utf-16"))
        self.enteros()
        self.assertEqual(lugares.ahora(), self.nueva.resolve())
        self.assertEqual(componentes.desde_el_instalador({}, "", estado, modelos_en=r"C:\Windows\x"), 1)
        self.assertIn("ser administrador", estado.read_text("utf-16"))

    def test_mira_el_lugar_de_cada_disco(self):
        pedidos, libre = [], lambda c: pedidos.append(c) or 5 * G
        with mock.patch.object(lugares, "libre", libre):
            componentes.Preparador._espacio((self.ollama, 1000), (CASA, 500))  # el mismo disco: se suma
            self.assertEqual(len(pedidos), 1)
            with self.assertRaisesRegex(componentes.ErrorComponente, "hacen falta 6 GB libres en"):
                componentes.Preparador._espacio((self.ollama, 3000), (CASA, 1000))
            componentes.Preparador._espacio((Path("Q:/x"), 3000), (CASA, 1000))  # en discos distintos, cada uno con lo suyo

    def test_al_desinstalar_se_borran_de_verdad(self):
        self.con_modelos()
        lugares.pasar(self.nueva)
        aparte = self.raiz / "elegida" / "a-b"
        aparte.mkdir(parents=True)
        (aparte / "b.gguf").write_bytes(b"x")
        suyo = self.raiz / "LM Studio" / "mio.gguf"
        suyo.parent.mkdir()
        suyo.write_bytes(b"x")
        llamacpp.anotar("a/b", {"archivo": str(aparte / "b.gguf"), "bajado": True})
        llamacpp.anotar("mio", {"archivo": str(suyo)})
        self.preparador().quitar_modelos(de_ollama=False)
        self.assertFalse(self.otros.exists() or self.otros.is_junction() or (self.nueva / "Otros").exists() or aparte.exists())
        self.assertTrue(suyo.is_file() and (self.ollama / "blobs/sha256-aaa").is_file())  # uno del usuario, y los de Ollama, quedan


if __name__ == "__main__":
    unittest.main()
