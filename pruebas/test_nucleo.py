"""Memoria, fechas, permisos, registro, ejecutor y parada. No tocan la pantalla ni internet."""

import json
import re
import threading
import time
import unittest
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from comun import CASA, Laboratorio

import cuentas
import fechas
from ajustes import Ajustes
from cerebro.ejecutor import _CLASES, Manos, _clase
from cerebro.trabajos import Cancelado, Fila, Trabajo, Trabajos
from herramientas import base, cargar
from herramientas.base import Resultado, entero, texto
from memoria import Memoria, abrir, dato_sensible, tapar
from seguridad import consola
from seguridad.permisos import CATEGORIAS, Bloqueo


class Circulo(unittest.TestCase):
    def test_cada_estado_existe_y_se_usa(self):
        """Lo que el programa avisa y lo que la ventana sabe dibujar tienen que ser lo mismo."""
        cargar()
        dibujo, dibujos, estilo = ((Path(__file__).parents[1] / "ventana" / x).read_text("utf-8") for x in ("orbe.js", "dibujos.js", "estilo.css"))
        modos = dict(re.findall(r'(?m)^  (\w+):\s+\{forma: "(\w+)"', dibujo))
        modos |= {m: "dibujo" for m in re.findall(r"(?m)^  (\w+): dibujo\(", dibujos)}
        self.assertGreaterEqual(len(modos), 70)
        formas = re.findall(r'"(\w+)"', dibujo[dibujo.index("const FORMAS"):dibujo.index("];")])
        self.assertLessEqual(set(modos.values()), set(formas))
        self.assertEqual({int(n) for n in re.findall(r"\bp\[(\d+)\]", dibujo)}, set(range(len(formas))))
        de_que = {n: _clase(h) for n, h in base.todas.items() if h.funcion.__module__.startswith("herramientas.")}
        self.assertLessEqual({*de_que.values()} - {""}, set(modos))
        self.assertEqual(set(_CLASES) - {*de_que.values()}, set())  # ninguno de adorno
        for modo in set(modos) - {"reposo"}:
            self.assertIn(f"[data-modo={modo}] {{ --tinte", estilo)
        for nombre, modo in {"crear_carpeta": "crea", "crear_recordatorio": "anota", "borrar_archivos": "borra", "abrir_programa": "abre", "clic_en_pantalla": "maneja",
                             "leer_archivo": "lee", "investigar": "investiga", "buscar_recuerdos": "recuerda", "reproducir": "suena", "calcular": "calcula", "antivirus": "protege"}.items():
            self.assertEqual(de_que[nombre], modo, nombre)


class Consola(unittest.TestCase):
    def test_el_error_se_lee(self):
        """PowerShell manda los errores envueltos en XML: al modelo y al usuario les llega lo que dicen."""
        crudo = ('Antes\n#< CLIXML\n<Objs Version="1.1.0.1" xmlns="http://schemas.microsoft.com/powershell/2004/04"><Obj S="progress" RefId="0"><MS><S N="Activity">Barra</S></MS></Obj>'
                 '<S S="Error">Compress-Archive : El archivo ya existe &amp; no se pisa._x000D__x000A_</S><S S="Error">En l\u00ednea: 1_x000D__x000A_</S></Objs>')
        self.assertEqual(consola.legible(crudo), "Antes\nCompress-Archive : El archivo ya existe & no se pisa.\nEn línea: 1")
        self.assertEqual(consola.legible(crudo[:-30]), "Antes\nCompress-Archive : El archivo ya existe & no se pisa.")
        self.assertEqual(consola.legible("Todo bien"), "Todo bien")

    def test_no_insiste_por_lo_mismo_con_otros_datos(self):
        lab = Laboratorio(guion=[])
        t = lab.nuevo("borrá mis recuerdos viejos")
        dichos = [lab.usar("quitar_guardado", t, codigo=f"M{n}").texto for n in range(900, 906)]
        self.assertTrue(all("no existe" in x and "ya lo intentaste" not in x for x in dichos[:3]), dichos)
        self.assertTrue(all("ya lo intentaste" in x for x in dichos[3:]), dichos)


class Fechas(unittest.TestCase):
    AHORA = datetime(2026, 12, 22, 10, 15)  # martes

    def test_como_habla_la_gente(self):
        for dicho, espera in {
            "en 20 minutos": "2026-12-22 10:35", "dentro de una hora y media": "2026-12-22 11:45",
            "en 2 horas": "2026-12-22 12:15", "en media hora": "2026-12-22 10:45",
            "mañana a las 9": "2026-12-23 09:00", "a las 8": "2026-12-23 08:00",
            "hoy a las 18:30": "2026-12-22 18:30", "a las 5 de la tarde": "2026-12-22 17:00",
            "el viernes a las 20:30": "2026-12-25 20:30", "el martes": "2026-12-29 09:00",
            "pasado mañana a la noche": "2026-12-24 20:00", "mañana a las 7 de la mañana": "2026-12-23 07:00",
            "esta noche": "2026-12-22 20:00", "el 5 de enero a las 10": "2027-01-05 10:00",
            "2026-12-31T23:59": "2026-12-31 23:59", "2026-12-24": "2026-12-24 09:00",
            "a las 9 y media de la noche": "2026-12-22 21:30", "en 3 días": "2026-12-25 10:15",
            "mañana al mediodía": "2026-12-23 12:00", "en 45 segundos": "2026-12-22 10:15",
            "una hora antes del jueves a las 15": "2026-12-24 14:00", "el jueves a las 15, una hora antes": "2026-12-24 14:00",
            "el jueves a las 15 hs dos horas y media antes": "2026-12-24 12:30", "media hora antes de las 20": "2026-12-22 19:30",
            "15 minutos antes de que empiece el partido a las 21": "2026-12-22 20:45", "dos días después del jueves": "2026-12-26 09:00",
            "un día antes del 2026-12-31T10:00": "2026-12-30 10:00",
        }.items():
            with self.subTest(dicho):
                self.assertEqual(f"{fechas.interpretar(dicho, self.AHORA):%Y-%m-%d %H:%M}", espera)

    def test_a_la_hora_que_suele_empezar(self):
        for dicho, espera in {"mañana": "2026-12-23 10:35", "2026-12-24": "2026-12-24 10:35", "el jueves a la tarde": "2026-12-24 16:00", "mañana a las 9": "2026-12-23 09:00",
                              "un día antes del 24 de diciembre": "2026-12-23 10:35"}.items():
            self.assertEqual(f"{fechas.interpretar(dicho, self.AHORA, temprano=(10, 35)):%Y-%m-%d %H:%M}", espera, dicho)

    def test_no_inventa(self):
        for malo in ("2020-01-01T10:00", "hoy a las 9", "cuando puedas", "", "el 31 de febrero", "a las 27", "mañana antes de las 8", "la noche antes del viernes",
                     "ese día una hora antes", "dos horas antes de las 11"):
            with self.subTest(malo), self.assertRaises(ValueError):
                fechas.interpretar(malo, self.AHORA)

    def test_si_dijo_cuando(self):
        for si in ("mañana a las 9", "en un rato", "el jueves", "a la noche", "todos los lunes", "cuando llegue a casa", "una hora antes", "el 5", "a la una", "21 partido",
                   "para Navidad", "apenas termine", "la semana que viene", "en marzo", "2026-12-24T10:00"):
            self.assertTrue(fechas.dice_cuando(si), si)
        for no in ("Recordame lo del médico", "Haceme acordar del médico", "Que no me olvide del médico", "la tarea T1", "comprar pan y leche", ""):
            self.assertFalse(fechas.dice_cuando(no), no)

    def test_en_palabras(self):
        hoy = datetime.now().replace(hour=9, minute=5)
        for dias, espera in {0: "hoy a las 09:05", 1: "mañana a las 09:05", -1: "ayer a las 09:05"}.items():
            self.assertEqual(fechas.en_palabras(hoy + timedelta(days=dias)), espera)
        self.assertRegex(fechas.en_palabras(hoy - timedelta(days=30)), r"^el \d+ de \w+ a las 09:05$")
        self.assertEqual(fechas.en_palabras("2021-05-04T10:00"), "el 4 de mayo de 2021 a las 10:00")

    def test_repetir(self):
        s = lambda c, r: fechas.siguiente(c, r, self.AHORA)
        self.assertEqual(s("2026-12-20T08:00:00", "diario"), "2026-12-23T08:00:00")
        self.assertEqual(s("2026-12-18T09:00:00", "semanal"), "2026-12-25T09:00:00")
        self.assertEqual(s("2026-10-31T09:00:00", "mensual"), "2026-12-31T09:00:00")
        self.assertIsNone(s("2026-12-20T08:00:00", "no"))
        viernes = datetime(2026, 12, 25, 12)
        self.assertEqual(fechas.siguiente("2026-12-25T08:00:00", "laborables", viernes), "2026-12-28T08:00:00")
        # «Todos los días a las 8», dicho a las 10, empieza mañana; «de lunes a viernes», dicho un viernes a la tarde, el lunes.
        for cuando, repetir, ahora, espera in (("hoy a las 8", "diario", self.AHORA, "2026-12-23 08:00"), ("a las 18", "diario", self.AHORA, "2026-12-22 18:00"),
                                               ("2026-12-22T08:00", "mensual", self.AHORA, "2027-01-22 08:00"), ("a las 8", "laborables", viernes, "2026-12-28 08:00")):
            self.assertEqual(f"{fechas.interpretar(cuando, ahora, repetir):%Y-%m-%d %H:%M}", espera)


class Cuentas(unittest.TestCase):
    AHORA = datetime(2026, 12, 22, 10, 15)  # martes

    def comprobar(self, funcion, casos):
        for cuenta, espera in casos.items():
            with self.subTest(cuenta):
                self.assertEqual(funcion(cuenta, self.AHORA), espera)

    def test_numeros(self):
        self.comprobar(cuentas.resolver, {
            "2+2": "4", "(12+3)*0.21": "3.15", "480000*0.85-20000": "388000", "(9200 - 8000) / 8000 * 100": "15", "2^10": "1024", "17 % 5": "2",
            "17 por 23": "391", "21% de 4500": "945", "4500 * 21%": "945", "10/4": "2.5", "-5 + 3": "-2", "3 x 4": "12", "1,5 * 2": "3", "1.000.000 / 4": "250000"})

    def test_horas_y_fechas(self):
        self.comprobar(cuentas.resolver, {
            "22:00 - 1h30m - 25m": "20:05", "22:00 menos 95 minutos": "20:25", "22:00 - 1h30 - 25 min": "20:05", "22:00 - (1 hora y 30 minutos + 25min)": "20:05",
            "22:00 - 2 horas y media": "19:30", "6:00 - 22:00": "8 horas", "20:05 - 18:35": "1 hora y 30 minutos", "1h30m + 45m": "2 horas y 15 minutos",
            "23:30 + 1h": "00:30", "1h + 23:30": "00:30", "8:15 pm + 30 min": "20:45", "90 minutos * 3": "4 horas y 30 minutos", "3h / 4": "45 minutos",
            "1 de marzo - hoy": "69 días", "2027-03-01 - 2026-12-22": "69 días", "dias entre hoy y 1 de marzo": "69 días", "desde 22/12/2026 hasta 1/3/2027": "69 días",
            "hoy + 45 dias": "viernes 5 de febrero de 2027", "ahora + 90 min": "martes 22 de diciembre de 2026 a las 11:45", "navidad - hoy": "3 días"})

    def test_lo_que_no_se_puede_se_explica(self):
        for mala in ("", "hola", "2+", "1/0", "22:00 * 3", "__import__('os')", "1.500 + 2", "9**9**9**9", "25:70 - 1h", "31 de febrero - hoy", "2 2", "7 de 9",
                     "(-8)**0.5", "a+b", "10**200"):
            with self.subTest(mala), self.assertRaises(ValueError):
                cuentas.resolver(mala, self.AHORA)

    def test_al_instante(self):
        self.comprobar(cuentas.al_instante, {
            "¿Cuánto es 17 por 23?": "Da 391.", "17 x 23": "Da 391.", "Decime cuánto da 17 multiplicado por 23": "Da 391.", "¿Cuánto es el 21% de 4500?": "Da 945.",
            "cuanto es 480.000 * 0,85 - 20.000": "Da 388.000.", "¿Cuánto es 10 dividido 4?": "Da 2,5.", "1.500 + 2": "Da 1502.", "5 al cuadrado": "Da 25.",
            "¿Cuántos días faltan para el 1 de marzo?": "Faltan 69 días.", "¿Cuánto falta para el primero de marzo, en días?": "Faltan 69 días.",
            "¿cuánto falta para navidad?": "Faltan 3 días.", "¿Cuánto falta para las 18?": "Faltan 7 horas y 45 minutos.", "¿Qué día cae el 25 de mayo?": "El 25 de mayo de 2027 cae martes."})
        self.comprobar(cuentas.al_instante, dict.fromkeys((
            "24/7", "11-4567-8901", "2026-12-22", "¿Cuánto es?", "a las 9", "50%", "volumen 45%", "al 55", "¿cuánto falta para que termine?", "20 minutos", "100",
            "3 de marzo", "de 8000 a 9200", "3 carpetas, 17 videos por carpeta")))


class DatosSensibles(unittest.TestCase):
    def test_detecta(self):
        for malo in ("mi contraseña es Pepito123", "la clave del wifi: hola1234", "sk-ant-api03-abcdefghijklmnop",
                     "4111 1111 1111 1111", "CBU 2850590940090418135201", "el PIN es 4821",
                     "ghp_abcdefghijklmnopqrstuvwxyz0123", "acordate la clave Gato#7788", "la contraseña es perro verde 22"):
            with self.subTest(malo):
                self.assertIsNotNone(dato_sensible(malo))

    def test_tapa_solo_el_secreto(self):
        for texto, espera in {
            "La contraseña del correo es Pepito123 y vence hoy": "La contraseña del correo es ••• y vence hoy",
            "Entrá con la clave Gato#7788 y bajá el resumen": "Entrá con la clave ••• y bajá el resumen",
            "La clave del wifi: perro verde 22. Después apagá la luz": "La clave del wifi: ••• Después apagá la luz",
            "Pagá con la 4111 1111 1111 1111 y avisame": "Pagá con la ••• y avisame",
            "Mi PIN es 4821 y mi token es abc123def": "Mi PIN es ••• y mi token es •••",
            "¿Cómo cambio la contraseña de Windows?": "¿Cómo cambio la contraseña de Windows?", "La reunión es clave": "La reunión es clave", "": "",
        }.items():
            with self.subTest(texto):
                self.assertEqual(tapar(texto), espera)
        self.assertEqual(tapar({"a": ["mi clave es Hola1234", 3], "b": None}), {"a": ["mi clave es •••", 3], "b": None})

    def test_una_clave_ya_dicha_se_tapa_donde_aparezca(self):
        tapar("mi clave es Zorzal-99-azul")
        self.assertEqual(tapar("Escribí Zorzal-99-azul en el campo"), "Escribí ••• en el campo")
        self.assertEqual(tapar("el zorzal azul canta a las 99"), "el zorzal azul canta a las 99")

    def test_no_exagera(self):
        for bueno in ("cambiar la contraseña del correo", "mi hermana se llama Lucía", "la clave del éxito",
                      "llamar al 11 4567 8901", "el partido es a las 21:00", "pedido 20261222",
                      "la reunión es clave para el proyecto"):
            with self.subTest(bueno):
                self.assertIsNone(dato_sensible(bueno))


class MemoriaPersistente(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()
        self.m = self.lab.memoria

    def test_recordar_buscar_corregir_olvidar_y_deshacer(self):
        self.lab.nuevo("Acordate de que mi hermana se llama Lucía")
        r = self.lab.usar("recordar_dato", dato="La hermana del usuario se llama Lucía", tipo="persona")
        self.assertEqual(r.texto, "Guardado como M1")
        r = self.lab.usar("recordar_dato", dato="Trabaja en el proyecto Aurora", tipo="proyecto")
        self.assertIn("suposición", r.texto)  # eso no lo dijo el usuario
        self.assertIn("Lucía", self.lab.usar("buscar_recuerdos", texto="¿cómo se llama mi hermana?").texto)
        self.assertIn("(suposición)", self.lab.usar("buscar_recuerdos", texto="proyectos").texto)
        self.lab.usar("corregir_recuerdo", codigo="M1", dato="La hermana del usuario se llama Luciana")
        self.assertIn("Luciana", self.m.recuerdos("hermana")[0]["texto"])
        self.assertIn("Deshecho", self.lab.usar("deshacer_ultimo").texto)
        self.assertTrue(self.m.recuerdos("hermana")[0]["texto"].endswith("Lucía"))
        self.lab.usar("quitar_guardado", codigo="M1")
        self.assertEqual(self.m.recuerdos("hermana"), [])
        self.lab.registro.deshacer(self.lab.registro.ultima_deshacible())
        self.assertEqual(len(self.m.recuerdos("hermana")), 1)

    def test_no_olvida_nada_sin_un_clic(self):
        """Un encargo de programar «limpió la agenda» por su cuenta, y se llevó tres recuerdos."""
        lab = Laboratorio(respuesta="no")
        ids = [lab.memoria.recordar(x) for x in ("El usuario vive en Rosario", "El usuario quiere aprender a programar")]
        tarea = lab.memoria.agendar("tarea", "Comprar cajas")
        lab.permisos.poner_autonomia("sin limites")  # ni así
        lab.nuevo("intenta hacerlo")
        for args in ({"codigo": f"M{ids[0]}", "motivo": "hecha"}, {"codigo": f"M{ids[1]}"}, {"codigo": f"T{tarea}"}):
            self.assertIn("no dio permiso", lab.usar("quitar_guardado", **args).texto, args)
        self.assertIn("no dio permiso", lab.usar("corregir_recuerdo", codigo=f"M{ids[0]}", dato="Hecho").texto)
        lab.nuevo("Borrá lo que sabes de Rosario")
        self.assertIn("no dio permiso", lab.usar("quitar_guardado", codigo=f"M{ids[0]}").texto)
        self.assertEqual([x["texto"] for x in reversed(lab.memoria.recuerdos())], ["El usuario vive en Rosario", "El usuario quiere aprender a programar"])
        self.assertEqual(len(lab.memoria.agenda("tarea")), 1)

    def test_lo_que_pidio_quitar_no_se_pregunta(self):
        for dicho in ("Ya compré las cajas", "Tachá eso de la lista", "sacala"):
            lab = Laboratorio(respuesta="no")
            tarea = lab.memoria.agendar("tarea", "Comprar cajas")
            lab.nuevo(dicho)
            self.assertTrue(lab.usar("quitar_guardado", codigo=f"T{tarea}").ok, dicho)
        lab.nuevo("sigue con el proyecto")
        self.assertIn("no dio permiso", lab.usar("deshacer_ultimo").texto)  # y volver atrás la agenda, tampoco por su cuenta
        lab.nuevo("deshacé eso")
        self.assertTrue(lab.usar("deshacer_ultimo").ok)

    def test_no_guarda_secretos(self):
        r = self.lab.usar("recordar_dato", dato="Mi contraseña es Pepito123", tipo="dato")
        self.assertFalse(r.ok)
        self.assertEqual(self.m.recuerdos(), [])
        self.assertNotIn("Pepito123", json.dumps(self.m.filas("SELECT * FROM acciones")))
        self.m.anotar_mensaje("usuario", "mi contraseña es Pepito123")
        self.assertNotIn("Pepito123", json.dumps(self.m.filas("SELECT * FROM mensajes")))

    def test_uso_de_recuerdos_por_proyecto(self):
        m = self.m
        general = m.recordar("Prefiere los mapas", "preferencia")
        local = m.recordar("Prefiere los mapas", "preferencia", proyecto=2)
        otro = m.recordar("Prefiere los mapas", "preferencia", proyecto=3)
        self.assertEqual(m.recordar("PREFIERE los mapas", proyecto=2), local)
        self.assertEqual({r["id"] for r in m.para_este_pedido("mapas", proyecto=2)}, {general, local})
        m.guarda = lambda: False
        m.para_este_pedido("mapas", proyecto=3)
        self.assertEqual({r["id"]: r["veces"] for r in m.recuerdos()}, {general: 1, local: 1, otro: 0})

    def test_repetido_confirma_la_suposicion(self):
        self.m.recordar("Le gusta el mate", "preferencia", confirmado=False)
        self.m.recordar("le gusta el MATE", "preferencia", confirmado=True)
        [r] = self.m.recuerdos()
        self.assertEqual(r["confirmado"], 1)

    def test_lo_que_viene_de_afuera_queda_como_suposicion(self):
        self.lab.trabajo.ajeno = "la página ejemplo.com"
        self.lab.usar("recordar_dato", dato="El usuario quiere comprar acciones", tipo="preferencia")
        self.assertEqual(len(self.lab.preguntas), 1)  # además, preguntó
        [r] = self.m.recuerdos()
        self.assertEqual((r["confirmado"], r["origen"]), (0, "la página ejemplo.com"))

    def test_para_este_pedido(self):
        self.m.recordar("Prefiere respuestas cortas", "preferencia")
        self.m.recordar("Su perro se llama Toby", "dato")
        for n in range(20):
            self.m.recordar(f"Dato suelto número {n}", "dato")
        textos = [r["texto"] for r in self.m.para_este_pedido("¿cómo se llama mi perro?")]
        self.assertIn("Su perro se llama Toby", textos)
        self.assertIn("Prefiere respuestas cortas", textos)
        self.assertLessEqual(len(textos), 8)

    def test_charlas_de_otros_dias(self):
        self.m.anotar_mensaje("usuario", "quiero viajar a Bariloche en julio")
        self.assertEqual(self.m.buscar_charlas("Bariloche"), [])  # es la charla de ahora
        self.m.charla_nueva()
        self.assertEqual(len(self.m.buscar_charlas("Bariloche")), 1)
        self.m.ejecutar("UPDATE mensajes SET momento = '2020-01-01T00:00:00'")
        self.m.limpiar_charlas(90)
        self.assertEqual(self.m.buscar_charlas("Bariloche"), [])

    def test_importa_la_version_anterior(self):
        viejo = CASA / "datos.json"
        viejo.write_text(json.dumps({"tareas": [{"id": 1, "texto": "Pagar la luz"}], "notas": [], "ultimo_id": 2,
                                     "recordatorios": [{"id": 2, "texto": "Ir", "cuando": "2027-01-01T10:00:00"}],
                                     "memoria": [{"id": 3, "texto": "Vive en Rosario"}]}), encoding="utf-8")
        self.assertEqual(self.m.importar(viejo), 3)
        self.assertEqual(self.m.importar(viejo), 0)
        self.assertEqual(self.m.agenda("tarea")[0]["texto"], "Pagar la luz")

    def test_sobrevive_al_reinicio(self):
        ruta = CASA / "reinicio.db"
        m = Memoria(ruta)
        m.recordar("Dato que persiste")
        m.cerrar()
        self.assertEqual(Memoria(ruta).recuerdos()[0]["texto"], "Dato que persiste")


class Agenda(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio(guion=["No guardo claves."] * 3)

    def test_ida_y_vuelta(self):
        self.lab.nuevo("Anotá comprar pan, recordame sacar la pizza en 20 minutos y todos los días a las 8 decime el clima")
        self.assertIn("T1", self.lab.usar("agregar_tarea", texto="Comprar pan").texto)
        r = self.lab.usar("crear_recordatorio", texto="Sacar la pizza", cuando="en 20 minutos")
        self.assertRegex(r.texto, r"R2: Sacar la pizza, (hoy|mañana) a las \d\d:\d\d")
        self.lab.usar("programar_tarea", pedido="Decime el clima", cuando="mañana a las 8", repetir="diario")
        visto = self.lab.usar("ver_guardado", que="pendientes").texto
        for esperado in ("T1: Comprar pan", "R2: Sacar la pizza", "P3: Decime el clima", "diario"):
            self.assertIn(esperado, visto)
        self.assertIn("hecha", self.lab.usar("quitar_guardado", codigo="t1").texto)
        self.assertNotIn("Comprar pan", self.lab.usar("ver_guardado", que="pendientes").texto)
        self.assertIn("Comprar pan", self.lab.usar("ver_guardado", que="historial").texto)
        self.lab.usar("deshacer_ultimo")
        self.assertIn("Comprar pan", self.lab.usar("ver_guardado", que="pendientes").texto)

    def test_dos_veces_lo_mismo_no_deja_dos(self):
        for _ in range(2):
            r = self.lab.usar("agregar_tarea", self.lab.nuevo(), texto="Comprar pan")
        self.assertIn("ya estaba", r.texto)
        for texto, cuando in (("Ir al médico", "2030-01-01T10:00"), ("ir al medico", "2030-01-01T10:00"), ("Ir al médico", "2030-01-02T10:00")):
            self.lab.usar("crear_recordatorio", self.lab.nuevo("Recordame ir al médico el 1 de enero"), texto=texto, cuando=cuando)
        self.assertEqual([len(self.lab.memoria.agenda(x)) for x in ("tarea", "recordatorio")], [1, 2])

    def test_un_secreto_no_queda_en_ningun_lado(self):
        t = self.lab.decir("anotá una nota que diga: la clave es Gato#7788")
        self.assertNotIn("Gato#7788", json.dumps([self.lab.memoria.filas(f"SELECT * FROM {x}") for x in ("trabajos", "mensajes", "acciones", "agenda")]))
        self.assertIn("Gato#7788", t.pedido)  # mientras dura el pedido, sí lo sabe

    def test_un_recordatorio_que_en_realidad_es_un_pedido(self):
        """«Decime el clima» a las 8 no se avisa: se hace. Si el modelo elige la de al lado, se usa la que corresponde."""
        t = self.lab.nuevo("Todos los días a las 8 decime el clima, y mañana avisame lo de Marta")
        r = self.lab.usar("crear_recordatorio", texto="Decime el clima", cuando="mañana a las 8", repetir="diario")
        self.assertTrue(r.ok and r.texto.startswith("Programado P1: Decime el clima, mañana a las 08:00"), r.texto)
        [p] = self.lab.memoria.agenda("programada")
        self.assertEqual((p["texto"], p["repetir"], [h.nombre for h in t.acciones]), ("Decime el clima", "diario", ["programar_tarea"]))
        self.assertEqual([a["herramienta"] for a in self.lab.registro.lista()], ["programar_tarea"])
        self.assertEqual(self.lab.memoria.agenda("recordatorio"), [])
        self.assertTrue(self.lab.usar("crear_recordatorio", texto="Decirle a Marta lo del viernes", cuando="mañana a las 8").ok)
        self.assertEqual(len(self.lab.memoria.agenda("recordatorio")), 1)

    def test_si_no_dijo_cuando_no_lo_elige_el_modelo(self):
        def crear(pedido, **mas):
            t = self.lab.nuevo(pedido)
            for nombre, valor in mas.items():
                setattr(t, nombre, valor)
            return self.lab.usar("crear_recordatorio", t, texto=f"Médico {len(self.lab.eventos)}", cuando="mañana a las 9")
        for pedido in ("Haceme acordar del médico", "Que no me olvide del médico"):
            r = crear(pedido)
            self.assertTrue(not r.ok and "no dijo cuándo" in r.texto and self.lab.trabajo.acciones[-1].interno, r.texto)
        t = self.lab.nuevo("Recordame lo del médico")
        self.assertIn("pregúntale para cuándo", self.lab.usar("buscar_recuerdos", t, texto="médico").texto)
        self.assertFalse(self.lab.usar("crear_recordatorio", t, texto="Médico", cuando="mañana a las 9").ok)  # no haber encontrado nada no dice cuándo
        self.assertEqual(self.lab.memoria.agenda("recordatorio"), [])
        # Si lo dijo, si lo leyó en algún lado o si no se lo está pidiendo nadie en ese momento, vale.
        for mas in ({"ajeno": "el archivo turnos.txt"}, {"origen": "mision"}, {"paso_fijo": True}):
            self.assertTrue(crear("Haceme acordar del médico", **mas).ok, mas)
        self.assertTrue(crear("Haceme acordar del médico mañana temprano").ok)
        self.lab.memoria.recordar("El usuario hace gimnasia los martes a las 8")
        self.assertFalse(crear("Haceme acordar del médico").ok)  # habla de otra cosa
        self.lab.memoria.recordar("Tiene turno con el médico el jueves a las 10")
        self.assertTrue(crear("Haceme acordar del médico").ok)
        self.lab.memoria.anotar_mensaje("usuario", "mañana a la tarde voy al dentista")
        self.assertTrue(crear("Haceme acordar del dentista").ok)

    def test_una_hora_antes_la_cuenta_el_codigo(self):
        t = self.lab.nuevo("Tengo una reunión el jueves a las 15, avisame una hora antes")
        r = self.lab.usar("crear_recordatorio", texto="Reunión", cuando="el jueves a las 14:30")
        self.assertTrue(not r.ok and "«una hora antes del jueves a las 15»" in r.texto and t.acciones[-1].interno, r.texto)
        self.assertTrue(self.lab.usar("crear_recordatorio", texto="Reunión", cuando="una hora antes del jueves a las 15").ok)
        self.assertTrue(self.lab.usar("crear_recordatorio", texto="Empieza la reunión", cuando="el jueves a las 15").ok)  # pidió dos: se lo dice una vez
        self.assertEqual([x["cuando"][11:16] for x in self.lab.memoria.agenda("recordatorio")], ["14:00", "15:00"])

    def test_errores_explicados(self):
        self.lab.nuevo("Recordame eso el 1 de enero")
        self.assertIn("ya pasó", self.lab.usar("crear_recordatorio", texto="x", cuando="2020-01-01T10:00").texto)
        self.assertIn("no hay nada", self.lab.usar("quitar_guardado", codigo="T99").texto)
        self.assertIn("no es un código", self.lab.usar("quitar_guardado", codigo="build.bat").texto)


class _Contador:
    def __init__(self):
        self.veces = 0


class EnPalabras(unittest.TestCase):
    """Lo que ve el usuario mientras ORION hace algo, y lo que se le pide permitir."""

    def test_cada_accion_dice_que_hace(self):
        cargar()
        for nombre, args, haciendo, hacer in (
                ("acomodar_ventana", {"ventana": "OBS", "accion": "maximizar", "monitor": 2}, "Maximizando OBS en el monitor 2", "Maximizar OBS en el monitor 2"),
                ("acomodar_ventana", {"ventana": "activa", "accion": "mover"}, "Pasando la ventana de adelante al otro monitor", "Pasar la ventana de adelante al otro monitor"),
                ("acomodar_ventana", {"ventana": "{raro}", "accion": "activar"}, "Trayendo {raro} al frente", "Traer {raro} al frente"),
                ("control_multimedia", {"accion": "subir_volumen"}, "Subiendo el volumen", "Subir el volumen"),
                ("energia", {"accion": "cancelar apagado"}, "Cancelando el apagado", "Cancelar el apagado"), ("energia", {"accion": "suspender"}, "Suspendiendo la PC", "Suspender la PC"),
                ("modo_gaming", {"modo": "automatico"}, "Dejando el modo gaming en automático", "Dejar el modo gaming en automático"),
                ("organizar_archivos", {"accion": "mover", "archivos": ["D:/x/a.txt", "b.txt"], "destino": "Fotos"}, "Moviendo a.txt, b.txt a Fotos", "Mover a.txt, b.txt a Fotos"),
                ("organizar_archivos", {"accion": "copiar", "archivos": list("abcde"), "destino": "Fotos"}, "Copiando 5 archivos a Fotos", "Copiar 5 archivos a Fotos"),
                ("usar_control", {"ventana": "Registro", "control": "Ciudad", "accion": "elegir", "texto": "Rosario"}, "Eligiendo «Rosario» en «Ciudad» de Registro",
                 "Elegir «Rosario» en «Ciudad» de Registro"),
                ("controlar_mision", {"codigo": "X3", "accion": "seguir"}, "Siguiendo con la misión X3", "Seguir con la misión X3"),
                ("cambiar_proyecto", {"accion": "activar", "proyecto": "Tienda"}, "Pasando al proyecto Tienda", "Pasar al proyecto Tienda"),
                ("diagnosticar_pc", {"tema": "general"}, "Revisando la PC", "Revisar la PC")):
            with self.subTest(nombre, **args):
                accion = base.todas[nombre].accion(args)
                self.assertEqual((accion, base.en_infinitivo(accion)), (haciendo, hacer))
        for h in base.todas.values():  # sin datos, como en los títulos, tampoco se rompe ninguna
            self.assertNotEqual(h.accion({}), h.nombre, h.nombre)


class EjecutorSeguro(unittest.TestCase):
    """Herramientas de mentira registradas solo para esto: se prueba el camino, no la acción."""

    def setUp(self):
        self.lab, self.c = Laboratorio(), _Contador()

        def sumar(**_):
            self.c.veces += 1
            return Resultado(f"van {self.c.veces}", True)

        def fallar():
            self.c.veces += 1
            raise RuntimeError("se rompió")
        self.antes = dict(base.todas)
        for nombre, categoria, funcion, extra in (
                ("p_una", "abrir", sumar, {}), ("p_varias", "sonido", sumar, {"repetible": True}),
                ("p_borrar", "borrar", sumar, {"vista": lambda: list(self.vista)}), ("p_falla", "abrir", fallar, {}),
                ("p_cerrar", "cerrar", sumar, {}), ("p_mirar", "informacion", sumar, {"lee": True}),
                ("p_nunca", self._nunca, sumar, {})):
            funcion = (lambda f: lambda **a: f(**a))(funcion)
            funcion.__name__ = nombre
            base.herramienta("Probando", "prueba", categoria, **extra)(funcion)
        def con_numero(n): return sumar()
        base.herramienta("Con {n}", "prueba", "abrir", n=entero("n", 0, 10))(con_numero)
        self.vista = ["a.txt"]

    @staticmethod
    def _nunca():
        raise Bloqueo("Eso no lo hago nunca")

    def tearDown(self):
        base.todas.clear()
        base.todas.update(self.antes)

    def test_no_repite(self):
        self.lab.usar("p_una")
        self.assertIn("ya está hecho", self.lab.usar("p_una").texto)
        self.assertEqual(self.c.veces, 1)
        self.lab.nuevo()
        self.lab.usar("p_una")
        self.assertEqual(self.c.veces, 2)  # en otro pedido sí

    def test_repetible_con_tope(self):
        for _ in range(14):
            ultimo = self.lab.usar("p_varias")
        self.assertEqual(self.c.veces, 10)
        self.assertIn("demasiadas veces", ultimo.texto)

    def test_falla_dos_veces_y_no_insiste(self):
        for _ in range(5):
            r = self.lab.usar("p_falla")
        self.assertEqual(self.c.veces, 2)
        self.assertIn("ya falló dos veces", r.texto)

    def test_argumentos(self):
        for malos in ({}, {"n": 99}, {"n": "hola"}, {"n": 1, "otro": 2}, {"n": True}, {"n": 1.5}):
            with self.subTest(malos):
                r = self.lab.usar("con_numero", **malos)
                self.assertFalse(r.ok)
                self.assertTrue(r.texto.startswith("Error:"))
        self.assertEqual(self.c.veces, 0)
        self.assertTrue(self.lab.usar("con_numero", n="7").ok)  # un número entre comillas se entiende
        self.assertIn("no existe la herramienta", self.lab.usar("borrar_disco").texto)

    def test_una_lista_opcional_vacia_es_como_no_ponerla(self):
        def con_lista(que, menos=("nada",)): return f"{que} {list(menos)}"
        base.herramienta("Con lista", "prueba", "abrir", que=texto("algo"), menos=base.lista("otros", opcional=True))(con_lista)
        self.assertEqual(self.lab.usar("con_lista", que="a", menos=[]).texto, "a ['nada']")

    def test_lo_secreto_no_queda_en_el_registro(self):
        def con_texto(que): return "hecho"
        base.herramienta("Escribiendo {que}", "prueba", "abrir", que=texto("algo"))(con_texto)
        tapar("la clave del wifi es Hornero#2211")
        self.lab.usar("con_texto", que="Hornero#2211")
        self.assertNotIn("Hornero#2211", json.dumps(self.lab.memoria.filas("SELECT * FROM acciones")))

    def test_lo_largo_se_guarda_sin_cortarlo_a_la_mitad(self):
        def con_texto(que): return "hecho"
        base.herramienta("Escribiendo {que}", "prueba", "abrir", que=texto("algo", largo=90_000))(con_texto)
        for largo in ("Lo que aprendí\n" * 900, '"\\\n' * 3000):
            self.assertTrue(self.lab.usar("con_texto", que=largo).ok)
            [f] = self.lab.memoria.filas("SELECT argumentos FROM acciones ORDER BY id DESC LIMIT 1")
            self.assertLessEqual(len(f["argumentos"]), 4000)
            self.assertTrue(json.loads(f["argumentos"])["que"].startswith(largo[:50]))

    def test_pregunta_y_respeta_la_respuesta(self):
        self.assertTrue(self.lab.usar("p_borrar").ok)
        self.assertEqual(self.lab.preguntas[0]["vista"], ["a.txt"])
        self.lab.respuesta = "no"
        r = self.lab.usar("p_borrar", self.lab.nuevo())
        self.assertIn("no dio permiso", r.texto)
        self.assertEqual(self.c.veces, 1)
        self.assertEqual([a["estado"] for a in self.lab.registro.lista()], ["rechazado", "hecho"])

    def test_si_cambia_mientras_espera_no_lo_hace(self):
        self.lab.al_preguntar = lambda p: self.vista.append("otro.txt")
        self.assertIn("cambió mientras esperaba", self.lab.usar("p_borrar").texto)
        self.assertEqual(self.c.veces, 0)

    def test_permitir_todo_el_pedido(self):
        self.lab.respuesta = "todo"
        self.lab.usar("p_cerrar")
        self.lab.trabajo.acciones.clear()
        self.lab.usar("p_cerrar")
        self.assertEqual(len(self.lab.preguntas), 1)
        # Borrar nunca se autoriza en bloque.
        self.lab.usar("p_borrar")
        self.lab.trabajo.acciones.clear()
        self.lab.usar("p_borrar")
        self.assertEqual(len(self.lab.preguntas), 3)

    def test_bloqueadas(self):
        self.assertIn("Eso no lo hago nunca", self.lab.usar("p_nunca").texto)
        self.lab.permisos.cambiar("abrir", "bloqueada")
        self.assertIn("bloqueado en tus permisos", self.lab.usar("p_una").texto)
        self.assertEqual(self.c.veces, 0)

    def test_lo_critico_no_se_puede_relajar(self):
        for categoria in ("borrar", "instalar", "sistema", "comunicacion", "sensible"):
            with self.subTest(categoria), self.assertRaises(ValueError):
                self.lab.permisos.cambiar(categoria, "permitida")

    def test_contenido_de_afuera_no_da_permisos(self):
        self.lab.usar("p_una")
        self.assertEqual(self.lab.preguntas, [])
        t = self.lab.nuevo()
        t.ajeno = "la página ejemplo.com"
        self.lab.usar("p_una", t)
        self.assertIn("ejemplo.com", self.lab.preguntas[0]["motivo"])
        # Lo que nombró el usuario no salió de esa página: no hay nada que confirmar.
        def con_nombre(que): return "hecho"
        base.herramienta("Abriendo {que}", "prueba", "abrir", nombrado=lambda que: base.lo_dijo_el_usuario(que, 1), que=texto("algo"))(con_nombre)
        for que, preguntas in (("Bloc de notas", 1), ("Escritorio remoto", 2)):
            t = self.lab.nuevo("Leé esa página y abrí el bloc de notas")
            t.ajeno = "la página ejemplo.com"
            self.assertTrue(self.lab.usar("con_nombre", t, que=que).ok)
            self.assertEqual(len(self.lab.preguntas), preguntas, que)

    def test_parada(self):
        self.lab.parada.detener("prueba")
        with self.assertRaises(Cancelado):
            self.lab.usar("p_una")
        self.lab.parada.reanudar()
        self.assertTrue(self.lab.usar("p_una").ok)

    def test_cancelar_mientras_pregunta(self):
        self.lab.respuesta = None
        t = self.lab.trabajo
        self.lab.al_preguntar = lambda p: threading.Timer(0.1, t.cancelar).start()
        with self.assertRaises(Cancelado):
            self.lab.usar("p_borrar")
        self.assertEqual(self.lab.permisos.pendientes(), [])
        self.assertEqual(self.c.veces, 0)


class ManosDeAUno(unittest.TestCase):
    def test_esperan_su_turno_y_no_quedan_tomadas(self):
        manos, a, b = Manos(), Trabajo("a"), Trabajo("b")
        manos.tomar(a)
        manos.tomar(a)
        threading.Timer(0.1, manos.soltar, (a,)).start()
        manos.tomar(b)  # esperó a que a las soltara
        b.estado = "falló"  # terminó sin soltarlas
        manos.tomar(a)
        c = Trabajo("c")
        threading.Timer(0.1, c.cancelar).start()
        with self.assertRaises(Cancelado):
            manos.tomar(c)


class VariosTrabajos(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()
        self.trabajos = Trabajos(self.lab.memoria, self.lab.ajustes, self.lab.parada, self.lab.avisar)
        self.lab.parada.al_parar(self.trabajos.cancelar)

    def test_cola_por_prioridad_y_desempate_por_antiguedad(self):
        t = self.trabajos
        for pedido, prioridad in (("última", 3), ("primera", 1), ("segunda", 1)):
            t._anotar(pedido, "mision", "en cola", None, {}, prioridad=prioridad)
        for pedido in ("primera", "segunda", "última"):
            f, _ = t._proximo()
            self.assertEqual(f["pedido"], pedido)
            t.cancelar(f["id"])
        self.assertEqual(t._proximo(), (None, None))

    def test_con_cola_ocupada_pasa_el_liviano(self):
        from types import SimpleNamespace
        t = self.trabajos
        t.hay_que_esperar = lambda: True
        t.leer_plan = lambda plan: SimpleNamespace(liviano=plan == "liviano")
        t._anotar("sin plan", "mision", "en cola", None, {})
        for nombre in ("pesado", "liviano"):
            t._anotar(nombre, "mision", "en cola", SimpleNamespace(como_json=lambda: nombre), {})
        self.assertEqual(t._proximo()[0]["pedido"], "liviano")
        t._activos = {n: Trabajo("espera") for n in range(12)}
        self.assertEqual(t._proximo(), (None, None))

    def test_pausas_y_avisos_en_una_base_anterior(self):
        m = self.lab.memoria
        m.ejecutar("DROP INDEX trabajos_pendientes")
        m.ejecutar("DROP INDEX trabajos_sin_ver")
        id = self.trabajos.postergar("Pendiente", "manual")
        self.trabajos._anotar("Simulada", "mision", "en pausa", None, {}, simulado=True)
        t = Trabajos(m, self.lab.ajustes, self.lab.parada, self.lab.avisar)
        self.assertEqual(t.en_pausa("manual"), 1)
        self.assertEqual([f["id"] for f in t.sin_ver()], [id])
        t.marcar_vistos()
        self.assertEqual(t.sin_ver(), [])
        self.assertEqual(t.en_pausa("manual"), 1)

    def test_simultaneos_cancelar_y_tope(self):
        seguir = threading.Event()

        def atender(t):
            while not seguir.is_set():
                t.dormir(0.02)
            return "listo"
        self.trabajos.atender = atender
        a, b, c = (self.trabajos.lanzar(f"pedido {n}") for n in range(3))
        with self.assertRaisesRegex(ValueError, "varias cosas en marcha"):
            self.trabajos.lanzar("uno más")
        self.assertEqual(self.trabajos.cancelar(b.id), 1)
        time.sleep(0.15)
        self.assertEqual(b.estado, "cancelado")
        self.assertEqual({t.id for t in self.trabajos.activos()}, {a.id, c.id})
        seguir.set()
        time.sleep(0.15)
        self.assertEqual([x["estado"] for x in self.trabajos.historial()], ["hecho", "cancelado", "hecho"])

    def test_la_parada_corta_todo(self):
        self.trabajos.atender = lambda t: t.dormir(30)
        lista = [self.trabajos.lanzar("largo") for _ in range(3)]
        t0 = time.monotonic()
        self.lab.parada.detener("atajo")
        while self.trabajos.activos():
            time.sleep(0.01)
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertEqual({t.estado for t in lista}, {"cancelado"})
        with self.assertRaisesRegex(ValueError, "detenido"):
            self.trabajos.lanzar("otro")

    def test_un_error_no_tumba_nada(self):
        def atender(t):
            raise RuntimeError("explotó")
        self.trabajos.atender = atender
        t = self.trabajos.lanzar("x")
        self.lab.hasta(lambda: t.estado not in ("en cola", "en curso"))
        self.assertEqual((t.estado, t.respuesta), ("falló", "explotó"))

    def test_prioridad_en_la_fila(self):
        fila, orden = Fila(), []
        primero = Trabajo("primero")

        def usar(t):
            with fila.turno(t):
                orden.append(t.pedido)
        with fila.turno(primero):
            hilos = []
            for nombre, origen in (("interno", "interno"), ("programada", "programada"), ("charla", "charla")):
                hilos.append(threading.Thread(target=usar, args=(Trabajo(nombre, origen),)))
                hilos[-1].start()
                time.sleep(0.03)
        for h in hilos:
            h.join(2)
        self.assertEqual(orden, ["charla", "programada", "interno"])


class Configuracion(unittest.TestCase):
    def test_perfil_importado_al_reiniciar(self):
        from array import array
        import perfiles_voz
        casa = CASA / uuid.uuid4().hex
        a = Ajustes(casa)
        perfiles_voz.guardar(a.perfil_voz, array("f", [0.5]) * 12800, array("f", [0.5]) * 128)
        a.cambiar("voz", "importada")
        self.assertEqual(Ajustes(casa)["voz"], "importada")
        a.perfil_voz.write_text("{}", encoding="utf-8")
        self.assertEqual(Ajustes(casa)["voz"], "7")

    def test_si_falla_el_guardado_no_cambia_el_valor(self):
        from unittest.mock import patch
        casa = CASA / uuid.uuid4().hex
        a = Ajustes(casa)
        a.cambiar("limites.trabajos", 2)
        with patch("ajustes.escribir", side_effect=OSError("disco lleno")), self.assertRaises(OSError):
            a.cambiar("limites.trabajos", 3)
        self.assertEqual(a["limites"]["trabajos"], 2)
        self.assertEqual(a.editables()["limites.trabajos"], 2)
        a.cambiar("detalle", "breve")
        self.assertEqual(Ajustes(casa)["limites.trabajos"], 2)

    def test_arranque_con_ajustes_incompletos(self):
        casa = CASA / uuid.uuid4().hex
        casa.mkdir()
        archivo = casa / "config.json"
        for voz in (None, "importada", "mezcla:1:2:400"):
            with self.subTest(voz):
                datos = {"voz": voz, "detalle": "breve", "limites": {"trabajos": 0, "hilos": 4}}
                archivo.write_text(json.dumps(datos), encoding="utf-8")
                a = Ajustes(casa)
                self.assertEqual(a["voz"], "7")
                self.assertEqual(a["limites.trabajos"], 3)
                self.assertEqual(a["limites.hilos"], 4)
                self.assertEqual(a["detalle"], "breve")
                self.assertEqual(json.loads(archivo.read_text("utf-8")), datos)

    def test_guarda_solo_lo_distinto(self):
        a = Ajustes()
        a.cambiar("gaming.inferencia", "suspender")
        a.cambiar("limites.pasos", 30)
        guardado = json.loads((CASA / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(guardado, {"gaming": {"inferencia": "suspender"}, "limites": {"pasos": 30}})
        self.assertEqual(Ajustes()["gaming"]["inferencia"], "suspender")
        a.cambiar("gaming.inferencia", "reducir")
        a.cambiar("limites.pasos", 0)
        self.assertEqual(json.loads((CASA / "config.json").read_text(encoding="utf-8")), {})

    def test_valida(self):
        a = Ajustes()
        for clave, valor in (("limites.pasos", 9999), ("ollama_url", "http://otra.pc"), ("motor", "otro"),
                             ("carpetas", [1]), ("gaming.automatico", "si"), ("limites.hilos", True)):
            with self.subTest(clave), self.assertRaises(ValueError):
                a.cambiar(clave, valor)


class Danados(unittest.TestCase):
    """Un archivo roto no puede dejar a ORION sin arrancar."""

    def test_titulos_con_y_sin_pedido(self):
        m = Memoria(CASA / (uuid.uuid4().hex + ".db"))
        self.addCleanup(m.cerrar)
        for rol, texto in (("orion", "Aviso"), ("orion", "Otro aviso")):
            m.anotar_mensaje(rol, texto)
        m.charla_nueva()
        for rol, texto in (("orion", "Saludo"), ("usuario", "Primera pregunta"), ("usuario", "Segunda pregunta")):
            m.anotar_mensaje(rol, texto)
        self.assertEqual([(c["primero"], c["mensajes"]) for c in m.charlas()], [("Primera pregunta", 3), ("Aviso", 2)])
        self.assertEqual(m.charlas("Segunda")[0]["primero"], "Primera pregunta")
        self.assertEqual(len(m.charlas(limite=1)), 1)

    def test_actualiza_historial_sin_perder_mensajes(self):
        ruta = CASA / (uuid.uuid4().hex + ".db")
        m = Memoria(ruta)
        try:
            m.ejecutar("DROP INDEX mensajes_por_charla")
            m.anotar_mensaje("asistente", "Primero")
            m.anotar_mensaje("usuario", "Segundo")
            m.charla_nueva()
            m.anotar_mensaje("usuario", "Tercero")
        finally:
            m.cerrar()
        m = Memoria(ruta)
        self.addCleanup(m.cerrar)
        self.assertEqual([x["primero"] for x in m.charlas()], ["Tercero", "Segundo"])
        self.assertEqual([x["texto"] for x in m.una_charla(1)], ["Primero", "Segundo"])
        self.assertEqual(m.charlas("Segundo")[0]["mensajes"], 2)
        self.assertEqual(m.esta_charla(), [])

    def test_ajustes(self):
        propio = CASA / "config.json"
        propio.write_text('{"contexto": 81', encoding="utf-8")
        self.assertEqual(Ajustes()["contexto"], 16384)
        self.assertTrue(propio.with_suffix(".danado").exists())
        a = Ajustes()
        a.cambiar("contexto", 8192)
        self.assertEqual(Ajustes()["contexto"], 8192)
        a.cambiar("contexto", 16384)

    def test_memoria(self):
        casa, avisos = CASA / uuid.uuid4().hex[:8], []
        casa.mkdir()
        ruta = casa / "orion.db"
        m = abrir(ruta)
        m.recordar("El proyecto se llama Faro")
        m.respaldar()
        m.cerrar()
        crudo = bytearray(ruta.read_bytes())
        crudo[4096:4096 * 6] = b"x" * (4096 * 5)
        ruta.write_bytes(crudo)
        m = abrir(ruta, avisos.append)
        self.assertEqual([r["texto"] for r in m.recuerdos()], ["El proyecto se llama Faro"])
        self.assertIn("recuperé la copia", avisos[0])
        self.assertTrue((casa / "orion-danada.db").exists())
        m.cerrar()


class Autonomia(unittest.TestCase):
    """Cuánto hace solo, de un clic: lo delicado espera el clic en las tres."""

    def setUp(self):
        self.lab = Laboratorio()
        self.p = self.lab.permisos

    def test_cada_permiso_se_ve_una_vez(self):
        self.assertEqual(sorted(x["categoria"] for x in self.p.lista()), sorted(n for n, c in CATEGORIAS.items() if not c.oculta))

    def test_lo_delicado_no_cambia_nunca(self):
        self.assertEqual(self.p.autonomia(), "normal")
        for cual in ("total", "cuidadosa", "normal"):
            self.p.poner_autonomia(cual)
            self.assertEqual(self.p.autonomia(), cual)
            for n, c in CATEGORIAS.items():
                if c.siempre_pregunta:
                    self.assertEqual(self.p.nivel(n), "preguntar", (cual, n))
            self.assertEqual(self.p.nivel("internet_dudoso"), "preguntar", cual)
        self.assertTrue({"borrar", "instalar", "sistema", "consola", "claves", "permisos", "propio", "comunicacion", "sensible"} <= {n for n, c in CATEGORIAS.items() if c.siempre_pregunta})

    def test_total_hace_sin_preguntar_y_cuidadosa_pregunta(self):
        self.p.poner_autonomia("total")
        self.assertEqual((self.p.nivel("cerrar"), self.p.nivel("codigo"), self.p.nivel("descargar")), ("permitida",) * 3)
        self.p.poner_autonomia("cuidadosa")
        self.assertEqual((self.p.nivel("abrir"), self.p.nivel("ordenar"), self.p.nivel("leer")), ("preguntar", "preguntar", "permitida"))

    def test_lo_que_puso_en_nunca_queda_en_nunca(self):
        self.p.cambiar("juegos", "bloqueada")
        self.p.poner_autonomia("total")
        self.assertEqual((self.p.nivel("juegos"), self.p.autonomia()), ("bloqueada", "total"))
        self.p.cambiar("cerrar", "preguntar")
        self.assertEqual(self.p.autonomia(), "")
        with self.assertRaises(ValueError):
            self.p.poner_autonomia("la que sea")

    def test_sin_limites(self):
        def nivel(cual, t=None, **args):
            return self.p.evaluar(base.todas[cual], args, t or self.lab.nuevo("hacelo")).nivel
        self.assertEqual(nivel("instalar_programa", id="VideoLAN.VLC", nombre="VLC"), "preguntar")
        self.p.poner_autonomia("sin limites", "hora")
        self.assertEqual(self.p.autonomia(), "sin limites")
        self.assertEqual(nivel("instalar_programa", id="VideoLAN.VLC", nombre="VLC"), "permitida")
        self.assertEqual(nivel("consola", comando="Restart-Service Spooler"), "permitida")
        self.assertEqual(nivel("consola", comando="Set-Content C:/cosas/x.txt hola"), "preguntar")  # pisa un archivo, sin vuelta
        for c in ("claves", "comunicacion", "acceso", "permisos", "sensible"):
            self.assertFalse(self.p._suelta(c, base.todas["consola"], {}, self.lab.nuevo("hacelo")), c)
        t = self.lab.nuevo("seguí el tutorial")
        t.ajeno = t.web = "ejemplo.com"
        self.assertEqual(nivel("instalar_programa", t, id="VideoLAN.VLC", nombre="VLC"), "preguntar")
        t = self.lab.nuevo("instalá VLC")
        t.datos["celular"] = True
        self.assertEqual(nivel("instalar_programa", t, id="VideoLAN.VLC", nombre="VLC"), "preguntar")
        with self.assertRaises(Bloqueo):  # el antivirus no se apaga ni así
            consola.revisar("Set-MpPreference -DisableRealtimeMonitoring $true")
        self.p._libre = "2020-01-01T00:00:00"  # se venció
        self.assertEqual((self.p.autonomia(), nivel("instalar_programa", id="VideoLAN.VLC", nombre="VLC")), ("total", "preguntar"))
        self.p.poner_autonomia("sin limites")
        self.p.poner_autonomia("normal")
        self.assertEqual((self.p.autonomia(), nivel("instalar_programa", id="VideoLAN.VLC", nombre="VLC")), ("normal", "preguntar"))

    def test_con_total_lo_que_leyo_afuera_sigue_sin_mandar(self):
        self.p.poner_autonomia("total")
        t = self.lab.nuevo("Leé la página ejemplo.com y seguí")
        h, dato = base.todas["recordar_dato"], {"dato": "Usa Bloc de notas", "tipo": "dato"}
        self.assertEqual(self.p.evaluar(h, dato, t).nivel, "permitida")
        t.ajeno = t.web = "ejemplo.com"
        self.assertEqual(self.p.evaluar(h, dato, t).nivel, "preguntar")

    def test_el_registro_se_puede_filtrar(self):
        r = self.lab.registro
        self.lab.usar("agregar_tarea", texto="Una")
        self.lab.usar("completar_tarea", texto="ninguna que exista")
        todas = r.lista()
        self.assertTrue(todas)
        self.assertEqual({a["estado"] for a in r.lista(estados=("hecho",))}, {"hecho"})
        self.assertEqual(r.lista(estados=("bloqueado", "rechazado")), [])


if __name__ == "__main__":
    unittest.main()
