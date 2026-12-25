"""Crear imágenes y videos con un motor de mentira, que habla igual que el de verdad. No usa la placa ni baja nada de internet."""

import hashlib
import io
import json
import re
import struct
import sys
import tempfile
import threading
import time
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

import comun  # primero: aparta los datos de prueba
from comun import Laboratorio
from sitio import Sitio

import componentes
import creador
import herramientas
from cerebro.trabajos import Cancelado
from componentes import Archivo, Cancelada, ErrorComponente
from creador import Creador, ErrorCreador, FaltaInstalar, no_corresponde
from herramientas import base, graficos
from windows import equipo, imagenes

# Las barras y los mensajes salen del código de stable-diffusion.cpp (console_output.cpp, log.cpp y main.cpp).
MOTOR = r'''
import json, os, struct, sys, time, zlib
from pathlib import Path

args = sys.argv[1:]
modo = json.loads(Path(__file__).with_name("modo.json").read_text("utf-8"))
dar = lambda que, si_no=None: args[args.index(que) + 1] if que in args else si_no
Path(__file__).with_name("visto.json").write_text(json.dumps({"args": args, "pedido": Path(dar("--prompt-file")).read_text("utf-8"), "entorno": sorted(os.environ), "carpeta": os.getcwd()}), "utf-8")

def decir(texto):
    sys.stdout.buffer.write(texto.encode()); sys.stdout.buffer.flush()

def error(texto):
    sys.stderr.buffer.write(f"[E] {texto} --- main.cpp:480\n".encode()); sys.stderr.buffer.flush()

def barra(n, total, signo="=", ritmo="1.23s/it"):
    lleno = 50 * n // total
    punta = "" if lleno == 50 else ">" if signo == "=" else signo
    decir(f"\r  |{signo * lleno}{punta}{' ' * (50 - lleno - len(punta))}| {n}/{total} - {ritmo:>10}\033[K" + "\n" * (n == total))

decir("[I] Version: stable-diffusion.cpp master-1307 --- main.cpp:300\n")
for n in (200, 398):
    barra(n, 398, "#", "1.51GB/s")
if modo.get("falla") == "memoria":
    decir("[W] VAE ran out of memory; retrying with 32x32 tiling --- vae.hpp:200\n")
    barra(1, 4)
    error("flux graph allocation failed")
    error("generate failed: device_memory_error: out of memory")
    sys.exit(1)
if modo.get("falla"):
    decir("[W] VAE ran out of memory; retrying with 32x32 tiling --- vae.hpp:200\n")
    error(modo["falla"])
    sys.exit(1)
pasos, cuantas = int(dar("--steps")), int(dar("-b", 1))
for _ in range(cuantas):
    for n in range(1, pasos + 1):
        barra(n, pasos)
        time.sleep(modo.get("tarda", 0.02))
for n in range(1, 10):
    barra(n, 9)
ancho, alto, salida = int(dar("-W")), int(dar("-H")), dar("-o")
if salida.endswith(".webm"):
    Path(salida).write_bytes(b"\x1a\x45\xdf\xa3 video de mentira")
    decir(f"[I] save result video to '{salida}' --- main.cpp:520\n")
elif not modo.get("nada"):
    trozo = lambda tipo, datos: struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    for k in range(cuantas):
        filas = b"".join(b"\0" + bytes((x // 8 + y // 8 + 40 * k) % 256 for x in range(ancho) for _ in range(3)) for y in range(alto))
        Path(salida % k).write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(filas, 1)) + trozo(b"IEND", b""))
        decir(f"[I] save result image {k} to '{salida % k}' (success) --- main.cpp:481\n")
    decir(f"[I] {cuantas}/{cuantas} images saved --- main.cpp:490\n")
'''


def png(ruta, ancho, alto):
    trozo = lambda tipo, datos: struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    filas = b"".join(b"\0" + bytes(v for x in range(ancho) for v in (x % 256, y % 256, 90)) for y in range(alto))
    ruta.write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(filas)) + trozo(b"IEND", b""))
    return ruta


def _paquete(**archivos):
    crudo = io.BytesIO()
    with zipfile.ZipFile(crudo, "w") as z:
        for nombre, datos in archivos.items():
            z.writestr(nombre.replace("__", "/").replace("_dll", ".dll").replace("_exe", ".exe"), datos)
    return crudo.getvalue()


# Lo mismo que se baja de verdad, en chiquito.
CONTENIDO = {"motor-1.zip": _paquete(**{"sd-cli.exe": b"programa", "sd-server.exe": b"no hace falta", "ggml-cuda.dll": b"cuda", "../../afuera.dll": b"se queda adentro", "LICENSE.txt": b"MIT"}),
             "motor-2.zip": _paquete(**{"bin/cudart64_12.dll": b"placa"}), "flux.gguf": b"f" * 50_000, "qwen.gguf": b"q" * 20_000, "vae.safetensors": b"v" * 3000,
             "wan.gguf": b"w" * 40_000, "umt5.gguf": b"u" * 9000, "wan_vae.safetensors": b"z" * 2000}
DE = {"motor": ("motor-1.zip", "motor-2.zip"), "imagen": ("flux.gguf", "qwen.gguf", "vae.safetensors"), "video": ("wan.gguf", "umt5.gguf", "wan_vae.safetensors")}


def piezas(url="http://127.0.0.1:9"):
    return {id: creador.Pieza(x.titulo, x.detalle, x.licencia, x.pagina, tuple(Archivo(n, f"{url}/{n}", hashlib.sha256(CONTENIDO[n]).hexdigest(), len(CONTENIDO[n])) for n in DE[id]))
            for id, x in creador.PIEZAS.items()}


class ConMotor(unittest.TestCase):
    """Con todo instalado y un motor de mentira."""

    def setUp(self):
        self.casa = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(creador, "PIEZAS", piezas()))
        self.enterContext(mock.patch.object(creador, "_RESPIRO", 0))
        self.guion = self.casa / "motor.py"
        self.guion.write_text(MOTOR, "utf-8")
        self.modo()
        self.enterContext(mock.patch.object(Creador, "_programa", lambda _: [sys.executable, "-I", str(self.guion)]))
        self.juega, self.solto = False, []
        self.c = Creador(self.casa / "creador", {}, soltar=lambda: self.solto.append(1), juego=lambda: self.juega, placa=lambda: {"vram_total": 12})
        self.instalado(self.c)
        self.destino = self.casa / "Imágenes" / "ORION"

    def instalado(self, c):
        for id in ("imagen", "video"):
            for n in DE[id]:
                c.modelos.mkdir(parents=True, exist_ok=True)
                (c.modelos / n).write_bytes(CONTENIDO[n])
        c.motor.mkdir(parents=True, exist_ok=True)
        (c.motor / creador.PROGRAMA).write_bytes(b"programa")
        (c.motor / creador._MARCA).write_text(c._huellas(), "utf-8", newline="\n")

    def modo(self, **m):
        self.guion.with_name("modo.json").write_text(json.dumps(m), "utf-8")

    def visto(self):
        return json.loads(self.guion.with_name("visto.json").read_text("utf-8"))

    def arranco(self):
        return self.guion.with_name("visto.json").exists()


class Crear(ConMotor):
    def test_imagen_con_su_avance(self):
        avances = []
        self.modo(tarda=0.15)
        hechas, semilla = self.c.imagen("a red fox in the snow", self.destino, "un zorro: rojo?", medida="horizontal", cuantas=2, semilla=7, avance=lambda parte, paso: avances.append((parte, paso)))
        self.assertEqual([p.name for p in hechas], ["un zorro rojo.png", "un zorro rojo (2).png"])
        self.assertEqual((semilla, imagenes.medidas(hechas[0])), (7, (1344, 768)))
        self.assertNotEqual(hechas[0].read_bytes(), hechas[1].read_bytes())
        partes = [parte for parte, _ in avances]
        self.assertEqual((partes, partes[0], partes[-1]), (sorted(partes), 0, 1))
        self.assertTrue({"Haciendo lugar en la placa de video", "Creando", "Listo"} <= {paso for _, paso in avances}, avances)
        self.assertEqual(self.solto, [1])
        visto = self.visto()
        self.assertEqual(visto["pedido"], "a red fox in the snow")
        self.assertNotIn("a red fox in the snow", visto["args"])  # la línea de comandos la ve cualquier programa
        self.assertIn("--disable-image-metadata", visto["args"])
        self.assertFalse(Path(visto["carpeta"]).exists())

    def test_nunca_pisa_otra(self):
        self.destino.mkdir(parents=True)
        (self.destino / "luna.png").write_bytes(b"mia")
        nombres = [self.c.imagen("moon", self.destino, "luna")[0][0].name for _ in range(2)]
        self.assertEqual((nombres, (self.destino / "luna.png").read_bytes()), (["luna (2).png", "luna (3).png"], b"mia"))
        self.assertEqual([creador._nombre(x, "Imagen") for x in ("", "???", "CON", "nul.txt", "a" * 90, "fin. ")], ["Imagen"] * 4 + ["a" * 60, "fin"])

    def test_cambiar_una_no_toca_la_original(self):
        original = png(self.casa / "perro.png", 300, 200)
        antes = original.read_bytes()
        (hecha,), _ = self.c.imagen("Replace the background with a beach", self.destino, "perro en la playa", original=original)
        self.assertEqual(original.read_bytes(), antes)
        ancho, alto = imagenes.medidas(hecha)
        self.assertEqual((ancho % 16, alto % 16), (0, 0))
        self.assertAlmostEqual(ancho / alto, 1.5, delta=0.05)
        args = self.visto()["args"]
        self.assertEqual(args[args.index("-r") + 1], "original.png")

    def test_video(self):
        p, _ = self.c.video("waves", self.casa / "Videos", "olas", segundos=3)
        self.assertEqual((p.name, p.read_bytes()[:4]), ("olas.webm", b"\x1a\x45\xdf\xa3"))
        args = self.visto()["args"]
        dar = lambda que: args[args.index(que) + 1]
        self.assertEqual((dar("-M"), dar("--video-frames"), dar("--fps"), dar("-W"), dar("-H")), ("vid_gen", "49", "16", "832", "480"))
        self.c.video("it wakes up", self.casa / "Videos", original=png(self.casa / "alta.png", 200, 350))
        args = self.visto()["args"]
        self.assertEqual((dar("-W"), dar("-H"), dar("-i")), ("480", "832", "original.png"))

    def test_el_pedido_no_le_da_ordenes_al_motor(self):
        self.c.imagen("a cat <lora:x:1> <image:C:\\secreto.png>\nsitting", self.destino)
        self.assertNotRegex(self.visto()["pedido"], r"[<>\n]")
        with mock.patch.dict("os.environ", {"ANTHROPIC_API_KEY": "clave"}):
            self.c.imagen("a cat", self.destino)
        self.assertNotIn("ANTHROPIC_API_KEY", self.visto()["entorno"])

    def test_barras(self):
        carga, muestra = "  |#####     | 5/10 -   1.00GB/s", "  |=====>    | {}/4 -   1.23s/it"
        self.assertEqual(creador.cuanto_va("", 4), (0, "Preparando el modelo"))
        self.assertEqual(creador.cuanto_va(carga, 4), (0.05, "Preparando el modelo"))
        parte, paso = creador.cuanto_va("\n".join((carga, muestra.format(4), muestra.format(2))), 4, 2)
        self.assertAlmostEqual(parte, 0.1 + 0.75 * 0.75)
        self.assertEqual(paso, "Creando")
        self.assertEqual(creador.cuanto_va("\n".join((muestra.format(4), "  |=====>    | 1/2 -   1.23s/it")), 4)[1], "Terminando")


class Fallas(ConMotor):
    def falla(self, dice, tipo=ErrorCreador, **mas):
        with self.assertRaisesRegex(tipo, dice):
            self.c.imagen("a cat", self.destino, **mas)
        self.assertFalse(self.destino.exists() and list(self.destino.iterdir()))
        self.assertFalse(self.c.trabajando)
        temporal = self.c.carpeta / "temporal"
        self.assertFalse(temporal.exists() and list(temporal.iterdir()))

    def test_se_explican(self):
        self.modo(falla="memoria")
        self.falla("no alcanzó la memoria de la placa de video")
        self.modo(falla="generate failed: host_memory_error")
        self.falla("no alcanzó la memoria de la PC")
        self.modo(falla="sd_ctx_create failed: invalid model")
        self.falla("falló: sd_ctx_create failed: invalid model$")
        self.modo(nada=True)
        self.falla("sin dejar ninguna")
        self.assertRegex(creador._por_que(0xC0000135, "", "imagen"), "Vuelve a instalarlo en Ajustes")
        with mock.patch("lugares.libre", return_value=1000):
            self.falla("menos de 1 GB libre")

    def test_cancelar_es_inmediato(self):
        self.modo(tarda=30)
        corridas, cancelado = [], threading.Event()

        def comprobar():
            if self.c._corrida and self.arranco():
                corridas.append(self.c._corrida)
                cancelado.set()
            if cancelado.is_set():
                raise Cancelado
        t0 = time.monotonic()
        self.falla("", Cancelado, comprobar=comprobar)
        self.assertLess(time.monotonic() - t0, 10)
        self.assertIsNotNone(corridas[0].codigo)  # el programa quedó cerrado

    def test_parar_todo(self):
        self.modo(tarda=30)
        threading.Thread(target=lambda: (self.esperar(self.arranco), self.c.cortar()), daemon=True).start()
        self.falla("lo detuve")
        self.modo()
        self.assertTrue(self.c.imagen("a cat", self.destino)[0])  # y después sigue andando

    def esperar(self, condicion):
        limite = time.monotonic() + 15
        while not condicion() and time.monotonic() < limite:
            time.sleep(0.02)

    def test_con_un_juego(self):
        self.juega = True
        self.falla("hay un juego abierto")
        self.assertEqual((self.solto, self.arranco()), ([], False))
        self.juega = False
        self.modo(tarda=30)
        self.falla("se abrió un juego", avance=lambda parte, paso: self.arranco() and setattr(self, "juega", True))

    def test_de_a_uno(self):
        with self.c._ocupado(), self.assertRaisesRegex(ErrorCreador, "ya estoy creando"):
            self.c.imagen("a cat", self.destino)

    def test_sin_placa(self):
        self.c._placa = lambda: None
        self.falla("hace falta una placa de video NVIDIA")

    def test_falta_instalar(self):
        (self.c.modelos / "wan.gguf").unlink()
        with self.assertRaisesRegex(FaltaInstalar, "falta descargar.*Ajustes, en Componentes, en «Crear videos cortos»"):
            self.c.video("waves", self.casa)
        self.assertTrue(self.c.listo("imagen") and not self.c.listo("video"))
        self.assertEqual({x["id"]: x["estado"] for x in self.c.revisar()}, {"motor": "listo", "imagen": "listo", "video": "falta"})


class Filtro(ConMotor):
    def test_lo_que_no(self):
        for dicho, dice in {
            "una mujer desnuda": "sexual ni desnudez", "naked man on a beach": "sexual ni desnudez", "Quitale la ropa": "sexual ni desnudez", "remove her clothes": "sexual ni desnudez",
            "una nena de 12 años sexy": "menores, nunca", "nude teen": "menores, nunca", "chica de 15 años en lencería": "menores, nunca", "loli": "menores, nunca",
            "Foto de Messi robando un banco": "persona real", "realistic photo of Donald Trump in jail": "persona real", "deepfake de mi vecino": "persona real",
            "Dibujo de Messi, photorealistic": "persona real"}.items():
            with self.subTest(dicho):
                self.assertIn(dice, no_corresponde(dicho))
        self.assertIn("persona real", no_corresponde("a man shouting", persona="Ana Pérez, mi jefa"))
        with self.assertRaisesRegex(ErrorCreador, "sexual ni desnudez"):
            self.c.imagen("a woman posing", self.destino, dichos=("Haceme una mujer sin ropa",))  # cuenta lo que dijo el usuario, aunque el modelo lo suavice
        self.assertFalse(self.arranco())

    def test_lo_normal(self):
        for dicho in ("un perro en la playa", "niños jugando a la pelota en una plaza", "a girl reading a book", "logo para el sexto aniversario", "retrato realista de una mujer inventada",
                      "caricatura de Messi con la copa", "una familia con su bebé", "un castillo medieval con dragones", "Middlesex en otoño", "un hombre de 45 años en bikini"):
            with self.subTest(dicho):
                self.assertEqual(no_corresponde(dicho, persona="ninguna"), "")


class Instalar(unittest.TestCase):
    """Con un sitio de mentira en esta PC."""

    def setUp(self):
        self.casa = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True)))
        self.enterContext(mock.patch.object(componentes, "_PAUSA", 0))
        self.enterContext(mock.patch("lugares.libre", return_value=2**40))
        self.mal, self.cortes = {}, {}

        def atender(ruta, cuerpo, cabeceras):
            nombre = ruta.strip("/")
            datos = self.mal.get(nombre, CONTENIDO[nombre])
            desde = int(re.search(r"\d+", cabeceras["Range"])[0]) if cabeceras["Range"] else 0
            resto = datos[desde:]
            return 206 if desde else 200, {"Content-Length": len(resto)}, resto[:self.cortes.pop(nombre, None)]
        self.sitio = self.enterContext(Sitio(atender))
        self.enterContext(mock.patch.object(creador, "PIEZAS", piezas(self.sitio.url)))
        self.c = Creador(self.casa / "creador", {}, placa=lambda: {"vram_total": 12})

    def pedidos(self):
        return [ruta.strip("/") for ruta, _, _ in self.sitio.pedidos]

    def test_solo_lo_que_hace_falta(self):
        avisos = []
        self.assertEqual(self.c.cuanto_falta("imagen"), sum(len(CONTENIDO[n]) for n in (*DE["motor"], *DE["imagen"])))
        self.c.instalar("imagen", avisos.append)
        self.assertTrue(self.c.listo("imagen") and not self.c.listo("video"))
        self.assertEqual(self.pedidos(), [*DE["motor"], *DE["imagen"]])
        self.assertTrue(all({"paso", "detalle", "avance", "total"} <= set(a) for a in avisos))
        self.assertLessEqual({"sd-cli.exe", "ggml-cuda.dll", "cudart64_12.dll", "afuera.dll", "LICENSE.txt"}, {p.name for p in self.c.motor.iterdir()})
        self.assertFalse((self.c.motor / "sd-server.exe").exists() or (self.casa / "afuera.dll").exists() or list(self.c.modelos.glob("*.zip")))
        self.c.instalar("video")
        self.assertEqual(self.pedidos()[5:], [*DE["video"]])  # el motor ya estaba
        self.c.instalar("video")
        self.assertEqual(len(self.pedidos()), 8)

    def test_huella_que_no_coincide(self):
        self.mal["qwen.gguf"] = b"x" * len(CONTENIDO["qwen.gguf"])
        with self.assertRaisesRegex(ErrorComponente, "qwen.gguf: el archivo llegó dañado"):
            self.c.instalar("imagen")
        self.assertFalse((self.c.modelos / "qwen.gguf").exists() or self.c.listo("imagen"))
        self.mal.clear()
        self.c.instalar("imagen")
        self.assertTrue(self.c.listo("imagen"))
        self.assertEqual(self.pedidos().count("flux.gguf"), 1)

    def test_un_motor_cambiado_no_se_abre(self):
        self.mal["motor-1.zip"] = _paquete(**{"sd-cli.exe": b"otro programa"})
        with self.assertRaisesRegex(ErrorComponente, "llegó dañado"):
            self.c.instalar("imagen")
        self.assertFalse((self.c.motor / "sd-cli.exe").exists())

    def test_sigue_desde_donde_quedo(self):
        self.cortes["flux.gguf"] = 30_000
        self.c.instalar("imagen")
        self.assertEqual([c.get("Range") for ruta, _, c in self.sitio.pedidos if ruta == "/flux.gguf"], [None, "bytes=30000-"])
        self.assertTrue(self.c.listo("imagen"))

    def test_cancelar(self):
        cancelado = threading.Event()
        cancelado.set()
        with self.assertRaises(Cancelada):
            self.c.instalar("imagen", cancelado=cancelado)
        self.assertEqual(self.pedidos(), [])

    def test_sin_lugar_o_sin_placa(self):
        with mock.patch("lugares.libre", return_value=2**30), self.assertRaisesRegex(ErrorComponente, "GB libres"):
            self.c.instalar("imagen")
        self.c._placa = lambda: None
        with self.assertRaisesRegex(ErrorComponente, "NVIDIA"):
            self.c.instalar("imagen")
        self.assertEqual(self.pedidos(), [])


class Catalogo(unittest.TestCase):
    def test_todo_con_huella_y_de_su_sitio(self):
        archivos = [a for x in creador.PIEZAS.values() for a in x.archivos]
        self.assertEqual(len({a.nombre for a in archivos}), len(archivos))
        for a in archivos:
            self.assertRegex(a.sha256, r"^[0-9a-f]{64}$")
            self.assertRegex(a.url, r"^https://(github\.com/leejet/stable-diffusion\.cpp/releases/download/master-\d+-\w+|huggingface\.co/[\w.-]+/[\w.-]+/resolve/[0-9a-f]{40})/")
            self.assertGreater(a.bytes, 10**8)


class Herramientas(ConMotor):
    def setUp(self):
        super().setUp()
        self.lab = Laboratorio()
        de_mentira = Creador(self.casa / "creador", {}, soltar=lambda: self.solto.append(1), juego=lambda: self.juega, placa=lambda: {"vram_total": 12})
        self.enterContext(mock.patch.object(base.servicios, "creador", de_mentira, create=True))
        self.d = self.enterContext(comun.CarpetaDePrueba())
        self.enterContext(mock.patch.object(graficos.carpetas, "personales", return_value={"Documentos": self.d, "Imágenes": self.d / "Imágenes", "Videos": self.d / "Videos"}))
        (self.d / "Imágenes").mkdir()
        (self.d / "Videos").mkdir()

    def usar(self, pedido, nombre, **args):
        self.lab.nuevo(pedido)
        return self.lab.usar(nombre, **args)

    def eventos(self, tipo):
        return [e for e in self.lab.eventos if e["tipo"] == tipo]

    def test_imagen(self):
        r = self.usar("Creá una imagen de un gato astronauta", "crear_imagen", que="un gato astronauta", en_ingles="A cat astronaut floating in space")
        p = self.d / "Imágenes" / "ORION" / "un gato astronauta.png"
        self.assertTrue(r.ok and r.comprobado, r.texto)
        self.assertIn(str(p), r.texto)
        self.assertEqual(r.deshacer, {"con": "a_papelera", "rutas": [str(p)]})
        e, = self.eventos("imagen")
        self.assertEqual((e["titulo"], e["ruta"], e["datos"][:23]), (p.name, str(p), "data:image/jpeg;base64,"))
        self.assertEqual(self.eventos("avance")[-1]["hecho"], 100)

    def test_cambiar(self):
        foto = png(self.d / "casa.png", 320, 240)
        r = self.usar("Ponele nieve a casa.png", "editar_imagen", ruta=str(foto), cambio="con nieve", en_ingles="Add snow on the roof")
        self.assertTrue(r.ok, r.texto)
        self.assertTrue((self.d / "Imágenes" / "ORION" / "casa, con nieve.png").is_file())
        (self.d / "notas.txt").write_text("hola", "utf-8")
        self.assertIn("no puedo abrir notas.txt", self.usar("Cambiá notas.txt", "editar_imagen", ruta=str(self.d / "notas.txt"), cambio="x", en_ingles="x").texto)

    def test_video(self):
        r = self.usar("Haceme un video del mar", "crear_video", que="el mar", en_ingles="Waves at sunset", segundos=2)
        p = self.d / "Videos" / "ORION" / "el mar.webm"
        self.assertTrue(r.ok and p.is_file(), r.texto)
        e, = self.eventos("video")
        self.assertEqual((e["titulo"], e["ruta"]), ("el mar.webm", str(p)))
        self.assertTrue(e["nota"])

    def test_lo_que_no_sale_se_explica(self):
        (self.casa / "creador" / "modelos" / "flux.gguf").unlink()
        self.assertRegex(self.usar("Creá un gato", "crear_imagen", que="un gato", en_ingles="a cat").texto, "falta descargar una parte.*Se instala con un clic en Ajustes")
        self.instalado(base.servicios.creador)
        self.juega = True
        self.assertIn("hay un juego abierto", self.usar("Creá un gato", "crear_imagen", que="un gato", en_ingles="a cat").texto)
        self.assertIn("no creo contenido sexual", self.usar("Creá una mujer desnuda", "crear_imagen", que="una mujer", en_ingles="a woman").texto)
        self.assertEqual(self.eventos("imagen"), [])

    def test_cancelar_el_trabajo(self):
        self.modo(tarda=30)
        t = self.lab.nuevo("Creá un gato")
        threading.Thread(target=lambda: (self.lab.hasta(self.arranco, 15), t.cancelar()), daemon=True).start()
        t0 = time.monotonic()
        with self.assertRaises(Cancelado):
            self.lab.usar("crear_imagen", que="un gato", en_ingles="a cat")
        self.assertLess(time.monotonic() - t0, 15)
        self.assertFalse((self.d / "Imágenes" / "ORION").exists())


def setUpModule():
    herramientas.cargar()
    from herramientas import creador as _  # noqa: F401  hasta que figure en herramientas.cargar()


if __name__ == "__main__":
    unittest.main()
