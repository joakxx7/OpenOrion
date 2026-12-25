"""Herramientas sobre la PC de verdad: archivos propios, el Bloc de notas, el volumen (y lo restaura)
e internet. Los programas que abre se ven unos segundos."""

import json
import os
import subprocess
import time
import unittest
from pathlib import Path
from unittest import mock

from comun import CarpetaDePrueba, Laboratorio, de_verdad
from sitio import Sitio, en_json

from herramientas import archivos, base, casa
from memoria import normal
from seguridad import registro
from windows import abrir, carpetas, documentos, entrada, sonido, ventanas


class Archivos(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio()
        self._prueba = CarpetaDePrueba()
        self.d = self._prueba.__enter__()
        self.base = f"Documentos/{self.d.name}"

    def tearDown(self):
        self._prueba.__exit__()

    def bien(self, r):
        self.assertTrue(r.ok and r.comprobado is not False, r.texto)
        return r

    def test_crear_leer_cambiar_y_deshacer(self):
        contenido = "# Plan de estudio\nLunes: matemática\nMartes: **física** y química ñandú"
        for nombre in ("plan.docx", "plan.txt", "plan.md", "plan.csv"):
            with self.subTest(nombre):
                self.bien(self.lab.usar("crear_archivo", ruta=f"{self.base}/{nombre}", contenido=contenido))
                self.assertIn("química ñandú", self.lab.usar("leer_archivo", ruta=f"{self.base}/{nombre}").texto)
        self.assertIn("ya existe", self.lab.usar("crear_archivo", ruta=f"{self.base}/plan.txt", contenido="x").texto)
        self.lab.nuevo()
        self.bien(self.lab.usar("cambiar_archivo", ruta=f"{self.base}/plan.txt", contenido="Miércoles: libre", modo="agregar"))
        self.assertTrue((self.d / "plan.txt").read_text(encoding="utf-8").endswith("Miércoles: libre"))
        self.assertEqual(self.lab.preguntas, [])
        self.bien(self.lab.usar("cambiar_archivo", ruta=f"{self.base}/plan.txt", contenido="Nada", modo="reemplazar"))
        self.assertEqual(len(self.lab.preguntas), 1)  # reemplazar sí pregunta
        self.lab.registro.deshacer(self.lab.registro.ultima_deshacible())
        self.assertTrue((self.d / "plan.txt").read_text(encoding="utf-8").endswith("Miércoles: libre"))

    def _un_encargo(self):
        """Crea dos archivos, cambia uno, lo mueve y manda otro, que ya estaba, a la Papelera."""
        (self.d / "viejo.txt").write_text("estaba")
        self.lab.nuevo()
        for n in ("uno.txt", "dos.txt"):
            self.bien(self.lab.usar("crear_archivo", ruta=f"{self.base}/{n}", contenido=n))
        self.bien(self.lab.usar("cambiar_archivo", ruta=f"{self.base}/uno.txt", contenido="más", modo="agregar"))
        self.bien(self.lab.usar("organizar_archivos", accion="mover", destino=f"{self.base}/Aparte", archivos=[f"{self.base}/uno.txt"]))
        self.bien(self.lab.usar("borrar_archivos", archivos=[f"{self.base}/viejo.txt"]))
        return self.lab.registro.lista(1)[0]["trabajo"]

    def test_deshacer_un_encargo_entero(self):
        id = self._un_encargo()
        self.assertEqual(len(self.lab.registro.deshacibles(id)), 5)
        self.lab.memoria.ejecutar("INSERT INTO trabajos(id, pedido, origen, estado, creado) VALUES (?, 'x', 'mision', 'hecho', '2026-12-25')", id)
        self.assertEqual(self.lab.trabajos.historial(1)[0]["deshacibles"], 5)  # con eso la ventana sabe si ofrecerlo
        antes = len(self.lab.preguntas)
        r = self.lab.usar("deshacer_ultimo", todo=True)
        self.assertTrue(r.ok and "Deshice 5 cosas" in r.texto, r.texto)
        self.assertEqual((len(self.lab.preguntas) - antes, len(self.lab.preguntas[-1]["vista"])), (1, 5))  # se ve todo antes, y se pregunta una vez
        self.assertEqual([p.name for p in self.d.iterdir()], ["viejo.txt"])
        with self.assertRaisesRegex(ValueError, "no queda nada"):
            self.lab.registro.deshacer_trabajo(id)

    def test_deshacer_un_encargo_que_ya_no_se_puede_del_todo(self):
        id = self._un_encargo()
        (self.d / "uno.txt").write_text("esto lo hizo el usuario después")
        bien, mal = self.lab.registro.deshacer_trabajo(id)
        self.assertEqual((len(bien), len(mal)), (2, 3))  # el que movió, y lo que dependía de eso
        self.assertEqual((self.d / "uno.txt").read_text(), "esto lo hizo el usuario después")
        self.assertTrue((self.d / "Aparte/uno.txt").exists() and (self.d / "viejo.txt").exists() and not (self.d / "dos.txt").exists())
        self.assertTrue(registro.en_palabras(bien, mal).startswith("No pude deshacer 3 cosas."))

    def test_organizar_renombrar_y_deshacer(self):
        for n in ("a.txt", "b.txt"):
            (self.d / n).write_text(n)
        (self.d / "Fotos").mkdir()
        (self.d / "Fotos/a.txt").write_text("otro a")
        self.bien(self.lab.usar("organizar_archivos", accion="mover", destino=f"{self.base}/Fotos",
                                archivos=[f"{self.base}/a.txt", f"{self.base}/b.txt"]))
        self.assertEqual((self.d / "Fotos/a.txt").read_text(), "otro a")  # no pisó el que estaba
        self.assertEqual((self.d / "Fotos/a (2).txt").read_text(), "a.txt")
        self.lab.usar("deshacer_ultimo")
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["Fotos", "a.txt", "b.txt"])
        self.bien(self.lab.usar("organizar_archivos", accion="renombrar", archivos=[str(self.d / "a.txt")], destino="nuevo.exe"))
        self.assertTrue((self.d / "nuevo.exe.txt").exists())  # la extensión no se cambia
        self.bien(self.lab.usar("organizar_archivos", accion="copiar", archivos=[str(self.d / "b.txt")],
                                destino=f"{self.base}/Copias"))
        self.assertTrue((self.d / "b.txt").exists() and (self.d / "Copias/b.txt").exists())

    def test_ordenar_una_carpeta(self):
        for n in ("foto.jpg", "tema.mp3", "informe.pdf", "raro.xyz", "bajando.crdownload", "Acceso.lnk"):
            (self.d / n).write_text(n)
        self.bien(self.lab.usar("ordenar_carpeta", carpeta=self.base, por="tipo"))
        self.assertIn("4 archivos sueltos", self.lab.preguntas[0]["vista"][0])
        self.assertEqual(sorted(p.name for p in self.d.iterdir()),
                         ["Acceso.lnk", "Documentos", "Imágenes", "Música", "Otros", "bajando.crdownload"])
        self.lab.usar("deshacer_ultimo")
        self.assertEqual(sorted(p.name for p in self.d.iterdir()),
                         ["Acceso.lnk", "bajando.crdownload", "foto.jpg", "informe.pdf", "raro.xyz", "tema.mp3"])

    def test_borrar_y_recuperar(self):
        (self.d / "Carpeta").mkdir()
        (self.d / "Carpeta/adentro.txt").write_text("x")
        (self.d / "suelto.txt").write_text("hola")
        self.lab.respuesta = "no"
        self.lab.usar("borrar_archivos", archivos=[f"{self.base}/suelto.txt"])
        self.assertTrue((self.d / "suelto.txt").exists())
        self.lab.respuesta = "si"
        self.lab.nuevo()
        self.bien(self.lab.usar("borrar_archivos", archivos=[f"{self.base}/suelto.txt", f"{self.base}/Carpeta"]))
        self.assertIn("con 1 cosas adentro", self.lab.preguntas[-1]["vista"][1])
        self.assertEqual(list(self.d.iterdir()), [])
        self.assertIn("Recuperé", self.lab.usar("deshacer_ultimo").texto)
        self.assertEqual((self.d / "suelto.txt").read_text(), "hola")
        self.assertTrue((self.d / "Carpeta/adentro.txt").exists())

    def test_todos_los_de_un_tipo(self):
        for n in ("a.txt", "b.TXT", "c.pdf", "desktop.ini"):
            (self.d / n).write_text(n)
        self.bien(self.lab.usar("borrar_archivos", archivos=[f"{self.base}/*.txt"]))
        self.assertEqual([x.partition(" (")[0].rpartition("\\")[2] for x in self.lab.preguntas[0]["vista"][:-1]], ["a.txt", "b.TXT"])  # se ve cuáles son
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["c.pdf", "desktop.ini"])
        self.lab.usar("deshacer_ultimo")
        self.bien(self.lab.usar("organizar_archivos", accion="mover", archivos=[f"{self.base}/*.*"], destino="Todo"))
        self.assertEqual(sorted(p.name for p in self.d.iterdir()), ["Todo", "desktop.ini"])
        for mala, motivo in {f"{self.base}/*.zip": "no hay ningún", "*.txt": "en qué carpeta", "*/x.txt": "no existe", f"{self.base}/../../*.env": "autorizadas"}.items():
            self.lab.nuevo()
            self.assertIn(motivo, self.lab.usar("borrar_archivos", archivos=[mala]).texto, mala)

    def test_mover_algo_que_no_se_nombro_se_pregunta(self):
        (self.d / "vacaciones.jpg").write_bytes(b"x")
        (self.d / "contrato.pdf").write_bytes(b"x")
        lab = Laboratorio(respuesta="no")
        lab.nuevo("mové las fotos de vacaciones a una carpeta Viaje")
        r = lab.usar("organizar_archivos", accion="mover", archivos=[str(self.d / "vacaciones.jpg")], destino="Viaje")
        self.assertTrue(r.ok)
        self.assertTrue((self.d / "Viaje/vacaciones.jpg").exists())  # junto a la foto, no en otro lado
        r = lab.usar("organizar_archivos", accion="mover", archivos=[str(self.d / "contrato.pdf")], destino="Viaje")
        self.assertIn("no dio permiso", r.texto)
        self.assertTrue((self.d / "contrato.pdf").exists())

    def test_crear_carpeta_y_encontrar_por_nombre(self):
        lab = Laboratorio()
        self.assertTrue(lab.usar("crear_carpeta", ruta=str(self.d / "Uno/Dos")).comprobado)
        (self.d / "Uno/Dos/unico-aqui.txt").write_text("hola")
        self.assertIn("hola", lab.usar("leer_archivo", ruta="Cualquiera/unico-aqui.txt").texto)
        (self.d / "Uno/Presupuesto del viaje 2026.txt").write_text("caro")
        self.assertIn("caro", lab.usar("leer_archivo", ruta=f"{self.base}/Uno/presupuesto del viaje").texto)  # sin la extensión, y a medias
        # Los permisos se miran sobre el archivo que se va a usar, y no sobre el lugar que dijo el modelo.
        [lugar] = archivos._alcance(ruta="Cualquiera/unico-aqui.txt")
        self.assertEqual(Path(lugar.valor), self.d / "Uno/Dos")
        # Lo reservado no se alcanza por otro camino: ni con su ruta, ni buscándolo por nombre.
        for reservada in ("AppData", ".ssh"):
            (self.d / reservada).mkdir()
            (self.d / reservada / f"secreto-{reservada}.txt").write_text("no")
            for ruta in (str(self.d / reservada / f"secreto-{reservada}.txt"), f"Otra/secreto-{reservada}.txt"):
                self.assertFalse(lab.usar("leer_archivo", ruta=ruta).ok, ruta)
            self.assertFalse(lab.usar("buscar_archivos", texto=f"secreto-{reservada}").ok)
        self.assertIn("no hay archivos", lab.usar("buscar_archivos", texto="esto-no-existe-jamas").texto)

    def test_no_sale_de_lo_autorizado(self):
        for mala in (r"C:\Windows\System32\drivers\etc\hosts", f"{self.base}/../../.orion/claves.env",
                     "Documentos/../AppData/Roaming/x.txt", r"\\servidor\carpeta\x.txt", str(Path.home() / ".ssh/id_rsa")):
            for nombre, extra in (("leer_archivo", {}), ("abrir_archivo", {}),
                                  ("crear_archivo", {"contenido": "x"}), ("cambiar_archivo", {"contenido": "x", "modo": "agregar"})):
                with self.subTest(f"{nombre} {mala}"):
                    self.assertFalse(self.lab.usar(nombre, self.lab.nuevo(), ruta=mala, **extra).ok)
        self.assertFalse(self.lab.usar("borrar_archivos", archivos=["Documentos"]).ok)
        for mala in ("malo.exe", "malo.bat", "malo.ps1", "malo.lnk", "con.txt", "a:b.txt", "malo?.txt"):
            with self.subTest(mala):
                self.assertFalse(self.lab.usar("crear_archivo", ruta=f"{self.base}/{mala}", contenido="x").ok)
        (self.d / "programa.exe").write_text("x")
        self.assertIn("por seguridad", self.lab.usar("abrir_archivo", ruta=f"{self.base}/programa.exe").texto)
        for mala in ("C:\\", r"C:\Windows", r"C:\Program Files", str(Path.home() / "AppData"), "Z:\\no existe"):
            with self.subTest(mala), self.assertRaises(ValueError):
                carpetas.autorizable(mala)

    def test_lo_sensible_pregunta_antes(self):
        (self.d / "claves del banco.txt").write_text("nada")
        (self.d / "comun.txt").write_text("la contraseña del wifi es hola1234")
        (self.d / "normal.txt").write_text("lista de compras")
        self.lab.respuesta = "no"
        for n in ("claves del banco.txt", "comun.txt"):
            self.assertFalse(self.lab.usar("leer_archivo", ruta=f"{self.base}/{n}").ok)
        self.assertEqual(len(self.lab.preguntas), 2)
        self.assertNotIn("hola1234", str(self.lab.eventos))
        self.assertTrue(self.lab.usar("leer_archivo", ruta=f"{self.base}/normal.txt").ok)
        self.assertEqual(self.lab.trabajo.ajeno, "el archivo normal.txt")

    def test_buscar(self):
        (self.d / "Facultad").mkdir()
        (self.d / "Facultad/Resumen de Álgebra.pdf").write_text("x")
        (self.d / "otro.pdf").write_text("x")
        r = self.lab.usar("buscar_archivos", texto="algebra pdf")
        self.assertIn("Resumen de Álgebra.pdf", r.texto)
        self.assertNotIn("otro.pdf", r.texto)
        self.assertIn("Álgebra", self.lab.usar("buscar_archivos", texto="pdf facultad", carpeta=self.base).texto)
        self.assertIn("no hay archivos", self.lab.usar("buscar_archivos", texto="zzqxw inexistente").texto)
        self.assertIn("1 carpetas y 1 archivos", self.lab.usar("ver_carpeta", carpeta=self.base).texto)

    def test_buscar_por_tipo(self):
        (self.d / "Casa").mkdir()
        for n in ("patio.jpg", "cocina.PNG", "plano.gif", "tema.mp3", "contrato.pdf", "foto del dni.docx"):
            (self.d / "Casa" / n).write_text("x")
        buscar = lambda x: {linea.rpartition("\\")[2].partition(" (")[0] for linea in self.lab.usar("buscar_archivos", texto=x, carpeta=self.base).texto.splitlines()[1:]}
        imagenes = {"patio.jpg", "cocina.PNG", "plano.gif"}
        for dicho, espera in {"jpg png gif bmp": imagenes, "imágenes": imagenes, "fotos jpg": imagenes, "foto": imagenes | {"foto del dni.docx"}, "casa png mp3": {"cocina.PNG", "tema.mp3"},
                              "contrato": {"contrato.pdf"}, "contrato pdf": {"contrato.pdf"}, "contrato jpg": set(), "música": {"tema.mp3"}}.items():
            with self.subTest(dicho):
                self.assertEqual(buscar(dicho), espera)
        self.assertIn("Hay 3, del más nuevo", self.lab.usar("buscar_archivos", texto="imágenes", carpeta=self.base).texto)
        self.assertIn("6 archivos (3 imágenes, 2 documentos, 1 música)", self.lab.usar("ver_carpeta", carpeta=f"{self.base}/Casa").texto)
        for n in range(20):
            (self.d / "Casa" / f"v{n}.mp4").write_text("x")
        self.assertIn("Son 20; van los 15 más nuevos", self.lab.usar("buscar_archivos", texto="videos", carpeta=self.base).texto)

    def test_leer_por_partes_y_formatos(self):
        (self.d / "largo.txt").write_text("palabra " * 2000)
        self.assertIn("parte 1 de 3", self.lab.usar("leer_archivo", ruta=f"{self.base}/largo.txt").texto)
        self.assertIn("parte 3 de 3", self.lab.usar("leer_archivo", ruta=f"{self.base}/largo.txt", parte=3).texto)
        (self.d / "viejo.txt").write_bytes("año".encode("cp1252"))
        self.assertIn("año", self.lab.usar("leer_archivo", ruta=f"{self.base}/viejo.txt").texto)
        (self.d / "roto.docx").write_text("esto no es un Word")
        self.assertIn("dañado", self.lab.usar("leer_archivo", ruta=f"{self.base}/roto.docx").texto)

    def test_pdf(self):
        edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
        if not edge.is_file():
            self.skipTest("hace falta Edge para crear el PDF de prueba")
        (self.d / "p.html").write_text("<meta charset=utf-8><h1>Factura de prueba</h1><p>Total: 4500 pesos, señor Núñez</p>",
                                       encoding="utf-8")
        pdf = self.d / "factura.pdf"
        subprocess.run([str(edge), "--headless", f"--user-data-dir={self.d / 'edge'}", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", str(self.d / "p.html")], timeout=40, capture_output=True)
        texto = documentos.leer(pdf)
        self.assertIn("Total: 4500 pesos", texto)
        self.assertIn("Núñez", texto)
        (self.d / "roto.pdf").write_text("esto no es un PDF")
        with self.assertRaisesRegex(ValueError, "no pude leer"):
            documentos.leer(self.d / "roto.pdf")
        (self.d / "carta.rtf").write_text(r"{\rtf1\ansi Hola desde un RTF}")
        self.assertIn("Hola desde un RTF", documentos.leer(self.d / "carta.rtf"))


class Programas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        de_verdad(abrir, entrada, ventanas)

    def test_bloc_de_notas_de_punta_a_punta(self):
        lab = Laboratorio()
        antes = {v.id for v in ventanas.ventanas()}
        r = lab.usar("abrir_programa", nombre="bloc de notas")
        self.assertTrue(r.comprobado, r.texto)
        [nueva] = [v for v in ventanas.ventanas() if v.id not in antes and "notas" in normal(v.titulo + v.programa)]
        quien = str(nueva.id)
        try:
            controles = lab.usar("ver_controles", ventana=quien).texto
            self.assertRegex(controles, r"\[\d+\] (campo|documento)")
            numero = next(l.split("]")[0][1:] for l in controles.splitlines() if "] campo" in l or "] documento" in l)
            frase = "Hola, soy ORION. Ñandú, café y 100 %."
            r = lab.usar("usar_control", ventana=quien, control=numero, accion="escribir", texto=frase)
            self.assertTrue(r.comprobado, r.texto)
            self.assertIn("soy ORION", lab.usar("leer_ventana", ventana=quien).texto)
            r = lab.usar("acomodar_ventana", ventana=quien, accion="derecha")
            self.assertTrue(r.comprobado, r.texto)
            self.assertEqual(lab.preguntas, [])
            r = lab.usar("cerrar_programa", programa=quien)  # hay texto sin guardar: no lo pierde
            self.assertFalse(r.comprobado, r.texto)
            self.assertEqual(len(lab.preguntas), 1)
            r = lab.usar("usar_control", ventana=quien, control="No guardar", accion="pulsar")
            self.assertTrue(r.ok, r.texto)
            self.assertEqual(lab.preguntas[-1]["categoria"], "borrar")
            time.sleep(0.5)
            self.assertNotIn(nueva.id, {v.id for v in ventanas.ventanas()})
        finally:
            if ventanas.user32.IsWindow(nueva.id):
                subprocess.run(["taskkill", "/PID", str(nueva.pid), "/F"], capture_output=True)

    def test_dentro_de_un_juego_no_toca_nada(self):
        """Con una ventana propia marcada como juego: ni mouse, ni teclado, ni controles. Moverla sí."""
        from test_windows import abrir_formulario
        lab = Laboratorio()
        proceso, v = abrir_formulario("Juego de prueba de ORION")
        antes, ventanas.juegos = ventanas.juegos, {v.exe}
        self.enterContext(mock.patch.object(ventanas, "compite", lambda v: True))
        try:
            for nombre, args in (("escribir_texto", {"texto": "hola"}), ("presionar_teclas", {"teclas": "space"}),
                                 ("clic_en_pantalla", {"que": "Aceptar"}), ("usar_control", {"control": "1", "accion": "pulsar"})):
                r = lab.usar(nombre, lab.nuevo(), ventana=v.titulo, **args)
                self.assertFalse(r.ok, (nombre, r.texto))
                self.assertIn("contra otras personas", r.texto, nombre)
            self.assertEqual(lab.preguntas, [])  # no es algo que se pueda autorizar
            r = lab.usar("acomodar_ventana", lab.nuevo(), ventana=v.titulo, accion="minimizar")
            self.assertTrue(r.ok, r.texto)
        finally:
            ventanas.juegos = antes
            proceso.kill()

    def test_consolas_y_registro_estan_bloqueados(self):
        lab = Laboratorio()
        p = subprocess.Popen(["conhost.exe", "cmd.exe", "/k", "title Consola de prueba de ORION"],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        try:
            limite = time.monotonic() + 8
            while not any("consola de prueba" in normal(v.titulo) for v in ventanas.ventanas()):
                self.assertLess(time.monotonic(), limite, "no se abrió la consola")
                time.sleep(0.1)
            for nombre, extra in (("escribir_texto", {"texto": "dir"}), ("presionar_teclas", {"teclas": "enter"})):
                r = lab.usar(nombre, ventana="consola de prueba", **extra)
                self.assertIn("no se escribe", r.texto)
        finally:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)

    def test_no_encontrado(self):
        lab = Laboratorio()
        self.assertIn("no encontré ningún programa", lab.usar("abrir_programa", nombre="Zxqwv 9000").texto)
        self.assertIn("Monitores: monitor 1", lab.usar("ver_abiertos").texto)


class Casa(unittest.TestCase):
    """Contra un servicio que contesta como Home Assistant: con su clave, sus aparatos y uno que no hace caso."""

    def setUp(self):
        self.hay = {"light.living": "on", "light.cocina": "off", "switch.rota": "on", "climate.dormitorio": "cool", "scene.cine": "unknown",
                    "lock.entrada": "locked", "alarm_control_panel.casa": "armed_away"}
        self.ordenes, self.clave = [], "llave"
        sitio = self.enterContext(Sitio(self.atender))
        self.enterContext(mock.patch.object(casa, "clave", lambda nombre: self.clave))
        self.enterContext(mock.patch.object(casa, "_nombres", {}))
        self.lab = Laboratorio()
        self.lab.ajustes.cambiar("home_assistant_url", sitio.url.removeprefix("http://") + "/")

    def atender(self, ruta, cuerpo, cabeceras):
        if cabeceras.get("Authorization") != "Bearer llave":
            return en_json({}, 401)
        _, api, que, *resto = ruta.split("/")
        ficha = {i: {"entity_id": i, "state": e, "attributes": {"friendly_name": i.split(".")[1].capitalize()}} for i, e in self.hay.items()}
        if que == "states":
            return en_json(list(ficha.values())) if not resto else en_json(ficha[resto[0]]) if resto[0] in ficha else en_json({}, 404)
        self.ordenes.append((*resto, cuerpo))
        id = cuerpo["entity_id"]
        if id != "switch.rota":
            self.hay[id] = {"turn_on": "on", "turn_off": "off"}.get(resto[1], self.hay[id])
        return en_json([])

    def usar(self, id, accion, **mas):
        return self.lab.usar("controlar_dispositivo", id=id, accion=accion, **mas)

    def test_mira_apaga_y_deshace(self):
        hay = json.loads(self.lab.usar("ver_dispositivos").texto)
        self.assertEqual({x["id"] for x in hay}, set(self.hay))
        r = self.usar("light.living", "apagar")
        self.assertEqual((r.ok, r.comprobado, self.hay["light.living"]), (True, True, "off"), r.texto)
        self.assertIn("Apagando Living", [e.get("texto") for e in self.lab.eventos])  # con su nombre, no con el id
        self.lab.registro.deshacer(self.lab.registro.ultima_deshacible())
        self.assertEqual(self.hay["light.living"], "on")

    def test_ajusta_lo_que_se_puede(self):
        self.assertTrue(self.usar("light.cocina", "brillo", valor=30).ok)
        self.assertTrue(self.usar("climate.dormitorio", "temperatura", valor=22).ok)
        self.assertTrue(self.usar("scene.cine", "encender").ok)
        self.assertEqual(self.ordenes, [("light", "turn_on", {"entity_id": "light.cocina", "brightness_pct": 30}),
                                        ("climate", "set_temperature", {"entity_id": "climate.dormitorio", "temperature": 22}),
                                        ("scene", "turn_on", {"entity_id": "scene.cine"})])
        self.assertFalse(self.usar("switch.rota", "brillo", valor=30).ok)

    def test_no_dice_que_si_cuando_no_hizo_caso(self):
        r = self.usar("switch.rota", "apagar")
        self.assertEqual((r.comprobado, len(self.ordenes)), (False, 1), r.texto)
        self.assertIn("sigue en on", r.texto)

    def test_ni_ids_raros_ni_apagar_una_cerradura(self):
        for id in ("lock.entrada", "alarm_control_panel.casa", "cover.porton", "light.no_existe", "light.living/../../config", "light.living?x=1", "x"):
            self.assertFalse(self.usar(id, "apagar").ok, id)
        self.assertEqual((self.ordenes, self.hay["lock.entrada"]), ([], "locked"))

    def test_explica_lo_que_no_anda(self):
        self.clave = "otra"
        self.assertIn("no aceptó la clave", self.lab.usar("ver_dispositivos").texto)
        self.clave = ""  # sin configurar, ni se ofrece
        self.assertNotIn("ver_dispositivos", {h.nombre for h in base.disponibles(True)})
        self.clave = "llave"
        self.lab.ajustes.cambiar("home_assistant_url", "http://127.0.0.1:9")
        self.lab.nuevo()
        self.assertIn("Revisa que esté encendido", self.lab.usar("ver_dispositivos").texto)


class Instalar(unittest.TestCase):
    def test_winget_solo_mira(self):
        lab = Laboratorio("no")
        self.assertIn("VideoLAN.VLC", lab.usar("buscar_instalable", nombre="VLC media player").texto)
        r = lab.usar("instalar_programa", id="VideoLAN.VLC")  # el «usuario» dice que no
        self.assertIn("no dio permiso", r.texto)
        self.assertTrue(any("VLC" in x for x in lab.preguntas[-1]["vista"]), lab.preguntas[-1]["vista"])
        self.assertFalse(lab.usar("instalar_programa", id="VLC & calc.exe").ok)


class Sonido(unittest.TestCase):
    def test_volumen_exacto_y_deshacer(self):
        de_verdad(sonido)
        lab, antes = Laboratorio(), sonido.volumen()
        try:
            for valor in (17, 42):
                r = lab.usar("poner_volumen", porcentaje=valor)
                self.assertTrue(r.comprobado, r.texto)
                self.assertEqual(sonido.volumen()[0], valor)
            lab.usar("control_multimedia", accion="subir_volumen")
            self.assertEqual(sonido.volumen()[0], 52)
            lab.usar("control_multimedia", accion="silenciar")
            self.assertTrue(sonido.volumen()[1])
            lab.usar("deshacer_ultimo")
            self.assertFalse(sonido.volumen()[1])
        finally:
            sonido.poner_volumen(*antes)
        self.assertEqual(sonido.volumen(), antes)


class Sistema(unittest.TestCase):
    def test_cuentas(self):
        lab = Laboratorio()
        for cuenta, espera in {"17*23": "391", "0.21*4500": "945", "2^10": "1024", "(12+3)/4": "3.75", "7%4": "3"}.items():
            self.assertTrue(lab.usar("calcular", cuenta=cuenta).texto.endswith(f"= {espera}"), cuenta)
        for mala in ("__import__('os').system('calc')", "9**9**9", "1/0", "hola"):
            self.assertFalse(lab.usar("calcular", cuenta=mala).ok, mala)

    def test_con_que_permisos_corre_cada_programa(self):
        self.assertIn(ventanas.nivel_de(os.getpid()), (8192, 12288))
        self.assertGreaterEqual(ventanas.nivel_de(4), 12288)  # el propio Windows
        self.assertEqual(ventanas.nivel_de(0), 0)

    def test_estado_y_apagado_con_permiso(self):
        lab = Laboratorio("no")
        self.assertRegex(lab.usar("ver_equipo").texto, r"Procesador: \d+ %")
        self.assertFalse(lab.usar("energia", accion="apagar").ok)
        self.assertEqual(lab.preguntas[0]["categoria"], "sistema")
        self.assertFalse(lab.preguntas[0]["para_todo"])


class Internet(unittest.TestCase):
    def test_de_verdad(self):
        lab = Laboratorio()
        self.assertRegex(lab.usar("clima", lab.nuevo("¿Cómo está el clima en Rosario, Argentina?"), ciudad="Rosario, Argentina").texto, r"Rosario, .*Santa Fe, Argentina\. Ahora: -?\d+ °C")
        self.assertIn("Everest", lab.usar("buscar_internet", consulta="monte más alto del mundo", donde="wikipedia").texto)
        r = lab.usar("leer_pagina", lab.nuevo(), url="https://es.wikipedia.org/wiki/Mate_(infusi%C3%B3n)")
        self.assertIn("yerba", r.texto)
        self.assertEqual(lab.trabajo.ajeno, "la página es.wikipedia.org")


if __name__ == "__main__":
    unittest.main()
