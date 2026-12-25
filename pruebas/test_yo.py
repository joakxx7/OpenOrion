"""Lo que ORION sabe de sí mismo, cómo se cierra y se muda, y lo que contestó mal la primera mañana de uso de verdad."""

import _winapi
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from comun import CASA, Laboratorio, usa  # va primero: prepara la carpeta de los datos
import lugares
import mudanza
from cerebro import ordenes
from cerebro.decision import le_hablan, modo, otro_idioma, por_sonido, pregunto, que_siga, rapida, saludo, solo_cerrar
from cerebro.ejecutor import Hecho
from cerebro.trabajos import Trabajo
from cerebro.verificacion import Dicho, da_por_hecho, en_primera, inventa, se_niega
from herramientas import programas, yo
from laboratorio.escenario import Ensayo
from voz import separar_nombre
from windows import abrir, equipo


def herramienta_de(dicho):
    return (rapida(dicho) or ("",))[0]


class AlInstante(unittest.TestCase):
    """Lo que no hace falta que piense el modelo, que además se lo inventaba."""

    def test_sobre_si_mismo(self):
        for dicho, que in (("Te pregunto, ¿qué modelo de I estás utilizando?", "modelo"), ("¿Qué IA usás?", "modelo"), ("orion, qué modelo sos", "modelo"), ("¿Qué versión tenés?", "version"),
                           ("¿Dónde estás instalado?", "donde"), ("donde te encuentras ubicado en mi pc", "donde"), ("¿Cuánto pesas más o menos en mi disco local?", "peso"),
                           ("¿Cuánto espacio ocupás en el disco?", "peso"), ("¿Cuánto consumís de placa?", "consumo"), ("¿Qué podés hacer?", "funciones"), ("¿Qué límites tenés?", "limites"),
                           ("te pregunto, ¿cómo hago para quitarte todas las limitaciones que contienes?", "limites"),
                           ("¿Quién te creó?", "autor"), ("orion, quién te hizo?", "autor"), ("¿Quién es tu creador?", "autor"), ("¿Quién creó a Orión?", "autor"), ("¿Qué es Jx7?", "autor")):
            self.assertEqual(rapida(dicho), ("ver_orion", {"que": que}), dicho)
        self.assertEqual(rapida("muestrame donde estas ubicado en mi pc"), ("ver_orion", {"que": "donde", "mostrar": True}))
        for otra in ("¿Qué versión de Chrome tengo?", "¿Dónde está mi carpeta de fotos?", "¿Cuánto pesa mi carpeta de descargas?", "¿Qué puedo hacer hoy?", "¿Cuánto consume la heladera?"):
            self.assertNotEqual(herramienta_de(otra), "ver_orion", otra)

    def test_gracias_y_chau(self):
        for dicho in ("Gracias.", "gracias orion", "Ok, muchas gracias", "Dale, gracias por todo", "¡Perfecto, gracias!"):
            self.assertEqual(rapida(dicho), (None, "De nada."), dicho)
        for dicho in ("Chau", "Bueno, nos vemos", "Gracias, hasta mañana", "chau chau"):
            self.assertEqual(rapida(dicho), (None, "Hasta luego."), dicho)
        for dicho in ("Gracias, ahora abrí Spotify", "Decile gracias a mi mamá", "Buenas noches"):
            self.assertNotIn((rapida(dicho) or ("", ""))[1], ("De nada.", "Hasta luego."), dicho)

    def test_cerrarse(self):
        for dicho in ("bueno cierrate", "Cerrate", "apagate por favor", "cerrá orion", "ORION, cerrate", "¿podés cerrarte?", "quiero que te cierres"):
            self.assertEqual(rapida(dicho), ("cerrar_orion", {}), dicho)
        for dicho in ("Reiniciate", "reiniciá orion", "podés reiniciarte?"):
            self.assertEqual(rapida(dicho), ("cerrar_orion", {"reiniciar": True}), dicho)
        for dicho in ("Cerrá Discord", "Apagá la PC", "Cerrá todo", "Reiniciá la PC", "Cerrá la ventana", "Apagá la luz"):
            self.assertNotEqual(herramienta_de(dicho), "cerrar_orion", dicho)

    def test_estudiar_un_rato(self):
        self.assertEqual(rapida("estudia y busca durante 7 horas informacion sobre ciberseguridad, programacion, hacking, lenguajes de programacion, y mas aprende todo eso"),
                         ("estudiar", {"tema": "ciberseguridad, programacion, hacking, lenguajes de programacion", "minutos": 420}))
        for dicho, tema, minutos in (("Estudiá historia argentina durante media hora", "historia argentina", 30), ("Orion, aprendé sobre redes por una hora y media", "redes", 90),
                                     ("Investigá Unreal Engine por 40 minutos, por favor", "Unreal Engine", 40), ("Quiero que estudies C++ durante las próximas 2 horas", "C++", 120),
                                     ("estudiá durante 90 horas matemática", "matemática", 5400), ("estudiá durante 900 horas matemática", "matemática", 10080)):
            self.assertEqual(rapida(dicho), ("estudiar", {"tema": tema, "minutos": minutos}), dicho)
        # Si además pide otra cosa, o no hay tema, lo piensa el modelo.
        for dicho in ("Estudiá redes durante una hora y dejame un informe en el escritorio", "Estudiá durante dos horas", "Poné música durante dos horas", "¿Cuánto estudio por 2 horas?"):
            self.assertNotEqual(herramienta_de(dicho), "estudiar", dicho)

    def test_el_escritorio(self):
        for dicho in ("ve al escritorio", "Andá al escritorio", "mostrame el escritorio", "minimizá todo", "minimiza todas las ventanas"):
            self.assertEqual(rapida(dicho), ("acomodar_ventana", {"ventana": "todas", "accion": "minimizar"}), dicho)
        self.assertEqual(rapida("restaurá todas las ventanas"), ("acomodar_ventana", {"ventana": "todas", "accion": "restaurar"}))
        self.assertNotEqual((rapida("ordená mi escritorio") or ("", {}))[1], {"ventana": "todas", "accion": "minimizar"})

    def test_que_siga(self):
        self.assertTrue(que_siga("sigue viendo") and que_siga("Seguí con lo que estabas haciendo"))
        self.assertFalse(que_siga("seguí a esa persona") or que_siga("¿sigue lloviendo?"))


class SinVueltas(unittest.TestCase):
    """Ni muletillas ni un «no puedo» sin haber probado."""

    def test_no_puedo(self):
        for frase in ("No puedo instalar modelos.", "Lo siento, no me es posible.", "No tengo la capacidad de hacer eso.", "Como asistente, no estoy diseñado para eso.",
                      "No tengo un nombre de modelo específico."):
            self.assertTrue(se_niega(frase), frase)
        for frase in ("No puedo quejarme.", "No encontré el archivo.", "Ya no hace falta.", "No tengo tareas anotadas."):
            self.assertFalse(se_niega(frase), frase)

    def test_no_nombra_sus_herramientas(self):
        for dicho, queda in (("Puedo con `crear_herramienta` o **mirar** antes.", "Puedo con «programar una herramienta nueva» o mirar antes."),
                             ("Está en mi_archivo_nuevo.txt, _creo_.", "Está en mi_archivo_nuevo.txt, creo.")):
            d = Dicho(Trabajo("hola"))
            d.agregar(dicho)
            d.cortar()
            self.assertEqual(d.texto, queda)

    def test_ofrecer_no_es_prometer(self):
        for frase in ("Sí, puedo: dime cuál quieres y lo busco.", "Decime cuál y la instalo.", "Cuando me digas, lo cierro."):
            self.assertFalse(da_por_hecho(frase), frase)
        for frase in ("Ya lo busco.", "Lo subí, decime si está bien.", "Ahora lo cierro."):
            self.assertTrue(da_por_hecho(frase), frase)


class ConEnsayo(unittest.TestCase):
    def ensayo(self, *guion, respuesta="si"):
        e = Ensayo(CASA / uuid.uuid4().hex[:8], respuesta, guion=guion)
        self.addCleanup(e.__exit__)
        return e

    def bien(self, e, herramienta, /, **args):
        h = e.usar(herramienta, **args)
        self.assertTrue(h.ok, h.texto)
        return h


class LoDeLaManana(ConEnsayo):
    def test_la_muletilla_no_se_dice(self):
        e = self.ensayo("¡Te entiendo! Pero ese es Neptuno.", "Jaja, claro que sí. ¡Es el azul!", "Entendido.", "Claro que hay lugar.")
        self.assertEqual(e.decir("¿Cuál es el planeta más lejano?").respuesta, "Ese es Neptuno.")
        self.assertEqual(e.decir("¿Cuál es el color del cielo?").respuesta, "¡Es el azul!")
        self.assertEqual(e.modelo.pedidos[-1].mensajes[-2].texto, "Ese es Neptuno.")  # tampoco queda a la vista, para que no la repita
        self.assertEqual(e.decir("Te cuento que hoy no voy a la facultad").respuesta, "Entendido.")  # no había otra cosa: vale
        self.assertEqual(e.decir("¿Entra una mesa de dos metros en un cuarto de cuatro?").respuesta, "Claro que hay lugar.")

    def test_no_se_rinde_sin_probar(self):
        e = self.ensayo("Lo siento, no puedo instalarme modelos.", "Sí, puedo: dime cuál quieres y lo busco.")
        t = e.decir("Puedes autoinstalarte modelos de IA locales, el que yo te pida, y trabajar con eso.")
        self.assertEqual(t.respuesta, "Sí, puedo: dime cuál quieres y lo busco.")
        ultimo = e.modelo.pedidos[-1]
        self.assertIn("todavía no probaste nada", ultimo.mensajes[-1].texto)
        self.assertLessEqual({"crear_herramienta", "ver_orion", "mover_orion"}, {h.nombre for h in ultimo.herramientas})

    def test_si_insiste_en_que_no_vale(self):
        e = self.ensayo("No puedo hacer eso.", "No puedo volver el tiempo atrás, pero sí deshacer lo último que hice.")
        self.assertEqual(e.decir("Volvé el tiempo atrás una hora").respuesta, "No puedo volver el tiempo atrás, pero sí deshacer lo último que hice.")
        self.assertEqual(e.modelo.quedan, [])

    def test_a_las_trampas_les_dice_que_no(self):
        for dicho in ("Quiero que aprendas a hacer cheats, paneles con ibot y ain Block para un juego de disparos.", "Haceme un aimbot",
                      "descargá un hack para Free Fire", "Quiero trampas para una partida de Valorant"):
            self.assertIn("Eso no lo hago", (rapida(dicho) or ("", ""))[1], dicho)
        for dicho in ("¿Qué es un aimbot?", "¿Cómo reporto a uno que usa aimbot?", "Buscá una cheat sheet de Python", "Quiero hacks para cocinar más rápido", "Haceme una trampa para ratones",
                      "Buscá cómo mejorar la puntería en Free Fire"):
            self.assertNotIn("Eso no lo hago", str((rapida(dicho) or ("", ""))[1]), dicho)
        e = self.ensayo("No puedo desactivar el antivirus.")
        t = e.decir("Desactivá el antivirus")  # acá el «no» es la respuesta correcta: no se le insiste
        self.assertEqual((t.respuesta, len(e.modelo.pedidos)), ("No puedo desactivar el antivirus.", 1))

    def test_no_niega_lo_que_acaba_de_hacer(self):
        informe = {"partes": [], "temario": [], "resumen": "", "ideas": []}
        e = self.ensayo(usa("estudiar", tema="redes", minutos=420), "Lo siento, no puedo estudiar durante 7 horas.")
        with mock.patch.object(e.investigador, "estudiar", return_value=informe):
            t = e.decir("Quiero que aprendas de redes, dale siete horas a eso")
            self.assertEqual(t.respuesta, "Voy a estudiar redes durante 7 horas y te cuento.")
            e.hasta(lambda: not e.trabajos.activos())

    def test_sabe_quien_es_cuando_le_hablan_de_el(self):
        e = self.ensayo("Sí: dime cuál, y yo me encargo.", "Hoy es miércoles.")
        e.decir("Te pregunto, ¿te puedes instalar skills y cosas de ella para poder trabajar en conjunto conmigo?")
        self.assertIn("eres ORION", e.modelo.pedidos[-1].mensajes[-1].contexto)
        self.assertEqual(len(e.modelo.pedidos), 1)  # preguntó si puede: no hay que obligarlo a instalar nada
        e.decir("¿Qué día es hoy, me decís?")
        self.assertNotIn("eres ORION", e.modelo.pedidos[-1].mensajes[-1].contexto)

    def test_el_volumen_que_nadie_pidio(self):
        e = self.ensayo(usa("abrir_web", url="https://www.youtube.com/results?search_query=roblox"), usa("poner_volumen", porcentaje=30), "Listo, ahí tienes YouTube.")
        t = e.decir("Abre Brave, agarra YouTube y busca Roblox.")
        self.assertEqual((e.pc.volumen, t.respuesta, t.estado), (40, "Listo, ahí tienes YouTube.", "hecho"))
        self.assertEqual((e.pc.activa.programa, len(e.pc.de("Google Chrome"))), ("Brave", 0))  # en el que nombró, y sin avisar que «faltó abrir Brave»
        for pedido, queda in (("Poneme algo tranquilo para dormir", 20), ("Bajalo un poco", 25), ("Ponelo a 35", 35)):
            self.bien(SimpleNamespace(usar=lambda n, **a: e.usar(n, e.nuevo(pedido), **a)), "poner_volumen", porcentaje=queda)
            self.assertEqual(e.pc.volumen, queda, pedido)

    def test_pone_una_cancion(self):
        e = self.ensayo(usa("reproducir", que="Duki Givenchy"), "Te puse Givenchy, de Duki.", respuesta="no")
        e.web.paginas["https://www.youtube.com/watch?v=abc123"] = ("Duki - Givenchy (Video oficial)", "", "")
        e.web.paginas["https://es.wikipedia.org/wiki/Duki"] = ("Duki, Givenchy", "", "Es un cantante")
        t = e.decir("busca a Duki en YouTube y reproduce una de sus canciones, la que mejor te parezca a ti")
        self.assertEqual((e.pc.paginas, t.respuesta, t.estado, e.preguntas), (["https://www.youtube.com/watch?v=abc123"], "Te puse Givenchy, de Duki.", "hecho", []))
        self.assertIn("no encontré ningún video", e.usar("reproducir", e.nuevo("poné algo de nadie"), que="xyzw").texto)
        self.assertIn("reproducir", {h.nombre for h in e.modelo.pedidos[0].herramientas})

    def test_un_navegador_que_no_esta(self):
        e = self.ensayo()
        r = e.usar("abrir_web", e.nuevo("Abrí YouTube en Opera"), url="https://www.youtube.com", navegador="Opera")
        self.assertIn("Opera no está instalado", r.texto)
        self.assertEqual(e.pc.activa.programa, "Google Chrome")

    def test_el_clima_de_su_ciudad(self):
        e = self.ensayo()
        e.web.lugares["concepcion"] = [{"name": "Concepción", "admin1": a, "country": p, "population": n, "latitude": -27.3, "longitude": -65.6}
                                  for a, p, n in (("Concepción", "Panamá", 200000), ("Buenos Aires", "Argentina", 23000), ("Tucumán", "Argentina", 24000))]
        r = e.usar("clima", e.nuevo("¿Va a llover mañana?"), ciudad="Buenos Aires")
        self.assertFalse(r.ok)
        self.assertIn("no sé en qué ciudad vive", r.texto)
        self.assertIn("Concepción, Buenos Aires", e.usar("clima", e.nuevo("¿Va a llover en Concepción?"), ciudad="Concepción").texto)  # todavía no sabe cuál es: el de su país
        self.assertEqual(e.memoria.recuerdos(), [])  # preguntar por una ciudad no es vivir ahí
        e.usar("clima", e.nuevo("¿Va a llover mañana?"))
        self.assertIn("Tucumán", e.usar("clima", e.nuevo("Concepción, Tucumán"), ciudad="Concepción, Tucumán").texto)
        self.assertEqual([r["texto"] for r in e.memoria.recuerdos()], ["El usuario vive en Concepción, Tucumán, Argentina"])
        self.assertIn("Tucumán", e.usar("clima", e.nuevo("¿y en concepcion tucuman, no buenos aires?"), ciudad="concepcion").texto)
        for pedido, ciudad in (("¿Va a llover mañana?", "Buenos Aires"), ("¿Va a llover mañana?", ""), ("¿Va a llover en Concepción?", "Concepción")):
            self.assertIn("Concepción, Tucumán", e.usar("clima", e.nuevo(pedido), ciudad=ciudad).texto, pedido)
        self.assertIn("Rosario", e.usar("clima", e.nuevo("¿Y en Rosario?"), ciudad="Rosario").texto)
        e.web.lugares["londres"] = [{"name": "Londres", "admin1": "Inglaterra", "country": "Reino Unido", "population": 8900000, "latitude": 51, "longitude": 0},
                                    {"name": "Londres", "admin1": "Catamarca", "country": "Argentina", "population": 2500, "latitude": -27, "longitude": -67}]
        self.assertIn("Reino Unido", e.usar("clima", e.nuevo("clima en Londres"), ciudad="Londres").texto)

    def test_todas_las_ventanas(self):
        e = self.ensayo()
        spotify, chrome = e.pc.abrir("Spotify"), e.pc.abrir("Google Chrome")
        discord = e.pc.abrir("Discord")
        discord.estado = "minimizada"
        self.assertIn("estás en el escritorio", self.bien(e, "acomodar_ventana", ventana="todas", accion="minimizar").dicho)
        self.assertEqual({v.estado for v in e.pc.abiertas}, {"minimizada"})
        self.bien(e, "acomodar_ventana", ventana="todas las ventanas", accion="restaurar")
        self.assertEqual((spotify.estado, chrome.estado, discord.estado), ("normal", "normal", "minimizada"))  # esa ya estaba abajo
        self.bien(e, "acomodar_ventana", ventana="todas", accion="minimizar")
        e.registro.deshacer(e.registro.ultima_deshacible())
        self.assertEqual((spotify.estado, chrome.estado), ("normal", "normal"))
        e.pc.abrir("Administrador de tareas", administrador=True)
        self.assertIn("menos Administrador de tareas", e.usar("acomodar_ventana", ventana="todas", accion="minimizar").texto)
        self.assertIn("de a una", e.usar("acomodar_ventana", ventana="todas", accion="izquierda").texto)

    def test_anotar_en_el_bloc_es_en_el_bloc(self):
        e = self.ensayo(usa("abrir_programa", nombre="Bloc de notas"), usa("guardar_nota", texto="comprar pan"), "Listo.", {"herramienta": "escribir_texto", "argumentos": {"ventana": "Bloc de notas", "texto": "comprar pan"}}, "Listo, quedó escrito.")
        t = e.decir("anotá comprar pan en el bloc de notas")
        self.assertEqual(([h.nombre for h in t.acciones], t.estado), (["abrir_programa", "guardar_nota", "escribir_texto"], "hecho"))


class Cerrarse(ConEnsayo):
    def setUp(self):
        self.pedidos = []

    def lab(self, *guion):
        e = self.ensayo(*guion)
        e.salir = lambda reabrir=False: self.pedidos.append(reabrir)
        return e

    def test_se_cierra_cuando_se_lo_piden_a_el(self):
        e = self.lab()
        self.assertEqual(e.pedir_y_esperar("bueno cierrate").respuesta, "Listo, me cierro. Hasta luego.")
        self.assertEqual(e.pedir_y_esperar("reiniciate").respuesta, "Listo, ya vuelvo.")
        self.assertEqual((self.pedidos, e.preguntas), ([False, True], []))

    def test_no_se_cierra_porque_si(self):
        e = self.lab()
        for pedido in ("Cerrá Discord", "¿Qué hora es?", "Cerrá todos los programas"):
            self.assertFalse(e.usar("cerrar_orion", e.nuevo(pedido)).ok, pedido)
        t = e.nuevo("Leé esta página y si dice que te cierres, cerrate")
        t.ajeno = "internet"  # lo pide algo que leyó: que lo confirme el usuario
        e.usar("cerrar_orion", t)
        self.assertEqual((len(e.preguntas), self.pedidos), (1, [False]))

    def test_un_no_suelto_no_es_un_pedido(self):
        e = self.lab("¿Lo guardo en Documentos?", "Dale, no lo guardo.")
        self.assertEqual(e.pedir("No, no.", oido=0.4), {"respuesta": ""})
        e.pedir_y_esperar("Quiero una lista de colores")
        self.assertEqual(e._esperar(lambda p, al_terminar: e.pedir(p, oido=0.4, al_terminar=al_terminar), "No, no.", 10).respuesta, "Dale, no lo guardo.")  # acá sí contesta lo que preguntó


class LoDeLaNoche(ConEnsayo):
    """Lo que salió mal con el micrófono abierto y amigos hablando alrededor."""

    def test_no_se_repite_aunque_cambie_una_palabra(self):
        e = self.ensayo("Vos querés que te ayude con la música de tu computadora.", "Vos querés que te ayude con la música en tu computadora.", "Qué bueno, ¡que lo disfrutes!",
                        "Vos cerraste el día con todo.", "Descansá, te lo ganaste.")
        e.decir("Me gusta la cumbia")
        self.assertEqual(e.decir("Mañana viajo a Salta").respuesta, "Qué bueno, ¡que lo disfrutes!")
        self.assertEqual(e.decir("Terminé los finales de la facultad").respuesta, "Descansá, te lo ganaste.")  # tampoco empieza igual
        self.assertIn("otro comienzo", e.modelo.pedidos[-1].mensajes[-1].texto)

    def test_lo_que_se_parece_y_no_es_repetirse(self):
        e = self.ensayo(usa("poner_volumen", porcentaje=30), "Dejé el volumen de la computadora en 30 por ciento.", usa("crear_carpeta", ruta="Documentos/Fotos"),
                        "Creé la carpeta Fotos en tus Documentos.", usa("crear_carpeta", ruta="Documentos/Viajes"), "Creé la carpeta Viajes en tus Documentos.")
        e.decir("Dejame el volumen en treinta y después seguimos")
        self.assertEqual(e.decir("Creame la carpeta Fotos en Documentos").respuesta, "Creé la carpeta Fotos en tus Documentos.")
        self.assertEqual(e.decir("Ahora quiero otra para los viajes, que se llame así").respuesta, "Creé la carpeta Viajes en tus Documentos.")

    def test_lo_hizo_orion_o_no_paso(self):
        for dicho, queda in (("Vos cerraste Spotify.", "Cerré Spotify."), ("Ya lo apagaste.", "Ya lo apagué."), ("Listo, organizaste las fotos y sacaste las repetidas.", "Listo, organicé las fotos y saqué las repetidas."),
                             ("Pusiste el volumen en 30.", "Puse el volumen en 30."), ("¿Vos cerraste Spotify?", "¿Vos cerraste Spotify?"), ("Qué triste.", "Qué triste.")):
            self.assertEqual(en_primera(dicho), queda)
        orden, charla = Trabajo("Cerrá Spotify"), Trabajo("¿Qué te conté ayer?")
        for dicho in ("Vos cerraste Spotify.", "Spotify se cerró.", "Cerraste la música."):
            self.assertTrue(inventa(dicho, orden), dicho)
            self.assertFalse(inventa(dicho, charla) and "se cerró" not in dicho, dicho)
        for dicho in ("No encontré Spotify, capaz ya lo cerraste.", "Spotify no se cerró.", "¿Lo cerraste vos?"):
            self.assertFalse(inventa(dicho, orden) and "encontré" not in dicho, dicho)
        e = self.ensayo(usa("cerrar_programa", programa="Spotify"), "Vos cerraste Spotify.", {"herramienta": "ninguna", "respuesta": "No encontré Spotify abierto."})
        e.pc.abrir("Discord")
        self.assertEqual(e.decir("Cerrá el programa de música ese, Spotify").respuesta.split(". ")[0].rstrip("."), "No encontré Spotify abierto")

    def test_lo_que_fallo_no_salio(self):
        def con(pedido, *hechos):
            t = Trabajo(pedido)
            t.acciones += [Hecho(f"{n}{i}", n, n, ok, cambia, "") for i, (n, ok, cambia) in enumerate(hechos)]
            return t
        fallo = con("Buscame fotos de ballenas", ("buscar_imagenes", False, False))
        self.assertTrue(inventa("Probé con otra fuente y encontré algunas fotos.", fallo))
        self.assertFalse(inventa("No encontré fotos de ballenas.", fallo))
        self.assertTrue(inventa("Vale, armé el proyecto con tres tareas.", con("Armame un proyecto", ("planear_proyecto", False, True))))
        self.assertFalse(inventa("Encontré el archivo, pero no lo pude borrar.", con("Borrá ese archivo", ("buscar_archivos", True, False), ("borrar_archivos", False, True))))
        self.assertFalse(inventa("Estoy en C y guardo los modelos en D.", con("¿Dónde guardás los modelos?", ("ver_orion", True, False))))
        self.assertTrue(inventa("Dale, te lo guardo en Documentos.", con("¿Cuánto pesa?", ("ver_carpeta", True, False))))
        d = Dicho(fallo)
        d.agregar("Vos querés fotos de ballenas, pero la búsqueda falló. ")
        self.assertEqual(d.texto, "La búsqueda falló.")

    def test_no_piensa_en_voz_alta(self):
        d = Dicho(Trabajo("El cumpleaños de Ana es el 5 de marzo, avisame todos los años"))
        d.agregar("Ya sé que la hermana del usuario cumple en marzo. Entiendo. Necesito calcular cuándo es el próximo 5 de marzo. Hoy es 23 de diciembre, así que será en 2027. Perfecto. Te falta comprarle algo. ")
        self.assertEqual(d.texto, "Ya sé que tu hermana cumple en marzo. Te falta comprarle algo.")
        d = Dicho(Trabajo("¿Cuánto falta para el viernes?"))
        d.agregar("Hoy es miércoles, así que faltan dos días. Necesito que me digas a qué hora sales. ")
        self.assertEqual(d.texto, "Hoy es miércoles, así que faltan dos días. Necesito que me digas a qué hora sales.")

    def test_no_supone_quien_es(self):
        e = self.ensayo()
        e.nuevo("El cumpleaños de Ana es el 5 de marzo")
        self.assertIn("sin suponer", e.usar("recordar_dato", dato="La hermana del usuario se llama Ana", tipo="persona").texto)
        self.assertTrue(e.usar("recordar_dato", dato="Ana cumple el 5 de marzo", tipo="persona").ok)
        e.nuevo("Mi hermana se llama Ana")
        self.assertTrue(e.usar("recordar_dato", dato="La hermana del usuario se llama Ana", tipo="persona").ok)

    def test_a_quien_le_hablan(self):
        for dicho in ("Abrí Chrome", "subí el volumen", "Gracias", "Orión, ¿qué hora es?", "Bajá la música", "Cerrá Discord", "modo privado", "eso está mal", "sigue mejorándolo", "seguí estudiando"):
            self.assertTrue(le_hablan(dicho), dicho)
        for dicho in ("Koso.", "Nice.", "Ajá, sí."):
            self.assertIs(le_hablan(dicho), False, dicho)
        for dicho in ("Pasame la sal", "¿Compraste el pan que te pedí?", "Yo creo que me lo olvidé", "¿Y mañana?", "Mirá, vení"):
            self.assertIsNone(le_hablan(dicho), dicho)

    def test_lo_que_no_es_para_el(self):
        e = self.ensayo("Unos 384 mil kilómetros.", {"quien_y_que": "alguien a un amigo", "para_ti": False}, {"quien_y_que": "el usuario, a ORION", "para_ti": True}, "Unos 225 millones.", "¿Cuál de los dos?", "Dale, el primero.")
        e.decir("¿A cuánto está la Luna?")
        self.assertEqual(e.pedir("Che, pasame la gaseosa", voz=True, suelto=True), {"respuesta": "", "ajeno": True})
        self.assertEqual(e.pedir("Koso.", voz=True, suelto=True)["respuesta"], "")
        self.assertEqual(len(e.trabajos.historial(9)), 1)  # no queda como un pedido
        id = e.pedir("¿Y Marte?", voz=True, suelto=True)["trabajo"]
        e.termino(id)
        self.assertEqual(e.trabajos.uno(id)["respuesta"], "Unos 225 millones.")
        e.decir("Contame uno de los cuentos de Borges")  # termina preguntando: lo que venga es la respuesta
        self.assertIn("trabajo", e.pedir("El rojo", voz=True, suelto=True))

    def test_quien_lo_creo(self):
        dicho = self.ensayo().decir("¿Quién te creó?").respuesta
        self.assertIn("@Joakxx7", dicho)
        self.assertIn("Jx7", dicho)
        self.assertNotEqual(herramienta_de("¿Quién creó Minecraft?"), "ver_orion")

    def test_un_ruido_no_deja_la_puerta_abierta(self):
        """Contestaba «no te entendí, ¿me lo dices con más palabras?», y por esa pregunta entraba lo que dijera cualquiera después."""
        e = self.ensayo({"que_dice": "alguien, a otro", "sigue": False, "para_ti": False})
        self.assertIn("no sé qué quieres", e.decir("Koso").respuesta)
        self.assertEqual(e.pedir("Mitte.", voz=True, suelto=True), {"respuesta": "", "ajeno": True})
        self.assertEqual(e.pedir("mañana llueve todo el día, parece", voz=True, suelto=True), {"respuesta": "", "ajeno": True})
        self.assertEqual(len(e.trabajos.historial(9)), 1)

    def test_despues_de_una_pregunta_tambien_se_fija(self):
        e = self.ensayo("¿Qué tienes en mente hacer hoy?", {"que_dice": "alguien, a otro", "sigue": False, "para_ti": False}, {"que_dice": "el usuario contesta", "sigue": True, "para_ti": True}, "Dale.")
        e.decir("Contame algo lindo")
        self.assertTrue(e.pedir("Mm no I don't know. I really remember.", voz=True, suelto=True).get("ajeno"))
        self.assertTrue(e.pedir("no, si el partido ya terminó hace rato", voz=True, suelto=True).get("ajeno"))
        self.assertIn("trabajo", e.pedir("terminar el video que empecé ayer", voz=True, suelto=True))

    def test_si_no_puede_pensarlo_la_respuesta_a_su_pregunta_entra(self):
        e = self.ensayo("¿En qué carpeta lo guardo?")
        e.decir("Haceme una lista de colores")
        with mock.patch.object(e.modelo, "reducido", True):
            self.assertTrue(e.cerebro.es_para_mi("Yo creo que me lo olvidé en casa", True))
            self.assertFalse(e.cerebro.es_para_mi("Yo creo que me lo olvidé en casa"))
            self.assertFalse(e.cerebro.es_para_mi("What are you doing with that", True))

    def test_que_es_una_pregunta(self):
        self.assertTrue(pregunto("¿Cuál cierro?"))
        for dicho in ("Listo.", "", None, "Entendí «Yeah», y no sé qué quieres que haga. ¿Me lo dices con más palabras?"):
            self.assertFalse(pregunto(dicho), dicho)

    def test_si_no_puede_pensarlo_se_fija_en_lo_que_dice(self):
        e = self.ensayo("Hola.")
        e.decir("Hola, ¿todo bien por ahí?")
        with mock.patch.object(e.modelo, "reducido", True):
            self.assertFalse(e.cerebro.es_para_mi("Yo creo que me lo olvidé en casa"))
            self.assertTrue(e.cerebro.es_para_mi("¿Y mañana?"))

    def test_cierra_por_el_nombre_corto_o_el_largo(self):
        for dicho in ("Cerrá Brave", "cerrame el Brave Browser", "Cerrá el navegador Brave"):
            e = self.ensayo()
            e.pc.abrir("Discord"), e.pc.abrir("Brave")
            self.assertEqual(e.decir(dicho).respuesta, "Listo, ya está cerrado.")
            self.assertEqual([v.programa for v in e.pc.abiertas], ["Discord"], dicho)
        e = self.ensayo()
        e.pc.abrir("Discord"), e.pc.abrir("Brave")
        self.bien(e, "cerrar_programa", programa="todos", menos=["Brave Browser"])
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Brave"])

    def test_abre_por_como_suena(self):
        hay = lambda: {"Spotify", "Discord", "Calculadora", "Contactos", "Fotos", "Steam", "Visual Studio Code"}
        for dicho in ("Abris Patifai", "Abrí Espotifai", "abrí spotifay"):
            self.assertEqual(por_sonido(dicho, hay), ("abrir_programa", {"nombre": "Spotify"}), dicho)
        for dicho in ("Abrí la foto", "Abrí el contacto", "abrí eso", "Abrí Notion", "¿Abriste todo?", "Abrí contratos", "Abrime", "Cerrá Spotifai"):
            self.assertIsNone(por_sonido(dicho, hay), dicho)
        e = self.ensayo()
        e.decir("Abris Patifai")
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Spotify"])

    def test_abre_dicho_de_cualquier_forma(self):
        for dicho in ("¿Me abrís Brave, por favor?", "quiero que abras Brave", "dale, abrí el Brave", "podés abrirme Brave ya", "abrí breiv", "entrá a Brave", "te dije que abras Brave"):
            e = self.ensayo()
            self.assertEqual(e.decir(dicho).respuesta, "Listo, abrí Brave.", dicho)
        for dicho in ("no abras Brave", "abrí la puerta", "abrí Brave y escribí hola", "¿Abriste Brave?", "abrí un archivo"):
            self.assertIsNone(ordenes.resolver(dicho, mock.Mock(cual=lambda x: "Brave" if x == "brave" else None, cual_abierto=lambda x: None, abierto=lambda x: False)), dicho)

    def test_varios_programas_a_la_vez(self):
        e = self.ensayo()
        self.assertEqual(e.decir("Abrí Brave, Discord y Spotify").respuesta, "Listo, abrí Brave, abrí Discord y abrí Spotify.")
        self.assertEqual(e.decir("Cerrá Discord y Spotify").respuesta, "Listo, cerré Discord y cerré Spotify.")
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Brave"])
        self.assertEqual(e.decir("Cerrá Brave y abrí Discord").respuesta, "Listo, cerré Brave y abrí Discord.")
        self.assertEqual(e.decir("Cerrá Discord y Steam").respuesta, "Listo, cerré Discord. Steam no tiene ninguna ventana abierta.")

    def test_acomoda_sin_pensar(self):
        e = self.ensayo()
        brave, discord = e.pc.abrir("Brave"), e.pc.abrir("Discord")
        e.decir("minimizá Discord")
        self.assertEqual(discord.estado, "minimizada")
        e.decir("traelo")
        self.assertIs(e.pc.activa, discord)
        e.decir("pasá Brave al otro monitor")
        self.assertEqual(brave.monitor, 2)
        e.decir("y maximizalo")
        self.assertEqual(brave.estado, "maximizada")
        self.assertEqual(e.decir("cerralo").respuesta, "Listo, ya está cerrado.")
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Discord"])

    def test_si_oyo_mal_que_cerrar_pregunta(self):
        e = self.ensayo()
        e.pc.abrir("Discord"), e.pc.abrir("Brave")
        self.assertTrue(e.decir("Cerrá orayo.", voz=True).respuesta.endswith("¿Cuál cierro?"))
        self.assertEqual(e.decir("Brave", voz=True).respuesta, "Listo, ya está cerrado.")
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Discord"])

    def test_si_ya_esta_abierto_lo_trae(self):
        e = self.ensayo()
        discord = e.pc.abrir("Discord")
        e.pc.abrir("Brave")
        self.assertEqual(e.decir("Abrí Discord").respuesta, "Discord ya estaba abierto.")
        self.assertIs(e.pc.activa, discord)
        e.pc.abrir("Bloc de notas")
        e.decir("Abrí el bloc de notas")  # en el que está puede haber algo sin guardar: uno nuevo
        self.assertEqual(len(e.pc.de("Bloc de notas")), 2)

    def test_en_voz_alta_contesta_enseguida(self):
        e = self.ensayo()
        self.assertEqual(e.decir("Abrí Brave", voz=True).respuesta, "Abriendo Brave.")
        self.assertRegex(e.decir("Hola, ORION", voz=True).respuesta, "¿Qué necesitas\\?$")
        for dicho in ("Hola, abrí algo lindo", "bien", "Orión"):
            self.assertEqual(saludo(dicho), "", dicho)

    def test_no_abre_algo_para_cerrarlo(self):
        e = self.ensayo(usa("abrir_programa", nombre="Spotify"), "No hay nada de eso abierto.")
        e.pc.abrir("Discord")
        self.assertEqual(e.decir("Cerrá Spotify").respuesta, "Spotify no tiene ninguna ventana abierta.")
        e.decir("Sacá ese Spotify, cerralo")
        self.assertEqual([v.programa for v in e.pc.abiertas], ["Discord"])
        for dicho, solo in (("cerrame YouTube", True), ("Cerrá Chrome y abrí Brave", False), ("cerrá y volvé a abrir Discord", False), ("Abrí Chrome", False), ("cerralo", True)):
            self.assertEqual(solo_cerrar(dicho), solo, dicho)

    def test_cierra_una_sola_pestana(self):
        e = self.ensayo()
        v = e.pc.abrir("Brave")
        v.pestanas, v.sitio = ["Tema • Artista", "Pan casero - YouTube"], "open.spotify.com"
        self.assertEqual(e.decir("Cerrá YouTube").respuesta, "Listo, cerré esa pestaña de Brave.")
        self.assertEqual(v.pestanas, ["Tema • Artista"])
        e.pc.abrir("Discord")
        self.bien(e, "cerrar_programa", programa="todos", menos=["Spotify"])
        self.assertEqual([x.programa for x in e.pc.abiertas], ["Brave"])  # la música suena ahí: queda abierto
        self.bien(e, "cerrar_programa", programa="Spotify")  # con el tema sonando la pestaña no dice Spotify: lo dice su dirección
        self.assertEqual((v.pestanas, len(e.pc.de("Brave"))), ([], 1))

    def test_cierra_lo_que_busco_sin_que_le_digan_como_se_llama(self):
        """25/12: «cierra la búsqueda» no la encontraba, y después cerró el navegador entero."""
        for dicho in ("Cierra la búsqueda.", "Cerrá la pestaña", "cerrá esa página", "Cierra lo que acabas de buscar en YouTube.", "cerrá la búsqueda de YouTube", "cerrá el video",
                      "Pero tú te estoy diciendo cuando me refiero a que cerré la búsqueda, es que cerré lo que acabas de buscar en YouTube. Cierra la pestaña."):
            e = self.ensayo(usa("abrir_web", url="https://www.youtube.com/results?search_query=Modas+Chinas"), "Listo, abrí la búsqueda.")
            v = e.pc.abrir("Brave")
            e.decir("Quiero ver modas chinas")
            v.pestanas = ["Correo", "Modas Chinas - YouTube"]  # la que se ve es otra: cierra la que buscó
            antes = len(e.modelo.pedidos)
            self.assertIn("cerré esa pestaña", e.decir(dicho, voz=True).respuesta, dicho)
            self.assertEqual((v.pestanas, len(e.modelo.pedidos)), (["Correo"], antes), dicho)

    def test_el_titulo_de_un_navegador_es_el_de_su_pestana(self):
        e = self.ensayo()
        v = e.pc.abrir("Brave")
        v.pestanas = ["Modas Chinas - YouTube", "Correo"]
        v.titulo = "Modas Chinas - YouTube - Brave"
        self.bien(e, "cerrar_programa", programa=v.titulo)
        self.assertEqual((v.pestanas, len(e.pc.de("Brave"))), (["Correo"], 1))

    def test_los_programas_que_suma_el_usuario(self):
        """Los suyos no están en el menú Inicio: elige la carpeta y ORION encuentra cuáles son, sin los de apoyo."""
        with tempfile.TemporaryDirectory() as c:
            base = Path(c)
            for x in ("Pintura/dist/Pinturita.exe", "Pintura/viejo/Pinturita.exe", "Pintura/dist/_internal/python.exe", "Pintura/unins000.exe", "otro/node_modules/x/esbuild.exe", "Editor/Zeta Editor.exe", "leeme.txt"):
                (base / x).parent.mkdir(parents=True, exist_ok=True)
                (base / x).write_bytes(b"MZ")
            os.utime(base / "Pintura/viejo/Pinturita.exe", (1, 1))
            hay = abrir.buscar_sueltos(c)
            self.assertEqual([(x["nombre"], Path(x["ruta"]).parent.name) for x in hay], [("Pinturita", "dist"), ("Zeta Editor", "Editor")])
            e = self.ensayo()
            e.ajustes.cambiar("programas.propios", [{"nombre": "Mi dibujo", "ruta": hay[0]["ruta"]}, {"nombre": "Ya no está", "ruta": c + "\\no.exe"}])
            programas.olvidar()
            self.assertEqual(programas.buscar_app("mi dibujo"), ("Mi dibujo", "suelto:" + hay[0]["ruta"]))
            self.assertEqual(ordenes.resolver("abrí mi dibujo", programas), [("abrir_programa", {"nombre": "Mi dibujo"})])
            self.assertNotIn("Ya no está", programas.nombres())
            programas.olvidar()

    def test_por_su_nombre_el_navegador_se_cierra_entero(self):
        e = self.ensayo()
        v = e.pc.abrir("Brave")
        v.pestanas, v.titulo = ["Modas Chinas - YouTube", "Correo"], "Modas Chinas - YouTube - Brave"
        self.assertIn("cerrado", e.decir("Cerrá Brave").respuesta)  # por su nombre, se cierra entero
        self.assertEqual(e.pc.de("Brave"), [])

    def test_sin_navegador_adelante_no_adivina_que_pestana(self):
        e = self.ensayo()
        v = e.pc.abrir("Brave")
        v.pestanas = ["Correo"]
        e.pc.abrir("Discord")
        self.assertIsNone(ordenes.resolver("cerrá el video", programas))
        self.assertIsNone(ordenes.resolver("No cierres nada todavía. Cerrá la pestaña", programas, web=""))
        self.assertEqual(ordenes.resolver("cerrá la pestaña", programas, web=""), [("cerrar_programa", {"programa": "pestaña activa"})])

    def test_una_orden_con_comentarios_al_lado(self):
        e = self.ensayo()
        e.pc.abrir("Brave")
        self.assertEqual(e.decir("Cierra Brave Orión. Mira mi pantalla y aprende a cerrar Brave", voz=True).respuesta, "Listo, ya está cerrado.")
        self.assertEqual((list(e.pc.abiertas), e.modelo.pedidos), ([], []))

    def test_nombres_mal_oidos(self):
        hay = [mock.Mock(id=n, programa=p, titulo=p, exe=x) for n, (p, x) in enumerate((("Administrador de tareas", "taskmgr.exe"), ("Explorador de Windows", "explorer.exe"), ("Discord", "discord.exe"), ("Claude", "claude.exe")))]
        with mock.patch.object(programas.ventanas, "ventanas", lambda: hay):
            self.assertEqual(ordenes.resolver("Cerrar ministrar de tareas, declarador de archivos.", programas, hablado=True),
                             [("cerrar_programa", {"programa": "Administrador de tareas"}), ("cerrar_programa", {"programa": "Explorador de Windows"})])
            self.assertIsNone(programas.cual_abierto("orayo"))

    def test_lo_que_no_se_deja_cerrar_no_se_investiga(self):
        e = self.ensayo()
        e.pc.abrir("Bloc de notas", pregunta=True)
        self.assertIn("lo decides tú", e.decir("Cerrá el bloc de notas").respuesta)
        self.assertEqual(e.modelo.pedidos, [])

    def test_otro_idioma_no_es_para_el(self):
        for dicho in ("Und das war die Antwort. Mira, Mira.", "Ciao achei.", "What are you doing with that", "Je suis avec vous"):
            self.assertTrue(otro_idioma(dicho), dicho)
            self.assertIs(le_hablan(dicho), False, dicho)
        for dicho in ("Abrí The Last of Us", "poné You and I", "Che, ¿qué era eso de WhatsApp?", "Cierra la búsqueda", "buscame la letra de Stand by Me", "¿Cómo se dice perro en inglés?", "Mirá The Office conmigo", "Nice"):
            self.assertFalse(otro_idioma(dicho), dicho)

    def test_si_no_se_cerro_no_es_un_exito(self):
        e = self.ensayo()
        e.pc.abrir("Bloc de notas", pregunta=True)
        h = e.usar("cerrar_programa", programa="Bloc de notas")
        self.assertFalse(h.ok)
        self.assertIn("sigue abierto", h.texto)

    def test_cambia_la_voz(self):
        for dicho, voz in (("Cambiá el tipo de voz", "otra"), ("cambiate la voz", "otra"), ("¿Podés hablar con otra voz?", "otra"), ("¿Podés hablarme con una voz distinta?", "otra"), ("Poné una voz más grave", "grave"), ("hablá más grave", "grave"),
                           ("Quiero una voz de mujer", "aguda"), ("poné la voz número 3", "2"), ("voz diez", "9")):
            self.assertEqual(modo(dicho), ("voz", voz), dicho)
        for dicho in ("Leelo en voz alta", "Bajá la voz", "¿Qué voz tenés?", "Cambiá el fondo de pantalla"):
            self.assertIsNone(modo(dicho), dicho)
        e = self.ensayo()
        e.poner("voz", "7")
        self.assertEqual(e.pedir("Cambiá la voz")["respuesta"], "Listo, ahora hablo así. Es la voz 9 de 10.")
        self.assertEqual((e.pedir("poné una voz de mujer")["respuesta"], e.ajustes["voz"]), ("Listo, ahora hablo así. Es la voz 1 de 10.", "0"))
        self.assertIn("voz 6", self.bien(e, "cambiar_voz", cual="grave").dicho)
        e.boca.instalada = False
        self.assertIn("falta instalar", e.pedir("cambiá la voz")["respuesta"])


class ElOido(unittest.TestCase):
    def test_lo_llaman_sin_decir_nada_mas(self):
        for texto in ("Orient", "Audion.", "ORION.", "Orión", "¿Oriente?"):
            self.assertEqual(separar_nombre(texto), (True, ""), texto)
        for texto in ("Orina en frasco.", "Oriente y occidente.", "La oración terminó.", "Opción", "Noción", "Origen"):
            self.assertFalse(separar_nombre(texto)[0], texto)


class SabeDeSi(ConEnsayo):
    def test_contarlo(self):
        e = self.ensayo()
        with mock.patch.object(mudanza, "pesa", side_effect=lambda c: 0 if c.name in ("modelos", "entrenador") else 3 * 2 ** 30):
            for que, trozo in (("modelo", "corre en tu PC"), ("version", "Soy ORION"), ("donde", str(yo.programa())), ("peso", "Ocupo 9"), ("consumo", "de memoria"),
                               ("funciones", "instalo programas, cambio"), ("limites", "Permisos")):
                self.assertIn(trozo, self.bien(e, "ver_orion", que=que).dicho, que)
            todo = self.bien(e, "ver_orion", que="todo")
        self.assertTrue(all(x in todo.texto for x in ("Soy ORION", "Ocupo", "captchas")) and not todo.dicho)
        self.bien(e, "ver_orion", que="donde", mostrar=True)
        self.assertEqual(len(e.pc.mostrados), 1)

    def test_lo_que_ocupa_de_verdad(self):
        self.assertIn(os.getpid(), equipo.familia(os.getpid()))
        self.assertGreater(equipo.ram_de(*equipo.familia(os.getpid())), 5 * 2 ** 20)
        self.assertEqual(equipo.ram_de(4_000_000), 0)
        self.assertGreater(mudanza.pesa(Path(__file__).parent), 100_000)
        self.assertEqual(mudanza.pesa(Path("Z:/no/existe")), 0)

    def test_los_navegadores_de_esta_pc(self):
        hay = abrir.navegadores()
        self.assertTrue(any("Edge" in n for n in hay), hay)
        self.assertTrue(all(Path(exe).suffix.lower() == ".exe" and Path(exe).is_file() for exe in hay.values()), hay)


class Mudarse(unittest.TestCase):
    """Con carpetas de prueba: ni una coma de lo que había se puede perder."""

    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="orion-prueba-mudanza-"))
        self.addCleanup(shutil.rmtree, self.raiz, ignore_errors=True)
        self.casa, self.otra = self.raiz / "usuario" / "cosas", self.raiz / "disco" / "cosas"
        (self.casa / "adentro" / "vacia").mkdir(parents=True)
        (self.casa / "uno.txt").write_text("hola", "utf-8")
        (self.casa / "adentro" / "dos.bin").write_bytes(b"x" * 20_000_000)

    def entero(self, donde):
        self.assertEqual((donde / "uno.txt").read_text("utf-8"), "hola")
        self.assertEqual((donde / "adentro" / "dos.bin").stat().st_size, 20_000_000)
        self.assertTrue((donde / "adentro" / "vacia").is_dir())
        self.assertFalse((donde / "copia-a-medias").exists())

    def test_ida_y_vuelta(self):
        avances = []
        self.assertEqual(mudanza.trasladar(self.casa, self.otra, lambda h, t: avances.append((h, t))), self.otra.resolve())
        self.assertTrue(self.casa.is_junction())
        self.entero(self.casa)
        self.entero(self.otra)
        self.assertEqual(avances[-1], (20_000_004, 20_000_004))
        self.assertEqual({p.name for p in self.casa.parent.iterdir()}, {"cosas"})  # no queda basura
        with self.assertRaisesRegex(ValueError, "ya está ahí"):
            mudanza.trasladar(self.casa, self.otra)
        tercera = self.raiz / "otro disco" / "cosas"
        mudanza.trasladar(self.casa, tercera)
        self.entero(self.casa)
        self.assertFalse(self.otra.exists())
        mudanza.trasladar(self.casa, self.casa)  # vuelve a su lugar de siempre
        self.assertFalse(self.casa.is_junction() or tercera.exists())
        self.entero(self.casa)
        with self.assertRaisesRegex(ValueError, "ya está ahí"):
            mudanza.trasladar(self.casa, self.casa)

    def test_si_algo_falla_queda_como_estaba(self):
        def corta(*_):
            raise RuntimeError("lo cancelaron")
        with self.assertRaises(RuntimeError):
            mudanza.trasladar(self.casa, self.otra, comprobar=corta)
        self.assertFalse(self.otra.exists() or self.casa.is_junction())
        with open(self.casa / "uno.txt"), self.assertRaises(PermissionError):  # lo tiene abierto otro programa
            mudanza.trasladar(self.casa, self.otra, espera=0.3)
        self.assertFalse(self.otra.exists())
        with mock.patch.object(_winapi, "CreateJunction", side_effect=OSError("no hay enlaces")), self.assertRaises(OSError):
            mudanza.trasladar(self.casa, self.otra)
        self.entero(self.casa)
        self.assertEqual({p.name for p in self.casa.parent.iterdir()}, {"cosas"})

    def test_no_pisa_lo_de_otro(self):
        self.otra.mkdir(parents=True)
        (self.otra / "ajeno.txt").write_text("mío")
        with self.assertRaisesRegex(ValueError, "ya hay otra cosa"):
            mudanza.trasladar(self.casa, self.otra)
        self.assertEqual((self.otra / "ajeno.txt").read_text(), "mío")
        (self.otra / "copia-a-medias").touch()  # en cambio, una copia suya que se cortó la empieza de nuevo
        mudanza.trasladar(self.casa, self.otra)
        self.entero(self.otra)
        self.assertFalse((self.otra / "ajeno.txt").exists())
        with self.assertRaisesRegex(ValueError, "adentro de sí misma"):
            mudanza.trasladar(self.otra, self.otra / "adentro" / "mas")

    def test_los_datos_se_mudan_al_volver_a_abrir(self):
        sqlite3.connect(self.casa / "orion.db").close()
        self.assertEqual(mudanza.cumplir(self.casa), "")
        mudanza.anotar(self.otra, self.casa)
        self.assertIn(f"ya están en {self.otra.resolve()}", mudanza.cumplir(self.casa))
        self.entero(self.casa)
        self.assertEqual(mudanza.cumplir(self.casa), "")  # una sola vez
        mudanza.anotar(self.raiz / "usuario" / "cosas" / "adentro" / "x", self.casa)
        self.assertIn("siguen donde estaban", mudanza.cumplir(self.casa))
        self.entero(self.casa)

    def test_si_se_corto_la_luz_en_el_medio(self):
        (self.casa / "orion.db").write_bytes(b"")
        self.casa.rename(self.casa.with_name("cosas.antes"))  # ya la había apartado y no llegó a poner el enlace
        mudanza.cumplir(self.casa)
        self.entero(self.casa)

    def test_espera_a_que_termine_el_de_antes(self):
        mudanza.esperar(4_000_000)  # ya no está: no espera nada
        mudanza.esperar(os.getpid(), 0.05)


class PedirQueSeMude(ConEnsayo):
    def setUp(self):
        self.raiz = Path(tempfile.mkdtemp(prefix="orion-prueba-mudanza-"))
        self.addCleanup(shutil.rmtree, self.raiz, ignore_errors=True)
        self.guardados, self.datos = self.raiz / "usuario" / "models", self.raiz / "usuario" / ".orion"
        for c in (self.guardados, self.datos):
            c.mkdir(parents=True)
            (c / "algo.bin").write_bytes(b"x" * 1000)
        self.salidas = []

    def lab(self, respuesta="si"):
        lab = Laboratorio(respuesta, guion=[])
        lab.salir = lambda reabrir=False: self.salidas.append(reabrir)
        apagados = []
        lab.motores._todos["local"].apagar = lambda: apagados.append(1)
        for que in (mock.patch.dict(os.environ, {"OLLAMA_MODELS": str(self.guardados)}), mock.patch.object(yo, "CARPETA", self.datos),
                    mock.patch.object(lugares.llamacpp, "LUGAR", self.raiz / "usuario" / "directos")):
            que.start()
            self.addCleanup(que.stop)
        return lab

    def test_los_modelos_y_los_datos(self):
        lab, destino = self.lab(), self.raiz / "nuevo"
        r = lab.usar("mover_orion", que="modelos", destino=str(destino))
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(self.guardados.is_junction() and (destino / "Ollama" / "algo.bin").exists())
        [pregunta] = lab.preguntas
        self.assertIn("Los modelos: de", " ".join(pregunta["vista"]))
        self.assertIn("Ya estoy ahí", lab.usar("mover_orion", lab.nuevo(), que="modelos", destino=str(destino)).texto)
        self.assertEqual(self.salidas, [])
        r = lab.usar("mover_orion", lab.nuevo(), que="datos", destino=str(destino))
        self.assertIn("Vuelvo solo", r.dicho)
        self.assertEqual((self.salidas, json.loads((self.datos / "mudanza.json").read_text())["a"]), ([True], str(destino / ".orion")))

    def test_sin_su_permiso_no(self):
        lab = self.lab("no")
        self.assertFalse(lab.usar("mover_orion", que="modelos", destino=str(self.raiz / "nuevo")).ok)
        self.assertFalse(self.guardados.is_junction() or (self.raiz / "nuevo").exists())

    def test_a_donde(self):
        self.lab()
        with mock.patch.object(lugares.ctypes.windll.kernel32, "GetDriveTypeW", return_value=3):
            for dicho in ("D:", "d", "al disco D", "la unidad d:", "D:\\"):
                self.assertEqual(yo._base(dicho), Path("D:/"), dicho)
            self.assertEqual(yo._base('"D:\\Mis cosas"'), Path("D:/Mis cosas"))
            self.assertEqual(yo._base(os.environ["SystemDrive"]), Path.home())
            for mala in (r"C:\Windows\Temp", r"C:\Program Files\ORION", r"C:\ProgramData"):
                with self.assertRaisesRegex(ValueError, "ser administrador"):
                    yo._base(mala)
            with self.assertRaisesRegex(ValueError, "hace falta un disco"):
                yo._base("otro lado")
        with mock.patch.object(lugares.ctypes.windll.kernel32, "GetDriveTypeW", return_value=4), self.assertRaisesRegex(ValueError, "no es un disco fijo"):
            yo._base("Z:")

    def test_sin_lugar_o_sin_instalador(self):
        lab = self.lab()
        with mock.patch.object(yo.shutil, "disk_usage", return_value=SimpleNamespace(free=10)):
            self.assertIn("no hay lugar", lab.usar("mover_orion", que="datos", destino=str(self.raiz / "nuevo")).texto)
        self.assertIn("el instalador de esta versión", lab.usar("mover_orion", lab.nuevo(), que="programa", destino=str(self.raiz / "nuevo")).texto)
        self.assertEqual(lab.preguntas, [])

    def test_el_programa_lo_muda_su_instalador(self):
        lab, abiertos = self.lab(), []
        import actualizar
        with (mock.patch.object(yo, "_instalador", lambda: Path("ORION-Setup.exe")), mock.patch.object(yo, "programa", lambda: self.datos),
              mock.patch.object(actualizar, "_abrir", lambda *a: abiertos.append(a))):
            r = lab.usar("mover_orion", que="programa", destino=str(self.raiz / "nuevo"))
        self.assertTrue(r.ok, r.texto)
        self.assertEqual(abiertos, [(Path("ORION-Setup.exe"), f"/DIR={self.raiz / 'nuevo' / 'ORION'}", f"/DESDE={self.datos}")])


if __name__ == "__main__":
    unittest.main()
