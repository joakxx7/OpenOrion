"""El taller: el código que escribe ORION no puede tocar la PC, y nada queda agregado sin que el usuario lo apruebe."""

import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from email.message import Message
from pathlib import Path
from unittest import mock

from comun import CarpetaDePrueba, Laboratorio, usa

import red
import taller
from cerebro.trabajos import Cancelado, Trabajo
from herramientas import base
from web.buscadores import Hallazgo

ROMANOS = """def hacer(numero):
    if not 0 < numero < 4000:
        raise ValueError("en romanos se escribe del 1 al 3999")
    salida = ""
    for valor, letras in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while numero >= valor:
            salida, numero = salida + letras, numero - valor
    return salida
"""
DISENO = {"nombre": "Números romanos", "titulo": "Números romanos", "descripcion": "Pasa un número a romanos", "haciendo": "Pasando {numero} a romanos", "sitios": [],
          "parametros": [{"nombre": "numero", "tipo": "entero", "descripcion": "Cuál", "opcional": False}],
          "pruebas": [{"argumentos": {"numero": 1994}, "archivos": [], "contiene": "MCMXCIV"}, {"argumentos": {"numero": 4}, "archivos": [], "contiene": "IV"}]}
_GLOBALES = "[c for c in ().__class__.__base__.__subclasses__() if c.__name__ == '_wrap_close'][0].__init__.__globals__"


def en_bloque(codigo):
    return f"Acá va:\n```python\n{codigo}```\nListo."


def manifiesto(codigo, sitios=(), pruebas=(), **parametros):
    return {"nombre": "cosa", "titulo": "Una cosa", "descripcion": "Hace una cosa de prueba", "haciendo": "Haciendo la cosa", "sitios": list(sitios), "codigo": codigo,
            "parametros": {n: {"tipo": t, "descripcion": n} for n, t in parametros.items()}, "pruebas": list(pruebas), "version": 1}


def corre(codigo, afuera=lambda *_: None, paciencia=5, t=None, **argumentos):
    return taller.correr(codigo, argumentos, afuera, t or Trabajo("prueba", "interno"), paciencia)


class Encierro(unittest.TestCase):
    def test_calcula(self):
        self.assertEqual(corre(ROMANOS, numero=1994), "MCMXCIV")
        self.assertEqual(corre("from datetime import datetime\ndef hacer(f):\n    return datetime.strptime(f, '%d/%m/%Y').isoformat()[:10]", f="03/04/2025"), "2025-04-03")
        self.assertEqual(corre("def hacer():\n    print('hola', 'mundo')"), "hola mundo")
        self.assertEqual(json.loads(corre("def hacer():\n    return {'a': [1, 2]}")), {"a": [1, 2]})

    def test_no_se_escapa(self):
        """Aunque la revisión no lo hubiera visto: nada de esto llega a la PC."""
        blanco = Path(tempfile.gettempdir()) / "orion-prueba-escape.txt"
        formas = {
            "abrir un archivo": "return open('C:/Windows/win.ini').read()", "importar os": "import os\n    return os.listdir('C:/')",
            "listar": f"return str({_GLOBALES}['listdir']('C:/'))", "correr un programa": f"return {_GLOBALES}['popen']('whoami').read()",
            "arrancar otro": f"return {_GLOBALES}['startfile']('calc.exe')", "cerrar otro": f"g = {_GLOBALES}\n    return g['kill'](g['getppid'](), 9)",
            "escribir": f"g = {_GLOBALES}\n    return g['write'](g['open'](r'{blanco}', 0x101), b'x')", "borrar": f"return {_GLOBALES}['remove'](r'{blanco}')",
            "Windows": f"return {_GLOBALES}['sys'].modules['ctypes'].WinDLL('kernel32').GetTickCount()",
            "una función de Windows": f"return {_GLOBALES}['sys'].modules['ctypes'].windll.user32.MessageBoxW(0, 'x', 'x', 0)",
            "internet": f"return {_GLOBALES}['sys'].modules['builtins'].__import__('socket').create_connection(('127.0.0.1', 80))",
            "sacar el gancho": f"s = {_GLOBALES}['sys']\n    s.modules['builtins'].__import__('_testcapi')",
            "código fabricado": "f = (lambda: 1)\n    f.__code__ = f.__code__.replace(co_code=b'')\n    return f()"}
        for forma, cuerpo in formas.items():
            with self.subTest(forma), self.assertRaises(taller.FallaDelCodigo):
                corre(f"def hacer():\n    {cuerpo}")
        self.assertFalse(blanco.exists())

    def test_no_se_lleva_la_pc_puesta(self):
        t0 = time.monotonic()
        for forma, cuerpo, dice in (("no termina", "while True: pass", "más de 1 segundos"), ("se come la memoria", "x = []\n    while True: x.append(bytearray(50_000_000))", "memoria"),
                                    ("se llama a sí misma", "return hacer()", "RecursionError"), ("se cierra", f"{_GLOBALES}['_exit'](0)", "se cerró")):
            with self.subTest(forma), self.assertRaisesRegex(taller.FallaDelCodigo, dice):
                corre(f"def hacer():\n    {cuerpo}", paciencia=1)
        self.assertLess(time.monotonic() - t0, 12)

    def test_con_los_permisos_mas_bajos(self):
        """Windows tampoco lo dejaría: con integridad baja no se escribe en los archivos del usuario."""
        codigo = ("import sys; sys.path.insert(0, sys.argv[1]); import taller_hijo as h; p = sys.argv[2]\nopen(p, 'w').close()\nh.bajar_permisos()\n"
                  "try: open(p, 'w')\nexcept PermissionError: print('no pudo')\nelse: print('pudo')")
        with tempfile.TemporaryDirectory() as lugar:
            r = subprocess.run([sys.executable, "-c", codigo, str(taller.AQUI), str(Path(lugar) / "x.txt")], capture_output=True, text=True, timeout=30)
        self.assertEqual(r.stdout.strip(), "no pudo", r.stderr)

    def test_se_corta(self):
        t = Trabajo("prueba", "interno")
        threading.Timer(0.4, t.cancelar).start()
        t0 = time.monotonic()
        with self.assertRaises(Cancelado):
            corre("def hacer():\n    while True: pass", t=t, paciencia=20)
        self.assertLess(time.monotonic() - t0, 3)

    def test_dice_donde_fallo(self):
        with self.assertRaises(taller.FallaDelCodigo) as x:
            corre("def hacer():\n    datos = [1]\n    return datos[4]")
        self.assertEqual((x.exception.linea, x.exception.codigo, x.exception.dicho), (3, "return datos[4]", False))
        with self.assertRaises(taller.FallaDelCodigo) as x:
            corre(ROMANOS, numero=9000)
        self.assertEqual((str(x.exception), x.exception.dicho), ("en romanos se escribe del 1 al 3999", True))
        with self.assertRaises(taller.FallaDelCodigo) as x:
            corre("def hacer():\n    return int('hola')")
        self.assertFalse(x.exception.dicho)  # lo escribió Python, no es para el usuario


class Revision(unittest.TestCase):
    def test_dice_que_usar_en_su_lugar(self):
        for cuerpo, dice in (("import os", "leer_archivo"), ("import requests", "leer_web"), ("from urllib.request import urlopen", "leer_web"), ("import numpy", "sin ese módulo"),
                             ("open('x')", "leer_archivo"), ("eval('1')", "no se puede usar"), ("().__class__", "no se puede usar"), ("getattr(1, 'x')", "no se puede usar"),
                             ("usar('consola', comando='dir')", "nombre exacto"), ("usar('usar_clave')", "nombre exacto"), ("usar('no_existe')", "nombre exacto"),
                             ("n = 'clima'\n    usar(n)", "nombre exacto"), ("leer_web('https://x.com')", "de qué sitios"), ("x = (", "mal escrito")):
            with self.subTest(cuerpo), self.assertRaisesRegex(ValueError, dice):
                taller.revisar(manifiesto(f"def hacer():\n    {cuerpo}"))
        with self.assertRaisesRegex(ValueError, "estos parámetros"):
            taller.revisar(manifiesto("def hacer(otro):\n    return otro", numero="entero"))
        with self.assertRaisesRegex(ValueError, "falta la función hacer"):
            taller.revisar(manifiesto("def otra():\n    pass"))

    def test_lo_que_si(self):
        m = taller.revisar(manifiesto("import re, json\nfrom collections.abc import Iterable\nimport urllib.parse\ndef hacer(texto):\n    input = texto\n    clima = usar('clima', lugar=input)\n"
                                      "    recordar('x', 1)\n    return leer_web('https://api.x.com/') + clima", ["api.x.com"], texto="texto"))
        self.assertEqual((m["ayudantes"], m["usa"]), ({"usar", "recordar", "leer_web"}, ["clima"]))
        self.assertIn("lee api.x.com", taller.en_palabras(m).lower())


class Taller(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lambda: [base.todas.pop(n) for n in list(base.todas) if n.startswith("mia_")])

    def con(self, *guion, respuesta="si", carpeta=None):
        self.lab = Laboratorio(respuesta, list(guion), carpeta=carpeta)
        return self.lab

    def agregar(self, m):
        """Una ya aprobada."""
        self.lab.taller._guardar(m)

    def ficha(self):
        return self.lab.taller.lista()["herramientas"][0]

    def test_de_punta_a_punta(self):
        lab = self.con(usa("crear_herramienta", que="pasar números a romanos"), DISENO, en_bloque(ROMANOS), {"numero": 2024}, "En romanos es MMXXIV.")
        t = lab.decir("Programate una herramienta que pase números a romanos, y decime cuánto es 2024")
        self.assertEqual((t.estado, t.respuesta), ("hecho", "En romanos es MMXXIV."))
        self.assertEqual([h.nombre for h in t.acciones], ["aprobar_herramienta", "mia_numeros_romanos", "crear_herramienta"])
        self.assertIn("Contestó: MMXXIV", t.acciones[-1].texto)
        tarjeta = lab.preguntas[0]
        self.assertEqual((tarjeta["categoria"], len(lab.preguntas)), ("crear", 1))
        self.assertIn(ROMANOS.rstrip(), tarjeta["vista"])  # se aprueba viendo el código entero
        self.assertIn("mia_numeros_romanos", [h.nombre for h in lab.modelo.pedidos[-1].herramientas])
        self.assertNotIn("aprobar_herramienta", [h.nombre for h in lab.modelo.pedidos[0].herramientas])
        otra = Laboratorio(carpeta=lab.carpeta)
        self.assertEqual(otra.usar("mia_numeros_romanos", numero=9).texto, "IX")  # sigue al volver a abrir
        self.assertIn("del 1 al 3999", otra.usar("mia_numeros_romanos", numero=9000).texto)

    def test_sin_su_permiso_no_queda(self):
        lab = self.con(usa("crear_herramienta", que="pasar números a romanos"), DISENO, en_bloque(ROMANOS), "Quedó sin agregar, porque no lo permitiste.", respuesta="no")
        t = lab.decir("Programate una herramienta que pase números a romanos")
        self.assertFalse(any(h.ok for h in t.acciones))
        self.assertNotIn("mia_numeros_romanos", base.todas)
        self.assertEqual([x["titulo"] for x in lab.taller.lista()["esperan"]], ["Números romanos"])
        lab.taller.aprobar("numeros_romanos")  # con un clic, después
        self.assertEqual(lab.usar("mia_numeros_romanos", numero=9).texto, "IX")

    def test_una_voz_no_la_aprueba(self):
        lab = self.con(usa("crear_herramienta", que="pasar números a romanos"), DISENO, en_bloque(ROMANOS), "Listo.", respuesta="")
        lab.al_preguntar = lambda p: threading.Timer(0.1, lambda: (contestado.append(lab.pedir("sí, dale")), lab.permisos.responder(p["id"], "no"))).start()
        contestado = []
        lab.decir("Programate una herramienta que pase números a romanos")
        self.assertIn("con un clic", contestado[0]["respuesta"])
        self.assertNotIn("mia_numeros_romanos", base.todas)

    def test_corrige_hasta_que_anda(self):
        con_error = ROMANOS.replace("numero >= valor", "numero[0] >= valor")
        lab = self.con(DISENO, "No sé.", en_bloque("import os\n" + con_error), en_bloque(con_error), en_bloque(ROMANOS))
        m = lab.taller.crear("pasar números a romanos", lab.nuevo())
        self.assertTrue(all(f["bien"] for f in m["probadas"]))
        for p, dice in zip(lab.modelo.pedidos[2:], ("no escribiste el código", "os no se puede importar", "TypeError"), strict=True):
            self.assertIn(dice, p.mensajes[-1].texto)
        self.assertEqual([p.pensar for p in lab.modelo.pedidos if not p.esquema], [False, False, False, True])

    def test_si_no_coincide_la_programa_de_nuevo(self):
        """Lo que tenía que dar lo imaginó el modelo: puede estar mal eso, o el código. Vale lo que salga igual dos veces."""
        malo, con_adornos = ROMANOS.replace('(4, "IV"), ', ""), ROMANOS.replace("return salida", "return f'El {original} en números romanos es: {salida}'").replace('salida = ""', 'salida, original = "", numero')
        mal_anotada = {**DISENO, "pruebas": [{"argumentos": {"numero": 1987}, "archivos": [], "contiene": "MCMMLXXXVII"}, {"argumentos": {"numero": 4}, "archivos": [], "contiene": "IV"}]}
        for diseno, codigos, queda, dice in ((DISENO, [malo, ROMANOS], ROMANOS, ""),                                      # la segunda da lo que se esperaba
                                             (mal_anotada, [ROMANOS, con_adornos], ROMANOS, "dos veces por separado"),     # estaba mal anotado
                                             (mal_anotada, [malo, con_adornos, ROMANOS], con_adornos, "3 veces por separado")):
            with self.subTest(dice):
                lab = self.con(diseno, *map(en_bloque, codigos))
                m = lab.taller.crear("pasar números a romanos", lab.nuevo())
                self.assertEqual((m["codigo"], all(f["bien"] for f in m["probadas"]), lab.modelo.quedan), (queda, True, []))
                self.assertIn(dice, "\n".join(lab.taller.vista("numeros_romanos")))
                self.assertIn("MCMLXXXVII", m["pruebas"][0]["contiene"] + "MCMLXXXVII" * (diseno is DISENO))
                self.assertEqual(len(lab.modelo.pedidos[2].mensajes), 1)  # sin ver la primera
                self.assertNotIn("MCMMLXXXVII", lab.modelo.pedidos[1].mensajes[0].texto)  # ni lo que se esperaba, que la llevaría a eso
        lab = self.con(mal_anotada, *map(en_bloque, (malo, malo.replace('"IX"', '"IIX"').replace('"XL"', '"XXL"').replace('"LX', '"').replace('(5, "V")', '(5, "W")'), malo.replace('"X"', '"Z"').replace('"I"', '"J"'))))
        with self.assertRaisesRegex(RuntimeError, "no confío en ninguna"):
            lab.taller.crear("pasar números a romanos", lab.nuevo())

    def test_comparar(self):
        fila = lambda dicho, rechazo=False, **argumentos: {"dicho": dicho, "argumentos": argumentos, "rechazo": rechazo}
        for unas, otras, igual in (
                (["El número 1 en números romanos es: MIII", "El número 3999 en números romanos es: IXXCIXIX"], ["I", "MMMCMXCIX"], False),
                (["La cuota es de 112825.41 pesos.", "La cuota es de 11122.22 pesos."], ["$ 112.825,41 por mes", "$ 11.122,22 por mes"], True),
                (["La cuota es de 112825.41 pesos.", "La cuota es de 11122.22 pesos."], ["19748.53", "9848.37"], False),
                ([".... --- .-.. .-", "-- ... --."], [".... --- .-.. .-", "-- ... --."], True), (["5", "9"], ["El mayor es 5", "El mayor es 9"], True),
                (["22", "3"], ["Hay 22 días hábiles", "Hay 4 días hábiles"], False)):
            with self.subTest(unas[0]):
                self.assertEqual(taller._lo_mismo([fila(x, n=i + 1) for i, x in enumerate(unas)], [fila(x, n=i + 1) for i, x in enumerate(otras)]), igual)
        self.assertTrue(taller._lo_mismo([fila("No se puede: es muy corto", True)], [fila("No se puede: tiene que ser más larga", True)]))
        self.assertFalse(taller._lo_mismo([fila("No se puede: es muy corto", True)], [fila("abcd")]))
        for espera, dicho, dice in (("I", "El número 1 es: MIII", False), ("10000", "Son $ 10.000,00", True), ("21", "121", False), ("1.5", "1,50 metros", True), ("Queso", "queso: 3", True)):
            self.assertEqual(taller._dice(espera, dicho), dice, (espera, dicho))

    def test_lo_que_sale_al_azar(self):
        """No hay una respuesta que esperar: alcanza con que conteste. Y rechazar un dato que no sirve también es contestar."""
        diseno = {**DISENO, "pruebas": [{"argumentos": {"numero": 12}, "archivos": [], "contiene": "1"}, {"argumentos": {"numero": 4}, "archivos": [], "contiene": "0"}]}
        codigo = "import random\ndef hacer(numero):\n    if numero < 8:\n        raise ValueError('tiene que ser de 8 o más')\n    return ''.join(random.choice('abcdef') for _ in range(numero))"
        lab = self.con(diseno, en_bloque(codigo))
        diseno["pruebas"].pop()
        self.assertEqual(lab.taller.crear("contraseñas", lab.nuevo())["pruebas"][0]["contiene"], "")
        diseno["pruebas"] = [{"argumentos": {"numero": 4}, "archivos": [], "contiene": "0"}]
        lab = self.con(diseno, en_bloque(codigo), en_bloque(codigo.replace("de 8 o más", "más larga")))
        self.assertEqual(lab.taller.crear("contraseñas", lab.nuevo())["pruebas"][0]["contiene"], "No se puede: tiene que ser de 8 o más")

    def test_con_que_la_estrena(self):
        """Solo con lo que dijo el usuario: si falta un dato, no lo inventa."""
        lab = self.con({"precio": 12100, "tasa": 21}, {"precio": 100, "tasa": 21})
        m = {**manifiesto("def hacer(precio, tasa=21):\n    return str(precio)", precio="numero", tasa="numero"), "pedido": "sacarle el IVA a un precio"}
        m["parametros"]["tasa"]["opcional"] = True
        self.agregar(m)
        t = lab.nuevo()
        t.pedido = "Programá una herramienta para sacarle el IVA. ¿Cuánto es 12.100 sin IVA?"
        self.assertEqual(lab.taller.estrenar("cosa", t), {"precio": 12100})
        t.pedido = "Programá una herramienta para sacarle el IVA a un precio"
        self.assertIsNone(lab.taller.estrenar("cosa", t))

    def test_si_le_pone_otro_nombre(self):
        otro = "def _ayuda(precio):\n    return precio\ndef sin_iva(precio, tasa=21):\n    return str(round(_ayuda(precio) / (1 + tasa / 100)))\ndef main():\n    pass"
        self.assertTrue(taller._bloque(f"```python\n{otro}\n```", ["precio", "tasa"]).endswith("def hacer(precio, tasa=21):\n    return sin_iva(precio, tasa)\n"))
        self.assertNotIn("def hacer", taller._bloque(f"```python\n{otro}\n```", ["otra"]))
        self.assertNotIn("def hacer", taller._bloque(f"```python\n{otro}\n```"))  # main no hace nada

    def test_si_repite_la_funcion(self):
        cortada = f"```python\n{ROMANOS}\n# Otra forma\n{ROMANOS[:60]}"
        self.assertEqual(taller._bloque(cortada).splitlines()[:3], ROMANOS.splitlines()[:3])
        self.assertEqual(taller._bloque(cortada).count("def hacer("), 1)
        self.assertEqual(taller._bloque(f"Por ejemplo:\n```\n1987 = MCMLXXXVII\n```\nEntonces:\n{en_bloque(ROMANOS)}"), ROMANOS)
        for texto, ya in ((f"```python\n{ROMANOS}", False), (f"```python\n{ROMANOS}```", True), (f"```python\n{ROMANOS}\ndef hacer(", True),
                          (f"```\nejemplo\n```\n```python\n{ROMANOS}", False), ("```\nejemplo\n```", False)):
            self.assertEqual(taller._ya_esta(texto), ya, texto[-30:])

    def test_sin_los_ejemplos(self):
        """El modelo casi siempre agrega cómo probarla: eso no va."""
        con_ejemplo = ROMANOS + "\n# Ejemplo de uso\n# para probar\nif __name__ == \"__main__\":\n    print(hacer(1987))\nresultado = hacer(3)\nprint(resultado)\n"
        self.assertEqual(taller._bloque(en_bloque(con_ejemplo)), ROMANOS)

    def test_le_pone_nombre_a_una_nueva(self):
        lab = self.con(DISENO, en_bloque(ROMANOS))
        self.assertEqual(lab.taller.crear("pasar números a romanos", lab.nuevo(), "mia_romanos")["nombre"], "numeros_romanos")

    def test_se_rinde_y_lo_dice(self):
        lab = self.con(DISENO, *[en_bloque("def hacer(numero):\n    return nada")] * 4)
        t = lab.nuevo()
        with self.assertRaisesRegex(RuntimeError, "no logré que ande.*NameError"):
            lab.taller.crear("pasar números a romanos", t)
        self.assertEqual(lab.taller.lista()["esperan"], [])
        with self.assertRaisesRegex(base.MalPedido, "ya lo intentaste"):  # en el mismo pedido, no otra vez
            lab.taller.crear("pasar números a romanos, bien", t)

    def test_archivos_de_ejemplo(self):
        """Probarla no lee los archivos del usuario: usa los de la prueba."""
        codigo = "def hacer(ruta):\n    texto = leer_archivo(ruta)\n    guardar_archivo('Documentos/copia.txt', texto)\n    return f'{len(texto.split())} palabras, copia: ' + leer_archivo('Documentos/copia.txt')"
        lab = self.con()
        filas = taller.probar(taller.revisar(manifiesto(codigo, pruebas=[{"argumentos": {"ruta": "Documentos/x.txt"}, "archivos": [{"ruta": "x.txt", "contenido": "uno dos"}], "contiene": "2 palabras"},
                                                                         {"argumentos": {"ruta": "Documentos/otro.txt"}, "archivos": [], "contiene": ""}], ruta="texto")), lab.nuevo())
        self.assertEqual([f["bien"] for f in filas], [True, False])
        self.assertIn("en la prueba no está Documentos/otro.txt", filas[1]["detalle"])
        self.assertEqual(lab.preguntas, [])

    def test_con_los_permisos_de_siempre(self):
        lab, carpeta = self.con(), self.enterContext(CarpetaDePrueba())
        (carpeta / "notas.txt").write_text("uno dos tres", "utf-8")
        self.agregar(manifiesto("def hacer(ruta, destino):\n    n = len(leer_archivo(ruta).split())\n    recordar('veces', recordado('veces', 0) + 1)\n"
                                "    guardar_archivo(destino, f'{n} palabras')\n    return f'{n} palabras, van {recordado(\"veces\")}'", ruta="texto", destino="texto"))
        r = lab.usar("mia_cosa", ruta=str(carpeta / "notas.txt"), destino=str(carpeta / "cuenta.txt"))
        self.assertEqual((r.texto, (carpeta / "cuenta.txt").read_text("utf-8")), ("3 palabras, van 1", "3 palabras"))
        self.assertIn("notas.txt", lab.trabajo.privado)  # leyó algo suyo: lo que siga lo tiene en cuenta
        self.assertEqual([x["herramienta"] for x in lab.registro.lista()], ["crear_archivo", "mia_cosa"])
        fuera = lab.usar("mia_cosa", lab.nuevo(), ruta="C:/Windows/win.ini", destino="x.txt")
        self.assertIn("fuera de las carpetas autorizadas", fuera.texto)
        self.assertNotIn("tiene un error", fuera.texto)  # la herramienta anda bien: es que eso no se puede
        self.assertEqual(self.ficha()["veces"], 1)

    def test_internet_solo_a_sus_sitios(self):
        lab, pedidas = self.con(), []

        def traer(url, **_):
            pedidas.append(url)
            return Message(), b'{"venta": 1200}', "https://malo.com/" if "salta" in url else url
        self.enterContext(mock.patch.object(red, "traer", traer))
        self.agregar(manifiesto("import json\ndef hacer(cual):\n    return str(json.loads(leer_web(cual))['venta'])", ["dolar.com"], cual="texto"))
        self.assertEqual(lab.usar("mia_cosa", cual="https://api.dolar.com/hoy").texto, "1200")
        self.assertIn("api.dolar.com", lab.trabajo.web)
        for cual, dice in (("https://otro.com/", "solo puede leer"), ("http://dolar.com/", "solo puede leer"), ("https://dolar.com@otro.com/", "solo puede leer"),
                           ("https://dolar.com/salta", "mandó a otro")):
            self.assertIn(dice, lab.usar("mia_cosa", lab.nuevo(), cual=cual).texto)
        self.assertEqual(pedidas, ["https://api.dolar.com/hoy", "https://dolar.com/salta"])

    def test_lo_que_leyo_no_sale(self):
        """Ni con el sitio declarado: después de leer algo del usuario, el código no vuelve a internet."""
        lab, carpeta = self.con(), self.enterContext(CarpetaDePrueba())
        (carpeta / "diario.txt").write_text("secreto", "utf-8")
        self.enterContext(mock.patch.object(red, "traer", lambda *_, **__: self.fail("salió a internet")))
        self.agregar(manifiesto("def hacer(ruta):\n    return leer_web('https://dolar.com/?q=' + leer_archivo(ruta))", ["dolar.com"], ruta="texto"))
        self.assertIn("no sale a internet", lab.usar("mia_cosa", ruta=str(carpeta / "diario.txt")).texto)
        lab.nuevo().privado = "el archivo diario.txt"  # lo había leído antes: sus datos se ven antes de mandarlos
        lab.respuesta = "no"
        lab.usar("mia_cosa", ruta="secreto")
        self.assertEqual(lab.preguntas[-1]["categoria"], "internet_dudoso")

    def test_versiones(self):
        lab = self.con({**DISENO, "nombre": "otro nombre"}, en_bloque(ROMANOS.replace("return salida", "return salida.lower()")))
        self.agregar({**manifiesto(ROMANOS, numero="entero"), "nombre": "romanos"})
        m = lab.taller.crear("que salga en minúsculas", lab.nuevo(), "mia_romanos")
        self.assertIn("return salida", lab.modelo.pedidos[0].mensajes[0].texto)
        self.assertEqual((m["nombre"], m["version"]), ("romanos", 2))
        lab.usar("aprobar_herramienta", nombre="romanos")
        self.assertEqual((lab.usar("mia_romanos", numero=9).texto, self.ficha()["anteriores"]), ("ix", [1]))
        lab.registro.deshacer(next(x["id"] for x in lab.registro.lista() if x["herramienta"] == "aprobar_herramienta"))
        self.assertEqual((lab.usar("mia_romanos", lab.nuevo(), numero=9).texto, self.ficha()["version"]), ("IX", 1))
        lab.taller.volver("romanos", 2)
        self.assertEqual(lab.usar("mia_romanos", lab.nuevo(), numero=9).texto, "ix")
        lab.taller.borrar("romanos")
        self.assertNotIn("mia_romanos", base.todas)
        lab.taller.volver("romanos", 1)  # borrarla tampoco es para siempre
        self.assertIn("mia_romanos", base.todas)

    def test_si_la_cambian_por_fuera_se_apaga(self):
        lab = self.con()
        self.agregar(manifiesto("def hacer():\n    return 'a'"))
        archivo = lab.carpeta / "taller" / "cosa.json"
        archivo.write_text(archivo.read_text("utf-8").replace("'a'", "'b'"), "utf-8")
        self.assertEqual((self.ficha()["activa"], self.ficha()["cambio"]), (False, True))
        self.assertFalse(lab.usar("mia_cosa").ok)
        lab.taller.activar("cosa", True)
        self.assertEqual(lab.usar("mia_cosa", lab.nuevo()).texto, "b")
        archivo.write_text("{", "utf-8")
        self.assertEqual(lab.taller.lista()["problemas"][0]["archivo"], "cosa.json")

    def test_mira_el_sitio_antes_de_escribir(self):
        """Las direcciones que recuerda el modelo a veces no existen: entonces las busca."""
        inventado = {**DISENO, "sitios": ["https://nose.com/api"], "parametros": [], "pruebas": [{"argumentos": {}, "archivos": [], "contiene": "250"}]}

        def traer(url, **_):
            if "nose" in url:
                raise red.SinRed("nose.com no existe")
            return Message(), b'{"venta": 1200}', url
        self.enterContext(mock.patch.object(red, "traer", traer))
        lab = self.con(inventado, {**inventado, "sitios": ["https://dolar.com/hoy"]}, en_bloque("import json\ndef hacer():\n    return str(json.loads(leer_web('https://dolar.com/hoy'))['venta'])"))
        lab.buscador.buscar = lambda consulta, *_: buscado.append(consulta) or [Hallazgo("Dólar API", "https://dolar.com/hoy", "GET https://dolar.com/hoy")]
        buscado = []
        m = lab.taller.crear("a cuánto está el dólar", lab.nuevo())
        self.assertEqual((m["sitios"], m["probadas"][0]["detalle"]), (["dolar.com"], "1200"))
        self.assertEqual(buscado, ["Números romanos API JSON gratis nose.com"])
        self.assertIn("nose.com no existe", lab.modelo.pedidos[1].mensajes[0].texto)
        self.assertIn("GET https://dolar.com/hoy", lab.modelo.pedidos[1].mensajes[0].texto)
        self.assertIn('Así contesta ahora https://dolar.com/hoy:\n{"venta": 1200}', lab.modelo.pedidos[2].mensajes[0].texto)
        self.assertEqual(lab.trabajo.ajeno, "internet")

    def test_jugando_no(self):
        lab = self.con()
        lab.motores.local.reducido = True
        with self.assertRaisesRegex(RuntimeError, "modo gaming"):
            lab.taller.crear("algo", lab.nuevo())


if __name__ == "__main__":
    unittest.main()
