"""El diagnóstico de la PC, las mediciones y lo que ocupa lugar. Con datos preparados, y también con esta PC de verdad."""

import os
import random
import subprocess
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from comun import CarpetaDePrueba, Laboratorio

from windows import medicion, salud


def suceso(origen, numero, nivel=2, hace_horas=1, **datos):
    cuando = (datetime.now(timezone.utc) - timedelta(hours=hace_horas)).strftime("%Y-%m-%dT%H:%M:%S.1234567Z")
    campos = "".join(f"<Data Name='{n}'>{v}</Data>" for n, v in datos.items())
    return (f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><Provider Name='{origen}'/><EventID>{numero}</EventID>"
            f"<Level>{nivel}</Level><TimeCreated SystemTime='{cuando}'/></System><EventData>{campos}</EventData></Event>")


def niveles(hallados):
    return [h.nivel for h in hallados]


class Salud(unittest.TestCase):
    def errores(self, *sucesos, dias=14):
        salidas = [SimpleNamespace(stdout="\n".join(sucesos)), SimpleNamespace(stdout="")]
        with mock.patch.object(salud.subprocess, "run", side_effect=salidas):
            return salud.errores(dias)

    def test_errores_de_windows(self):
        r = self.errores(suceso("Microsoft-Windows-WER-SystemErrorReporting", 1001, param1="0x00000133 (0x1, 0x2)"),
                         suceso("Application Error", 1000, AppName="juego.exe"), suceso("Application Error", 1000, 2, 30, AppName="juego.exe"),
                         suceso("Microsoft-Windows-DistributedCOM", 10016, 3), suceso("EventLog", 6008), suceso("Rarito", 77))
        textos = "\n".join(h.que for h in r)
        self.assertIn("Hubo una pantalla azul (0x00000133): una vez", textos)
        self.assertIn("Se cerró por un error: juego.exe: 2 veces, la última hoy", textos.replace("ayer", "hoy"))
        self.assertIn("Rarito 77 (1)", textos)  # lo que no conoce lo muestra, sin inventar qué es
        self.assertNotIn("DistributedCOM", textos)
        self.assertNotIn("6008", textos)
        self.assertEqual([h.nivel for h in r if h.clave], [salud.GRAVE])  # solo lo grave se avisa sin que pregunte

    def test_apagon_o_pantalla_azul(self):
        self.assertIn("se apagó de golpe", self.errores(suceso("Microsoft-Windows-Kernel-Power", 41, 1, BugcheckCode="0"))[0].que)
        self.assertIn("pantalla azul (código 0x116)", self.errores(suceso("Microsoft-Windows-Kernel-Power", 41, 1, BugcheckCode="278"))[0].que)

    def test_sin_errores(self):
        self.assertEqual(niveles(self.errores()), [salud.BIEN])
        self.assertEqual(niveles(self.errores(*[suceso("Microsoft-Windows-DNS-Client", 1014, 3)] * 3)), [salud.BIEN])  # alguna vez es normal
        self.assertEqual(niveles(self.errores(*[suceso("Microsoft-Windows-DNS-Client", 1014, 3)] * 9)), [salud.ATENCION])
        self.assertEqual(niveles(self.errores("<basura")), [salud.BIEN])

    def discos(self, estado, libre=0.5, tipo=4):
        def wmi(consulta, _=None):
            if "PhysicalDisk" in consulta:
                return [{"DeviceId": "0", "FriendlyName": "Disco X ", "MediaType": tipo, "HealthStatus": estado, "Size": "1"}]
            return [{"DiskNumber": 0, "DriveLetter": 67}] if "Partition" in consulta else [{"DriveLetter": 67, "HealthStatus": 0}]
        total = 500 * 2**30
        with mock.patch.multiple(salud, _wmi=wmi), mock.patch.object(salud.equipo, "unidades", lambda: ["C:"]), \
                mock.patch.object(salud.equipo.shutil, "disk_usage", lambda _: (total, 0, int(total * libre))), \
                mock.patch.dict(os.environ, SystemDrive="C:"):
            return salud.discos()

    def test_discos(self):
        self.assertEqual(set(niveles(self.discos(0))), {salud.BIEN})
        malo = self.discos(2)[0]
        self.assertEqual((malo.nivel, malo.clave), (salud.GRAVE, "disco-Disco X "))
        self.assertIn("(C:)", malo.que)
        self.assertIn("Copia hoy", malo.consejo)
        self.assertIn(salud.GRAVE, niveles(self.discos(0, 0.01)))
        self.assertIn(salud.ATENCION, niveles(self.discos(0, 0.08)))
        self.assertIn("mecánico", " ".join(h.que for h in self.discos(0, tipo=3)))

    def conexion(self, router, afuera, ms=20, adaptador="Ethernet"):
        def lugar(perdidos):
            return {"perdidos": perdidos, "de": 40, "ms": None if perdidos == 100 else ms}
        m = {"adaptador": adaptador, "mbps": 1000, "afuera": lugar(afuera), **({} if router is None else {"router": lugar(router)})}
        with mock.patch.object(salud, "medir_conexion", lambda _: m):
            return salud.conexion()[0]

    def test_de_quien_es_el_problema_de_internet(self):
        self.assertEqual(self.conexion(0, 0).nivel, salud.BIEN)
        self.assertIn("proveedor", self.conexion(0, 40).consejo)
        self.assertEqual(self.conexion(0, 40).nivel, salud.GRAVE)
        self.assertIn("Es de tu casa", self.conexion(30, 40).consejo)
        self.assertNotIn("proveedor", self.conexion(100, 40).consejo)  # el router no contesta estas pruebas: no se sabe de quién es
        self.assertIn("No hay internet", self.conexion(0, 100).que)
        with mock.patch.object(salud, "medir_conexion", lambda _: None):
            self.assertIn("no está conectada", salud.conexion()[0].que)

    def test_memoria(self):
        def con(*modulos):
            with mock.patch.object(salud, "_wmi", lambda *_: [{"Capacity": str(g * 2**30), "Speed": s, "ConfiguredClockSpeed": v} for g, s, v in modulos]):
                return salud.memoria()
        self.assertEqual(niveles(con((16, 3200, 3200), (16, 3200, 3200))), [salud.BIEN])
        lenta = con((16, 3200, 2133), (16, 3200, 2133))[0]
        self.assertEqual((lenta.nivel, "XMP" in lenta.consejo), (salud.ATENCION, True))
        self.assertEqual(con(), [])

    def test_esta_pc(self):
        """De verdad, todas las áreas juntas: ninguna falla, ninguna se cuelga y todas dicen algo."""
        t0 = time.monotonic()
        todo = salud.revisar()
        self.assertLess(time.monotonic() - t0, 25)
        self.assertEqual(set(todo), set(salud.AREAS))
        for area, hallados in todo.items():
            for h in hallados:
                self.assertIn(h.nivel, (salud.GRAVE, salud.ATENCION, salud.BIEN))
                self.assertTrue(h.que and (h.nivel == salud.BIEN or h.consejo or area == "errores"), (area, h))
        self.assertIn("Spooler", salud.servicios("cola de impresion")[0].que)
        self.assertIn("explorer.exe", " ".join(h.que for h in salud.procesos("explorer")))
        self.assertIn("Plan de energía", salud.configuracion())


class Mediciones(unittest.TestCase):
    def test_el_ruido_no_es_mejora(self):
        azar = random.Random(7)

        def medida(centro, ruido, n=5):
            return {"disco": [azar.gauss(centro, ruido) for _ in range(n)]}
        falsas = sum(medicion.comparar(medida(500, 25), medida(500, 25))[0]["clara"] for _ in range(300))
        self.assertLess(falsas, 15)  # menos de 1 de cada 20 veces ve algo donde no hay nada
        f = medicion.comparar(medida(500, 10), medida(700, 10))[0]
        self.assertEqual((f["clara"], f["mejor"], round(f["cambio"] / 10)), (True, True, 4))
        self.assertFalse(medicion.comparar(medida(500, 1), medida(510, 1))[0]["clara"])  # 2 %: aunque sea cierto, no se nota
        self.assertEqual(medicion.comparar({"disco": [1, 2]}, {"disco": [1, 2]}), [])  # con dos datos no se puede decir nada
        calor = medicion.comparar({"gpu_grados": [60, 61, 60]}, {"gpu_grados": [75, 76, 75]})[0]
        self.assertIs(calor["mejor"], False)
        self.assertIsNone(medicion.comparar({"gpu": [20, 21, 20]}, {"gpu": [75, 76, 75]})[0]["mejor"])

    def test_de_verdad(self):
        lab = Laboratorio()
        m = lab.mediciones.medir("antes", "carga")
        self.assertEqual(set(m["datos"]), {"un_nucleo", "nucleos", "memoria", "disco"})
        self.assertTrue(all(len(v) == 5 and min(v) > 0 for v in m["datos"].values()), m)
        self.assertEqual(list(lab.carpeta.glob("medir-*")), [])  # el archivo de prueba no queda
        self.assertIn("Plan de energía", m["configuracion"])
        u = lab.mediciones.medir("uso", "uso", 3)
        self.assertGreaterEqual(len(u["datos"]["cpu"]), 2)
        with self.assertRaisesRegex(ValueError, "mismo tipo"):
            lab.mediciones.comparar(m["id"], u["id"])
        lab.mediciones.borrar(u["id"])
        self.assertEqual(len(lab.mediciones.lista()), 1)

    def test_con_la_herramienta(self):
        lab = Laboratorio()
        valores = iter([500, 700])

        def carga(*_):
            v = next(valores)
            return {"disco": [v, v + 1, v - 1, v, v]}
        planes = iter([{"Plan de energía": "Equilibrado"}, {"Plan de energía": "Alto rendimiento"}])
        with mock.patch.object(medicion, "carga", carga), mock.patch.object(medicion.salud, "configuracion", lambda: next(planes)):
            r = lab.usar("medir_rendimiento", nombre="antes", tipo="carga")
            self.assertIn("vuelve a medir", r.texto)
            r = lab.usar("medir_rendimiento", lab.nuevo(), nombre="después", tipo="carga", comparar_con="Antes")
            self.assertIn("+40 %, mejor", r.texto)
            self.assertIn("Plan de energía: de Equilibrado a Alto rendimiento", r.texto)
        self.assertIn("no hay una medición", lab.usar("medir_rendimiento", lab.nuevo(), nombre="x", tipo="uso", comparar_con="otra").texto)
        with mock.patch.object(lab.gaming, "activo", True):
            self.assertIn("estás jugando", lab.usar("medir_rendimiento", lab.nuevo(), nombre="x", tipo="carga").texto)

    def test_se_corta(self):
        t = Laboratorio().nuevo("medí")
        t.cancelar()
        with self.assertRaises(BaseException):
            medicion.uso(30, t.comprobar)


class Diagnostico(unittest.TestCase):
    def test_herramienta(self):
        lab = Laboratorio()
        malo = salud.Hallazgo(salud.GRAVE, "Un disco avisó que va a fallar", "Copia hoy lo importante", "disco-1")
        with mock.patch.dict(salud.AREAS, discos=lambda: [salud.Hallazgo(salud.BIEN, "C: tiene lugar"), malo]):
            r = lab.usar("diagnosticar_pc", tema="discos")
        self.assertTrue(r.ok, r.texto)
        self.assertTrue(r.texto.startswith("GRAVE: Un disco avisó"), r.texto)
        self.assertIn("Copia hoy", r.dicho)
        self.assertEqual(lab.preguntas, [])  # mirar no necesita permiso
        with mock.patch.dict(salud.AREAS, discos=lambda: 1 / 0):
            self.assertFalse(lab.usar("diagnosticar_pc", lab.nuevo(), tema="discos").ok)
        self.assertIn("falta el nombre", lab.usar("diagnosticar_pc", lab.nuevo(), tema="procesos").texto)
        self.assertIn("Spooler", lab.usar("diagnosticar_pc", lab.nuevo(), tema="servicios", buscar="spooler").texto)

    def test_aviso_diario(self):
        lab = Laboratorio()
        malo = salud.Hallazgo(salud.GRAVE, "Un disco avisó que va a fallar", "Copia hoy lo importante", "disco-1")
        revisado = {"discos": [malo, salud.Hallazgo(salud.ATENCION, "Algo menor")]}

        def avisos():
            return [e for e in lab.eventos if e["tipo"] == "aviso"]
        with mock.patch.object(salud, "revisar", lambda areas: revisado):
            lab.guardia.revisar()
            self.assertIsNone(lab.memoria.meta("salud_dia"))  # recién encendida todavía no mira
            lab.guardia._desde = 0
            with mock.patch.object(lab.gaming, "activo", True):
                lab.guardia.revisar()
                self.assertIsNone(lab.memoria.meta("salud_dia"))
            lab.guardia.revisar()
            lab.hasta(avisos)
            self.assertIn("va a fallar. Copia hoy lo importante.", avisos()[0]["texto"])
            lab.guardia.revisar()
            lab.guardia.mirar()  # al día siguiente, con el mismo problema
            self.assertEqual(len(avisos()), 1)
            revisado["errores"] = [salud.Hallazgo(salud.GRAVE, "Hubo una pantalla azul", "", "azul-2")]
            lab.guardia.mirar()
            self.assertEqual(len(avisos()), 2)
        lab.ajustes.cambiar("avisos.salud", False)
        lab.memoria.meta("salud_dia", "2020-01-01")
        with mock.patch.object(lab.guardia, "mirar", side_effect=AssertionError):
            lab.guardia.revisar()
        self.assertEqual(lab.memoria.meta("salud_dia"), "2020-01-01")
        lab.ajustes.cambiar("avisos.salud", True)


class Espacio(unittest.TestCase):
    def test_repetidos(self):
        lab = Laboratorio()
        with CarpetaDePrueba() as c:
            (c / "fotos").mkdir()
            grande, chico = os.urandom(400_000), os.urandom(110_000)
            (c / "fotos" / "playa.jpg").write_bytes(grande)
            (c / "playa (1).jpg").write_bytes(grande)
            (c / "playa - copia.jpg").write_bytes(grande)
            (c / "a.bin").write_bytes(chico)
            (c / "b.bin").write_bytes(chico)
            # Mismo tamaño, y el principio y el final iguales: solo la huella completa los distingue.
            (c / "distinto.jpg").write_bytes(grande[:200_000] + bytes([grande[200_000] ^ 1]) + grande[200_001:])
            (c / "minimo.txt").write_text("hola")
            (c / "minimo2.txt").write_text("hola")
            os.link(c / "a.bin", c / "mismo archivo.bin")  # otro nombre del mismo: no ocupa más
            r = lab.usar("ver_espacio", carpeta=str(c), buscar="repetidos")
            self.assertTrue(r.ok, r.texto)
            self.assertIn("2 archivos están repetidos", r.texto)
            self.assertIn("conservaría " + str(c / "fotos" / "playa.jpg"), r.texto)
            self.assertNotIn("distinto", r.texto)
            self.assertNotIn("minimo", r.texto)
            self.assertIn("se liberan 889 KB", r.texto)
            self.assertNotIn("mismo archivo.bin", r.texto)
            lab.permisos.agregar_regla("bloqueada", None, "carpeta", str(c / "fotos"), "fotos")
            self.assertNotIn(str(c / "fotos"), lab.usar("ver_espacio", lab.nuevo(), carpeta=str(c), buscar="repetidos").texto)

    def test_grandes(self):
        lab = Laboratorio()
        with CarpetaDePrueba() as c:
            (c / "videos").mkdir()
            (c / "videos" / "largo.mp4").write_bytes(bytes(3_000_000))
            (c / "nota.txt").write_text("hola")
            r = lab.usar("ver_espacio", carpeta=str(c), buscar="grandes")
            self.assertIn("videos\\: 3 MB", r.texto)
            self.assertIn("videos\\largo.mp4: 3 MB", r.texto)
            subprocess.run(["cmd", "/c", "mklink", "/J", str(c / "vuelta"), str(c)], capture_output=True, check=True)  # un acceso a sí misma
            try:
                self.assertIn("en 2 archivos", lab.usar("ver_espacio", lab.nuevo(), carpeta=str(c), buscar="grandes").texto)
            finally:
                os.rmdir(c / "vuelta")
            (c / "vacia").mkdir()
            self.assertIn("está vacía", lab.usar("ver_espacio", lab.nuevo(), carpeta=str(c / "vacia"), buscar="grandes").texto)


if __name__ == "__main__":
    unittest.main()
