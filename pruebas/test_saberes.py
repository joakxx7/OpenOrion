"""Lo que sabe de oficio, los pedidos de una línea y lo que estudia por su cuenta."""

import contextlib
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from comun import Laboratorio, usa

import red
from cerebro import biblioteca, curiosidad, motores, oficio, razonamiento, saberes
from cerebro.razonamiento import Charla
from herramientas import base, capacidades
from memoria import normal


class Guias(unittest.TestCase):
    def test_cada_guia_esta_completa(self):
        self.assertGreaterEqual(len(saberes.GUIAS), 28)
        for id, g in saberes.GUIAS.items():
            re.compile(g.de_que)
            self.assertEqual(g.de_que, normal(g.de_que), f"{id}: se compara con el pedido sin acentos ni mayúsculas")
            self.assertTrue(600 < len(g.texto) < 1500, f"{id}: {len(g.texto)}")
            self.assertRegex(id, r"^[a-z_]+$")

    def test_va_la_que_corresponde(self):
        for pedido, va in {"haceme un juego de la viborita": "juegos", "haceme una página para mi pizzería": "diseno_web", "haceme una app para mis gastos": "app_web", "hay un bug en el carrito": "depurar",
                           "creame un bot de Discord": "bots", "haceme un login con php": "cuentas", "revisá la seguridad de mi página web": "codigo_seguro", "un script para renombrar archivos": "automatizar",
                           "haceme una api en python": "api", "optimizá esta función que anda lenta": "rendimiento", "haceme un programa con arduino que lea un sensor": "hardware"}.items():
            with self.subTest(pedido):
                self.assertIn(va, saberes.para(pedido))
                self.assertTrue(any(f.startswith(saberes.GUIAS[va].titulo) for f in oficio.en_contexto(pedido)))

    def test_las_de_seguridad_tambien_sin_programar(self):
        for si in ("me hackearon la cuenta de instagram", "¿cómo hago una contraseña segura?", "¿qué es el phishing?"):
            [fila] = oficio.en_contexto(si)
            self.assertNotIn(oficio.METODO, fila)
        for no in ("poné música", "abrí la carpeta de descargas", "¿por qué no anda el sonido?", "cerrá todas las ventanas", "¿cuánto es 20 por 3?"):
            self.assertEqual(oficio.en_contexto(no), [], no)

    def test_ensenar(self):
        for si in ("enseñame a programar", "quiero aprender python", "dame ejercicios de python para principiantes", "enseñame javascript desde cero", "explicame cómo se programa"):
            self.assertTrue(any(f.startswith("Enseñar a programar") for f in oficio.en_contexto(si)), si)
        for no in ("enseñame a cocinar", "quiero aprender inglés", "haceme un juego de la viborita", "dame ejercicios de matemática", "aprendé esto: mi color es el rojo"):
            self.assertFalse(any(f.startswith("Enseñar a programar") for f in oficio.en_contexto(no)), no)

    def test_no_van_de_mas(self):
        """Todo lo que acompaña al pedido lo tiene que leer antes de empezar."""
        for pedido in ("haceme una app web con login, base de datos sqlite, api rest y tests en python, javascript y sql", "haceme un juego de naves en javascript con html y css"):
            filas = oficio.en_contexto(pedido)
            self.assertLess(sum(map(len, filas)), 5600, pedido)

    def test_se_consultan(self):
        e = Laboratorio(guion=[])
        self.assertIn("Argon2id", e.usar("consultar_guia", tema="inicio de sesión").texto)
        self.assertIn("reflog", e.usar("consultar_guia", tema="git").texto)
        self.assertIn("parámetros", e.usar("consultar_guia", tema="seguridad").texto)
        r = e.usar("consultar_guia", tema="cocina italiana")
        self.assertFalse(r.ok)
        self.assertIn("no tengo una guía", r.texto)
        self.assertEqual(e.preguntas, [])


class Biblioteca(unittest.TestCase):
    def test_esta_completa(self):
        hay = biblioteca.cuantas()
        self.assertGreater(sum(hay.values()), 13000)
        self.assertTrue({"python", "javascript", "typescript", "csharp", "sql", "powershell", "rust", "go", "java", "cpp", "kotlin", "php"} <= set(hay))

    def test_encuentra_lo_que_se_pide(self):
        for pedido, lenguaje, dice in (("leer un archivo en rust", "rust", "read_to_string"), ("hilos en rust", "rust", "Mutex"), ("File.ReadAllText", "csharp", "string ReadAllText(string path"), ("copiar un archivo en c#", "csharp", "Copy"),
                                       ("itertools.groupby", "python", "groupby"), ("guardar contraseñas en python", "python", "scrypt"), ("viborita", "javascript", "cuerpo"), ("Get-NetTCPConnection", "powershell", "LocalPort"),
                                       ("goroutine", "go", "WaitGroup"), ("comprimir una carpeta en c#", "csharp", "ZipFile")):
            with self.subTest(pedido):
                fichas = biblioteca.buscar(pedido)
                self.assertTrue(fichas)
                self.assertEqual({f["lenguaje"] for f in fichas}, {lenguaje})
                self.assertIn(dice, "\n".join(map(biblioteca.mostrar, fichas)))

    def test_lo_que_no_es_no_trae_nada(self):
        for no in ("receta de milanesas", "clima en Rosario", "", "¿¿??", '" OR 1=1 --', "poné música de los redondos"):
            self.assertEqual(biblioteca.buscar(no), [], no)
        for raro in ("NEAR(a b)", "nombre: *", "a AND", "'; DROP TABLE fichas"):  # se busca como texto: no rompe la consulta
            self.assertIsInstance(biblioteca.buscar(raro), list)

    def test_avisa_lo_que_no_se_probo(self):
        self.assertIn("no se ejecutó", biblioteca.mostrar(biblioteca.buscar("sealed interface en kotlin")[0]))
        self.assertNotIn("no se ejecutó", biblioteca.mostrar(biblioteca.buscar("goroutine")[0]))

    def test_sin_el_archivo_sigue_andando(self):
        with mock.patch.object(biblioteca, "ARCHIVO", biblioteca.ARCHIVO.with_name("no_esta.db")):
            self.assertEqual((biblioteca.buscar("viborita"), biblioteca.cuantas()), ([], {}))
            self.assertIn(oficio.METODO, oficio.en_contexto("haceme un juego de la viborita"))

    def test_rota_no_corta_el_pedido(self):
        with tempfile.TemporaryDirectory() as d, self.assertLogs(level="WARNING"):
            rota = Path(d, "rota.db")
            rota.write_bytes(b"esto no es una base" * 500)
            with mock.patch.object(biblioteca, "ARCHIVO", rota):
                self.assertEqual((biblioteca.buscar("viborita"), biblioteca.cuantas()), ([], {}))
                self.assertIn(oficio.METODO, oficio.en_contexto("haceme un juego de la viborita"))

    def test_tambien_encerrado_en_el_laboratorio(self):
        """Ahí no se puede abrir ninguna base de afuera: con la 3.5.1 fallaba todo lo de programar."""
        guion = ("import sys; sys.path.insert(0, sys.argv[1]); from pathlib import Path; from cerebro import biblioteca, oficio; from laboratorio.encierro import encerrar; "
                 "encerrar(Path(sys.argv[2])); print(len(biblioteca.buscar('viborita')), any(f.startswith('De tu biblioteca') for f in oficio.en_contexto('haceme un juego de la viborita')))")
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, "-X", "utf8", "-c", guion, str(Path(biblioteca.__file__).parents[1]), d], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split(), ["1", "True"], r.stderr[-600:])

    def test_va_con_el_pedido_y_se_consulta(self):
        for pedido in ("haceme un juego de la viborita", "armame un tetris"):
            self.assertTrue(any(f.startswith("De tu biblioteca") for f in oficio.en_contexto(pedido)), pedido)
        e = Laboratorio(guion=[])
        self.assertIn("ReadAllText(string path", e.usar("consultar_guia", tema="File.ReadAllText").texto)
        self.assertIn("Result", e.usar("consultar_guia", tema="leer un número en rust").texto)


class DeUnaLinea(unittest.TestCase):
    def test_un_juego_con_nombre_alcanza(self):
        for si in ("haceme un juego de la viborita", "armame un tetris", "Haceme un juego de naves", "creame un juego simple de autos", "haceme el juego del ahorcado", "programame un pong", "haceme una página para mi negocio",
                   "hazme un clon de flappy bird"):
            self.assertTrue(oficio.pide_armar(si), si)
            self.assertIn(oficio.DECIDE, oficio.en_contexto(si), si)
        for no in ("armá un juego de preguntas", "abrí el juego de autos", "quiero jugar al tetris", "¿cómo hago un tetris?", "no me hagas un tetris", "haceme una página para mi cuaderno", "jugá conmigo al ahorcado",
                   "haceme un resumen de carreras universitarias"):
            self.assertFalse(oficio.pide_armar(no), no)

    def test_ve_con_que_programar(self):
        vistas = []
        lab = Laboratorio(guion=[lambda p: vistas.extend(h.nombre for h in p.herramientas) or usa("editar_codigo", ruta="index.html", despues="<!DOCTYPE html><html><body>hola</body></html>"),
                                 "Hice el juego en una sola página. Para jugar, abre index.html con doble clic y usa las flechas del teclado."])
        with contextlib.suppress(Exception):
            lab.decir("armame un tetris")
        self.assertIn("editar_codigo", vistas)

    def test_un_archivo_largo_entra_entero(self):
        lab = Laboratorio(guion=[])
        t, motor = lab.nuevo(), lab.motores.local
        comun = Charla(t, motor, "", [base.todas[n] for n in capacidades.SIEMPRE])
        programa = Charla(t, motor, "", [*comun.herramientas, base.todas["editar_codigo"]])
        self.assertEqual((comun.hasta, programa.hasta), (razonamiento._LARGO, razonamiento._UN_ARCHIVO))
        # Con poco contexto no puede usarlo todo para escribir: tiene que acordarse de qué le pidieron.
        for contexto, tope in ((65536, 8000), (32768, 8000), (16384, 5461), (4096, 1500)):
            self.assertEqual(motores.MotorOllama._tope(contexto, 8000), tope)
        self.assertEqual(motores.MotorOllama._tope(65536, 200), 200)

    def test_si_igual_se_corto_le_dice_como_seguir(self):
        with self.assertRaisesRegex(ValueError, "en partes"):
            base.todas["editar_codigo"].validar('{"ruta": "a.html", "despues": "' + "x" * 3000)
        with self.assertRaisesRegex(ValueError, "deben ser un objeto"):
            base.todas["editar_codigo"].validar("nada")


class PorSuCuenta(unittest.TestCase):
    """Estudia cuando nadie usa la PC, y se aparta cuando el usuario vuelve."""

    def setUp(self):
        self.quieta = 9999
        self.enterContext(mock.patch.object(curiosidad.entrada, "segundos_sin_usar", lambda: self.quieta))
        self.enterContext(mock.patch.object(curiosidad.energia, "enchufada", lambda: True))
        self.enterContext(mock.patch.object(red, "hay_internet", lambda *_: True))

    def orion(self, *temas, guion=None):
        self.lab = Laboratorio(guion=guion if guion is not None else [{"temas": list(temas)}])
        self.c = self.lab.curiosidad
        return self.lab

    def paso(self):
        self.c.revisar()
        if self.c._hilo:
            self.c._hilo.join(10)

    def estudios(self):
        return self.lab.trabajos.historial(10, "estudio")

    def pidio(self, *pedidos, estado="hecho"):
        for p in pedidos:
            self.lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado) VALUES (?, 'charla', ?, ?)", p, estado, curiosidad.ahora())

    def test_elige_y_estudia_una_vez_por_dia(self):
        lab = self.orion("Animaciones fluidas con canvas en juegos web")
        self.pidio("haceme un juego de naves")
        informe = {"tema": "x", "partes": [{"tema": "a", "respuesta": "b"}], "temario": ["a"], "resumen": "Aprendí a animar.", "ideas": []}
        with mock.patch.object(lab.investigador, "estudiar", return_value=informe) as estudiar:
            self.paso()
            lab.hasta(lambda: self.estudios() and self.estudios()[0]["estado"] == "hecho")
            self.assertEqual(estudiar.call_args.args[0], "Animaciones fluidas con canvas en juegos web")
            self.paso()
        self.assertEqual(len(self.estudios()), 1)
        self.assertEqual(lab.preguntas, [])
        self.assertTrue(next(e for e in lab.eventos if e["tipo"] == "trabajo" and e["origen"] == "estudio")["callado"])  # no suena de madrugada

    def test_cuando_no(self):
        lab = self.orion(guion=[])
        self.quieta = 60
        self.paso()
        self.quieta = 9999
        for clave, no, si in (("estudiar_solo", False, True), ("recordar", False, True), ("privado.activo", True, False)):
            lab.poner(clave, no)
            self.paso()
            lab.poner(clave, si)
        self.c.otro_trabaja = lambda: True
        self.paso()
        self.c.otro_trabaja = lambda: False
        with mock.patch.object(red, "hay_internet", lambda *_: False):
            self.paso()
        self.assertEqual((self.estudios(), lab.modelo.pedidos), ([], []))

    def test_si_vuelve_se_aparta_y_despues_sigue(self):
        lab = self.orion("Cómo funciona un motor de física en dos dimensiones")
        self.pidio("haceme un juego de autos")
        with mock.patch.object(lab.investigador, "estudiar", lambda tema, minutos, t, id=None, seguir=False: t.dormir(30)):
            self.paso()
            lab.hasta(lambda: self.estudios() and self.estudios()[0]["estado"] == "en curso")
            self.quieta = 2
            self.c.revisar()
            lab.hasta(lambda: self.estudios()[0]["estado"] == "en pausa")
            self.assertEqual(self.estudios()[0]["motivo"], curiosidad.VOLVISTE)
            self.quieta = 100
            self.c.revisar()
            self.assertEqual(self.estudios()[0]["estado"], "en pausa")  # recién se fue: todavía no
            self.quieta = 9999
            self.c.revisar()
            lab.hasta(lambda: self.estudios()[0]["estado"] == "en curso")
            lab.poner("estudiar_solo", False)
            self.quieta = 2
            self.c.revisar()
            lab.hasta(lambda: self.estudios()[0]["estado"] == "en pausa")
            self.c.revisar()
            self.assertEqual(self.estudios()[0]["estado"], "cancelado")

    def test_nada_privado_sale_a_internet(self):
        lab = self.orion("Tratamientos para la depresión y la ansiedad", "Cómo pagar deudas con el banco rápido", "Errores comunes en el proyecto Faro de Ana")
        self.pidio("haceme una web para mi negocio", "me siento con depresión", "mi contraseña es perro1234", "cuánto le debo al banco")
        with mock.patch.object(lab.proyectos, "lista", lambda: [{"nombre": "Faro", "carpeta": "x"}]):
            tema = self.c.elegir(lab.nuevo())
        self.assertTrue(tema.startswith("lo último y las buenas prácticas de"), tema)
        pedido = lab.modelo.pedidos[0].mensajes[0].texto
        self.assertIn("haceme una web para mi negocio", pedido)
        for x in ("depresión", "perro1234", "le debo"):
            self.assertNotIn(x, pedido)

    def test_no_repite_lo_que_ya_estudio(self):
        lab = self.orion("Cómo optimizar consultas en SQLite con índices", "Accesibilidad en formularios de páginas web")
        self.pidio("haceme una base de datos", "arreglá la consulta")
        lab.memoria.ejecutar("INSERT INTO investigaciones(tema, texto, momento, estado) VALUES ('Optimizar consultas de SQLite con índices', '', '2026', 'terminada')")
        self.assertEqual(self.c.elegir(lab.nuevo()), "Accesibilidad en formularios de páginas web")

    def test_sin_charlas_repasa_lo_suyo(self):
        lab = self.orion(guion=[])
        self.assertIn("juegos", self.c.elegir(lab.nuevo()))


if __name__ == "__main__":
    unittest.main()
