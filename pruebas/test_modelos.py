"""Los modelos de IA que ORION se instala: elegirlos en los catálogos, bajarlos, probarlos, usarlos y quitarlos. Nada sale a internet."""

import hashlib
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from comun import Laboratorio, usa

import componentes
import modelos
import red
from cerebro import llamacpp
from cerebro.motores import ErrorMotor, Llamada, MotorOllama, _EnVozAlta
from cerebro.trabajos import Trabajo
from modelos import COMPARAR
from sitio import Sitio, en_json
from web import catalogos
from web.catalogos import AQUI_MISMO, HF, OLLAMA, Modelo, NoEsta
from windows import energia, entrada, equipo

FICHA = {"windows": "Windows 10 Pro", "compilacion": 19045, "cpu": "Ryzen 7", "hilos": 16, "ram": 32, "gpu": "RTX 3060", "vram": 12, "nvidia": True, "controlador": ""}
CHICA = {**FICHA, "vram": 0, "ram": 8, "gpu": ""}
G = 2**30

_FILA = """<li class="flex"><a href="/library/{0}" class="group w-full"><h2><span>{0}</span></h2><p class="max-w-lg">{1}</p>
{2}<span title="{3} downloads">x</span><span title="Updated {4}">x</span></a></li>"""


def _pagina(*filas):
    return "<ul>" + "".join(_FILA.format(n, d, "".join(f"<span>{m}</span>" for m in marcas), b, f) for n, d, marcas, b, f in filas) + "</ul>"


_BUSCAR = _pagina(("gemma4", "Google&#39;s <b>open</b> model", ("vision", "tools", "4b", "12b", "27b"), "9,400,000", "Oct 2, 2026"),
                  ("solo-nube", "In the cloud", ("tools", "cloud"), "50,000", "Dec 1, 2026"),
                  ("nomic-embed", "Embeddings", ("embedding",), "70,000,000", "Feb 1, 2024"))


def _arbol(**pesos):
    """Los archivos de un sitio de Hugging Face."""
    return [{"type": "file", "path": n.replace("__", "/") + ".gguf", "size": int(p * G), "lfs": {"oid": hashlib.sha256(n.encode()).hexdigest(), "size": int(p * G)}} for n, p in pesos.items()]


class Catalogos(unittest.TestCase):
    """Lo que publican los sitios, leído de páginas como las suyas."""

    def leer(self, url, cabeceras=None, datos=None, **mas):
        self.pedidos.append(url)
        for parte, r in self.hay.items():
            if parte in url:
                if isinstance(r, Exception):
                    raise r
                return {}, (r if isinstance(r, str) else json.dumps(r)).encode(), url
        raise red.SinRed("no existe", 404)

    def setUp(self):
        self.pedidos, self.hay = [], {}
        p = mock.patch.object(red, "traer", self.leer)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(catalogos, "en_el_disco", lambda: [])
        p.start()
        self.addCleanup(p.stop)

    def test_lee_los_de_ollama_sin_los_de_la_nube(self):
        hay = {m.nombre: m for m in catalogos._de_ollama(_BUSCAR)}
        self.assertNotIn("solo-nube", hay)
        g = hay["gemma4"]
        self.assertEqual((g.descargas, g.fecha, g.medidas, g.detalle), (9_400_000, "2026-10-02", ("4b", "12b", "27b"), "Google's open model"))
        self.assertIn("ve imágenes", g.que_sabe)

    def test_como_entra(self):
        casos = ((7.5, FICHA, "placa"), (18, FICHA, "repartido"), (60, FICHA, "apenas"), (0, FICHA, ""), (2, CHICA, "apenas"), (4, {**CHICA, "ram": 16}, "repartido"))
        for gigas, ficha, como in casos:
            self.assertEqual(catalogos.como_entra(int(gigas * G), ficha), como, (gigas, ficha))

    def test_de_hugging_face_elige_la_version_que_entra(self):
        arbol = _arbol(**{"Uno-8B-Q8_0": 8.5, "Uno-8B-Q4_K_M": 5, "Uno-8B-Q2_K": 3, "mmproj-F16": 1})
        self.hay = {"/tree/": arbol, "/api/models/": {"id": "alguien/Uno-8B-GGUF", "downloads": 10, "tags": ["license:mit"]}}
        for dicho in ("alguien/Uno-8B", "https://huggingface.co/alguien/Uno-8B-GGUF", "hf.co/alguien/Uno-8B-GGUF:Q4_K_M"):
            m = catalogos.resolver(dicho, FICHA)
            self.assertEqual((m.nombre, m.sitio, len(m.archivos), bool(m.mirar)), ("alguien/Uno-8B:Q4_K_M", HF, 1, True), dicho)
        self.assertTrue(all(len(a[2]) == 64 for a in (*m.archivos, m.mirar)))  # se comprueba lo que se baja
        self.assertEqual(catalogos.resolver("alguien/Uno-8B:Q8_0", FICHA).nombre, "alguien/Uno-8B:Q8_0")
        self.assertRaisesRegex(NoEsta, "Tiene: .*Q4_K_M", catalogos.resolver, "alguien/Uno-8B:Q9", FICHA)

    def test_no_confunde_el_modelo_con_lo_que_lo_acompaña(self):
        """Como los publica unsloth: junto al modelo va otro chiquito, que solo sirve para apurarlo."""
        for auxiliar in ("dspark-Uno-26B-Q8_0", "dflash-Uno-26B-Q4_K_M", "MTP__Uno-26B-Q4_0", "Uno-26B-LoRA", "Uno-26B-DSpark", "raro-Q8_0"):
            self.hay = {"/tree/": _arbol(**{auxiliar: .5, "Uno-26B-UD-Q4_K_XL": 16.4, "Uno-26B-UD-Q2_K_XL": 8.5, "Uno-26B-BF16": 48.6, "mmproj-F16": .6}), "/api/models/": {"id": "unsloth/Uno-26B-GGUF"}}
            self.assertEqual(catalogos.resolver("unsloth/Uno-26B-GGUF", FICHA).nombre, "unsloth/Uno-26B:Q4_K_XL", auxiliar)

    def test_si_ninguna_de_las_buenas_entra_usa_la_mayor_que_abra(self):
        self.hay = {"/tree/": _arbol(**{"Dos-95B-Q4_K_M": 52, "Dos-95B-IQ2_XXS": 20, "Dos-95B-IQ1_S": 15}), "/api/models/": {"id": "a/Dos-95B-GGUF"}}
        self.assertEqual(catalogos.resolver("a/Dos-95B-GGUF", FICHA).nombre, "a/Dos-95B:IQ2_XXS")

    def test_uno_incompleto_o_que_no_conversa_lo_explica(self):
        self.hay = {"/tree/": _arbol(**{"Uno-Q4_K_M-00001-of-00002": 5}), "/api/models/": {"id": "a/Uno-GGUF"}}
        self.assertRaisesRegex(catalogos.NoEsta, "faltan partes", catalogos.resolver, "a/Uno-GGUF", FICHA)
        self.hay = {"/api/models/": {"id": "a/Voz-GGUF", "pipeline_tag": "text-to-speech"}}
        self.assertRaisesRegex(catalogos.NoEsta, "no es un modelo para conversar", catalogos.resolver, "a/Voz-GGUF", FICHA)

    def test_uno_con_condiciones_lo_explica(self):
        self.hay = {"/api/models/": {"id": "meta/Cerrado", "gated": "manual"}}
        self.assertRaisesRegex(NoEsta, "aceptar sus condiciones", catalogos.resolver, "meta/Cerrado", FICHA)

    def test_si_no_existe_dice_los_parecidos(self):
        self.hay = {"/search": _BUSCAR, "/api/models?": []}

        def elegido(m, *_, **__):
            if not m.descargas:  # no salió de una búsqueda: ese nombre no existe
                raise red.SinRed("no existe", 404)
            return m
        with mock.patch.object(catalogos, "_elegido_de_ollama", elegido):
            with self.assertRaises(NoEsta) as x:
                catalogos.resolver("gemma 9000:raro", FICHA)
        self.assertIn("gemma4", str(x.exception))

    def test_un_sitio_caido_no_frena_al_otro(self):
        self.hay = {"/search": _BUSCAR, "/api/models?": red.SinRed("se cortó", pasajero=True)}
        with mock.patch.object(catalogos, "_elegido_de_ollama", lambda m, *a, **k: m):
            hay, fallan = catalogos.buscar("gemma", FICHA)
        self.assertEqual(([m.nombre for m in hay][0], fallan), ("gemma4", [HF]))

    def test_un_archivo_de_esta_pc(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t, "mio-Q4_K_M.gguf")
            p.write_bytes(b"GGUF" + bytes(100))
            m = catalogos.resolver(str(p), FICHA)
            self.assertEqual((m.sitio, m.archivos[0][1], m.bytes), (AQUI_MISMO, str(p), 104))
            Path(t, "foto.png").write_bytes(b"x")
            self.assertRaises(NoEsta, catalogos.resolver, str(Path(t, "foto.png")), FICHA)


class EnVozAlta(unittest.TestCase):
    """Los que escriben lo que piensan adentro de la respuesta."""

    def partir(self, *trozos):
        x = _EnVozAlta()
        return "".join(map(x.mas, trozos)), x.resto()

    def test_separa_lo_que_piensa(self):
        self.assertEqual(self.partir("<th", "ink>a ver", " si es 4</thi", "nk>\n\nSon 4", "."), ("Son 4.", "a ver si es 4"))
        self.assertEqual(self.partir("[THINK]mmm[/THINK]Hola"), ("Hola", "mmm"))
        self.assertEqual(self.partir("<think>no llegó a con"), ("", "no llegó a con"))

    def test_lo_demas_pasa_igual_y_sin_demora(self):
        x = _EnVozAlta()
        self.assertEqual(x.mas("Hola"), "Hola")
        for trozos in (("{\"a\"", ": 1}"), ("<", "b>negrita</b>"), ("[1", ", 2]"), ("  hola",), ("<table>",)):
            self.assertEqual(self.partir(*trozos)[0], "".join(trozos))


class ConModelos(unittest.TestCase):
    """Un ORION con su lista de modelos, sin ningún motor de verdad."""

    def setUp(self):
        t = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(t.cleanup)
        self.lugar, self.ollama = Path(t.name, "modelos"), Path(t.name, "ollama")
        self.hay = {"qwen3.5:9b": 6 * G, "qwen3.5:2b": 2 * G}
        self.quitados = []
        for p in (mock.patch.multiple(llamacpp, LUGAR=self.lugar, OFICIAL=self.lugar / "llama.cpp" / "llama-server.exe", _ANOTADOS=self.lugar / "modelos.json",
                                      _PROBADOS=self.lugar / "probados.json"),
                  mock.patch.multiple(MotorOllama, _guardados=lambda _, dato: dict(self.hay), soltar=lambda _, menos=None: None, cargados=lambda _: [],
                                      quitar=lambda _, n: (self.quitados.append(n), self.hay.pop(n)), que_sabe=lambda _, n: ["completion", "tools"], recuerda=lambda _, n: 32768),
                  mock.patch.object(llamacpp.directo, "ficha", lambda: {"sabe": ["completion", "tools"], "contexto": 32768}),
                  mock.patch.dict("os.environ", {"OLLAMA_MODELS": str(self.ollama)}),
                  mock.patch.object(equipo, "ficha", lambda: FICHA),
                  mock.patch.object(entrada, "segundos_sin_usar", lambda: self.quieta)):
            p.start()
            self.addCleanup(p.stop)
        self.quieta = 5
        self.lab = Laboratorio(guion=self.guion())
        self.m = self.lab.modelos

    def guion(self, herramientas=True, falla=None):
        """Lo que contesta el modelo que se está probando."""
        def contestar(p):
            if falla:
                raise falla
            self.roles.append(p.rol)
            if p.herramientas:
                return "No sé hacerlo." if not herramientas else Llamada("abrir_programa", {"nombre": "Spotify"}) if "Spotify" in p.mensajes[-1].texto else Llamada("poner_volumen", {"porcentaje": 40})
            if p.esquema:
                return {"capital": "París"}
            return "Un faro es una torre con una luz que guía a los barcos de noche en la costa."
        self.roles = []
        return [contestar] * 40

    def de_ollama(self, nombre="gemma4:12b", bytes=7 * G):
        return Modelo(nombre, OLLAMA, f"https://ollama.com/library/{nombre}", bytes, 9000, ("tools",), licencia="Gemma", fecha="2026-10-02")

    def bajar(self, **como):
        """Ocupa el lugar de la descarga desde Ollama."""
        def bajar_modelo(p, nombre, megas):
            self.bajadas.append(nombre)
            while self.trabada:
                if p.cancelado.wait(0.02):
                    raise componentes.Cancelada
            p.capas.add("sha256:" + "a" * 64)
            if self.sin_red:
                raise componentes.SinConexion("no pude bajar eso: se cortó. Lo que ya se bajó queda guardado para seguir después")
            self.hay[nombre] = 7 * G
        self.bajadas, self.trabada, self.sin_red = [], como.get("trabada", False), como.get("sin_red", False)
        p = mock.patch.object(componentes.Preparador, "bajar_modelo", bajar_modelo)
        p.start()
        self.addCleanup(p.stop)

    def hasta(self, condicion, segundos=8):
        limite = time.monotonic() + segundos
        while not condicion():
            self.assertLess(time.monotonic(), limite, "no llegó a pasar")
            time.sleep(0.02)

    def terminar(self):
        self.hasta(lambda: not self.m._cola and not self.m.trabajando)

    def tarjetas(self):
        return [e for e in self.lab.eventos if e["tipo"] == "tarea"]

    def avisos(self):
        return [f"{e['titulo']}. {e['texto']}" for e in self.lab.eventos if e["tipo"] == "aviso"]


class Instalar(ConModelos):
    def test_lo_baja_lo_prueba_y_queda_para_usar(self):
        self.bajar()
        self.m.instalar(self.de_ollama(), "principal")
        self.terminar()
        self.assertEqual(self.lab.ajustes["modelos.principal"], "gemma4:12b")
        self.assertEqual(set(self.roles), {"=gemma4:12b"})  # se probó ese, y no el de siempre
        self.assertEqual(self.tarjetas()[-1]["estado"], "listo")
        self.assertIn("Desde ahora lo uso para pensar", self.avisos()[-1])
        visto = llamacpp.probados()["gemma4:12b"]
        self.assertEqual((visto["estado"], visto["herramientas"], visto["json"], visto["espanol"]), ("anda", True, True, True))
        x = next(x for x in self.m.lista()["instalados"] if x["nombre"] == "gemma4:12b")
        self.assertEqual(x["usos"], ["principal"])
        self.assertIn("usa mis herramientas", x["prueba"])

    def test_uno_de_hugging_face_se_baja_directo_y_sigue_tras_un_corte(self):
        datos, veces = {"/uno.gguf": b"GGUF" + b"a" * 300_000, "/mira.gguf": b"GGUF" + b"b" * 1000}, []

        def atender(ruta, cuerpo, cabeceras):
            todo, desde = datos[ruta], int(cabeceras.get("Range", "bytes=0-")[6:-1])
            veces.append((ruta, desde))
            if len(veces) == 1:
                return 200, {"Content-Length": str(len(todo))}, todo[:100_000]  # se corta
            return (206 if desde else 200), {"Content-Range": f"bytes {desde}-{len(todo) - 1}/{len(todo)}"} if desde else {}, todo[desde:]
        with Sitio(atender) as s, mock.patch.object(componentes, "_PAUSA", 0):
            partes = [(r[1:], s.url + r, hashlib.sha256(d).hexdigest(), len(d)) for r, d in datos.items()]
            self.m.instalar(Modelo("alguien/Uno-8B:Q4_K_M", HF, "https://huggingface.co/alguien/Uno-8B-GGUF", 301_008, archivos=(partes[0],), mirar=partes[1]))
            self.terminar()
        self.assertGreater(veces[1][1], 0)  # siguió desde donde estaba
        d = llamacpp.anotados()["alguien/Uno-8B:Q4_K_M"]
        self.assertEqual(Path(d["archivo"]).read_bytes(), datos["/uno.gguf"])
        self.assertEqual((Path(d["archivo"]).parent, Path(d["mirar"]).name, d["sabe"], d["contexto"]), (self.lugar / "alguien-Uno-8B-Q4_K_M", "mira.gguf", ["completion", "tools", "vision"], 32768))
        self.assertIn("alguien/Uno-8B:Q4_K_M", self.lab.motores.local.instalados())
        self.assertIn("Para usarlo", self.avisos()[-1])

    def test_uno_dañado_no_queda(self):
        with Sitio(lambda *_: (200, {}, b"cualquier cosa")) as s, mock.patch.object(componentes, "_PAUSA", 0):
            self.m.instalar(Modelo("a/b:Q4", HF, "", 14, archivos=(("b.gguf", s.url + "/b", "0" * 64, 14),)))
            self.terminar()
        self.assertEqual(self.tarjetas()[-1]["estado"], "error")
        self.assertIn("dañado", self.tarjetas()[-1]["error"])
        self.assertFalse((self.lugar / "a-b-Q4").exists())

    def test_sin_internet_espera_y_sigue_solo(self):
        self.bajar(sin_red=True)
        with mock.patch.object(red, "hay_internet", lambda: False):
            self.m.instalar(self.de_ollama())
            self.hasta(lambda: not self.m.trabajando)
        self.assertIn("vuelva internet", self.tarjetas()[-1]["detalle"])
        self.m.revisar()
        self.assertFalse(self.m.trabajando)  # no insiste a cada rato
        self.sin_red, self.m._proxima = False, 0
        self.m.revisar()
        self.terminar()
        self.assertEqual(self.bajadas, ["gemma4:12b"] * 2)

    def test_jugar_lo_detiene_y_despues_sigue(self):
        self.bajar(trabada=True)
        self.m.instalar(self.de_ollama())
        self.hasta(lambda: self.bajadas)
        self.lab.gaming.activo = True
        self.m.revisar()
        self.hasta(lambda: not self.m.trabajando)
        self.assertIn("termines de jugar", self.m.lista()["cola"][0]["detalle"])
        self.m.revisar()
        self.assertFalse(self.m.trabajando)
        self.lab.gaming.activo = self.trabada = False
        self.m.revisar()
        self.terminar()
        self.assertIn("gemma4:12b", self.hay)

    def test_cerrar_orion_no_lo_pierde(self):
        self.bajar(trabada=True)
        self.m.instalar(self.de_ollama(), "principal")
        self.hasta(lambda: self.bajadas)
        self.m.cerrar()
        self.assertFalse(self.m.trabajando)
        lab, self.trabada = self.lab, False
        otro = modelos.Modelos(lab.memoria, lab.ajustes, lab.motores, lab.evaluaciones, lab.gaming, lab.trabajos, lab.parada, lab.anotar)
        otro.revisar()
        self.hasta(lambda: not otro._cola and not otro.trabajando)
        self.assertEqual(lab.ajustes["modelos.principal"], "gemma4:12b")

    def test_cancelar_borra_lo_bajado(self):
        self.bajar(trabada=True)
        blobs = self.ollama / "blobs"
        blobs.mkdir(parents=True)
        for n in ("a" * 64 + "-partial", "a" * 64 + "-partial-0", "b" * 64):
            (blobs / f"sha256-{n}").write_bytes(b"x")
        self.m.instalar(self.de_ollama())
        self.hasta(lambda: self.bajadas)
        self.m._cola[0]["capas"] = ["sha256:" + "a" * 64, "sha256:" + "b" * 64]
        manifiesto = self.ollama / "manifests/registry.ollama.ai/library/otro/latest"
        manifiesto.parent.mkdir(parents=True)
        manifiesto.write_text(json.dumps({"layers": [{"digest": "sha256:" + "b" * 64}]}))
        self.assertTrue(self.m.cancelar("Instalar gemma4:12b"))
        self.hasta(lambda: not self.m.trabajando)
        self.assertEqual(self.tarjetas()[-1]["estado"], "cancelado")
        self.assertEqual(self.m.lista()["cola"], [])
        self.assertTrue((blobs / ("sha256-" + "b" * 64)).exists())  # esa la usa otro
        self.assertFalse(self.m.cancelar("Instalar gemma4:12b"))

    def test_si_no_anda_lo_borra_y_dice_por_que(self):
        self.bajar()
        self.lab = Laboratorio(guion=self.guion(falla=ErrorMotor("No pude abrir gemma4:12b: no entra en la memoria de esta PC.")))
        self.m = self.lab.modelos
        self.m.instalar(self.de_ollama(), "principal")
        self.terminar()
        self.assertEqual(self.quitados, ["gemma4:12b"])
        self.assertIn("no entra en la memoria de esta PC. Lo borré", self.tarjetas()[-1]["error"])
        self.assertEqual(self.lab.ajustes["modelos.principal"], "qwen3.5:9b")

    def test_si_no_usa_herramientas_no_lo_pone_a_trabajar(self):
        self.bajar()
        self.lab = Laboratorio(guion=self.guion(herramientas=False))
        self.m = self.lab.modelos
        self.m.instalar(self.de_ollama(), "principal")
        self.terminar()
        self.assertEqual(self.lab.ajustes["modelos.principal"], "qwen3.5:9b")
        self.assertIn("solo para charlar", self.avisos()[-1])
        self.assertIn("gemma4:12b", self.hay)

    def test_un_pedido_del_usuario_va_primero(self):
        self.bajar()
        cortado = threading.Event()

        def primero(p):
            self.m.ceder()  # llegó un pedido justo en la mitad
            cortado.set()
            p.trabajo.comprobar()
        self.lab.modelo.quedan[:0] = [primero]
        self.m.instalar(self.de_ollama())
        self.terminar()
        self.assertTrue(cortado.is_set())
        self.assertEqual(llamacpp.probados()["gemma4:12b"]["estado"], "anda")  # la repitió entera

    def test_si_ollama_no_lo_entiende_trae_llama_cpp(self):
        import io
        import zipfile
        paquete = io.BytesIO()
        with zipfile.ZipFile(paquete, "w") as z:
            for n in ("llama-server.exe", "ggml.dll", "../afuera.dll", "llama-cli.exe", "LICENSE"):
                z.writestr(n, n)
        crudo = paquete.getvalue()
        bueno = {"name": "llama-b9000-bin-win-vulkan-x64.zip", "size": len(crudo), "digest": "sha256:" + hashlib.sha256(crudo).hexdigest()}
        pedidas, veces = [], []

        def contestar(p):
            veces.append(llamacpp.anotados()["mio"]["motor"])
            if len(veces) == 1:
                raise ErrorMotor("No pude abrir mio: es de un tipo («nuevo») que este motor todavía no entiende.")
            return self.guion()[0](p)
        self.lab.modelo.quedan[:] = [contestar] * 10
        archivo = self.ollama / "mio.gguf"
        archivo.parent.mkdir(parents=True)
        archivo.write_bytes(b"GGUF")

        def bajar(a, destino, *resto, **mas):
            pedidas.append(a.url)
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(crudo)
        paginas = [{"assets": [{"name": "nightly-tag.txt"}]}, {"assets": [{**bueno, "browser_download_url": modelos._DE_LLAMACPP + "b9000/" + bueno["name"]}]}]
        with mock.patch.object(red, "traer_json", lambda url, **_: paginas), mock.patch.object(componentes, "bajar", bajar):
            self.m.instalar(Modelo("mio", AQUI_MISMO, bytes=4, archivos=(("mio.gguf", str(archivo), "", 4),)))
            self.terminar()
        self.assertEqual(veces[:2], ["ollama", "llama.cpp"])
        self.assertEqual(len(pedidas), 1)
        traidos = {p.name for p in (self.lugar / "llama.cpp").iterdir()}
        self.assertLessEqual({"llama-server.exe", "ggml.dll", "afuera.dll"}, traidos)  # nada queda afuera de su carpeta
        self.assertFalse({"llama-cli.exe", "LICENSE"} & traidos)
        self.assertFalse((self.lugar / "afuera.dll").exists())

    def test_repetidos(self):
        self.bajar(trabada=True)
        self.assertRaisesRegex(ValueError, "ya está instalado", self.m.instalar, self.de_ollama("qwen3.5:2b"))
        self.m.instalar(self.de_ollama())
        self.assertRaisesRegex(ValueError, "ya estoy instalando", self.m.instalar, self.de_ollama())
        self.m.cancelar()
        self.hasta(lambda: not self.m.trabajando)


class UsarYQuitar(ConModelos):
    def test_alcanza_con_una_parte_del_nombre(self):
        self.hay["gemma4:12b"] = 7 * G
        self.assertEqual((self.m.cual("Gemma"), self.m.cual("gemma 12b"), self.m.cual("qwen3.5:2b")), ("gemma4:12b", "gemma4:12b", "qwen3.5:2b"))
        self.assertRaisesRegex(ValueError, "hay varios", self.m.cual, "qwen")
        self.assertRaisesRegex(ValueError, "no tengo instalado", self.m.cual, "llama")

    def test_no_quita_el_que_usa(self):
        self.assertRaisesRegex(ValueError, "para pensar", self.m.quitar, "qwen3.5:9b")
        self.hay["gemma4:12b"] = 7 * G
        self.m.usar("gemma4")
        self.assertEqual(self.m.quitar("qwen3.5:9b"), "qwen3.5:9b")

    def test_un_archivo_del_usuario_no_se_borra(self):
        suyo = self.ollama / "LM Studio" / "mio.gguf"
        suyo.parent.mkdir(parents=True)
        suyo.write_bytes(b"GGUF")
        llamacpp.anotar("mio", {"archivo": str(suyo), "mirar": "", "bytes": 4, "huella": "x", "sabe": ["completion"], "contexto": 0, "motor": "ollama"})
        self.m.quitar("mio")
        self.assertTrue(suyo.is_file())
        self.assertNotIn("mio", self.lab.motores.local.instalados())

    def test_uno_que_no_conversa_no_sirve_para_pensar(self):
        self.hay["nomic-embed:latest"] = G
        llamacpp.anotar_prueba("nomic-embed:latest", {"estado": "no conversa", "motivo": "No conversa: sirve para buscar en textos", "momento": "x"})
        self.assertRaisesRegex(ValueError, "no conversa", self.m.usar, "nomic")


class PorSuCuenta(ConModelos):
    """Buscar uno mejor, probarlo y quedarse solo si de verdad anda mejor."""

    def setUp(self):
        super().setUp()
        self.lab.ajustes.cambiar("modelos_solo", "sola")
        self.quieta = 9999
        self.destacados = [Modelo("qwen3.5", OLLAMA, fecha="2026-05-01", descargas=30_000_000), Modelo("viejo", OLLAMA, fecha="2024-01-01", descargas=90_000_000),
                           Modelo("enorme", OLLAMA, fecha="2026-12-01", descargas=5_000_000), Modelo("gemma4", OLLAMA, fecha="2026-10-02", descargas=9_000_000)]
        medidas = {"enorme": 40, "gemma4": 7, "qwen3.5": 6, "viejo": 5}
        for p in (mock.patch.object(catalogos, "destacados", lambda trabajo=None: self.destacados), mock.patch.object(energia, "enchufada", lambda: True),
                  mock.patch.object(catalogos, "con_su_medida", lambda m, ficha, trabajo=None: self.de_ollama(m.nombre + ":x", medidas[m.nombre] * G)),
                  mock.patch.object(modelos.shutil, "disk_usage", lambda _: mock.Mock(free=self.libre))):
            p.start()
            self.addCleanup(p.stop)
        self.libre = 200 * G

    def comparar(self, veredicto, tiempo=None, mejoraron=(), empeoraron=()):
        ev = self.lab.evaluaciones
        self.pedidas = []
        for nombre, valor in dict(empezar=lambda *a, **k: self.pedidas.append(k) or 7, en_marcha=lambda: None, como_va=lambda id: ("lista", 6),
                                  comparar=lambda a, b: {"veredicto": veredicto, "pares": 34, "bien_antes": 30, "bien_despues": 33, "tiempo": tiempo,
                                                         "mejoraron": list(mejoraron), "empeoraron": list(empeoraron)}).items():
            p = mock.patch.object(ev, nombre, valor)
            p.start()
            self.addCleanup(p.stop)

    def buscar(self):
        self.m.revisar()                                     # busca
        self.hasta(lambda: not self.m.trabajando)
        self.m.revisar()                                     # baja y prueba
        self.hasta(lambda: not self.m.trabajando)
        self.m.revisar()                                     # pide la comparación
        self.m.revisar()                                     # y decide

    def test_solo_con_la_pc_quieta_y_una_vez_por_semana(self):
        self.assertTrue(self.m._toca_buscar())
        self.quieta = 30
        self.assertFalse(self.m._toca_buscar())
        self.quieta = 9999
        self.lab.memoria.meta("modelos_busque", modelos.ahora())
        self.assertFalse(self.m._toca_buscar())
        self.lab.memoria.meta("modelos_busque", "2026-01-01T00:00:00")
        self.lab.ajustes.cambiar("modelos_solo", "no")
        self.assertFalse(self.m._toca_buscar())

    def test_elige_uno_mas_nuevo_que_entre(self):
        self.assertEqual(self.m.candidato().nombre, "gemma4:x")
        self.lab.memoria.meta("modelos_vistos", ["gemma4:x"])
        self.assertIsNone(self.m.candidato())

    def test_se_queda_con_el_mejor(self):
        self.bajar()
        self.comparar("mejor")
        self.buscar()
        self.assertEqual(self.pedidas, [{"cambios": {"modelos.principal": "gemma4:x"}, "automatica": True}])
        self.assertEqual(self.lab.ajustes["modelos.principal"], "gemma4:x")
        self.assertIn("qwen3.5:9b sigue instalado", self.avisos()[-1])
        self.assertEqual(self.tarjetas(), [])  # no molesta con el avance de algo que nadie pidió

    def test_si_no_gana_lo_borra(self):
        self.bajar()
        self.comparar("sin diferencia clara", {"cambio": -40, "clara": True}, ["a"], ["b", "c"])
        self.buscar()
        self.assertEqual((self.lab.ajustes["modelos.principal"], self.quitados), ("qwen3.5:9b", ["gemma4:x"]))
        self.assertIn("No me hizo contestar mejor".lower(), self.avisos()[-1].lower())

    def test_si_empata_y_es_bastante_mas_rapido_tambien_vale(self):
        self.bajar()
        self.comparar("igual", {"cambio": -32, "clara": True})
        self.buscar()
        self.assertEqual(self.lab.ajustes["modelos.principal"], "gemma4:x")
        self.assertIn("tardó 32 % menos", self.avisos()[-1])

    def test_no_llena_el_disco(self):
        self.libre = 22 * G
        self.bajar()
        self.m.revisar()
        self.hasta(lambda: not self.m.trabajando)
        self.assertEqual((self.m._cola, self.bajadas), ([], []))

    def test_solo_proponer(self):
        self.lab.ajustes.cambiar("modelos_solo", "proponer")
        self.m.revisar()
        self.hasta(lambda: not self.m.trabajando)
        self.assertEqual((self.m.lista()["propuesto"]["nombre"], self.m._cola), ("gemma4:x", []))
        self.assertIn("Si quieres", self.avisos()[-1])

    def test_si_vuelve_el_usuario_se_detiene(self):
        self.bajar(trabada=True)
        self.m.instalar(self.de_ollama(), COMPARAR, solo=True)
        self.hasta(lambda: self.bajadas)
        self.quieta = 2
        self.m.revisar()
        self.hasta(lambda: not self.m.trabajando)
        self.assertIn("no estés usando la PC", self.m.lista()["cola"][0]["detalle"])


class Herramientas(ConModelos):
    def setUp(self):
        super().setUp()
        self.elegido = self.de_ollama()
        for p in (mock.patch.object(catalogos, "resolver", self.resolver), mock.patch.object(catalogos, "buscar", lambda que, ficha, t=None, cuantos=5: ([self.elegido], [HF]))):
            p.start()
            self.addCleanup(p.stop)

    def resolver(self, texto, ficha, trabajo=None):
        if "gemma" not in texto:
            raise NoEsta(f"no encontré ningún modelo que se llame «{texto}». Parecidos: gemma4:12b", [self.elegido])
        return self.elegido

    def test_instalar_pregunta_antes_y_no_hace_esperar(self):
        self.bajar(trabada=True)
        r = self.lab.usar("instalar_modelo", nombre="gemma4", para="principal")
        self.assertTrue(r.ok, r.texto)
        vista = "\n".join(self.lab.preguntas[-1]["vista"])
        for x in ("gemma4:12b, de Ollama", "7,0 GB", "entra entero en la placa", "Gemma", "https://ollama.com", "Si no anda en tu PC, lo borro"):
            self.assertIn(x, vista)
        self.assertIn("te aviso", r.texto)
        self.assertEqual(self.m.lista()["cola"][0]["nombre"], "gemma4:12b")
        self.assertIn("todavía instalándose", self.lab.usar("ver_modelos", self.lab.nuevo("¿Cómo va?")).texto)
        self.m.cancelar()
        self.hasta(lambda: not self.m.trabajando)

    def test_si_no_quiere_no_baja_nada(self):
        self.lab.respuesta = "no"
        self.bajar()
        self.assertFalse(self.lab.usar("instalar_modelo", nombre="gemma4").ok)
        self.assertEqual((self.bajadas, self.m._cola), ([], []))

    def test_uno_que_no_existe_lo_explica_sin_preguntar(self):
        r = self.lab.usar("instalar_modelo", nombre="inventado")
        self.assertIn("Parecidos: gemma4:12b", r.texto)
        self.assertEqual(self.lab.preguntas, [])

    def test_una_mision_espera_a_que_quede(self):
        self.bajar()
        t = Trabajo("Conseguí un modelo mejor y usalo", "mision")
        r = self.lab.usar("instalar_modelo", t, nombre="gemma4", para="principal")
        self.assertIn("quedó instalado", r.texto)
        self.assertEqual(self.lab.ajustes["modelos.principal"], "gemma4:12b")

    def test_buscar_cuenta_lo_que_falta(self):
        r = self.lab.usar("buscar_modelos", que="gemma")
        for x in ("gemma4:12b (Ollama)", "entra entero en la placa", "Hugging Face no contestó"):
            self.assertIn(x, r.texto)

    def test_cambia_de_modelo_solo_si_se_lo_piden(self):
        self.assertIn("no pidió cambiar", self.lab.usar("usar_modelo", self.lab.nuevo("¿Qué hora es?"), nombre="qwen3.5:2b").texto)
        r = self.lab.usar("usar_modelo", self.lab.nuevo("Usá el modelo chico"), nombre="qwen3.5:2b")
        self.assertIn("«usá qwen3.5:9b»", r.texto)
        self.assertEqual(self.lab.ajustes["modelos.principal"], "qwen3.5:2b")

    def test_quitar_pregunta(self):
        self.hay["gemma4:12b"] = 7 * G
        self.assertTrue(self.lab.usar("quitar_modelo", nombre="gemma").ok)
        self.assertIn("Modelo: gemma4:12b", self.lab.preguntas[-1]["vista"])
        self.assertEqual(self.quitados, ["gemma4:12b"])

    def test_desde_la_charla(self):
        self.bajar(trabada=True)
        self.lab.modelo.quedan[:] = [usa("instalar_modelo", nombre="gemma4"), "Estoy instalando gemma4:12b. Te aviso cuando esté."]
        t = self.lab.decir("Instalate el modelo gemma 4")
        self.assertEqual((t.estado, t.respuesta, self.m.lista()["cola"][0]["nombre"]), ("hecho", "Estoy instalando gemma4:12b. Te aviso cuando esté.", "gemma4:12b"))
        self.m.cancelar()
        self.hasta(lambda: not self.m.trabajando)


class Lento(ConModelos):
    """Si el modelo de ahora contesta despacio, lo dice una sola vez y ofrece uno más liviano."""

    def velocidades(self, modelo, *vels):
        for v in vels:
            self.lab.memoria.ejecutar(
                "INSERT INTO trabajos(pedido, origen, estado, creado, terminado, modelo, velocidad) "
                "VALUES ('x', 'charla', 'hecho', datetime('now', 'localtime'), datetime('now', 'localtime'), ?, ?)", modelo, v)

    def test_avisa_una_vez_y_ofrece_el_liviano(self):
        self.m.poner("modelos.principal", "qwen3.5:9b")
        self.velocidades("qwen3.5:9b", 3, 2.5, 4, 3)
        self.m._avisar_si_lento()
        self.assertIn("qwen3.5:2b", self.avisos()[-1])
        self.assertIn("lento", self.avisos()[-1].lower())
        cuantos = len(self.avisos())
        self.m._miro_lento = 0
        self.m._avisar_si_lento()
        self.assertEqual(len(self.avisos()), cuantos)  # no vuelve a insistir con el mismo modelo

    def test_no_avisa_si_contesta_rapido(self):
        self.m.poner("modelos.principal", "qwen3.5:9b")
        self.velocidades("qwen3.5:9b", 20, 25, 30, 22)
        self.m._avisar_si_lento()
        self.assertFalse(any("lento" in a.lower() for a in self.avisos()))

    def test_no_avisa_con_pocas_muestras(self):
        self.m.poner("modelos.principal", "qwen3.5:9b")
        self.velocidades("qwen3.5:9b", 2, 3)
        self.m._avisar_si_lento()
        self.assertFalse(self.avisos())


if __name__ == "__main__":
    unittest.main()
