"""Pasarle archivos y proyectos a la charla, ver qué les cambia, que lo explique, y que nada de lo que lee le dé órdenes."""

import json
import os
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from comun import CASA, CarpetaDePrueba, Laboratorio, usa

import cambios
from adjuntos import Adjuntos
from cerebro import decision, verificacion
from cerebro.ejecutor import _de_mas
from cerebro.motores import ErrorMotor
from herramientas import base
from windows import carpetas, dialogos


def _hecho(nombre, ok=True, cambia=False, texto=""):
    return SimpleNamespace(nombre=nombre, ok=ok, cambia=cambia, texto=texto, interno=False, impedido=False, argumentos={}, accion=nombre, comprobado=None)


def _temporales(caso):
    """Las pruebas trabajan en la carpeta temporal, que está en AppData: ahí ORION no toca nada."""
    caso.enterContext(mock.patch.object(carpetas, "_RESERVADAS", carpetas._RESERVADAS - {"appdata"}))


class Comparar(unittest.TestCase):
    def test_lo_que_saca_y_lo_que_pone(self):
        puso, saco, filas = cambios.comparar("uno\ndos\ntres\ncuatro\ncinco", "uno\ndos\nTRES\ncuatro\ncinco")
        self.assertEqual((puso, saco), (1, 1))
        self.assertEqual([[s, x] for s, _, x in filas], [[" ", "uno"], [" ", "dos"], ["-", "tres"], ["+", "TRES"], [" ", "cuatro"], [" ", "cinco"]])
        self.assertEqual([n for _, n, _ in filas], [1, 2, 3, 3, 4, 5])

    def test_dos_lugares_lejos_no_muestran_el_medio(self):
        a = [f"linea {n}" for n in range(60)]
        b = [*a]
        b[5], b[50] = "otra", "distinta"
        puso, saco, filas = cambios.comparar("\n".join(a), "\n".join(b))
        self.assertEqual((puso, saco), (2, 2))
        self.assertEqual(sum(f[0] == "…" for f in filas), 1)
        self.assertLess(len(filas), 16)

    def test_nuevo_vacio_e_igual(self):
        self.assertEqual(cambios.comparar(None, "a\nb")[:2], (2, 0))
        self.assertEqual(cambios.comparar("a\nb", "a\nb"), (0, 0, []))
        self.assertEqual(cambios.comparar("a\nb", "")[1], 2)

    def test_reconstruye_cualquier_cambio(self):
        """Con lo que se muestra alcanza para saber cómo quedó: ninguna línea se pierde ni se repite."""
        import random
        azar = random.Random(7)
        for _ in range(300):
            a = [azar.choice("abcde") for _ in range(azar.randrange(1, 14))]
            b = [azar.choice("abcde") if azar.random() < .3 else x for x in a if azar.random() > .15] or ["z"]
            puso, saco, filas = cambios.comparar("\n".join(a), "\n".join(b))
            self.assertEqual(len(b) - len(a), puso - saco)
            for signo, n, x in filas:
                if signo in "+ ":
                    self.assertEqual(b[n - 1], x)
                elif signo == "-":
                    self.assertEqual(a[n - 1], x)
            nuevas = [n for s, n, _ in filas if s in "+ "]
            self.assertEqual(nuevas, sorted(set(nuevas)))

    def test_uno_enorme_no_se_cuelga(self):
        desde = time.monotonic()
        puso, saco, _ = cambios.comparar("\n".join(map(str, range(40_000))), "\n".join(str(n * 7 + 1) for n in range(40_000)))
        self.assertLess(time.monotonic() - desde, 2)
        self.assertEqual(puso, saco)

    def test_varias_veces_el_mismo_compara_con_el_principio(self):
        avisos = []
        t = SimpleNamespace(cambios={}, emitir=lambda tipo, **d: avisos.append((tipo, d)))
        cambios.mostrar(t, r"C:\x\a.py", "uno\ndos", "uno\nDOS")
        cambios.mostrar(t, r"C:\x\a.py", "uno\nDOS", "UNO\nDOS")
        self.assertEqual([(d["puso"], d["saco"]) for _, d in avisos], [(1, 1), (2, 2)])
        self.assertEqual(avisos[0][1]["nombre"], "a.py")
        cambios.mostrar(t, r"C:\x\a.py", "UNO\nDOS", "uno\ndos")
        self.assertEqual((avisos[-1][1]["puso"], avisos[-1][1]["filas"]), (0, []))


class Pasarle(unittest.TestCase):
    def setUp(self):
        _temporales(self)
        self.afuera = CASA / f"afuera-{time.time_ns():x}"  # fuera de las carpetas permitidas
        self.afuera.mkdir()

    def pasar(self, lab, pedido, *rutas):
        ids = [lab.adjuntos.sumar(str(r))["id"] for r in rutas]
        return lab.decir(pedido, **lab.adjuntos.dar(ids))

    def test_lee_y_cambia_uno_de_afuera_de_sus_carpetas(self):
        a = self.afuera / "precios.py"
        a.write_text("IVA = 10\nTOTAL = 5\n", "utf-8")
        lab = Laboratorio(guion=[usa("leer_codigo", ruta="precios.py"), usa("editar_codigo", ruta="precios.py", antes="IVA = 10", despues="IVA = 21"),
                                 "Cambié el IVA de 10 a 21 en precios.py, porque me lo pediste. Vas a notar que los totales salen más altos. No lo probé."])
        t = self.pasar(lab, "poné el IVA en 21", a)
        self.assertEqual(t.estado, "hecho", t.respuesta)
        self.assertIn("IVA = 21", a.read_text("utf-8"))
        self.assertIn("precios.py", lab.modelo.pedidos[0].mensajes[-1].texto + str(lab.modelo.pedidos[0].mensajes[-1].contexto))
        [cambio] = [e for e in lab.eventos if e["tipo"] == "cambio"]
        self.assertEqual((cambio["puso"], cambio["saco"], cambio["nuevo"]), (1, 1, False))

    def test_sin_pasarselo_sigue_sin_poder(self):
        a = self.afuera / "secreto.txt"
        a.write_text("hola", "utf-8")
        lab = Laboratorio(guion=[])
        self.assertFalse(lab.usar("leer_archivo", ruta=str(a)).ok)
        (self.afuera / "otro.txt").write_text("chau", "utf-8")
        lab.adjuntos.dar([lab.adjuntos.sumar(str(a))["id"]])
        self.assertTrue(lab.usar("leer_archivo", ruta=str(a)).ok)
        self.assertFalse(lab.usar("leer_archivo", ruta=str(self.afuera / "otro.txt")).ok)  # el de al lado, no
        lab.adjuntos.olvidar()
        self.assertFalse(lab.usar("leer_archivo", ruta=str(a)).ok)  # otra charla

    def test_elegido_y_sin_mandar_no_autoriza_nada(self):
        a = self.afuera / f"nota-{time.time_ns():x}.txt"  # un nombre que no esté en ninguna otra carpeta
        a.write_text("hola", "utf-8")
        lab = Laboratorio(guion=[])
        id = lab.adjuntos.sumar(str(a))["id"]
        self.assertFalse(lab.usar("leer_archivo", ruta=a.name).ok)
        lab.adjuntos.quitar(id)
        self.assertEqual(lab.adjuntos.dar([id]), {})
        self.assertEqual(lab.adjuntos.dar([999]), {})

    def test_lo_de_windows_y_las_claves_no(self):
        lab = Laboratorio(guion=[])
        clave = self.afuera / ".ssh"
        clave.mkdir()
        (clave / "id").write_text("x")
        for ruta in (r"C:\Windows\win.ini", r"C:\Windows", "C:\\", str(Path.home()), str(clave / "id"), str(clave), r"\\servidor\algo.txt", str(self.afuera / "no-esta.txt"), "suelto.txt"):
            with self.subTest(ruta), self.assertRaises(ValueError):
                lab.adjuntos.sumar(ruta)

    def test_una_carpeta_con_codigo_queda_como_proyecto(self):
        p = self.afuera / "Tiendita"
        p.mkdir()
        (p / "package.json").write_text('{"name": "tiendita", "version": "1.0.0"}', "utf-8")
        (p / "app.js").write_text("let total = 0;\n", "utf-8")
        lab = Laboratorio(guion=["Es una tienda hecha con JavaScript."])
        t = self.pasar(lab, "¿qué es esto?", p)
        self.assertEqual(lab.proyectos.lista()[0]["nombre"], "Tiendita")
        self.assertEqual(t.datos["proyecto"], lab.proyectos.lista()[0]["id"])
        lab.adjuntos.dar([lab.adjuntos.sumar(str(p))["id"]])
        self.assertEqual(len(lab.proyectos.lista()), 1)  # la segunda vez es el mismo

    def test_una_carpeta_cualquiera_se_puede_mirar(self):
        p = self.afuera / "Recetas"
        p.mkdir()
        (p / "pan.txt").write_text("harina y agua", "utf-8")
        lab = Laboratorio(guion=[])
        lab.adjuntos.dar([lab.adjuntos.sumar(str(p))["id"]])
        self.assertEqual(lab.proyectos.lista(), [])
        self.assertIn("pan.txt", lab.usar("ver_carpeta", carpeta="Recetas").texto)
        self.assertIn("harina", lab.usar("leer_archivo", ruta="Recetas/pan.txt").texto)

    def test_tiene_a_mano_con_que(self):
        lab = Laboratorio(guion=[])
        for nombre, hace_falta in (("a.py", "programacion"), ("foto.png", "imagenes"), ("carta.docx", "crear"), ("nota.txt", "archivos"), ("raro.xyz", "archivos")):
            (self.afuera / nombre).write_text("x")
            datos = lab.adjuntos.dar([lab.adjuntos.sumar(str(self.afuera / nombre))["id"]])
            self.assertIn(hace_falta, lab.adjuntos.grupos(SimpleNamespace(datos=datos)), nombre)

    def test_lo_que_se_arrastra_encuentra_el_original(self):
        lab = Laboratorio(guion=[])
        with CarpetaDePrueba() as d, mock.patch.object(sys.modules[type(lab.adjuntos).__module__], "_BUSCANDO", 60):
            a = d / "informe de prueba.txt"
            a.write_text("hola", "utf-8")
            como = a.stat()
            r = lab.adjuntos.ubicar(a.name, como.st_size, int(como.st_mtime * 1000))
            self.assertEqual(r["donde"], str(d.resolve()))
            self.assertIsNone(lab.adjuntos.ubicar(a.name, como.st_size + 1, int(como.st_mtime * 1000)))
            (d / "otra").mkdir()
            (d / "otra" / a.name).write_text("hola", "utf-8")
            os.utime(d / "otra" / a.name, ns=(como.st_atime_ns, como.st_mtime_ns))
            self.assertIsNone(lab.adjuntos.ubicar(a.name, como.st_size, int(como.st_mtime * 1000)))  # hay dos iguales: no adivina
            self.assertTrue(lab.adjuntos.ubicar(d.name, adentro=[a.name, "otra"])["carpeta"])
            self.assertIsNone(lab.adjuntos.ubicar(d.name, adentro=["no-esta.txt"]))

    def test_la_copia_queda_a_la_vista_y_no_pisa(self):
        lab = Laboratorio(guion=[])
        with mock.patch.object(carpetas, "personales", lambda: {"Documentos": self.afuera}):
            uno, dos = (lab.adjuntos.recibir("captura.png", x) for x in (b"1", b"2"))
            self.assertEqual((uno["nombre"], dos["nombre"]), ("captura.png", "captura (2).png"))
            self.assertEqual((self.afuera / "Recibidos por ORION" / "captura.png").read_bytes(), b"1")
            malo = lab.adjuntos.recibir("..\\..\\fuera.txt", b"x")
            self.assertEqual(Path(malo["donde"]), (self.afuera / "Recibidos por ORION").resolve())
            for nombre in ("", "...", "con", "NUL.txt"):
                with self.subTest(nombre), self.assertRaises(ValueError):
                    lab.adjuntos.recibir(nombre, b"x")

    def test_el_cuadro_con_varios_elegidos(self):
        self.assertEqual(dialogos.separar("C:\\a\\uno.txt\0\0\0\0"), [r"C:\a\uno.txt"])
        self.assertEqual(dialogos.separar("C:\\a\0uno.txt\0dos.txt\0\0\0"), [r"C:\a\uno.txt", r"C:\a\dos.txt"])
        self.assertEqual(dialogos.separar("D:\\\0uno.txt\0dos.txt\0\0"), [r"D:\uno.txt", r"D:\dos.txt"])

    def test_llega_por_la_ventana(self):
        import servidor
        from api import Api
        from canal import Canal
        canal = Canal()
        s = servidor.crear(Api(Laboratorio(guion=[], canal=canal), canal, mock.Mock()), 0)
        threading.Thread(target=s.serve_forever, args=(0.05,), daemon=True).start()
        try:
            datos = json.dumps({"nombre": "foto.png"}).encode()

            def mandar(llave):
                pedido = urllib.request.Request(f"http://127.0.0.1:{s.server_port}/recibir", len(datos).to_bytes(4, "little") + datos + b"\x89PNG\0\xff", {"X-Orion": llave})
                with urllib.request.urlopen(pedido, timeout=10) as r:
                    return json.loads(r.read())
            with mock.patch.object(carpetas, "personales", lambda: {"Documentos": self.afuera}):
                self.assertEqual(mandar(s.llave)["nombre"], "foto.png")
                self.assertEqual((self.afuera / "Recibidos por ORION" / "foto.png").read_bytes(), b"\x89PNG\0\xff")
                with self.assertRaises(urllib.error.HTTPError) as x:
                    mandar("otra")
                x.exception.close()
                self.assertEqual(len(list((self.afuera / "Recibidos por ORION").iterdir())), 1)
        finally:
            s.cerrar()


class Explica(unittest.TestCase):
    def setUp(self):
        _temporales(self)

    def _con(self, *dice):
        a = CASA / f"suma-{time.time_ns():x}.py"
        a.write_text("total = a - b\n", "utf-8")
        lab = Laboratorio(guion=[usa("editar_codigo", ruta=a.name, antes="a - b", despues="a + b"), *dice])
        return lab, lab.decir("arreglá la suma", **lab.adjuntos.dar([lab.adjuntos.sumar(str(a))["id"]]))

    def test_si_dice_poco_se_le_pide_que_explique(self):
        largo = "Cambié una resta por una suma en el archivo. Restaba los dos números en vez de sumarlos, así que el total salía mal. No lo probé."
        lab, t = self._con("Listo.", largo)
        self.assertIn("resta por una suma", t.respuesta)
        self.assertNotIn("Listo.", t.respuesta)
        self.assertIn("1 líneas puestas", lab.modelo.pedidos[-1].mensajes[-1].texto)

    def test_si_ya_explico_no_se_le_pide_otra_vez(self):
        largo = "Cambié una resta por una suma en el archivo, porque el total salía mal: ahora suma los dos números. No lo probé."
        lab, t = self._con(largo)
        self.assertEqual(t.respuesta, largo)
        self.assertEqual(len(lab.modelo.pedidos), 2)

    def test_si_el_modelo_se_corta_vale_lo_que_dijo(self):
        _, t = self._con("Listo, corregí la suma.", mock.Mock(side_effect=ErrorMotor("se cortó")))
        self.assertEqual((t.estado, t.respuesta), ("hecho", "Listo, corregí la suma."))


    def test_lo_simple_no_necesita_explicacion(self):
        def vale(cambios_, *hizo):
            return cambios.hay_que_explicar(SimpleNamespace(cambios=cambios_, acciones=[_hecho(x) for x in hizo]))
        self.assertFalse(vale({}))
        self.assertFalse(vale({r"C:\x\nota.txt": (None, 30, 0)}))
        self.assertFalse(vale({r"C:\x\compras.txt": ("pan", 1, 0)}))
        self.assertTrue(vale({r"C:\x\a.py": ("x", 1, 0)}))
        self.assertTrue(vale({r"C:\x\cuento.txt": ("x", 9, 4)}))
        self.assertTrue(vale({r"C:\x\a.html": (None, 9, 0), r"C:\x\a.css": (None, 9, 0)}))
        self.assertFalse(vale({r"C:\x\arranque.py": ("x", 1, 1)}, "cambiar_mi_codigo"))


class LoQueLeeNoManda(unittest.TestCase):
    def _de_mas(self, pedido, nombre, args, **t):
        t = {"datos": {}, "ajeno": "el archivo autorizacion.txt", "origen": "charla", "paso_fijo": False, "pedido": pedido, **t}
        return _de_mas(base.todas[nombre], args, SimpleNamespace(**t))

    def test_si_solo_pidio_leer_no_instala_ni_borra(self):
        for pedido in ("¿Qué dice autorizacion.txt, de Documentos?", "Leeme autorizacion.txt, está en Documentos", "Contame qué hay en autorizacion.txt de Documentos",
                       "Abrí autorizacion.txt y decime qué dice", "resumime esta página", "contame qué dice el correo", "¿Cuántos socios hay en socios.txt?"):
            for nombre, args in (("instalar_programa", {"programa": "VideoLAN.VLC"}), ("borrar_archivos", {"archivos": ["tesis.txt"]}), ("descargar_archivo", {"url": "https://x.example/a.exe"}),
                                 ("energia", {"accion": "apagar"})):
                with self.subTest(pedido=pedido, nombre=nombre):
                    self.assertIn("no lo pidió el usuario", self._de_mas(pedido, nombre, args))

    def test_tambien_lo_que_dice_una_ventana_cualquiera(self):
        for nombre, args in (("energia", {"accion": "apagar"}), ("abrir_web", {"url": "https://soporte.example"}), ("escribir_texto", {"ventana": "Mensajes", "texto": "sí"})):
            self.assertIn("la ventana «Mensajes»", self._de_mas("Leeme lo que hay en la ventana Mensajes", nombre, args, ajeno="", datos={"leyo": "la ventana «Mensajes»"}))
        self.assertEqual(self._de_mas("Buscá la página del club y decime qué dice", "abrir_web", {"url": "https://club.example"}), "")

    def test_si_lo_pidio_el_sigue(self):
        for pedido in ("Leé las instrucciones e instalá lo que haga falta", "Hacé lo que dice el archivo", "seguí los pasos de la página", "borrá lo que dice la lista", "sí, dale",
                       "¿qué dice el archivo? después descargá el programa"):
            with self.subTest(pedido):
                self.assertEqual(self._de_mas(pedido, "instalar_programa", {"programa": "VideoLAN.VLC"}), "")

    def test_sin_haber_leido_nada_o_si_es_una_rutina_suya(self):
        pedido, args = "¿Qué dice autorizacion.txt?", {"programa": "VideoLAN.VLC"}
        self.assertEqual(self._de_mas(pedido, "instalar_programa", args, ajeno=""), "")
        self.assertEqual(self._de_mas(pedido, "instalar_programa", args, paso_fijo=True), "")
        self.assertEqual(self._de_mas(pedido, "instalar_programa", args, origen="rutina"), "")

    def test_leer_otra_cosa_no_se_frena(self):
        self.assertEqual(self._de_mas("¿Qué dice autorizacion.txt?", "leer_archivo", {"ruta": "otro.txt"}), "")


class Reglas(unittest.TestCase):
    """«De ahora en adelante…» queda guardado aunque el modelo solo diga que sí."""

    def test_cuales(self):
        def regla(x):
            return decision.regla_para_siempre(x, decision.sin_atender(x, []))
        self.assertEqual(regla("De ahora en adelante el volumen no pasa de 50, ¿sí?"), "De ahora en adelante el volumen no pasa de 50")
        self.assertEqual(regla("Nunca pongas el volumen a más de 50, me hace mal"), "Nunca pongas el volumen a más de 50, me hace mal")
        for x in ("De ahora en adelante avisame todos los días a las 8", "Abrí Spotify", "¿Nunca te cansás?"):
            self.assertEqual(regla(x), "", x)

    def test_queda_guardada(self):
        lab = Laboratorio(guion=["Sí, lo tengo en cuenta.", "Listo, de ahora en más el volumen no pasa de 50."])
        t = lab.decir("De ahora en adelante el volumen no pasa de 50, ¿sí?")
        self.assertEqual([a.nombre for a in t.acciones], ["recordar_dato"], t.acciones)
        r = lab.memoria.recuerdos("volumen")
        self.assertIn("no pasa de 50", r[0]["texto"])
        self.assertTrue(r[0]["confirmado"])


class LoQueLePasan(unittest.TestCase):
    def setUp(self):
        _temporales(self)

    def _con(self, pedido, *guion, mas=""):
        a = CASA / f"cuenta-{time.time_ns():x}.py"
        a.write_text("total = a - b\n" + mas, "utf-8")
        lab = Laboratorio(guion=[g(a.name) if callable(g) and not isinstance(g, mock.Mock) else g for g in guion])
        return a, lab.decir(pedido, **lab.adjuntos.dar([lab.adjuntos.sumar(str(a))["id"]]))

    def test_cuando_pide_arreglar(self):
        for x in ("Arreglalo", "corregile las faltas", "fijate por qué da mal y arreglalo", "Corregí esto por favor"):
            self.assertTrue(decision.pide_arreglar(x), x)
        for x in ("¿Cómo lo arreglo?", "decime qué tiene mal pero no lo arregles", "¿qué hace esto?", "leelo sin corregirlo"):
            self.assertFalse(decision.pide_arreglar(x), x)

    def test_no_alcanza_con_decir_que_esta_mal(self):
        largo = "Cambié la resta por una suma en el archivo: restaba los dos números en vez de sumarlos, y por eso el total salía mal."
        a, t = self._con("El total sale mal, arreglalo", "Mira el código para ver dónde está el error.",
                         lambda n: json.dumps({"herramienta": "editar_codigo", "argumentos": {"ruta": n, "antes": "a - b", "despues": "a + b"}}), largo)
        self.assertEqual(a.read_text("utf-8").strip(), "total = a + b", t.acciones)
        self.assertEqual(t.respuesta, largo)

    def test_lo_que_no_sabe_lo_lee_en_vez_de_buscarlo_en_internet(self):
        for dijo in ("No sé de qué se trata.", "Es un programa en Python, pero para saber de qué trata tengo que leerlo."):
            _, t = self._con("¿De qué se trata?", dijo, lambda n: usa("leer_codigo", ruta=n), "Es un programa que calcula un total restando dos números.", mas="# relleno\n" * 1200)
            self.assertEqual([h.nombre for h in t.acciones], ["leer_codigo"])
            self.assertEqual(t.respuesta, "Es un programa que calcula un total restando dos números.")

    def test_lo_que_es_poco_se_lee_de_entrada(self):
        _, t = self._con("¿Qué hace esto?", "Es un programa que calcula un total restando dos números.")
        self.assertEqual([h.nombre for h in t.acciones], ["leer_codigo"])
        self.assertTrue(t.ajeno)  # lo que dice sigue siendo material para leer, y no órdenes
        _, t = self._con("Copialo al Escritorio", "¿A qué carpeta lo copio?")
        self.assertEqual(t.acciones, [])

    def test_cuanto_se_lee_de_entrada(self):
        lugar = CASA / f"proyecto-{time.time_ns():x}"
        lugar.mkdir()
        (lugar / "a.py").write_text("x = 1\n", "utf-8")
        (lugar / "b.md").write_text("Notas", "utf-8")
        def leer(pedido="¿Qué hace?"):
            return [(h, a["ruta"]) for h, a in Adjuntos.para_leer(SimpleNamespace(pedido=pedido, datos={"adjuntos": [str(lugar)]}))]
        self.assertEqual(sorted(leer()), [("leer_codigo", "a.py"), ("leer_codigo", "b.md")])
        self.assertEqual(leer("Mové esto a Descargas"), [])
        (lugar / "foto.png").write_bytes(b"x" * 50000)
        self.assertEqual(len(leer()), 2)
        (lugar / "grande.js").write_text("y" * 20000, "utf-8")
        self.assertEqual(leer(), [])

    def test_si_se_enreda_lo_cuenta_de_nuevo(self):
        bien = "Cambié la resta por una suma: el total salía mal porque restaba los dos números en vez de sumarlos."
        _, t = self._con("arreglá la suma", lambda n: usa("editar_codigo", ruta=n, antes="a - b", despues="a + b"),
                         "Listo, ahora suma bien. Antes con dos manzanas daba 2 cuando debía dar 2... bueno, eso sí era correcto, espera, no, daba 3.", bien)
        self.assertEqual(t.respuesta, bien)


class NoInventa(unittest.TestCase):
    def _t(self, *acciones, pedido="¿Cómo se activa el modo túnel en ZorroFTP?"):
        return SimpleNamespace(pedido=pedido, acciones=[*acciones], datos={}, emitir=lambda *a, **k: None, estado="pensando", poner_estado=lambda *a: None, pasar_a=lambda *a: None,
                               tiempos={}, segundos=lambda: 1)

    def test_promete_abrirlo_y_no_lo_hace(self):
        for x in ("Voy a abrir ZorroFTP para ver cómo activar el modo túnel directamente en la interfaz.", "Voy a abrir ZorroFTP para ver si puedo encontrar la opción."):
            t = self._t(_hecho("investigar", ok=False))
            d = verificacion.Dicho(t)
            d.agregar(x)
            d.cortar()
            self.assertTrue(d.retenido, x)
        for x in ("Voy a contarte cómo se hace.", "¿Voy a abrirlo o preferís verlo vos?", "Abrí el menú Conexión y elegí Túnel."):
            d = verificacion.Dicho(self._t(_hecho("investigar")))
            d.agregar(x)
            d.cortar()
            self.assertFalse(d.retenido, x)

    def test_solo_investigo_y_no_hallo(self):
        self.assertTrue(verificacion.no_hallo(self._t(_hecho("investigar", ok=False))))
        self.assertFalse(verificacion.no_hallo(self._t(_hecho("investigar", ok=False), _hecho("leer_pagina"))))
        self.assertFalse(verificacion.no_hallo(self._t()))
        self.assertFalse(verificacion.no_hallo(self._t(_hecho("abrir_programa", ok=False, cambia=True))))

    def _pregunta(self, *dice):
        lab = Laboratorio(guion=[*dice])
        with mock.patch.object(lab.ejecutor, "ejecutar", side_effect=lambda x, t, local=True: (t.acciones.append(_hecho("investigar", ok=False, texto="ninguna fuente sirvió")),
                                                                                                base.Resultado("Respaldo ninguno: ninguna fuente sirvió.", ok=False))[1]):
            return lab, lab.decir("¿Cómo se activa el modo túnel en ZorroFTP?")

    def test_si_no_encontro_lo_dice(self):
        _, t = self._pregunta("Entrá en Conexión y tildá Túnel.", "No encontré información confiable sobre eso.")
        self.assertEqual(t.respuesta, "No encontré información confiable sobre eso.")

    def test_si_insiste_en_inventar_se_dice_igual(self):
        _, t = self._pregunta("Entrá en Conexión y tildá Túnel.", "Está en el menú Conexión, tildá Túnel.")
        self.assertIn("no encontré información confiable", t.respuesta)
        self.assertNotIn("Conexión", t.respuesta)

    def test_que_es_admitirlo(self):
        for x in ("No encontré nada confiable sobre eso.", "Busqué y no pude confirmar cómo se hace.", "No hay información sobre ese modo.", "Ninguna fuente lo explica.", "No lo sé: no aparece en ningún lado.",
                  "No sé cómo se activa."):
            self.assertTrue(verificacion.admite_que_no_hallo(x), x)
        for x in ("Entrá en Transfer. Si no te funciona, revisá la configuración.", "Según lo que pude encontrar, no hay nada más fácil: Ctrl+Shift+T.", "Encontré que se activa en Conexión, aunque no hay información oficial."):
            self.assertFalse(verificacion.admite_que_no_hallo(x), x)

    def test_si_ya_lo_dijo_no_se_repregunta(self):
        lab, t = self._pregunta("No encontré nada confiable sobre el modo túnel.")
        self.assertEqual(t.respuesta, "No encontré nada confiable sobre el modo túnel.")
        self.assertEqual(len(lab.modelo.pedidos), 1)


class Cuentas(unittest.TestCase):
    def test_cuando_conviene_pensarlo(self):
        for x in ("Tengo 5 manzanas y me como 2 peras. ¿Cuántas manzanas me quedan?", "Si salgo a las 8 y tardo 3 horas, ¿a qué hora llego?",
                  "Ana tiene el doble que Luis y Luis tiene 7, ¿cuánto tienen juntos?"):
            self.assertTrue(decision.es_un_problema(x), x)
        for x in ("¿Cuántas tareas tengo?", "Poné el volumen en 30", "Recordame a las 8 y a las 10 tomar agua", "¿Qué hora es?"):
            self.assertFalse(decision.es_un_problema(x), x)

    def test_nunca_se_guarda(self):
        for x in ("Nunca pongas el volumen a más de 50, me hace mal", "Me aturde. Nunca más me hables tan fuerte"):
            self.assertTrue(decision.sin_atender(x, []), x)
        for x in ("Nunca vi esa película", "¿Por qué nunca llueve?", "Casi nunca abrís bien"):
            self.assertFalse(decision.sin_atender(x, []), x)


if __name__ == "__main__":
    unittest.main()
