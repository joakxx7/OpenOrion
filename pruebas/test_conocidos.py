"""Google, YouTube, Spotify, Word y los sitios de todos los días, sin el modelo."""

import unittest
from unittest import mock

from comun import ensayo

import idiomas
from cerebro import conocidos, decision, ordenes
from herramientas import misiones, programas
from windows import documentos


class SinModelo(unittest.TestCase):
    """De punta a punta en el Windows simulado: si llegara a preguntarle al modelo, falla."""

    def setUp(self):
        self.e = ensayo(self)
        programas.olvidar()
        self.addCleanup(programas.olvidar)

    def sin(self, *cuales):
        """Como si esos programas no estuvieran instalados."""
        programas._lista_apps()
        programas._apps = [x for x in programas._apps if x[0] not in cuales]

    def pide(self, dicho, respuesta=None, estado="hecho", **datos):
        self.e.pc.abiertas[:] = [v for v in self.e.pc.abiertas if v.exe not in ("chrome.exe", "brave.exe")]  # una página igual a la de antes no cambia el título, y se la espera
        t = self.e.decir(dicho, **datos)
        self.assertEqual(self.e.modelo.pedidos, [], dicho)
        self.assertEqual(t.estado, estado, (dicho, t.respuesta))
        if respuesta is not None:
            self.assertEqual(t.respuesta, respuesta, dicho)
        return t

    def test_abre_sitios_y_busca(self):
        for dicho, url, respuesta in (
                ("Abrí YouTube", "https://www.youtube.com", "Listo, abrí YouTube."),
                ("¿Me abrís Instagram, por favor?", "https://www.instagram.com", "Listo, abrí Instagram."),
                ("buscá recetas de pan en Google", "https://www.google.com/search?q=recetas+de+pan", "Listo, busqué «recetas de pan» en Google."),
                ("Googleá cuánto mide la Torre Eiffel", "https://www.google.com/search?q=cu%C3%A1nto+mide+la+Torre+Eiffel", "Listo, busqué «cuánto mide la Torre Eiffel» en Google."),
                ("buscá en google imágenes de gatos", "https://www.google.com/search?udm=2&q=gatos", "Listo, busqué «gatos» en Google Imágenes."),
                ("buscá el obelisco en google maps", "https://www.google.com/maps/search/el%20obelisco", "Listo, busqué «el obelisco» en Google Maps."),
                ("buscá rock y pop de los 80 en youtube", "https://www.youtube.com/results?search_query=rock+y+pop+de+los+80", "Listo, busqué «rock y pop de los 80» en YouTube."),
                ("entrá a www.ejemplo.com.ar", "https://www.ejemplo.com.ar", "Listo, abrí ejemplo.com.ar.")):
            self.e.pc.paginas.clear()
            self.pide(dicho, respuesta)
            self.assertEqual(self.e.pc.paginas, [url], dicho)

    def test_en_el_navegador_que_nombro(self):
        for dicho in ("Abre Brave y busca en YouTube, tortas fritas.", "Abre Brave, agarra YouTube y busca tortas fritas", "buscá tortas fritas en YouTube con Brave",
                      "Bueno, ahora sí, qué lindo día. Entra a Brave, abrí YouTube y busca tortas fritas."):
            self.e.pc.paginas.clear()
            self.pide(dicho, "Listo, busqué «tortas fritas» en YouTube.", voz=True)
            self.assertEqual((self.e.pc.paginas, self.e.pc.activa.programa), (["https://www.youtube.com/results?search_query=tortas+fritas"], "Brave"), dicho)
        self.assertEqual(self.e.pc.de("Google Chrome"), [])
        self.assertIn("Como Opera no está instalado, usé", self.pide("abrí YouTube en Opera").respuesta)

    def test_pone_musica_en_youtube(self):
        self.e.web.paginas["https://www.youtube.com/watch?v=abc123"] = ("Queen - Bohemian Rhapsody (canción oficial)", "", "")
        for dicho in ("poné Bohemian Rhapsody en YouTube", "abrí YouTube y poné Bohemian Rhapsody", "buscá Queen en YouTube y reproducí una de sus canciones, la que más te guste a ti", "poneme una canción de Queen"):
            self.e.pc.paginas.clear()
            self.pide(dicho, "Te puse «Queen - Bohemian Rhapsody (canción oficial)».")
            self.assertEqual(self.e.pc.paginas, ["https://www.youtube.com/watch?v=abc123"], dicho)

    def test_spotify_instalado_y_sin_instalar(self):
        self.pide("abrí Spotify y poné Soda Stereo")
        self.assertEqual((self.e.pc.paginas, self.e.pc.activa.programa), (["https://open.spotify.com/search/Soda%20Stereo"], "Spotify"))  # en el programa
        self.e.pc.paginas.clear()
        self.sin("Spotify")
        self.assertIn("Spotify no está instalado en esta PC, te abrí el de internet", self.pide("abrí Spotify").respuesta)
        self.pide("poné música en Spotify")
        self.assertEqual(self.e.pc.paginas, ["https://open.spotify.com"] * 2)
        self.assertEqual(self.e.pc.activa.programa, "Google Chrome")

    def test_un_documento_de_word(self):
        casa = self.e.carpetas["Documentos"]
        t = self.pide("creá un documento de Word llamado Compras que diga: pan, leche y cerrá la ventana")
        self.assertIn("creé «Compras» en Documentos y lo abrí con Microsoft Word", t.respuesta)
        self.assertEqual(documentos.leer(casa / "Compras.docx").strip(), "Pan, leche y cerrá la ventana")  # lo dictado no se cumple: se escribe
        self.pide("haceme un Word llamado Compras que diga nueces")
        self.assertEqual((documentos.leer(casa / "Compras.docx").strip(), documentos.leer(casa / "Compras (2).docx").strip()), ("Pan, leche y cerrá la ventana", "Nueces"))  # no pisa el que estaba
        self.pide("creá un documento de Word")
        self.assertTrue((casa / "Documento.docx").exists())
        self.assertTrue(self.e.usar("deshacer_ultimo").ok)

    def test_un_nombre_raro_no_sale_de_documentos(self):
        r = self.e.usar("crear_word", nombre=r"..\..\Windows\x:<y>", texto="hola")
        self.assertTrue(r.ok, r.texto)
        self.assertEqual([p.parent for p in self.e.carpetas["Documentos"].rglob("*.docx")], [self.e.carpetas["Documentos"]])

    def test_escribe_en_el_word_abierto(self):
        v = self.e.pc.abrir("Word")
        self.pide("escribí en Word: querida Ana", "Listo, lo escribí en Word.")
        self.assertIn("Querida Ana", v.texto + "".join(map(str, self.e.pc.teclas)))
        self.assertEqual(list(self.e.carpetas["Documentos"].rglob("*.docx")), [])

    def test_lo_que_no_esta_instalado(self):
        self.sin("Word", "Steam")
        self.assertIn("Word no está instalado en esta PC, te abrí el de internet, que pide una cuenta de Microsoft", self.pide("abrí Word").respuesta)
        self.assertEqual(self.e.pc.paginas, ["https://word.cloud.microsoft"])
        self.pide("abrí Steam", "No encontré Steam instalado en esta PC.")
        self.pide("abrí Photoshop y Discord", "Listo, abrí Discord. No encontré Photoshop instalado en esta PC.", estado="parcial")
        self.assertEqual(len(self.e.pc.de("Discord")), 1)

    def test_varias_cosas(self):
        self.e.pc.abrir("Discord")
        self.pide("buscá gatos en YouTube, cerrá Discord y subí el volumen")
        self.assertEqual((len(self.e.pc.paginas), self.e.pc.de("Discord"), self.e.pc.volumen > 40), (1, [], True))
        self.pide("abrí Instagram y TikTok")
        self.assertEqual(self.e.pc.paginas[1:], ["https://www.instagram.com", "https://www.tiktok.com"])

    def test_mal_escrito(self):
        self.pide("abre discrod", "Listo, abrí Discord.")
        self.pide("abrí el explroador de archivos")
        self.assertEqual(len(self.e.pc.de("Explorador de archivos")), 1)
        self.assertEqual(programas._mal_escrito("contactos", ["Contratos"]), None)
        self.assertEqual(programas._mal_escrito("fotos", ["Fotop"]), None)  # tan corto, puede ser otra cosa

    def test_el_si_a_abrirlo(self):
        self.assertIn("¿Quieres que abra Discord", self.pide("Discord").respuesta)
        self.pide("sí", "Listo, abrí Discord.")

    def test_en_ingles_y_portugues(self):
        self.addCleanup(idiomas.poner, "es")
        for cual, dicho, url in (("en", "open Brave and search for cats on YouTube", "https://www.youtube.com/results?search_query=cats"), ("en", "google how tall is the Eiffel Tower", "https://www.google.com/search?q=how+tall+is+the+Eiffel+Tower"),
                                 ("pt", "pesquise receitas no Google", "https://www.google.com/search?q=receitas"), ("pt", "abra o YouTube", "https://www.youtube.com")):
            idiomas.poner(cual)
            self.e.pc.paginas.clear()
            t = self.pide(dicho)
            self.assertEqual(self.e.pc.paginas, [url], dicho)
            self.assertNotRegex(idiomas.t(t.respuesta), r"^Listo", dicho)
        self.assertEqual(idiomas.t("Listo, abrí Word. Como Word no está instalado en esta PC, te abrí el de internet, que pide una cuenta de Microsoft."),
                         "Pronto, abri Word. Como Word não está instalado neste PC, abri a versão da internet, que pede uma conta Microsoft.")

    def test_una_rutina_con_sitios_no_necesita_al_modelo(self):
        for dicho, herramienta in (("abrir YouTube", "abrir_web"), ("buscar noticias en Google", "abrir_web"), ("abrir Spotify", "abrir_programa")):
            self.assertEqual(misiones._paso_directo(dicho)["herramienta"], herramienta, dicho)
        self.assertEqual(misiones._paso_directo("escribir una carta en Word"), "escribir una carta en Word")


class LoPiensaElModelo(unittest.TestCase):
    def test_con_cualquier_duda(self):
        ensayo(self)
        for dicho in ("escribí en Word una carta para mi jefe", "haceme un word sobre los planetas", "buscá en google el precio del dólar y decime cuánto está", "buscá gatos", "buscá el archivo del presupuesto en mi escritorio",
                      "poné la alarma a las 8", "poné el tema oscuro", "¿cómo abro YouTube?", "no abras YouTube", "abrí YouTube cuando termine la descarga", "poné música en el living", "buscá eso en google",
                      "me gusta mucho YouTube", "abrí YouTube y decime qué videos hay", "borrá mi historial de YouTube", "buscá a Juan en WhatsApp y mandale hola", "poné un video de fondo de pantalla", "abrí el documento de Word del trabajo",
                      "buscá las fotos de las vacaciones", "creá una carpeta llamada word", "poné la canción que me gusta", "escuchame", "abrí la puerta", "instalá Word", "abrí la página del banco"):
            with self.subTest(dicho):
                self.assertIsNone(decision.rapida(dicho, programas.buscar_app, programas.abierto) or ordenes.resolver(dicho, programas) or conocidos.resolver(dicho, programas))

    def test_lo_delicado_no_sale(self):
        ensayo(self)
        with mock.patch.object(conocidos, "dato_sensible", lambda x: True):
            self.assertEqual(conocidos.resolver("buscá 4111 en google", programas), [(None, "No envío datos sensibles a Google.")])


if __name__ == "__main__":
    unittest.main()
