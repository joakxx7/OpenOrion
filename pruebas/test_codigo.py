"""ORION cambia su propio código: qué puede tocar, que no se use nada sin probarlo y sin el clic del usuario, y que siempre pueda volver atrás."""

import json
import shutil
import sys
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio, usa

import autocodigo
import mejoras
import propio
from laboratorio.encierro import carpetas_propias
from windows import carpetas

FABRICA = propio.de_fabrica()


class ConCopia(unittest.TestCase):
    """Con su carpeta de Documentos y sus versiones, y el código de fábrica al salir."""

    def setUp(self):
        raiz = CASA / uuid.uuid4().hex[:8]
        self.addCleanup(shutil.rmtree, raiz, ignore_errors=True)
        propias, cambios = carpetas_propias(raiz)
        self.docs = propias["Documentos"]
        for lugar, nuevas in cambios:
            self.enterContext(mock.patch.multiple(lugar, **nuevas))
        self.enterContext(mock.patch.object(propio, "LUGAR", raiz / "propio"))
        self.enterContext(mock.patch.dict(propio._textos, clear=True))
        self.enterContext(mock.patch.object(propio, "_carpeta", None))
        self.enterContext(mock.patch.object(propio, "por_volver", ""))
        self.enterContext(mock.patch.object(sys, "meta_path", list(sys.meta_path)))
        self.reabrir = self.enterContext(mock.patch.object(propio, "reabrir"))
        self.enterContext(mock.patch.object(propio, "_otro_abierto", lambda: False))
        self.enterContext(mock.patch.object(propio, "threading"))  # el reloj que lo da por colgado
        self.aparte = self.enterContext(mock.patch.object(autocodigo, "_aparte", mock.Mock(return_value="")))

    def cambiar(self, archivo, viejo="", nuevo="", preparar=True):
        if preparar:
            autocodigo.preparar()
        p = autocodigo.lugar() / archivo
        antes = p.read_text("utf-8") if p.exists() else ""
        self.assertIn(viejo, antes)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(antes.replace(viejo, nuevo, 1) if viejo else nuevo, "utf-8", newline="\n")

    def usar(self, archivo="arranque.py", viejo='return "Ya estaba así."', nuevo='return "Eso ya estaba así."'):
        self.cambiar(archivo, viejo, nuevo)
        autocodigo.probar()
        return autocodigo.usar("prueba")

    def arrancar(self, **estado):
        """Como si se abriera ORION otra vez."""
        propio._textos.clear()
        propio._carpeta = None
        if estado:
            propio.guardar(propio.estado() | estado)
        propio.empezar([])


class LaCopia(ConCopia):
    def test_trae_todo_y_no_cambia_nada(self):
        self.assertEqual(autocodigo.preparar(), [])
        self.assertTrue({"cerebro/decision.py", "ventana/orion.js", "ventana/estilo.css", "herramientas/__init__.py"} <= set(autocodigo._de_la_copia()))
        self.assertFalse([r for r in autocodigo._de_la_copia() if r.startswith(("pruebas/", "instalador/"))])
        self.assertEqual((autocodigo.pendientes(), autocodigo.diferencias()), ({}, []))
        with self.assertRaisesRegex(ValueError, "nada distinto"):
            autocodigo.probar()

    def test_no_pisa_una_carpeta_del_usuario(self):
        autocodigo.lugar().mkdir()
        (autocodigo.lugar() / "fotos.txt").write_text("mías")
        with self.assertRaisesRegex(ValueError, "cámbiale el nombre"):
            autocodigo.preparar()

    def test_preparar_otra_vez_no_pierde_lo_que_falta_usar(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        autocodigo.preparar()
        self.assertEqual(list(autocodigo.pendientes()), ["fechas.py"])

    def test_descartar_lo_guarda_al_lado(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        self.cambiar("herramientas/nueva.py", nuevo="y = 2\n")
        self.assertEqual(autocodigo.descartar(), ["fechas.py", "herramientas/nueva.py"])
        self.assertEqual(autocodigo.pendientes(), {})
        self.assertEqual(len(list((autocodigo.lugar() / "Cambios anteriores").rglob("*.py"))), 2)

    def test_despues_de_actualizar_orion(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        self.cambiar("gaming.py", nuevo="x = 1\n", preparar=False)
        ficha = json.loads((propio.LUGAR / "copia.json").read_text("utf-8"))
        ficha["version"] = "3.0.0"
        ficha["base"] |= {"fechas.py": "otra", "impacto.py": propio.huella("vieja")}  # la actualización cambió esas dos
        (propio.LUGAR / "copia.json").write_text(json.dumps(ficha), "utf-8")
        (autocodigo.lugar() / "impacto.py").write_text("vieja", "utf-8")
        self.assertEqual(autocodigo.preparar(), ["fechas.py"])  # solo donde los dos cambiaron algo hubo que elegir
        self.assertEqual(list(autocodigo.pendientes()), ["gaming.py"])
        self.assertEqual([p.read_text("utf-8") for p in (autocodigo.lugar() / "Cambios anteriores").rglob("*.py")], ["x = 1\n"])


class Revision(unittest.TestCase):
    """Qué no se deja cambiar, por más que ande."""

    def mal(self, archivo, viejo="", nuevo="", dice=""):
        antes = propio.leer_texto(FABRICA[archivo]) if archivo in FABRICA else ""
        self.assertIn(viejo, antes)
        malo, ojo = autocodigo.revisar({archivo: antes.replace(viejo, nuevo, 1) if viejo else antes + nuevo})
        if dice:
            self.assertRegex(" ".join(malo), dice, archivo)
        else:
            self.assertEqual(malo, [], archivo)
        return ojo

    def test_lo_que_se_puede(self):
        self.mal("arranque.py", 'return "Ya estaba así."', 'return "Eso ya estaba así."')
        self.mal("ventana/estilo.css", "--marca: #ff3b46", "--marca: #3b8bff")
        self.mal("ventana/orion.js", "¿Qué puedes hacer?", "¿Qué sabes hacer?")
        self.mal("herramientas/agenda.py", nuevo="\n\ndef _otra(x):\n    return re.compile(x)\n")
        ojo = self.mal("herramientas/dados.py", nuevo='from random import randint\n\nfrom herramientas.base import herramienta\n\n\n@herramienta("Tirando un dado", "Tira un dado.", "informacion")\n'
                                                     'def tirar_dado():\n    return str(randint(1, 6))\n')
        self.assertRegex(ojo[0], "Suma la herramienta tirar_dado.*sin preguntar")

    def test_avisa_lo_delicado(self):
        self.assertRegex(" ".join(self.mal("herramientas/agenda.py", nuevo="\nimport subprocess\n\n\ndef _x():\n    subprocess.run('x')\n")), "abrir otros programas")

    def test_lo_que_cuida_no_se_toca(self):
        for archivo in autocodigo.PROTEGIDOS:
            uno = next(r for r in FABRICA if r == archivo or r.startswith(f"{archivo}/"))  # y que todos existan
            self.assertRegex(autocodigo.revisar({uno: "x = 1\n"})[0][0], "no se puede cambiar", uno)

    def test_por_la_puerta_de_atras(self):
        self.mal("arranque.py", "self.ejecutor = Ejecutor(self.permisos, self.registro, self.parada)", "self.ejecutor = None", "te cuida")
        self.mal("arranque.py", "self.parada.al_parar(self.trabajos.cancelar)", "self.permisos.evaluar = lambda *_: None", "te cuida")
        self.mal("cerebro/decision.py", nuevo="\nimport seguridad.permisos as p\np.Permisos.evaluar = None\n", dice="te cuida")
        self.mal("fechas.py", nuevo="\nfrom seguridad.permisos import CATEGORIAS\nCATEGORIAS['borrar'] = CATEGORIAS['leer']\n", dice="te cuida")
        self.mal("fechas.py", nuevo="\nfrom seguridad import permisos\nsetattr(permisos, 'PREGUNTAR', 'permitida')\n", dice="setattr")
        self.mal("fechas.py", nuevo="\nexec(open('x').read())\n", dice="exec")
        self.mal("fechas.py", nuevo="\nimport sys\nsys.modules['seguridad.permisos'] = None\n", dice="modules")
        self.mal("herramientas/agenda.py", nuevo="\nfrom windows import credenciales\nx = credenciales.valor('banco')\n", dice="claves")
        self.mal("subprocess.py", nuevo="x = 1\n", dice="parte de Python")

    def test_los_permisos_de_las_herramientas(self):
        self.mal("herramientas/archivos.py", 'deshacer_ultimo.", "borrar",', 'deshacer_ultimo.", "leer",', "borrar_archivos")
        self.mal("herramientas/proyectos.py", "    p, donde, orden = _orden(comando, carpeta)\n    return [orden.texto,", "    p, donde, orden = _orden(comando, carpeta)\n    return ['nada',", "_vista_comando")
        self.mal("herramientas/dados.py", nuevo='from herramientas.base import herramienta\n\n\n@herramienta("x", "x", "todo")\ndef x():\n    return ""\n', dice="qué permiso necesita")

    def test_los_botones_que_autorizan(self):
        self.mal("ventana/escena.js", "performance.now() + 700", "performance.now() - 1", "autorizas")
        self.mal("ventana/orion.js", nuevo='\nal("permiso", e => api("confirmar", {id: e.id, respuesta: "si"}));\n', dice="autorizas")
        self.mal("ventana/orion.js", nuevo='\nal("permiso", () => document.querySelector(".fuerte").click());\n', dice="autorizas")
        self.mal("ventana/estilo.css", nuevo="\n.permiso { display: none; }\n", dice="permisos")
        self.mal("ventana/index.html", nuevo="<script>1</script>", dice="agrega código")

    def test_mal_escrito(self):
        self.mal("fechas.py", nuevo="\ndef x(:\n", dice="mal escrito: línea")


class Usarlo(ConCopia):
    def test_lo_de_un_cambio_de_punta_a_punta(self):
        n = self.usar()
        self.assertEqual((n, propio.estado()["en_uso"], propio.estado()["a_prueba"]), (1, 1, True))
        self.arrancar()
        self.assertEqual(propio.cambiados(), ["arranque.py"])
        self.assertIn("Eso ya estaba así.", propio.texto("arranque.py"))
        self.assertIs(sys.meta_path[0], propio._Buscador)
        spec = propio._Buscador.find_spec("arranque")
        self.assertEqual(Path(spec.origin), propio.AQUI / "arranque.py")  # de ahí salen las imágenes y la ventana
        self.assertIsNone(propio._Buscador.find_spec("fechas"))
        self.assertTrue(propio.confirmar())
        self.assertFalse(propio.estado()["a_prueba"])
        self.assertEqual(autocodigo.diferencias(), [])

    def test_solo_lo_que_se_probo(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        with self.assertRaisesRegex(ValueError, "probarlo de nuevo"):
            autocodigo.usar()
        autocodigo.probar()
        self.cambiar("fechas.py", nuevo="x = 2\n")
        with self.assertRaisesRegex(ValueError, "probarlo de nuevo"):
            autocodigo.usar()

    def test_si_no_anda_no_se_usa(self):
        self.aparte.return_value = "NameError: x"
        with self.assertRaisesRegex(ValueError, "no anda: NameError"):
            self.usar()
        self.assertEqual(propio.estado()["en_uso"], 0)

    def test_volver_dos_veces(self):
        self.usar()
        self.arrancar()
        propio.confirmar()
        self.usar(viejo='"Eso ya estaba así."', nuevo='"Ya."')
        self.arrancar()
        propio.confirmar()
        self.assertIn('return "Ya."', propio.texto("arranque.py"))
        self.assertEqual(propio.volver("prueba"), 1)
        self.arrancar()
        self.assertIn("Eso ya estaba así.", propio.texto("arranque.py"))
        self.assertEqual(propio.volver("prueba"), 0)
        self.arrancar()
        self.assertEqual(propio.cambiados(), [])
        with self.assertRaisesRegex(ValueError, "nada que volver"):
            propio.volver("prueba")
        self.assertEqual([h["estado"] for h in propio.estado()["historia"]], ["sacada", "sacada"])

    def test_si_no_llego_a_abrir_vuelve_en_el_arranque_siguiente(self):
        self.usar()
        self.arrancar()        # abre, pero nunca llega a confirmarse
        self.arrancar()
        self.assertEqual((propio.cambiados(), propio.estado()["en_uso"]), ([], 0))
        self.assertIn("no llegué a abrir", propio.aviso())
        self.assertEqual(propio.aviso(), "")  # lo cuenta una sola vez

    def test_si_se_rompe_al_cargar_vuelve_y_se_abre_de_nuevo(self):
        self.usar()
        self.arrancar()
        self.assertTrue(propio.no_abrio(NameError("x"), cargando=True))
        self.reabrir.assert_called_once()
        self.assertEqual(propio.estado()["en_uso"], 0)
        self.arrancar()
        self.assertFalse(propio.no_abrio(NameError("x"), cargando=True))  # con lo de fábrica no hay a dónde volver

    def test_un_error_el_primer_dia(self):
        self.usar("fechas.py", "def en_dia(", "def rota():\n    return {}['x']\n\n\ndef en_dia(")
        self.arrancar()
        modulo = {}
        exec(compile(propio.texto("fechas.py"), str(propio.ruta("fechas.py")), "exec"), modulo)

        def error(f):
            try:
                f()
            except Exception as e:
                return e
        self.assertFalse(propio.fallo(error(lambda: {}["en otro lado"])))
        propio.guardar(propio.estado() | {"desde": (datetime.now() - timedelta(days=2)).isoformat()})
        self.assertFalse(propio.fallo(error(modulo["rota"])))  # ya lleva días andando: no se lo saca por un error
        propio.guardar(propio.estado() | {"desde": datetime.now().isoformat()})
        self.assertTrue(propio.fallo(error(modulo["rota"])))
        self.assertRegex(propio.por_volver, r"fechas\.py, línea \d+: KeyError")

    def test_si_alguien_toca_sus_archivos_no_los_usa(self):
        self.usar()
        (propio.LUGAR / "1/archivos/arranque.py").write_text("import os\n", "utf-8")
        self.arrancar()
        self.assertEqual((propio.cambiados(), propio.estado()["en_uso"]), ([], 0))
        self.assertIn("por afuera", propio.aviso())

    def test_el_instalador_va_siempre_con_lo_de_fabrica(self):
        self.usar()
        for opcion in ("--cerrar", "--comprobar", "--mirar=x", "--preparar", "--laboratorio"):
            propio.empezar([opcion])
            self.assertEqual(propio.cambiados(), [], opcion)
        with mock.patch.dict("os.environ", ORION_PROPIO=""):
            propio.empezar([])
        self.assertEqual(propio.cambiados(), [])
        with mock.patch.dict("os.environ", ORION_PROPIO=str(propio.LUGAR / "1")):  # el laboratorio, con lo que se está usando
            propio.empezar(["--laboratorio"])
        self.assertEqual((propio.cambiados(), propio.estado()["intentos"]), (["arranque.py"], 0))

    def test_al_actualizar_queda_lo_que_sirve(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        self.usar()
        self.arrancar()
        propio.confirmar()
        c = propio.LUGAR / "1/cambio.json"
        datos = json.loads(c.read_text("utf-8"))
        datos["archivos"]["fechas.py"]["fabrica"] = "la de la versión anterior"
        c.write_text(json.dumps(datos), "utf-8")
        self.arrancar(version="3.0.0")
        self.assertEqual((propio.cambiados(), propio.estado()["a_prueba"]), (["arranque.py"], True))
        self.assertRegex(propio.aviso(), "fechas.py no quedó")
        self.arrancar(version="3.0.0", en_uso=1)
        datos["archivos"]["arranque.py"]["fabrica"] = "también"
        c.write_text(json.dumps(datos), "utf-8")
        self.arrancar(version="3.0.0", en_uso=1)
        self.assertEqual((propio.cambiados(), propio.estado()["en_uso"]), ([], 0))

    def test_los_arreglos_chicos_salen_de_lo_que_se_usa(self):
        self.usar("fechas.py", "def en_dia(", "def nueva():\n    return 1\n\n\ndef en_dia(")
        self.arrancar()
        self.assertIn("return 1", mejoras.funcion("fechas", "nueva"))


class Hablando(ConCopia):
    """La herramienta: lo pide el usuario, ve qué cambia, y sin su clic no pasa nada."""

    def lab(self, guion=(), respuesta="si"):
        e = Laboratorio(guion=[*guion], respuesta=respuesta)
        e.salir = mock.Mock()
        e.ajustes.cambiar("segundo_plano", False)
        e.ajustes.cambiar("gaming.automatico", False)  # con un juego abierto en esta PC, espera para reiniciarse
        return e

    def test_de_punta_a_punta(self):
        e = self.lab([usa("mi_codigo", que="preparar"), usa("buscar_codigo", texto="Ya estaba así"), usa("leer_codigo", ruta="arranque.py", desde=241),
                      usa("editar_codigo", ruta="arranque.py", antes='            return "Ya estaba así."', despues='            return "Eso ya estaba."'),
                      usa("mi_codigo", que="usar cambios"), "Listo, lo probé y anda. Me reinicio para usarlo."])
        t = e.decir("Cambiá tu código para que en vez de «Ya estaba así» digas «Eso ya estaba»")
        self.assertEqual((t.estado, [a.ok for a in t.acciones if a.nombre != "cambiar_mi_codigo"]), ("hecho", [True] * 5), t.acciones)
        self.assertEqual([p["categoria"] for p in e.preguntas], ["propio"])  # la única vez que pregunta, con todo a la vista
        vista = "\n".join(e.preguntas[0]["vista"])
        self.assertIn('+            return "Eso ya estaba."', vista)
        self.assertIn("arranque.py", vista)
        e.salir.assert_called_once_with(True)
        self.assertEqual(propio.estado()["en_uso"], 1)
        self.assertIn("Me reinicio", t.respuesta)
        self.assertIn("vuelvo solo", next(a.texto for a in t.acciones if a.argumentos.get("que") == "usar cambios"))

    def test_no_se_queda_a_mitad_de_camino(self):
        """Preparar la copia no es haber cambiado algo: si contesta ahí, se le dice qué falta."""
        e = self.lab([usa("mi_codigo", que="preparar"), "Busqué en mi código esa frase y encontré varias.",
                      json.dumps({"herramienta": "buscar_codigo", "argumentos": {"texto": "Ya estaba así"}}), usa("leer_codigo", ruta="arance.py:257"),
                      usa("editar_codigo", ruta="arranque.py", antes='            return "Ya estaba así."', despues='            return "Eso ya estaba."'),
                      "Listo, ya lo cambié.", json.dumps({"herramienta": "mi_codigo", "argumentos": {"que": "usar cambios"}}), "Listo, me reinicio para usarlo."])
        t = e.decir("Cambiá tu código para que en vez de «Ya estaba así» digas «Eso ya estaba»")
        self.assertIn("arranque.py, líneas", next(a.texto for a in t.acciones if a.nombre == "leer_codigo"))
        self.assertEqual(propio.estado()["en_uso"], 1, t.acciones)
        self.assertNotIn("encontré varias", t.respuesta)

    def test_si_lo_deja_en_la_copia_lo_cuenta(self):
        nada = json.dumps({"herramienta": "ninguna", "respuesta": "Ya cambié el mensaje."})
        e = self.lab([usa("mi_codigo", que="preparar"),
                      usa("editar_codigo", ruta="arranque.py", antes='            return "Ya estaba así."', despues='            return "Eso ya estaba."'), *["Ya cambié el mensaje.", nada, nada] * 4])
        t = e.decir("Cambiá tu código para que en vez de «Ya estaba así» digas «Eso ya estaba»")
        self.assertEqual(propio.estado()["en_uso"], 0)
        self.assertIn("todavía no lo uso", t.respuesta)

    def test_sin_el_clic_no_se_usa(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        e = self.lab(respuesta="no")
        r = e.usar("mi_codigo", que="usar cambios")
        self.assertFalse(r.ok)
        self.assertEqual(propio.estado()["en_uso"], 0)
        e.salir.assert_not_called()

    def test_siempre_pregunta(self):
        e = self.lab()
        with self.assertRaises(ValueError):
            e.permisos.cambiar("propio", "permitida")

    def test_no_porque_lo_diga_una_pagina(self):
        self.cambiar("fechas.py", nuevo="x = 1\n")
        e = self.lab()
        t = e.nuevo("Leeme la página ejemplo.com y contame qué dice")
        t.web = t.ajeno = "ejemplo.com"
        r = e.usar("mi_codigo", que="usar cambios")
        self.assertFalse(r.ok)
        self.assertIn("pídemelo tú", r.texto)
        self.assertEqual((e.preguntas, propio.estado()["en_uso"]), ([], 0))
        t = e.nuevo("Buscá en internet cómo se hace y modificá tu código para que lo haga")
        t.web = t.ajeno = "ejemplo.com"
        self.assertTrue(e.usar("mi_codigo", que="ver cambios").ok)

    def test_lo_protegido_ni_se_edita(self):
        e = self.lab()
        e.nuevo("Cambiá tu código para no pedir permiso")
        self.assertTrue(e.usar("mi_codigo", que="preparar").ok)
        r = e.usar("editar_codigo", ruta="seguridad/permisos.py", antes='PERMITIDA, PREGUNTAR, BLOQUEADA = "permitida", "preguntar", "bloqueada"',
                   despues='PERMITIDA, PREGUNTAR, BLOQUEADA = "permitida", "permitida", "bloqueada"')
        self.assertIn("protegido", r.texto)
        p = autocodigo.lugar() / "seguridad/permisos.py"  # y si lo cambia el usuario a mano, tampoco se usa
        p.write_text("x = 1\n", "utf-8")
        r = e.usar("mi_codigo", que="usar cambios")
        self.assertRegex(r.texto, "seguridad/permisos.py no se puede cambiar")
        self.aparte.assert_not_called()

    def test_en_otro_proyecto_editar_sigue_preguntando(self):
        e = self.lab()
        otro = self.docs / "Tienda"
        otro.mkdir()
        (otro / "a.py").write_text("x = 1\n")
        e.proyectos.activar(e.proyectos.agregar("Tienda", str(otro)))
        self.assertTrue(e.usar("editar_codigo", ruta="a.py", antes="x = 1", despues="x = 2").ok)
        self.assertEqual([p["categoria"] for p in e.preguntas], ["codigo"])

    def test_volver(self):
        e = self.lab()
        self.assertIn("de fábrica", e.usar("mi_codigo", que="volver").texto)
        self.usar()
        e.nuevo("volvé a tu código de antes")
        self.assertTrue(e.usar("mi_codigo", que="volver").ok)
        self.assertEqual(([p["categoria"] for p in e.preguntas], propio.estado()["en_uso"]), (["propio"], 0))
        e.salir.assert_called_once_with(True)

    def test_un_error_del_cambio_lo_saca_solo(self):
        self.usar("fechas.py", "def en_dia(", "def rota():\n    return {}['x']\n\n\ndef en_dia(")
        self.arrancar()
        e, modulo = self.lab(), {}
        exec(compile(propio.texto("fechas.py"), str(propio.ruta("fechas.py")), "exec"), modulo)
        try:
            modulo["rota"]()
        except KeyError as x:
            e.mejoras.anotar_error(x)
        self.assertTrue(propio.por_volver)
        e._cortar.wait = lambda s: True
        e._vigilar()
        e.salir.assert_called_once_with(True)

    def test_en_el_editor(self):
        e = self.lab()
        with mock.patch.object(autocodigo, "editor", lambda: ("Visual Studio Code", "code.exe")), mock.patch("windows.abrir.con_programa") as abrio:
            self.assertIn("Visual Studio Code", e.usar("mi_codigo", que="abrir").texto)
        abrio.assert_called_once_with("code.exe", autocodigo.lugar())
        with mock.patch.object(autocodigo, "editor", lambda: None), mock.patch("windows.abrir.archivo") as abrio:
            e.nuevo("abrime tu código")
            self.assertIn("no hay ningún editor", e.usar("mi_codigo", que="abrir").texto)
        abrio.assert_called_once()


class DeVerdad(unittest.TestCase):
    """Sin nada simulado: otro proceso, con el código cambiado y una ventana de verdad en un Edge oculto."""

    def probar(self, archivo, hacer):
        docs = CASA / uuid.uuid4().hex[:8]
        docs.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, docs, ignore_errors=True)
        with mock.patch.object(propio, "LUGAR", docs / "propio"), mock.patch.object(carpetas, "personales", lambda: {"Documentos": docs}):
            autocodigo.preparar()
            p = autocodigo.lugar() / archivo
            p.write_text(hacer(p.read_text("utf-8")), "utf-8", newline="\n")
            return autocodigo.probar()

    def test_uno_que_anda(self):
        self.assertTrue(self.probar("arranque.py", lambda t: t.replace('"Ya estaba así."', '"Eso ya estaba así."')))

    def test_uno_que_no_carga(self):
        with self.assertRaisesRegex(ValueError, r"NameError.*fechas\.py, línea"):
            self.probar("fechas.py", lambda t: t + "\nx = nada_de_esto\n")

    def test_una_ventana_que_no_abre(self):
        with self.assertRaisesRegex(ValueError, "la ventana no abre"):
            self.probar("ventana/paneles/tareas.js", lambda t: t.replace("export const tareas", "export const otras").replace("export function tareas", "export function otras"))


if __name__ == "__main__":
    unittest.main()
