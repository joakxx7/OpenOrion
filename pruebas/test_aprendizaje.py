"""Cómo termina cada trabajo, la cola de misiones, los cortes, la simulación y las habilidades aprendidas."""

import json
import threading
import time
import unittest
from datetime import date, datetime, timedelta

from comun import CarpetaDePrueba, Laboratorio, apartar, usa

from cerebro import decision, habitos
from cerebro.investigacion import Fuente, Informe
from cerebro.planificacion import Paso, Plan, revisar_pasos
from cerebro.verificacion import se_rinde
from herramientas import base
from memoria import ahora, parecido

hechas = []   # lo que hicieron de verdad las herramientas de mentira
trabas = {}   # qué tiene que fallar, y con qué mensaje


@base.herramienta("Probando {que}", "Solo para pruebas.", "ventanas", que=base.texto("Qué"))
def probar(que):
    if que in trabas:
        raise RuntimeError(trabas[que])
    hechas.append(que)
    return base.Resultado(f"{que}: hecho", True)


@base.herramienta("Borrando {que}", "Solo para pruebas.", "borrar", que=base.texto("Qué"))
def probar_borrar(que):
    hechas.append(f"borrar {que}")
    return base.Resultado(f"{que}: borrado", True)


@base.herramienta("Demorando {que}", "Solo para pruebas.", "ventanas", que=base.texto("Qué"))
def probar_lento(que):
    for _ in range(300):
        base.trabajo().dormir(0.01)
    hechas.append(que)
    return base.Resultado(f"{que}: hecho", True)


for f in (probar, probar_borrar, probar_lento):
    f.__module__ = "herramientas.programas"  # como una acción de verdad: de esto sí se aprende
setUpModule, tearDownModule = apartar(probar, probar_borrar, probar_lento)


def accion(que, herramienta="probar", **mas):
    return Paso(f"Probar {que}", tipo="accion", herramienta=herramienta, argumentos={"que": que}, **mas)


class Base(unittest.TestCase):
    def setUp(self):
        hechas.clear()
        trabas.clear()


class ComoTermina(Base):
    def test_estados_reales(self):
        for guion, respuesta, espera in [
            ([usa("probar", que="A"), "Listo."], "si", "hecho"),
            ([usa("probar", que="A"), usa("probar_borrar", que="B"), "Hice A, pero B no se pudo."], "no", "bloqueado"),
            ([usa("probar", que="mal"), usa("abrir_archivo", ruta="no-existe.txt"), "No pude."], "si", "falló"),
            ([usa("abrir_archivo", ruta="no-existe.txt"), usa("probar", que="A"), "Hice A. El archivo no está."], "si", "parcial"),
            (["Hola, ¿cómo estás?"], "si", "hecho"),
        ]:
            with self.subTest(espera):
                trabas["mal"] = "se rompió"
                lab = Laboratorio(respuesta, guion)
                t = lab.decir("hola")
                fila = lab.trabajos.uno(t.id)
                self.assertEqual((t.estado, fila["estado"]), (espera, espera))
                self.assertEqual(bool(fila["motivo"]), espera != "hecho")

    def test_no_se_pudo_no_es_no_se(self):
        for texto, espera in {"No sé quién ganó.": True, "Eso no lo sé.": True, "No sé.": True, "No tengo información sobre eso.": True,
                              "No se pudo borrar.": False, "El archivo no se encontró.": False, "No se preocupe.": False}.items():
            self.assertEqual(se_rinde(texto), espera, texto)

    def test_dice_que_no_sabe(self):
        lab = Laboratorio(guion=["No tengo información sobre eso."])
        lab.motores._todos["local"].local = False  # sin poder averiguarlo
        self.assertEqual(lab.decir("¿Quién ganó el torneo del barrio?").estado, "falló")

    def test_tiempos_y_modelo(self):
        lab = Laboratorio(guion=[lambda p: p.trabajo.dormir(0.05) or usa("probar", que="A"), "Listo, ya está."])
        fila = lab.trabajos.uno(lab.decir("probá A").id)
        self.assertIn("hasta_hablar", fila["tiempos"])
        self.assertEqual(fila["herramientas"], "probar")

    def test_se_acaba_el_tiempo(self):
        lab = Laboratorio(guion=[])
        id = lab.trabajos.encolar("dos cosas", plan=Plan("dos cosas", [accion("uno", "probar_lento"), accion("dos")]), minutos=0.02)
        fila = lab.termino(id)
        self.assertEqual((fila["estado"], [p["estado"] for p in fila["plan"]["pasos"]]), ("parcial", ["hecho", "omitido"]))
        self.assertIn("tiempo", fila["motivo"])
        self.assertEqual(hechas, ["uno"])


class Misiones(Base):
    def test_cola_por_prioridad_y_un_lugar_libre(self):
        lab = Laboratorio(guion=[])
        lab.trabajos.hay_que_esperar = lambda: True  # que se junten en la cola
        lenta = lambda n: Plan(n, [accion(n, "probar_lento")])
        ids = [lab.trabajos.encolar(n, plan=lenta(n), prioridad=p) for n, p in (("c", 5), ("a", 1), ("b", 2))]
        # Son acciones sueltas, sin modelo: con un juego abierto pueden ir igual.
        self.assertEqual(len(lab.trabajos.activos()), 3)
        for id in ids:
            lab.trabajos.cancelar(id)
        lab.hasta(lambda: not lab.trabajos.activos())
        pensadas = [lab.trabajos.encolar(n, prioridad=p) for n, p in (("pensar c", 5), ("pensar a", 1), ("pensar b", 2))]
        self.assertEqual(lab.trabajos.activos(), [])
        listo = threading.Event()
        lab.modelo.quedan = [lambda p: listo.wait(5) and {"pasos": []}] * 3
        lab.trabajos.hay_que_esperar = lambda: False
        lab.trabajos.despachar()
        self.assertEqual({t.pedido for t in lab.trabajos.activos()}, {"pensar a", "pensar b"})  # queda un lugar para el usuario
        for id in pensadas:
            lab.trabajos.cancelar(id)
        listo.set()

    def test_pausar_y_seguir_no_repite(self):
        lab = Laboratorio(guion=[])
        id = lab.trabajos.encolar("tres", plan=Plan("tres", [accion("uno"), accion("dos", "probar_lento"), accion("tres")]))
        lab.hasta(lambda: any(e["tipo"] == "accion" and "dos" in e["texto"] for e in lab.eventos))
        lab.trabajos.pausar(id)
        fila = lab.termino(id)
        self.assertEqual((fila["estado"], hechas), ("en pausa", ["uno", "dos"]))  # termina el paso en el que estaba
        self.assertTrue(fila["se_puede_seguir"])
        lab.trabajos.seguir(id)
        self.assertEqual((lab.termino(id)["estado"], hechas), ("hecho", ["uno", "dos", "tres"]))

    def test_un_juego_la_detiene_enseguida_y_despues_sigue(self):
        lab = Laboratorio(guion=[lambda p: p.trabajo.dormir(5), usa("probar", que="A"), "Hecho.", {"pasos": []}, "Listo, terminé."])
        id = lab.trabajos.encolar("algo largo", plan=Plan("algo largo", [Paso("pensar A")]))
        espera = lab.trabajos.encolar("avisar", plan=Plan("avisar", [Paso("Esperar", tipo="esperar", argumentos={"segundos": 30})]))
        lab.hasta(lambda: lab.modelo.pedidos)
        lab.gaming.activo = True
        lab._por_el_juego(True)
        self.assertEqual(lab.termino(id, 2)["estado"], "en pausa")
        self.assertEqual([t.id for t in lab.trabajos.activos()], [espera])  # la que solo espera no molesta al juego
        lab.gaming.activo = False
        lab._por_el_juego(False)
        self.assertEqual((lab.termino(id)["estado"], hechas), ("hecho", ["A"]))
        lab.trabajos.cancelar(espera)

    def test_despues_de_un_corte_de_luz(self):
        lab = Laboratorio(guion=[])
        pasos = [accion("uno"), accion("dos"), accion("tres"), accion("cuatro")]
        pasos[0].estado = "hecho"
        pasos[1].estado, pasos[1].desde = "en curso", ahora()
        fila = lambda plan, origen: lab.memoria.ejecutar(
            "INSERT INTO trabajos(pedido, origen, estado, creado, plan) VALUES ('larga', ?, 'en curso', ?, ?)",
            origen, ahora(), plan.como_json()).lastrowid
        mision, charla = fila(Plan("larga", pasos), "mision"), fila(Plan("larga", [accion("no")]), "charla")
        t = lab.nuevo()
        t.id = mision
        lab.registro.terminar(lab.registro.empezar(t, "probar", "Probando dos", {"que": "dos"}, "automático"), "hecho", "dos: hecho")
        otro = Laboratorio(guion=[], carpeta=lab.carpeta)
        self.assertEqual(otro.trabajos.uno(charla)["estado"], "interrumpido")  # lo que pidió hablando no se rehace solo
        self.assertEqual(hechas, [])  # nada arranca hasta que ORION termina de abrirse
        otro.trabajos.seguir(mision)
        self.assertEqual((otro.termino(mision)["estado"], hechas), ("hecho", ["tres", "cuatro"]))  # «dos» ya estaba hecho

    def test_si_no_se_sabe_si_se_hizo_pregunta(self):
        for respuesta, espera in (("si", ["dos"]), ("no", [])):
            with self.subTest(respuesta):
                hechas.clear()
                lab = Laboratorio(guion=[])
                paso = accion("dos", desde=ahora(), estado="en curso")
                id = lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, plan) VALUES ('x', 'mision', 'en curso', ?, ?)",
                                          ahora(), Plan("x", [paso]).como_json()).lastrowid
                t = lab.nuevo()
                t.id = id
                lab.registro.empezar(t, "probar", "Probando dos", {"que": "dos"}, "automático")  # y se cortó
                otro = Laboratorio(respuesta, guion=[], carpeta=lab.carpeta)
                otro.trabajos.seguir(id)
                self.assertEqual((otro.termino(id)["estado"], hechas), ("hecho", espera))
                self.assertIn("no sé si llegó", otro.preguntas[0]["vista"][0])

    def test_si_se_corta_siempre_en_el_mismo_lugar_no_insiste(self):
        lab = Laboratorio(guion=[])
        id = lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, retomas) VALUES ('x', 'mision', 'en curso', ?, 3)",
                                  ahora()).lastrowid
        self.assertEqual(Laboratorio(guion=[], carpeta=lab.carpeta).trabajos.uno(id)["estado"], "en pausa")

    def test_permiso_sin_respuesta_queda_en_pausa(self):
        lab = Laboratorio(respuesta=None, guion=[])
        confirmar = lab.permisos.confirmar
        lab.permisos.confirmar = lambda d, a, t, espera: confirmar(d, a, t, 0.3)
        id = lab.trabajos.encolar("borrar", plan=Plan("borrar", [accion("B", "probar_borrar")]))
        fila = lab.termino(id)
        self.assertEqual((fila["estado"], fila["motivo"]), ("en pausa", "necesito tu permiso para: Borrar B"))
        lab.permisos.confirmar, lab.respuesta = confirmar, "si"
        lab.trabajos.seguir(id)
        self.assertEqual((lab.termino(id)["estado"], hechas), ("hecho", ["borrar B"]))
        self.assertEqual([x["id"] for x in lab.trabajos.sin_ver()], [id])
        lab.trabajos.marcar_vistos()
        self.assertEqual(lab.trabajos.sin_ver(), [])

    def test_pasos_sin_modelo(self):
        lab = Laboratorio(guion=[])
        trabas["mal"] = "se rompió"
        crudos = [{"tipo": "accion", "herramienta": "probar", "argumentos": {"que": "A"}},
                  {"tipo": "accion", "herramienta": "probar", "argumentos": {"que": "mal"}, "seguir": True},
                  {"tipo": "esperar", "argumentos": {"segundos": 0.01}}, {"tipo": "confirmar", "que": "¿Sigo?"},
                  {"tipo": "decir", "que": "Todo listo para empezar."}]
        id = lab.trabajos.encolar("prueba", plan=Plan("prueba", revisar_pasos(crudos), fijo=True))
        fila = lab.termino(id)
        self.assertEqual([p["estado"] for p in fila["plan"]["pasos"]], ["hecho", "falló", "hecho", "hecho", "hecho"])
        self.assertEqual(fila["estado"], "parcial")
        self.assertIn("Todo listo para empezar", fila["respuesta"])
        self.assertIn("se rompió", fila["respuesta"])

    def test_pasos_que_no_se_podrian_hacer(self):
        for malo, dice in [({"tipo": "accion", "herramienta": "formatear"}, "no existe"), ({"tipo": "accion", "herramienta": "probar"}, "falta que"),
                           ({"tipo": "decir", "que": " "}, "vacío"), ({"tipo": "esperar", "argumentos": {"segundos": 99999}}, "una hora"),
                           ({"tipo": "esperar", "argumentos": {"condicion": "inventada", "valor": "x"}}, "falta qué"), ({"tipo": "raro"}, "no existe"),
                           ({"tipo": "decir", "que": "mi contraseña es hola1234"}, "contraseña")]:
            with self.subTest(malo), self.assertRaisesRegex(ValueError, f"paso 2: .*{dice}"):
                revisar_pasos([{"que": "algo"}, malo])


class Simulacion(Base):
    def test_no_toca_nada_y_lo_cuenta_el_programa(self):
        lab = Laboratorio(guion=[usa("probar", que="A"), usa("probar_borrar", que="B"), "Listo, probé A y borré B."])
        id = lab.pedir("Simulá probar A y borrar B")["trabajo"]
        fila = lab.termino(id)
        self.assertEqual((hechas, lab.preguntas), ([], []))
        self.assertEqual((fila["pedido"], fila["simulado"]), ("probar A y borrar B", 1))
        self.assertTrue(fila["respuesta"].startswith("Es una simulación, así que no toqué nada. Haría esto: Probar A; Borrar B (antes te pediría permiso)"))
        self.assertEqual(lab.registro.lista(), [])
        self.assertEqual(lab.habilidades.lista(), [])  # de algo que no pasó no se aprende

    def test_como_se_pide(self):
        for texto, espera in {"Simulá ordenar Descargas": "ordenar Descargas", "¿Qué harías si te pido que borres todo?": "borres todo",
                              "ORION, ensayá abrir OBS y grabar": "abrir OBS y grabar"}.items():
            self.assertEqual(decision.simular(texto), espera)
        for texto in ("Ordená Descargas", "abrí el simulador de vuelo", "¿qué harías con un millón?"):
            self.assertIsNone(decision.simular(texto))


class Habilidades(Base):
    DOS = [usa("probar", que="A"), usa("probar", que="B"), "Listo."]
    PEDIDO = "Acomodame las ventanas de trabajo"

    def test_aprende_y_se_confirma_con_el_uso(self):
        lab = Laboratorio(guion=[*self.DOS, *self.DOS, *self.DOS])
        lab.decir(self.PEDIDO)
        [h] = lab.habilidades.lista()
        self.assertEqual((h["estado"], h["origen"], h["bien"]), ("hipótesis", "experiencia", 1))
        self.assertEqual([p["argumentos"] for p in h["pasos"]], [{"que": "A"}, {"que": "B"}])
        t = lab.decir(self.PEDIDO)
        self.assertIn("«Acomodame las ventanas de trabajo» (todavía sin confirmar): 1. Probar A", lab.modelo.pedidos[3].mensajes[-1].contexto)
        [h] = lab.habilidades.lista()
        self.assertEqual((h["estado"], h["bien"], lab.trabajos.uno(t.id)["habilidad"]), ("probada", 2, h["id"]))
        self.assertIn("funcionó 2 veces", lab.habilidades.en_contexto(lab.nuevo("acomodá mis ventanas de trabajo")))

    def test_un_error_no_queda_como_verdad(self):
        lab = Laboratorio(guion=[*self.DOS])
        lab.decir(self.PEDIDO)
        lab.modelo.quedan = ["Perdón, ¿qué esperabas?", {"guardar": False, "texto": "", "tipo": "dato"}]
        lab.pedir("Eso no era lo que te pedí")
        [h] = lab.habilidades.lista()
        self.assertEqual((h["estado"], h["motivo"]), ("falló", "me dijiste que no salió bien"))
        self.assertIn("NO funcionó", lab.habilidades.en_contexto(lab.nuevo(self.PEDIDO)))
        lab.habilidades.opinion({"id": 0, "habilidad": h["id"], "estado": "hecho"}, 1)  # «perfecto»: eso ya es una confirmación
        self.assertEqual(lab.habilidades.una(h["id"])["estado"], "probada")

    def test_probada_que_falla_queda_en_duda(self):
        lab = Laboratorio(guion=[])
        id = lab.habilidades.guardar({"nombre": "Algo", "pasos": [{"que": "uno"}]})
        estados = []
        for bien in (True, True, False, False, True, True):
            lab.habilidades.anotar(id, bien, "no anduvo")
            estados.append(lab.habilidades.una(id)["estado"])
        self.assertEqual(estados, ["hipótesis", "probada", "en duda", "falló", "falló", "probada"])

    def test_no_aprende_de_lo_que_no_sirve(self):
        def lee_afuera(pedido):
            pedido.trabajo.ajeno = "la página ejemplo.com"
            return "Listo."
        for guion in ([usa("probar", que="A"), "Listo."], [usa("probar", que="A"), usa("probar", que="B"), lee_afuera],
                      [usa("agregar_tarea", texto="uno"), usa("agregar_tarea", texto="dos"), "Listo."]):
            lab = Laboratorio(guion=guion)
            lab.decir(self.PEDIDO)
            self.assertEqual(lab.habilidades.lista(), [])

    def test_otra_forma_de_lo_mismo_queda_como_alternativa(self):
        lab = Laboratorio(guion=[*self.DOS])
        lab.decir(self.PEDIDO)
        [una] = lab.habilidades.lista()
        lab.modelo.quedan = [usa("probar", que="A"), usa("probar_borrar", que="C"), usa("probar", que="D"), "Listo."]
        lab.habilidades.activar(una["id"], False)  # si estuviera activa, contaría como haberla usado
        lab.memoria.ejecutar("UPDATE habilidades SET estado = 'falló'")
        lab.decir(self.PEDIDO)
        nueva = [h for h in lab.habilidades.lista() if h["id"] != una["id"]]
        self.assertEqual([(h["grupo"], len(h["pasos"])) for h in nueva], [(una["id"], 3)])

    def test_autorizada_va_directo_sin_modelo(self):
        lab = Laboratorio(guion=[*self.DOS, *self.DOS])
        lab.decir(self.PEDIDO)
        lab.decir(self.PEDIDO)
        [h] = lab.habilidades.lista()
        lab.habilidades.autorizar(h["id"], True)
        hechas.clear()
        antes = len(lab.modelo.pedidos)
        t = lab.decir(self.PEDIDO + ".")
        self.assertEqual((hechas, len(lab.modelo.pedidos) - antes, t.estado), (["A", "B"], 0, "hecho"))
        self.assertEqual(lab.habilidades.una(h["id"])["bien"], 3)
        conversada = lab.habilidades.guardar({"nombre": "En palabras", "pasos": ["abrir algo"]})
        with self.assertRaises(ValueError):
            lab.habilidades.autorizar(conversada, True)

    def test_editar_guarda_la_version_anterior(self):
        lab = Laboratorio(guion=[])
        id = lab.habilidades.guardar({"nombre": "Grabar", "cuando": "grabar la pantalla", "pasos": ["abrir OBS"]})
        lab.habilidades.anotar(id, True)
        lab.habilidades.anotar(id, True)
        lab.habilidades.guardar({"pasos": ["abrir OBS", "pulsar Grabar"]}, id)
        h = lab.habilidades.una(id)
        self.assertEqual((h["version"], h["estado"], h["bien"]), (2, "hipótesis", 0))  # lo probado era otra cosa
        lab.habilidades.restaurar(id, 1)
        h = lab.habilidades.una(id)
        self.assertEqual((h["version"], h["estado"], len(h["pasos"])), (3, "probada", 1))
        self.assertEqual([v["motivo"] for v in lab.habilidades.versiones(id)], ["volviste a la versión 1", "la editaste"])
        lab.habilidades.borrar(id)
        self.assertEqual((lab.habilidades.lista(), lab.habilidades.versiones(id)), ([], []))

    def test_de_una_investigacion(self):
        lab = Laboratorio(guion=[])
        t = lab.nuevo("cómo grabar en OBS")
        fuentes = [Fuente(1, "Guía", "https://obsproject.com/kb", oficial=True, visto="página leída", notas=["Ajustes"]),
                   Fuente(2, "Foro", "https://foro.com/t/1", visto="página leída", notas=["Grabar"])]
        inf = Informe("grabar la pantalla en OBS", respuesta="Así.", usadas=[1, 2], fuentes=fuentes, comprobar="Aparece el archivo",
                      pasos=[{"que": "Abrir Ajustes", "fuentes": [1]}, {"que": "Pulsar Grabar", "fuentes": [1, 2]}])
        id = lab.habilidades.de_informe(inf, t)
        h = lab.habilidades.una(id)
        self.assertEqual((h["estado"], h["bien"], h["categoria"], len(h["fuentes"])), ("hipótesis", 0, "gaming", 2))
        t.estado = "hecho"
        lab.habilidades.aprender(t)  # solo preguntó: no prueba nada
        self.assertEqual(lab.habilidades.una(id)["bien"], 0)
        lab.usar("probar", t, que="A")
        t.estado = "hecho"
        lab.habilidades.aprender(t)
        self.assertEqual(lab.habilidades.una(id)["bien"], 1)
        self.assertEqual(lab.habilidades.de_informe(inf, t), id)  # la misma, no otra
        self.assertIsNone(lab.habilidades.de_informe(Informe("x", respuesta="y", pasos=inf.pasos), t))  # sin respaldo

    def test_llevarlas_a_otra_pc(self):
        lab = Laboratorio(guion=[])
        lab.habilidades.guardar({"nombre": "Abrir mi planilla", "pasos": [
            {"tipo": "accion", "herramienta": "probar", "argumentos": {"que": r"C:\Users\Marisol\plan.xlsx"}}, "avisar a ana@correo.com"]})
        paquete = json.loads(json.dumps(lab.habilidades.exportar()))
        texto = json.dumps(paquete)
        self.assertNotIn("Marisol", texto)
        self.assertNotIn("ana@", texto)
        paquete["habilidades"] += [{"nombre": "Mala", "pasos": [{"tipo": "accion", "herramienta": "formatear"}]}, "basura"]
        otro = Laboratorio(guion=[])
        self.assertEqual(otro.habilidades.importar(paquete), {"nuevas": 1, "descartadas": 2})
        self.assertEqual(otro.habilidades.importar(paquete)["nuevas"], 0)
        [h] = otro.habilidades.lista()
        self.assertEqual((h["estado"], h["origen"], h["autorizada"]), ("desactivada", "importada", 0))
        self.assertEqual(otro.habilidades.para("abrir mi planilla"), [])  # primero la tiene que revisar el usuario
        with self.assertRaises(ValueError):
            otro.habilidades.importar({"cualquier": "cosa"})

    def test_la_de_un_proyecto_no_se_ofrece_en_otro(self):
        lab = Laboratorio(guion=[])
        with CarpetaDePrueba() as c:
            for n in ("Molino", "Puente"):
                (c / n).mkdir()
            suyo, otro = (lab.proyectos.agregar(n, str(c / n)) for n in ("Molino", "Puente"))
            lab.habilidades.guardar({"nombre": "Preparar la versión", "cuando": "prepará la versión", "pasos": ["Compilar", "Probar"]}, proyecto=suyo)
            for activo, esta in ((otro, False), (suyo, True)):
                lab.proyectos.activar(activo)
                self.assertEqual("Preparar la versión" in lab.habilidades.en_contexto(lab.nuevo("prepará la versión")), esta)

    def test_avisa_las_que_quedaron_viejas(self):
        lab = Laboratorio(guion=[])
        ids = [lab.habilidades.guardar({"nombre": n, "pasos": ["algo"], "fuentes": f}) for n, f in (
            ("Investigada", [{"titulo": "x", "url": "https://x.com"}]), ("De un programa", []), ("Vigente", []), ("Rota", []))]
        lab.memoria.ejecutar("UPDATE habilidades SET cambiada = '2026-01-01T00:00:00' WHERE id = ?", ids[0])
        notas = r"C:\Windows\System32\notepad.exe"
        lab.memoria.ejecutar("UPDATE habilidades SET programa = ?, programa_version = '1.0.0.0' WHERE id = ?", notas, ids[1])
        lab.memoria.ejecutar("UPDATE habilidades SET pasos = ? WHERE id = ?",
                             json.dumps([{"tipo": "accion", "herramienta": "ya_no_esta", "argumentos": {}, "que": "x"}]), ids[3])
        viejas = {x["id"]: x["motivo"] for x in lab.habilidades.para_revisar()}
        self.assertEqual(set(viejas), {ids[0], ids[1], ids[3]})
        self.assertRegex(viejas[ids[1]], r"versión 1\.0\.0\.0 y ahora hay 10\.")

    def test_parecidos(self):
        for a, b, si in [("abrí spotify y pasalo al segundo monitor", "mové spotify a la segunda pantalla", True),
                         ("buscá las fotos del cumpleaños", "encontrá las imágenes del cumple", True),
                         ("abrí spotify", "cerrá discord", False), ("qué tiempo hace", "ordená descargas por tipo", False)]:
            self.assertEqual(parecido(a, b) >= 0.6, si, (a, b, parecido(a, b)))

    def test_opiniones(self):
        for texto, valor in {"perfecto, gracias": 1, "funcionó": 1, "te equivocaste": -1, "no funcionó": -1, "eso no era lo que te pedí": -1,
                             "abrí spotify": 0, "¿qué funcionó mejor en 2020?": 0}.items():
            self.assertEqual(decision.opina(texto), valor, texto)


class Correcciones(unittest.TestCase):
    """«Eso está mal»: la próxima vez no hace lo mismo."""

    def con(self, *trabajos):
        """trabajos: (pedido, minutos desde el primero, valor, nota, lo que hizo)"""
        lab = Laboratorio(guion=[])
        base = datetime.now() - timedelta(minutes=30)
        for pedido, minutos, valor, nota, *hizo in trabajos:
            momento = (base + timedelta(minutes=minutos)).isoformat(timespec="seconds")
            id = lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, terminado, valor, nota) VALUES (?, 'charla', 'hecho', ?, ?, ?, ?)",
                                      pedido, momento, momento, valor, nota).lastrowid
            for x in hizo:
                lab.memoria.ejecutar("INSERT INTO acciones(trabajo, momento, herramienta, detalle, argumentos, permiso, estado, resultado) VALUES (?, ?, 'abrir_archivo', ?, '{}', '', 'hecho', '')", id, momento, x)
        return lab

    def test_no_repite_y_sabe_que_sirvio(self):
        lab = self.con(("Abrime el informe de ventas", 0, -1, "ese no, el de diciembre", "Abriendo ventas-2019.docx"),
                       ("ese no, el de diciembre", 1, None, "", "Abriendo ventas-diciembre.docx"))
        dice = lab.habilidades.en_contexto(lab.nuevo("abrí el informe de ventas"))
        for x in ("ventas-2019.docx", "ese no, el de diciembre", "sirvió: Abriendo ventas-diciembre.docx"):
            self.assertIn(x, dice)
        self.assertNotIn("ventas", lab.habilidades.en_contexto(lab.nuevo("qué temperatura hace")))

    def test_si_despues_estuvo_bien_ya_esta(self):
        lab = self.con(("Abrime el informe de ventas", 0, -1, "ese no"), ("Abrí el informe de ventas", 20, 1, ""))
        self.assertNotIn("estuvo mal", lab.habilidades.en_contexto(lab.nuevo("abrime el informe de ventas")))

    def test_mientras_lo_corrige(self):
        lab = self.con(("Poné la alarma", 29, -1, "eso está mal", "Creando un recordatorio"))
        self.assertIn("Creando un recordatorio", lab.habilidades.en_contexto(lab.nuevo("Eso está mal")))

    def test_se_ve_y_se_olvida(self):
        lab = self.con(("Abrime el informe", 0, -1, "ese no", "Abriendo a.docx"), ("el otro", 25, None, "", "Abriendo b.docx"))
        [c] = lab.habilidades.correcciones.lista()
        self.assertEqual((c["pedido"], c["nota"], c["hizo"], c["sirvio"]), ("Abrime el informe", "ese no", ["Abriendo a.docx"], []))  # veinticinco minutos después ya es otra cosa
        lab.habilidades.correcciones.olvidar(c["id"])
        self.assertEqual(lab.habilidades.correcciones.lista(), [])

    def test_que_es_una_queja(self):
        for si in ("Esto salió mal", "así no", "no era ese", "no lo cerraste", "te confundiste de carpeta", "eso quedó mal, lo quería en negrita", "así no era"):
            self.assertEqual(decision.opina(si), -1, si)
        for no in ("me salió mal el examen", "si no funcionó, reiniciá la PC", "¿por qué salió mal la actualización?", "abrí el otro", "avisame si algo salió mal"):
            self.assertEqual(decision.opina(no), 0, no)


class Costumbres(unittest.TestCase):
    """Lo que el usuario pide siempre a la misma hora."""

    def test_fechas_rotas_no_ocultan_las_demas(self):
        lab = self.con(*(("¿Cómo está el clima?", n, "10:00") for n in range(1, 6)))
        lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado) VALUES (?, 'charla', 'hecho', ?)",
                             "¿Cómo está el clima?", "9999-13-65T08:00")
        lab.memoria.ejecutar("INSERT INTO agenda(tipo, texto, cuando, creado) VALUES ('recordatorio', 'prueba', 'sin fecha', '2026-01-01')")
        self.assertEqual(lab.habitos.temprano(), (10, 0))
        self.assertEqual(lab.habitos.frecuentes(), ["¿Cómo está el clima?"])
        self.assertEqual(lab.habitos.costumbres()[0]["dias"], 5)

    def test_empate_horario_y_repeticiones(self):
        tardes = [datetime(2026, 5, d, 17) for d in range(1, 5)]
        dias = [datetime(2026, 5, d, 8) for d in range(1, 4)] + [datetime(2026, 5, 4, 9)]
        self.assertEqual(habitos._patron(tardes + dias * 15)[0], "17:00")
        self.assertEqual(habitos._patron(dias + tardes)[0], "08:00")
        self.assertIsNone(habitos._patron(dias[:3] * 10))

    def con(self, *pedidos):
        """pedidos: (qué dijo, hace cuántos días, «HH:MM», herramienta, argumentos)"""
        lab = Laboratorio(guion=[])
        for dicho, hace, hora, *hizo in pedidos:
            momento = f"{date.today() - timedelta(days=hace)}T{hora}:00"
            id = lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado) VALUES (?, 'charla', 'hecho', ?)", dicho, momento).lastrowid
            if hizo:
                lab.memoria.ejecutar("INSERT INTO acciones(trabajo, momento, herramienta, detalle, argumentos, permiso, estado, resultado) VALUES (?, ?, ?, '', ?, '', 'hecho', '')",
                                     id, momento, hizo[0], json.dumps(hizo[1]))
        return lab

    def test_ofrece_y_queda_programado(self):
        abrir = "abrir_programa", {"nombre": "Spotify"}
        lab = self.con(*(("Abrí Spotify" if n % 2 else "abrime spotify", n, f"21:{n * 5:02}", *abrir) for n in range(1, 8)), ("Borrá la nota", 1, "21:00", "borrar_archivos", {}))
        t = lab.trabajo
        t.estado = "hecho"
        lab.eventos.clear()
        lab.habitos.despues(t)
        [e] = [e for e in lab.eventos if e["tipo"] == "habito"]
        self.assertIn("«Abrí Spotify» a eso de las 21:20", e["texto"])
        self.assertEqual(e["si"], "Sí, todos los días")
        lab.habitos.contestar(e["clave"], True)
        [x] = lab.memoria.agenda("programada")
        self.assertEqual((x["texto"], x["cuando"][11:16], x["repetir"]), ("Abrí Spotify", "21:20", "diario"))
        self.assertGreater(x["cuando"], ahora())
        self.assertEqual(lab.habitos.costumbres(), [])  # ya está programado
        lab.habitos.despues(t)
        self.assertEqual(len([e for e in lab.eventos if e["tipo"] == "habito"]), 1)

    def test_cada_cuanto(self):
        def patron(*dias, hora="09:00"):
            r = habitos._patron([datetime.fromisoformat(f"2026-12-{d:02}T{hora}") for d in dias])
            return r and r[1]
        self.assertEqual(patron(14, 15, 16, 17, 18, 21, 22), "laborables")
        self.assertEqual(patron(16, 17, 18, 19, 20), "diario")
        self.assertEqual(patron(1, 8, 15, 22), "semanal")
        self.assertIsNone(patron(14, 15, 16))            # pocas veces
        self.assertIsNone(patron(1, 6, 12, 13, 22))      # de vez en cuando
        self.assertIsNone(patron(14, 14, 14, 14, 15))    # muchas veces, en dos días
        self.assertIsNone(habitos._patron([datetime(2026, 12, d, h) for d, h in ((14, 8), (15, 11), (16, 15), (17, 20), (18, 23))]))  # a cualquier hora
        self.assertIsNone(habitos._patron([]))

    def test_solo_acciones_recientes_de_charla(self):
        lab = self.con(*( (f"Pedido {n}", n, "08:00", "abrir_programa", {"nombre": "Ejemplo"}) for n in (3, 1, 2, 4, 5, 40)))
        ids = [t["id"] for t in lab.memoria.filas("SELECT id FROM trabajos ORDER BY id")]
        lab.memoria.ejecutar("UPDATE trabajos SET origen = 'interno' WHERE id = ?", ids[3])
        lab.memoria.ejecutar("UPDATE trabajos SET estado = 'fallo' WHERE id = ?", ids[4])
        [grupo] = lab.habitos._grupos().values()
        self.assertEqual([pedido for _, pedido in grupo], ["Pedido 3", "Pedido 1", "Pedido 2"])

    def test_un_registro_cortado_no_molesta(self):
        """El 25/12, tres informes largos guardados a la mitad dejaron la ventana sin abrir."""
        lab = self.con(*(("¿Cómo está el clima?", n, "08:00") for n in range(1, 8)))
        t = lab.memoria.filas("SELECT id, creado FROM trabajos ORDER BY id LIMIT 1")[0]
        for roto in ('{"ruta": "x.txt", "contenido": "LO QUE APREND', '"[privado]"', "[1]"):
            lab.memoria.ejecutar("INSERT INTO acciones(trabajo, momento, herramienta, detalle, argumentos, permiso, estado, resultado) VALUES (?, ?, 'controlar_dispositivo', '', ?, '', 'hecho', '')", t["id"], t["creado"], roto)
        self.assertEqual(lab.habitos.frecuentes(), ["¿Cómo está el clima?"])

    def test_que_no_ofrece(self):
        for herramienta, args in (("borrar_archivos", {"archivos": ["x"]}), ("controlar_dispositivo", {"id": "cover.garaje", "accion": "abrir"}), ("consola", {"comando": "x"})):
            self.assertEqual(self.con(*(("Hacé eso", n, "09:00", herramienta, args) for n in range(1, 8))).habitos.costumbres(), [], herramienta)
        self.assertEqual(self.con(*(("hola", n, "09:00") for n in range(1, 8))).habitos.costumbres(), [])
        lab = self.con(*(("¿Cómo está el clima?", n, "08:00") for n in range(1, 8)))
        [c] = lab.habitos.costumbres()
        self.assertEqual((c["tipo"], c["pedido"], lab.habitos.frecuentes()), ("programada", "¿Cómo está el clima?", ["¿Cómo está el clima?"]))
        with self.assertRaises(ValueError):
            lab.habitos.contestar("otra", True)

    def test_recordatorios_que_se_repiten(self):
        # Cinco días hasta el viernes son laborables. Hasta el domingo incluyen el fin de semana.
        ayer = date.today() - timedelta(days=1)
        for fin, repetir in ((4, "laborables"), (6, "diario")):
            with self.subTest(repetir):
                ultimo = ayer - timedelta(days=(ayer.weekday() - fin) % 7)
                lab = self.con()
                for n in range(5):
                    cuando = f"{ultimo - timedelta(days=n)}T22:00:00"
                    lab.memoria.poner_estado(lab.memoria.agendar("recordatorio", "Tomar la pastilla", cuando), "hecha")
                [c] = lab.habitos.costumbres()
                self.assertEqual((c["tipo"], c["repetir"]), ("recordatorio", repetir))
                self.assertIn("Ya te recordé «Tomar la pastilla» 5 días", c["texto"])

    def test_a_que_hora_empieza(self):
        self.assertEqual(self.con().habitos.temprano(), (9, 0))
        lab = self.con(*(("hola", n, h) for n in range(1, 6) for h in ("02:00", "11:20", "18:00")))
        self.assertEqual(lab.habitos.temprano(), (11, 20))
        lab.trabajo.pedido = "recordame mañana comprar pan"
        self.assertIn("mañana a las 11:20", lab.usar("crear_recordatorio", texto="Comprar pan", cuando="mañana").texto)


if __name__ == "__main__":
    unittest.main()
