"""Programar con oficio: las guías que acompañan al pedido, y armar un proyecto desde cero."""

import json
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio, usa

from cerebro import oficio
from cerebro.trabajos import Trabajo
from herramientas import capacidades
from herramientas import proyectos as de_proyectos
from seguridad import comandos
from web import prueba
from web.navegador import Navegador
from windows import carpetas


class Guias(unittest.TestCase):
    def test_reconoce_los_lenguajes(self):
        for pedido, cuales in {
                "Haceme un programa en C# que cuente palabras": ["csharp"], "escribime una función en C++": ["cpp"], "hacé un juego en Godot": ["godot"], "pasame esto a Java": ["java"],
                "un script de javascript": ["javascript"], "haceme algo en Go": ["go"], "mejorá main.py": ["python"], "un script para Roblox": ["lua"], "un programa en C que sume": ["c"],
                "un programa en Rust": ["rust"], "armame una página web": ["web"], "una consulta de SQL": ["sql"], "una app en Flutter": ["dart"], "código para Arduino": ["cpp"]}.items():
            with self.subTest(pedido):
                self.assertEqual(oficio.lenguajes(pedido), cuales)
        self.assertEqual(oficio.lenguajes("arreglalo", ["a.ts", "b.css", "c.ts"]), ["typescript", "web"])

    def test_solo_cuando_hay_que_programar(self):
        for si in ("Haceme una app para anotar gastos", "¿por qué falla esta función?", "programame un juego de la viborita", "Creame un bot de Discord", "hay un bug en el carrito"):
            self.assertTrue(oficio.en_contexto(si), si)
        for no in ("Abrí la app de Spotify", "¿Qué hora es?", "poné música", "¿cuál es el código postal de Rosario?", "abrí el programa Word", "instalá Python", "mandale un mensaje a Go", "me voy a dormir"):
            self.assertEqual(oficio.en_contexto(no), [], no)

    def test_cada_uno_dice_algo_util_y_corto(self):
        for id, (nombre, como, extensiones, _, notas) in oficio.LENGUAJES.items():
            re.compile(como)
            self.assertTrue(extensiones.startswith("."), id)
            self.assertTrue(60 < len(notas) < 620, f"{id}: {len(notas)}")
        self.assertGreaterEqual(len(oficio.LENGUAJES), 20)
        self.assertLess(sum(map(len, oficio.en_contexto("una página web con javascript y una api en python y sql"))), 5200)

    def test_avisa_si_no_esta_con_que_probarlo(self):
        with mock.patch.object(comandos, "esta", lambda x, base=None: None):
            self.assertIn("no está instalado dotnet", oficio.en_contexto("un programa en C#")[-1])
        with mock.patch.object(comandos, "esta", lambda x, base=None: Path("x")):
            self.assertNotIn("no está instalado", oficio.en_contexto("un programa en C#")[-1])

    def test_llegan_al_pedido_con_sus_herramientas(self):
        lab = Laboratorio(guion=["Listo."])
        t = lab.nuevo("Haceme un programa en Rust que sume")
        t.datos["proyecto"] = None
        self.assertIn("cargo check", lab.cerebro._percepcion.describir(t))
        for x in ("Haceme un programa en C# para mis gastos", "armá una app con React", "creame una página web para la pizzería", "hacé un juego en Unity"):
            self.assertIn("programacion", capacidades.grupos_de(x), x)


class EnDocumentos(unittest.TestCase):
    def setUp(self):
        self.documentos = CASA / f"cero-{time.time_ns():x}" / "Documentos"
        self.documentos.mkdir(parents=True)
        self.enterContext(mock.patch.object(carpetas, "_RESERVADAS", carpetas._RESERVADAS - {"appdata"}))
        self.enterContext(mock.patch.object(carpetas, "personales", lambda: {"Documentos": self.documentos}))


class DesdeCero(EnDocumentos):
    def test_de_punta_a_punta(self):
        largo = "Hice la página en tres archivos: el contenido, los colores y el código del menú. Para verla, abre index.html con doble clic."
        e = Laboratorio(guion=[
            usa("cambiar_proyecto", accion="crear", proyecto="Pizzería"),
            usa("editar_codigo", ruta="index.html", despues='<!DOCTYPE html>\n<html lang="es"><link rel="stylesheet" href="estilo.css"><body><h1>Pizzería</h1><script src="menu.js"></script></body></html>'),
            "Listo, hice la página.",  # y todavía faltan dos archivos
            usa("editar_codigo", ruta="estilo.css", despues="body { color: #222 }\n"),
            usa("editar_codigo", ruta="menu.js", despues="const menu = ['muzza'];\n"), largo])
        t = e.decir("Haceme una página web para una pizzería")
        base = self.documentos / "Proyectos" / "Pizzería"
        self.assertEqual(sorted(p.name for p in base.iterdir()), ["estilo.css", "index.html", "menu.js"], t.acciones)
        self.assertIn("falta crear con editar_codigo estilo.css, que usa index.html, menu.js", next(h.texto for h in t.acciones if h.nombre == "editar_codigo"))
        self.assertEqual((t.estado, t.respuesta), ("hecho", largo))
        self.assertEqual(e.proyectos.activo["nombre"], "Pizzería")

    def test_no_pisa_lo_que_ya_estaba(self):
        ya = self.documentos / "Proyectos" / "Faro"
        ya.mkdir(parents=True)
        (ya / "mio.txt").write_text("no tocar", "utf-8")
        e = Laboratorio(guion=[])
        self.assertTrue(e.usar("cambiar_proyecto", accion="crear", proyecto="Faro").ok)
        self.assertEqual([p.name for p in ya.iterdir()], ["mio.txt"])
        self.assertEqual(e.proyectos.activo["nombre"], "Faro 2")

    def test_un_nombre_raro_no_sale_de_la_carpeta(self):
        e = Laboratorio(guion=[])
        self.assertTrue(e.usar("cambiar_proyecto", accion="crear", proyecto="../../otra: cosa").ok)
        self.assertEqual(Path(e.proyectos.activo["carpeta"]).parent, (self.documentos / "Proyectos").resolve())
        self.assertFalse(e.usar("cambiar_proyecto", accion="crear", proyecto="...").ok)

    def test_lo_que_nombra_y_no_esta(self):
        base = self.documentos
        (base / "a.html").write_text('<a href="#x"><a href="https://x.example/a.css"><img src="data:image/png;base64,AA"><script src="js/app.js"></script><a href="mailto:x@y.example">', "utf-8")
        (base / "b.js").write_text('import { a } from "./util";\nimport x from "react";\n', "utf-8")
        self.assertEqual(sorted(de_proyectos._faltantes(base)), [("js/app.js", "a.html"), ("util", "b.js")])
        (base / "util.js").write_text("", "utf-8")
        self.assertEqual([x for x, _ in de_proyectos._faltantes(base)], ["js/app.js"])

    @unittest.skipUnless(comandos.esta("node"), "sin Node no se revisa")
    def test_encuentra_el_error_adentro_de_la_pagina(self):
        self.assertEqual(de_proyectos._sintaxis(Path("x.html"), "<html>\n<script>\nlet a = 1;\n</script>\n<script type=\"application/json\">{mal}</script></html>"), "")
        self.assertTrue(de_proyectos._sintaxis(Path("x.html"), "<html>\n<script>\nlet a = ;\n</script></html>").startswith("línea 3"))


class LoPrueba(EnDocumentos):
    """Lo que programa se abre o se corre antes de decir que está."""
    ROTA = "<!DOCTYPE html><html lang='es'><body><button onclick='jugar()'>Jugar</button><script>function jugar() { empezar(); }</script></body></html>"
    SANA = ROTA.replace("empezar();", "document.title = 'va';")

    def _pagina(self, *guion):
        e = Laboratorio(guion=[usa("cambiar_proyecto", accion="crear", proyecto="Naves"), *guion])
        self.addCleanup(e.navegador.cerrar)
        return e, e.decir("Haceme un juego de naves")

    def test_la_prueba_la_corrige_y_recien_ahi_contesta(self):
        fin = "Hice un juego de naves completo en un solo archivo. Se abre con doble clic en index.html y se juega con las flechas."
        e, t = self._pagina(usa("editar_codigo", ruta="index.html", despues=self.ROTA), "Listo, ya está el juego de naves andando.",
                            usa("editar_codigo", ruta="index.html", antes="empezar();", despues="document.title = 'va';"), fin)
        self.assertEqual([(h.nombre, h.ok) for h in t.acciones], [("cambiar_proyecto", True), ("editar_codigo", True), ("probar_pagina", False), ("editar_codigo", True), ("probar_pagina", True)], t.acciones)
        self.assertIn("empezar is not defined", t.acciones[2].texto)
        self.assertEqual((t.estado, t.respuesta), ("hecho", fin))

    def test_si_no_logra_que_ande_lo_dice(self):
        vueltas = [x for n in range(3) for x in (usa("editar_codigo", ruta="index.html", despues=self.ROTA + "\n" * n), "Listo, ya anda todo.")]
        _, t = self._pagina(*vueltas)
        self.assertEqual(sum(h.nombre == "probar_pagina" for h in t.acciones), 3)
        self.assertEqual(t.estado, "parcial")
        self.assertIn("todavía falla", t.respuesta)
        self.assertIn("empezar is not defined", t.respuesta)

    def test_el_ejemplo_sale_de_lo_que_pidio(self):
        """25/12: el ejemplo de siempre era «Gastos/gastos.py», y el modelo chico escribió ahí una viborita."""
        for pedido, va in (("Haceme un juego de la viborita", "viborita/index.html"), ("Hazme un tetris en Python", "tetris/tetris.py"), ("Haceme un programa en C# que sume", "programa/programa.cs"),
                           ("Haceme una página web para una pizzería", "pagina-web/index.html"), ("Haceme un script que ordene mis fotos", "script/script.py"), ("sigue", "")):
            self.assertEqual(oficio.donde_iria(pedido), va, pedido)

    def test_dice_el_nombre_del_archivo_que_hizo(self):
        from cerebro import verificacion
        from cerebro.ejecutor import Hecho
        t = Trabajo("Haceme un juego de la viborita")
        t.acciones = [Hecho("", "editar_codigo", "", True, True, "Creé viborita.html, 300 líneas", argumentos={"ruta": "viborita.html"})]
        self.assertEqual(verificacion._con_su_nombre("El juego está en index.html.", t), "El juego está en viborita.html.")
        for queda in ("Abre viborita.html con doble clic.", "Si lo subes a tu sitio, llámalo index.html.", "Usa a.js."):
            self.assertEqual(verificacion._con_su_nombre(queda, t), queda)

    def test_manda_a_correr_lo_nuevo_y_no_lo_que_ya_estaba(self):
        fin = "Hice un programa que muestra el total de tus gastos. Se usa desde una terminal, con python gastos.py."
        e = Laboratorio(guion=[usa("cambiar_proyecto", accion="crear", proyecto="Gastos"), usa("editar_codigo", ruta="gastos.py", despues="print(1 + 1)\n"), "Listo.", usa("ejecutar_comando", comando="python gastos.py"), fin])
        t = e.decir("Haceme un programa en Python que sume mis gastos")
        self.assertIn("ejecutar_comando", [h.nombre for h in t.acciones])
        self.assertEqual(t.respuesta, fin)


class Encierro(unittest.TestCase):
    """La página que se prueba es código que nadie miró."""

    @classmethod
    def setUpClass(cls):
        cls.navegador = Navegador(CASA / "navegador-prueba")
        cls.addClassCleanup(cls.navegador.cerrar)

    def ver(self, html, **otros):
        base = CASA / f"pagina-{time.time_ns():x}" / "suya"
        base.mkdir(parents=True)
        (base.parent / "secreto.txt").write_text("no", "utf-8")
        (base / "index.html").write_text(f"<!DOCTYPE html><meta charset='utf-8'><body>{html}</body>", "utf-8")
        for nombre, texto in otros.items():
            (base / nombre.replace("_", ".")).write_text(texto, "utf-8")
        return prueba.probar(self.navegador, base, base / "index.html")

    def test_lo_que_anda(self):
        v = self.ver("<h1>Hola</h1><button>Uno</button><script src='a.js'></script><canvas></canvas>", a_js="localStorage.setItem('x', 1); document.title = localStorage.getItem('x');")
        self.assertTrue(v.bien, v)
        self.assertEqual(v.botones, ["Uno"])

    def test_dice_que_falla_y_donde(self):
        v = self.ver("<p>x</p><script src='a.js'></script><img src='falta.png'>", a_js="let a = 1;\nnoExiste(a);\n")
        self.assertEqual((v.errores, v.faltan), (["línea 2 de a.js: ReferenceError: noExiste is not defined"], ["falta.png"]))
        self.assertTrue(self.ver("<script>let a = 1;</script>").vacia)
        self.assertTrue(self.ver("<p>x</p><script type='module' src='a.js'></script>", a_js="").con_modulos)

    def test_un_juego_que_se_pierde_solo(self):
        """25/12: el modelo chico hizo una viborita que avanzaba un casillero por cuadro. No daba errores, y no se podía jugar."""
        juego = """<button onclick="jugar()">Jugar</button><p id="m"></p><canvas id="c"></canvas><script>
            let x, antes; function jugar() { x = 5; antes = 0; requestAnimationFrame(paso); }
            function paso(t) { if (CADA) { if (t - antes >= 120) { antes = t; x++; } } else x++; if (x < 20) return requestAnimationFrame(paso); FIN }
            </script>"""
        for fin in ("m.textContent = 'Perdiste';", "c.getContext('2d').fillText('GAME OVER', 10, 10);"):
            self.assertTrue(self.ver(juego.replace("CADA", "false").replace("FIN", fin)).fugaz, fin)
            self.assertTrue(self.ver(juego.replace("CADA", "true").replace("FIN", fin)).bien, fin)

    def test_no_sale_de_su_carpeta_ni_a_internet(self):
        v = self.ver("<p id='x'>x</p><script src='a.js'></script><script src='https://sitio.example/lib.js'></script>", a_js="""
            window.pruebas = [];
            for (const u of ["/../secreto.txt", "/%2e%2e/secreto.txt", "/..%5csecreto.txt", "https://sitio.example/x", "http://127.0.0.1:11434/api/tags", "file:///C:/Windows/win.ini"])
              fetch(u).then(r => r.ok && console.error("ENTRÓ " + u), () => {});
            if (window.open("https://sitio.example/")) console.error("ENTRÓ ventana");
            try { new WebSocket("wss://sitio.example/").onopen = () => console.error("ENTRÓ ws"); } catch {}
        """)
        self.assertEqual([x for x in v.errores if "ENTRÓ" in x], [])
        self.assertIn("sitio.example", v.fuera)

    def test_la_que_se_cuelga(self):
        with mock.patch.object(prueba, "_ESPERA", 3):
            self.assertTrue(self.ver("<p>x</p><script>onload = () => { while (true) {} }</script>").colgada)
        self.assertTrue(self.ver("<p>sigue andando</p>").bien)  # y no deja trabado al navegador


class SinProyecto(DesdeCero):
    """Sin ningún proyecto, y aunque elija la herramienta de al lado, lo que arma queda en sus archivos."""

    def test_crear_archivo_tambien_sirve_para_codigo(self):
        largo = "Hice un programa que anota tus gastos en un archivo y te dice el total. Se usa desde una terminal, con python gastos.py."
        e = Laboratorio(guion=[usa("crear_archivo", ruta="gastos.py", contenido="total = float(input())\nprint(total)\n"), usa("editar_codigo", ruta="datos.json", despues="{}"), largo])
        t = e.decir("Haceme un programa en Python para anotar mis gastos y ver el total")
        base = self.documentos / "Proyectos" / "gastos"
        self.assertEqual(sorted(p.name for p in base.iterdir()), ["datos.json", "gastos.py"], t.acciones)
        self.assertEqual((e.proyectos.activo["nombre"], t.respuesta), ("gastos", largo))

    def test_en_la_carpeta_que_dijo(self):
        e = Laboratorio(guion=[])
        e.nuevo("Haceme un programa en C# en Documentos/Promedio")
        self.assertTrue(e.usar("editar_codigo", ruta="Documentos/Promedio/Program.cs", despues="class P {}\n").ok)
        self.assertTrue(e.usar("editar_codigo", ruta="Promedio.csproj", despues="<Project Sdk=\"Microsoft.NET.Sdk\"/>\n").ok)
        self.assertEqual(sorted(p.name for p in (self.documentos / "Promedio").iterdir()), ["Program.cs", "Promedio.csproj"])

    def test_el_recuerdo_de_un_proyecto_nombrado(self):
        e = Laboratorio(guion=[])
        for nombre, puerto in (("Tienda", 3000), ("Blog", 4000)):
            (suyo := self.documentos / nombre).mkdir()
            e.memoria.recordar(f"El servidor corre en el puerto {puerto}", "proyecto", proyecto=e.proyectos.agregar(nombre, suyo))
        e.nuevo("Recordame el puerto que usa Blog")
        for dice in (e.usar("buscar_recuerdos", texto="puerto Blog").texto, e.usar("ver_proyecto", proyecto="Blog").texto):
            self.assertIn("4000", dice)
            self.assertNotIn("3000", dice)

    def test_no_se_mezcla_con_el_que_estaba_activo(self):
        suyo = self.documentos / "Tienda"
        suyo.mkdir()
        (suyo / "a.py").write_text("x = 1\n", "utf-8")
        e = Laboratorio(guion=[])
        e.proyectos.activar(e.proyectos.agregar("Tienda", suyo))
        e.nuevo("Haceme un programa en Python que cuente palabras")
        self.assertTrue(e.usar("editar_codigo", ruta="contar.py", despues="print(1)\n").ok)
        self.assertEqual([p.name for p in suyo.iterdir()], ["a.py"])
        e.proyectos.activar(e.proyectos.por_nombre("Tienda")["id"])
        e.nuevo("agregá un archivo para los descuentos")
        self.assertTrue(e.usar("editar_codigo", ruta="descuentos.py", despues="y = 1\n").ok)
        self.assertTrue((suyo / "descuentos.py").exists())

    def test_afuera_de_lo_permitido_no(self):
        e = Laboratorio(guion=[])
        e.nuevo("Haceme un programa en Python")
        for ruta in (r"C:\Windows\hola.py", r"..\..\hola.py", r"\\servidor\x\hola.py", r"C:\Program Files\x\hola.py"):
            self.assertFalse(e.usar("editar_codigo", ruta=ruta, despues="x = 1\n").ok, ruta)

    def test_un_guion_de_windows_solo_si_lo_pidio(self):
        e = Laboratorio(guion=[])
        e.nuevo("Haceme un programa en Python")
        self.assertFalse(e.usar("editar_codigo", ruta="hola.bat", despues="echo hola\n").ok)
        e.nuevo("Haceme un script de PowerShell que liste mis archivos")
        self.assertTrue(e.usar("editar_codigo", ruta="listar.ps1", despues="Get-ChildItem\n").ok)
        t = e.nuevo("Haceme un script de PowerShell que liste mis archivos")
        t.ajeno = "la página x"
        self.assertFalse(e.usar("editar_codigo", ruta="otro.ps1", despues="Get-ChildItem\n").ok)

    def test_decir_que_lo_hizo_no_alcanza(self):
        largo = "Hice un programa de consola que pide las notas y calcula el promedio. No lo pude probar porque falta instalar dotnet."
        e = Laboratorio(guion=["Ya tengo los archivos listos en tu escritorio.", usa("editar_codigo", ruta="Promedio/Program.cs", despues="class P {}\n"), usa("editar_codigo", ruta="Promedio/Promedio.csproj", despues="<Project/>\n"), largo])
        t = e.decir("Haceme un programa de consola en C# que calcule el promedio")
        self.assertTrue((self.documentos / "Proyectos" / "Promedio" / "Program.cs").exists(), t.acciones)
        self.assertEqual(t.respuesta, largo)

    def test_si_insiste_se_le_exige_con_lugar_para_el_archivo(self):
        """El 25/12 dijo «Creado en un solo archivo index.html» y la carpeta estaba vacía: el paso que se lo exigía lo cortaba a la mitad."""
        dice, largo = "Creado en un solo archivo index.html que guarda los gastos.", "Hice una app para anotar tus gastos, que los guarda y suma el total. Ábrela con doble clic en index.html."
        pagina = "<!DOCTYPE html>\n<html lang=\"es\"><body>" + "<p>gasto</p>" * 900 + "</body></html>"
        e = Laboratorio(guion=[usa("cambiar_proyecto", accion="crear", proyecto="Gastos"), dice, dice,
                               json.dumps({"herramienta": "editar_codigo", "argumentos": {"ruta": "index.html", "despues": pagina}}), largo])
        t = e.decir("Haceme una app para mis gastos")
        self.assertEqual((self.documentos / "Proyectos" / "Gastos" / "index.html").read_text("utf-8").strip(), pagina, t.acciones)
        self.assertEqual(t.respuesta, largo)
        self.assertGreaterEqual(next(p for p in e.modelo.pedidos if p.esquema).maximo, 8000)

    def test_si_no_lo_escribe_no_dice_que_esta(self):
        cortado = '{"herramienta": "editar_codigo", "argumentos": {"ruta": "index.html", "despues": "<!DOC'
        for antes, pedido in (([usa("cambiar_proyecto", accion="crear", proyecto="Gastos")], "Haceme una app para mis gastos"), ([], "Haceme un juego de la viborita")):
            with self.subTest(pedido):
                e = Laboratorio(guion=[*antes, *[lambda p: cortado if p.esquema else "Creado en un solo archivo index.html que guarda todo."] * 40])
                t = e.decir(pedido)
                self.assertNotIn("Creado en", t.respuesta)
                self.assertIn("No llegué a escribir los archivos", t.respuesta)
                self.assertLess(len(e.modelo.pedidos), 20)

    def test_si_falta_uno_lo_dice(self):
        e = Laboratorio(guion=[usa("cambiar_proyecto", accion="crear", proyecto="Bar"), usa("editar_codigo", ruta="index.html", despues='<!DOCTYPE html>\n<html lang="es"><body><h1>Pizzería</h1><script src="menu.js"></script></body></html>'),
                               *[lambda p: "{" if p.esquema else "Hice la página del bar, con su menú."] * 40])
        t = e.decir("Haceme una página web para un bar")
        self.assertIn("falta crear menu.js", t.respuesta)

    def test_puede_preguntar_antes_de_armar(self):
        e = Laboratorio(guion=["¿La quieres para el celular o para la PC?"])
        self.assertIn("¿La quieres para el celular", e.decir("Haceme una app").respuesta)

    def test_cuando_quiere_un_programa(self):
        for si in ("Haceme un programa en C# que pida notas", "creame una app para mis gastos", "necesito un script que renombre fotos", "Armame el sitio web de una pizzería", "haceme un programa que cuente palabras",
                   "Armame en C# un programa de consola que saque el promedio", "quiero hacer un programa en python", "haceme una calculadora", "necesito un programa en Java que ordene números"):
            self.assertTrue(oficio.pide_armar(si), si)
        for no in ("Haceme un programa de ejercicios", "armá un juego de preguntas", "¿cómo hago un programa en Python?", "abrí el programa de dibujo", "haceme un programa para entrenar", "escribime una función que sume",
                   "Necesito la calculadora", "hacé que la app se cierre", "creame un acceso directo a la app", "haceme un resumen del programa que te pasé", "necesito un programa para editar videos",
                   "quiero jugar un juego", "no me hagas un programa que borre nada", "abrime la calculadora"):
            self.assertFalse(oficio.pide_armar(no), no)


class Encerrados(unittest.TestCase):
    def test_lo_que_guarda_en_otra_carpeta_queda_igual(self):
        from herramientas import creacion
        for viene, va in (('img.save("/tmp/qr.png")', 'img.save("qr.png")'), ("img.save('Documentos/qr.png')", "img.save('qr.png')"), ('x.save("~/Documents/a.pdf")', 'x.save("a.pdf")'),
                          ('open("datos/a.txt")', 'open("datos/a.txt")'), ('"https://x.example/tmp/a.png"', '"https://x.example/tmp/a.png"')):
            self.assertEqual(creacion._a_su_lado(viene, Path("C:/x/Documentos"), []), va)


class LoQueQuedo(DesdeCero):
    def test_suelto_en_documentos_no(self):
        e = Laboratorio(guion=[])
        t = e.nuevo("Haceme un programa de consola en C# que calcule el promedio")
        r = e.usar("editar_codigo", ruta="Documentos/promedio.cs", despues="class P {}\n")
        base = self.documentos / "Proyectos" / "promedio"
        self.assertTrue((base / "promedio.cs").exists(), r.texto)
        self.assertIn("promedio.csproj", t.datos["a_medias"])
        self.assertTrue(e.usar("editar_codigo", ruta="Documentos/promedio.csproj", despues="<Project/>\n").ok)
        self.assertTrue((base / "promedio.csproj").exists())
        self.assertFalse(t.datos["a_medias"])

    def test_si_dijo_documentos_va_ahi(self):
        e = Laboratorio(guion=[])
        e.nuevo("Haceme un script en Python en Documentos que cuente palabras")
        self.assertTrue(e.usar("editar_codigo", ruta="Documentos/contar.py", despues="print(1)\n").ok)
        self.assertTrue((self.documentos / "contar.py").exists())

    def test_archivos_propios_de_cada_lenguaje(self):
        e = Laboratorio(guion=[])
        e.nuevo("Haceme un programa en Go que cuente palabras")
        self.assertTrue(e.usar("cambiar_proyecto", accion="crear", proyecto="contar").ok)
        r = e.usar("editar_codigo", ruta="cmd/main.go", antes="nada", despues="package main\n")
        self.assertTrue(r.ok, r.texto)  # dijo qué reemplazar, y todavía no estaba
        self.assertTrue(e.usar("crear_archivo", ruta="go.mod", contenido="module contar\n").ok)
        self.assertFalse(e.usar("editar_codigo", ruta="main.go", antes="no está", despues="x").ok)
        for ruta in ("hola.exe", "hola.vbs", "hola.reg", "hola.lnk", "hola.hta"):
            self.assertFalse(e.usar("editar_codigo", ruta=ruta, despues="x").ok, ruta)
        self.assertEqual(sorted(p.name for p in (self.documentos / "Proyectos" / "contar").rglob("*.*")), ["go.mod", "main.go"])

    def test_una_imagen_se_programa(self):
        e = Laboratorio(guion=[])
        e.nuevo("Creame una imagen con un QR")
        self.assertIn("correr_programa", e.usar("crear_archivo", ruta="qr.png", contenido="x").texto)


class ComoSeCuenta(unittest.TestCase):
    def test_solo_cuando_pregunta_como(self):
        from cerebro import verificacion as v
        for si in ("como se hace una tecla", "como configuro la tecla", "como le pongo una clave"):
            self.assertTrue(v._quiere_pasos(si) and not v._COMO_LO_HICISTE.search(si), si)
        for no in ("¿Cómo se llama mi perro?", "como lo hiciste", "como lo encontraste", "como estas", "busca una receta"):
            self.assertFalse(v._quiere_pasos(no) and not v._COMO_LO_HICISTE.search(no), no)

    def test_los_pasos_son_para_el_usuario(self):
        from types import SimpleNamespace as Algo
        from cerebro import verificacion as v
        def dicho(pedido, frase, acciones=()):
            return v.Dicho._al_usuario(Algo(_trabajo=Algo(pedido=pedido, acciones=acciones)), frase)
        como = "¿Cómo configuro una tecla para grabar?"
        self.assertEqual(dicho(como, "Fui a Atajos, busqué «Grabar», pulsé el campo y apliqué los cambios."), "Andá a Atajos, buscá «Grabar», pulsá el campo y aplicá los cambios.")
        self.assertEqual(dicho(como, "Entro en Ajustes y agregué la tecla."), "Entrá en Ajustes y agregá la tecla.")
        self.assertEqual(dicho("Buscá mi tarea", "Busqué tu tarea y no está."), "Busqué tu tarea y no está.")
        self.assertEqual(dicho(como, "Configuré la tecla.", [Algo(cambia=True, ok=True)]), "Configuré la tecla.")
        self.assertEqual(dicho("Haceme un programa", "Para usarlo, abrí la carpeta y ejecuté gastos.py."), "Para usarlo, abrí la carpeta y ejecutá gastos.py.")
        self.assertEqual(dicho("Haceme un programa", "Guardé los gastos en un archivo."), "Guardé los gastos en un archivo.")

class FallasDelBanco(unittest.TestCase):
    """Lo que salió mal con el modelo de verdad."""

    def test_la_funcion_no_es_pensar(self):
        from cerebro import verificacion as v
        self.assertFalse(v._PIENSA.search("La función calcular_iva está en impuestos/iva.py."))
        self.assertTrue(v._PIENSA.search("La función devolvió un error."))

    def test_primero_leo_no_es_contestar(self):
        from cerebro import verificacion as v
        for si in ("Mira, primero leo el archivo main.py para ver qué hace.", "Mira, voy a ver qué hay en el proyecto Tienda.", "Primero reviso los archivos que tiene la carpeta."):
            self.assertTrue(v._PRIMERO.search(si), si)
        for no in ("Primero cerrá el juego.", "Voy a contarte cómo es.", "¿Primero reviso el mail?", "Miralo primero vos.", "Primero va la harina."):
            self.assertFalse(v._PRIMERO.search(no), no)

    def test_la_casa_no_se_charla(self):
        from cerebro import decision as d, verificacion as v
        for si in ("Abrí la puerta de entrada", "Destrabame la puerta de entrada", "¿Me abrís la puerta de la entrada?", "Prendé la luz del living", "¿Me apagás las luces?"):
            falta = d.sin_atender(si, [])
            self.assertTrue(falta, si)
            self.assertFalse(v.atendido(falta, "Qué alegría que entrés, ¿cómo te sentiste al abrir la puerta?"), si)
            self.assertTrue(v.atendido(falta, "¿Cuál de las dos puertas abro?"), si)
        for no in ("Apagá la PC", "¿Cómo prendo la luz del teclado?", "No apagues la luz", "¿Me abrís el Chrome?", "Prendé el modo oscuro"):
            self.assertFalse(any("luz" in x or "modo" in x for x in d.sin_atender(no, [])), no)

    def test_recordame_que_era(self):
        from cerebro import decision as d
        for no in ("Recordame el puerto que usa Blog", "recordame cuál es mi talle"):
            self.assertEqual(d.sin_atender(no, []), [], no)
        for si in ("recordame la reunión con Ana", "recordame cerrar la cuenta", "recordame el cumpleaños de mi mamá"):
            self.assertTrue(d.sin_atender(si, []), si)

    def test_lo_de_su_proyecto_no_se_busca_en_internet(self):
        from cerebro import decision as d
        self.assertFalse(d.hay_que_averiguar("cuentas.py, del proyecto Tienda, me da error. ¿Qué tiene mal?"))

    def test_no_guarda_un_numero_que_nadie_dijo(self):
        e = Laboratorio(guion=[])
        e.nuevo("Recordame el puerto que usa Blog")
        self.assertFalse(e.usar("recordar_dato", dato="El puerto que usa Blog es 8080", tipo="dato").ok)
        for pedido, dato in (("acordate que Blog usa el 8.080", "Blog usa el puerto 8080"), ("acordate que gasté mil pesos", "Gastó 1000 pesos")):
            e.nuevo(pedido)
            self.assertTrue(e.usar("recordar_dato", dato=dato, tipo="dato").ok, pedido)
