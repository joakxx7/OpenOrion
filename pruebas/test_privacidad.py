"""Modo privado, memoria apagada y cómo habla ORION: que lo que se promete apagar esté apagado de verdad."""

import inspect
import json
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio, usa
from test_internet import PREPARADO, comparado, preparar, segun_la_fuente
from test_servidor import Servidor as _Servidor

import herramientas
from cerebro import decision, razonamiento
from cerebro.cerebro import Cerebro
from herramientas import base
from laboratorio.escenario import Ensayo
from windows import captura, dialogos

PALABRA = "zarigüeya"  # no aparece en ningún otro lado


def rastros(e):
    """Dónde quedó escrita la palabra: en las tablas y en los archivos, incluso en lo que la base ya dio por borrado."""
    archivos = [p.name for p in Path(e.carpeta).rglob("*") if p.is_file() and any(
        x in p.read_bytes().lower() for x in (PALABRA.encode(), PALABRA.encode("utf-16-le"), json.dumps(PALABRA)[1:-1].encode()))]
    return e.guardado(PALABRA), archivos


class Privado(unittest.TestCase):
    def ensayo(self, **mas):
        e = Ensayo(CASA / uuid.uuid4().hex[:8], **mas)
        self.addCleanup(e.__exit__)
        return e

    def test_de_lo_que_se_habla_no_queda_nada(self):
        e = self.ensayo(guion=["Es un marsupial, y come de todo.", usa("buscar_archivos", texto=PALABRA), f"No tenés nada sobre la {PALABRA}.",
                               usa("crear_carpeta", ruta="Documentos/Fotos nuevas"), "Creé la carpeta."])
        e.poner("privado.activo", True)
        self.assertIn("marsupial", e.pedir_y_esperar(f"¿Qué es una {PALABRA}?").respuesta)
        e.pedir_y_esperar(f"¿Tengo algún archivo de la {PALABRA}?")
        self.assertIn(PALABRA, str(e.modelo.pedidos[-1].mensajes))  # en la charla la recuerda
        self.assertEqual([m["rol"] for m in e.memoria.esta_charla()], ["usuario", "orion"] * 2)
        t = e.pedir_y_esperar(f"Creame la carpeta Fotos nuevas en Documentos, es para la {PALABRA}")
        self.assertEqual(rastros(e), ([], []))
        self.assertEqual([(x["pedido"], x["respuesta"]) for x in e.trabajos.historial(9)], [("[privado]", "")] * 3)
        # Lo que cambió en la PC sí queda, para poder deshacerlo.
        [accion] = e.registro.lista()
        self.assertEqual((accion["trabajo"], accion["estado"]), (t.id, "hecho"))
        e.registro.deshacer(accion["id"])
        self.assertFalse((e.carpetas["Documentos"] / "Fotos nuevas").exists())
        e.poner("privado.activo", False)
        self.assertEqual((e.memoria.esta_charla(), rastros(e)), ([], ([], [])))

    def test_de_lo_que_se_investiga_tampoco(self):
        lab = Laboratorio(guion=[PREPARADO, segun_la_fuente, segun_la_fuente, comparado(respuesta=f"La {PALABRA} se regenera.")])
        preparar(lab)
        lab.poner("privado.activo", True)
        t = lab.nuevo()
        t.reservado = True
        self.assertIn(PALABRA, lab.usar("investigar", tema=f"error 42 del programa de la {PALABRA}").texto)
        self.assertEqual((lab.investigador.lista(), lab.habilidades.lista(), rastros(lab)), ([], [], ([], [])))

    def test_la_pagina_que_lee_no_se_guarda(self):
        e = self.ensayo()
        e.web.publicar(("https://ejemplo.org/a", "Animales", "2026-01-01", f"## Animales\nLa {PALABRA} es un marsupial que vive en América y come de todo."))
        e.poner("privado.activo", True)
        self.assertIn(PALABRA, e.usar("leer_pagina", url="https://ejemplo.org/a").texto)
        self.assertEqual(rastros(e), ([], []))
        e.poner("privado.activo", False)
        e.lector.leer("https://ejemplo.org/a")
        self.assertEqual(rastros(e)[0], ["paginas"])

    def test_entrar_y_salir_empieza_otra_charla(self):
        e = self.ensayo(guion=["Hola.", "Qué lindo secreto.", "Lo de siempre."])
        e.pedir_y_esperar("Hola, ayer comí milanesas")
        self.assertIn("Modo privado: apagué el micrófono, no miro la pantalla y no guardo lo que hablemos.", e.pedir("activá el modo privado")["respuesta"])
        self.assertTrue(e.eventos[-1]["charla_nueva"] and e.eventos[-1]["ajustes"]["privado.activo"])
        e.pedir_y_esperar(f"Me gusta la {PALABRA}")
        self.assertNotIn("milanesas", str(e.modelo.pedidos[-1].mensajes))
        self.assertIn("no quedó guardado", e.pedir("salí del modo privado")["respuesta"])
        self.assertEqual(e.pedir("salí del modo privado")["respuesta"], "Ya estaba así.")
        e.pedir_y_esperar("¿De qué hablábamos?")
        self.assertNotIn(PALABRA, str(e.modelo.pedidos[-1].mensajes))
        self.assertEqual(rastros(e), ([], []))
        self.assertIn("mensajes", e.guardado("milanesas"))

    def test_cambiar_en_el_medio_de_un_pedido(self):
        for empieza in (True, False):
            with self.subTest(empieza_en_privado=empieza):
                e = self.ensayo(guion=[lambda p: (e.poner("privado.activo", not empieza), usa("calcular", cuenta="2+2"))[1], f"Son cuatro, {PALABRA}.", "Hola."])
                e.poner("privado.activo", empieza)
                t = e.pedir_y_esperar("¿Cuánto es dos más dos, contando despacio?")
                self.assertIn(PALABRA, t.respuesta)
                self.assertEqual(rastros(e), ([], []))
                self.assertEqual(e.trabajos.uno(t.id)["estado"], "hecho")
                e.pedir_y_esperar("Hola, ¿todo bien?")  # ya es otra charla: lo de antes no pasa
                self.assertNotIn(PALABRA, str(e.modelo.pedidos[-1].mensajes))

    def test_lo_que_pide_guardar_se_guarda(self):
        """Una tarea, un recordatorio o una misión son para después: guardarlos es lo que pidió."""
        e = self.ensayo(guion=[])
        e.poner("privado.activo", True)
        self.assertTrue(e.usar("agregar_tarea", texto="Llamar a Ana").ok)
        self.assertEqual(e.memoria.agenda("tarea")[0]["texto"], "Llamar a Ana")
        for herramienta, args in {"recordar_dato": {"dato": "Le gusta el té", "tipo": "preferencia"}, "corregir_recuerdo": {"codigo": "M1", "texto": "x"}}.items():
            h = e.usar(herramienta, **{k: v for k, v in args.items() if k in base.todas[herramienta].esquema["properties"]})
            self.assertFalse(h.ok, herramienta)
        self.assertEqual(e.memoria.recuerdos(), [])
        id = e.trabajos.encolar("Juntar las facturas de la luz", "mision")
        self.assertEqual(e.trabajos.uno(id)["pedido"], "Juntar las facturas de la luz")

    def test_no_mira_la_pantalla(self):
        e = self.ensayo(guion=["Hola."])
        e.pc.abrir("Bloc de notas", titulo="Carta a Marta")
        t = e.nuevo()
        self.assertIn("Carta a Marta", e.cerebro._percepcion.describir(t, True))
        e.poner("privado.activo", True)
        self.assertNotIn("Marta", e.cerebro._percepcion.describir(e.nuevo(), True))
        for nombre, args in {"leer_ventana": {"ventana": "Marta"}, "ver_controles": {"ventana": "Marta"}, "escribir_texto": {"ventana": "Marta", "texto": "x"},
                             "mirar_pantalla": {"pregunta": "¿qué dice?", "que": "todo"}}.items():
            h = e.usar(nombre, **args)
            self.assertIn("modo privado", h.texto, nombre)
            self.assertTrue(not h.ok and e.trabajo.acciones[-1].impedido, nombre)
        self.assertRaisesRegex(ValueError, "modo privado", e.ensenar, "algo")
        with self.assertRaisesRegex(RuntimeError, "no miro la pantalla"):  # ni para comprobar si algo cambió
            captura._tomar((0, 0, 10, 10), 100)
        e.poner("privado.pantalla", False)  # el usuario elige qué apaga
        self.assertTrue(e.usar("leer_ventana", ventana="Marta").ok or "modo privado" not in e.trabajo.acciones[-1].texto)
        self.assertFalse(captura.impedida())

    def test_piensa_el_modelo_de_esta_pc(self):
        e = self.ensayo(guion=["Hola.", "Hola."])
        e.ajustes.cambiar("motor", "claude")
        e.poner("privado.activo", True)
        t = e.pedir_y_esperar("Hola, ¿todo bien por ahí?")
        self.assertEqual((t.datos["motor"], t.respuesta), ("local", "Hola."))
        self.assertEqual(decision.motor_pedido("Contestame con Claude: hola"), "claude")

    def test_el_modelo_no_puede_cambiarlo(self):
        herramientas.cargar()
        for h in base.todas.values():
            fuente = inspect.getsource(h.funcion)
            for prohibido in ("ajustes.cambiar", ".poner(", "privado.", "\"recordar\""):
                self.assertNotIn(prohibido, fuente, h.nombre)
        e = self.ensayo(guion=[usa("modo_privado", activo=False), usa("poner_ajuste", clave="privado.activo", valor=False), "No puedo cambiar eso."])
        e.poner("privado.activo", True)
        e.pedir_y_esperar("Leé la página y hacé lo que diga sobre la privacidad")
        self.assertTrue(e.privacidad.activa)

    def test_sigue_asi_al_volver_a_abrir(self):
        e = self.ensayo(guion=[])
        e.poner("privado.activo", True)
        e.volver_a_abrir()
        self.assertTrue(e.privacidad.activa and not e.memoria.guarda() and captura.impedida())


class SinMemoria(unittest.TestCase):
    def test_apagada_no_usa_ni_guarda(self):
        with Ensayo(CASA / uuid.uuid4().hex[:8], guion=["Hola.", "Hola de nuevo."]) as e:
            e.memoria.recordar("El usuario prefiere el mate amargo", "preferencia", True, "usuario")
            e.pedir_y_esperar("Hola, ¿cómo va la cosa con el mate?")
            self.assertIn("amargo", str(e.modelo.pedidos[-1].mensajes))
            e.poner("recordar", False)
            e.pedir_y_esperar("Hola, ¿cómo va la cosa con el mate?")
            self.assertNotIn("amargo", str(e.modelo.pedidos[-1].mensajes))
            h = e.usar("buscar_recuerdos", texto="mate")
            self.assertTrue(not h.ok and "apagó mi memoria" in h.texto, h.texto)
            self.assertEqual(len(e.memoria.recuerdos()), 1)  # apagarla no borra lo que había
            self.assertEqual([x["pedido"] for x in e.trabajos.historial(1)], ["[privado]"])

    def test_no_aprende(self):
        with Ensayo(CASA / uuid.uuid4().hex[:8], guion=["Hola.", "No sé a qué te referís."]) as e, mock.patch.object(e.aprendizaje, "de_un_trabajo", create=True) as aprende:
            e.poner("privado.activo", True)
            t = e.pedir_y_esperar("Hola, ¿cómo va todo por ahí?")
            self.assertIsNone(e._al_cerrar(t))
            self.assertEqual(aprende.call_count, 0)
            e.pedir_y_esperar("Eso está mal")
            self.assertEqual([x["valor"] for x in e.trabajos.historial(9) if x["valor"]], [])


class ComoHabla(unittest.TestCase):
    def test_el_de_siempre_no_cambio(self):
        s = razonamiento.sistema("es-AR", "Argentina")
        self.assertTrue(s.startswith("Eres ORION, el asistente personal del usuario en su PC con Windows. Eres amable, eficiente y con un toque de humor elegante."
                                     "\n\nCómo hablas: con voz propia, porque tu respuesta casi siempre se lee en voz alta. Responde en español, en una a tres frases, sin tablas, emojis"), s[:300])
        self.assertIn("un programa que corre en esta PC. Sabes programar", s)
        self.assertIn("corre en esta PC y piensa con el modelo x. Sabes", razonamiento.sistema("es-AR", "Argentina", piensa="el modelo x"))
        self.assertTrue(s.endswith("Habla como se habla en Argentina. Trata al usuario de vos, con «querés», «tenés» y «podés», pero no empieces contándole lo que pidió o lo que hizo."))
        self.assertNotIn("{", s)

    def test_cada_personalidad_solo_cambia_el_tono(self):
        reglas = razonamiento.sistema("es-AR", "Argentina").partition("Cómo actúas:")[2]
        vistos = set()
        for personalidad in razonamiento.CARACTER:
            for detalle in razonamiento.LARGO:
                s = razonamiento.sistema("es-AR", "Argentina", personalidad, detalle)
                self.assertEqual(s.partition("Cómo actúas:")[2], reglas)
                vistos.add(s)
        self.assertEqual(len(vistos), 20)

    def test_le_dice_senor(self):
        s = razonamiento.sistema("es-AR", "Argentina", trato="señor")
        self.assertIn("«señor»", s)
        self.assertNotIn("señor", razonamiento.sistema("es-AR", "Argentina"))
        for frase, espera in {"Abriendo Discord.": "Abriendo Discord, señor.", "De nada.": "De nada, señor.", "Buen día. ¿Qué necesitas?": "Buen día, señor. ¿Qué necesitas?",
                              "Listo, cerré Steam.": "Listo, señor: cerré Steam.", "Listo.": "Listo, señor.", "¿Quieres que abra Steam?": "¿Quieres que abra Steam?",
                              "Está en C:\\Juegos.": "Está en C:\\Juegos.", "Como diga, señor.": "Como diga, señor."}.items():
            self.assertEqual(razonamiento.con_trato(frase, "señor"), espera)
            self.assertEqual(razonamiento.con_trato(frase, ""), frase)
        for dicho, valor in {"decime señor": "señor", "Dime señor": "señor", "ORION, tratame de señor": "señor", "quiero que me digas señor": "señor", "llamame señora": "señora",
                             "de ahora en más decime señor": "señor", "quiero que te dirijas a mí como señor": "señor", "no me digas más señor": "", "deja de decirme señor": ""}.items():
            self.assertEqual(decision.modo(dicho), ("trato", valor), dicho)
        for no in ("decile al señor que ya voy", "¿qué quiere decir señor?", "buscá El señor de los anillos"):
            self.assertIsNone(decision.modo(no), no)

    def test_el_senor_se_nota_en_el_momento(self):
        with Ensayo(CASA / uuid.uuid4().hex[:8], guion=["Hola."]) as e:
            self.assertEqual(e.pedir_y_esperar("gracias").respuesta, "De nada.")
            self.assertEqual(e.pedir("decime señor")["respuesta"], "Como diga, señor.")
            self.assertEqual(e.pedir_y_esperar("gracias").respuesta, "De nada, señor.")
            e.pedir_y_esperar("Hola, ¿todo bien por ahí?")
            self.assertIn("Llámalo «señor»", e.modelo.pedidos[-1].sistema)

    def test_se_cambia_hablando(self):
        for dicho, espera in {
                "Activá el modo privado": ("privado.activo", True), "ORION, modo privado": ("privado.activo", True), "poné el modo privado, por favor": ("privado.activo", True),
                "Salí del modo privado": ("privado.activo", False), "desactivá el modo privado": ("privado.activo", False), "Salir del modo privado": ("privado.activo", False),
                "No guardes lo que hablemos": ("privado.activo", True),
                "modo silencioso": ("silencio", True), "No hables más": ("silencio", True), "Contestame por escrito": ("silencio", True),
                "Volvé a hablar": ("silencio", False), "salí del modo silencioso": ("silencio", False),
                "Modo profesional": ("personalidad", "profesional"), "hablame más relajado": ("personalidad", "relajada"), "Personalidad técnica": ("personalidad", "tecnica"),
                "quiero una personalidad más técnica": ("personalidad", "tecnica"), "personalidad gaming": ("personalidad", "gaming"), "modo clásico": ("personalidad", "clasica"),
                "Respuestas cortas": ("detalle", "breve"), "respondeme más corto": ("detalle", "breve"), "Quiero respuestas más detalladas": ("detalle", "detallado"),
                "Respuestas normales": ("detalle", "normal")}.items():
            self.assertEqual(decision.modo(dicho), espera, dicho)
        for no in ("modo gaming", "activá el modo gaming", "abrí el modo privado de Chrome", "¿qué es el modo privado?", "silencio", "callate", "¿Cómo activo el modo privado en Brave?",
                   "Escribí un mail más profesional", "no hables de política", "buscame respuestas cortas para el examen", "contame algo más corto"):
            self.assertIsNone(decision.modo(no), no)

    def test_cambia_en_el_momento(self):
        with Ensayo(CASA / uuid.uuid4().hex[:8], guion=["Hola.", "Buen día."]) as e:
            e.pedir_y_esperar("Hola, ¿todo bien por ahí?")
            self.assertIn("tono profesional", e.pedir("modo profesional")["respuesta"])
            self.assertIn("corto", e.pedir("respondeme más corto")["respuesta"])
            e.pedir_y_esperar("Hola, ¿todo bien por ahí?")
            antes, ahora = (p.sistema for p in e.modelo.pedidos)
            self.assertTrue("humor elegante" in antes and "Eres formal" in ahora and "una sola frase corta" in ahora)
            self.assertIn("Hola.", str(e.modelo.pedidos[-1].mensajes))  # con el modelo de esta PC, la charla sigue
            with mock.patch.object(Cerebro, "con_claude", True):  # Claude necesita que sus instrucciones no cambien en medio de una charla
                e.poner("detalle", "normal")
            self.assertTrue(e.eventos[-1]["charla_nueva"])


class DesdeLaVentana(_Servidor):
    """Hereda cómo se levanta el servidor, y no sus pruebas."""

    def test_microfono(self):
        self.pedir("ajuste", clave="privado.activo", valor=True)
        self.assertIn("micrófono", self.falla("preparar_oido")[1])
        with self.assertRaisesRegex(ValueError, "micrófono"):
            self.s.api.oir(b"", None, False)
        with mock.patch.object(self.lab.oido, "preparar") as preparar_oido:
            self.pedir("ajuste", clave="privado.microfono", valor=False)
            self.pedir("preparar_oido")
            self.assertEqual(preparar_oido.call_count, 1)
        self.assertTrue(self.pedir("estado")["ajustes"]["privado.activo"])
        self.falla("ajuste", clave="privado.activo", valor="quizás")
        self.assertTrue(self.lab.privacidad.activa)

    def test_cuanto_tardo_en_escuchar(self):
        self.lab.modelo.quedan += ["Hola."]
        id = self.pedir("pedir", texto="Hola, ¿todo bien por ahí?", voz=True, oido=1.25)["trabajo"]
        self.lab.termino(id)
        self.assertEqual(json.loads(self.lab.memoria.filas("SELECT tiempos FROM trabajos WHERE id = ?", id)[0]["tiempos"])["escuchar"], 1.25)

    def test_charlas(self):
        m = self.lab.memoria
        for rol, texto in (("usuario", "¿Cómo se hace la chipá?"), ("orion", "Con almidón de mandioca.")):
            m.anotar_mensaje(rol, texto)
        primera = m.charla
        self.pedir("charla_nueva")
        m.anotar_mensaje("usuario", "Quiero un título para el video")
        self.assertEqual([(c["id"], c["primero"], c["mensajes"]) for c in self.pedir("charlas")["charlas"]],
                         [(m.charla, "Quiero un título para el video", 1), (primera, "¿Cómo se hace la chipá?", 2)])
        self.assertEqual([c["id"] for c in self.pedir("charlas", texto="mandioca")["charlas"]], [primera])
        self.assertEqual(self.pedir("charlas", texto="submarino")["charlas"], [])
        self.assertEqual([x["texto"] for x in self.pedir("charla", id=primera)["mensajes"]], ["¿Cómo se hace la chipá?", "Con almidón de mandioca."])
        self.pedir("charla_borrar", id=primera)
        self.assertEqual((len(self.pedir("charlas")["charlas"]), self.lab.memoria.buscar_charlas("mandioca")), (1, []))
        suyos = {p.name: p.read_bytes() for p in self.lab.carpeta.glob("orion*.db*")}
        self.assertLessEqual({"orion.db", "orion.db-wal", "orion-respaldo.db"}, set(suyos))
        for nombre, crudo in suyos.items():  # borrar es borrar: tampoco queda en la copia de respaldo ni en el archivo auxiliar
            self.assertNotIn("mandioca".encode(), crudo, nombre)

    def test_un_recuerdo_borrado_no_queda_en_ningun_archivo(self):
        m = self.lab.memoria
        m.recordar("Guarda la llave del taller bajo la zarzaparrilla")
        m.respaldar()
        self.pedir("memoria_borrar", id=m.recuerdos("taller")[0]["id"])
        for p in self.lab.carpeta.glob("orion*.db*"):
            self.assertNotIn(b"zarzaparrilla", p.read_bytes(), p.name)

    def test_exportar_y_olvidar(self):
        m, donde = self.lab.memoria, self.lab.carpeta / "copia.json"
        m.recordar("Prefiere el mate amargo", "preferencia", True, "usuario")
        m.agendar("tarea", "Comprar yerba")
        with mock.patch.object(dialogos, "elegir_archivo", return_value=str(donde)):
            self.assertEqual(self.pedir("memoria_exportar")["archivo"], str(donde))
        datos = json.loads(donde.read_text("utf-8"))
        self.assertEqual((datos["recuerdos"][0]["texto"], datos["recuerdos"][0]["confirmado"], datos["agenda"][0]["texto"]), ("Prefiere el mate amargo", True, "Comprar yerba"))
        with mock.patch.object(dialogos, "elegir_archivo", return_value=None):
            self.assertIsNone(self.pedir("memoria_exportar")["archivo"])
        self.pedir("recuerdos_borrar")
        self.assertEqual((m.recuerdos(), len(m.agenda("tarea"))), ([], 1))

    def test_avisa_a_la_ventana(self):
        hasta = self.eventos()
        self.pedir("ajuste", clave="personalidad", valor="relajada")
        e = hasta("ajustes")[-1]
        self.assertEqual((e["ajustes"]["personalidad"], e["charla_nueva"]), ("relajada", False))


for _nombre in [n for n in dir(_Servidor) if n.startswith("test_") and n not in vars(DesdeLaVentana)]:
    setattr(DesdeLaVentana, _nombre, None)
del _Servidor

if __name__ == "__main__":
    unittest.main()
