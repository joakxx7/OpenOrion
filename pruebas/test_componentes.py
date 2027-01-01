"""Descargas que se cortan, archivos dañados, modelos que faltan y versiones nuevas, con sitios de mentira en esta PC."""

import configparser
import hashlib
import io
import json
import random
import re
import shutil
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import comun  # primero: aparta los datos de prueba
from sitio import Sitio, en_json, en_lineas

import actualizar
import componentes
import mudanza
from ajustes import VERSION
from componentes import Archivo, Cancelada, ErrorComponente, Preparador, bajar, recomendado, recomendar
from memoria import Memoria

DATOS = random.Random(1).randbytes(3_000_000)


def de_a_partes(datos=DATOS, cortes=(), retoma=True):
    """Un sitio de descargas. cortes: cuánto manda cada vez antes de cortarse."""
    cortes = list(cortes)

    def atender(ruta, cuerpo, cabeceras):
        desde = int(re.search(r"\d+", cabeceras["Range"])[0]) if retoma and cabeceras["Range"] else 0
        resto = datos[desde:]
        return 206 if desde else 200, {"Content-Length": len(resto)}, resto[:cortes.pop(0)] if cortes else resto
    return Sitio(atender)


def setUpModule():
    componentes._PAUSA = 0


class Descargas(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.destino = Path(carpeta.name) / "sub" / "x.bin"
        self.parte = self.destino.with_name("x.bin.parte")

    def archivo(self, sitio, datos=DATOS):
        return Archivo("x.bin", sitio.url + "/x.bin", hashlib.sha256(datos).hexdigest(), 0)

    def test_sigue_desde_donde_quedo(self):
        with de_a_partes(cortes=[1_000_000, 500_000]) as s:
            bajar(self.archivo(s), self.destino)
            self.assertEqual([c.get("Range") for _, _, c in s.pedidos], [None, "bytes=1000000-", "bytes=1500000-"])
            self.assertEqual(self.destino.read_bytes(), DATOS)
            self.assertFalse(self.parte.exists())
            bajar(self.archivo(s), self.destino)  # ya está: no vuelve a bajarlo
            self.assertEqual(len(s.pedidos), 3)

    def test_sitio_que_no_sabe_retomar(self):
        with de_a_partes(cortes=[1_000_000], retoma=False) as s:
            bajar(self.archivo(s), self.destino)
            self.assertEqual(self.destino.read_bytes(), DATOS)

    def test_archivo_danado_no_queda(self):
        with de_a_partes(DATOS[:-1] + b"?") as s:
            with self.assertRaisesRegex(ErrorComponente, "llegó dañado"):
                bajar(self.archivo(s), self.destino)
            self.assertLessEqual(len(s.pedidos), 2)  # no gasta conexión de más
        self.assertFalse(self.destino.exists() or self.parte.exists())

    def test_cancelar_y_seguir_otro_dia(self):
        cancelado = threading.Event()
        with de_a_partes() as s:
            with self.assertRaises(Cancelada):
                bajar(self.archivo(s), self.destino, lambda b, t: b > 1_000_000 and cancelado.set(), cancelado)
            self.assertFalse(self.destino.exists())
            bajar(self.archivo(s), self.destino)
            self.assertIn("Range", s.pedidos[-1][2])
        self.assertEqual(self.destino.read_bytes(), DATOS)

    def test_se_explica(self):
        a = Archivo("x.bin", "http://127.0.0.1:9/x.bin", "0", 0)  # ahí no atiende nadie
        with self.assertRaisesRegex(ErrorComponente, "no hay conexión.*queda guardado"):
            bajar(a, self.destino, intentos=2)
        with mock.patch("componentes._traer", side_effect=OSError(28, "No space left")):
            with self.assertRaisesRegex(ErrorComponente, "no queda lugar"):
                bajar(a, self.destino)

    def test_firma(self):
        self.assertIn("Microsoft", componentes.firmante(r"C:\Windows\explorer.exe"))
        self.destino.parent.mkdir()
        self.destino.write_bytes(DATOS)
        self.assertEqual(componentes.firmante(self.destino), "")


class Recomendaciones(unittest.TestCase):
    def test_segun_la_pc(self):
        for vram, ram, hilos, perfil, principal, preciso in [
            (12, 32, 16, "equilibrada", "qwen3.5:9b", False), (12, 32, 16, "ligera", "qwen3.5:4b", False),
            (12, 32, 16, "avanzada", "qwen3.5:9b", True), (24, 64, 32, "avanzada", "qwen3.5:27b", True),
            (6, 16, 8, "equilibrada", "qwen3.5:4b", False), (0, 16, 8, "equilibrada", "qwen3.5:2b", False),
            (0, 4, 4, "equilibrada", "qwen3.5:0.8b", False), (0, 8, 4, "ligera", "qwen3.5:2b", False),
        ]:
            with self.subTest(vram=vram, ram=ram, perfil=perfil):
                r = recomendar({"vram": vram, "ram": ram, "hilos": hilos}, perfil)
                self.assertEqual(r["modelos.principal"], principal)
                self.assertEqual(bool(r["modelos.oido_preciso"]), preciso)
                self.assertIn(r["modelos.ligero"], componentes._MEGAS)

    def test_el_que_mejor_le_va(self):
        for vram, ram, hilos, perfil in [(12, 32, 16, "avanzada"), (12, 16, 8, "equilibrada"), (6, 16, 8, "equilibrada"),
                                         (0, 16, 8, "equilibrada"), (0, 8, 4, "ligera"), (2, 4, None, "ligera")]:
            with self.subTest(vram=vram, ram=ram):
                self.assertEqual(recomendado({"vram": vram, "ram": ram, "hilos": hilos}), perfil)


class AjustesDePrueba(dict):
    cambiar = dict.__setitem__


class SinSalirSolo(unittest.TestCase):
    def test_apaga_lo_que_hace_por_internet_sin_que_se_lo_pidan(self):
        from ajustes import SIN_SALIR_SOLO, Ajustes
        with tempfile.TemporaryDirectory() as casa:
            a = Ajustes(Path(casa))
            self.assertEqual([a[c] for c in SIN_SALIR_SOLO], [True, True, "proponer"])
            for clave, valor in SIN_SALIR_SOLO.items():
                a.cambiar(clave, valor)
            otra = Ajustes(Path(casa))
            self.assertEqual({c: otra[c] for c in SIN_SALIR_SOLO}, SIN_SALIR_SOLO)


class Preparar(unittest.TestCase):
    """Todo el recorrido con un Ollama de mentira. El de verdad se prueba con el instalador."""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.casa = Path(carpeta.name)
        self.hay, self.cortes, self.falla = {"qwen3.5:2b"}, 1, None
        paquete = io.BytesIO()
        with zipfile.ZipFile(paquete, "w") as z:
            for nombre in ("Release/whisper-server.exe", "Release/whisper.dll", "Release/ggml-cpu.dll", "Release/otro.exe",
                           "../../fuera/ggml-malo.dll"):
                z.writestr(nombre, nombre)
        self.zip = paquete.getvalue()
        self.tar = {"/fino": self.empaquetar("parakeet/", *componentes.ARCHIVOS_PARAKEET, "test_wavs/es.wav"),
                    "/motor": self.empaquetar("sherpa/lib/", *componentes.neuronal.DLL, "otra.dll", "../../fuera/onnxruntime.dll"),
                    "/voz_propia": self.empaquetar("supertonic/", *componentes.ARCHIVOS, "LICENSE", "README.md")}
        self.sitio = Sitio(self.atender)
        self.sitio.__enter__()
        self.addCleanup(self.sitio.__exit__)
        voz = Archivo("ggml-small-q5_1.bin", self.sitio.url + "/voz", hashlib.sha256(DATOS).hexdigest(), 0)
        whisper = Archivo("whisper-bin-x64.zip", self.sitio.url + "/zip", hashlib.sha256(self.zip).hexdigest(), 0)
        for que, valor in {"componentes.CARPETA": self.casa, "componentes.OIDO": self.casa / "oido",
                           "componentes.WHISPER": whisper, "componentes.VOCES": {voz.nombre: voz},
                           **{f"componentes.{que}": Archivo(getattr(componentes, que).nombre, self.sitio.url + ruta, hashlib.sha256(self.tar[ruta]).hexdigest(), 0)
                              for que, ruta in (("MOTOR_VOZ", "/motor"), ("VOZ", "/voz_propia"), ("OIDO_FINO", "/fino"))},
                           "componentes._MEGAS": {**componentes._MEGAS, "qwen3.5:9b": 3, "qwen3.5:2b": 3}}.items():
            p = mock.patch(que, valor)
            p.start()
            self.addCleanup(p.stop)
        self.ajustes = AjustesDePrueba({
            "ollama_url": self.sitio.url, "modelos.principal": "qwen3.5:9b", "modelos.ligero": "qwen3.5:2b",
            "modelos.oido": voz.nombre, "modelos.oido_preciso": "", "limites.hilos": 4, "gaming.hilos": 2, "contexto": 4096, "voz": "7"})
        boca = mock.patch("componentes.Boca")
        self.boca = boca.start().return_value
        self.boca.decir.return_value = (b"algo", 44100)
        motor = mock.patch("componentes.neuronal.motor")  # la de prueba no es una biblioteca de verdad
        motor.start()
        self.addCleanup(motor.stop)
        self.addCleanup(boca.stop)

    @staticmethod
    def empaquetar(carpeta, *nombres):
        salida = io.BytesIO()
        with tarfile.open(fileobj=salida, mode="w:bz2") as t:
            for nombre in nombres:
                x = tarfile.TarInfo(carpeta + nombre)
                x.size = len(nombre)
                t.addfile(x, io.BytesIO(nombre.encode()))
        return salida.getvalue()

    def atender(self, ruta, cuerpo, cabeceras):
        if ruta == "/api/version":
            return en_json({"version": "0.40.25"})
        if ruta == "/api/tags":
            return en_json({"models": [{"name": m, "size": 1} for m in self.hay]})
        if ruta == "/api/pull":
            if self.falla:
                return en_lineas({"status": "pulling manifest"}, {"error": self.falla})
            linea = {"status": "pulling abc", "digest": "abc", "total": 3 * 2**20, "completed": 2**20}
            if self.cortes:
                self.cortes -= 1
                codigo, c, datos = en_lineas(linea)
                return codigo, {**c, "Content-Length": len(datos) + 500}, datos
            self.hay.add(cuerpo["model"])
            return en_lineas({**linea, "completed": 3 * 2**20}, {"status": "verifying sha256 digest"}, {"status": "success"})
        if ruta == "/api/chat":
            return en_json({"message": {"content": "listo"}})
        if ruta == "/api/delete":
            estaba = cuerpo["model"] in self.hay
            self.hay.discard(cuerpo["model"])
            return 200 if estaba else 404, {}, b""
        datos = DATOS if ruta == "/voz" else self.tar.get(ruta) or self.zip
        return 200, {}, datos

    def preparar(self, **datos):
        avisos = []
        with mock.patch("componentes.Oido") as oido:
            Preparador(self.ajustes, avisos.append).preparar(**datos)
            oido.return_value.preparar.assert_called_once()
        return avisos

    def test_baja_solo_lo_que_falta(self):
        avisos = self.preparar()
        self.assertEqual([c["model"] for r, c, _ in self.sitio.pedidos if r == "/api/pull"], ["qwen3.5:9b"] * 2)
        self.assertEqual(self.hay, {"qwen3.5:2b", "qwen3.5:9b"})
        self.assertEqual({p.name for p in (self.casa / "oido" / "voz").iterdir()}, {*componentes.ARCHIVOS, "LICENSE"})
        self.assertEqual(list((self.casa / "descargas").iterdir()), [])  # los paquetes no quedan ocupando lugar
        self.assertEqual({p.name for p in (self.casa / "oido").iterdir()},
                         {"voz", *componentes.neuronal.DLL, "whisper-server.exe", "whisper.dll", "ggml-cpu.dll", "ggml-malo.dll", "ggml-small-q5_1.bin", "whisper-bin-x64.zip"}
                         | {p.name for p in (componentes.AQUI / "bibliotecas").glob("*.dll")})
        self.assertFalse((self.casa.parent / "fuera").exists())
        totales = [a["total"] for a in avisos]
        self.assertEqual(totales, sorted(totales))  # la barra nunca va para atrás
        self.assertEqual((avisos[-1]["paso"], avisos[-1]["total"]), ("Todo listo", 1))
        probados = [c["model"] for r, c, _ in self.sitio.pedidos if r == "/api/chat"]
        self.assertEqual(probados, ["qwen3.5:9b", "qwen3.5:2b"])

    def test_el_oido_se_repara_sin_internet(self):
        self.preparar()
        self.assertEqual(len([r for r, *_ in self.sitio.pedidos if r == "/zip"]), 1)
        (self.casa / "oido" / "whisper.dll").unlink()
        self.preparar()
        self.assertTrue((self.casa / "oido" / "whisper.dll").is_file())
        self.assertEqual(len([r for r, *_ in self.sitio.pedidos if r == "/zip"]), 1)  # salió del paquete guardado

    def test_el_oido_de_orion(self):
        self.ajustes["modelos.oido"] = "parakeet"
        self.assertNotIn("whisper", [p["id"] for p in Preparador(self.ajustes).revisar()])  # con ese no hace falta
        self.preparar()
        self.assertEqual({p.name for p in (self.casa / "oido" / "parakeet").iterdir()}, set(componentes.ARCHIVOS_PARAKEET))
        self.assertFalse([p for p in Preparador(self.ajustes).revisar() if p["estado"] != "listo"])
        (self.casa / "oido" / "parakeet" / componentes.neuronal.FALLA).touch()  # se cerró dos veces al cargarlo: está dañado
        self.assertEqual([p["id"] for p in Preparador(self.ajustes).revisar() if p["estado"] != "listo"], ["parakeet"])
        self.preparar()
        self.assertFalse([p for p in Preparador(self.ajustes).revisar() if p["estado"] != "listo"])

    def test_la_voz_se_baja_de_nuevo_solo_si_no_anda(self):
        def veces():
            return len([r for r, *_ in self.sitio.pedidos if r == "/voz_propia"])
        self.preparar()
        self.preparar(reparar=True)
        self.assertEqual(veces(), 1)
        self.boca.decir.side_effect = [RuntimeError("está dañada"), (b"algo", 44100)]
        self.preparar(reparar=True)
        self.assertEqual(veces(), 2)
        self.boca.decir.side_effect = RuntimeError("está dañada")
        with self.assertRaisesRegex(ErrorComponente, "la voz de ORION no funciona: está dañada"):
            self.preparar()

    def test_error_de_ollama_y_sin_espacio(self):
        self.falla = "pull model manifest: file does not exist"
        with self.assertRaisesRegex(ErrorComponente, "no tiene ningún modelo que se llame qwen3.5:9b"):
            self.preparar()
        self.falla, avisos = "max retries exceeded: dial tcp: lookup registry.ollama.ai: no such host", []
        with mock.patch("componentes._PAUSA", 0), self.assertRaisesRegex(ErrorComponente, "no hay conexión con el sitio de Ollama.*queda guardado"):
            Preparador(self.ajustes, avisos.append).preparar()
        self.assertEqual([a["detalle"] for a in avisos if "Vuelvo" in a["detalle"]],
                         [f"No hay conexión con el sitio de Ollama. Vuelvo a probar en {n} s" for n in (2, 4, 8, 16, 30)])
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=2**30)):
            with self.assertRaisesRegex(ErrorComponente, "hacen falta .* GB libres"):
                self.preparar()

    def test_lo_que_lee_el_instalador(self):
        estado, codigo = self.casa / "estado.ini", None
        with mock.patch("componentes.Oido"), \
                mock.patch("componentes.equipo.ficha", return_value={"vram": 12, "ram": 32, "hilos": 8}):
            codigo = componentes.desde_el_instalador(self.ajustes, "equilibrada", estado)
        self.assertEqual(codigo, 0)
        self.assertEqual((self.ajustes["modelos.principal"], self.ajustes["perfil"]), ("qwen3.5:9b", "equilibrada"))
        self.assertRegex(estado.read_text(encoding="utf-16"), r"^\[orion\]\s+estado=listo\s+paso=Todo listo\s+detalle=\s+avance=1000")
        self.hay.discard("qwen3.5:9b")
        estado.with_suffix(".cancelar").touch()
        self.assertEqual(componentes.desde_el_instalador(self.ajustes, "", estado), 2)
        self.assertIn("estado=cancelado", estado.read_text(encoding="utf-16"))

    def test_si_cierran_el_asistente_no_sigue_bajando(self):
        self.assertEqual(componentes.desde_el_instalador(self.ajustes, "", self.casa / "ya no está" / "estado.ini"), 2)

    def mirar(self, libre=500, vram=12, marca="", **ajustes):
        """Lo que va a leer el instalador."""
        ficha = {"windows": "Windows 10 Pro (19045)", "cpu": "AMD Ryzen 7 5700X 8-Core Processor", "gpu": "NVIDIA GeForce RTX 3060",
                 "vram": vram, "ram": 32, "hilos": 16}
        archivo = self.casa / "pc.ini"
        with mock.patch("componentes.equipo.ficha", return_value=ficha), mock.patch("componentes.equipo.sin_controlador", return_value=marca), \
                mock.patch("shutil.disk_usage", return_value=mock.Mock(free=libre * 2**30)):
            componentes.mirar_la_pc({**self.ajustes, "perfil": "", **ajustes}, archivo)
        leido = configparser.ConfigParser(interpolation=None)
        leido.read(archivo, encoding="utf-16")
        return leido

    def test_mira_la_pc_antes_de_instalar(self):
        r = self.mirar()
        self.assertEqual([r["pc"][x] for x in ("problema", "recomendado", "nota", "linea1")],
                         ["", "avanzada", "", "Windows 10 Pro (19045) · AMD Ryzen 7 5700X"])
        self.assertIn("12 GB de video", r["pc"]["linea2"])
        self.assertIn("0.40.25, ya instalado", r["pc"]["linea4"])
        self.assertNotIn("actual", r)  # todavía no eligió ningún perfil
        self.assertRegex(r["ligera"]["descarga"], r"^Descarga \d,\d GB\.$")
        self.assertGreater(int(r["avanzada"]["megas"]), int(r["equilibrada"]["megas"]))
        self.assertIn("procesador", self.mirar(vram=0)["pc"]["linea2"])
        self.assertIn("nvidia.com/drivers", self.mirar(vram=0, marca="NVIDIA")["pc"]["nota"])
        self.assertEqual(self.sitio.pedidos and {r for r, *_ in self.sitio.pedidos}, {"/api/version", "/api/tags"})  # solo mira

    def test_dice_cuanto_ocupa_cada_cosa(self):
        """Los modelos pueden ir a otro disco: el asistente mira si alcanza el lugar en cada uno."""
        r = self.mirar()
        self.assertEqual((r["ligera"]["modelos"], r["equilibrada"]["modelos"]), ("3100", "3"))
        self.assertEqual(int(r["ligera"]["megas"]), int(r["ligera"]["modelos"]) + int(r["ligera"]["resto"]))
        self.assertEqual((r["pc"]["margen"], Path(r["pc"]["modelos"]).name), ("2048", "ollama"))

    def test_al_actualizar_se_puede_dejar_como_esta(self):
        self.preparar()
        r = self.mirar(libre=0, perfil="ligera")
        self.assertEqual((r["actual"]["megas"], r["actual"]["descarga"]), ("0", "No hay que descargar nada."))

    def test_con_ollama_cerrado_mira_los_guardados(self):
        for m in ("qwen3.5/9b", "qwen3.5/2b", "otro/latest"):
            archivo = self.casa / "manifests/registry.ollama.ai/library" / m
            archivo.parent.mkdir(parents=True, exist_ok=True)
            archivo.touch()
        with mock.patch.dict("os.environ", {"OLLAMA_MODELS": str(self.casa)}):
            cerrado = Preparador({**self.ajustes, "ollama_url": "http://127.0.0.1:9"})
            self.assertEqual(cerrado._modelos(), {"qwen3.5:9b", "qwen3.5:2b", "otro:latest"})

    def test_quitar_los_modelos_y_no_los_de_otros(self):
        self.hay.add("otro:latest")
        Preparador(self.ajustes).quitar_modelos()  # uno de los dos ni siquiera estaba
        self.assertEqual(self.hay, {"otro:latest"})


class Mudanza(unittest.TestCase):
    """De ~/.jarvis a ~/.orion, la primera vez que se abre con el nombre nuevo."""

    def setUp(self):
        self.lugar = Path(tempfile.mkdtemp(prefix="orion-prueba-"))
        self.addCleanup(shutil.rmtree, self.lugar, True)
        self.vieja, self.nueva = self.lugar / ".jarvis", self.lugar / ".orion"
        self.vieja.mkdir()
        m = Memoria(self.vieja / "jarvis.db")
        m.recordar("El proyecto se llama Faro", "proyecto")
        m.anotar_mensaje("usuario", "Hola")
        m.anotar_mensaje("jarvis", "Hola, ¿qué hacemos?")
        m.crear("CREATE TABLE acciones_de_prueba (id INTEGER PRIMARY KEY, deshacer TEXT)")
        m.ejecutar("INSERT INTO acciones_de_prueba(deshacer) VALUES (?)", json.dumps({"copia": str(self.vieja / "respaldos" / "a.txt")}))
        m.respaldar()
        m.cerrar()
        for ruta, texto in {"respaldos/a.txt": "antes", "instaladores/JARVIS-Setup-2.0.0.exe": "", "claves.env": "X=1",
                            "config.json": '{"perfil": "avanzada", "contexto": 49152, "nombre": "Joa"}'}.items():
            (self.vieja / ruta).parent.mkdir(exist_ok=True)
            (self.vieja / ruta).write_text(texto, encoding="utf-8")

    def comprobar(self):
        self.assertFalse(self.vieja.exists())
        self.assertEqual(mudanza.carpeta(self.vieja, self.nueva), self.nueva)
        m = Memoria(self.nueva / "orion.db")
        try:
            self.assertEqual([r["texto"] for r in m.recuerdos("faro")], ["El proyecto se llama Faro"])
            self.assertEqual([x["rol"] for x in m.una_charla(1)], ["usuario", "orion"])
            copia = json.loads(m.filas("SELECT deshacer FROM acciones_de_prueba")[0]["deshacer"])["copia"]
        finally:
            m.cerrar()
        self.assertEqual(Path(copia).read_text(encoding="utf-8"), "antes")
        self.assertTrue((self.nueva / "orion-respaldo.db").exists())
        self.assertEqual((self.nueva / "claves.env").read_text(encoding="utf-8"), "X=1")
        self.assertEqual(json.loads((self.nueva / "config.json").read_text(encoding="utf-8")), {"perfil": "avanzada", "nombre": "Joa"})

    def test_pasa_todo(self):
        self.assertEqual(mudanza.carpeta(self.vieja, self.nueva), self.vieja)  # hasta que se mude, los datos son esos
        self.assertEqual(mudanza.mudar(self.vieja, self.nueva), "")
        self.comprobar()
        self.assertEqual(mudanza.mudar(self.vieja, self.nueva), "")  # y otra vez no hace nada
        self.comprobar()

    def test_el_instalador_ya_dejo_algo(self):
        (self.nueva / "instaladores").mkdir(parents=True)
        (self.nueva / "instaladores/ORION-Setup-3.0.0.exe").write_text("nuevo")
        self.assertEqual(mudanza.carpeta(self.vieja, self.nueva), self.vieja)
        mudanza.mudar(self.vieja, self.nueva)
        self.comprobar()
        self.assertEqual(len(list((self.nueva / "instaladores").iterdir())), 2)

    def test_jarvis_abierto(self):
        with open(self.vieja / "jarvis.db", "rb"):  # así Windows no deja renombrarla
            self.assertIn("sigue abierto", mudanza.mudar(self.vieja, self.nueva, 0.3))
            self.assertEqual({p.name for p in self.vieja.glob("*.db")}, {"jarvis.db", "jarvis-respaldo.db"})  # quedó como estaba
        self.assertEqual(mudanza.mudar(self.vieja, self.nueva), "")
        self.comprobar()

    def test_carpeta_ocupada(self):
        with open(self.vieja / "claves.env", "rb"), self.assertLogs(level="WARNING"):
            self.assertEqual(mudanza.mudar(self.vieja, self.nueva, 0.3), "")
            self.assertEqual(mudanza.carpeta(self.vieja, self.nueva), self.vieja)  # sigue ahí, con el nombre nuevo de la base
            self.assertTrue((self.vieja / "orion.db").exists())
        mudanza.mudar(self.vieja, self.nueva)
        self.comprobar()

    def test_nada_que_mudar(self):
        shutil.rmtree(self.vieja)
        self.assertEqual((mudanza.mudar(self.vieja, self.nueva), mudanza.carpeta(self.vieja, self.nueva)), ("", self.nueva))
        self.assertFalse(self.nueva.exists())


class Versiones(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.casa = Path(carpeta.name)
        self.abiertos = []
        for que, valor in {"actualizar.GUARDADOS": self.casa, "actualizar._BAJADO": self.casa / "descargas" / "ORION-Setup.exe",
                           "actualizar.subprocess.Popen": self.abiertos.append}.items():
            p = mock.patch(que, valor)
            p.start()
            self.addCleanup(p.stop)

    def test_buscar(self):
        anuncio = {"version": "99.1", "url": "https://ejemplo.com/x.exe", "sha256": "A" * 64, "notas": "- Más rápido"}
        with Sitio(lambda *_: en_json(anuncio)) as s:
            r = actualizar.buscar(s.url)
            self.assertEqual((r["hay"], r["version"], r["sha256"], r["notas"]), (True, "99.1", "a" * 64, "- Más rápido"))
            anuncio["version"] = VERSION
            self.assertFalse(actualizar.buscar(s.url)["hay"])
            for clave, malo in (("version", "la nueva"), ("sha256", "123"), ("url", "http://ejemplo.com/x.exe")):
                with self.subTest(clave), mock.patch.dict(anuncio, {clave: malo}), self.assertRaises(ValueError):
                    actualizar.buscar(s.url)
        with self.assertRaisesRegex(ValueError, "https"):
            actualizar.buscar("http://ejemplo.com/version.json")
        with self.assertRaisesRegex(ValueError, "no hay una dirección"):
            actualizar.buscar("")

    def test_avisa_una_sola_vez(self):
        guardado, avisos, ajustes = {}, [], {"actualizaciones_url": "", "avisos.versiones": True}
        memoria = mock.Mock(meta=lambda c, v=None: guardado.get(c) if v is None else guardado.setdefault(c, v))
        self.assertIn("joakxx7/OpenOrion", actualizar.direccion(ajustes))
        anuncio = {"version": "99.1", "url": "https://ejemplo.com/x.exe", "sha256": "A" * 64, "notas": "- Más rápido"}
        with Sitio(lambda *_: en_json(anuncio)) as s:
            ajustes["actualizaciones_url"] = s.url
            vigia = actualizar.Vigia(memoria, ajustes, mock.Mock(activo=False), avisos.append)
            vigia.mirar()
            vigia.mirar()
        self.assertEqual(avisos, [{"tipo": "version_nueva", "version": "99.1", "notas": "- Más rápido"}])
        vigia.mirar()  # el sitio ya no contesta: no molesta
        with mock.patch.object(vigia, "mirar") as mirar:
            vigia._desde = 0
            ajustes["avisos.versiones"] = False
            vigia.revisar()
            self.assertEqual((mirar.called, guardado.get("version_dia")), (False, None))
        self.assertEqual(self.abiertos, [])  # nunca instala por su cuenta

    def test_solo_abre_el_instalador_anunciado(self):
        with de_a_partes(cortes=[1_000_000]) as s:
            datos = {"url": s.url, "sha256": hashlib.sha256(DATOS).hexdigest()}
            actualizar.instalar(datos, lambda b, t: None, threading.Event())
            self.assertEqual(self.abiertos.pop()[1:], ["/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/FORCECLOSEAPPLICATIONS", "/ABRIR=1"])
            actualizar._BAJADO.unlink()
            with self.assertRaisesRegex(ErrorComponente, "llegó dañado"):
                actualizar.instalar({**datos, "sha256": "0" * 64}, lambda b, t: None, threading.Event())
        self.assertEqual(self.abiertos, [])

    def test_volver_a_una_anterior(self):
        for nombre in ("ORION-Setup-1.9.0.exe", "ORION-Setup-1.10.0.exe", "ORION-Setup-1.2.exe", f"ORION-Setup-{VERSION}.exe", "otra cosa.exe"):
            (self.casa / nombre).touch()
        self.assertEqual([v["version"] for v in actualizar.anteriores()], ["1.10.0", "1.9.0", "1.2"])
        actualizar.volver("1.9.0")
        self.assertEqual(Path(self.abiertos.pop()[0]).name, "ORION-Setup-1.9.0.exe")
        for mala in ("1.5.0", "..\\..\\x", VERSION + "1"):
            with self.subTest(mala), self.assertRaisesRegex(ValueError, "no está guardada"):
                actualizar.volver(mala)
        actualizar._BAJADO.parent.mkdir()
        actualizar._BAJADO.touch()
        actualizar.ordenar()
        self.assertEqual({p.name for p in self.casa.glob("*.exe")}, {f"ORION-Setup-{VERSION}.exe", "ORION-Setup-1.10.0.exe", "ORION-Setup-1.9.0.exe", "otra cosa.exe"})
        self.assertFalse(actualizar._BAJADO.exists())


if __name__ == "__main__":
    unittest.main()
