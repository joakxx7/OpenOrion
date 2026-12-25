"""Cuándo «dejó de trabajar», y qué se hace con eso. Los seis primeros casos son los de la revisión independiente (25/12/2026).

Que no se haya podido medir no es que esté quieto, y que esté quieto no es que haya terminado bien.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from comun import Laboratorio, apartar
from test_aprendizaje import Base, hechas, probar, probar_borrar, probar_lento

from cerebro import condiciones
from cerebro.planificacion import Paso, Plan
from windows import carpetas, equipo

setUpModule, tearDownModule = apartar(probar, probar_borrar, probar_lento)


def midiendo(**como):
    """Lo que diría Windows de esos procesos."""
    return {"procesos": 1, "sin_medir": 0, "cambian": 0, "cpu": 0, "placa": 0, "disco": 0, **como}


class Quieto(unittest.TestCase):
    def ver(self, *medidas, abiertos=("compiler.exe",)):
        self.miradas = mock.Mock(side_effect=[*medidas] * 3 if len(medidas) == 1 else medidas)
        with mock.patch.object(condiciones, "_exes", return_value=set(abiertos)), mock.patch.object(equipo, "actividad", self.miradas):
            return condiciones._quieto("Compiler")

    def test_actividad_alta(self):
        self.assertIs(self.ver(midiendo(cpu=24))[0], False)

    def test_actividad_baja(self):
        self.assertIs(self.ver(midiendo(cpu=0.2))[0], True)
        self.assertEqual(self.miradas.call_count, 3)

    def test_medicion_ausente(self):
        for medida in (midiendo(sin_medir=1), midiendo(procesos=0), midiendo(procesos=3, sin_medir=1)):
            bien, dice = self.ver(medida)
            self.assertIsNone(bien, medida)
            self.assertIn("no puedo medir", dice)

    def test_cerrado(self):
        bien, dice = self.ver(abiertos=())
        self.assertIs(bien, True)
        self.assertRegex(dice, "está cerrado, pero .*no confirma")

    def test_no_suponer_que_cpu_baja_es_fin(self):
        _, dice = self.ver(midiendo(cpu=0.1))
        self.assertNotRegex(dice.lower(), "trabajar|terminó")
        self.assertIn("no confirma que haya terminado bien", dice)

    def test_la_placa_y_el_disco_tambien_trabajan(self):
        """Un video se exporta en la placa, y una descarga casi no usa el procesador."""
        for medida, que in ((midiendo(cpu=1, placa=93), "placa"), (midiendo(disco=4), "MB por segundo"), (midiendo(cambian=2), "sigue trabajando")):
            bien, dice = self.ver(medida)
            self.assertIs(bien, False, medida)
            self.assertIn(que, dice)

    def test_un_respiro_no_alcanza(self):
        self.assertIs(self.ver(midiendo(), midiendo(), midiendo(cpu=30))[0], False)

    def test_si_windows_no_dice_que_hay_abierto(self):
        with mock.patch.object(equipo, "procesos", return_value={}):
            for cual in ("programa_quieto", "programa_cerrado", "programa_abierto"):
                self.assertIsNone(condiciones.se_cumple(cual, "Discord")[0], cual)


class DeVerdad(unittest.TestCase):
    """Con procesos propios, sin ventana."""

    def abrir(self, *orden):
        p = subprocess.Popen(orden, creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(lambda: (subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True), p.wait()))
        return p

    def test_trabaja_un_hijo_con_otro_nombre(self):
        """Así compila Visual Studio: él no hace nada, y trabajan los que abre."""
        nuevo = self.abrir("cmd.exe", "/c", sys.executable, "-c", "while True: pass")
        equipo.time.sleep(0.5)
        todos = equipo._corriendo
        with mock.patch.object(equipo, "_corriendo", lambda: [x for x in todos() if x[2] != "cmd.exe" or x[0] == nuevo.pid]):
            a = equipo.actividad({"cmd.exe"}, 0.6)
        self.assertGreater(a["cpu"], 2, a)
        self.assertGreaterEqual(a["procesos"], 2)
        self.assertEqual(a["sin_medir"], 0)

    def test_lo_que_no_se_deja_mirar_se_dice(self):
        with mock.patch.object(equipo, "_gastado", return_value=None):
            a = equipo.actividad({Path(sys.executable).name.lower()}, 0.1)
        self.assertGreater(a["procesos"], 0)
        self.assertEqual(a["sin_medir"], a["procesos"])

    def test_un_archivo_a_medio_escribir(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "video.mp4")
            with open(p, "wb") as f:
                f.write(b"x")
                f.flush()
                self.assertTrue(carpetas.lo_escriben(p))
                with mock.patch.object(carpetas, "ubicar", return_value=p), mock.patch.object(carpetas, "autorizadas"), mock.patch.object(condiciones, "servicios"):
                    self.assertEqual(condiciones._archivo("video.mp4"), (False, "video.mp4 todavía se está escribiendo"))
            with open(p, "rb"):  # leerlo no es escribirlo
                self.assertFalse(carpetas.lo_escriben(p))


class QuienesLoUsan(Base):
    def esperando(self, *respuestas):
        """Cada vez que se mira, la siguiente; la última se repite."""
        van = list(respuestas)
        return mock.patch.object(condiciones, "se_cumple", lambda cual, valor: van.pop(0) if len(van) > 1 else van[0])

    def plan(self, lab, *pasos, condicion="programa_quieto", minutos=1):
        espera = Paso("Esperar", tipo="esperar", argumentos={"condicion": condicion, "valor": "HandBrake", "minutos": minutos})
        with mock.patch.object(condiciones, "_OTRA_VEZ", 0.01):
            id = lab.trabajos.encolar("Avisar", plan=Plan("Avisar", [espera, *pasos], fijo=True))
            self.assertTrue(lab.hasta(lambda: not lab.trabajos.activos() and lab.trabajos.uno(id)["estado"] not in ("en cola", "en curso")))
        return lab.trabajos.uno(id)

    QUIETO = (True, "HandBrake casi no tiene actividad, pero eso no confirma que haya terminado bien")

    def test_el_aviso_no_da_por_terminado(self):
        for dicho in ("Terminó la exportación.", "Tu video está listo", "La compilación finalizó", "Ya está el render"):
            with self.esperando(self.QUIETO):
                r = self.plan(Laboratorio(), Paso(dicho, tipo="decir"))["respuesta"]
            self.assertNotIn(dicho.strip("."), r)
            self.assertIn("no confirma que haya terminado bien", r)

    def test_lo_que_no_afirma_nada_se_dice_igual(self):
        with self.esperando(self.QUIETO):
            self.assertIn("A cenar", self.plan(Laboratorio(), Paso("A cenar", tipo="decir"))["respuesta"])

    def test_con_una_prueba_de_verdad_si_lo_dice(self):
        with self.esperando((True, "video.mp4 ya está")):
            self.assertIn("Terminó la exportación", self.plan(Laboratorio(), Paso("Terminó la exportación.", tipo="decir"), condicion="archivo_existe")["respuesta"])

    def test_sin_medicion_no_se_hace_lo_que_sigue(self):
        with self.esperando((None, "no puedo medir si HandBrake está trabajando")):
            fila = self.plan(Laboratorio(), Paso("Probar A", tipo="accion", herramienta="probar", argumentos={"que": "A"}), minutos=0.005)
        self.assertEqual(hechas, [])
        self.assertNotEqual(fila["estado"], "hecho")

    def test_tiene_que_seguir_quieto(self):
        """Entre una parte y la siguiente también para un rato."""
        t = mock.Mock()
        with mock.patch.object(condiciones, "se_cumple", side_effect=[self.QUIETO, (False, "sigue"), self.QUIETO, self.QUIETO]) as mira:
            self.assertEqual(condiciones.esperar("programa_quieto", "HandBrake", t, 1), self.QUIETO)
        self.assertEqual(mira.call_count, 4)

    def test_borrar_despues_de_esperar_pide_permiso(self):
        lab = Laboratorio("no")
        with self.esperando(self.QUIETO):
            self.plan(lab, Paso("Borrar el original", tipo="accion", herramienta="probar_borrar", argumentos={"que": "original"}))
        self.assertEqual((hechas, len(lab.preguntas)), ([], 1))

    def test_una_rutina_no_sale_porque_no_se_pudo_mirar(self):
        """cerrado, no se pudo mirar, cerrado: no se cerró nada en el medio."""
        lab = Laboratorio()
        lab.rutinas.guardar({"nombre": "Prueba", "pasos": [{"tipo": "accion", "herramienta": "probar", "argumentos": {"que": "A"}}],
                             "cuando": {"evento": "programa_cerrado", "valor": "HandBrake", "cada": 0}})
        for ve, veces in ((None, 0), (True, 0), (None, 0), (True, 0), (False, 0), (None, 0), (True, 1)):
            with mock.patch.object(condiciones, "se_cumple", return_value=(ve, "")):
                lab.rutinas.revisar()
            self.assertTrue(lab.hasta(lambda: not lab.trabajos.activos()))
            self.assertEqual(len(hechas), veces, (ve, veces))

    def test_si_ya_esta_quieto_lo_dice_sin_prometer(self):
        lab = Laboratorio()
        with self.esperando(self.QUIETO):
            r = lab.usar("avisar_cuando", condicion="programa_quieto", valor="HandBrake", mensaje="Terminó la exportación")
        self.assertIn("no confirma que haya terminado bien", r.texto)


class LasDeMentira(unittest.TestCase):
    def test_no_quedan_para_los_demas(self):
        import test_largas
        import test_rutinas
        from herramientas import base
        for f in (test_largas.paso_de_prueba, test_largas.compilar_de_prueba, test_rutinas.probar_cerrar):
            self.assertNotIn(f.__name__, base.todas)


if __name__ == "__main__":
    unittest.main()