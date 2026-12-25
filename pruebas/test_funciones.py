"""Pasar archivos de un formato a otro, documentos enteros, gráficos, imágenes, cumpleaños, proyectos con plazos y pausas."""

import base64
import csv
import io
import json
import re
import sys
import unittest
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).parent))

from comun import CarpetaDePrueba, Laboratorio, usa

from cerebro.bienestar import Bienestar, en_horas
from fechas import interpretar, siguiente
from herramientas import conversion, graficos
from windows import documentos, imagenes, medios, oficina

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ' \
     'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
_ROJO = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def de_word(ruta, cuerpo, **partes):
    with zipfile.ZipFile(ruta, "x") as z:
        z.writestr("word/document.xml", f"<w:document {_W}><w:body>{cuerpo}</w:body></w:document>")
        for nombre, crudo in partes.items():
            z.writestr(nombre.replace("__", "/").replace("_punto_", "."), crudo)


class Oficina(unittest.TestCase):
    def setUp(self):
        self.abierta = CarpetaDePrueba()
        self.d = self.abierta.__enter__()
        self.addCleanup(self.abierta.__exit__)

    def test_un_excel_de_ida_y_vuelta(self):
        p = self.d / "ventas.xlsx"
        filas = [["Mes", "Ventas", "Código"], ["Enero", 1200, "007"], ["Febrero", 1350.5, "=1+1"], ["", "", "solo & <esto>"]]
        with mock.patch.object(oficina, "decimal", return_value=","):
            oficina.crear_excel(p, [("Ventas: 2026", filas), ("Ventas: 2026", [["una"]])])
        self.assertEqual(oficina.hojas(p), [("Ventas  2026", filas), ("Ventas  2026 2", [["una"]])])
        with zipfile.ZipFile(p) as z:
            hoja = z.read("xl/worksheets/sheet1.xml").decode()
            for n in z.namelist():
                ElementTree.fromstring(z.read(n))
        self.assertNotIn("<f>", hoja)  # nada de lo que traiga se vuelve una fórmula
        self.assertIn('B2"><v>1200</v>', hoja)

    def test_los_numeros_escritos_como_aca(self):
        for texto, coma, espera in (("1.234,5", True, 1234.5), ("1,234.5", False, 1234.5), ("12,5", True, 12.5), ("0800", True, "0800"), ("1.234", True, 1234),
                                    ("12.5", True, "12.5"), ("14/3/2026", True, "14/3/2026"), ("1234567890123456", True, "1234567890123456"), ("-3", True, -3)):
            self.assertEqual(oficina._si_es_numero(texto, coma), espera, texto)
        self.assertTrue(oficina._usa_coma([["12,5"], ["3"]]))
        self.assertFalse(oficina._usa_coma([["12.5"], ["3"]]))

    def test_fechas_y_tipos_de_un_excel(self):
        p, n = self.d / "f.xlsx", "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        with zipfile.ZipFile(p, "x") as z:
            z.writestr("xl/workbook.xml", f'<workbook xmlns="{n}" xmlns:r="x"><sheets><sheet name="Uno" r:id="r5"/></sheets></workbook>')
            z.writestr("xl/_rels/workbook.xml.rels", '<Relationships><Relationship Id="r5" Target="worksheets/hoja.xml"/></Relationships>')
            z.writestr("xl/styles.xml", f'<styleSheet xmlns="{n}"><numFmts><numFmt numFmtId="170" formatCode="dd\\-mm hh:mm"/><numFmt numFmtId="171" formatCode="&quot;dias&quot; 0"/></numFmts>'
                                        '<cellXfs><xf numFmtId="0"/><xf numFmtId="14"/><xf numFmtId="170"/><xf numFmtId="171"/><xf numFmtId="20"/></cellXfs></styleSheet>')
            z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{n}"><si><t>Hola</t></si></sst>')
            z.writestr("xl/worksheets/hoja.xml", f'<worksheet xmlns="{n}"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" s="1"><v>46095</v></c><c r="D1" s="2"><v>46095.75</v></c>'
                                                 '<c r="E1" s="3"><v>12</v></c><c r="F1" t="b"><v>1</v></c><c r="G1" s="4"><v>0.5</v></c><c r="H1"><v>0.30000000000000004</v></c></row></sheetData></worksheet>')
        self.assertEqual(oficina.hojas(p), [("Uno", [["Hola", "", "14/03/2026", "14/03/2026 18:00", 12, "VERDADERO", "12:00", 0.3]])])
        self.assertEqual(documentos.leer(p), "Hoja «Uno»:\nA1=Hola | C1=14/03/2026 | D1=14/03/2026 18:00 | E1=12 | F1=VERDADERO | G1=12:00 | H1=0.3")

    def test_un_word_conserva_su_forma(self):
        p = self.d / "a.docx"
        negrita = '<w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Importante &amp; urgente</w:t></w:r><w:r><w:t xml:space="preserve"> y sigue</w:t></w:r></w:p>'
        item = '<w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="3"/></w:numPr></w:pPr><w:r><w:t>{}</w:t></w:r></w:p>'
        de_word(p, '<w:p><w:pPr><w:pStyle w:val="Ttulo1"/></w:pPr><w:r><w:t>Título</w:t></w:r></w:p>' + negrita + item.format("uno") + item.format("dos")
                + '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>celda</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><w:del><w:r><w:delText>borrado</w:delText></w:r></w:del>'
                  '<w:r><w:drawing><a:blip r:embed="r9"/></w:drawing></w:r></w:p>',
                word__styles_punto_xml=f'<w:styles {_W}><w:style w:styleId="Ttulo1"><w:name w:val="heading 1"/></w:style></w:styles>',
                word__numbering_punto_xml=f'<w:numbering {_W}><w:abstractNum w:abstractNumId="1"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>'
                                          '</w:abstractNum><w:num w:numId="3"><w:abstractNumId w:val="1"/></w:num></w:numbering>',
                word___rels__document_punto_xml_punto_rels='<Relationships><Relationship Id="r9" Target="media/f.png"/></Relationships>', word__media__f_punto_png=b"foto")
        html = oficina.word_en_html(p)
        for parte in ("<h1>Título</h1>", "<strong>Importante &amp; urgente</strong> y sigue", "1. uno", "2. dos", "<td", "celda", 'src="data:image/png;base64,Zm90bw=="'):
            self.assertIn(parte, html)
        self.assertNotIn("borrado", html)

    def test_uno_roto_se_explica(self):
        (self.d / "x.xlsx").write_bytes(b"no es un excel")
        (self.d / "x.docx").write_bytes(b"no es un word")
        for hacer in (lambda: oficina.hojas(self.d / "x.xlsx"), lambda: oficina.word_en_html(self.d / "x.docx")):
            with self.assertRaisesRegex(ValueError, "dañado o tiene contraseña"):
                hacer()

    def test_una_de_libreoffice(self):
        p, n = self.d / "a.ods", 'xmlns:t="urn:table" xmlns:o="urn:office" xmlns:x="urn:text"'
        with zipfile.ZipFile(p, "x") as z:
            z.writestr("content.xml", f'<o:doc {n}><t:table t:name="Gastos"><t:table-row><t:table-cell o:value-type="string"><x:p>Luz</x:p></t:table-cell>'
                                      '<t:table-cell o:value-type="float" o:value="1500.5"><x:p>1.500,50</x:p></t:table-cell><t:table-cell o:value-type="date" o:date-value="2026-03-14"><x:p>x</x:p></t:table-cell>'
                                      '<t:table-cell t:number-columns-repeated="1000"/></t:table-row><t:table-row t:number-rows-repeated="1000000"><t:table-cell/></t:table-row></t:table></o:doc>')
        self.assertEqual(oficina.hojas(p), [("Gastos", [["Luz", 1500.5, "14/03/2026"]])])


class Convertir(unittest.TestCase):
    """Con el navegador y el conversor de Windows de verdad: es lo que dice si el archivo sirve."""

    @classmethod
    def setUpClass(cls):
        cls.lab = Laboratorio()

    @classmethod
    def tearDownClass(cls):
        cls.lab.navegador.cerrar()

    def setUp(self):
        self.abierta = CarpetaDePrueba()
        self.d = self.abierta.__enter__()
        self.addCleanup(self.abierta.__exit__)
        self.lab.nuevo("Convertí mis archivos")

    def no_sale(self, dice, formato, nombre):
        r = self.lab.usar("convertir_archivos", archivos=[str(self.d / nombre)], formato=formato)
        self.assertRegex(r.texto, f"^Error: .*(?:{dice})")

    def pasar(self, formato, *nombres):
        r = self.lab.usar("convertir_archivos", archivos=[str(self.d / n) for n in nombres], formato=formato)
        self.assertTrue(r.comprobado, r.texto)
        return r

    def test_a_pdf_y_de_vuelta(self):
        (self.d / "carta.md").write_text("# Hola\n\nEsto es una **prueba** con ñ y tildes: camión.\n\n- uno\n- dos", "utf-8")
        documentos.crear(self.d / "nota.docx", "# Informe\nEl total fue de 1500 pesos")
        (self.d / "web.html").write_text("<h1>Mi página</h1><p>Texto propio</p><script>document.body.innerHTML = 'cambiado'</script><img src='https://example.com/x.png'>", "utf-8")
        self.pasar("pdf", "carta.md", "nota.docx", "web.html")
        for nombre, dice in (("carta", "camión"), ("nota", "1500 pesos"), ("web", "Texto propio")):
            self.assertIn(dice, documentos.leer(self.d / f"{nombre}.pdf"))
        self.assertNotIn("cambiado", documentos.leer(self.d / "web.pdf"))
        self.pasar("txt", "nota.pdf")
        self.assertIn("El total fue de 1500 pesos", (self.d / "nota.txt").read_text("utf-8"))
        self.pasar("png", "carta.pdf")
        self.assertEqual(imagenes.medidas(self.d / "carta.png")[0], 1600)

    def test_imagenes(self):
        rojo = self.d / "rojo.png"
        rojo.write_bytes(base64.b64decode(_ROJO))
        (self.d / "dibujo.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20" width="40" height="20"><circle cx="20" cy="10" r="8" fill="blue"/></svg>')
        self.pasar("png", "dibujo.svg")
        self.assertEqual(imagenes.medidas(self.d / "dibujo.png"), (1600, 800))  # un dibujo se agranda sin perder nada
        self.pasar("webp", "dibujo.png")
        self.pasar("jpg", "dibujo.webp")
        self.assertEqual(imagenes.medidas(self.d / "dibujo.jpg"), (1600, 800))
        r = self.pasar("pdf", "rojo.png", "dibujo.png")
        self.assertEqual(len(list(self.d.glob("*.pdf"))), 1, r.texto)
        (self.d / "roto.webp").write_bytes(b"RIFFnada")
        self.no_sale("dañada", "png", "roto.webp")

    def test_lo_que_se_imprime_no_sale_a_internet(self):
        with self.lab.navegador.hoja("<p>hola</p>") as p:
            self.assertRegex(p.js("fetch('https://example.com', {mode: 'no-cors'}).then(r => 'salió', String)"), "TypeError")
        with self.lab.navegador.hoja("<p>hola</p><script>document.body.textContent = 'corrió'</script>", ajena=True) as p:
            self.assertEqual(p.js("document.body.innerText").strip(), "hola")

    def test_tablas(self):
        with mock.patch.object(oficina, "_regional", side_effect={0xC: ";", 0xE: ","}.get):
            (self.d / "gastos.csv").write_text("Mes;Monto\nEnero;1.234,50\nFebrero;300\n", "utf-8-sig")
            self.pasar("xlsx", "gastos.csv")
            self.assertEqual(oficina.hojas(self.d / "gastos.xlsx"), [("gastos", [["Mes", "Monto"], ["Enero", 1234.5], ["Febrero", 300]])])
            self.pasar("json", "gastos.xlsx")
            self.assertEqual(json.loads((self.d / "gastos.json").read_text("utf-8")), [{"Mes": "Enero", "Monto": 1234.5}, {"Mes": "Febrero", "Monto": 300}])
            self.pasar("csv", "gastos.json")
            self.assertEqual(list(csv.reader(io.StringIO((self.d / "gastos (2).csv").read_text("utf-8-sig")), delimiter=";")), [["Mes", "Monto"], ["Enero", "1234,5"], ["Febrero", "300"]])
            oficina.crear_excel(self.d / "dos.xlsx", [("A/B", [["x"]]), ("Otra", [["y"]])])
            self.pasar("csv", "dos.xlsx")
            self.assertEqual(sorted(p.name for p in self.d.glob("dos - *.csv")), ["dos - A B.csv", "dos - Otra.csv"])
            self.pasar("pdf", "gastos.xlsx")
            self.assertIn("1234,5", documentos.leer(self.d / "gastos.pdf"))

    def test_sonido(self):
        import math
        import struct
        import wave
        with wave.open(str(self.d / "tono.wav"), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(44100)
            f.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(n / 16))) for n in range(44100)))
        self.pasar("mp3", "tono.wav")
        self.assertGreater((self.d / "tono.mp3").stat().st_size, 4000)
        self.no_sale("no sé pasar un wav a mp4", "mp4", "tono.wav")
        (self.d / "falso.mp3").write_bytes(b"esto no es musica" * 100)
        self.no_sale("Windows no pudo|códec|no se puede convertir", "wav", "falso.mp3")
        self.assertFalse((self.d / "falso.wav").exists())

    def test_si_uno_falla_los_demas_salen_y_se_cuenta(self):
        (self.d / "a.txt").write_text("hola", "utf-8")
        (self.d / "b.png").write_bytes(b"no es una imagen")
        r = self.lab.usar("convertir_archivos", archivos=[str(self.d / "a.txt"), str(self.d / "b.png")], formato="docx")
        self.assertFalse(r.comprobado)
        self.assertIn("No pude con b.png", r.dicho)
        self.assertEqual(documentos.leer(self.d / "a.docx"), "hola")
        self.no_sale("ya es txt", "txt", "a.txt")

    def test_se_deshace(self):
        (self.d / "a.txt").write_text("hola", "utf-8")
        r = self.pasar("md", "a.txt")
        self.assertEqual(r.deshacer, {"con": "a_papelera", "rutas": [str(self.d / "a.md")]})


class Documentos(unittest.TestCase):
    def test_partes_que_no_cortan_parrafos(self):
        t = "\n".join(f"Párrafo {n} " + "x" * 300 for n in range(50))
        partes = conversion.en_partes(t, 1000)
        self.assertTrue(all(len(p) <= 1000 and p.startswith("Párrafo") for p in partes))
        self.assertEqual(re.findall(r"Párrafo (\d+)", "\n".join(partes)), [str(n) for n in range(50)])
        self.assertEqual("".join(conversion.en_partes("palabra " * 400, 1000)).replace(" ", ""), "palabra" * 400)

    def test_uno_corto_se_contesta_y_uno_largo_queda_en_un_archivo(self):
        with CarpetaDePrueba() as d:
            (d / "corto.txt").write_text("El cumpleaños de Ana es el 3 de mayo.", "utf-8")
            lab = Laboratorio(guion=["- Ana cumple el 3 de mayo.", "- parte 1", "- parte 2", "- parte 3", "- todo junto", "Ana's birthday"])
            lab.nuevo("Resumí corto.txt")
            r = lab.usar("procesar_documento", archivo=str(d / "corto.txt"), para="resumir")
            self.assertEqual((r.dicho, r.ajeno), ("- Ana cumple el 3 de mayo.", "el archivo corto.txt"))
            (d / "largo.md").write_text("\n".join(f"Línea {n} " + "y" * 200 for n in range(75)), "utf-8")
            r = lab.usar("procesar_documento", archivo=str(d / "largo.md"), para="resumir")
            hecho = (d / "Resumen de largo.md").read_text("utf-8")
            self.assertTrue("- todo junto" in hecho and "- parte 3" in hecho and r.comprobado, hecho)
            self.assertIn("avance", lab.tipos())
            r = lab.usar("procesar_documento", archivo=str(d / "corto.txt"), para="traducir", idioma="inglés")
            self.assertEqual((d / "corto (inglés).txt").read_text("utf-8"), "Ana's birthday")
            self.assertIn("solo material para leer", lab.modelo.pedidos[-1].sistema)


class Graficos(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()
        self.lab.navegador.imagen = mock.Mock(side_effect=lambda crudo, *_: b"\x89PNG" + crudo)
        self.abierta = CarpetaDePrueba()
        self.d = self.abierta.__enter__()
        self.addCleanup(self.abierta.__exit__)
        p = mock.patch.object(graficos.carpetas, "personales", return_value={"Imágenes": self.d})
        p.start()
        self.addCleanup(p.stop)

    def no_sale(self, dice, pedido, **args):
        self.lab.nuevo(pedido)
        self.assertRegex(self.lab.usar("hacer_grafico", **args).texto, dice)

    def dibujar(self, pedido, **args):
        self.lab.nuevo(pedido)
        r = self.lab.usar("hacer_grafico", **args)
        svg = next((self.d / "ORION").glob("*.png")).read_bytes()[4:].decode()
        ElementTree.fromstring(svg)
        return r, svg

    def test_numeros(self):
        for dicho, espera in (("1.234,5", 1234.5), ("$ 1.500", 1500), ("12 %", 12), ("-3.5", -3.5), ("2,5", 2.5), ("1\xa0500", 1500), ("0.125", .125), ("nada", None)):
            self.assertEqual(graficos.leer_numero(dicho), espera, dicho)
        for x, espera in ((12.34, "12,34"), (1500000, "1.500.000"), (-3, "-3"), (1234, "1.234"), (1234.5, "1.234,5"), (.5, "0,5"), (100, "100"), (.00123, "0,0012"), (0, "0")):
            self.assertEqual(graficos.en_numero(x), espera)

    def test_uno_de_barras(self):
        r, svg = self.dibujar("Hacé un gráfico: enero 120, febrero 90, marzo 150", titulo="Ventas <2026>", datos=["Enero: 120", "Febrero: 90", "Marzo: 150"], tipo="barras", unidad="pesos")
        self.assertTrue(r.comprobado)
        self.assertEqual(svg.count("<path"), 3)
        self.assertTrue(all(x in svg for x in ("Ventas &lt;2026&gt;", "Febrero", ">150<", "En pesos")), svg)
        self.assertNotIn("{", svg)
        e = next(e for e in self.lab.eventos if e["tipo"] == "imagen")
        self.assertTrue(e["datos"].startswith("data:image/svg+xml;base64,") and e["ruta"].endswith("Ventas 2026.png"), e)

    def test_no_dibuja_numeros_inventados(self):
        self.no_sale("no los dijo el usuario", "Hacé un gráfico de la población de las provincias", titulo="Población", datos=["Buenos Aires: 17,5", "Córdoba: 3,9"], tipo="barras")
        self.assertFalse((self.d / "ORION").exists())
        _, svg = self.dibujar("Mostrame un gráfico de ejemplo", titulo="Ejemplo", datos=["A: 1", "B: 2"], tipo="lineas")
        self.assertIn("Datos inventados, de ejemplo", svg)

    def test_series_y_torta(self):
        _, svg = self.dibujar("Compará ventas y gastos: 10 y 5, 12 y 7", titulo="Dos", datos=["Ene: 10; 5", "Feb: 12; 7"], tipo="lineas", series=["Ventas", "Gastos"])
        self.assertEqual((svg.count("<polyline"), svg.count("Ventas")), (2, 2))
        self.no_sale("misma cantidad", "10 y 5, 12", titulo="Dos", datos=["Ene: 10; 5", "Feb: 12"], tipo="barras")
        self.no_sale("una sola serie", "10 5 12 7", titulo="Dos", datos=["Ene: 10; 5", "Feb: 12; 7"], tipo="torta", series=["a", "b"])
        partes = graficos._torta([(f"p{n}", [v]) for n, v in enumerate((50, 20, 10, 8, 6, 4, 2))], "", 80)
        self.assertEqual(sum("<path" in p for p in partes), 6)
        self.assertTrue(any("Otros" in p for p in partes))

    def test_diagrama_con_vuelta(self):
        self.lab.nuevo("Hacé un diagrama del pedido")
        r = self.lab.usar("hacer_diagrama", titulo="Pedido", conexiones=["Recibir pedido -> ¿Hay stock?", "¿Hay stock? -> Enviar: sí", "¿Hay stock? -> Avisar: no", "Avisar -> Recibir pedido"])
        svg = next((self.d / "ORION").glob("*.png")).read_bytes()[4:].decode()
        ElementTree.fromstring(svg)
        self.assertEqual((svg.count("<rect"), svg.count("marker-end"), svg.count("stroke-dasharray")), (5, 4, 1), r.texto)
        self.assertIn("no entiendo «Recibir»", self.lab.usar("hacer_diagrama", titulo="Pedido", conexiones=["Recibir"]).texto)

    def test_sin_edge_queda_el_dibujo(self):
        self.lab.navegador.imagen = mock.Mock(side_effect=RuntimeError("falta Edge"))
        self.lab.nuevo("Un gráfico: a 1, b 2")
        self.lab.usar("hacer_grafico", titulo="Sin Edge", datos=["a: 1", "b: 2"], tipo="torta")
        self.assertTrue((self.d / "ORION" / "Sin Edge.svg").exists())


class Imagenes(unittest.TestCase):
    def test_en_internet(self):
        from web import fotos
        lab = Laboratorio()
        lab.nuevo("Buscame imágenes de un puma")
        f = fotos.Foto("Puma", "Ana", "CC BY 4.0", "https://ejemplo.org/puma", "https://ejemplo.org/chica.jpg")
        with mock.patch.object(fotos, "buscar", return_value=[f]) as buscar, mock.patch.object(fotos, "miniaturas", return_value=[(f, b"foto", "image/jpeg")]):
            r = lab.usar("buscar_imagenes", que="un puma", en_ingles="puma")
        buscar.assert_called_once_with("puma", 8, mock.ANY)
        e = next(e for e in lab.eventos if e["tipo"] == "imagen")
        self.assertEqual((e["titulo"], e["url"], e["nota"], r.publico), ("Puma", "https://ejemplo.org/puma", "Ana · CC BY 4.0", True))

    def test_entre_las_de_la_pc(self):
        """El modelo elige de la lámina y después confirma cada una de cerca: la que no era, no se muestra."""
        with CarpetaDePrueba() as d:
            for n in range(3):
                (d / f"IMG_{n}.png").write_bytes(base64.b64decode(_ROJO))
            vistas = [{"numeros": [1, 3, 9]}, {"se_ve": "un perro", "es": True}, {"se_ve": "una pared", "es": False}]
            lab = Laboratorio(guion=vistas)
            lab.nuevo("Buscá la foto del perro")
            hoja = mock.MagicMock()
            hoja.return_value.__enter__.return_value.foto.return_value = b"\x89PNG lamina"
            lab.navegador.hoja = hoja
            r = lab.usar("buscar_imagenes", que="un perro", donde=str(d))
            self.assertEqual(sum(e["tipo"] == "imagen" for e in lab.eventos), 1, r.texto)
            self.assertIn("un perro", r.texto)
            self.assertEqual(hoja.call_args[0][0].count("<img"), 3)


class Fechas(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()

    def avisos(self, ahora):
        antes = len(self.lab.eventos)
        self.lab.programador.fechas(ahora)
        return [e["texto"] for e in list(self.lab.eventos)[antes:] if e["tipo"] == "recordatorio"]

    def test_como_se_dicen(self):
        ahora = datetime(2026, 12, 23, 10, 0)
        for dicho, espera in {"14/3": "2027-03-14 09:00", "el 14/3/2028 a las 18": "2028-03-14 18:00", "el 28 a las 9": "2026-12-28 09:00", "el 14": "2027-01-14 09:00",
                              "el jueves 7": "2027-01-07 09:00", "primero de mayo": "2027-05-01 09:00", "el jueves 20:30": "2026-12-24 20:30", "el viernes a las 8": "2026-12-25 08:00",
                              "29 de febrero": "2027-02-28 09:00", "a las 22": "2026-12-23 22:00", "el 31": "2026-12-31 09:00"}.items():
            self.assertEqual(f"{interpretar(dicho, ahora):%Y-%m-%d %H:%M}", espera, dicho)
        self.assertEqual(f"{interpretar('14 de marzo de 1990', ahora, 'anual'):%Y-%m-%d}", "2027-03-14")
        for dicho, espera in (("05-03", "2027-03-05 09:00"), ("5/3 18:30", "2027-03-05 18:30"), ("el 31/12", "2026-12-31 09:00"), ("3/25", "2027-03-25 09:00"), ("29/2", "2028-02-29 09:00")):
            self.assertEqual(f"{interpretar(dicho, datetime(2026, 12, 23, 22, 0)):%Y-%m-%d %H:%M}", espera, dicho)
        self.assertEqual(siguiente("2026-03-14T09:00:00", "anual", ahora), "2027-03-14T09:00:00")
        self.assertEqual(siguiente("2024-02-29T09:00:00", "anual", ahora), "2027-02-28T09:00:00")
        self.assertEqual(siguiente("2027-02-28T09:00:00", "anual", datetime(2027, 3, 1)), "2028-02-28T09:00:00")

    def test_un_cumpleanos_de_punta_a_punta(self):
        lab = self.lab
        lab.nuevo("El cumple de Ana es el 14 de marzo de 1990, acordate")
        r = lab.usar("crear_recordatorio", texto="Cumpleaños de Ana", cuando="14 de marzo de 1990", repetir="anual")
        self.assertRegex(r.texto, r"^Fecha F\d+: Cumpleaños de Ana \(1990\), todos los años\. La próxima es")
        [x] = lab.memoria.agenda("fecha")
        dia = datetime.fromisoformat(x["cuando"])
        self.assertEqual(self.avisos(dia - timedelta(days=5)), [])
        self.assertEqual(self.avisos(dia - timedelta(days=1, hours=2)), [])  # antes de la hora de hablarle, no
        self.assertEqual(self.avisos(dia - timedelta(days=1)), [f"Mañana es el cumpleaños de Ana. Cumple {dia.year - 1990} años"])
        self.assertEqual(self.avisos(dia - timedelta(hours=20)), [])  # una sola vez
        self.assertEqual(self.avisos(dia + timedelta(minutes=5)), [f"Hoy es el cumpleaños de Ana. Cumple {dia.year - 1990} años"])
        [y] = lab.memoria.agenda("fecha")
        self.assertEqual(y["cuando"], dia.replace(year=dia.year + 1).isoformat())
        self.assertEqual(self.avisos(dia + timedelta(hours=3)), [])

    def test_si_la_pc_estuvo_apagada(self):
        lab, ahora = self.lab, datetime(2027, 3, 16, 12, 0)
        lab.memoria.agendar("fecha", "Cumpleaños de Ana (1990)", "2027-03-14T09:00:00", "anual")
        lab.memoria.agendar("fecha", "Renovar el seguro", "2027-03-15T09:00:00", "anual")
        lab.memoria.agendar("fecha", "Aniversario (2020)", "2027-01-02T09:00:00", "anual")
        self.assertEqual(self.avisos(ahora), ["Hace 2 días fue el cumpleaños de Ana. Cumplió 37 años", "Ayer: Renovar el seguro"])
        self.assertEqual({x["cuando"][:4] for x in lab.memoria.agenda("fecha")}, {"2028"})

    def test_se_ven_en_lo_pendiente(self):
        self.lab.nuevo("¿qué tengo pendiente?")
        self.lab.memoria.agendar("fecha", "Cumpleaños de Ana", (datetime.now() + timedelta(days=2)).replace(hour=9, minute=0).isoformat(timespec="seconds"), "anual")
        self.assertIn("Cumpleaños y fechas: F", self.lab.usar("ver_guardado", que="pendientes").texto)


class Proyectos(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()

    def test_plazos_y_dependencias(self):
        lab = self.lab
        lab.nuevo("Armame el proyecto mudanza: comprar cajas para mañana, después embalar, y contratar el flete antes del 20 de enero")
        r = lab.usar("planear_proyecto", nombre="Mudanza", tareas=["Comprar cajas | mañana", "Embalar | | comprar cajas", "Contratar el flete | 20 de enero |"])
        self.assertIn("Proyecto Mudanza, 0 de 3 hechas", r.texto)
        self.assertIn("Embalar, espera a Comprar cajas", r.texto)
        self.assertIn("Comprar cajas (vence mañana)", r.texto)
        cajas, flete = ({x["texto"]: x for x in lab.memoria.agenda("tarea")}[que] for que in ("Comprar cajas", "Contratar el flete"))
        self.assertEqual((cajas["cuando"][11:16], flete["cuando"][5:10]), ("20:00", "01-20"))
        r = lab.usar("quitar_guardado", codigo=f"T{cajas['id']}", motivo="hecha")
        self.assertIn("Ahora se puede hacer: Embalar", r.texto)
        self.assertIn("1 de 3 hechas", lab.usar("ver_guardado", que="pendientes").texto)
        lab.usar("planear_proyecto", nombre="mudanza", tareas=["Limpiar el departamento viejo | | Embalar"])
        self.assertEqual([p["total"] for p in lab.planes.lista()], [4])

    def test_hecha_antes_de_lo_que_esperaba(self):
        lab = self.lab
        lab.nuevo("armá el plan de estudio")
        lab.usar("planear_proyecto", nombre="Examen", tareas=["Leer", "Resumir | | Leer"])
        resumir = lab.memoria.agenda("tarea")[1]
        self.assertIn("Dependía de algo que sigue sin hacerse: Leer", lab.usar("quitar_guardado", codigo=f"T{resumir['id']}", motivo="hecha").texto)

    def test_lo_que_no_cierra(self):
        lab = self.lab
        lab.nuevo("armá un plan")
        for tareas, que in ((["Pintar | | comprar", "Comprar pintura | | pintar"], "se esperan entre sí"), (["Pintar | el viernes"], "no dio ningún plazo"),
                            (["| mañana"], "falta decir qué|ningún plazo")):
            r = lab.usar("planear_proyecto", nombre="Casa", tareas=tareas)
            self.assertRegex(r.texto, que)
            self.assertEqual(lab.memoria.agenda("tarea"), [])
        lab.nuevo("armá un plan: pintar para el 10 de enero, y comprar la pintura para el 20 de enero")
        self.assertIn("vence antes que", lab.usar("planear_proyecto", nombre="Casa", tareas=["Pintar | 10 de enero | Comprar pintura", "Comprar pintura | 20 de enero"]).texto)
        lab.nuevo("armame un proyecto para pintar la casa, para el 20 de enero")
        r = lab.usar("planear_proyecto", nombre="Pieza", tareas=["Lijar | 15 de diciembre | Comprar lija", "Pintar todo | 20 de enero | Después de lijar"])
        self.assertTrue(r.ok, r.texto)
        self.assertIn("esa no es una de las tareas", r.texto)
        self.assertIn("no dijo para cuándo es «Lijar»", r.texto)
        self.assertNotIn("15 de diciembre", r.texto)

    def test_se_deshace_entero(self):
        lab = self.lab
        lab.nuevo("armá un plan")
        lab.usar("planear_proyecto", nombre="Casa", tareas=["Uno", "Dos"])
        lab.registro.deshacer(lab.registro.ultima_deshacible())
        self.assertEqual(lab.memoria.agenda("tarea"), [])

    def test_avisa_lo_que_vence_una_vez(self):
        lab = self.lab
        lab.nuevo("anotá entregar el informe, vence el 14 de marzo")
        lab.usar("agregar_tarea", texto="Entregar el informe", vence="14 de marzo")
        [x] = lab.memoria.agenda("tarea")
        dia = datetime.fromisoformat(x["cuando"])
        self.assertEqual((dia.hour, dia.month), (20, 3))
        avisos = []
        for cuando in (dia - timedelta(days=3), dia - timedelta(days=1), dia - timedelta(hours=22), dia - timedelta(hours=8), dia - timedelta(hours=7), dia + timedelta(days=1), dia + timedelta(days=9)):
            lab.programador.fechas(cuando)
            avisos.append([e["texto"] for e in lab.eventos if e["tipo"] == "recordatorio"])
        self.assertEqual(avisos[-1], ["Vence mañana: Entregar el informe", "Vence hoy: Entregar el informe", "Ya venció: Entregar el informe"])
        self.assertEqual([len(a) for a in avisos], [0, 1, 1, 2, 2, 3, 3])

    def test_un_plazo_que_nadie_dio(self):
        self.lab.nuevo("anotá comprar pan")
        self.assertRegex(self.lab.usar("agregar_tarea", texto="Comprar pan", vence="mañana").texto, "^Error|no dijo|cuándo")
        self.assertEqual(self.lab.memoria.agenda("tarea"), [])


class Pausas(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()
        self.avisos = []
        self.b = Bienestar(self.lab.memoria, self.lab.ajustes, self.lab.gaming, self.avisos.append)
        self.reloj = 100_000.0

    def pasa(self, minutos, programa="Brave", quieto=0, llena=False, hora=15):
        momento = datetime.combine(date.today(), datetime.min.time()).replace(hour=hora)
        for _ in range(round(minutos * 15)):
            self.reloj += 4
            self.b.pasar(4, quieto, programa, llena, momento, self.reloj)

    def test_cuenta_por_programa_y_solo_mientras_se_usa(self):
        self.pasa(30)
        self.pasa(20, "Word")
        self.pasa(60, "Word", quieto=200)            # se fue
        self.pasa(45, "Películas", quieto=900, llena=True)  # mira algo a pantalla completa
        hoy = date.today()
        self.assertEqual([(p, round(s / 60)) for p, s in self.b.programas(hoy, hoy)], [("Películas", 45), ("Brave", 30), ("Word", 20)])
        self.assertEqual(round(self.b.dias(7)[-1][1] / 60), 95)
        self.b.olvidar()
        self.assertEqual(self.b.programas(hoy, hoy), [])

    def test_propone_pausas_sin_insistir(self):
        self.pasa(59)
        self.assertEqual(self.avisos, [])
        self.pasa(2)
        self.assertEqual([a["ejercicio"] for a in self.avisos], ["vista"])
        self.assertIn("Llevas 1 hora sin parar", self.avisos[0]["texto"])
        self.pasa(50)
        self.assertEqual(len(self.avisos), 1)
        self.pasa(10, quieto=400)  # descansó
        self.pasa(55)
        self.assertEqual(len(self.avisos), 1)
        self.b.basta_por_hoy()
        self.pasa(60)
        self.assertEqual(len(self.avisos), 1)

    def test_jugando_no_interrumpe(self):
        self.pasa(100, "Free Fire", llena=True)
        with mock.patch.object(self.lab.gaming, "activo", True):
            self.pasa(100, "Free Fire")
        self.assertEqual(self.avisos, [])

    def test_nota_que_esta_cargado(self):
        self.pasa(65, hora=2)  # una hora larga de madrugada, y varias cosas que no salieron
        self.avisos.clear()
        with mock.patch("cerebro.bienestar.time.monotonic", side_effect=lambda: self.reloj):
            self.b.oir("la puta madre, no me sale nada, estoy re harto")
        self.pasa(1, hora=2)
        [a] = self.avisos
        self.assertEqual(a["ejercicio"], "respirar")
        self.assertRegex(a["texto"], r"^Son las 02:00 de la madrugada y en la última media hora hubo varias cosas que no salieron\.")
        self.pasa(30, hora=2)
        self.assertEqual(len(self.avisos), 1)

    def test_una_queja_suelta_no_alcanza(self):
        self.pasa(20)
        self.b.oir("no doy más")
        self.b.oir("contame un chiste")
        self.pasa(1)
        self.assertEqual(self.avisos, [])

    def test_en_privado_no_anota(self):
        with mock.patch.object(self.lab.memoria, "guarda", lambda: False):
            self.pasa(10)
            self.b.oir("estoy harto")
            self.b.asentar()
        self.assertEqual((self.b.dias(1)[0][1], len(self.b._malos)), (0, 0))

    def test_las_herramientas(self):
        lab = self.lab
        lab.nuevo("¿cuánto tiempo estuve hoy en la PC?")
        self.assertIn("No tengo nada anotado", lab.usar("ver_tiempo_de_pantalla", periodo="hoy").texto)
        lab.memoria.ejecutar("INSERT INTO uso VALUES (?, 'Brave', 5400)", date.today().isoformat())
        lab.nuevo("¿y ahora?")
        self.assertIn("Hoy: 1 hora y 30 minutos", lab.usar("ver_tiempo_de_pantalla", periodo="hoy").texto)
        r = lab.usar("ejercicio_de_pausa", ejercicio="respirar")
        self.assertIn("Sigue al orbe", r.dicho)
        self.assertEqual([(e["ejercicio"], e["minutos"]) for e in lab.eventos if e["tipo"] == "ejercicio"], [("respirar", 1)])
        self.assertEqual([en_horas(s) for s in (60, 3600, 7260, 0)], ["1 minuto", "1 hora", "2 horas y 1 minuto", "0 minutos"])


if __name__ == "__main__":
    unittest.main()
