"""El panel de archivos del chat: qué se puede abrir, que guardar respete el archivo y se pueda deshacer, y los videos por partes."""

import base64
import os
import subprocess
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio

import visor
from windows import abrir, carpetas

_PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


class _Caso(unittest.TestCase):
    """Escritorio, Documentos e Imágenes de mentira: acá no se toca ninguna carpeta del usuario."""

    def setUp(self):
        self.raiz = (CASA / f"visor-{uuid.uuid4().hex[:8]}").resolve()
        suyas = {n: self.raiz / "suyo" / n for n in ("Documentos", "Imágenes")}
        for p in (*suyas.values(), self.raiz / "afuera"):
            p.mkdir(parents=True)
        self.enterContext(mock.patch.object(carpetas, "_RESERVADAS", carpetas._RESERVADAS - {"appdata"}))
        self.enterContext(mock.patch.object(carpetas, "personales", lambda: dict(suyas)))
        self.docs, self.afuera = suyas["Documentos"], self.raiz / "afuera"
        self.lab = Laboratorio(guion=[])
        self.v = visor.Visor(self.lab)
        self.enterContext(mock.patch.object(visor, "CARPETA", self.raiz / "datos"))

    def archivo(self, nombre, crudo, lugar=None):
        p = (lugar or self.docs) / nombre
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(crudo if isinstance(crudo, bytes) else crudo.encode("utf-8"))
        return p

    def no(self, hacer, *dicho):
        with self.assertRaises(ValueError) as e:
            hacer()
        for x in dicho:
            self.assertIn(x, str(e.exception))


class Abrir(_Caso):
    def test_texto(self):
        a = self.archivo("lista.py", "uno = 1\r\nñandú = 2\r\n")
        r = self.v.abrir(str(a))
        self.assertEqual((r["tipo"], r["texto"], r["editable"], r["fin"], r["codificacion"]), ("texto", "uno = 1\nñandú = 2\n", True, "Windows", "UTF-8"))
        self.assertEqual(r["huella"], visor.huella(a.read_bytes()))

    def test_sin_extension_se_mira_por_dentro(self):
        self.assertEqual(self.v.abrir(str(self.archivo("LICENSE", "libre")))["tipo"], "texto")
        self.assertEqual(self.v.abrir(str(self.archivo("datos.bin", b"\0\1\2" * 40)))["tipo"], "otro")

    def test_medios(self):
        for nombre, tipo in (("a.png", "imagen"), ("a.mp4", "video"), ("a.mp3", "audio"), ("a.svg", "imagen")):
            r = self.v.abrir(str(self.archivo(nombre, b"<svg/>")))
            self.assertEqual(r["tipo"], tipo)
            self.assertTrue(r["url"].startswith("/ver/"))
        r = self.v.abrir(str(self.docs / "a.svg"), como_texto=True)
        self.assertEqual((r["tipo"], r["texto"]), ("texto", "<svg/>"))

    def test_programas_ni_se_miran_ni_se_guardan(self):
        a = self.archivo("x.exe", "hola")
        self.assertEqual(self.v.abrir(str(a))["tipo"], "otro")
        self.no(lambda: self.v.guardar(str(a), "chau", visor.huella(b"hola")), "no se edita")
        self.no(lambda: self.v.nuevo("virus.exe", "x"), ".exe")
        self.no(lambda: self.v.nuevo("acceso.lnk", "x"), ".lnk")
        self.assertEqual(a.read_bytes(), b"hola")

    def test_word_y_largos_solo_se_leen(self):
        from windows import documentos
        documentos.crear(self.docs / "carta.docx", "Hola\nmundo")
        r = self.v.abrir(str(self.docs / "carta.docx"))
        self.assertEqual((r["tipo"], r["texto"]), ("documento", "Hola\nmundo"))
        r = self.v.abrir(str(self.archivo("largo.log", "ñ" * visor.EDITABLE)))
        self.assertEqual((r["tipo"], r["editable"], r["huella"]), ("texto", False, ""))
        self.assertNotIn("\ufffd", r["texto"])


class Limites(_Caso):
    def test_afuera_no(self):
        a = self.archivo("secreto.txt", "hola", self.afuera)
        for ruta in (str(a), str(self.docs / ".." / ".." / "afuera" / "secreto.txt"), r"\\servidor\algo\x.txt", "", f"{a}:oculto", r"C:\Windows\win.ini"):
            self.no(lambda: self.v.abrir(ruta))
        self.no(lambda: self.v.guardar(str(a), "x", visor.huella(b"hola")), "clip")
        self.assertEqual(a.read_text(), "hola")

    def test_lo_que_le_paso_si(self):
        a = self.archivo("precios.txt", "hola", self.afuera)
        self.lab.adjuntos.dar([self.lab.adjuntos.sumar(str(a))["id"]])
        r = self.v.abrir(str(a))
        self.v.guardar(str(a), "chau", r["huella"])
        self.assertEqual(a.read_text(), "chau")
        self.archivo("otro.txt", "x", self.afuera)
        self.no(lambda: self.v.abrir(str(self.afuera / "otro.txt")))  # el de al lado, no
        self.lab.adjuntos.olvidar()
        self.no(lambda: self.v.abrir(str(a)))

    def test_un_enlace_no_lleva_afuera(self):
        self.archivo("secreto.txt", "hola", self.afuera)
        puente = self.docs / "puente"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(puente), str(self.afuera)], check=True, capture_output=True)
        self.addCleanup(os.rmdir, puente)
        self.no(lambda: self.v.abrir(str(puente / "secreto.txt")))
        self.no(lambda: self.v.guardar(str(puente / "secreto.txt"), "x", "", True))

    def test_claves_no(self):
        for nombre in ("claves.env", ".env", ".env.local", "id_rsa", "servidor.pem", ".npmrc"):
            a = self.archivo(nombre, "CLAVE=1")
            self.no(lambda: self.v.abrir(str(a)), "claves")
            self.no(lambda: self.v.guardar(str(a), "x", "", True), "claves")
        self.no(lambda: self.v.nuevo("claves.env", "x"))

    def test_ni_el_programa_ni_sus_datos(self):
        with mock.patch.object(carpetas, "autorizadas", lambda propias=(): {"todo": Path(visor.AQUI), "datos": Path(visor.CARPETA)}):
            self.no(lambda: self.v.abrir(str(visor.AQUI / "visor.py")), "ORION")
            self.no(lambda: self.v.abrir(str(self.archivo("config.json", "{}", Path(visor.CARPETA) / "x"))), "ORION")

    def test_lo_protegido_de_un_proyecto_se_mira_y_no_se_guarda(self):
        a = self.archivo("Tienda/fijo.py", "x = 1\n")
        id = self.lab.proyectos.agregar("Tienda", a.parent)
        self.lab.proyectos.guardar(id, {"protegidos": ["fijo.py"]})
        r = self.v.abrir(str(a))
        self.assertFalse(r["editable"])
        self.assertIn("protegido", r["nota"])
        self.no(lambda: self.v.guardar(str(a), "x = 2\n", r["huella"]), "protegido")


class Guardar(_Caso):
    def ida_y_vuelta(self, nombre, crudo, cambiar):
        a = self.archivo(nombre, crudo)
        r = self.v.abrir(str(a))
        self.v.guardar(str(a), cambiar(r["texto"]), r["huella"])
        return a.read_bytes()

    def test_respeta_codificacion_y_fines_de_linea(self):
        cambiar = lambda t: t.replace("dos", "DOS ñ")
        for crudo, queda in (("uno\r\ndos\r\ntres".encode(), "uno\r\nDOS ñ\r\ntres".encode()), ("á\ndos\n".encode("cp1252"), "á\nDOS ñ\n".encode("cp1252")),
                             ("\ufeffdos\r\n".encode(), "\ufeffDOS ñ\r\n".encode()), ("\ufeffdos\r\n".encode("utf-16-le"), "\ufeffDOS ñ\r\n".encode("utf-16-le")),
                             (b"uno\r\ndos\ntres\r\ncuatro\n", "uno\r\nDOS ñ\r\ntres\r\ncuatro\n".encode())):
            self.assertEqual(self.ida_y_vuelta("x.txt", crudo, cambiar), queda)

    def test_agregar_y_sacar_renglones_con_cortes_mezclados(self):
        self.assertEqual(self.ida_y_vuelta("x.txt", b"a\r\nb\nc\r\nd", lambda t: t.replace("b\n", "b\nnuevo\n")), b"a\r\nb\nnuevo\r\nc\r\nd")
        self.assertEqual(self.ida_y_vuelta("x.txt", b"a\r\nb\nc\r\nd", lambda t: "a\nd"), b"a\r\nd")
        self.assertEqual(self.ida_y_vuelta("x.txt", b"a\r\nb\nc", lambda t: t + "\nfin\n"), b"a\r\nb\nc\r\nfin\r\n")

    def test_una_letra_que_no_entraba(self):
        a = self.archivo("x.txt", "año".encode("cp1252"))
        r = self.v.guardar(str(a), "año 日本", self.v.abrir(str(a))["huella"])
        self.assertIn("UTF-8", r["nota"])
        self.assertEqual(a.read_text("utf-8"), "año 日本")

    def test_si_cambio_en_el_disco_avisa_y_no_pisa(self):
        a = self.archivo("x.py", "a\n")
        r = self.v.abrir(str(a))
        a.write_bytes(b"de otro\n")
        self.assertEqual(self.v.guardar(str(a), "mio\n", r["huella"]), {"cambio": True})
        self.assertEqual(a.read_bytes(), b"de otro\n")
        self.v.guardar(str(a), "mio\n", r["huella"], pisar=True)
        self.assertEqual(a.read_bytes(), b"mio\n")

    def test_queda_en_el_registro_y_se_deshace(self):
        a = self.archivo("x.py", "a\r\n")
        r = self.v.guardar(str(a), "b\n", self.v.abrir(str(a))["huella"])
        self.assertEqual(a.read_bytes(), b"b\r\n")
        self.assertIn("x.py", self.lab.registro.una(r["deshacer"])["detalle"])
        self.lab.registro.deshacer(r["deshacer"])
        self.assertEqual(a.read_bytes(), b"a\r\n")
        self.assertEqual([p.name for p in self.docs.iterdir()], ["x.py"])  # sin temporales

    def test_igual_no_toca_nada(self):
        a = self.archivo("x.py", "a\n")
        antes = a.stat().st_mtime_ns
        self.assertTrue(self.v.guardar(str(a), "a\n", self.v.abrir(str(a))["huella"])["igual"])
        self.assertEqual(a.stat().st_mtime_ns, antes)

    def test_si_falla_queda_el_de_antes(self):
        a = self.archivo("x.py", "a\n")
        h = self.v.abrir(str(a))["huella"]
        with mock.patch.object(visor.os, "replace", side_effect=PermissionError(13, "ocupado")):
            self.no(lambda: self.v.guardar(str(a), "b\n", h), "x.py")
        self.assertEqual(a.read_bytes(), b"a\n")
        self.assertEqual([p.name for p in self.docs.iterdir()], ["x.py"])
        self.assertEqual(self.lab.registro.lista(1)[0]["estado"], "falló")

    def test_codigo_nuevo(self):
        r = self.v.nuevo("gastos.py", "print('ñ')")
        a = Path(r["ruta"])
        self.assertEqual((a.parent, a.read_bytes()), (self.docs / "ORION", "print('ñ')\n".encode()))
        otro = self.v.nuevo("gastos.py", "x")
        self.assertEqual((otro["nombre"], a.read_bytes()), ("gastos (2).py", "print('ñ')\n".encode()))
        self.assertEqual(self.v.nuevo(r"..\..\afuera\x.py", "x")["donde"], str(self.docs / "ORION"))
        self.assertEqual((self.v.nuevo("notas", "x")["nombre"], self.v.nuevo(".gitignore", "x")["nombre"]), ("notas.txt", ".gitignore"))
        self.assertTrue(Path(self.v.nuevo("a.ps1", "x\ny")["ruta"]).read_bytes().startswith(b"\xef\xbb\xbfx\r\n"))
        for malo in ("", "...", "con.py", "nul", ".env"):
            self.no(lambda: self.v.nuevo(malo, "x"))

    def test_guardar_una_imagen(self):
        r = self.v.imagen("Zorro: en la nieve", "data:image/png;base64," + base64.b64encode(_PNG).decode())
        self.assertEqual((r["nombre"], Path(r["ruta"]).read_bytes()), ("Zorro en la nieve.png", _PNG))
        for malo in ("data:text/html;base64,PGI+", "data:image/png;base64," + base64.b64encode(b"MZ no es").decode(), "", None, "https://x/y.png"):
            self.no(lambda: self.v.imagen("x", malo))

    def test_adjuntar_y_abrir_con_su_programa(self):
        a = self.archivo("x.txt", "hola")
        self.assertEqual(self.v.adjuntar(str(a))["adjunto"]["nombre"], "x.txt")
        with mock.patch.object(abrir, "archivo") as f:
            self.v.con_su_programa(str(a))
            f.assert_called_once_with(str(a))
            self.no(lambda: self.v.con_su_programa(str(self.archivo("x.bat", "del *"))))
            f.assert_called_once()


class Bytes(_Caso):
    def setUp(self):
        super().setUp()
        v = self.v

        class M(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                v.mandar(self, self.path.removeprefix("/ver/"))
        s = ThreadingHTTPServer(("127.0.0.1", 0), M)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, args=(0.05,), daemon=True).start()
        self.base = f"http://127.0.0.1:{s.server_port}"
        self.crudo = os.urandom(700_000)
        self.url = self.v.abrir(str(self.archivo("v.mp4", self.crudo)))["url"]

    def pedir(self, url, parte=None):
        try:
            with urllib.request.urlopen(urllib.request.Request(self.base + url, headers={"Range": parte} if parte else {}), timeout=10) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.headers, b""

    def test_entero_y_por_partes(self):
        codigo, cabeceras, todo = self.pedir(self.url)
        self.assertEqual((codigo, cabeceras["Content-Type"], todo), (200, "video/mp4", self.crudo))
        self.assertIn("sandbox", cabeceras["Content-Security-Policy"])
        for parte, queda in (("bytes=0-", self.crudo), ("bytes=100-199", self.crudo[100:200]), ("bytes=-50", self.crudo[-50:]), ("bytes=699999-9999999", self.crudo[-1:])):
            codigo, cabeceras, pedazo = self.pedir(self.url, parte)
            self.assertEqual((codigo, pedazo), (206, queda), parte)
            self.assertTrue(cabeceras["Content-Range"].endswith("/700000"))
        self.assertEqual(self.pedir(self.url, "bytes=700000-")[0], 416)
        self.assertEqual(self.pedir(self.url, "bytes=0-1,5-6")[0], 200)

    def test_sin_ficha_o_sin_permiso_nada(self):
        self.assertEqual(self.pedir("/ver/x")[0], 404)
        self.assertEqual(self.pedir("/ver/")[0], 404)
        with mock.patch.object(carpetas, "personales", lambda: {}):
            self.assertEqual(self.pedir(self.url)[0], 404)
        self.assertEqual(self.pedir(self.url)[0], 200)
        (self.docs / "v.mp4").unlink()
        self.assertEqual(self.pedir(self.url)[0], 404)

    def test_la_misma_ficha_para_el_mismo_archivo(self):
        self.assertEqual(self.v.abrir(str(self.docs / "v.mp4"))["url"], self.url)


if __name__ == "__main__":
    unittest.main()
