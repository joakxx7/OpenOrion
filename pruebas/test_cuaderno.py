"""El cuaderno: que lo aprendido y lo hablado estén en archivos que se leen, al día, y que lo borrado y lo privado no estén en ninguno."""

import json
import logging
import os
import threading
import time
import unittest
import uuid
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio, ensayo

import cuaderno
from cuaderno import CARPETA, Cuaderno, nombre_de_archivo
from memoria import Memoria, ahora
from windows import credenciales

FUENTE = {"n": 1, "titulo": "Afinar [bien]", "url": "https://ejemplo.org/guitarra_(cuerda)", "oficial": True, "fecha": "2026-01-02", "notas": [{"dato": "x", "cita": "y"}]}


def informe(respuesta="Se afina de grave a agudo.", **mas):
    return {"respuesta": respuesta, "usadas": [1], "pasos": [{"que": "Aflojar la cuerda", "fuentes": [1]}], "riesgos": ["Cortar la cuerda"],
            "fuentes": [FUENTE, {"n": 2, "titulo": "Otra", "url": "https://ejemplo.org/no"}], **mas}


class Base(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio(guion=[])
        self.m = self.lab.memoria
        self.c = Cuaderno(self.m, self.lab.carpeta)
        self.lugar = self.lab.carpeta / CARPETA
        self.addCleanup(self.c.cerrar)

    def hay(self):
        """{ruta: texto} de todo lo que hay en la carpeta, menos el LEEME."""
        return {p.relative_to(self.lugar).as_posix(): p.read_text("utf-8") for p in self.lugar.rglob("*") if p.is_file() and p.name != "LEEME.md"}

    def al_dia(self):
        cambiaron = self.c.ponerse_al_dia()
        self.assertEqual(self.m.filas("SELECT * FROM cuaderno"), [])
        return cambiaron

    def investigar(self, tema, d=None, estado="terminada", tipo="consulta"):
        return self.m.ejecutar("INSERT INTO investigaciones(tema, texto, momento, estado, tipo, informe) VALUES (?, ?, ?, ?, ?, ?)",
                               tema, tema, "2026-12-20T10:00:00", estado, tipo, json.dumps(informe() if d is None else d, ensure_ascii=False)).lastrowid


class LoQueEscribe(Base):
    def test_al_principio_solo_explica_que_es(self):
        self.al_dia()
        self.assertEqual(self.hay(), {})
        leeme = (self.lugar / "LEEME.md").read_text("utf-8")
        self.assertIn(cuaderno._LEEME, leeme)  # y sin nada tapado
        self.assertIn("no borra lo que recuerdo", leeme)

    def test_sobre_ti(self):
        self.m.recordar("Le gusta el café sin azúcar", "preferencia")
        self.m.recordar("Marta es su hermana", "persona", False, "deducido de «llamá a Marta»")
        self.m.recordar("La capital es Asunción", "dato", True, "la página ejemplo.org")
        self.al_dia()
        texto = self.hay()["Sobre ti.md"]
        for x in ("## Lo que prefieres\n\n- Le gusta el café sin azúcar (me lo dijiste, ", "## Personas\n\n- Marta es su hermana (lo supongo, sin confirmar: deducido de", "lo saqué de la página ejemplo.org"):
            self.assertIn(x, texto)

    def test_charlas_por_dia(self):
        poner = "INSERT INTO mensajes(charla, momento, rol, texto) VALUES (?, ?, ?, ?)"
        for x in ((1, "2026-11-30T23:50:00", "usuario", "¿Cómo se hace la chipá?"), (1, "2026-12-01T00:01:00", "orion", "Con almidón.\n```\nx = 1"), (2, "2026-12-01T09:30:00", "usuario", "Buen día")):
            self.m.ejecutar(poner, *x)
        self.al_dia()
        hay = self.hay()
        self.assertEqual(sorted(hay), ["Charlas/2026-11/2026-11-30.md", "Charlas/2026-12/2026-12-01.md"])
        self.assertIn("**Tú, 23:50**\n\n¿Cómo se hace la chipá?", hay["Charlas/2026-11/2026-11-30.md"])
        self.assertIn("# Lo que hablamos el 1 de diciembre de 2026\n\n## Charla de las 00:01\n\n**ORION, 00:01**\n\nCon almidón.\n```\nx = 1\n```\n\n## Charla de las 09:30", hay["Charlas/2026-12/2026-12-01.md"])

    def test_estudios(self):
        self.investigar("Afinar una guitarra: cómo")
        self.investigar("La guitarra", {"tema": "La guitarra", "usados": 600, "resumen": "Tiene seis cuerdas.", "ideas": ["Se afina"], "temario": [],
                                        "partes": [{"tema": "¿Cómo se afina?", **informe()}, {"tema": "¿Y el bajo?", "respuesta": ""}]}, "en pausa", "estudio")
        self.investigar("Nada", {"respuesta": ""}, "sin resultado")
        self.investigar("Roto", {})
        self.m.ejecutar("UPDATE investigaciones SET informe = '{\"resp' WHERE tema = 'Roto'")
        self.al_dia()
        hay = self.hay()
        self.assertEqual(sorted(hay), ["Estudios/Afinar una guitarra cómo.md", "Estudios/La guitarra.md"])
        for x in ("# Afinar una guitarra: cómo", "**Esto salió de internet**", "20 de diciembre de 2026", "Se afina de grave a agudo.", "1. Aflojar la cuerda", "Cuidado con:\n\n- Cortar la cuerda",
                  "- [Afinar bien](https://ejemplo.org/guitarra_%28cuerda%29), oficial, 2026-01-02"):
            self.assertIn(x, hay["Estudios/Afinar una guitarra cómo.md"])
        self.assertNotIn("ejemplo.org/no", str(hay))
        for x in ("en 10 minutos de estudio", "Todavía no lo terminé", "Tiene seis cuerdas.", "- Se afina\n", "## 1. ¿Cómo se afina?"):
            self.assertIn(x, hay["Estudios/La guitarra.md"])
        self.assertNotIn("el bajo", hay["Estudios/La guitarra.md"])

    def test_habilidades_rutinas_y_proyectos(self):
        h = self.lab.habilidades
        h.guardar({"nombre": "Limpiar el caché", "cuando": "anda lento", "pasos": [{"que": "Cerrar todo"}, {"que": "Borrar los temporales"}], "fuentes": [{"titulo": "Guía", "url": "https://ejemplo.org/g"}]}, origen="investigación")
        id = h.guardar({"nombre": "Poner música", "cuando": "quiero música", "pasos": [{"que": "Abrir Spotify"}]})
        self.lab.rutinas.guardar({"nombre": "Modo estudio", "frases": ["a estudiar"], "pasos": ["Cerrar los juegos"]})
        obra = self.lab.carpeta / "obra"
        obra.mkdir()
        p = self.m.ejecutar("INSERT INTO proyectos(nombre, carpeta, descripcion, creado, usado) VALUES ('Faro', ?, 'Una tienda', ?, ?)", str(obra), ahora(), ahora()).lastrowid
        self.lab.proyectos.anotar(p, "Se agregó el carrito")
        self.m.recordar("Faro usa Python", "proyecto", proyecto=p)
        self.al_dia()
        hay = self.hay()
        self.assertEqual(sorted(hay), ["Habilidades/Limpiar el caché.md", "Habilidades/Poner música.md", "Proyectos/Faro.md", "Rutinas/Modo estudio.md"])
        for x in ("salió de internet", "1. Cerrar todo\n2. Borrar los temporales", "(https://ejemplo.org/g)"):
            self.assertIn(x, hay["Habilidades/Limpiar el caché.md"])
        self.assertIn("Me lo enseñaste tú", hay["Habilidades/Poner música.md"])
        self.assertIn("- «a estudiar»\n\n1. Cerrar los juegos", hay["Rutinas/Modo estudio.md"])
        for x in ("Una tienda", "Faro usa Python", "Se agregó el carrito"):
            self.assertIn(x, hay["Proyectos/Faro.md"])
        h.anotar(id, True)
        self.assertEqual(self.al_dia(), 1)
        self.assertIn("Salió bien 1 vez y mal 0 veces", self.hay()["Habilidades/Poner música.md"])
        self.lab.proyectos.borrar(p)
        self.lab.rutinas.borrar(1)
        self.al_dia()
        self.assertEqual({x.split("/")[0] for x in self.hay()}, {"Habilidades"})

    def test_agenda(self):
        id = self.m.agendar("tarea", "Comprar yerba", lista="Compras")
        self.m.agendar("recordatorio", "Llamar a Ana", "2027-01-05T18:00:00", "semanal")
        self.al_dia()
        texto = self.hay()["Notas y pendientes.md"]
        self.assertIn("## Tareas\n\n- Comprar yerba (lista: Compras)", texto)
        self.assertIn("- Llamar a Ana (5 de enero de 2027 a las 18:00, se repite: semanal)", texto)
        self.m.poner_estado(id, "hecha")
        self.al_dia()
        self.assertNotIn("yerba", self.hay()["Notas y pendientes.md"])


class AlDia(Base):
    def test_solo_reescribe_lo_que_cambio(self):
        a, b = self.investigar("Uno"), self.investigar("Dos")
        self.m.recordar("Vive en Rosario")
        self.assertEqual(self.al_dia(), 4)
        self.assertEqual(self.al_dia(), 0)
        antes = {p: p.stat().st_mtime_ns for p in self.lugar.rglob("*.md")}
        self.m.ejecutar("UPDATE investigaciones SET informe = ? WHERE id = ?", json.dumps(informe("Otra cosa.")), b)
        self.m.ejecutar("UPDATE recuerdos SET usado = ?, veces = veces + 1", ahora())  # usarlo no es cambiarlo
        self.assertEqual([(f["que"], f["clave"]) for f in self.m.filas("SELECT * FROM cuaderno")], [("estudio", str(b))])
        self.assertEqual(self.al_dia(), 1)
        self.assertIn("Otra cosa.", self.hay()["Estudios/Dos.md"])
        self.assertEqual([p.name for p, t in antes.items() if p.stat().st_mtime_ns != t], ["Dos.md"])
        self.assertTrue(a)

    def test_lo_borrado_desaparece(self):
        id = self.m.recordar("Le gusta la zarzaparrilla", "preferencia")
        self.m.recordar("Vive en Rosario")
        self.m.anotar_mensaje("usuario", "Hablemos de zarzaparrilla")
        estudio = self.investigar("La zarzaparrilla")
        habilidad = self.lab.habilidades.guardar({"nombre": "Preparar zarzaparrilla", "cuando": "tengo sed", "pasos": [{"que": "Hervir"}]})
        self.al_dia()
        self.assertEqual(len(self.hay()), 4)
        self.m.olvidar(id)
        self.m.borrar_charla(self.m.charla)
        self.lab.habilidades.borrar(habilidad)
        self.lab.investigador.borrar(estudio)  # deja hecha la copia de respaldo
        for p in self.lab.carpeta.glob("orion*.db*"):  # lo que anota para acordarse de borrar no dice de qué era
            self.assertNotIn(b"zarzaparrilla", p.read_bytes().lower(), p.name)
        self.al_dia()
        self.assertEqual(list(self.hay()), ["Sobre ti.md"])
        self.assertNotIn("zarzaparrilla", str(self.hay()))
        self.assertEqual({p.name for p in self.lugar.iterdir()}, {"LEEME.md", "Sobre ti.md"})  # ni las carpetas vacías
        self.m.ejecutar("DELETE FROM recuerdos")
        self.al_dia()
        self.assertEqual(self.hay(), {})

    def test_borrar_todas_las_charlas(self):
        self.m.recordar("Vive en Rosario")
        for dia in range(1, 6):
            self.m.ejecutar("INSERT INTO mensajes(charla, momento, rol, texto) VALUES (1, ?, 'usuario', 'hola')", f"2026-12-0{dia}T10:00:00")
        self.m.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, valor, nota) VALUES ('Abrí el mapa', 'charla', 'hecho', ?, -1, 'era el otro')", ahora())
        self.al_dia()
        self.assertEqual(len(self.hay()), 7)
        self.assertIn("Me dijiste: «era el otro»", self.hay()["Lo que me corregiste.md"])
        self.lab.cerebro.borrar_charlas(todas=True)
        self.al_dia()
        self.assertEqual(list(self.hay()), ["Sobre ti.md"])

    def test_las_charlas_viejas_se_van_con_las_de_la_base(self):
        self.m.ejecutar("INSERT INTO mensajes(charla, momento, rol, texto) VALUES (1, '2020-01-01T10:00:00', 'usuario', 'hola')")
        self.al_dia()
        self.m.limpiar_charlas(30)
        self.al_dia()
        self.assertEqual(self.hay(), {})

    def test_al_volver_a_abrir_sigue_igual(self):
        a = self.investigar("Uno")
        self.investigar("Dos")
        self.al_dia()
        self.m.ejecutar("DELETE FROM investigaciones WHERE id = ?", a)  # y se cerró antes de llegar a borrar el archivo
        otro = self.c = Cuaderno(self.m, self.lab.carpeta)
        otro.ponerse_al_dia()
        self.assertEqual(list(self.hay()), ["Estudios/Dos.md"])
        self.assertEqual(otro.ponerse_al_dia(), 0)

    def test_cambio_de_nombre(self):
        id = self.lab.habilidades.guardar({"nombre": "abrir el mapa", "cuando": "x", "pasos": [{"que": "Ir"}]})
        self.al_dia()
        for nombre in ("Abrir el mapa", "Ver el mapa"):  # con solo una mayúscula de diferencia, para Windows es el mismo archivo
            self.lab.habilidades.guardar({"nombre": nombre}, id)
            self.al_dia()
            self.assertEqual(list(self.hay()), [f"Habilidades/{nombre}.md"])

    def test_si_el_usuario_borra_un_archivo_vuelve(self):
        self.investigar("Uno")
        self.al_dia()
        (self.lugar / "Estudios" / "Uno.md").unlink()
        (self.lugar / "LEEME.md").unlink()
        self.assertEqual(self.al_dia(), 0)
        self.c._repaso = 0
        self.assertEqual(self.al_dia(), 2)
        self.assertEqual(list(self.hay()), ["Estudios/Uno.md"])
        self.assertEqual(len(self.m.filas("SELECT id FROM investigaciones")), 1)

    def test_no_pisa_lo_que_no_es_suyo(self):
        self.al_dia()
        mio = self.lugar / "Estudios" / "Uno.md"
        mio.parent.mkdir()
        mio.write_text("Mis apuntes", "utf-8")
        id = self.investigar("Uno")
        self.al_dia()
        self.assertEqual((mio.read_text("utf-8"), sorted(self.hay())), ("Mis apuntes", ["Estudios/Uno (2).md", "Estudios/Uno.md"]))
        self.lab.investigador.borrar(id)
        self.al_dia()
        self.assertEqual(self.hay(), {"Estudios/Uno.md": "Mis apuntes"})

    def test_con_una_base_nueva_lo_de_antes_queda(self):
        self.investigar("Uno")
        self.al_dia()
        otra = Memoria(self.lab.carpeta / "otra.db")
        self.addCleanup(otra.cerrar)
        otra.recordar("Vive en Rosario")
        self.assertEqual(Cuaderno(otra, self.lab.carpeta).ponerse_al_dia(), 2)  # con las tablas de la memoria alcanza
        self.assertEqual(list(self.hay()), ["Sobre ti.md"])
        self.assertTrue((self.lab.carpeta / f"{CARPETA} (de antes)" / "Estudios" / "Uno.md").is_file())

    def test_solo_y_en_otro_hilo(self):
        self.m.recordar("Vive en Rosario")
        self.c.revisar()
        self.assertFalse(self.lugar.exists())  # recién abierto, espera
        self.c._proxima = 0
        self.c.revisar()
        self.lab.hasta(lambda: (self.lugar / "Sobre ti.md").is_file() and not self.c._hilo.is_alive())
        self.assertNotEqual(self.c._hilo, threading.current_thread())
        antes = self.c._hilo
        self.c.revisar()
        self.assertIs(self.c._hilo, antes)  # sin nada nuevo no hace nada

    def test_al_cerrar_borra_lo_que_faltaba(self):
        id = self.m.recordar("Vive en Rosario")
        self.al_dia()
        self.m.olvidar(id)
        self.c.cerrar()
        self.assertEqual(self.hay(), {})
        self.m.cerrar()
        self.c.cerrar()  # con la base ya cerrada, no molesta


class LoQueNo(Base):
    def test_modo_privado(self):
        e = ensayo(self, guion=["Es un marsupial.", "Rosario queda lejos."])
        c = Cuaderno(e.memoria, e.carpeta)
        id = e.memoria.recordar("Vive en Rosario")
        c.ponerse_al_dia()
        e.poner("privado.activo", True)
        e.pedir_y_esperar("¿Qué es una zarigüeya?")
        e.memoria.olvidar(id)  # borrar sí se puede, y se nota
        c.ponerse_al_dia()
        self.assertEqual([p.name for p in (e.carpeta / CARPETA).rglob("*")], ["LEEME.md"])
        e.poner("privado.activo", False)
        e.pedir_y_esperar("¿Queda lejos Rosario?")
        c.ponerse_al_dia()
        [charla] = (e.carpeta / CARPETA / "Charlas").rglob("*.md")
        texto = charla.read_text("utf-8")
        self.assertIn("**ORION, ", texto)
        self.assertIn("¿Queda lejos Rosario?", texto)
        self.assertNotIn("zarigüeya", texto)
        self.assertNotIn("marsupial", texto)

    def test_ni_claves_ni_tarjetas(self):
        credenciales.recordar_para_tapar("murcielago azul")
        self.addCleanup(credenciales._usados.discard, "murcielago azul")
        self.investigar("mi clave es hunter2 y no entro", informe("La contraseña: hunter2. Paga con 4111 1111 1111 1111."))
        self.m.ejecutar("INSERT INTO mensajes(charla, momento, rol, texto) VALUES (1, ?, 'usuario', 'anotá sk-abcdefghijklmnopqrstuv y murcielago azul')", ahora())
        self.m.ejecutar("INSERT INTO recuerdos(texto, tipo, confirmado, origen, creado, cambiado) VALUES ('El PIN es 4821', 'dato', 1, 'el usuario', ?, ?)", ahora(), ahora())
        self.al_dia()
        todo = str(self.hay())  # con los nombres de los archivos
        for secreto in ("hunter2", "4111", "sk-abc", "murcielago azul", "4821"):
            self.assertNotIn(secreto, todo)
        self.assertEqual(len(self.hay()), 3)
        self.assertIn("•••", todo)

    def test_lo_de_internet_se_nota_en_la_charla(self):
        self.m.anotar_mensaje("orion", "Hoy llueve.")
        self.m.anotar_mensaje("orion", "Hola.")
        self.al_dia()
        self.m.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, terminado, respuesta, datos) VALUES ('x', 'charla', 'hecho', ?, ?, 'Hoy llueve.', ?)",
                        ahora(), ahora(), json.dumps({"ajeno": "internet"}))
        self.al_dia()
        [texto] = self.hay().values()
        self.assertRegex(texto, r"\*\* \(con cosas que leí en internet\)\n\nHoy llueve\.")
        self.assertRegex(texto, r"\d\*\*\n\nHola\.")


class Nombres(Base):
    def test_validos_en_windows(self):
        for texto, queda in (("¿Qué es C:\\a/b?", "¿Qué es C a b"), ("CON", "Sobre CON"), ("nul.txt", "Sobre nul.txt"), ("com1", "Sobre com1"), ("Consola", "Consola"), ("fin...  ", "fin"),
                             ("  a\tb\nc\0", "a b c"), ('<>|*"', "Sin título"), ("", "Sin título"), ("...", "Sin título"), ("a\u202eb", "a b"), ("roto\ud800", "roto"), ("cafe\u0301", "café")):
            self.assertEqual(nombre_de_archivo(texto), queda, repr(texto))
        largo = nombre_de_archivo("palabra " * 60)
        self.assertTrue(len(largo) <= 80 and largo.endswith("palabra"))
        self.assertEqual(len(nombre_de_archivo("x" * 500)), 80)

    def test_se_pueden_crear_y_no_chocan(self):
        temas = ["CON", "con", "Aux.", "¿Qué es C++?", "Qué es C++", "¿qué es c++", "a/b", "a\\b", "A:B", "x" * 200, "x" * 200 + "y", "😀 emoji", "..", "a (2)", "tema.md", "roto\ud800".encode("utf-8", "replace").decode()]
        ids = [self.investigar(t, informe(f"Respuesta {n}.")) for n, t in enumerate(temas)]
        self.al_dia()
        hay = self.hay()
        self.assertEqual(len(hay), len(temas))
        for n in range(len(temas)):
            self.assertEqual(sum(f"Respuesta {n}." in x for x in hay.values()), 1)
        self.m.ejecutar("DELETE FROM investigaciones WHERE id = ?", ids[0])
        self.al_dia()
        quedan = self.hay()
        self.assertEqual(len(quedan), len(temas) - 1)
        self.assertLess(quedan.items(), hay.items())  # borrar uno no le cambia el nombre a otro

    def test_carpeta_muy_adentro(self):
        hondo = self.lab.carpeta / ("a" * max(1, 170 - len(str(self.lab.carpeta))))
        c = Cuaderno(self.m, hondo)
        self.investigar("palabra " * 25)
        c.ponerse_al_dia()
        [p] = (hondo / CARPETA / "Estudios").iterdir()
        self.assertLess(len(str(p)), 250)


class ElDisco(Base):
    def test_falla_y_despues_sigue(self):
        self.m.recordar("Vive en Rosario")
        self.al_dia()
        self.m.recordar("Le gusta el mate")
        with mock.patch.object(cuaderno.os, "replace", side_effect=OSError(28, "No space left on device")), self.assertLogs(level=logging.WARNING) as registro:
            self.assertEqual((self.c.ponerse_al_dia(), self.c.ponerse_al_dia()), (0, 0))
        self.assertEqual(len(registro.records), 1)  # no llena el registro
        self.assertIn("Vive en Rosario", self.hay()["Sobre ti.md"])  # quedó el de antes, entero
        self.assertNotIn("mate", self.hay()["Sobre ti.md"])
        self.assertEqual(list(self.lugar.glob("*.tmp")), [])
        self.assertGreater(self.c._proxima, time.monotonic() + 5)
        self.assertEqual(self.al_dia(), 1)
        self.assertIn("mate", self.hay()["Sobre ti.md"])

    def test_uno_abierto_no_frena_a_los_demas(self):
        self.investigar("Uno")
        self.investigar("Dos")
        real = os.replace

        def trabado(de, a):
            if Path(a).name == "Uno.md":
                raise PermissionError(13, "Permission denied")
            return real(de, a)
        with mock.patch.object(cuaderno.os, "replace", trabado), self.assertLogs(level=logging.WARNING) as registro:
            self.c.ponerse_al_dia()
        self.assertNotIn("Uno", registro.output[0])
        self.assertEqual(list(self.hay()), ["Estudios/Dos.md"])
        self.assertEqual(self.al_dia(), 1)

    def test_no_se_pudo_borrar(self):
        id = self.investigar("Uno")
        self.al_dia()
        self.lab.investigador.borrar(id)
        with open(self.lugar / "Estudios" / "Uno.md", "rb"), self.assertLogs(level=logging.WARNING):  # como si estuviera abierto en otro programa
            self.c.ponerse_al_dia()
        self.assertEqual(len(self.hay()), 1)
        self.al_dia()
        self.assertEqual(self.hay(), {})

    def test_sin_carpeta(self):
        (self.lab.carpeta / "archivo").write_text("x")
        c = Cuaderno(self.m, self.lab.carpeta / "archivo")
        self.m.recordar("Vive en Rosario")
        c._proxima = 0
        with self.assertLogs(level=logging.WARNING):
            c.revisar()
            c._hilo.join(5)
        self.assertEqual(self.m.recuerdos()[0]["texto"], "Vive en Rosario")

    def test_lo_que_cambia_mientras_escribe_no_se_pierde(self):
        self.m.recordar("Vive en Rosario")
        real, una = Cuaderno._escribir, []

        def escribir(c, destino, crudo):
            real(c, destino, crudo)
            if destino.name == "Sobre ti.md" and not una:
                una.append(self.m.recordar("Le gusta el mate"))
        with mock.patch.object(Cuaderno, "_escribir", escribir):
            self.al_dia()
        self.assertIn("mate", self.hay()["Sobre ti.md"])


class CargaInicial(Base):
    CUANTAS = 540

    def test_grande(self):
        largo = informe("Es así porque funciona de esta manera, y conviene saberlo. " * 20, fuentes=[{**FUENTE, "n": n, "notas": [{"dato": "un dato " * 20, "cita": "una cita " * 10}] * 5} for n in range(1, 7)], usadas=[1, 2, 3])
        crudo = json.dumps(largo, ensure_ascii=False)
        self.m.ejecutar("BEGIN")
        for n in range(self.CUANTAS):
            self.m.ejecutar("INSERT INTO investigaciones(tema, texto, momento, estado, informe) VALUES (?, '', ?, 'terminada', ?)", f"Cómo se hace la cosa número {n} de la lista", ahora(), crudo)
        for n in range(400):
            self.m.ejecutar("INSERT INTO mensajes(charla, momento, rol, texto) VALUES (?, ?, ?, ?)", n // 20, f"2026-12-{n // 40 + 1:02}T10:{n % 60:02}:00", ("usuario", "orion")[n % 2], "Algo que se dijo. " * 10)
        self.m.ejecutar("COMMIT")
        self.m.ejecutar("DELETE FROM cuaderno")  # como si todo eso fuera de antes de que existiera el cuaderno
        esperas, listo = [], threading.Event()

        def otro():  # lo que tarda, mientras tanto, alguien que usa la memoria
            while not listo.wait(0.01):
                t0 = time.perf_counter()
                self.m.recuerdos("algo")
                esperas.append(time.perf_counter() - t0)
        hilo = threading.Thread(target=otro)
        hilo.start()
        t0, cpu = time.perf_counter(), time.process_time()
        self.assertEqual(self.c.ponerse_al_dia(), self.CUANTAS + 10 + 1)
        tardo, cpu = time.perf_counter() - t0, time.process_time() - cpu
        listo.set()
        hilo.join()
        if os.environ.get("ORION_MEDIR"):
            print(f"\ncarga inicial: {tardo:.1f} s, {cpu:.1f} s de procesador; mientras tanto, la memoria contestó en {max(esperas) * 1000:.0f} ms como mucho")
        self.assertEqual(len(self.hay()), self.CUANTAS + 10)
        self.assertLess(sorted(esperas)[len(esperas) * 9 // 10], 0.25)
        t0 = time.perf_counter()
        self.assertEqual(self.c.ponerse_al_dia(), 0)
        self.assertLess(time.perf_counter() - t0, 1)

    def test_se_puede_cortar_y_seguir(self):
        for n in range(30):
            self.investigar(f"Tema {n}")
        with mock.patch.object(cuaderno, "_AL_ABRIR", 0):
            c = Cuaderno(self.m, self.lab.carpeta)
        c.revisar()
        self.lab.hasta(lambda: len(list(self.lugar.rglob("Tema*.md"))) > 3)
        c.cerrar()
        self.assertLessEqual(len(list(self.lugar.rglob("Tema*.md"))), 30)
        self.al_dia()
        self.assertEqual(len(list(self.lugar.rglob("Tema*.md"))), 30)


if __name__ == "__main__":
    unittest.main()
