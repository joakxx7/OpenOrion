"""Google, YouTube, Spotify, Word y los sitios de todos los días, sin el modelo."""

import unittest
from unittest import mock

from comun import ensayo

import idiomas
from cerebro import conocidos, decision, ordenes
from herramientas import misiones, programas
from windows import documentos, reproductor


class _Simulado(unittest.TestCase):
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


class SinModelo(_Simulado):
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


class EnPantalla(_Simulado):
    """Lo que se está viendo en YouTube, y elegir de una lista."""

    def ve(self, url="https://www.youtube.com/watch?v=abc", **video):
        self.e.pc.abiertas.clear()
        self.e.pc._pagina(url)
        self.e.pc.video.update({"va": 100, "dura": 600, "grande": False, "subtitulos": False, "anuncio": False}, **video)

    def manda(self, dicho, respuesta=None, estado="hecho"):
        t = self.e.decir(dicho)
        self.assertEqual(self.e.modelo.pedidos, [], dicho)
        self.assertEqual(t.estado, estado, (dicho, t.respuesta))
        if respuesta is not None:
            self.assertEqual(t.respuesta, respuesta, dicho)
        return t

    def test_maneja_el_video(self):
        for dicho, queda, respuesta in (
                ("pantalla completa", {"grande": True}, "Listo, en pantalla completa."), ("¿Me ponés el video en pantalla completa?", {"grande": True}, "Listo, en pantalla completa."),
                ("adelantá 30 segundos", {"va": 130}, "Listo, lo adelanté. Va por 2:10."), ("adelantalo un poco", {"va": 110}, "Listo, lo adelanté. Va por 1:50."),
                ("adelantá dos minutos y medio", {"va": 250}, None), ("volvé 15 segundos", {"va": 85}, "Listo, lo atrasé. Va por 1:25."), ("10 segundos atrás", {"va": 90}, None),
                ("andá al minuto 5", {"va": 300}, "Listo. Va por 5:00."), ("ponelo en el minuto 3 con 20", {"va": 200}, None), ("volvé al minuto uno y medio", {"va": 90}, None), ("andá al 1:05", {"va": 65}, None),
                ("poné el video desde el principio", {"va": 0}, "Listo, desde el principio."), ("poné subtítulos", {"subtitulos": True}, "Listo, con subtítulos.")):
            self.ve()
            self.manda(dicho, respuesta)
            self.assertEqual({k: self.e.pc.video[k] for k in queda}, queda, dicho)
        self.ve(grande=True, subtitulos=True)
        self.manda("poneme pantalla completa", "Ya estaba en pantalla completa.")
        self.manda("salí de pantalla completa", "Listo, salí de la pantalla completa.")
        self.manda("sacá los subtítulos", "Listo, sin subtítulos.")

    def test_cambia_de_video_y_vuelve(self):
        self.ve()
        self.manda("poné el siguiente video", "Te puse «El que sigue».")
        self.manda("volvé al video anterior", "Listo, volví a «Un video».")

    def test_lo_que_no_se_puede_lo_dice(self):
        self.ve(anuncio=True)
        self.assertIn("está pasando un anuncio", self.manda("adelantá 30 segundos", estado="falló").respuesta)
        self.ve()
        self.assertEqual(self.manda("andá al minuto 50", estado="falló").respuesta, "No pude: ese video dura 10:00.")

    def test_elige_de_la_lista(self):
        self.e.pc.enlaces = ["Gatos uno", "Gatos dos", "Gatos tres"]
        for dicho, cual in (("abrí el segundo resultado", "Gatos dos"), ("poneme el primer video", "Gatos uno"), ("entrá al tercer link", "Gatos tres"), ("abrí el video número 2", "Gatos dos")):
            for url in ("https://www.youtube.com/results?search_query=gatos", "https://www.google.com/search?q=gatos"):
                self.ve(url)
                self.manda(dicho, f"Listo, abrí «{cual}».")
        self.ve("https://www.youtube.com/results?search_query=gatos")
        self.assertEqual(self.manda("abrí el quinto video", estado="falló").respuesta, "No pude: en esa página solo veo 3.")

    def test_todo_en_una_frase(self):
        self.e.pc.enlaces = ["Gatos uno", "Gatos dos"]
        self.e.pc.abiertas.clear()
        self.manda("buscá gatos en YouTube, abrí el segundo y ponelo en pantalla completa", "Listo, busqué «gatos» en YouTube, abrí el resultado 2 y lo puse en pantalla completa.")
        self.assertTrue(self.e.pc.video["grande"])
        self.assertIn("Gatos dos - YouTube", self.e.pc.activa.titulo)

    def test_el_segundo_despues_de_buscar(self):
        self.e.pc.enlaces = ["Gatos uno", "Gatos dos"]
        self.manda("buscá gatos en YouTube")
        self.manda("abrí el segundo", "Listo, abrí «Gatos dos».")
        self.manda("volvé a los resultados", "Listo, volví a «Una búsqueda».")

    def test_sin_youtube_a_la_vista_no_se_mete(self):
        self.e.pc.abiertas.clear()
        self.e.pc.abrir("Discord")
        for dicho in ("pantalla completa", "adelantá 30 segundos", "abrí el segundo resultado", "poné subtítulos", "volvé al principio", "siguiente video"):
            self.assertIsNone(conocidos.en_pantalla(dicho, programas, "", "gatos"), dicho)

    def test_con_youtube_a_la_vista_tampoco_agarra_otra_cosa(self):
        self.ve()
        for dicho in ("poné un video", "video", "adelantá la alarma 10 minutos", "andá al escritorio", "poné Chrome en pantalla completa", "volvé atrás", "siguiente canción", "abrí el archivo 2", "¿cómo pongo pantalla completa?",
                      "¿cuál es el segundo resultado?", "recordame en 10 minutos", "borrá el segundo video", "descargá el segundo video", "poné subtítulos en inglés", "abrí el segundo resultado y resumilo", "no pongas pantalla completa",
                      "30 segundos", "abrí la primera carpeta", "abrí el segundo proyecto", "adelantá dos segundos", "andá al minuto 5 cuando termine"):
            self.assertIsNone(conocidos.en_pantalla(dicho, programas, "", "gatos"), dicho)
        self.assertIsNone(conocidos.en_pantalla("abrí el segundo resultado", programas, "Encontré esto:\n1. Uno\n2. Otro", "gatos"))  # habla de lo que acaba de contestar
        self.assertIsNone(conocidos.en_pantalla("abrí el segundo", programas))  # ¿el segundo qué?

    def test_en_ingles_y_portugues(self):
        self.addCleanup(idiomas.poner, "es")
        self.e.pc.enlaces = ["Gatos uno", "Gatos dos"]
        for cual, dicho, queda, respuesta in (
                ("en", "full screen", {"grande": True}, "Done, full screen."), ("en", "skip ahead 30 seconds", {"va": 130}, "Done, I skipped ahead. It's at 2:10."), ("en", "go back 10 seconds", {"va": 90}, None),
                ("en", "turn on subtitles", {"subtitulos": True}, None), ("en", "go to minute 5", {"va": 300}, None), ("en", "open the second video", {}, "Done, I opened “Gatos dos”."), ("en", "next video", {}, "I put on “El que sigue”."),
                ("pt", "tela cheia", {"grande": True}, "Pronto, em tela cheia."), ("pt", "avance 30 segundos", {"va": 130}, None), ("pt", "volte 10 segundos", {"va": 90}, None), ("pt", "próximo vídeo", {}, None),
                ("pt", "coloque legendas", {"subtitulos": True}, "Pronto, com legendas."), ("pt", "abra o segundo vídeo", {}, "Pronto, abri «Gatos dos».")):
            idiomas.poner(cual)
            self.ve()
            t = self.manda(dicho)
            self.assertEqual({k: self.e.pc.video[k] for k in queda}, queda, dicho)
            if respuesta:
                self.assertEqual(idiomas.t(t.respuesta), respuesta, dicho)
        idiomas.poner("en")
        self.assertEqual(idiomas.t("Listo, busqué «gatos» en YouTube y abrí el resultado 2."), "Done, I searched for “gatos” on YouTube and opened result 2.")

    def test_el_titulo_de_la_ventana(self):
        for titulo, suyo, es in (("Pan casero - YouTube - Perfil 1: Microsoft\u200b Edge", "Pan casero", True), ("(3) Pan - casero - YouTube y 3 páginas más - Personal: Microsoft\u200b Edge", "Pan - casero", True),
                                 ("Pan - YouTube - Brave", "Pan", True), ("YouTube - Google Chrome", "YouTube", True), ("Cómo usar YouTube - Blog - Brave", "Cómo usar YouTube - Blog", False),
                                 ("Canción - YouTube Music - Brave", "Canción - YouTube Music", False), ("Pan - YouTube and 2 more pages - Personal: Microsoft\u200b Edge", "Pan", True)):
            self.assertEqual((reproductor.sin_navegador(titulo), reproductor.es_youtube(titulo)), (suyo, es), titulo)
        self.assertEqual([reproductor.reloj(s) for s in (0, 65, 3725)], ["0:00", "1:05", "1:02:05"])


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
