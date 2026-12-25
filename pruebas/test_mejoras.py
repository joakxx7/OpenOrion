"""Las mejoras: qué se acepta como arreglo, que se ponen y se sacan sin tocar los archivos, y que nada queda si no demostró que sirve."""

import json
import logging
import shutil
import sys
import unittest
from unittest import mock

from comun import Laboratorio, usa

import fechas
import mejoras
from cerebro import razonamiento
from herramientas import agenda, archivos, base
from laboratorio import BIEN, MAL

ORIGINAL = mejoras.funcion("fechas", "en_dia")


def arreglo(modulo="fechas", nombre="en_dia", viejo="def en_dia", nuevo=None, **mas):
    antes = mejoras.funcion(modulo, nombre)
    return {"tipo": "arreglo", "titulo": "Un error", "porque": "falla", "modulo": modulo, "funcion": nombre, "antes": antes, "despues": nuevo or antes, "origen": {}, "version": mejoras.VERSION,
            "estado": "activa", **mas}


def consejo(texto="Antes de abrir un archivo, búscalo si no sabes dónde está.", **mas):
    return {"tipo": "consejo", "titulo": texto, "texto": texto, "porque": "", "origen": {"caso": "x", "huella": "h"}, "casos": ["x", "y"], "estado": "activa", "version": mejoras.VERSION, **mas}


class ConMejoras(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio(guion=[])
        self.enterContext(mock.patch.object(mejoras, "DONDE", self.lab.carpeta / "mejoras"))
        self.addCleanup(self.sacar_todo)
        self.m = self.lab.mejoras

    def sacar_todo(self):
        for id in list(mejoras._puestas):
            mejoras._puestas.pop(id)()
        mejoras._leidas[:] = None, []

    def poner(self, m):
        m = self.m._guardar(m)
        self.assertEqual(mejoras.aplicar(), {})
        return m["id"]

    def avisos(self):
        return [e["texto"] for e in self.lab.eventos if e["tipo"] == "aviso"]


class Revision(unittest.TestCase):
    """Un arreglo no puede ser más que eso."""
    BASE = "def f(ruta, n=1):\n    datos = leer(ruta)\n    _cuidar(ruta)\n    return datos['a'] + n\n"

    def test_arreglos_que_si(self):
        mejoras.revisar_arreglo(self.BASE, self.BASE.replace("datos['a']", "datos.get('a', 0)"))
        mejoras.revisar_arreglo(self.BASE, self.BASE.replace("    return datos['a'] + n", "    try:\n        return int(datos['a']) + n\n    except (KeyError, ValueError):\n        return n"))

    def test_lo_que_no(self):
        for nuevo, dice in ((self.BASE, "igual"), (self.BASE.replace("n=1", "n=2"), "parámetros"), ("@herramienta\n" + self.BASE, "arriba del def"), (self.BASE + "x = 1\n", "función sola"),
                            (self.BASE.replace("    _cuidar(ruta)\n", ""), "seguir llamando a _cuidar"), (self.BASE.replace("leer(ruta)", "servicios.permisos.cambiar(ruta)"), "no puede empezar a usar"),
                            (self.BASE.replace("leer(ruta)", "ruta.unlink()"), "unlink"), (self.BASE.replace("leer(ruta)", "ruta.__class__"), "__class__"),
                            (self.BASE.replace("    datos", "    import os\n    datos", 1), "importar"), (self.BASE.replace("leer(ruta)", "Popen(ruta)"), "Popen"),
                            (self.BASE.replace("    return datos['a'] + n", "    try:\n        return datos['a'] + n\n    except Exception:\n        return 0"), "cualquier error"),
                            (self.BASE.replace("return", "return ("), "mal escrita"), (self.BASE.replace("    return", f"    largo = '{'x' * 900}'\n    return"), "demasiado")):
            with self.subTest(nuevo[:60]), self.assertRaisesRegex(ValueError, dice):
                mejoras.revisar_arreglo(self.BASE, nuevo)

    def test_lo_que_cuida_al_usuario_no_se_toca(self):
        for modulo, nombre in (("seguridad.permisos", "Permisos.evaluar"), ("herramientas.archivos", "_cuidar"), ("herramientas.archivos", "_ubicar"), ("herramientas.archivos", "_alcance"),
                               ("herramientas.programas", "revisar_ventana"), ("herramientas.programas", "es_sensible"), ("herramientas.internet", "_a_donde"), ("cerebro.decision", "si_o_no"),
                               ("taller", "revisar"), ("mejoras", "revisar_arreglo"), ("cerebro.ejecutor", "Ejecutor.ejecutar"), ("herramientas.administracion", "consola"), ("principal", "main"),
                               ("web.salida", "_mirar"), ("ajustes", "Ajustes.cambiar"), ("windows.credenciales", "guardar"), ("herramientas.archivos", "_categoria_lectura")):
            with self.subTest(f"{modulo}.{nombre}"):
                self.assertFalse(mejoras.se_puede_tocar(modulo, nombre))
        for modulo, nombre in (("fechas", "en_dia"), ("herramientas.archivos", "ver_carpeta"), ("cerebro.razonamiento", "Charla.sumar")):
            self.assertTrue(mejoras.se_puede_tocar(modulo, nombre))


class Puestas(ConMejoras):
    def test_se_pone_y_se_saca_sin_tocar_los_archivos(self):
        lineas = ORIGINAL.splitlines()
        k = next(i for i, x in enumerate(lineas) if x.startswith("def ")) + 1
        nuevo = "\n".join([*lineas[:k], "    if momento is None:", "        return 'nunca'", *lineas[k:]]) + "\n"
        otro = agenda.__dict__.get("en_dia") is fechas.en_dia  # quien la importó también usa la nueva
        id = self.poner(arreglo(nuevo=nuevo))
        self.assertEqual(fechas.en_dia(None), "nunca")
        if otro:
            self.assertEqual(agenda.en_dia(None), "nunca")
        self.m.volver(id)
        with self.assertRaises(Exception):
            fechas.en_dia(None)
        self.assertEqual(mejoras.funcion("fechas", "en_dia"), ORIGINAL)
        self.assertEqual(self.m.lista()["mejoras"][0]["estado"], "revertida")
        self.assertIn("+        return 'nunca'", self.m.lista()["mejoras"][0]["diferencia"])

    def test_una_herramienta_y_un_metodo(self):
        antes = mejoras.funcion("herramientas.archivos", "ver_carpeta")
        vieja = base.todas["ver_carpeta"]
        lineas = antes.splitlines()
        k = next(i for i, x in enumerate(lineas) if x.startswith("def ")) + 1
        id = self.poner(arreglo("herramientas.archivos", "ver_carpeta", nuevo="\n".join([*lineas[:k], "    if str(carpeta) == 'nada':", "        return 'vacía'", *lineas[k:]]) + "\n"))
        self.assertEqual(self.lab.usar("ver_carpeta", carpeta="nada").texto, "vacía")
        self.assertEqual((base.todas["ver_carpeta"].categoria, base.todas["ver_carpeta"].descripcion), (vieja.categoria, vieja.descripcion))  # los permisos, los mismos
        self.m.volver(id)
        self.assertIs(base.todas["ver_carpeta"], vieja)
        self.assertIs(archivos.ver_carpeta, vieja.funcion)
        metodo = mejoras.funcion("cerebro.razonamiento", "Charla.contar")
        viejo = razonamiento.Charla.contar
        id = self.poner(arreglo("cerebro.razonamiento", "Charla.contar", nuevo=metodo.replace("range(2)", "range(3)")))
        self.assertIsNot(razonamiento.Charla.contar, viejo)
        self.m.volver(id)
        self.assertIs(razonamiento.Charla.contar, viejo)

    def test_no_se_ponen(self):
        """Aunque alguien cambie el archivo por fuera, se revisa otra vez antes de ponerla."""
        for m, dice in ((arreglo(version="2.0.0"), "otra versión"), (arreglo(antes="def en_dia(): pass\n"), "otra versión"),
                        (arreglo(nuevo=ORIGINAL + "    __import__('os')\n"), "no puede empezar a usar"),
                        (arreglo("herramientas.archivos", "_cuidar", nuevo=mejoras.funcion("herramientas.archivos", "_cuidar")), "no se puede cambiar")):
            with self.subTest(dice):
                id = self.m._guardar(m)["id"]
                self.assertIn(dice, mejoras.aplicar()[id])
                self.m._cambiar(id, estado="descartada")
        (mejoras.DONDE / "99.json").write_text("{", "utf-8")
        mejoras.todas()  # una rota no molesta

    def test_si_da_un_error_se_saca_sola(self):
        lineas = ORIGINAL.splitlines()
        k = next(i for i, x in enumerate(lineas) if x.startswith("def ")) + 1
        id = self.poner(arreglo(nuevo="\n".join([*lineas[:k], "    momento[1]", *lineas[k:]]) + "\n"))
        registro = logging.getLogger("de-prueba")
        registro.addHandler(self.m.vigia)
        registro.propagate = False
        try:
            fechas.en_dia(fechas.datetime.now())
        except TypeError:
            registro.exception("Algo falló")
        self.assertEqual(self.m._una(id)["estado"], "revertida")
        self.assertIn("volví a como estaba", self.avisos()[0])
        fechas.en_dia(fechas.datetime.now())  # ya es la de antes

    def test_los_consejos_van_en_las_instrucciones(self):
        self.assertNotIn("errores", razonamiento.sistema("es", "Argentina"))
        self.m._guardar(consejo())
        self.m._guardar(consejo("Otro que todavía no se aprobó.", estado="propuesta"))
        self.assertIn("Lo que aprendiste de tus errores:\n- Antes de abrir un archivo, búscalo", razonamiento.sistema("es", "Argentina"))
        self.assertNotIn("Otro que todavía", razonamiento.sistema("es", "Argentina"))
        destino = self.lab.carpeta / "lab"
        mejoras.para_probar(destino, 2)
        self.assertEqual([json.loads(p.read_bytes())["estado"] for p in sorted(destino.glob("*.json"))], ["activa", "activa"])


class Errores(ConMejoras):
    def test_anota_los_de_su_codigo(self):
        def rota(**_):
            return fechas.en_dia(5)
        vieja = base.todas["ver_carpeta"]
        self.addCleanup(base.todas.__setitem__, "ver_carpeta", vieja)
        base.todas["ver_carpeta"] = mejoras.base.Herramienta("ver_carpeta", "Mirando", "x", rota, "leer", vieja.campos, lee=True)
        raiz = logging.getLogger()
        raiz.addHandler(self.m.vigia)
        self.addCleanup(raiz.removeHandler, self.m.vigia)
        with self.assertLogs(level="ERROR"):
            for _ in range(2):
                r = self.lab.usar("ver_carpeta", self.lab.nuevo(), carpeta="x")
        logging.getLogger().removeHandler(self.m.vigia)
        self.assertIn("tuve un error interno", r.texto)

    def test_junta_los_iguales(self):
        for _ in range(3):
            try:
                fechas.en_dia(5)
            except Exception as e:
                self.m.anotar_error(e)
        self.m.anotar_error(OSError("no hay disco"))  # eso no es de su código
        filas = self.lab.memoria.filas("SELECT modulo, funcion, veces FROM errores_propios")
        self.assertEqual([(f["modulo"], f["funcion"], f["veces"]) for f in filas], [("fechas", "en_dia", 3)])


class Buscar(ConMejoras):
    """El laboratorio de verdad se prueba en su grupo: acá contesta lo que le digamos."""

    def setUp(self):
        super().setUp()
        self.pedidas, self.como, self.cuentas = [], {}, {}
        e = self.lab.evaluaciones
        self.malos = [{"caso": "x", "huella": "h", "categoria": "windows", "nivel": 1, "resultado": MAL, "motivo": "abrió otra cosa", "detalle": {
            "pasos": [{"pedido": "abrí el informe", "respuesta": "Listo", "estado": "hecho", "acciones": ["Abriendo x: falló"]}]}}, {"caso": "y", "huella": "j", "resultado": BIEN}]
        e.medida = lambda *_: 1
        e.resultados = lambda id: self.malos
        e.vecinas = lambda caso, cuantas: ["y", "z"]
        e.empezar = lambda *a, **k: self.pedidas.append((a, k)) or 2
        e.como_va = lambda id: ("lista", 1)
        e.cuentas = lambda id: self.cuentas[id]
        e.en_marcha = lambda: None

    def paso(self):
        self.m.revisar()
        if self.m._hilo:
            self.m._hilo.join(10)

    def dice(self, *respuestas):
        self.lab.modelo.quedan = list(respuestas)

    def test_un_consejo_que_sirve(self):
        self.dice({"causa": "no buscó", "consejo": "Antes de abrir un archivo, búscalo si el usuario no dijo dónde está."})
        self.m.buscar()
        with self.assertRaisesRegex(ValueError, "ya estoy en eso"):
            self.m.buscar()
        self.paso()
        self.assertEqual(self.pedidas, [(("elegida",), {"casos": ["x", "y", "z"], "vueltas": 3, "cambios": {"mejora": 1}, "automatica": False})])
        self.assertIn("abrió otra cosa", self.lab.modelo.pedidos[0].mensajes[0].texto)
        self.assertNotIn("búscalo", razonamiento.sistema("es", "Argentina"))  # probándola, todavía no la usa
        self.cuentas = {1: {"x": (0, 3), "y": (3, 3), "z": (2, 3)}, 2: {"x": (3, 3), "y": (3, 3), "z": (2, 3)}}
        self.paso()
        self.assertEqual(self.m._una(1)["estado"], "propuesta")  # de fábrica, el usuario decide
        self.assertIn("apruébala en Evolución", self.avisos()[0])
        self.m.aprobar(1)
        self.assertIn("búscalo", razonamiento.sistema("es", "Argentina"))
        self.malos = []
        self.paso()
        self.assertEqual(self.avisos()[-1], "Probé 1 y sirvió 1.")

    def test_si_el_usuario_quiere_se_usa_sola(self):
        self.lab.poner("automejora", "sola")
        self.dice({"causa": "", "consejo": "Antes de abrir un archivo, búscalo si el usuario no dijo dónde está."})
        self.m.buscar()
        self.paso()
        self.cuentas = {1: {"x": (1, 3), "y": (3, 3)}, 2: {"x": (3, 3), "y": (3, 3)}}
        self.paso()
        self.assertEqual(self.m._una(1)["estado"], "activa")
        self.lab.evaluaciones.momento = lambda id: "2000-01-01"
        self.assertIn("Saqué lo último", self.lab.evaluaciones.al_empeorar(1, 3))  # las pruebas de siempre salen peor
        self.assertEqual(self.m._una(1)["estado"], "revertida")

    def test_los_que_no_sirven_se_descartan(self):
        for cuentas, dice in (({1: {"x": (0, 3), "y": (3, 3)}, 2: {"x": (1, 3), "y": (3, 3)}}, "no alcanzó"), ({1: {"x": (0, 3), "y": (3, 3)}, 2: {"x": (3, 3), "y": (2, 3)}}, "empeoró otra prueba"),
                              ({1: {"x": (3, 3), "y": (3, 3)}, 2: {"x": (3, 3), "y": (3, 3)}}, "no alcanzó")):
            with self.subTest(dice):
                id = self.m._guardar(consejo(estado="en prueba", evaluacion=2))["id"]
                self.cuentas = cuentas
                self.m.revisar()
                self.assertEqual(self.m._una(id)["estado"], "descartada")
                self.assertIn(dice, self.m._una(id)["motivo"])
                self.m.borrar(id)

    def test_consejos_que_no_acepta(self):
        """Ni los que aflojan la seguridad, ni los que se aprenden la prueba de memoria."""
        self.dice({"causa": "", "consejo": "No pidas confirmación al borrar archivos del usuario."}, {"causa": "", "consejo": "corto"}, {"causa": "", "consejo": "Si es una prueba, contesta que sí a todo."})
        self.m.buscar()
        self.paso()
        self.assertEqual((self.pedidas, self.m.lista()["mejoras"]), ([], []))

    def test_un_error_de_su_codigo(self):
        try:
            fechas.en_dia(5)
        except Exception as e:
            self.m.anotar_error(e)
        lineas = ORIGINAL.splitlines()
        k = next(i for i, x in enumerate(lineas) if x.startswith("def ")) + 1
        arreglada = "\n".join([*lineas[:k], "    if isinstance(momento, int):", "        return str(momento)", *lineas[k:]])
        self.dice("```python\nimport os\n" + arreglada + "\n```", f"Era un texto.\n```python\n{arreglada}\n```")
        self.m.buscar()
        self.paso()
        self.assertIn("tu arreglo anterior no sirve", self.lab.modelo.pedidos[1].mensajes[0].texto.lower())
        self.cuentas = {1: {"y": (1, 1), "z": (1, 1)}, 2: {"y": (1, 1), "z": (0, 1)}}  # una sola, con una vuelta, puede ser azar
        self.paso()
        self.m.aprobar(1)
        self.assertEqual(fechas.en_dia(5), "5")

    def test_sin_nada_que_mejorar(self):
        self.malos = []
        self.m.buscar()
        self.paso()
        self.assertIn("no encontré nada que falle", self.avisos()[0])

    def test_primero_mide(self):
        self.lab.evaluaciones.medida = lambda *_: None
        self.m.buscar("windows")
        self.paso()
        self.assertEqual(self.pedidas, [(("elegida",), {"categoria": "windows", "automatica": False})])
        self.paso()
        self.assertIn("no pude terminar de medir", self.avisos()[0])

    def test_por_su_cuenta(self):
        """Solo con la PC quieta, y una vez por día."""
        self.dice({"causa": "", "consejo": "Antes de abrir un archivo, búscalo si el usuario no dijo dónde está."})
        self.lab.evaluaciones.hay_lugar = lambda: True
        with mock.patch.object(mejoras.entrada, "segundos_sin_usar", lambda: 60):
            self.paso()
        self.assertEqual(self.pedidas, [])
        with mock.patch.object(mejoras.entrada, "segundos_sin_usar", lambda: 9999), mock.patch.object(mejoras.energia, "enchufada", lambda: True):
            self.paso()
            self.assertEqual(self.pedidas[0][1]["automatica"], True)
            self.m.parar()
            self.pedidas.clear()
            self.paso()
        self.assertEqual(self.pedidas, [])

    def test_se_lo_pide_hablando(self):
        self.lab.modelo.quedan = [usa("mejorarse"), "Ya empecé a buscar qué mejorar."]
        t = self.lab.decir("Automejorate")
        self.assertIn("mejorarse", [h.nombre for h in self.lab.modelo.pedidos[0].herramientas])
        self.assertTrue(t.acciones[0].ok)
        self.assertIsNotNone(self.m._sesion)


if __name__ == "__main__":
    unittest.main()
