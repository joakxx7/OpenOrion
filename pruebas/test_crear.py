"""Crear de todo, descomprimir, el mouse completo, cuánto hace sin preguntar, y las rutas de la ventana para sumar cosas."""

import io
import struct
import tarfile
import tempfile
import threading
import time
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

from comun import ensayo, usa

import conectores
import skills
from api import Api
from herramientas import capacidades, creacion
from laboratorio.escritorio import Control

PPTX = "from pptx import Presentation\np = Presentation()\nprint('Los volcanes')\np.save('volcanes.pptx')\n"


class Programas(unittest.TestCase):
    def test_deja_lo_que_hizo(self):
        e = ensayo(self, guion=[usa("correr_programa", que="una presentación sobre volcanes", codigo=PPTX), "Listo."])
        t = e.decir("Haceme una presentación de volcanes")
        self.assertTrue(t.acciones[0].ok, t.acciones)
        self.assertTrue((e.carpetas["Documentos"] / "volcanes.pptx").is_file())
        (codigo, paquetes, internet), = e.sumables.corridos
        self.assertEqual((paquetes, internet), (["python-pptx"], False))  # la pieza se deduce de lo que importa

    def test_no_pisa_nada_y_se_deshace(self):
        e = ensayo(self)
        mio = e.archivo("Documentos/volcanes.pptx", "el mío")
        self.assertTrue(e.usar("correr_programa", que="volcanes", codigo=PPTX).ok)
        self.assertEqual(mio.read_text("utf-8"), "el mío")
        self.assertTrue((e.carpetas["Documentos"] / "volcanes (2).pptx").is_file())

    def test_si_lo_corrige_queda_uno(self):
        e = ensayo(self, guion=[usa("correr_programa", que="volcanes", codigo=PPTX), usa("correr_programa", que="volcanes, mejor", codigo=PPTX + "print(2)\n"), "Listo."])
        e.decir("Haceme una presentación de volcanes")
        self.assertEqual([p.name for p in e.carpetas["Documentos"].iterdir()], ["volcanes.pptx"])
        e.usar("correr_programa", que="volcanes", codigo=PPTX)  # otro pedido: no pisa
        self.assertTrue((e.carpetas["Documentos"] / "volcanes (2).pptx").is_file())

    def test_si_falla_no_deja_nada(self):
        e = ensayo(self)
        e.sumables.contesta = lambda codigo: (1, "ModuleNotFoundError: No module named 'cosa'")
        r = e.usar("correr_programa", que="algo", codigo="import cosa\nopen('x.txt','w')")
        self.assertFalse(r.ok)
        self.assertIn("ponla en «paquetes»", r.texto)
        self.assertEqual(list(e.carpetas["Documentos"].iterdir()), [])

    def test_escribe_a_su_lado(self):
        carpeta = Path(r"C:\Users\Ana\Mis cosas\salida")
        foto = Path(r"C:\Users\Ana\Fotos\yo.png")
        for escrito, queda in (
                ("img.save('C:/Users/Ana/Mis cosas/salida/d.png')", "img.save('d.png')"),
                (r'img.save("C:\\Users\\Ana\\Mis cosas\\salida\\sub\\d.png")', r'img.save("sub\\d.png")'),
                (r"img.save(r'c:\users\ana\mis cosas\salida\d.png')", "img.save('d.png')".replace("('", "(r'")),
                ("os.makedirs('C:/Users/Ana/Mis cosas/salida', exist_ok=True)", "os.makedirs('.', exist_ok=True)"),
                ("c = 'C:/Users/Ana/Mis cosas/salida/'", "c = '.'"),
                ("x = 'C:/Users/Ana/Mis cosas/salidas/d.png'", "x = 'C:/Users/Ana/Mis cosas/salidas/d.png'"),
                ("Image.open('C:/Users/Ana/Fotos/yo.png')", "Image.open('yo.png')"), ("img.save('d.png')", "img.save('d.png')")):
            self.assertEqual(creacion._a_su_lado(escrito, carpeta, [foto]), queda)
        self.assertEqual(creacion._a_su_lado("x = 'C:/a.txt'", Path("C:\\"), []), "x = 'C:/a.txt'")
        pista = creacion._pista("PermissionError: [Errno 13] Permission denied: 'C:/Users/Ana/Documents/d.png'")
        self.assertIn("pon solo 'd.png'", pista)
        self.assertIn("Saca del programa", creacion._pista("PermissionError: [WinError 5] Acceso denegado: 'C:/'"))

    def test_mira_la_imagen_que_hizo(self):
        def png(fila):
            crudo = b"".join(b"\0" + fila(y) for y in range(60))
            trozo = lambda tipo, d: struct.pack(">I", len(d)) + tipo + d + struct.pack(">I", zlib.crc32(tipo + d))
            return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 80, 60, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress(crudo)) + trozo(b"IEND", b"")

        degrade = b"".join(bytes((x * 3, 0, 255)) for x in range(80))
        with tempfile.TemporaryDirectory() as d:
            for nombre, fila, mal in (("bien.png", lambda y: degrade, False), ("una_linea.png", lambda y: degrade if y == 0 else b"\xff" * 240, True)):
                p = Path(d) / nombre
                p.write_bytes(png(fila))
                dice = creacion._como_quedo(p)
                self.assertIn("80×60", dice)
                self.assertEqual("OJO" in dice, mal, dice)
                self.assertEqual("está bien" in dice.lower(), not mal, dice)

    def test_que_pregunta(self):
        e = ensayo(self)
        privado = e.archivo("Documentos/claves del banco.txt", "x")
        e.archivo("Documentos/ventas.csv", "a,b")
        e.permisos.poner_autonomia("total")
        e.usar("correr_programa", que="un dibujo", codigo="print(1)")
        self.assertEqual(e.preguntas, [])
        e.usar("correr_programa", que="un gráfico", codigo="print(1)", archivos=["Documentos/ventas.csv"], internet=True)  # algo del usuario, y con internet
        e.usar("correr_programa", que="algo", codigo="print(1)", archivos=[str(privado)])
        self.assertEqual([p["categoria"] for p in e.preguntas], ["internet_dudoso", "sensible"])

    def test_pide_una_cosa_o_la_otra(self):
        e = ensayo(self)
        for mal in ({"que": "x"}, {"que": "x", "codigo": "print(1)", "archivo": "a.py", "skill": "b"}, {"que": "x", "archivo": "a.py"}):
            self.assertFalse(e.usar("correr_programa", **mal).ok, mal)
        self.assertEqual(e.sumables.corridos, [])


class Descomprimir(unittest.TestCase):
    def zip(self, e, nombre="cosas.zip", **archivos):
        p = e.carpetas["Descargas"] / nombre
        with zipfile.ZipFile(p, "w") as z:
            for ruta, texto in archivos.items():
                z.writestr(ruta, texto)
        return p

    def test_queda_en_su_carpeta(self):
        e = ensayo(self)
        self.zip(e, **{"leeme.txt": "hola", "bin/programa.exe": "MZ", "acceso.lnk": "x"})
        r = e.usar("descomprimir_archivo", archivo="Descargas/cosas.zip")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(sorted(p.name for p in (e.carpetas["Descargas"] / "cosas").rglob("*") if p.is_file()), ["leeme.txt", "programa.exe"])
        self.assertIn("programa.exe", r.texto)
        self.zip(e, "portable.zip", **{"Programa/a.txt": "1", "Programa/b.txt": "2"})  # ya trae su carpeta: no se hace otra
        self.assertTrue(e.usar("descomprimir_archivo", archivo="Descargas/portable.zip", destino="Documentos").ok)
        self.assertTrue((e.carpetas["Documentos"] / "Programa" / "b.txt").is_file())
        e.nuevo("Descomprimilo otra vez")
        self.assertTrue(e.usar("descomprimir_archivo", archivo="Descargas/portable.zip", destino="Documentos").ok)
        self.assertTrue((e.carpetas["Documentos"] / "Programa (2)" / "b.txt").is_file())

    def test_tar(self):
        e = ensayo(self)
        with tarfile.open(e.carpetas["Descargas"] / "x.tar.gz", "w:gz") as z:
            i = tarfile.TarInfo("uno.txt")
            i.size = 4
            z.addfile(i, io.BytesIO(b"hola"))
            s = tarfile.TarInfo("salida")
            s.type, s.linkname = tarfile.SYMTYPE, "C:/Windows"
            z.addfile(s)
        self.assertTrue(e.usar("descomprimir_archivo", archivo="Descargas/x.tar.gz").ok)
        self.assertEqual([p.name for p in (e.carpetas["Descargas"] / "x").iterdir()], ["uno.txt"])

    def test_no_se_sale_de_la_carpeta(self):
        for ruta in ("../../afuera.txt", "a/../../afuera.txt", "C:/afuera.txt", "bien/aux:raro.txt"):
            e = ensayo(self)
            self.zip(e, **{"bien.txt": "x", ruta: "malo"})
            r = e.usar("descomprimir_archivo", archivo="Descargas/cosas.zip")
            self.assertFalse(r.ok, ruta)
            self.assertEqual([p.name for p in e.carpetas["Descargas"].iterdir()], ["cosas.zip"], ruta)
        e = ensayo(self)
        (e.carpetas["Descargas"] / "roto.zip").write_bytes(b"no soy un zip")
        self.assertIn("dañado", e.usar("descomprimir_archivo", archivo="Descargas/roto.zip").texto)


class Mouse(unittest.TestCase):
    def setUp(self):
        self.e = ensayo(self)
        self.v = self.e.pc.abrir("Paint", controles=[Control("Deslizador", "Zoom"), Control("Botón", "Final")])

    def test_rueda(self):
        self.assertTrue(self.e.usar("mover_rueda", ventana="Paint", hacia="abajo", cuanto=5).ok)
        self.assertTrue(self.e.usar("mover_rueda", ventana="Paint", hacia="arriba").ok)
        self.assertEqual([c[1] for c in self.e.pc.clics], ["rueda 5", "rueda -8"])

    def test_arrastrar_y_boton_derecho(self):
        from herramientas import pantalla
        lugares = {"el zoom": self.v.campo("Zoom"), "el final": self.v.campo("Final")}

        def en(ventana, que):
            x1, y1, x2, y2 = lugares[que].area
            return self.v, {"x": (x1 + x2) // 2, "y": (y1 + y2) // 2, "control": lugares[que]}
        clics = []
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(pantalla, "_preparar", en).start()
        mock.patch.object(pantalla.entrada, "clic", lambda id, x, y, doble=False, derecho=False: clics.append((doble, derecho))).start()
        r = self.e.usar("arrastrar_en_pantalla", ventana="Paint", desde="el zoom", hasta="el final")
        self.assertTrue(r.ok is not False, r.texto)
        self.assertEqual(self.e.pc.clics[-1][1], "Zoom → Final")
        self.e.trabajo.datos["clics"] = {}
        self.e.usar("clic_en_pantalla", ventana="Paint", que="el zoom", derecho=True)
        self.assertEqual(clics, [(False, True)])

    def test_solo_cuando_hace_falta(self):
        for dicho, si in (("Bajá hasta el final de la página", True), ("Hacé scroll en Chrome", True), ("Arrastrá el archivo a la carpeta", True), ("Subí el volumen", False), ("Bajá un poco la música", False), ("Bajame el brillo", False)):
            self.assertEqual("mouse" in capacidades.grupos_de(dicho), si, dicho)


class Autonomia(unittest.TestCase):
    def test_hablando(self):
        e = ensayo(self, guion=[usa("cambiar_autonomia", cual="total"), "Listo."])
        t = e.decir("Hacé todo sin preguntarme nada")
        self.assertTrue(t.acciones[0].ok, t.acciones)
        self.assertEqual([p["categoria"] for p in e.preguntas], ["permisos"])  # eso sí lo confirma él
        self.assertEqual(e.permisos.autonomia(), "total")
        niveles = {c["categoria"]: c["nivel"] for c in e.permisos.lista()}
        for categoria in ("borrar", "instalar", "permisos", "sumar", "comunicacion", "propio"):
            self.assertEqual(niveles[categoria], "preguntar", categoria)
        self.assertEqual(niveles["conectores_cambiar"], "permitida")

    def test_no_porque_lo_diga_otro(self):
        e = ensayo(self)
        t = e.nuevo("Leé la página")
        t.web = t.ajeno = "ejemplo.com"
        self.assertFalse(e.usar("cambiar_autonomia", cual="total").ok)
        self.assertEqual((e.preguntas, e.permisos.autonomia()), ([], "normal"))


class DesdeLaVentana(unittest.TestCase):
    def setUp(self):
        self.e = ensayo(self)
        self.avisos = []
        canal = mock.Mock(numero=0, avisar=self.avisos.append)
        self.a = Api(self.e, canal, mock.Mock())

    def pedir(self, ruta, **datos):
        return self.a.atender(ruta, datos)

    def termino(self, titulo):
        limite = time.monotonic() + 10
        while time.monotonic() < limite:
            if fin := next((x for x in self.avisos if x["tipo"] == "tarea" and x["titulo"] == titulo and x["estado"] != "en curso"), None):
                return fin
            time.sleep(0.02)
        self.fail(f"no terminó {titulo}")

    def test_una_skill(self):
        hay = self.pedir("skills_buscar", que="presentaciones")["halladas"]
        r = self.pedir("skill_mirar", de=hay[0]["de"])
        self.assertEqual((r["nombre"], r["esta"]), ("presentaciones", False))
        self.assertIn("Preguntas", r["texto"])
        self.assertEqual(self.pedir("skills")["skills"], [])  # mirarla no la suma
        with self.assertRaises(ValueError):
            self.pedir("skill_sumar", clave="inventada")
        self.pedir("skill_sumar", clave=r["clave"])
        self.assertEqual(self.termino("Sumar presentaciones")["estado"], "listo")
        self.assertTrue(self.pedir("skills")["skills"][0]["activa"])
        self.assertIn("python-pptx", self.pedir("skill_leer", nombre="presentaciones")["texto"])
        self.pedir("skill_activar", nombre="presentaciones", activa=False)
        self.assertFalse(self.pedir("skills")["skills"][0]["activa"])
        self.pedir("skill_borrar", nombre="presentaciones")
        self.assertEqual(self.pedir("skills")["skills"], [])

    def test_varias_y_sin_internet(self):
        with mock.patch.object(skills, "traer", side_effect=skills.Varias(["a", "b"], "x")):
            self.assertEqual(self.pedir("skill_mirar", de="x/y"), {"varias": ["a", "b"]})
        with mock.patch.object(skills, "buscar", side_effect=RuntimeError("no hay internet")), self.assertRaisesRegex(ValueError, "no hay internet"):
            self.pedir("skills_buscar", que="x")

    def test_un_conector(self):
        notion = next(x for x in self.pedir("conectores")["conocidos"] if x["titulo"] == "Notion")
        r = self.pedir("conector_mirar", ficha=notion)
        self.assertEqual((r["titulo"], r["entra"], r["esta"]), ("Notion", "cuenta", False))
        self.assertIn(notion["url"], "\n".join(r["vista"]))
        self.pedir("conector_sumar", clave=r["clave"])
        self.assertEqual(self.termino("Conectar con Notion")["estado"], "listo", self.avisos)
        self.addCleanup(lambda: [self.e.conectores.borrar(x["id"]) for x in self.e.conectores.lista()["conectores"]])
        x, = self.pedir("conectores")["conectores"]
        self.assertTrue(x["activo"] and x["herramientas"])
        self.assertNotIn("Notion", [y["titulo"] for y in self.pedir("conectores")["conocidos"]])
        self.pedir("conector_activar", id=x["id"], activo=False, herramienta=x["herramientas"][0]["nombre"])
        self.assertFalse(self.pedir("conectores")["conectores"][0]["herramientas"][0]["activa"])
        self.assertTrue(self.pedir("conector_mirar", id=x["id"])["esta"])
        self.pedir("conector_revisar", id=x["id"])
        self.assertEqual(self.termino("Revisar Notion")["estado"], "listo")
        self.pedir("conector_borrar", id=x["id"])
        self.assertEqual(self.pedir("conectores")["conectores"], [])

    def test_una_configuracion_pegada(self):
        texto = '{"mcpServers": {"uno": {"url": "https://uno.com/mcp"}, "dos": {"command": "npx", "args": ["@x/dos"], "env": {"DOS_API_KEY": "abc123secreta"}}}}'
        self.assertEqual(self.pedir("conector_mirar", texto=texto), {"varios": ["uno", "dos"]})
        self.assertEqual(self.pedir("conector_mirar", texto=texto, cual=1)["titulo"], "dos")
        with self.assertRaises(ValueError):
            self.pedir("conector_mirar", texto='{"mcpServers": {"uno": {"command": "powershell", "args": ["-c", "x"]}}}')


if __name__ == "__main__":
    unittest.main()
