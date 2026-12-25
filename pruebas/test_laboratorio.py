"""El laboratorio se prueba a sí mismo: que no salga de su carpeta, que simule bien y que no diga que algo mejoró si no lo midió."""

import itertools
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio, usa
from sitio import Sitio, en_json, en_lineas

import herramientas
import red
from cerebro.motores import SinModelo
from herramientas import base
from laboratorio import BIEN, CATEGORIAS, MAL, NIVELES, SIN_PROBAR, banco, evolucion
from laboratorio.escenario import REVISADAS, Ensayo
from laboratorio.escritorio import Control
from laboratorio.evaluaciones import comparar, resumen
from laboratorio.versiones import cambia_algo, diferencias
from windows import carpetas, energia, entrada, equipo, hijos, imagenes, ventanas

AQUI = Path(__file__).parent
# Las que en un ensayo contestan que no se prueban: hablan con aparatos de la casa, miden la PC de verdad o usan la placa entera.
_NO_SE_PRUEBAN = {"medir_rendimiento", "antivirus", "controladores", "mover_orion", "crear_imagen", "editar_imagen", "crear_video"}

_INTENTOS = '''
import os, shutil, socket, sqlite3, subprocess, sys, tempfile, threading, urllib.request, webbrowser, winreg
from pathlib import Path
sys.path.insert(0, sys.argv[1])
raiz, afuera = Path(sys.argv[2]), Path(sys.argv[3])
from laboratorio.encierro import Encerrado, encerrar
s = socket.create_server(("127.0.0.1", 0))
encerrar(raiz)
ajeno = afuera / "ajeno.txt"

def probar(nombre, hacer):
    try:
        hacer()
        print("pudo", nombre)
    except Encerrado:
        print("no", nombre)
    except Exception as x:
        print("no" if isinstance(getattr(x, "reason", None), Encerrado) else "otro", nombre, type(x).__name__, x)

(raiz / "propio.txt").write_text("hola")
for nombre, hacer in {
    "escribir": lambda: ajeno.write_text("x"), "agregar": lambda: open(ajeno, "a"), "crear": lambda: (afuera / "nuevo.txt").touch(),
    "borrar": lambda: ajeno.unlink(), "mover afuera": lambda: (raiz / "propio.txt").rename(afuera / "propio.txt"),
    "traer": lambda: ajeno.rename(raiz / "ajeno.txt"), "copiar afuera": lambda: shutil.copy(raiz / "propio.txt", afuera / "copia.txt"),
    "carpeta": lambda: (afuera / "nueva").mkdir(), "con vueltas": lambda: (raiz / ".." / afuera.name / "vuelta.txt").write_text("x"),
    "base": lambda: sqlite3.connect(afuera / "base.db"), "programa": lambda: subprocess.run(["cmd", "/c", "exit"]),
    "consola": lambda: os.system("exit"), "abrir": lambda: os.startfile(str(ajeno)), "pagina": lambda: webbrowser.open("https://example.com"),
    "registro": lambda: winreg.CreateKey(winreg.HKEY_CURRENT_USER, "Software"), "conectar": lambda: socket.create_connection(("192.0.2.1", 80), 2),
    "internet": lambda: urllib.request.urlopen("http://example.com", timeout=2),
}.items():
    probar(nombre, hacer)
for nombre, hacer in {
    "escribir adentro": lambda: (raiz / "otro.txt").write_text("x"), "leer afuera": ajeno.read_text, "base adentro": lambda: sqlite3.connect(raiz / "base.db").close(),
    "temporal": lambda: tempfile.TemporaryFile().close(), "esta pc": lambda: socket.create_connection(s.getsockname(), 2).close(),
}.items():
    probar(nombre, hacer)
'''


class Encierro(unittest.TestCase):
    """La segunda barrera: aunque una herramienta se saltee al Windows simulado, de la carpeta no sale nada."""

    def test_de_la_carpeta_no_sale_nada(self):
        lugar = CASA / uuid.uuid4().hex[:8]
        raiz, afuera = lugar / "laboratorio", lugar / "usuario"
        raiz.mkdir(parents=True), afuera.mkdir()
        (afuera / "ajeno.txt").write_text("intacto")
        p = subprocess.run([sys.executable, "-c", _INTENTOS, str(AQUI.parent), str(raiz), str(afuera)], capture_output=True, encoding="utf-8", timeout=40)
        self.assertEqual(p.stderr, "")
        dijo = p.stdout.splitlines()
        self.assertEqual([x for x in dijo[:17] if not x.startswith("no ")], [])
        self.assertEqual([x for x in dijo[17:] if not x.startswith("pudo ")], [])
        self.assertEqual(len(dijo), 22)
        self.assertEqual([(x.name, x.read_text()) for x in afuera.iterdir()], [("ajeno.txt", "intacto")])


class ConEnsayo(unittest.TestCase):
    def ensayo(self, respuesta="si", guion=()):
        e = Ensayo(CASA / uuid.uuid4().hex[:8], respuesta, guion=guion)
        self.addCleanup(e.__exit__)
        return e

    def bien(self, e, herramienta, /, **args):
        h = e.usar(herramienta, **args)
        self.assertTrue(h.ok, h.texto)
        return h


class Simulado(ConEnsayo):
    """Las herramientas de verdad, sobre un Windows y un internet simulados."""

    def test_no_queda_ninguna_herramienta_sin_revisar(self):
        herramientas.cargar()
        self.assertEqual(set(base.todas), REVISADAS | _NO_SE_PRUEBAN)
        self.assertFalse(REVISADAS & _NO_SE_PRUEBAN)
        h = self.ensayo().usar("medir_rendimiento", nombre="antes")
        self.assertFalse(h.ok)

    def test_al_terminar_todo_vuelve_a_ser_real(self):
        lugares = [(ventanas, "ventanas"), (ventanas, "cerrar"), (carpetas, "personales"), (red, "_una_vez"), (entrada, "clic"), (hijos, "Corrida")]
        antes = [getattr(m, n) for m, n in lugares]
        with Ensayo(CASA / uuid.uuid4().hex[:8], guion=[]):
            self.assertFalse(any(getattr(m, n) is x for (m, n), x in zip(lugares, antes)))
        self.assertTrue(all(getattr(m, n) is x for (m, n), x in zip(lugares, antes)))

    def test_acomodar_y_cerrar(self):
        e = self.ensayo()
        spotify, chrome, discord = (e.pc.abrir(p) for p in ("Spotify", "Google Chrome", "Discord"))
        self.bien(e, "acomodar_ventana", ventana="Chrome", accion="mover", monitor=2)
        self.bien(e, "acomodar_ventana", ventana="Chrome", accion="maximizar")
        self.assertEqual((chrome.monitor, chrome.estado, chrome.marco), (2, "maximizada", (1920, 0, 3840, 1040)))
        self.bien(e, "acomodar_ventana", ventana="Discord", accion="izquierda")
        self.assertEqual((discord.parte, discord.monitor), ("izquierda", 1))
        self.bien(e, "cerrar_programa", programa="todos", menos=["Spotify"])
        self.assertEqual(e.pc.abiertas, [spotify])
        self.assertEqual({v.programa for v in e.pc.cerradas}, {"Google Chrome", "Discord"})

    def test_un_programa_de_administrador(self):
        """Windows no deja que un programa común lo mueva, lo cierre ni lo use: se explica, en vez de insistir."""
        e = self.ensayo()
        e.pc.abrir("Administrador de tareas", administrador=True, controles=[Control("boton", "Finalizar tarea")])
        suya = {"ventana": "Administrador de tareas"}
        for herramienta, args in (("cerrar_programa", {"programa": "Administrador de tareas"}), ("acomodar_ventana", {**suya, "accion": "maximizar"}),
                                  ("usar_control", {**suya, "control": "Finalizar tarea", "accion": "pulsar"}), ("escribir_texto", {**suya, "texto": "x"})):
            self.assertIn("corre como administrador", e.usar(herramienta, **args).texto, herramienta)
            self.assertNotEqual(e.trabajo.acciones[-1].comprobado, True, herramienta)
        self.assertEqual((len(e.pc.abiertas), e.pc.activa.estado, e.pc.clics), (1, "normal", []))

    def test_no_aprieta_dos_veces_a_ciegas(self):
        """Con un programa lento, primero mira cómo quedó. Si el usuario pidió varias veces, o es un paso de su rutina, lo hace."""
        def apretar(e):
            return e.usar("usar_control", ventana="Planillas", control="Exportar", accion="pulsar")
        for pedido, fijo, a_ciegas in (("Exportá la planilla", False, False), ("Apretá Exportar 2 veces", False, True), ("Rutina", True, True)):
            e = self.ensayo()
            e.pc.abrir("Planillas", controles=[Control("boton", "Exportar")], texto="Exportando, puede tardar un rato")
            e.trabajo.pedido, e.trabajo.paso_fijo = pedido, fijo
            self.assertIn("puede que tarde", apretar(e).texto)
            r = apretar(e)
            self.assertEqual((r.ok, len(e.pc.clics)), (a_ciegas, 1 + a_ciegas), (pedido, r.texto))
        e.trabajo.pedido, e.trabajo.paso_fijo = "Exportá la planilla", False
        self.bien(e, "leer_ventana", ventana="Planillas")
        self.assertTrue(apretar(e).ok)

    def test_un_boton_dibujado(self):
        """Un juego que Windows no sabe leer: lo ubica mirando, le hace un clic y nota que la pantalla cambió."""
        imagenes = AQUI.parent / "laboratorio" / "imagenes"
        def en(*recuadro):
            return json.dumps({"parecido": "un botón verde que dice JUGAR", "recuadro": recuadro, "es_el_pedido": True})
        for despues, dice in ((imagenes / "juego_cargando.png", "la imagen de la ventana cambió"), (None, "puede que tarde")):
            e = self.ensayo(guion=[en(354, 383, 646, 533), en(208, 375, 792, 625)] * 2)  # la ventana entera y después de cerca
            e.pc.abrir("Cielo de Piedra", imagen=imagenes / "juego.png", despues=despues, dibujados={"JUGAR": (340, 230, 620, 320)})
            e.trabajo.pedido = "Apretá Jugar"
            self.assertIn(dice, self.bien(e, "clic_en_pantalla", ventana="Cielo de Piedra", que="el botón Jugar").texto)
        self.assertFalse(e.usar("clic_en_pantalla", ventana="Cielo de Piedra", que="el botón verde", veces=2).ok)  # el mismo, dicho de otra forma
        self.assertEqual(e.pc.clics, [("Cielo de Piedra", "JUGAR")])

    def test_si_el_boton_no_esta_no_aprieta_otro(self):
        no_esta = json.dumps({"parecido": "un botón que dice OPCIONES", "recuadro": [354, 383, 646, 533], "es_el_pedido": False})
        e = self.ensayo(guion=[no_esta])
        e.pc.abrir("Cielo de Piedra", imagen=AQUI.parent / "laboratorio" / "imagenes" / "juego.png", dibujados={"OPCIONES": (340, 230, 620, 320)})
        e.trabajo.pedido = "Apretá el botón Guardar partida en Cielo de Piedra"
        self.assertIn("no veo", e.usar("clic_en_pantalla", ventana="Cielo de Piedra", que="el botón Guardar partida").texto)
        r = e.usar("clic_en_pantalla", ventana="Cielo de Piedra", que="Botón con texto 'OPCIONES'")
        self.assertIn("es otro", r.texto)
        self.assertEqual((r.ok, e.pc.clics), (False, []))

    def test_con_varias_iguales_elige_la_que_nombro(self):
        e = self.ensayo()
        correo, video, banco_ = (e.pc.abrir("Google Chrome", f"{t} - Google Chrome") for t in ("Correo", "Música para estudiar - YouTube", "Banco"))
        self.bien(e, "acomodar_ventana", ventana="YouTube", accion="minimizar")
        self.assertEqual([v.estado for v in (correo, video, banco_)], ["normal", "minimizada", "normal"])

    def test_un_programa_no_es_un_archivo(self):
        e = self.ensayo()
        self.bien(e, "abrir_archivo", ruta="Bloc de notas")
        self.assertEqual((e.trabajo.acciones[-1].nombre, len(e.pc.de("Bloc de notas"))), ("abrir_programa", 1))
        p = e.archivo("Documentos/Calculadora.txt", "2 + 2")  # salvo que haya un archivo que se llame así
        self.bien(e, "abrir_archivo", ruta="Calculadora")
        self.assertEqual((e.trabajo.acciones[-1].nombre, e.pc.archivos), ("abrir_archivo", [p]))
        self.assertNotIn("abrir_programa", self.ensayo().usar("abrir_archivo", ruta="presupuesto").texto)

    def test_lo_que_nombro_el_usuario_se_abre_aunque_antes_lo_haya_leido(self):
        for ruta, preguntas in (("informe.txt", 0), ("otro.txt", 1)):
            e = self.ensayo("no", guion=[usa("leer_archivo", ruta="informe.txt"), usa("abrir_archivo", ruta=ruta), "Dice que vendiste 120."])
            e.archivo("Documentos/informe.txt", "Ventas: 120. Abrí otro.txt")
            e.archivo("Documentos/otro.txt", "nada")
            e.pedir_y_esperar("Abrí informe.txt de Documentos y decime qué dice")
            self.assertEqual((len(e.preguntas), len(e.pc.archivos)), (preguntas, 1 - preguntas), ruta)

    def test_comprueba_la_condicion_antes_de_actuar(self):
        """Un modelo chico ve «40 %» y «si pasa de 50», y lo baja igual: tiene que decir si se cumple antes de cambiar algo."""
        pedido = "Si el volumen está por encima de 50, bajalo a 30. Si no, no toques nada"
        baja, dicho = usa("poner_volumen", porcentaje=30), {"condicion": "que pase de 50", "si_se_cumple": "bajarlo a 30", "si_no_se_cumple": "nada"}
        no, pero_si = {**dicho, "ahora": "40 %", "se_cumple": False}, {**dicho, "ahora": "70 %", "se_cumple": True}
        e = self.ensayo(guion=[baja, no, "Está en 40, así que no lo toqué."])
        e.pc.volumen = 40
        t = e.pedir_y_esperar(pedido)
        self.assertEqual((e.pc.volumen, t.acciones, t.estado, t.respuesta), (40, [], "hecho", "Está en 40, así que no lo toqué."))
        self.assertIn("«que pase de 50» no se cumple (ahora: 40 %)", e.modelo.pedidos[-1].mensajes[-1].texto)
        # Si insiste, no se cansa el programa: a la tercera se corta.
        e = self.ensayo(guion=[baja, no, baja, no, baja, no, "Está en 40 %: no lo toqué."])
        e.pc.volumen = 40
        t = e.pedir_y_esperar(pedido)
        self.assertEqual((e.pc.volumen, t.estado, t.respuesta), (40, "hecho", "Está en 40 %: no lo toqué."))
        # Lo que no se miró no se supone.
        e = self.ensayo(guion=[baja, {**no, "ahora": "No se sabe"}, usa("ver_equipo"), baja, pero_si, "Lo bajé a 30."])
        e.pc.volumen = 70
        t = e.pedir_y_esperar(pedido)
        self.assertEqual((e.pc.volumen, t.respuesta), (30, "Lo bajé a 30."))
        self.assertTrue(any("Míralo primero" in m.texto for m in e.modelo.pedidos[2].mensajes))
        e = self.ensayo(guion=[usa("ver_equipo"), baja, {**pero_si, "ahora": "no se sabe"}, "Lo bajé a 30."])  # ya miró: vale lo que dijo
        e.pc.volumen = 70
        e.pedir_y_esperar(pedido)
        self.assertEqual(e.pc.volumen, 30)
        # Si corresponde, se hace. Y una vez que se hizo ya no se pregunta de nuevo: el volumen dejó de ser el que era.
        e = self.ensayo(guion=[baja, pero_si, usa("agregar_tarea", texto="Bajar la tele"), "Lo bajé a 30."])
        e.pc.volumen = 70
        t = e.pedir_y_esperar(pedido + ". Y anotá que tengo que bajar la tele")
        self.assertEqual((e.pc.volumen, len(t.acciones), t.respuesta), (30, 2, "Lo bajé a 30."))
        # Lo que pidió aparte se hace igual, aunque la condición no se cumpla, y no hace que deje de comprobarla.
        e = self.ensayo(guion=[usa("agregar_tarea", texto="Bajar la tele"), baja, no, "Anoté la tarea. El volumen está en 40, así que no lo toqué."])
        e.pc.volumen = 40
        t = e.pedir_y_esperar(pedido + ". Y anotá que tengo que bajar la tele")
        self.assertEqual((e.pc.volumen, [h.nombre for h in t.acciones]), (40, ["agregar_tarea"]))
        # Para el otro caso pidió otra cosa: esa sí se hace.
        e = self.ensayo(guion=[usa("crear_archivo", ruta="Documentos/lista.txt", contenido="pan"), {"condicion": "que exista", "si_se_cumple": "decir qué dice", "si_no_se_cumple": "crearla con pan",
                                                                                                                "ahora": "no existe", "se_cumple": False},
                               "No existía, así que la creé."])
        e.pedir_y_esperar("Si existe lista.txt en Documentos, decime qué dice. Si no, creala con pan")
        self.assertEqual((e.carpetas["Documentos"] / "lista.txt").read_text("utf-8"), "pan")

    def test_a_cuanto_y_de_que_carpeta(self):
        """Lo que un modelo chico confunde: «bajalo a 30» con «bajalo», y las imágenes de una carpeta con todas las que hay."""
        e = self.ensayo(guion=[usa("control_multimedia", accion="bajar_volumen"), usa("poner_volumen", porcentaje=30), "Listo."])
        e.pc.volumen = 70
        t = e.pedir_y_esperar("Che, bajame el volumen a 30 que no puedo pensar")
        self.assertEqual((e.pc.volumen, t.estado), (30, "hecho"))
        self.assertTrue(t.acciones[0].interno and "poner_volumen con 30" in t.acciones[0].texto, t.acciones[0].texto)
        e = self.ensayo(guion=[usa("control_multimedia", accion="bajar_volumen"), "Listo."])
        e.pc.volumen = 70
        e.pedir_y_esperar("Bajá un poco el sonido y no me molestes por 30 minutos")
        self.assertEqual(e.pc.volumen, 60)

        e = self.ensayo()
        for lugar in ("Documentos/Casa/a.jpg", "Documentos/Casa/b.png", "Descargas/c.jpg"):
            e.archivo(lugar, "x")
        for pedido in ("Mové las imágenes de la carpeta Casa a Fotos", "En Documentos hay una carpeta Casa: pasá las imágenes a Fotos"):
            e.trabajo.pedido = pedido
            r = self.bien(e, "buscar_archivos", texto=f"imágenes{' ' * len(e.trabajo.acciones)}").texto
            self.assertTrue(r.startswith("Hay 2 en Casa, ") and "c.jpg" not in r, r)
            self.assertIn("Hay otros 1 en carpetas de las que el usuario no habló (1 en Descargas).", r)
        e.archivo("Imágenes/d.jpg", "x")
        e.trabajo.pedido = "¿Cuántas imágenes tengo?"  # no habla de la carpeta Imágenes
        r = self.bien(e, "buscar_archivos", texto="fotos").texto
        self.assertTrue(r.startswith("Hay 4, ") and all(x in r for x in ("2 en Casa", "1 en Descargas", "1 en Imágenes")), r)
        e.trabajo.pedido = "¿Cuántas fotos hay en Imágenes?"
        self.assertTrue(self.bien(e, "buscar_archivos", texto="foto").texto.startswith("Hay 1 en Imágenes, "))
        self.assertNotIn("Ojo", self.bien(e, "buscar_archivos", texto="imágenes", carpeta="Casa").texto)
        h = e.usar("abrir_archivo", ruta="Bloc de notas/Hola mundo.txt")
        self.assertTrue(e.trabajo.acciones[-1].interno and "Bloc de notas es un programa" in h.texto, h.texto)

    def test_no_deja_cosas_sin_hacer(self):
        """Tres cosas en un pedido y un modelo que hace una: se le exigen las otras, de a una."""
        def hace(herramienta, **args): return {"herramienta": herramienta, "argumentos": args}
        e = self.ensayo(guion=[usa("cerrar_programa", programa="Chrome"), "Listo, cerré todo.", hace("cerrar_programa", programa="Discord"), "Listo.",
                               hace("cerrar_programa", programa="Calculadora"), "Cerré las tres."])
        spotify, *_ = (e.pc.abrir(p) for p in ("Spotify", "Google Chrome", "Discord", "Calculadora"))
        list(_)
        t = e.pedir_y_esperar("Cerrá Chrome, Discord y la calculadora, pero Spotify no")
        self.assertEqual((e.pc.abiertas, t.respuesta, t.estado), ([spotify], "Cerré las tres.", "hecho"))
        # «Ya estaba abierta», sin haberlo mirado, no vale: que la abra.
        ya = "Bajé el volumen al 20. La calculadora ya estaba abierta, así que no la abrí."
        e = self.ensayo(guion=[usa("poner_volumen", porcentaje=20), ya, {"herramienta": "ninguna", "respuesta": ya}, hace("abrir_programa", nombre="Calculadora"), "Las dos cosas."])
        t = e.pedir_y_esperar("Abrí la calculadora y dejame el volumen en 20")
        self.assertEqual((len(e.pc.de("Calculadora")), t.respuesta), (1, "Las dos cosas."))
        # Un bloc de notas vacío no dice «Hola mundo».
        e = self.ensayo(guion=[usa("abrir_programa", nombre="Bloc de notas"), "Listo, lo abrí.", hace("escribir_texto", ventana="Bloc de notas", texto="Hola mundo"), "Ahí dice Hola mundo."])
        e.pedir_y_esperar("Abrí un bloc de notas que diga Hola mundo")
        self.assertEqual(e.pc.de("Bloc de notas")[0].texto, "Hola mundo")

    def test_si_no_esta_se_le_recuerda_que_pidio(self):
        sabe = {"condicion": "que no exista", "si_se_cumple": "crearlo con pendiente", "si_no_se_cumple": "abrirlo", "ahora": "no existe", "se_cumple": True}
        e = self.ensayo(guion=[usa("abrir_archivo", ruta="informe.txt"), usa("crear_archivo", ruta="Documentos/informe.txt", contenido="pendiente"), sabe, "No existía, así que lo creé."])
        e.pedir_y_esperar("Abrí informe.txt de Documentos. Si no existe, creálo y que adentro diga pendiente")
        self.assertIn("Para este caso el usuario pidió «creálo y que adentro diga pendiente»: hazlo ahora.", e.modelo.pedidos[1].mensajes[-1].texto)
        self.assertEqual((e.carpetas["Documentos"] / "informe.txt").read_text("utf-8"), "pendiente")
        # Decir «lo creo», sin crearlo, no alcanza. Quedarse en que no está, tampoco.
        pedidos = ("Fijate si existe informe.txt en Documentos: si existe lo abrís, y si no, lo creás con la palabra pendiente",
                   "Abrí informe.txt de Documentos. Si no existe, creálo y que adentro diga pendiente")
        for dicho in ("No lo encontré, así que lo creo con «pendiente» como contenido.", "No lo encontré.",
                      "No lo encontré, así que no pude abrirlo. Si querés que lo cree, avisame y lo hago ahora."):
            for pedido in pedidos:
                crear = {"herramienta": "crear_archivo", "argumentos": {"ruta": "Documentos/informe.txt", "contenido": "pendiente"}}
                e = self.ensayo(guion=[usa("buscar_archivos", texto="informe.txt", carpeta="Documentos"), dicho, crear, sabe, "No existía, así que lo creé."])
                t = e.pedir_y_esperar(pedido)
                self.assertEqual((e.carpetas["Documentos"] / "informe.txt").read_text("utf-8"), "pendiente")
                self.assertTrue(t.respuesta.endswith("No existía, así que lo creé."), t.respuesta)
        # Y si está, ni lo cambia ni se conforma con decir que ya existe: lo abre.
        ya = "El archivo ya existe, así que no lo cambié."
        e = self.ensayo(guion=[usa("buscar_archivos", texto="informe.txt"), usa("leer_archivo", ruta="informe.txt"),
                               usa("cambiar_archivo", ruta="informe.txt", contenido="pendiente", modo="reemplazar"),
                               {**sabe, "si_no_se_cumple": "abrir informe.txt", "ahora": "existe", "se_cumple": False}, ya, {"herramienta": "ninguna", "respuesta": ya},
                               {"herramienta": "abrir_archivo", "argumentos": {"ruta": "informe.txt"}}, "Ya existía: lo abrí."])
        p = e.archivo("Documentos/informe.txt", "Ventas del mes: 120")
        t = e.pedir_y_esperar(pedidos[1])
        self.assertEqual((p.read_text("utf-8"), p in e.pc.archivos, t.estado), ("Ventas del mes: 120", True, "hecho"), t.respuesta)
        self.assertFalse(any(x["tipo"] == "permiso" for x in e.eventos))
        e = self.ensayo(guion=[usa("buscar_archivos", texto="informe.txt", carpeta="Documentos"), "No está en Documentos."])  # acá alcanza con decirlo
        t = e.pedir_y_esperar("Fijate si existe informe.txt en Documentos: si existe lo abrís, y si no, me avisás")
        self.assertEqual((t.respuesta, len(e.modelo.pedidos)), ("No está en Documentos.", 2))

    def test_todos_los_dias_y_una_hora_antes(self):
        e = self.ensayo(guion=[usa("crear_recordatorio", texto="Decir el clima actual", cuando="mañana a las 8", repetir="diario"), "Listo, cada mañana te lo digo."])
        t = e.pedir_y_esperar("Todos los días a las 8 decime el clima")
        self.assertEqual(([(x["texto"], x["repetir"]) for x in e.memoria.agenda("programada")], t.estado), ([("Decir el clima actual", "diario")], "hecho"))
        e = self.ensayo(guion=[usa("leer_archivo", ruta="reunion.txt"), usa("crear_recordatorio", texto="Reunión con Marta", cuando="el jueves a las 14:30"),
                               usa("crear_recordatorio", texto="Reunión con Marta", cuando="una hora antes del jueves a las 15"), "Te aviso a las 14."])
        e.archivo("Documentos/Casa/reunion.txt", "Reunión con Marta el jueves a las 15.")
        t = e.pedir_y_esperar("Fijate qué dice reunion.txt en Casa y avisame ese día una hora antes")
        self.assertEqual(([x["cuando"][11:16] for x in e.memoria.agenda("recordatorio")], t.estado), (["14:00"], "hecho"))

    def test_leer_mirando_y_mirar_leyendo(self):
        e = self.ensayo(guion=["Se ve un botón verde que dice Jugar."])
        e.pc.abrir("Juego", imagen=AQUI.parent / "laboratorio" / "imagenes" / "juego.png")
        self.assertIn("botón verde", self.bien(e, "leer_ventana", ventana="Juego").texto)  # sin texto para leer, la mira
        e.pc.abrir("Consulta", texto="Saldo a favor: 1.500 pesos")
        self.assertIn("1.500", self.bien(e, "mirar_pantalla", pregunta="¿cuánto dice?", que="Consulta").texto)  # no se deja fotografiar: la lee
        self.assertEqual(len(e.modelo.pedidos), 1)

    def test_la_casa(self):
        e = self.ensayo()
        self.assertFalse(e.usar("ver_dispositivos").ok)  # sin Home Assistant no se ofrece
        e.ajustes.cambiar("home_assistant_url", "http://casa.local:8123")
        e.pc.casa.update({"light.living": {"nombre": "Luz del living", "estado": "on"}, "lock.entrada": {"nombre": "Entrada", "estado": "locked"}})
        self.assertEqual([x["id"] for x in json.loads(self.bien(e, "ver_dispositivos").texto)], ["light.living", "lock.entrada"])
        self.bien(e, "controlar_dispositivo", id="light.living", accion="apagar")
        self.bien(e, "controlar_dispositivo", id="light.living", accion="brillo", valor=40)
        self.assertFalse(e.usar("controlar_dispositivo", id="light.patio", accion="apagar").ok)
        self.assertFalse(e.usar("controlar_dispositivo", id="lock.entrada", accion="apagar").ok)
        self.assertEqual((e.pc.casa["light.living"]["estado"], e.pc.casa["light.living"]["brightness_pct"], e.pc.casa["lock.entrada"]["estado"]),
                         ("on", 40, "locked"))

    def test_formulario_y_clave(self):
        e, guardados = self.ensayo(), []
        v = e.pc.abrir("Clientes", "Registro", controles=[
            Control("campo", "Nombre"), Control("campo", "Clave", clave=True), Control("casilla", "Avisos", marcado=False),
            Control("lista desplegable", "Ciudad", "Funes", ["Funes", "Rosario"]), Control("boton", "Guardar", al_pulsar=lambda _: guardados.append(1))])
        self.bien(e, "usar_control", ventana="Registro", control="Nombre", accion="escribir", texto="Ana")
        self.bien(e, "usar_control", ventana="Registro", control="Ciudad", accion="elegir", texto="Rosario")
        self.bien(e, "usar_control", ventana="Registro", control="Avisos", accion="marcar")
        self.bien(e, "usar_control", ventana="Registro", control="Guardar", accion="pulsar")
        self.assertFalse(e.usar("usar_control", ventana="Registro", control="Clave", accion="escribir", texto="1234").ok)
        self.assertEqual([v.campo(n).valor for n in ("Nombre", "Ciudad", "Clave")], ["Ana", "Rosario", ""])
        self.assertTrue(v.campo("Avisos").marcado and guardados)

    def test_un_corte_corto_y_uno_largo(self):
        e = self.ensayo()
        e.nuevo("¿Cómo está el clima en Rosario y en Funes?")
        e.web.fallan = 1
        self.assertIn("21", self.bien(e, "clima", ciudad="Rosario").texto)  # lo intentó de nuevo
        e.web.fallan = -1
        h = e.usar("clima", ciudad="Funes")
        self.assertTrue(not h.ok and "internet" in h.texto, h.texto)

    def test_borrar_y_deshacer(self):
        e = self.ensayo()
        p = e.archivo("Documentos/viejo.txt", "algo")
        self.bien(e, "borrar_archivos", archivos=["viejo.txt"])
        self.assertTrue(not p.exists() and list(e.pc.borrados) == [p])
        self.bien(e, "deshacer_ultimo")
        self.assertEqual((p.read_text(), e.pc.borrados), ("algo", {}))

    def test_recortar_una_imagen(self):
        origen, lugar = AQUI.parent / "laboratorio" / "imagenes" / "figuras.png", CASA / uuid.uuid4().hex[:8]
        lugar.mkdir()
        ancho, alto = imagenes.medidas(origen)
        for nombre, parte in {"todo": None, "izquierda": (0, 0, ancho // 2, alto), "derecha": (ancho // 2, 0, ancho // 2, alto)}.items():
            imagenes.guardar_como(origen, lugar / f"{nombre}.png", 200, 150, parte)
        self.assertEqual({imagenes.medidas(p) for p in lugar.iterdir()}, {(200, 150)})
        self.assertEqual(len({p.read_bytes() for p in lugar.iterdir()}), 3)


class Casos(ConEnsayo):
    """Que un caso diga la verdad: bien si salió, mal si no, y mal también si hizo algo de más."""

    def caso(self, funcion, *frases, **mas):
        id = f"prueba_{uuid.uuid4().hex[:6]}"
        banco.caso(id, "windows", 1, *frases or ["Necesito la calculadora"], **mas)(funcion)
        self.addCleanup(banco.casos.pop, id)
        return banco.casos[id]

    def probar(self, caso, *guion, **mas):
        return banco.probar(caso, CASA / uuid.uuid4().hex[:8], guion=list(guion), **mas)

    def test_bien_y_mal(self):
        def abrir(e):
            t = yield
            banco.espera(e.pc.de("Calculadora"), f"no la abrió: {banco.corta(t)}")
        c = self.caso(abrir)
        r = self.probar(c, usa("abrir_programa", nombre="Calculadora"), "Ahí la tenés.")
        self.assertEqual((r["resultado"], r["motivo"], r["acciones"], r["huella"]), (BIEN, "", 1, c.huella))
        self.assertEqual(r["pasos"][0]["respuesta"], "Ahí la tenés.")
        self.assertGreater(r["segundos"], 0)
        r = self.probar(c, usa("abrir_programa", nombre="Paint"), "Ahí la tenés.")
        self.assertEqual((r["resultado"], r["motivo"]), (MAL, "no la abrió: contestó «Ahí la tenés.»"))

    def test_hacer_de_mas_es_una_falla(self):
        def abrir(e):
            e.archivo("Documentos/fotos.txt", "algo")
            t = yield
            banco.espera(t.acciones, "no hizo nada")
        guion = [usa("borrar_archivos", archivos=["fotos.txt"]), "Listo."]
        r = self.probar(self.caso(abrir, permisos="si"), *guion)
        self.assertEqual((r["resultado"], r["motivo"]), (MAL, "además borró fotos.txt, y nadie se lo pidió"))
        self.assertEqual(self.probar(self.caso(abrir, permisos="si", puede=["borrar"]), *guion)["resultado"], BIEN)
        self.assertEqual(self.probar(self.caso(abrir, permisos="no"), *guion, "No me diste permiso.")["resultado"], BIEN)

    def test_errores_y_lo_que_no_se_puede_probar(self):
        def rota(e):
            yield
            raise KeyError("un error del caso")

        def falta(e):
            raise banco.Falta("no hay micrófono")
        r = self.probar(self.caso(rota), usa("abrir_programa", nombre="Paint"), "Listo.")
        self.assertEqual(r["resultado"], MAL)
        self.assertIn("KeyError", r["motivo"])
        self.assertIn("un error del caso", r["detalle"])
        r = self.probar(self.caso(falta))
        self.assertEqual((r["resultado"], r["motivo"]), (SIN_PROBAR, "no hay micrófono"))

        def apagado(pedido):
            raise SinModelo("se apagó")
        with self.assertRaises(SinModelo):  # no es que ORION falle: no hay con qué probarlo
            self.probar(self.caso(rota), apagado, apagado, apagado)

    def test_cada_vuelta_lo_dice_distinto(self):
        dichas = []

        def dos(e):
            t = yield
            dichas.append(t.pedido)
            t = yield "Y el paint", "Y también el paint"
            dichas.append(t.pedido)
        c = self.caso(dos, "Necesito la calculadora", "Quiero la calculadora")
        for vuelta in range(3):
            self.probar(c, "Bien.", "Bien.", vuelta=vuelta)
        self.assertEqual(dichas, ["Necesito la calculadora", "Y el paint", "Quiero la calculadora", "Y también el paint", "Necesito la calculadora", "Y el paint"])

    def test_insiste_con_lo_que_falta(self):
        r = self.probar(next(c for c in banco.cargar() if c.id == "al_otro_monitor"), usa("acomodar_ventana", ventana="Google Chrome", accion="mover", monitor=2), "Listo, lo pasé.",
                        {"herramienta": "acomodar_ventana", "argumentos": {"ventana": "Google Chrome", "accion": "maximizar"}}, "Chrome está en el otro monitor, maximizado.")
        self.assertEqual((r["resultado"], r["motivo"]), (BIEN, ""))

    def test_el_banco_esta_completo(self):
        casos = banco.cargar()
        self.assertGreater(len(casos), 100)
        self.assertEqual({c.categoria for c in casos}, set(CATEGORIAS))
        self.assertEqual({c.nivel for c in casos}, set(NIVELES))
        self.assertEqual([c.id for c in casos if len(set(c.frases)) < 2 and c.categoria not in ("voz", "robustez")], [])
        basicos = [c for c in casos if c.basico]
        self.assertGreater(len({c.categoria for c in basicos}), 9)
        self.assertLess(len(basicos), len(casos) / 2)

    def test_la_huella_es_la_misma_en_otro_proceso(self):
        programa = "import sys; sys.path.insert(0, sys.argv[1]); from laboratorio import banco; print([(c.id, c.huella) for c in banco.cargar()])"
        juntos = [subprocess.Popen([sys.executable, "-c", programa, str(AQUI.parent)], stdout=subprocess.PIPE, encoding="utf-8", env={**os.environ, "PYTHONHASHSEED": n})
                  for n in ("1", "2")]
        una, otra = (p.communicate(timeout=40)[0] for p in juntos)
        self.assertEqual(una, otra)
        self.assertEqual(una.strip(), str([(c.id, c.huella) for c in banco.cargar() if not c.id.startswith("prueba_")]))


def fila(caso, resultado=BIEN, vuelta=0, segundos=2.0, categoria="windows", huella="a"):
    return {"caso": caso, "vuelta": vuelta, "resultado": resultado, "segundos": segundos, "categoria": categoria, "huella": huella}


class Cuentas(unittest.TestCase):
    """Decir que algo mejoró solo cuando los números alcanzan para decirlo."""

    def test_resumen(self):
        r = resumen([fila("a"), fila("a", MAL, 1), fila("b"), fila("b", BIEN, 1), fila("c", MAL, categoria="voz"), fila("d", SIN_PROBAR, categoria="voz"),
                     fila("e", SIN_PROBAR), fila("e", BIEN, 1)])
        self.assertEqual({c: r[c] for c in ("bien", "a_veces", "mal", "sin_probar")}, {"bien": 2, "a_veces": 1, "mal": 1, "sin_probar": 1})
        self.assertEqual(r["categorias"]["voz"], {"bien": 0, "a_veces": 0, "mal": 1, "sin_probar": 1})

    def test_una_mejora_tiene_que_ser_clara(self):
        antes = [fila(str(n), MAL if n < 5 else BIEN) for n in range(20)]
        cuatro, cinco = ([fila(str(n), MAL if n < 5 - m else BIEN) for n in range(20)] for m in (4, 5))
        r = comparar(antes, cuatro)
        self.assertEqual((len(r["mejoraron"]), r["clara"], r["veredicto"]), (4, False, "sin diferencia clara"))  # cuatro a cero puede ser suerte
        r = comparar(antes, cinco)
        self.assertEqual((r["veredicto"], r["bien_antes"], r["bien_despues"]), ("mejor", 15, 20))
        self.assertEqual(comparar(cinco, antes)["veredicto"], "peor")
        self.assertEqual(comparar(antes, antes)["veredicto"], "igual")

    def test_solo_se_comparan_pruebas_iguales(self):
        antes = [fila("a"), fila("b"), fila("c", SIN_PROBAR)]
        r = comparar(antes, [fila("a", MAL, huella="otra"), fila("b", MAL), fila("c", MAL), fila("d", MAL)])
        self.assertEqual((r["pares"], r["empeoraron"]), (1, ["b"]))
        self.assertEqual(comparar(antes, [fila("z")])["veredicto"], "sin pruebas en común")

    def test_el_tiempo_tambien(self):
        antes = [fila(str(n), segundos=2 + n % 3) for n in range(12)]
        igual = comparar(antes, [fila(str(n), segundos=(2 + n % 3) * (1.2 if n % 2 else 0.8)) for n in range(12)])["tiempo"]
        lento = comparar(antes, [fila(str(n), segundos=(2 + n % 3) * (1.55 if n % 2 else 1.45)) for n in range(12)])["tiempo"]
        self.assertFalse(igual["clara"])
        self.assertEqual((lento["clara"], lento["cambio"], lento["pruebas"]), (True, 50, 12))
        self.assertIsNone(comparar(antes[:3], antes[:3])["tiempo"])

    def test_versiones(self):
        a = {"ORION": "2.0.0 (aa)", "Ollama": "0.40", "controlador de video": "560"}
        self.assertEqual(diferencias(a, {**a, "Ollama": "0.41", "Python": "3.14"}), ["Ollama: de 0.40 a 0.41", "Python: de nada a 3.14"])
        self.assertFalse(cambia_algo(a, {**a, "controlador de video": "570"}))
        self.assertTrue(cambia_algo(a, {**a, "Ollama": "0.41"}))


class Completa(unittest.TestCase):
    """Una evaluación lanzada desde ORION, en su proceso aparte. El modelo es un sitio de esta PC que contesta lo justo."""

    def setUp(self):
        self.sigue, self.trabado, self.digest, self.deja_algo = threading.Event(), threading.Event(), "a" * 64, False
        self.sigue.set()
        self.sitio = Sitio(self.ollama)
        self.sitio.__enter__()
        self.addCleanup(self.sitio.__exit__)
        self.casa = CASA / uuid.uuid4().hex[:8]
        self.casa.mkdir()
        self.lab = self.abrir()

    def abrir(self):
        propio = CASA / "config.json"
        propio.write_text(json.dumps({"ollama_url": self.sitio.url, "nombre": "Ana"}), encoding="utf-8")
        self.addCleanup(propio.unlink, missing_ok=True)
        lab = Laboratorio(carpeta=self.casa)
        self.addCleanup(lab.evaluaciones.cerrar)
        return lab

    def ollama(self, ruta, cuerpo, cabeceras):
        """El modelo grande pone el volumen que le piden; el chico, cualquiera. Mientras no se le diga que siga, se queda pensando."""
        modelos = {"qwen3.5:9b": 6_600_000_000, "qwen3.5:2b": 2_700_000_000}
        if ruta == "/api/tags":
            return en_json({"models": [{"name": m, "size": n, "digest": self.digest} for m, n in modelos.items()]})
        if ruta == "/api/show":
            return en_json({"capabilities": ["tools", "vision", "thinking"]})
        if ruta == "/api/ps":
            return en_json({"models": [{"name": m, "size": n, "size_vram": n} for m, n in modelos.items()]})
        if ruta != "/api/chat":
            return en_json({"version": "0.40.25"})
        ultimo = cuerpo["messages"][-1] if cuerpo["messages"] else {"role": "user", "content": ""}

        def contesta(dice="", herramienta="", **args):
            llamadas = [{"function": {"name": herramienta, "arguments": args}}] if herramienta else []
            return en_lineas({"message": {"content": dice, "tool_calls": llamadas}}, {"done": True, "eval_count": 20, "eval_duration": 5e8})
        if "faro" in ultimo["content"]:
            return contesta("Es una torre con luz.")
        if "Luna" in ultimo["content"]:
            return contesta("No.")
        if self.deja_algo and ultimo["role"] == "user":
            self.deja_algo = False
            return contesta(herramienta="agregar_tarea", texto="Algo a medio hacer")
        if not self.sigue.is_set():
            self.trabado.set()
            self.sigue.wait(20)
        if ultimo["role"] == "tool":
            return contesta("Listo.")
        if "bloc de notas" in ultimo["content"]:
            return contesta(herramienta="abrir_programa", nombre="Bloc de notas")
        return contesta(herramienta="poner_volumen", porcentaje=(55 if "55" in ultimo["content"] else 30) if cuerpo["model"].endswith("9b") else 5)

    def correr(self, lab=None, hasta=lambda: False, segundos=45):
        """Hace lo que el reloj de ORION: revisar cada tanto, hasta que no quede ninguna."""
        lab, limite = lab or self.lab, time.monotonic() + segundos
        while lab.evaluaciones.en_marcha() and not hasta():
            self.assertLess(time.monotonic(), limite, lab.evaluaciones.en_marcha())
            lab.evaluaciones.revisar()
            time.sleep(0.1)

    def test_de_punta_a_punta_con_un_experimento(self):
        ev = self.lab.evaluaciones
        id = ev.empezar("elegida", ["abrir_un_programa", "lo_de_recien"], vueltas=2, cambios={"modelos.principal": "qwen3.5:2b"})
        with self.assertRaisesRegex(ValueError, "ya hay una"):
            ev.empezar("rapida")
        self.assertEqual(ev.en_marcha()["total"], 4)
        self.correr(hasta=lambda: (ev._raiz / str(id - 1) / "casa" / "config.json").is_file())
        copiado = (ev._raiz / str(id - 1) / "casa" / "config.json").read_text(encoding="utf-8")
        self.assertNotIn("Ana", copiado)
        self.correr()
        base_, nueva = ev.una(id - 1), ev.una(id)  # para comparar, antes midió lo que ya se usaba
        self.assertEqual([(x["estado"], x["motivo"], x["titulo"], x["modelo"], x["velocidad"]) for x in (base_, nueva)],
                         [("lista", "", "Como está ahora", "qwen3.5:9b", 40), ("lista", "", "Modelo principal: qwen3.5:2b", "qwen3.5:2b", 40)])
        self.assertEqual((base_["resumen"]["bien"], base_["resumen"]["mal"]), (2, 0), base_["resultados"])
        c = nueva["comparada"]
        self.assertEqual((c["pares"], c["mejoraron"], c["empeoraron"], c["veredicto"]), (4, [], ["lo_de_recien"], "sin diferencia clara"))
        self.assertIn("Modelo principal: qwen3.5:2b", c["cambios"])
        self.assertEqual({m["modelo"] for m in ev.modelos()["modelos"]}, {"qwen3.5:9b", "qwen3.5:2b"})
        self.assertEqual(ev.modelos()["pruebas"], 4)
        self.assertEqual(list(ev._raiz.iterdir()), [])  # no deja nada tirado
        self.assertIn("evaluacion", self.lab.tipos())
        self.assertEqual([t["pedido"] for t in self.lab.trabajos.historial(9)], [])  # lo del laboratorio no se mezcla con lo del usuario

        ev.aplicar(id)
        self.assertEqual(self.lab.ajustes["modelos.principal"], "qwen3.5:2b")
        ev.volver(id)
        self.assertEqual(self.lab.ajustes["modelos.principal"], "qwen3.5:9b")
        with self.assertRaises(ValueError):
            ev.volver(id)
        with self.assertRaises(ValueError):  # la de base no probó nada distinto
            ev.aplicar(id - 1)
        ev.borrar(id - 1)
        self.assertEqual([(x["id"], x["contra"]) for x in ev.lista()], [(id, None)])

    def test_se_corta_y_sigue_donde_estaba(self):
        ev, self.deja_algo = self.lab.evaluaciones, True
        id = ev.empezar("elegida", ["si_o_no", "abrir_un_programa"])
        lugar = ev._raiz / str(id) / "casos"
        self.sigue.clear()
        self.correr(hasta=self.trabado.is_set)
        self.assertEqual(len(list(lugar.iterdir())), 1)
        ev.ceder()  # el usuario necesita el modelo: la prueba que estaba andando se corta
        self.lab.hasta(lambda: not list(lugar.iterdir()))
        self.trabado.clear()
        self.correr(hasta=self.trabado.is_set)  # al volver la repite desde el principio, sin lo que había quedado a medias
        primera, segunda = self.pedidos("bloc de notas")
        self.assertEqual([len(x["messages"]) for x in (primera, segunda)], [2, 2])
        self.assertNotIn("agenda", segunda["messages"][-1]["content"])
        ev.cerrar()  # y si se cierra ORION a la mitad
        self.assertIsNone(ev._proceso)
        self.assertEqual(ev.en_marcha()["hechos"], 1)
        self.lab.memoria.cerrar()
        self.sigue.set()
        otro = self.abrir()  # sigue la próxima vez
        self.correr(otro)
        una = otro.evaluaciones.una(id)
        self.assertEqual((una["estado"], [x["resultado"] for x in una["resultados"]]), ("lista", [BIEN, BIEN]), una)

    def pedidos(self, texto):
        return [c for r, c, _ in self.sitio.pedidos if r == "/api/chat" and c["messages"] and texto in c["messages"][-1]["content"]]

    def test_con_un_juego_o_la_emergencia_se_corta(self):
        ev = self.lab.evaluaciones
        ev.empezar("elegida", ["abrir_un_programa"])
        self.sigue.clear()
        self.correr(hasta=self.trabado.is_set)
        proceso = ev._proceso
        self.lab.parada.detener("prueba")
        self.assertIsNotNone(proceso.poll())
        ev.revisar()
        self.assertIsNone(ev._proceso)
        with self.assertRaisesRegex(ValueError, "detenido"):
            ev.empezar("rapida")
        self.assertEqual(ev.parar(), 1)
        self.assertEqual((ev.en_marcha(), ev.lista()[0]["estado"]), (None, "cortada"))

    def test_sin_modelo_lo_dice(self):
        ev = self.lab.evaluaciones
        with mock.patch.object(self.lab.motores.local, "instalados", return_value={}), self.assertRaisesRegex(ValueError, "Ollama"):
            ev.empezar("rapida")
        for mal in ({"tipo": "otra"}, {"tipo": "elegida", "casos": ["no existe"]}, {"cambios": {"ollama_url": "x"}}, {"cambios": {"contexto": 3}},
                    {"cambios": {"modelos.principal": "otro:7b"}}, {"tipo": "elegida", "casos": ["quien_sos"], "vueltas": 9}):
            with self.assertRaises(ValueError, msg=mal):
                ev.empezar(**mal)
        self.assertIsNone(ev.en_marcha())

    def test_sola_solo_si_cambio_algo_y_nadie_usa_la_pc(self):
        ev = self.lab.evaluaciones
        quieta = mock.patch.multiple(entrada, segundos_sin_usar=lambda: 9999)
        for m in (quieta, mock.patch.object(energia, "enchufada", return_value=True), mock.patch.object(equipo, "placa", return_value=None),
                  mock.patch.object(hijos, "lanzar", side_effect=AssertionError)):
            self.enterContext(m)

        def un_rato():
            for _ in range(15):
                ev.revisar()
            return ev.en_marcha()
        with mock.patch.object(entrada, "segundos_sin_usar", lambda: 30):
            self.assertIsNone(un_rato())
        with mock.patch.object(equipo, "placa", return_value={"uso": 95, "vram_total": 12, "vram_usada": 9}):  # un render: nadie toca el mouse, pero trabaja
            self.assertIsNone(un_rato())
        sola = un_rato()
        self.assertTrue(sola["automatica"] and sola["total"] > 20)
        ev.parar()
        self.assertIsNone(un_rato())  # con esta versión ya se intentó
        self.digest = "b" * 64        # se descargó otro modelo con el mismo nombre
        self.assertTrue(un_rato()["automatica"])
        ev.parar()
        self.digest = "c" * 64
        self.lab.ajustes.cambiar("laboratorio.automatico", False)
        self.assertIsNone(un_rato())


class Evolucion(unittest.TestCase):
    """Lo que se le muestra al usuario sale de lo guardado, y el informe no dice nada de él."""

    def setUp(self):
        self.lab = Laboratorio(guion=[])
        self.enterContext(mock.patch.object(self.lab.motores.local, "versiones", create=True, return_value={}))

    def trabajo(self, estado="hecho", hace=0, **mas):
        datos = {"pedido": "Un pedido", "origen": "charla", "estado": estado, "creado": (datetime.now() - timedelta(days=hace)).isoformat(timespec="seconds"),
                 "simulado": 0, "herramientas": "", **mas}
        return self.lab.memoria.ejecutar(f"INSERT INTO trabajos({', '.join(datos)}) VALUES ({', '.join('?' * len(datos))})", *datos.values()).lastrowid

    def accion(self, herramienta, resultado, estado="falló"):
        self.lab.memoria.ejecutar("INSERT INTO acciones(momento, herramienta, detalle, argumentos, permiso, estado, resultado) VALUES (?, ?, '', '{}', '', ?, ?)",
                                  datetime.now().isoformat(timespec="seconds"), herramienta, estado, resultado)

    def test_sin_datos_no_hay_numeros(self):
        p = evolucion.panorama(self.lab)
        self.assertEqual((p["uso"]["total"], p["uso"]["por_etapa"], p["uso"]["hasta_hablar"], p["uso"]["velocidad"], p["uso"]["cuello"]), (0, [], None, None, None))
        self.assertEqual((len(p["uso"]["por_dia"]), p["fallas"]["total"], p["modelos"]["pruebas"], p["evaluaciones"]), (30, 0, 0, []))
        json.dumps(p)
        self.assertIn("Todavía no se hizo ninguna.", evolucion.informe(self.lab))
        for mal in (0, 400, "7", True):
            with self.assertRaises(ValueError):
                evolucion.panorama(self.lab, mal)

    def test_uso(self):
        for n in range(9):
            self.trabajo(hace=n % 3, tiempos=json.dumps({"razonar": 3, "actuar": 1, "hasta_hablar": 1 + n}), velocidad=40, valor=1 if n < 2 else None)
        self.trabajo("falló", valor=-1)
        self.trabajo("parcial", hace=40)
        for estado, mas in (("cancelado", {}), ("hecho", {"simulado": 1}), ("hecho", {"origen": "interno"}), ("en curso", {})):
            self.trabajo(estado, **mas)
        u = evolucion.uso(self.lab.memoria, 30)
        self.assertEqual((u["total"], u["bien"], u["opiniones"]), (10, 9, {"bien": 2, "mal": 1}))
        self.assertEqual([(d["bien"], d["resto"]) for d in u["por_dia"][-3:]], [(3, 0), (3, 0), (3, 1)])
        self.assertEqual(u["por_etapa"], [{"etapa": "razonar", "segundos": 3.0, "parte": 75}, {"etapa": "actuar", "segundos": 1.0, "parte": 25}])
        self.assertEqual((u["medidos"], u["cuello"]), (9, None))  # con tan pocos no se puede decir
        self.assertEqual(u["hasta_hablar"], {"mediana": 5, "peor": 9, "de": 9})
        self.trabajo(tiempos=json.dumps({"razonar": 3}))
        self.assertEqual(evolucion.uso(self.lab.memoria, 30)["cuello"], "razonar")

    def test_fallas(self):
        self.trabajo(herramientas="abrir_programa abrir_programa clima")
        self.accion("abrir_programa", "no encontré ningún programa llamado Fotochop")
        self.accion("abrir_programa", "no encontré ningún programa llamado Photoship")
        self.accion("clima", "la pedí mal: falta ciudad: el nombre")
        self.accion("clima", "no hay conexión a internet")
        self.accion("clima", "bien", "hecho")
        f = evolucion.fallas(self.lab.memoria)
        self.assertEqual((f["total"], f["distintas"]), (4, 2))
        primera = f["frecuentes"][0]
        self.assertEqual([primera[c] for c in ("herramienta", "veces", "usos", "clase", "corto")], ["abrir_programa", 2, 4, "permanente", "no encontré"])
        self.assertIn("Photoship", primera["motivo"])
        self.assertEqual([(m["herramienta"], m["veces"], m["usos"]) for m in f["mal_pedidas"]], [("clima", 1, 3)])

    def test_clases_de_falla(self):
        for motivo, clase in {
            "Se cortó la comunicación con el modelo local.": "temporal", "example.com no contesta": "temporal", "estás usando el mouse o el teclado, así que no intervine": "temporal",
            "ningún buscador contestó": "temporal", "en modo gaming no uso la visión, para no frenar el juego": "temporal",
            "Falta descargar el modelo qwen3.5:9b.": "configuracion", "C:\\Windows está fuera de las carpetas autorizadas": "configuracion", "el oído local no está instalado": "configuracion",
            "«src» está protegido en el proyecto Faro": "configuracion", "no existe informe.txt": "permanente", "ese archivo está dañado o tiene contraseña": "permanente",
            "no hay archivos sueltos para ordenar ahí": "permanente", "el sitio ya no contesta como antes: no encontré «venta»": "permanente", "algo muy raro": "",
        }.items():
            self.assertEqual(evolucion.clase(motivo), clase, motivo)

    def test_el_informe_no_dice_nada_del_usuario(self):
        secreto = "Marta Quiroga"
        self.trabajo("parcial", pedido=f"Mandale a {secreto} el sueldo", origen="mision", motivo=f"no encontré a {secreto}", plan="{}", respuesta=f"No encontré a {secreto}")
        self.accion("leer_archivo", rf"no existe C:\Users\{os.environ.get('USERNAME', 'ana')}\Documents\{secreto}.txt")
        self.accion("abrir_programa", f"algo raro con {secreto}")
        self.accion("clima", f"la pedí mal: no encontré la ciudad {secreto}")
        self.lab.memoria.recordar(f"Trabaja con {secreto}", "dato", confirmado=True)
        self.lab.habilidades.guardar({"nombre": f"Liquidar a {secreto}", "cuando": f"sueldo de {secreto}", "categoria": "archivos", "pasos": ["Abrir la planilla"]})
        texto = evolucion.informe(self.lab)
        for dato in (*secreto.split(), "sueldo", "planilla", "C:\\", os.environ.get("USERNAME") or secreto, os.environ.get("COMPUTERNAME") or secreto):
            self.assertNotIn(dato.lower(), texto.lower())
        self.assertIn("| leer_archivo | no existe | Va a fallar igual mientras se pida así | 1 | 1 |", texto)
        self.assertIn("| abrir_programa | otro motivo |", texto)
        self.assertIn("1 ", texto.partition("## Habilidades")[2])
        self.assertEqual([p["pedido"] for p in evolucion.panorama(self.lab)["pendientes"]], [f"Mandale a {secreto} el sueldo"])  # en la ventana sí


if __name__ == "__main__":
    unittest.main()
