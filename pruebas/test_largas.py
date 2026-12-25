"""Tareas de horas: sin tope de pasos, con apuntes para no perder el hilo, y que siguen después de un corte."""

import time
import unittest
from unittest import mock

from comun import Laboratorio, apartar, usa

from cerebro import razonamiento, trabajos
from cerebro.motores import Llamada, Mensaje, MotorOllama, Pedido, largo
from cerebro.planificacion import Paso, Plan
from herramientas import base, misiones
from memoria import ahora
from windows import energia

hechas, roto = [], [False]


@base.herramienta("Probando {que}", "Solo para pruebas.", "ventanas", que=base.texto("Qué"))
def paso_de_prueba(que):
    hechas.append(que)
    return base.Resultado(f"{que}: hecho. " + "x" * 700, True)


@base.herramienta("Compilando", "Solo para pruebas.", "ventanas", que=base.texto("Qué"))
def compilar_de_prueba(que):
    hechas.append(que)
    if roto[0]:
        raise RuntimeError("falta un paréntesis")
    return base.Resultado("compiló", True)


for f in (paso_de_prueba, compilar_de_prueba):
    f.__module__ = "herramientas.programas"
setUpModule, tearDownModule = apartar(paso_de_prueba, compilar_de_prueba)


def alto(falta="el resto", avanza=True):
    return {"hecho": f"van {len(hechas)}", "datos": "la clave es 7", "falta": falta, "avanza": avanza}


class Base(unittest.TestCase):
    def setUp(self):
        hechas.clear()
        roto[0] = False


class SinTope(Base):
    def test_cuarenta_acciones_en_un_pedido(self):
        altos = []

        def contesta(p):
            if p.esquema:
                altos.append(p)
                return alto()
            return usa("paso_de_prueba", que=f"n{len(hechas)}") if len(hechas) < 40 else "Listo, hice las cuarenta."
        lab = Laboratorio(guion=[contesta] * 60)
        t = lab.decir("Probá todo")
        self.assertEqual((len(hechas), t.estado, t.respuesta), (40, "hecho", "Listo, hice las cuarenta."))
        self.assertEqual(len(altos), 3)
        self.assertIn("la clave es 7", t.datos["apuntes"])
        self.assertIsNone(lab.trabajos.uno(t.id)["plan"])  # terminó: no queda nada por retomar

    def test_lo_viejo_pasa_a_ser_apuntes(self):
        """Con poco lugar, el modelo nunca ve más de lo que le entra, y siempre sabe qué le pidieron y qué averiguó."""
        def contesta(p):
            if p.esquema:
                return alto()
            return usa("paso_de_prueba", que=f"n{len(hechas)}") if len(hechas) < 50 else "Listo."
        lab = Laboratorio(guion=[contesta] * 90)
        lab.modelo.lugar = lambda p: 9000
        t = lab.decir("Probá todo")
        self.assertEqual((len(hechas), t.estado), (50, "hecho"))
        for p in lab.modelo.pedidos:
            self.assertLess(sum(map(largo, p.mensajes)), 14000)
            pedidas = {x.id for m in p.mensajes for x in m.llamadas}
            self.assertLessEqual({m.llamada.id for m in p.mensajes if m.llamada}, pedidas)  # ningún resultado sin su llamada
        ultimo = lab.modelo.pedidos[-1].mensajes
        self.assertTrue(any("Tus apuntes" in m.texto and "la clave es 7" in m.texto and "Probá todo" in m.texto for m in ultimo))

    def test_si_da_vueltas_frena(self):
        lab = Laboratorio(guion=[lambda p: usa("ver_guardado", que="pendientes") if "Hay que parar acá" not in p.mensajes[-1].texto else "No encontré nada pendiente."] * 40)
        t = lab.decir("¿Qué tengo pendiente?")
        self.assertEqual((t.respuesta, t.motivo), ("No encontré nada pendiente.", "me quedé dando vueltas sin avanzar"))
        self.assertLess(len(lab.modelo.pedidos), 12)
        otro = Laboratorio(guion=[lambda p: usa("ver_guardado", que="pendientes")] * 40)  # ni siquiera lo cuenta
        self.assertIn("dando vueltas", otro.decir("¿Qué tengo pendiente?").respuesta)

    def test_si_no_se_acerca_prueba_otra_cosa_y_despues_para(self):
        def contesta(p):
            if p.esquema:
                return alto(avanza=False)
            return usa("paso_de_prueba", que=f"n{len(hechas)}") if "Hay que parar acá" not in p.mensajes[-1].texto else "No le encontré la vuelta."
        lab = Laboratorio(guion=[contesta] * 90)
        t = lab.decir("Probá todo")
        self.assertEqual((len(hechas), t.respuesta), (36, "No le encontré la vuelta."))
        self.assertTrue(any("camino distinto" in m.texto for p in lab.modelo.pedidos for m in p.mensajes))

    def test_si_ya_esta_se_lo_recuerda(self):
        def contesta(p):
            if p.esquema:
                return alto("nada")
            return "Terminé." if "Ya no falta nada" in p.mensajes[-1].texto else usa("paso_de_prueba", que=f"n{len(hechas)}")
        lab = Laboratorio(guion=[contesta] * 30)
        self.assertEqual((lab.decir("Probá todo").respuesta, len(hechas)), ("Terminé.", 12))

    def test_el_tope_lo_pone_el_usuario(self):
        def contesta(p):
            return "Hasta acá." if "Hay que parar acá" in p.mensajes[-1].texto else usa("paso_de_prueba", que=f"n{len(hechas)}")
        lab = Laboratorio(guion=[contesta] * 30)
        lab.ajustes.cambiar("limites.pasos", 5)
        self.addCleanup(lab.ajustes.cambiar, "limites.pasos", 0)
        t = lab.decir("Probá todo")
        self.assertEqual((len(hechas), t.motivo), (5, "llegué al límite de acciones"))

    def test_vuelve_a_probar_lo_que_fallo_si_algo_cambio(self):
        lab, t = Laboratorio(guion=[]), None
        roto[0], t = True, lab.nuevo()
        for _ in range(3):
            r = lab.usar("compilar_de_prueba", t, que="programa")
        self.assertEqual((hechas, "ya falló dos veces" in r.texto), (["programa"] * 2, True))
        roto[0] = False
        lab.usar("paso_de_prueba", t, que="arreglar el paréntesis")
        self.assertEqual(lab.usar("compilar_de_prueba", t, que="programa").texto, "compiló")

    def test_abrir_de_nuevo_mucho_despues_no_es_repetir(self):
        lab = Laboratorio(guion=[])
        t = lab.nuevo()
        lab.usar("paso_de_prueba", t, que="A")
        self.assertIn("ya está hecho", lab.usar("paso_de_prueba", t, que="A").texto)
        for h in t.acciones:
            h.momento -= 700
        lab.usar("paso_de_prueba", t, que="A")
        self.assertEqual(hechas, ["A", "A"])


class SobreviveAUnCorte(Base):
    def test_cerrar_no_pierde_lo_largo(self):
        lab = Laboratorio(guion=[usa("paso_de_prueba", que="A"), lambda p: p.trabajo.dormir(5)])
        with mock.patch.object(trabajos, "_LARGO", 0):
            lab.trabajos.lanzar("Probá todo")
            lab.hasta(lambda: len(lab.modelo.pedidos) == 2)
            lab.trabajos.cerrar()
            [f] = lab.trabajos.historial(1)
            self.assertEqual((f["origen"], f["estado"], len(f["plan"]["pasos"])), ("charla", "en pausa", 1))
            otro = Laboratorio(guion=[usa("paso_de_prueba", que="B"), "Hecho.", {"pasos": []}, "Terminé lo que faltaba."], carpeta=lab.carpeta)
        otro.trabajos.despachar()
        time.sleep(0.2)
        cortado = otro.trabajos.uno(f["id"])
        self.assertEqual((cortado["origen"], cortado["estado"], cortado["motivo"], hechas), ("mision", "en pausa", trabajos.CORTADO, ["A"]))  # no sigue solo
        self.assertEqual([x["cortado"] for x in otro.trabajos.sin_ver()], [True])
        otro.trabajos.seguir(f["id"])
        self.assertEqual((otro.termino(f["id"])["estado"], hechas), ("hecho", ["A", "B"]))
        self.assertIn("no lo repitas: Probando A (hecho)", otro.modelo.pedidos[0].mensajes[-1].texto)

    def test_un_corte_de_luz_en_lo_largo(self):
        lab = Laboratorio(guion=[])
        plan = Plan("algo", [Paso("algo", "en curso", desde=ahora())]).como_json()
        ids = [lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, plan, usados, datos) VALUES ('algo', 'charla', 'en curso', ?, ?, ?, ?)",
                                    ahora(), plan, usados, '{"apuntes": "la clave es 7"}').lastrowid for usados in (900, 5)]
        otro = Laboratorio(guion=[usa("paso_de_prueba", que="B"), "Hecho.", {"pasos": []}, "Terminé."], carpeta=lab.carpeta)
        self.assertEqual([otro.trabajos.uno(i)["estado"] for i in ids], ["en pausa", "interrumpido"])  # lo que recién empezaba, no
        self.assertEqual(otro.pedir("Seguí con lo que estabas haciendo")["respuesta"], "Sigo con lo que quedó a medias.")
        self.assertEqual(otro.termino(ids[0])["estado"], "hecho")

    def test_que_sigue_solo_y_que_pregunta(self):
        lab = Laboratorio(guion=[])
        esperar = Paso("Esperar", tipo="esperar", argumentos={"segundos": 60})
        abrir = Paso("Abrir algo", tipo="accion", herramienta="paso_de_prueba", argumentos={"que": "A"})
        casos = [("mision", "en curso", [abrir], None, "en pausa"), ("mision", "en cola", [abrir], None, "en pausa"),
                 ("mision", "en pausa", [abrir], trabajos.SIN_INTERNET, "en pausa"), ("mision", "en curso", [esperar, abrir], None, "en pausa"),
                 ("mision", "en curso", [esperar, Paso("Ya está", tipo="decir")], None, "en cola"),  # esperar y avisar no cambia nada
                 ("estudio", "en curso", [Paso("Leer")], None, "en cola")]
        ids = [lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, plan, motivo) VALUES ('x', ?, ?, ?, ?, ?)",
                                    origen, estado, ahora(), Plan("x", pasos).como_json(), motivo).lastrowid for origen, estado, pasos, motivo, _ in casos]
        pausada = lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, motivo) VALUES ('x', 'mision', 'en pausa', ?, 'la pausaste')", ahora()).lastrowid
        otro = Laboratorio(guion=[], carpeta=lab.carpeta)
        self.assertEqual([otro.trabajos.uno(i)["estado"] for i in ids], [c[-1] for c in casos])
        self.assertEqual(otro.trabajos.uno(pausada)["motivo"], "la pausaste")
        self.assertEqual(otro.trabajos.en_pausa(trabajos.CORTADO), 4)

    def test_lo_corto_se_corta(self):
        lab = Laboratorio(guion=[lambda p: p.trabajo.dormir(5)])
        t = lab.trabajos.lanzar("Contame algo")
        lab.hasta(lambda: lab.modelo.pedidos)
        lab.trabajos.cerrar()
        self.assertEqual(lab.trabajos.uno(t.id)["estado"], "cancelado")


class Misiones(Base):
    def test_primero_lo_que_no_salio(self):
        """El 25/12 dijo «¡Tu pedido salió bien!» y al final que no había movido el archivo."""
        roto[0] = True
        self.addCleanup(roto.__setitem__, 0, False)
        lab = Laboratorio(guion=[{"pasos": ["Probar A", "Compilar el programa"]}, usa("paso_de_prueba", que="A"), "Hecho.",
                                 usa("compilar_de_prueba", que="programa"), "No compiló.", {"pasos": []}, "¡Tu pedido salió bien! Probé A y quedó andando."])
        f = lab.termino(lab.trabajos.encolar("Probá A y compilá el programa"))
        self.assertTrue(f["respuesta"].startswith("Salió a medias. No salió «Compilar el programa»"), f["respuesta"])
        self.assertNotIn("salió bien", f["respuesta"])
        self.assertIn("Probé A", f["respuesta"])

    LARGO = [{"pasos": ["Probar A", "Probar B", "Probar C", "Probar D"]}, *[x for q in "ABCD" for x in (usa("paso_de_prueba", que=q), "Hecho.")], {"pasos": []}, "Probé las cuatro."]

    def test_un_encargo_largo_muestra_antes_que_va_a_hacer(self):
        lab = Laboratorio(guion=[*self.LARGO])
        visto = []
        lab.permisos.preguntar = lambda texto, vista, t, espera=600: visto.append((texto, vista)) or True
        f = lab.termino(lab.trabajos.encolar("Probar A, B, C y D"))
        self.assertEqual((f["estado"], hechas), ("hecho", ["A", "B", "C", "D"]))
        self.assertEqual([x for x, _ in visto], ["Empezar este encargo de 4 pasos"])
        self.assertEqual(visto[0][1][:4], ["1. Probar A", "2. Probar B", "3. Probar C", "4. Probar D"])

    def test_si_no_lo_acepta_no_hace_nada(self):
        lab = Laboratorio(guion=[*self.LARGO])
        lab.permisos.preguntar = lambda *_, **__: False
        self.assertEqual((lab.termino(lab.trabajos.encolar("Probar A, B, C y D"))["estado"], hechas), ("cancelado", []))

    def test_si_no_contesta_espera_y_seguirlo_es_aceptarlo(self):
        lab = Laboratorio(guion=[*self.LARGO])
        veces = []
        lab.permisos.preguntar = lambda *_, **__: veces.append(1)
        id = lab.trabajos.encolar("Probar A, B, C y D")
        self.assertEqual((lab.termino(id)["estado"], hechas), ("en pausa", []))
        lab.trabajos.seguir(id)
        self.assertEqual((lab.termino(id)["estado"], hechas, len(veces)), ("hecho", ["A", "B", "C", "D"], 1))

    def test_no_lo_muestra_si_no_quiere(self):
        for poner in (lambda lab: lab.ajustes.cambiar("encargos.mostrar_plan", False), lambda lab: lab.permisos.poner_autonomia("sin limites")):
            hechas.clear()
            lab = Laboratorio(guion=[*self.LARGO])
            poner(lab)
            lab.permisos.preguntar = lambda *_, **__: self.fail("no tenía que preguntar")
            self.assertEqual((lab.termino(lab.trabajos.encolar("Probar A, B, C y D"))["estado"], len(hechas)), ("hecho", 4))

    def test_suma_los_pasos_que_falten(self):
        lab = Laboratorio(guion=[{"pasos": ["Probar A"]}, usa("paso_de_prueba", que="A"), "Hecho.", {"pasos": ["Probar B", "Preparar A y B a la vez"]},
                                 usa("paso_de_prueba", que="B"), "Hecho.", usa("paso_de_prueba", que="AB"), "Hecho.", {"pasos": ["Probar B"]}, "Probé las tres."])
        id = lab.trabajos.encolar("Probar A, B y las dos juntas")
        f = lab.termino(id)
        self.assertEqual((f["estado"], hechas, len(f["plan"]["pasos"]), f["plan"]["repasos"]), ("hecho", ["A", "B", "AB"], 3, 2))

    def test_un_paso_de_muchas_acciones(self):
        """Antes, cada paso tenía ocho vueltas como mucho."""
        def contesta(p):
            if p.esquema:
                return alto() if "Haz un alto" in p.mensajes[-1].texto else {"pasos": []}
            return usa("paso_de_prueba", que=f"n{len(hechas)}") if len(hechas) < 20 else "Listo."
        lab = Laboratorio(guion=[contesta] * 40)
        f = lab.termino(lab.trabajos.encolar("Probar de todo"))
        self.assertEqual((f["estado"], len(hechas)), ("hecho", 20))
        self.assertIn("la clave es 7", f["apuntes"])

    def test_dias_enteros(self):
        self.assertEqual([misiones._rato(m) for m in (30, 60, 90, 420, 1440, 4320, 1500)],
                         ["media hora", "una hora", "una hora y media", "7 horas", "un día", "3 días", "25 horas"])
        lab = Laboratorio(guion=[])
        id = lab.trabajos.encolar("x", minutos=10080, plan=Plan("x", [Paso("Esperar", tipo="esperar", argumentos={"segundos": 30})]))
        lab.trabajos.cancelar(id)

    def test_la_pc_no_se_duerme_con_trabajo_en_marcha(self):
        energia.mantener_despierta(True)
        self.assertEqual(energia.kernel32.SetThreadExecutionState(0x80000000) & 0xFFFFFFFF, 0x80000001)  # devuelve cómo estaba


class QueEntre(unittest.TestCase):
    def test_acorta_lo_que_escribio_hace_rato(self):
        """Un archivo entero va en los argumentos de la llamada: también ocupa lugar."""
        lab = Laboratorio(guion=[])
        motor = MotorOllama(lab.ajustes)
        codigo = "print('hola')\n" * 2000
        mensajes = [Mensaje("usuario", "Programá un juego")]
        for n in range(6):
            x = Llamada("editar_codigo", {"archivo": f"{n}.py", "contenido": codigo}, f"call_{n}")
            mensajes += [Mensaje("orion", llamadas=[x]), Mensaje("herramienta", "listo", llamada=x)]
        entra = motor._que_entre(Pedido("Eres ORION", mensajes, None))
        self.assertLessEqual(sum(map(largo, entra)), motor.lugar(Pedido("Eres ORION", [], None)) + len(codigo) * 1.2)
        self.assertIn("recortado", entra[1].llamadas[0].argumentos["contenido"])
        self.assertEqual(entra[1].llamadas[0].argumentos["archivo"], "0.py")
        self.assertEqual(mensajes[1].llamadas[0].argumentos["contenido"], codigo)  # la charla queda como estaba

    def test_ritmo(self):
        t = mock.Mock(acciones=[], queda_tiempo=lambda: True)
        r = razonamiento.Ritmo(t)
        self.assertEqual([r.corte() for _ in range(7)], [""] * 6 + ["me quedé dando vueltas sin avanzar"])


if __name__ == "__main__":
    unittest.main()
