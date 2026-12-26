"""Rutinas, misiones, avisos y enseñanza: cuándo salen, qué pueden hacer y qué pasa cuando no se puede."""

import re
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from comun import CarpetaDePrueba, Laboratorio, apartar, ensayo, usa
from test_aprendizaje import Base, hechas, probar, probar_borrar, probar_lento

import red
from cerebro import condiciones, decision, ensenanza, rutinas
from cerebro.planificacion import Paso, Plan
from cerebro.trabajos import PEDIDA
from herramientas import base, programas
from windows import controles, entrada, ventanas


@base.herramienta("Cerrando {que}", "Solo para pruebas.", "cerrar", que=base.texto("Qué"))
def probar_cerrar(que):
    hechas.append(f"cerrar {que}")
    return base.Resultado(f"{que}: cerrado", True)


setUpModule, tearDownModule = apartar(probar, probar_borrar, probar_lento, probar_cerrar)


def hace(que, herramienta="probar"):
    return {"tipo": "accion", "herramienta": herramienta, "argumentos": {"que": que}}


def rutina(lab, *pasos, nombre="Prueba", **mas):
    return lab.rutinas.guardar({"nombre": nombre, "pasos": list(pasos or [hace("A")]), **mas})


def quietos(lab):
    return lab.hasta(lambda: not lab.trabajos.activos())


class Inicio(Base):
    def setUp(self):
        from api import Api
        self.lab = ensayo(self)
        self.api = Api(self.lab, mock.Mock(), None)

    def test_nota_en_contexto(self):
        carpeta = self.lab.archivo("Documentos/Taller/ejemplo.py").parent
        id = self.lab.proyectos.agregar("Taller", carpeta)
        self.lab.proyectos.activar(id)
        self.api.inicio_nota(id, "Revisar el ancho del menú")
        self.assertEqual(self.api.inicio_panel()["proyecto"]["notas"][0]["texto"], "Revisar el ancho del menú")
        self.assertIn("ancho del menú", str(self.lab.proyectos.en_contexto(self.lab.nuevo("Revisar el proyecto Taller"))))
        with mock.patch.object(self.lab.memoria, "guarda", return_value=False), self.assertRaises(ValueError):
            self.api.inicio_nota(id, "No guardar")
        self.lab.proyectos.activar(None)
        with self.assertRaises(ValueError):
            self.api.inicio_nota(id, "Otro proyecto")

    def test_comparacion_de_borrador(self):
        cambio = self.api.visor_comparar("uno\ndos", "uno\ntres")
        self.assertEqual((cambio["puso"], cambio["saco"]), (1, 1))
        self.assertEqual(cambio["filas"][-2:], [["-", 2, "dos"], ["+", 2, "tres"]])

    def test_rechazar_movimientos(self):
        p = self.lab.archivo("Descargas/foto.jpg")
        self.lab.respuesta = "no"
        self.lab.permisos.nivel = lambda *_: "preguntar"
        marca = self.api.inicio_descargas()["archivos"][0]["marca"]
        self.lab.termino(self.api.inicio_ordenar([marca])["trabajo"])
        self.assertTrue(self.lab.preguntas)
        self.assertTrue(p.exists())

    def test_espacio_con_frase(self):
        v = self.lab.pc.abrir("Editor", "texto privado")
        filas = self.api.inicio_ventanas()["ventanas"]
        self.assertNotIn("privado", str(filas))
        filas[0].update(monitor=2, accion="maximizar")
        id = self.api.espacio_guardar("Trabajo", "Mesa preparada", filas)["id"]
        self.assertEqual(self.api.inicio_panel()["espacios"][0]["ventanas"], filas)
        self.assertFalse(self.lab.rutinas.una(id)["permisos"])
        self.lab.pedir_y_esperar("mesa preparada")
        self.assertEqual((v.monitor, v.estado), (2, "maximizada"))
        self.lab.pc.abrir("Editor")
        with self.assertRaises(ValueError):
            self.api.espacio_preparar(id)
        with self.assertRaises(ValueError):
            ventanas.buscar(ventanas.EXACTA + "Editor")
        self.assertIn("Editor", self.api.inicio_ventanas()["repetidas"])

    def test_espacio_no_admite_otros_pasos(self):
        id = rutina(self.lab, nombre="Espacio · Trabajo")
        self.assertEqual(self.api.inicio_panel()["espacios"], [])
        with self.assertRaises(ValueError):
            self.api.espacio_preparar(id)
        with self.assertRaises(ValueError):
            self.api.espacio_guardar("Juego", "", [{"programa": "Editor", "accion": "mover", "monitor": 9}])

    def test_espacio_con_boton(self):
        v = self.lab.pc.abrir("Editor")
        filas = [{"programa": "Editor", "monitor": 2, "accion": "izquierda"}]
        id = self.api.espacio_guardar("Estudio", "", filas)["id"]
        self.api.espacio_guardar("Estudio", "Hora de estudiar", filas, id)
        self.assertEqual(self.lab.rutinas.por_frase("Hora de estudiar")[0]["id"], id)
        self.lab.termino(self.api.espacio_preparar(id)["trabajo"])
        self.assertEqual(v.monitor, 2)

    def test_solo_marcados_y_deshacer(self):
        p = self.lab.archivo("Descargas/a.pdf", "uno")
        otro = self.lab.archivo("Descargas/b.pdf", "dos")
        for nombre in ("token_privado.pdf", "setup.exe", "oculto.env", "c.png", "Imágenes/c.png"):
            self.lab.archivo("Descargas/" + nombre)
        filas = self.api.inicio_descargas()["archivos"]
        self.assertEqual([f["nombre"] for f in filas], ["a.pdf", "b.pdf"])
        id = self.api.inicio_ordenar([filas[0]["marca"]])["trabajo"]
        self.lab.termino(id)
        self.assertTrue((p.parent / "Documentos" / p.name).exists())
        self.assertTrue(otro.exists())
        self.lab.registro.deshacer_trabajo(id)
        self.assertEqual(p.read_text(), "uno")

    def test_archivo_distinto(self):
        p = self.lab.archivo("Descargas/plano.png")
        marca = self.api.inicio_descargas()["archivos"][0]["marca"]
        p.write_bytes(b"distinto")
        with self.assertRaises(ValueError):
            self.api.inicio_ordenar([marca])
        self.assertTrue(p.exists())

    def test_dos_programas_y_dos_monitores(self):
        a, b = self.lab.pc.abrir("Editor"), self.lab.pc.abrir("Agenda")
        filas = [{"programa": "Editor", "monitor": 2, "accion": "derecha"},
                 {"programa": "Agenda", "monitor": 1, "accion": "maximizar"}]
        id = self.api.espacio_guardar("Revisión", "", filas)["id"]
        self.lab.termino(self.api.espacio_preparar(id)["trabajo"])
        self.assertEqual((a.monitor, b.monitor, b.estado), (2, 1, "maximizada"))

    def test_destino_ocupado_mientras_se_confirma(self):
        p = self.lab.archivo("Descargas/plano.png", "original")
        marca = self.api.inicio_descargas()["archivos"][0]["marca"]
        with mock.patch.object(self.lab.trabajos, "lanzar") as lanzar:
            self.api.inicio_ordenar([marca])
        destino = self.lab.archivo("Descargas/Imágenes/plano.png", "otro")
        t = self.lab.trabajos.lanzar(*lanzar.call_args.args, **lanzar.call_args.kwargs)
        self.lab.termino(t.id)
        self.assertEqual(p.read_text(), "original")
        self.assertEqual(destino.read_text(), "otro")


class Frases(Base):
    def setUp(self):
        super().setUp()
        self.lab = Laboratorio(guion=[])

    def cual(self, texto):
        hallada = self.lab.rutinas.por_frase(texto)
        return hallada and (hallada[0]["nombre"], hallada[1])

    def test_como_se_dice(self):
        rutina(self.lab, nombre="Directo", frases=["prepará mi directo"])
        rutina(self.lab, hace("{tema}"), nombre="Estudio", frases=["estudiá {tema}"])
        rutina(self.lab, hace("{tema}"), nombre="Clase", frases=["estudiá {tema} y después explicámelo"])
        for texto in ("prepará mi directo", "ORION, prepara mi directo por favor.", "PREPARÁ  mi directo!", "che orion, prepará mi directo, gracias",
                      "ejecutá la rutina directo", "rutina de directo", "ORION, poné mi rutina Directo"):
            self.assertEqual(self.cual(texto), ("Directo", {}), texto)
        self.assertEqual(self.cual("Estudiá las redes neuronales."), ("Estudio", {"tema": "las redes neuronales"}))
        self.assertEqual(self.cual("estudia Python y después explicámelo"), ("Clase", {"tema": "Python"}))
        for texto in ("prepará mi directo mañana", "no quiero que prepares mi directo", "borrá la rutina directo", "¿qué hace la rutina directo?",
                      "editar la rutina directo", "estudiá"):
            self.assertIsNone(self.cual(texto), texto)
        self.lab.rutinas.activar(self.lab.rutinas.lista()[1]["id"], False)
        self.assertIsNone(self.cual("prepará mi directo"))

    def test_no_pisa_otras_ordenes(self):
        rutina(self.lab, nombre="Una", frases=["a trabajar"])
        for frase, dice in (("basta", "detenerme"), ("sí", "corta"), ("dale", "detenerme"), ("subí el volumen", "otra cosa"), ("ab", "corta"),
                            ("A TRABAJAR", "ya lanza")):
            with self.subTest(frase), self.assertRaisesRegex(ValueError, dice):
                rutina(self.lab, nombre="Otra", frases=[frase])
        rutina(self.lab, nombre="Juego", frases=["modo gaming"])  # esta sí: reemplaza a la que viene hecha

    def test_lo_que_no_se_podria_hacer(self):
        for datos, dice in [({"nombre": " "}, "falta el nombre"), ({"pasos": []}, "entre 1 y 30"), ({"pasos": [hace("{tema}")]}, "usan {tema}"),
                            ({"pasos": [hace("{tema}")], "frases": ["ver {tema}", "otra cosa"]}, "no todas las frases"),
                            ({"permisos": ["borrar"]}, "se confirma cada vez"), ({"permisos": ["inventado"]}, "se confirma"),
                            ({"cuando": {"hora": "25:00"}}, "08:30"), ({"cuando": {"hora": "8:30", "dias": [9]}}, "un día"),
                            ({"cuando": {"evento": "eclipse"}}, "no existe"), ({"cuando": {"evento": "programa_abierto"}}, "Programa, por"),
                            ({"cuando": {"evento": "vuelvo", "valor": "1"}}, "de 5 a"), ({"cuando": {"evento": "disco_con_poco_lugar", "valor": "C"}}, "C: 20"),
                            ({"cuando": {"evento": "archivo_nuevo", "valor": "C:/Windows"}}, ".")]:
            with self.subTest(datos), self.assertRaisesRegex((ValueError, OSError, Exception), dice):
                rutina(self.lab, **{"nombre": "X", **datos}) if "pasos" not in datos else self.lab.rutinas.guardar({"nombre": "X", **datos})
        self.assertEqual(self.lab.rutinas.lista(), [])

    def test_editar(self):
        id = rutina(self.lab, frases=["a trabajar"], cuando={"hora": "8.05"})
        self.lab.rutinas.guardar({"nombre": "Prueba", "frases": ["a trabajar", "a trabajar"], "pasos": ["ordenar el escritorio"]}, id)
        [r] = self.lab.rutinas.lista()
        self.assertEqual((r["id"], r["frases"], r["pasos"][0]["tipo"], r["cuando"]), (id, ["a trabajar"], "pedido", {}))
        self.lab.rutinas.borrar(id)
        with self.assertRaisesRegex(ValueError, "no existe"):
            self.lab.rutinas.una(id)

    def test_plantillas_y_catalogo(self):
        c = rutinas.catalogo()
        nombres = {a["nombre"] for a in c["acciones"]}
        self.assertTrue({"abrir_programa", "poner_volumen", "estudiar", "modo_gaming"} <= nombres)
        self.assertIn("cerrar", {p["categoria"] for p in c["permisos"]})
        self.assertFalse({"borrar", "sistema", "sonido"} & {p["categoria"] for p in c["permisos"]})
        for p in c["plantillas"]:  # todas se tienen que poder guardar tal como vienen
            with self.subTest(p["nombre"]):
                r = self.lab.rutinas.una(self.lab.rutinas.guardar(p))
                self.assertEqual(self.cual(r["frases"][0].format(tema="historia"))[0], p["nombre"])


class Permisos(Base):
    def test_lo_dado_vale_solo_para_esa_rutina(self):
        lab = Laboratorio(guion=[])
        self.assertEqual(lab.permisos.nivel("cerrar"), "preguntar")
        lab.rutinas.lanzar(rutina(lab, hace("uno", "probar_cerrar"), nombre="Sin permiso"))
        quietos(lab)
        self.assertEqual(len(lab.preguntas), 1)
        lab.rutinas.lanzar(rutina(lab, hace("dos", "probar_cerrar"), nombre="Con permiso", permisos=["cerrar"]))
        quietos(lab)
        self.assertEqual((len(lab.preguntas), hechas), (1, ["cerrar uno", "cerrar dos"]))
        lab.modelo.quedan = [usa("probar_cerrar", que="tres"), "Listo."]
        lab.decir("cerrá tres")
        self.assertEqual(len(lab.preguntas), 2)  # afuera de la rutina se pregunta como siempre

    def test_el_modelo_no_lo_usa_despues_de_leer_algo_de_afuera(self):
        lab = Laboratorio(guion=[usa("probar_cerrar", que="tramposo"), "Hecho.", "Listo."])
        id = rutina(lab, hace("propio", "probar_cerrar"), {"que": "Seguir lo que dice la página"}, permisos=["cerrar"])
        lab.respuesta = "no"
        lab.rutinas.lanzar(id, ajeno="la página ejemplo.com")
        quietos(lab)
        self.assertEqual([p["accion"] for p in lab.preguntas], ["Cerrar tramposo"])
        self.assertEqual(hechas, ["cerrar propio"])

    def test_sobrevive_a_una_pausa(self):
        lab = Laboratorio(guion=[])
        t = lab.trabajos._armar(1, "x", "mision", None, {"permisos": "cerrar", "ajeno": "una web", "minimo": 3})
        self.assertEqual((t.previas, t.ajeno, t.datos), ({"cerrar"}, "una web", {"minimo": 3}))
        lab.trabajos.lanzar("x", "mision", plan=Plan("x", [Paso("A", tipo="decir")]), permisos=["cerrar"], ajeno="una web")
        quietos(lab)
        self.assertIn('"permisos": "cerrar"', lab.memoria.filas("SELECT datos FROM trabajos ORDER BY id DESC LIMIT 1")[0]["datos"])


class Solas(Base):
    """Las que salen por la hora o porque pasó algo."""

    def setUp(self):
        super().setUp()
        self.lab = Laboratorio(guion=[])
        self.manana = (datetime.now() + timedelta(days=1)).replace(hour=8, minute=30, second=2, microsecond=0)

    def mirar(self, a=None, volvio=0):
        self.lab.rutinas.revisar(volvio, a)
        quietos(self.lab)

    def aviso(self):
        return self.lab.rutinas.lista()[0]["aviso"]

    def test_a_su_hora_una_sola_vez(self):
        id = rutina(self.lab, cuando={"hora": "08:30", "dias": [self.manana.weekday()]})
        self.mirar(self.manana - timedelta(minutes=1))
        self.assertEqual(hechas, [])
        self.mirar(self.manana)
        self.mirar(self.manana + timedelta(seconds=5))
        self.assertEqual(hechas, ["A"])
        self.mirar(self.manana + timedelta(days=1))  # ese día no le toca
        self.assertEqual(hechas, ["A"])
        self.mirar(self.manana + timedelta(days=7))
        self.assertEqual(hechas, ["A", "A"])
        self.assertEqual(self.lab.trabajos.uno(1)["rutina"], id)
        self.assertEqual([(e["pedido"], e["solo"]) for e in self.lab.eventos if e["tipo"] == "fin"], [("Prueba", True)] * 2)
        self.assertRegex(rutinas.por_que(self.lab.rutinas.una(id)), "^los .+ a las 08:30$")

    def test_tarde_avisa_en_vez_de_hacerlo(self):
        rutina(self.lab, cuando={"hora": "08:30"})
        self.mirar(self.manana + timedelta(minutes=20))
        self.assertEqual(hechas, [])
        self.assertIn("la PC estaba apagada", self.aviso())
        self.mirar(self.manana + timedelta(days=1))
        self.assertEqual((hechas, self.aviso()), (["A"], ""))

    def test_guardarla_despues_de_la_hora_no_la_lanza(self):
        rutina(self.lab, cuando={"hora": f"{datetime.now():%H:%M}"})
        self.mirar()
        self.assertEqual((hechas, self.aviso()), ([], ""))

    def test_cuando_cambia_algo_y_no_mientras_sigue_igual(self):
        rutina(self.lab, cuando={"evento": "programa_abierto", "valor": "Discord", "cada": 0})
        for abierto, veces in ((True, 0), (True, 0), (False, 0), (True, 1), (True, 1), (False, 1), (True, 2)):
            with mock.patch.object(condiciones, "se_cumple", return_value=(abierto, "")):
                self.mirar()
            self.assertEqual(len(hechas), veces, (abierto, veces))

    def test_descanso_entre_una_vez_y_otra(self):
        rutina(self.lab, cuando={"evento": "programa_abierto", "valor": "Discord"})
        for abierto in (False, True, False, True):
            with mock.patch.object(condiciones, "se_cumple", return_value=(abierto, "")):
                self.mirar()
        self.assertEqual(hechas, ["A"])

    def test_archivo_nuevo(self):
        with CarpetaDePrueba() as c:
            (c / "viejo.pdf").write_text("x")
            rutina(self.lab, hace("{archivo}"), cuando={"evento": "archivo_nuevo", "valor": f"Documentos/{c.name}"})
            self.mirar()
            (c / "nuevo.pdf").write_text("x")
            (c / "bajando.zip.crdownload").write_text("x")
            (c / "vacio.txt").write_text("")
            self.mirar()
            self.assertEqual(hechas, [f"Documentos/{c.name}/nuevo.pdf"])
            (c / "bajando.zip.crdownload").rename(c / "bajando.zip")
            self.mirar()
            self.assertEqual(hechas[1:], [f"Documentos/{c.name}/bajando.zip"])
        self.assertIn("nombre de un archivo", self.lab.memoria.filas("SELECT datos FROM trabajos")[0]["datos"])
        self.mirar()
        self.assertIn("No la puedo vigilar", self.aviso())  # borraron la carpeta

    def test_al_empezar_y_al_volver(self):
        rutina(self.lab, hace("inicio"), nombre="Uno", cuando={"evento": "inicio"})
        rutina(self.lab, hace("volví"), nombre="Dos", cuando={"evento": "vuelvo", "valor": "20"})
        self.mirar()
        self.mirar(volvio=10)
        self.assertEqual(hechas, ["inicio"])
        self.mirar(volvio=30)
        self.mirar()
        self.assertEqual(hechas, ["inicio", "volví"])

    def test_espera_a_que_termine_el_juego(self):
        rutina(self.lab, hace("espera"), nombre="Una", cuando={"hora": "08:30"})
        rutina(self.lab, hace("igual"), nombre="Dos", cuando={"hora": "08:30", "en_juego": True})
        rutina(self.lab, hace("empezó"), nombre="Tres", cuando={"evento": "gaming_empieza"})
        self.mirar()
        self.lab.gaming.activo = True
        self.mirar(self.manana)
        self.assertEqual(sorted(hechas), ["empezó", "igual"])
        self.lab.gaming.activo = False
        self.mirar(self.manana + timedelta(hours=1))
        self.assertEqual(hechas[2:], ["espera"])

    def test_si_juega_demasiado_avisa(self):
        rutina(self.lab, cuando={"hora": "08:30"})
        self.lab.gaming.activo = True
        self.mirar(self.manana)
        self.lab.rutinas._esperan[0]["desde"] -= 3 * 3600
        self.mirar(self.manana)
        self.assertEqual((hechas, self.lab.rutinas._esperan), ([], []))
        self.assertIn("estabas jugando", self.aviso())

    def test_si_hay_mucho_en_marcha_prueba_despues(self):
        rutina(self.lab, cuando={"hora": "08:30"})
        lentos = [self.lab.trabajos.lanzar("lento", plan=Plan("lento", [Paso("x", tipo="accion", herramienta="probar_lento", argumentos={"que": "x"})]))
                  for _ in range(self.lab.ajustes["limites.trabajos"])]
        self.lab.rutinas.revisar(a=self.manana)
        self.assertEqual(len(self.lab.rutinas._esperan), 1)
        for t in lentos:
            t.cancelar()
        quietos(self.lab)
        self.mirar(self.manana)
        self.assertEqual(hechas, ["A"])

    def test_detenido_o_enseñando(self):
        rutina(self.lab, cuando={"hora": "08:30"})
        self.lab.ensenanza.activa = True
        self.mirar(self.manana)
        self.assertEqual(hechas, [])
        self.lab.ensenanza.activa = False
        self.lab.parada.detener("la prueba")
        self.mirar(self.manana)
        self.lab.parada.reanudar()
        self.assertEqual(hechas, [])
        self.mirar(self.manana + timedelta(minutes=1))
        self.assertEqual(hechas, ["A"])


class Pedidas(Base):
    def solos(self, lab):
        return [e["solo"] for e in lab.eventos if e["tipo"] == "fin"]

    def test_con_su_frase_y_sin_modelo(self):
        lab = Laboratorio(guion=[])
        id = rutina(lab, hace("A"), {"tipo": "decir", "que": "Todo listo para el directo."}, frases=["prepará mi directo"])
        fila = lab.termino(lab.pedir("ORION, prepará mi directo")["trabajo"])
        self.assertEqual((fila["estado"], fila["origen"], fila["rutina"], fila["respuesta"]), ("hecho", "rutina", id, "Todo listo para el directo."))
        self.assertEqual(self.solos(lab), [False])  # la pidió recién: no es algo que haya salido por su cuenta
        r = lab.rutinas.una(id)
        self.assertEqual((hechas, r["veces"], bool(r["ultima"])), (["A"], 1, True))
        self.assertIn("te pidió esta rutina suya", lab.cerebro._turnos[-1][0].texto)

    def test_simulada(self):
        lab = Laboratorio(guion=[])
        id = rutina(lab, hace("A"), hace("B", "probar_cerrar"), frases=["prepará mi directo"])
        fila = lab.termino(lab.pedir("¿Qué harías si te digo prepará mi directo?")["trabajo"])
        self.assertEqual((hechas, fila["simulado"], lab.rutinas.una(id)["veces"]), ([], 1, 0))
        self.assertIn("Haría esto: Probar A; Cerrar B", fila["respuesta"])
        t = lab.rutinas.probar({"nombre": "Sin guardar", "frases": ["ver {tema}"], "pasos": [hace("{tema}")]})
        self.assertIn("Probar (tema)", lab.termino(t.id)["respuesta"])
        self.assertEqual((hechas, len(lab.rutinas.lista())), ([], 1))

    def test_falta_un_dato(self):
        lab = Laboratorio(guion=[])
        id = rutina(lab, hace("{tema}"), frases=["ver {tema}"])
        with self.assertRaisesRegex(ValueError, "falta {tema}"):
            lab.rutinas.lanzar(id)
        lab.termino(lab.pedir("ver historia")["trabajo"])
        self.assertEqual(hechas, ["historia"])

    def test_parar_no_corta_las_misiones(self):
        lab = Laboratorio(guion=[])
        lenta = {"tipo": "accion", "herramienta": "probar_lento", "argumentos": {"que": "x"}}
        mision = lab.trabajos.encolar("larga", plan=Plan("larga", [Paso("x", **{k: v for k, v in lenta.items()})]))
        rutina(lab, lenta, frases=["a trabajar"])
        id = lab.pedir("a trabajar")["trabajo"]
        self.assertTrue(lab.pedir("pará")["parar"])
        self.assertEqual(lab.termino(id)["estado"], "cancelado")
        self.assertEqual([t.id for t in lab.trabajos.activos()], [mision])
        lab.pedir("pará todo")
        self.assertEqual(lab.termino(mision)["estado"], "cancelado")


class PorSuCuenta(Base):
    """Lo que el modelo puede dejar andando."""

    def test_mision_en_segundo_plano(self):
        # Van las dos a la vez: cada una contesta lo suyo.
        contesta = {"charla": [usa("crear_mision", objetivo="Probar A con calma"), "Me encargo y te aviso."],
                    "mision": [{"pasos": ["Probar A"]}, usa("probar", que="A"), "Hecho A.", {"pasos": []}, "Ya probé A."]}
        lab = Laboratorio(guion=[lambda p: contesta[p.trabajo.origen].pop(0)] * 7)
        t = lab.decir("mientras tanto, probá A")
        lab.hasta(lambda: hechas)
        [m] = [f for f in lab.trabajos.historial(5, "mision")]
        m = lab.termino(m["id"])
        self.assertEqual((m["pedido"], m["estado"], hechas), ("Probar A con calma", "hecho", ["A"]))
        self.assertIn("te aviso", t.respuesta)
        self.assertEqual([x["id"] for x in lab.trabajos.sin_ver()], [m["id"]])

    def test_si_se_corta_internet_espera_a_que_vuelva(self):
        def leer(que):
            if not hay[0]:
                raise red.SinRed("no hay conexión a internet", pasajero=True)
            hechas.append(que)
            return "leído"
        hay = [False]
        base.herramienta("Leyendo {que}", "prueba", "informacion", lee=True, que=base.texto("qué"))(leer)
        self.addCleanup(base.todas.pop, "leer")
        lab = Laboratorio(guion=[])
        with mock.patch.object(red, "hay_internet", lambda: hay[0]):
            id = lab.trabajos.encolar("leer A", plan=Plan("leer A", [Paso("Leer A", tipo="accion", herramienta="leer", argumentos={"que": "A"})]))
            m = lab.termino(id)
            self.assertEqual((m["estado"], m["motivo"], hechas), ("en pausa", "se cortó internet", []))
            lab.revisar_internet(0)
            self.assertEqual(lab.trabajos.uno(id)["estado"], "en pausa")
            hay[0] = True
            lab.revisar_internet(0)
            self.assertEqual((lab.termino(id)["estado"], hechas), ("hecho", ["A"]))
            # Lo que el usuario está esperando no se queda en pausa: falla y se le explica.
            hay[0] = False
            t = lab.trabajos.lanzar("leer B", plan=Plan("leer B", [Paso("Leer B", tipo="accion", herramienta="leer", argumentos={"que": "B"})]))
            self.assertNotEqual(lab.termino(t.id)["estado"], "en pausa")

    def test_cerrar_orion_no_la_pierde(self):
        def esperar(que):
            hechas.append(que)
            servicio.wait(8)
            base.trabajo().comprobar()
            return "listo"
        servicio = threading.Event()
        base.herramienta("Esperando {que}", "prueba", "abrir", que=base.texto("qué"))(esperar)
        self.addCleanup(base.todas.pop, "esperar")
        lab = Laboratorio(guion=[])
        pasos = [Paso("Probar A", tipo="accion", herramienta="probar", argumentos={"que": "A"}),
                 Paso("Esperar B", tipo="accion", herramienta="esperar", argumentos={"que": "B"}),
                 Paso("Probar C", tipo="accion", herramienta="probar", argumentos={"que": "C"})]
        id = lab.trabajos.encolar("tres pasos", plan=Plan("tres pasos", pasos))
        lab.hasta(lambda: "B" in hechas)
        threading.Timer(0.2, servicio.set).start()
        lab.trabajos.cerrar()
        self.assertEqual(lab.trabajos.uno(id)["estado"], "en pausa")
        lab.memoria.cerrar()
        lab = Laboratorio(guion=[], carpeta=lab.carpeta)
        lab.trabajos.despachar()
        self.assertEqual((lab.trabajos.uno(id)["estado"], "C" in hechas), ("en pausa", False))  # hasta que el usuario diga
        lab.trabajos.seguir(id)
        self.assertEqual(lab.termino(id)["estado"], "hecho")
        self.assertEqual(hechas[0], "A")
        self.assertEqual((hechas.count("A"), hechas[-1]), (1, "C"))  # lo que ya estaba hecho no se repite

    def test_resumen_del_dia(self):
        lab = Laboratorio(guion=[])
        self.assertIn("todavía no hicimos nada", lab.resumen.del_dia())
        hoy, m = datetime.now(), lab.memoria
        manana = (hoy + timedelta(days=1)).strftime("%Y-%m-%dT15:30:00")
        for pedido, estado, valor in (("Abrí Spotify", "hecho", None), ("Instalá Blender", "falló", None), ("[privado]", "hecho", None), ("Buscame la foto", "hecho", -1)):
            id = m.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, valor) VALUES (?, 'charla', ?, ?, ?)", pedido, estado, hoy.isoformat(), valor).lastrowid
            if estado == "hecho":
                m.ejecutar("INSERT INTO acciones(trabajo, momento, herramienta, detalle, argumentos, permiso, estado, resultado) VALUES (?, ?, 'abrir_programa', 'Abriendo Spotify', '{}', '', 'hecho', '')", id, hoy.isoformat())
        m.agendar("recordatorio", "Turno con el dentista", manana)
        dice = lab.resumen.del_dia()
        for x in ("Me pediste 3 cosas y salieron 1", "**Estuve** abriendo Spotify", "«Instalá Blender» y «Buscame la foto»", "Turno con el dentista a las 15:30"):
            self.assertIn(x, dice)
        self.assertNotIn("privado", dice)
        for si in ("Haceme un resumen del día", "¿Qué hicimos hoy?", "Orion, dame el resumen de mi día", "¿cómo viene mi día?"):
            self.assertTrue(decision.pide_resumen(si), si)
        for no in ("haceme un resumen del día de la independencia", "resumime el informe", "¿qué hicieron hoy en la bolsa?"):
            self.assertFalse(decision.pide_resumen(no), no)
        self.assertEqual(lab.pedir("¿Qué hicimos hoy?")["respuesta"], lab.resumen.del_dia())

    def test_el_resumen_llega_una_vez_y_no_en_medio_del_juego(self):
        lab = Laboratorio(guion=[])
        noche = datetime.now().replace(hour=21, minute=5)
        self.assertFalse(lab.resumen.revisar(noche))  # de fábrica, solo si lo pide
        lab.ajustes.cambiar("resumen.hora", "21")
        lab.gaming.activo = True
        self.assertFalse(lab.resumen.revisar(noche))
        lab.gaming.activo = False
        self.assertFalse(lab.resumen.revisar(noche.replace(hour=20)))
        self.assertEqual([lab.resumen.revisar(noche), lab.resumen.revisar(noche)], [True, False])

    def test_el_circulo_lleva_opacidad(self):
        """Con opacidad cero no se ve en los monitores a los que Windows les convierte los colores."""
        dibujo = (Path(decision.__file__).parent.parent / "ventana" / "orbe.js").read_text("utf-8")
        salidas = re.findall(r"\bsale = (\w+)\(", dibujo)
        self.assertEqual(salidas, ["luciente"] * 6)
        self.assertEqual(len(re.findall(r"\bout vec4 sale;", dibujo)), 6)  # lo que se arma antes de mostrarse usa otro nombre

    def test_el_circulo_hablando(self):
        for dicho, que in {"Poné el círculo azul": ("circulo.color", "azul"), "quiero que tu círculo sea verde": ("circulo.color", "verde"), "cambiá el color del círculo a violeta": ("circulo.color", "violeta"),
                           "poné la bolita en celeste": ("circulo.color", "celeste"), "poné el círculo como neuronas": ("circulo.estilo", "red"), "cambia el estilo del círculo a brasa": ("circulo.estilo", "brasa")}.items():
            self.assertEqual(decision.modo(dicho), que, dicho)
        lab = Laboratorio(guion=[])
        self.assertIn("cambié de color", lab.pedir("Poné el círculo azul")["respuesta"])
        self.assertIn("cambié de estilo", lab.pedir("Poné el círculo como neuronas")["respuesta"])
        self.assertEqual((lab.ajustes["circulo.color"], lab.ajustes["circulo.estilo"]), ("azul", "red"))
        for no in ("poné la luz azul", "dibujá un círculo azul", "poné música de Rojo", "abrí la red"):
            self.assertIsNone(decision.modo(no), no)

    def test_que_pide_para_cuando_no_juegue(self):
        for dicho, que in {"Cuando termine de jugar, ordená la carpeta Descargas": "ordená la carpeta Descargas", "Haceme un resumen del informe apenas deje de jugar": "Haceme un resumen del informe",
                           "hacelo cuando termine de jugar": "", "Orion, dejalo para cuando termine la partida": "", "recordame que llame a Ana cuando cierre el juego": "recordame que llame a Ana",
                           "¿Me ordenás las fotos después de jugar?": "Me ordenás las fotos"}.items():
            self.assertEqual(decision.al_dejar_de_jugar(dicho), que, dicho)
        for no in ("¿Qué hago cuando termine de jugar?", "ordená las fotos", "Cuando termine de comer juego", "me duele la mano después de jugar", "¿cuándo termina la partida de Boca?"):
            self.assertIsNone(decision.al_dejar_de_jugar(no), no)

    def test_lo_hace_cuando_termina_de_jugar(self):
        lab = Laboratorio(guion=["¿Qué hace una abeja en el gimnasio? Zum-ba."] * 4)
        lab._por_el_juego(True)
        self.assertIn("Anotado", lab.pedir("Contame un chiste cuando termine de jugar")["respuesta"])
        [t] = lab.trabajos.historial(5, "mision")
        self.assertEqual((t["estado"], t["pedido"]), ("en pausa", "Contame un chiste"))
        lab._por_el_juego(False)
        self.assertEqual(lab.lo_de_despues_de_jugar(), 0)  # quizá solo lo minimizó
        self.assertEqual(lab.lo_de_despues_de_jugar(tras=0), 1)
        self.assertEqual(lab.lo_de_despues_de_jugar(tras=0), 0)
        self.espera(lambda: lab.trabajos.uno(t["id"])["estado"] not in ("en pausa", "en cola"), "no empezó al terminar")

    def test_antes_de_jugar_y_diciendolo(self):
        lab = Laboratorio(guion=[])
        lab.pedir("Recordame que llame a Ana cuando deje de jugar")
        [t] = lab.trabajos.historial(5, "mision")
        lab._por_el_juego(False)
        self.assertEqual(lab.lo_de_despues_de_jugar(tras=0), 0)  # todavía no jugó: no toca
        self.assertEqual(lab.trabajos.uno(t["id"])["estado"], "en pausa")
        self.assertIn("me pongo", lab.pedir("ya terminé de jugar")["respuesta"])
        self.espera(lambda: "llame a Ana" in (lab.trabajos.uno(t["id"])["respuesta"] or ""), "no se lo recordó")

    def test_ya_no_juego_vale_hasta_que_cierra_el_juego(self):
        lab = Laboratorio(guion=[])
        with mock.patch.object(lab.gaming, "_juego", return_value="Juego"):
            lab.gaming.revisar()
            lab.gaming.pedir(False, por_ahora=True)
            self.assertFalse(lab.gaming.activo)
        with mock.patch.object(lab.gaming, "_juego", return_value=""):
            for _ in range(5):
                lab.gaming.revisar()
        with mock.patch.object(lab.gaming, "_juego", return_value="Otro"):
            lab.gaming.revisar()
            self.assertTrue(lab.gaming.activo)  # el próximo lo vuelve a notar

    def espera(self, listo, que, segundos=10):
        fin = time.monotonic() + segundos
        while not listo():
            self.assertLess(time.monotonic(), fin, que)
            time.sleep(.05)

    def test_avisar_cuando(self):
        with CarpetaDePrueba() as c:
            lab = Laboratorio(guion=[])
            que = {"condicion": "archivo_existe", "valor": f"Documentos/{c.name}/listo.txt", "mensaje": "Ya está el archivo."}
            self.assertTrue(lab.usar("avisar_cuando", **que).ok)
            lab.hasta(lambda: any(t.estado == "esperando" for t in lab.trabajos.activos()))
            (c / "listo.txt").write_text("x")
            quietos(lab)
            [m] = lab.trabajos.historial(5, "mision")
            self.assertEqual((m["estado"], m["respuesta"]), ("hecho", "Ya está el archivo."))
            self.assertIn("No hace falta esperar", lab.usar("avisar_cuando", lab.nuevo(), **que).texto)

    def test_estudiar_ahora_o_en_la_cola(self):
        lab = Laboratorio(guion=[])
        informe = {"partes": [{"respuesta": "Es así"}, {"respuesta": ""}], "temario": ["Uno", "Dos"], "resumen": "Es fácil.", "ideas": ["Una"]}
        with mock.patch.object(lab.investigador, "estudiar", return_value=informe) as estudio:
            r = lab.usar("estudiar", tema="historia", minutos=5)
            self.assertIn("5 minutos", r.dicho)
            quietos(lab)
            [m] = lab.trabajos.historial(5, "estudio")
            self.assertEqual((m["estado"], m["respuesta"]), ("hecho", "Terminé de estudiar historia. Es fácil."))
            t = lab.nuevo()
            t.origen = "mision"  # adentro de una misión se hace ahí mismo
            self.assertIn("1 de 2 preguntas", lab.usar("estudiar", t, tema="historia").texto)
            self.assertEqual(estudio.call_count, 2)
            self.assertIn("ya estás dentro", lab.usar("crear_mision", t, objetivo="otra").texto)

    def test_deja_el_informe_en_un_archivo(self):
        informe = {"tema": "C++", "usados": 3600, "partes": [
            {"tema": "¿Qué es?", "respuesta": "Un lenguaje", "pasos": [{"que": "Instalar un compilador", "fuentes": [1]}], "usadas": [1],
             "fuentes": [{"n": 1, "titulo": "Guía", "url": "https://guia.com/c"}, {"n": 2, "titulo": "Otra", "url": "https://otra.com"}]},
            {"tema": "¿Y los punteros?", "respuesta": ""}], "temario": ["¿Qué es?", "¿Y los punteros?"], "resumen": "Es un lenguaje rápido.", "ideas": ["Compila"]}
        with CarpetaDePrueba() as carpeta:
            lab = Laboratorio(guion=[])
            with mock.patch.object(lab.investigador, "estudiar", return_value=informe):
                (carpeta / "lo aprendido.txt").write_text("mío", "utf-8")
                for donde, queda in ((f"{carpeta}/lo aprendido.txt", "lo aprendido (2).txt"), (str(carpeta), "Lo que aprendí de C++.txt"), (f"{carpeta}/Node.js", "Node.js.txt")):
                    r = lab.usar("estudiar", lab.nuevo(), tema="C++", minutos=60, informe=donde)
                    self.assertIn("te dejo el informe", r.dicho)
                    quietos(lab)
                    self.assertIn(f"Te dejé el informe «{queda}»", lab.trabajos.historial(1, "estudio")[0]["respuesta"])
                    dicho = (carpeta / queda).read_text("utf-8")
                    for parte in ("LO QUE APRENDÍ: C++", "60 minutos de estudio, 1 de 2 preguntas", "Es un lenguaje rápido.", "- Compila", "1. ¿Qué es?\nUn lenguaje\n   1) Instalar un compilador",
                                  "- Guía: https://guia.com/c", "LO QUE NO PUDE AVERIGUAR\n- ¿Y los punteros?"):
                        self.assertIn(parte, dicho)
                    self.assertNotIn("otra.com", dicho)  # esa no la usó
            self.assertEqual((carpeta / "lo aprendido.txt").read_text("utf-8"), "mío")
            self.assertIn("fuera de las carpetas", lab.usar("estudiar", lab.nuevo(), tema="C++", informe=r"C:\Windows\informe.txt").texto)

    def test_el_modelo_arma_y_lanza_una_rutina(self):
        lab = Laboratorio(guion=[])
        with mock.patch("herramientas.misiones.buscar_app", side_effect=lambda n: (n.capitalize(), "x")):
            r = lab.usar("crear_rutina", nombre="Directo", frases=["prepará el directo"],
                         pasos=["Abrir spotify", "poner el volumen al 30", "Activar el modo gaming", "Ordenar mi escritorio"])
        self.assertTrue(r.ok, r.texto)
        [d] = lab.rutinas.lista()
        self.assertEqual([(p["herramienta"] or p["que"]) for p in d["pasos"]], ["abrir_programa", "poner_volumen", "modo_gaming", "Ordenar mi escritorio"])
        self.assertEqual(d["permisos"], [])  # el modelo no puede darse permisos
        lab.registro.deshacer(lab.registro.lista()[0]["id"])
        self.assertEqual(lab.rutinas.lista(), [])
        rutina(lab, nombre="Otra")
        self.assertTrue(lab.usar("ejecutar_rutina", lab.nuevo(), nombre="otra").ok)
        quietos(lab)
        self.assertEqual(hechas, ["A"])
        t = lab.nuevo()
        t.datos["rutina"] = 1
        self.assertIn("no puede lanzar otra", lab.usar("ejecutar_rutina", t, nombre="otra").texto)

    def test_ver_y_controlar(self):
        lab = Laboratorio(guion=[])
        rutina(lab, nombre="Mañana", cuando={"hora": "9:00", "dias": [0, 1, 2, 3, 4]})
        id = lab.trabajos.encolar("larga", plan=Plan("larga", [Paso("Esperar", tipo="esperar", argumentos={"segundos": 60})]))
        texto = lab.usar("ver_misiones").texto
        self.assertIn(f"X{id}: larga", texto)
        self.assertIn("Mañana, de lunes a viernes a las 09:00", texto)
        self.assertTrue(lab.usar("controlar_mision", codigo=f"X{id}", accion="cancelar").ok)
        self.assertEqual(lab.termino(id)["estado"], "cancelado")
        self.assertIn("ya no se puede", lab.usar("controlar_mision", lab.nuevo(), codigo=f"X{id}", accion="pausar").texto)

    def test_resumen_al_volver(self):
        lab = Laboratorio(guion=[])
        for pedido in ("la semana pasada", "a la noche"):
            lab.trabajos.lanzar(pedido, "programada", plan=Plan("x", [Paso("Quedó hecho.", tipo="decir")]))
            quietos(lab)
        lab.memoria.ejecutar("UPDATE trabajos SET terminado = '2026-01-01T10:00:00' WHERE pedido = 'la semana pasada'")  # no pasó mientras no estaba
        with mock.patch.object(entrada, "segundos_sin_usar", side_effect=[1, 700, 705, 0.2, 0.1]):
            for _ in range(5):
                lab.programador.mirar()
        [r] = [e for e in lab.eventos if e["tipo"] == "resumen"]
        self.assertEqual((r["minutos"], [(t["pedido"], t["respuesta"]) for t in r["trabajos"]]), (12, [("a la noche", "Quedó hecho.")]))


class Ensenar(Base):
    def test_como_se_ofrece(self):
        for texto, espera in {"Te voy a mostrar cómo preparo mi directo": "preparo mi directo", "ORION, te voy a enseñar a ordenar mis fotos":
                              "ordenar mis fotos", "Voy a mostrarte cómo se hace el informe": "el informe", "Mirá cómo lo hago": "", "aprendé esto": "",
                              "activá el modo enseñanza": "", "fijate bien lo que hago": "", "te muestro cómo exporto un video": "exporto un video",
                              "te voy a mostrar cómo se carga el formulario": "carga el formulario", "voy a mostrarte cómo hacer pan": "pan"}.items():
            self.assertEqual(decision.ensenar(texto), espera, texto)
        for texto in ("mirá cómo está la PC", "mirá", "aprendé a programar", "te voy a mostrar una foto", "mostrame cómo se hace", "enseñame a usar OBS",
                      "mirá esto", "voy a jugar un rato"):
            self.assertIsNone(decision.ensenar(texto), texto)
        for texto in ("terminé", "Listo, eso es todo", "ya está", "dejá de mirar", "así se hace"):
            self.assertTrue(decision.termino_de_mostrar(texto), texto)

    def test_no_mira_si_no_corresponde(self):
        lab = Laboratorio(guion=[])
        lab.gaming.activo = True
        with self.assertRaisesRegex(ValueError, "mientras juegas"):
            lab.pedir("mirá cómo lo hago")
        lab.gaming.activo = False
        t = lab.trabajos.lanzar("x", plan=Plan("x", [Paso("x", tipo="accion", herramienta="probar_lento", argumentos={"que": "x"})]))
        with self.assertRaisesRegex(ValueError, "espera a que termine"):
            lab.pedir("mirá cómo lo hago")
        t.cancelar()
        quietos(lab)
        self.assertIn("te miro", lab.pedir("mirá cómo lo hago")["respuesta"])
        self.assertIn("Te estoy mirando", lab.pedir("abrí spotify")["respuesta"])
        lab.parada.detener("la prueba")
        lab.hasta(lambda: not lab.ensenanza.activa, 30)
        lab.parada.reanudar()

    def test_un_cierre_tan_rapido_que_no_se_ve(self):
        """La ventana ya no está cuando ORION mira: vale si el último clic fue recién y en su X. Sin mouse de verdad."""
        v = ventanas.Ventana(77, "Notas", "Bloc de notas", "notepad.exe", 1, "normal", 1, True)

        def pasos(x, y, hace):
            with (mock.patch.object(ensenanza.Ensenanza, "_lugares", side_effect=[{77: (v, (100, 100, 900, 700))}, {}]),
                  mock.patch.object(ensenanza.Ensenanza, "_apretada", return_value=False),
                  mock.patch.object(ensenanza.threading, "Thread"), mock.patch.object(programas, "revisar_ventana", return_value="controles")):
                e = ensenanza.Ensenanza(lambda *a, **k: None)
                e.empezar("cerrar")
                e._izquierdo, e._tocado = 1, (x, y, time.monotonic() - hace)
                e._mirar_ventanas(time.monotonic())
            return [p["herramienta"] for p in e.pasos]
        self.assertEqual(pasos(880, 110, 0.1), ["cerrar_programa"])
        self.assertEqual(pasos(400, 400, 0.1), [])  # se cerró por otra cosa
        self.assertEqual(pasos(880, 110, 5), [])

    def test_la_que_queda_adelante_sola(self):
        """Se cierra una ventana y Windows activa la de atrás, que es de las que no se miran: el usuario no hizo nada ahí."""
        v = ventanas.Ventana(88, "Registro", "Editor del Registro", "regedit.exe", 1, "normal", 1, True)
        campo = SimpleNamespace(nombre="Entrada", id="", tipo="campo", clave=False)
        with (mock.patch.object(ensenanza.Ensenanza, "_lugares", return_value={}), mock.patch.object(ensenanza.Ensenanza, "_apretada", return_value=False),
              mock.patch.object(ensenanza.threading, "Thread"), mock.patch.object(ventanas, "activa", return_value=v),
              mock.patch.object(ventanas, "_clase", return_value="x"), mock.patch.object(controles, "con_foco", return_value=campo)):
            e = ensenanza.Ensenanza(lambda *a, **k: None)
            e.empezar("cerrar")
            e._mirar_campo()
            self.assertEqual(e.pasos, [])
            self.assertFalse(e._se_puede(v))  # si hace un clic ahí, sí se anota que esa parte es suya
        self.assertEqual([p["tipo"] for p in e.pasos], ["confirmar"])


if __name__ == "__main__":
    unittest.main()
