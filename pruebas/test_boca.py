"""Cómo se leen en voz alta los números, las horas y lo que no son palabras, y que la voz propia ande."""

import unittest
from array import array
from unittest import mock

from comun import CASA, ensayo

import boca
import perfiles_voz
from ajustes import Ajustes
from windows import habla

SE_LEE = {
    "Son las 15:30 y hay 23 grados.": "Son las quince y treinta y hay veintitrés grados.",
    "A las 9:05 y a las 21:00": "A las nueve y cinco y a las veintiuna",
    "A la 1:15 hs": "A la una y quince",
    "Tu PC usa 7,4 GB de los 12 GB de la placa.": "Tu PC usa siete coma cuatro gigas de los doce gigas de la placa.",
    "Queda 1 GB": "Queda un giga",
    "Te sale $3.500, un 25 % menos.": "Te sale tres mil quinientos pesos, un veinticinco por ciento menos.",
    "Vale US$ 1.250.000": "Vale un millón doscientos cincuenta mil dólares",
    "Vale 2000000 $": "Vale dos millones de pesos",
    "La RTX 3060 está a 60 °C.": "La RTX treinta sesenta está a sesenta grados.",
    "La RX 7900 y la GTX 1650": "La RX setenta y nueve cien y la GTX dieciséis cincuenta",
    "El 24/12 a las 8:00 tienes turno, y el 1/1/2027 no.": "El veinticuatro de diciembre a las ocho tienes turno, y el primero de enero de dos mil veintisiete no.",
    "Usa 1/2 taza y 1/2 litro": "Usa media taza y medio litro",
    "El 2026-12-26 a las 9:05": "El veintiséis de diciembre de dos mil veintiséis a las nueve y cinco",
    "Hace -3 °C y ayer −1 °C": "Hace menos tres grados y ayer menos un grado",
    "Queda 1.0 GB y hay 1,5 GB en uso": "Queda un giga y hay uno coma cinco gigas en uso",
    "La CPU, la GPU y la VRAM": "La ce pe u, la ge pe u y la memoria de video",
    "21.2 GB y 1.000 MB": "veintiuno coma dos gigas y mil megas",
    "Hay 3 archivos .txt y 1 .pdf.": "Hay tres archivos punto te equis te y un punto pe de efe.",
    "Abrí informe.docx": "Abrí informe punto de o ce equis",
    "Está en C:\\Users\\Ana\\Documentos.": "Está en Documentos.", "Me creó @Joakxx7": "Me creó Joakxx siete",
    "Usa ctrl+shift+f12.": "Usa control más shift más efe doce.",
    "Es la versión 3.0.0": "Es la versión tres punto cero punto cero",
    "Tienes 1 tarea, 21 horas y 31 días": "Tienes una tarea, veintiuna horas y treinta y un días",
    "Hay 200 imágenes y 200 programas": "Hay doscientas imágenes y doscientos programas",
    "Hace -3 grados": "Hace menos tres grados",
    "Entre 10-15 minutos": "Entre diez a quince minutos",
    "Son 0,05 kWh": "Son cero coma cero cinco kilovatios hora",
    "Va a 1920x1080": "Va a mil novecientos veinte por mil ochenta",
    "El 1º y la 2ª": "El primer y la segunda",
    "Descarga a 0,2 MB/s": "Descarga a cero coma dos megas por segundo",
    "Soy ORION, tu asistente.": "Soy Orión, tu asistente.",
    "Entra en youtube.com": "Entra en youtube punto com",
    "Marca 0800": "Marca cero ocho cero cero",
    "2 + 2 = 4": "dos más dos es cuatro",
    "El MP3 y el F5": "El MP tres y el F cinco",
    "Son 100, 101 y 1.000": "Son cien, ciento uno y mil",
    "Sin nada raro que cambiar, ¿sí?": "Sin nada raro que cambiar, ¿sí?"}


class Leer(unittest.TestCase):
    def test_en_voz_alta(self):
        for escrito, dicho in SE_LEE.items():
            with self.subTest(escrito):
                self.assertEqual(boca.para_decir(escrito), dicho)

    def test_no_quedan_numeros(self):
        for n in (*range(0, 1200), 1999, 2026, 10000, 21021, 100000, 999999, 1000000, 21000001, 10**9, 10**12):
            self.assertRegex(boca.en_palabras(n), r"^[a-záéíóú ]+$")
        for raro in ("192.168.0.1", "12.34.5", "1.2.3.4.5", "3,14159", "99:99", "45/99", "007", "1e10", "x86", "4K", "5700X", "12:30:15"):
            self.assertNotRegex(boca.para_decir(raro), r"\d{3,}")


@unittest.skipUnless(boca.Boca({"voz": "7"}).disponible, "la voz de ORION no está instalada")
class Hablar(unittest.TestCase):
    def setUp(self):
        self.b = boca.Boca(Ajustes(CASA / "boca"))
        self.addCleanup(self.b.cerrar)

    def test_perfiles_y_mezcla(self):
        import ajustes
        a = Ajustes(CASA / "mezclador")
        b = boca.Boca(a)
        self.addCleanup(b.cerrar)
        fuente = ensayo(self).archivo("Documentos/estilo.json")
        vectores = perfiles_voz.mezclar(ajustes.OIDO / "voz", (1, 3, 50))
        perfiles_voz.guardar(fuente, *vectores)
        perfiles_voz.importar(fuente, a.perfil_voz)
        self.assertEqual(perfiles_voz.leer(a.perfil_voz), vectores)
        for nombre in ("relator", "calma", "narrador", "mezcla:5:8:75", "importada", "7"):
            a.cambiar("voz", nombre)
            audio, ritmo = b.decir("Prueba de voz local.")
            self.assertGreater(len(audio), ritmo)
            self.assertGreater(max(map(abs, array("h", audio))), 1000)
            self.assertEqual(b._voz.cuantas, 10 if nombre == "7" else 1)

    def test_rechaza_perfiles_invalidos(self):
        origen = CASA / "perfil-invalido.json"
        origen.write_text('{"style_dp": {}, "style_ttl": {"dims": [2, 3, 4]}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            perfiles_voz.leer(origen)
        with self.assertRaises(ValueError):
            perfiles_voz.importar(CASA / "programa.exe", CASA / "perfil.json")
        for v in ("mezcla:1:2:-1", "mezcla:3:5:101", "mezcla:12:4:7"):
            with self.assertRaises(ValueError):
                Ajustes.validar("voz", v)

    def test_dice_y_se_suelta(self):
        self.b.descansar()  # sin haber hablado no pasa nada
        pcm, ritmo = self.b.decir("Listo, ya está.")
        largo = len(pcm) / 2 / ritmo
        self.assertTrue(0.5 < largo < 4, largo)
        self.assertGreater(max(map(abs, array("h", pcm))), 3000)  # suena
        rapida, _ = self.b.decir("Listo, ya está.", velocidad=1.5)
        self.assertLess(len(rapida), len(pcm))
        self.b._usada -= 300
        self.b.descansar()
        self.assertIsNone(self.b._voz)
        self.assertTrue(self.b.decir("Sigo acá.", quien=2)[0])  # y vuelve sola

    def test_el_tono_sube_y_baja_sin_cambiar_la_velocidad(self):
        frase = "Hola, soy ORION."
        pcm, ritmo = self.b.decir(frase)
        agudo, r_agudo = self.b.decir(frase, tono=4)
        grave, r_grave = self.b.decir(frase, tono=-4)
        self.assertGreater(r_agudo, ritmo)  # más agudo: se reproduce a más muestras por segundo
        self.assertLess(r_grave, ritmo)     # más grave: a menos
        dur = lambda p, r: len(p) / 2 / r
        for otro, ro in ((agudo, r_agudo), (grave, r_grave)):
            self.assertLess(abs(dur(otro, ro) - dur(pcm, ritmo)), max(0.7, dur(pcm, ritmo) * 0.45))  # habla casi igual de rápido

    def test_avisa_con_la_ventana_cerrada(self):
        with mock.patch.object(habla, "sonar") as sonar, mock.patch.object(habla, "decir") as windows:
            self.b.en_voz_alta("Recordatorio: apagar el horno")
            sonar.assert_called_once()
            windows.assert_not_called()
            with mock.patch.object(self.b, "decir", side_effect=RuntimeError("no se pudo cargar")), self.assertLogs(level="ERROR"):
                self.b.en_voz_alta("Otro aviso")
            windows.assert_called_once_with("Otro aviso")  # si la propia falla, avisa igual
            self.b._ajustes.cambiar("voz", "windows")
            self.b.en_voz_alta("Uno más")
            self.assertEqual((sonar.call_count, windows.call_count), (1, 2))


if __name__ == "__main__":
    unittest.main()
