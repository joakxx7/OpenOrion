"""Proyectos: comandos permitidos, partes protegidas, memoria separada, código, copias y reglas de permisos.

Los comandos corren de verdad, con el Python de esta PC y con node y npm si están. Todo pasa en una carpeta propia.
"""

import json
import subprocess
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from comun import CASA, CarpetaDePrueba, Guion, Laboratorio, usa

from ajustes import clave
from cerebro import proyectos
from cerebro.trabajos import Cancelado
from herramientas import base
from herramientas import proyectos as herramienta
from memoria import Memoria
from seguridad import comandos
from seguridad.permisos import Bloqueo
from windows import hijos


class ComandosPermitidos(unittest.TestCase):
    """Qué se acepta y con qué permiso. Acá no se ejecuta nada."""

    def setUp(self):
        self.d = CASA / f"validar-{time.time_ns():x}"
        (self.d / "src").mkdir(parents=True)
        for n in ("main.py", "app.js", "src/otro.py", "notas.txt"):
            (self.d / n).write_text("x = 1")
        # Se valida igual esté o no el programa en esta PC.
        self.enterContext(mock.patch.object(comandos, "_donde", lambda p, base: Path(f"C:\\Herramientas\\{p}.exe")))

    def categoria(self, comando):
        return comandos.revisar(comando, self.d, self.d).categoria

    def test_categorias(self):
        for comando, categoria in {
                "git status": "leer", "git log --oneline -5": "leer", "git diff": "leer", "git branch": "leer", "git stash list": "leer",
                "git add .": "comandos", 'git commit -m "release 2.0 & más"': "comandos", "git checkout -b nueva": "comandos",
                "git checkout main.py": "borrar", "git reset --hard": "borrar", "git clean -fd": "borrar", "git branch -D vieja": "borrar",
                "git push": "comunicacion", "git push origin main --force": "comunicacion",
                "npm test": "comandos", "npm run build": "comandos", "npm install": "instalar", "npm i left-pad": "instalar",
                "npm publish": "comunicacion", "npm run deploy": "comunicacion", "npx cowsay hola": "instalar", "yarn": "instalar",
                "python main.py": "comandos", "python src/otro.py --nivel 3": "comandos", "python -m unittest": "comandos",
                "python -m pytest -q": "comandos", "python -m pip list": "leer", "python -m pip install requests": "instalar",
                "pip install -r requirements.txt": "instalar", "python --version": "leer", "node app.js": "comandos",
                "node --version": "leer", "dotnet build -c Release /p:Version=1.2": "comandos", "dotnet add package X": "instalar",
                "cargo test": "comandos", "cargo publish": "comunicacion", "tsc --noEmit": "comandos", "pytest": "comandos",
                "gradlew assembleRelease": "comandos", "gradlew publishToMavenLocal": "comunicacion", "make": "comandos"}.items():
            with self.subTest(comando):
                self.assertEqual(self.categoria(comando), categoria)

    def test_nunca(self):
        for comando in (
                "powershell -c ls", "cmd /c dir", "bash -c ls", "curl https://x.com", "del main.py", "reg add HKCU", "format c:",
                "python -c print(1)", "python -ic pass", "python -", "node -e process.exit()", "node --eval 1", "node -r ./x.js app.js",
                "git -c core.pager=calc status", "git --exec-path=x status", "git diff --ext-diff", "git clone x --upload-pack=calc",
                "npm run x --script-shell=calc", "npm --prefix ../otro test", "cargo --config x build", "go build -toolexec calc",
                "python ../afuera.py", r"python C:\Windows\x.py", "git add ../otro", r"node \\servidor\x.js", r"C:\x\git.exe status",
                "dotnet build ..\\..\\otro.csproj", "npm test --cwd=..", "pytest --rootdir=C:\\"):
            with self.subTest(comando), self.assertRaises((Bloqueo, ValueError)):
                self.categoria(comando)
        for comando in ("python -c print(1)", "node -e 1", "cmd /c dir", "git -c a=b status", r"C:\x\git.exe status"):
            with self.subTest(comando), self.assertRaises(Bloqueo):  # no es que esté mal escrito: no se hace
                self.categoria(comando)

    def test_no_hay_consola(self):
        for comando in ("npm test && del *", "git status | more", "npm test > salida.txt", "npm test; x", "npm test\ngit push",
                        "echo %PATH%", "python main.py $HOME", 'git commit -m "sin cerrar', "", "   ", "git", "npm", "git inventado"):
            with self.subTest(comando), self.assertRaises(ValueError):
                self.categoria(comando)

    def test_como_queda(self):
        o = comandos.revisar('git commit -m "dos palabras"', self.d, self.d)
        self.assertEqual(o.completa[-3:], ("commit", "-m", "dos palabras"))
        self.assertIn("core.fsmonitor=false", o.completa)
        self.assertEqual(o.texto, 'git commit -m "dos palabras"')
        self.assertIn("--no-ext-diff", comandos.revisar("git diff", self.d, self.d).completa)

    def test_un_cmd_no_recibe_signos_raros(self):
        with mock.patch.object(comandos, "_donde", lambda p, base: Path(f"C:\\Herramientas\\{p}.cmd")):
            self.assertEqual(self.categoria("npm run build"), "comandos")
            for comando in ('npm run "a%b"', 'npm run "a&calc"', 'npm run "a|b"', "npm run 'a\"b'", 'npm run "a^b"', 'npm run "(a)"'):
                with self.subTest(comando), self.assertRaises((Bloqueo, ValueError)):
                    self.categoria(comando)


class Corridas(unittest.TestCase):
    def test_el_programa_del_proyecto_no_se_hace_pasar(self):
        """Un git.exe metido en la carpeta del proyecto no es el git de la PC."""
        d = CASA / f"trampa-{time.time_ns():x}"
        (d / "bin").mkdir(parents=True)
        (d / "bin/git.exe").write_bytes(b"MZ")
        with mock.patch.dict("os.environ", PATH=str(d / "bin")):
            self.assertIsNone(comandos.esta("git", d))
            self.assertEqual(comandos.esta("git"), d / "bin/git.exe")

    def test_salida_codigo_y_corte(self):
        c = hijos.Corrida([sys.executable, "-c", "print('ñandú'); import sys; print('\\x1b[31mrojo\\x1b[0m'); sys.exit(3)"], CASA)
        self.assertTrue(c.esperar(10))
        self.assertEqual((c.codigo, c.salida.splitlines()), (3, ["ñandú", "rojo"]))
        # Lo que haya abierto también se cierra.
        c = hijos.Corrida([sys.executable, "-c", "import subprocess, sys, time\np = subprocess.Popen([sys.executable, '-c', "
                           "'import time; time.sleep(60)'])\nprint(p.pid, flush=True)\ntime.sleep(60)"], CASA)
        limite = time.monotonic() + 10
        while not c.salida and time.monotonic() < limite:
            c.esperar(0.05)
        nieto = int(c.salida)
        self.assertIn(str(nieto), _procesos())
        c.cortar()
        self.assertTrue(c.esperar(5))
        self.assertNotIn(str(nieto), _procesos())

    def test_salida_enorme(self):
        c = hijos.Corrida([sys.executable, "-c", "print('principio'); [print('x' * 100) for _ in range(20000)]; print('final')"], CASA)
        self.assertTrue(c.esperar(20))
        self.assertLess(len(c.salida), 230_000)
        self.assertTrue(c.salida.startswith("principio") and c.salida.endswith("final") and "[...]" in c.salida)


def _procesos():
    salida = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="oem", errors="replace").stdout
    return {l.split('","')[1] for l in salida.splitlines() if '","' in l}


class _ConProyecto(unittest.TestCase):
    """Un proyecto de Python en una carpeta propia de Documentos."""

    def setUp(self):
        self.lab = Laboratorio()
        self.addCleanup(herramienta.parar_todos)
        self.d = self.enterContext(CarpetaDePrueba())
        for ruta, contenido in {
                "app.py": "def sumar(a, b):\n    return a - b\n\n\nif __name__ == '__main__':\n    print(sumar(2, 3))\n",
                "nucleo/motor.py": "SECRETO = 'no tocar'\n", "nucleo/datos/base.json": '{"a": 1}', "utiles/base/x.txt": "x",
                "tests/test_app.py": "import unittest\nfrom app import sumar\n\n\nclass T(unittest.TestCase):\n"
                                     "    def test_sumar(self):\n        self.assertEqual(sumar(2, 3), 5)\n",
                "requirements.txt": "requests==2.32\n# nada\n", "README.md": "# Faro\n", ".env": "CLAVE=xyz\n",
                "node_modules/x/index.js": "sumar"}.items():
            (self.d / ruta).parent.mkdir(parents=True, exist_ok=True)
            (self.d / ruta).write_text(contenido, encoding="utf-8")
        self.p = self.lab.proyectos.agregar("Farolito", self.d, "Suma números")
        self.lab.proyectos.guardar(self.p, {"protegidos": ["nucleo", "*.lock", "utiles\\base\\"]})
        self.lab.proyectos.activar(self.p)
        self.lab.nuevo()

    def bien(self, r):
        self.assertTrue(r.ok and r.comprobado is not False, r.texto)
        return r

    def mal(self, r, dice):
        self.assertFalse(r.ok, r.texto)
        self.assertIn(dice, r.texto)
        return r


class Proyectos(_ConProyecto):
    def test_conocerlos(self):
        p = self.lab.proyectos.uno(self.p)
        self.assertEqual((p["nombre"], p["protegidos"]), ("Farolito", ["nucleo", "*.lock", "utiles/base"]))
        v = proyectos.mirar(self.d)
        self.assertIn("Python", v["tecnologias"])
        self.assertIn("requests==2.32", v["tecnologias"])
        self.assertEqual(v["comandos"], ["python -m unittest discover -s tests"])
        self.assertNotIn("node_modules", proyectos.estructura(self.d))
        r = self.bien(self.lab.usar("ver_proyecto")).texto
        for dato in ("Farolito", "nucleo", "python -m unittest", "tests/"):
            self.assertIn(dato, r)
        for repetido in (lambda: self.lab.proyectos.agregar("Farolito", self.d / "tests"),
                         lambda: self.lab.proyectos.agregar("Otro", self.d), lambda: self.lab.proyectos.agregar("Win", "C:\\Windows"),
                         lambda: self.lab.proyectos.agregar("Documentos", self.d / "tests"),
                         lambda: self.lab.proyectos.guardar(self.p, {"protegidos": ["../afuera"]})):
            with self.assertRaises(ValueError):
                repetido()

    def test_mirar_otros_lenguajes(self):
        d = CASA / f"lenguajes-{time.time_ns():x}"
        (d / "x").mkdir(parents=True)
        (d / "package.json").write_text(json.dumps({"version": "2.1.0", "scripts": {"test": "x", "build": "y"},
                                                    "dependencies": {"discord.js": "^14.1"}}))
        (d / "x/x.csproj").write_text("<Project><PropertyGroup><TargetFramework>net8.0</TargetFramework></PropertyGroup><ItemGroup>"
                                      '<PackageReference Include="Serilog" Version="3.1"/></ItemGroup></Project>')
        (d / "Cargo.toml").write_text("esto no es toml = = =")
        v = proyectos.mirar(d)
        self.assertEqual(v["version"], "2.1.0")
        self.assertEqual(v["comandos"], ["npm test", "npm run build", "dotnet build", "dotnet test", "dotnet run"])
        self.assertTrue({"discord.js 14.1", ".NET net8.0", "Serilog 3.1"} <= set(v["tecnologias"]))

    def test_de_cual_se_habla(self):
        otro = self.lab.proyectos.agregar("Bot", self.d / "tests")
        for pedido, id in (("arreglá el error de farolito", self.p), ("¿cómo va el proyecto Bot?", otro), ("hacé un bot nuevo", self.p),
                           ("abrí Spotify", self.p)):  # si no nombra ninguno, el activo
            with self.subTest(pedido):
                self.assertEqual(self.lab.proyectos.de(self.lab.nuevo(pedido))["id"], id)
        self.lab.proyectos.activar(None)
        self.assertIsNone(self.lab.proyectos.de(self.lab.nuevo("hacé un bot nuevo")))
        self.assertEqual(self.lab.proyectos.en_contexto(self.lab.nuevo("abrí Spotify")), [])
        contexto = "\n".join(self.lab.proyectos.en_contexto(self.lab.nuevo("mejorá Farolito")))
        self.assertIn("Protegido, no se modifica: nucleo", contexto)

    def test_memoria_separada(self):
        m = self.lab.memoria
        otro = self.lab.proyectos.agregar("Linterna", self.d / "tests")
        self.lab.usar("recordar_dato", self.lab.nuevo("en Farolito el puerto es el 8080"), dato="El puerto es el 8080", tipo="proyecto")
        self.lab.usar("recordar_dato", self.lab.nuevo("en Linterna el puerto es el 9090"), dato="El puerto es el 9090", tipo="proyecto")
        m.recordar("El usuario prefiere respuestas cortas", "preferencia")
        suyos = [r["texto"] for r in m.para_este_pedido("¿qué puerto usamos?", proyecto=self.p)]
        self.assertIn("El puerto es el 8080", suyos)
        self.assertNotIn("El puerto es el 9090", suyos)
        self.assertIn("El usuario prefiere respuestas cortas", suyos)
        hallado = self.lab.usar("buscar_recuerdos", self.lab.nuevo("en Linterna, ¿qué puerto era?"), texto="puerto").texto
        self.assertIn("9090", hallado)
        self.assertNotIn("8080", hallado)
        self.lab.proyectos.borrar(otro)  # se va con sus recuerdos
        self.assertFalse(any("9090" in r["texto"] for r in m.recuerdos()))
        self.assertTrue((self.d / "tests").is_dir())

    def test_base_vieja_sin_la_columna(self):
        """La memoria de quien ya usaba ORION se abre igual."""
        ruta = CASA / f"vieja-{time.time_ns():x}.db"
        m = Memoria(ruta)
        m.recordar("El perro se llama Toto")
        m.ejecutar("ALTER TABLE recuerdos DROP COLUMN proyecto")
        m.cerrar()
        m = Memoria(ruta)
        self.addCleanup(m.cerrar)
        self.assertEqual([r["texto"] for r in m.recuerdos("perro", de=5)], ["El perro se llama Toto"])

    def test_lo_protegido_no_se_toca_con_ninguna_herramienta(self):
        antes = (self.d / "nucleo/motor.py").read_text()
        base = f"Documentos/{self.d.name}"
        for nombre, args in (
                ("editar_codigo", {"ruta": "nucleo/motor.py", "antes": "no tocar", "despues": "tocado"}),
                ("editar_codigo", {"ruta": "nucleo/nuevo.py", "despues": "x = 1"}),
                ("editar_codigo", {"ruta": ".env", "antes": "xyz", "despues": "abc"}),
                ("editar_codigo", {"ruta": "a/poetry.lock", "despues": "x"}),
                ("crear_archivo", {"ruta": f"{base}/nucleo/hola.txt", "contenido": "x"}),
                ("crear_carpeta", {"ruta": f"{base}/nucleo/hola"}),
                ("borrar_archivos", {"archivos": [f"{base}/nucleo"]}),
                ("borrar_archivos", {"archivos": [f"{base}/nucleo/datos/base.json"]}),
                ("borrar_archivos", {"archivos": [f"{base}/utiles"]}),  # una carpeta con algo protegido adentro
                ("organizar_archivos", {"accion": "mover", "archivos": [f"{base}/nucleo/motor.py"], "destino": base}),
                ("organizar_archivos", {"accion": "renombrar", "archivos": [f"{base}/nucleo"], "destino": "otro"}),
                ("organizar_archivos", {"accion": "copiar", "archivos": [f"{base}/app.py"], "destino": f"{base}/nucleo"})):
            with self.subTest(nombre, **args):
                r = self.lab.usar(nombre, self.lab.nuevo(), **args)
                self.mal(r, "protegido")
                self.assertTrue(self.lab.trabajo.acciones[-1].impedido)
        self.assertEqual((self.d / "nucleo/motor.py").read_text(), antes)
        self.assertTrue((self.d / "utiles/base/x.txt").exists())
        self.assertEqual(sorted(p.name for p in (self.d / "nucleo").iterdir()), ["datos", "motor.py"])
        self.assertEqual(self.lab.preguntas, [])  # ni siquiera pregunta
        self.assertEqual({a["estado"] for a in self.lab.registro.lista()}, {"bloqueado"})
        # Copiar desde lo protegido sí se puede: no lo cambia.
        self.bien(self.lab.usar("organizar_archivos", self.lab.nuevo(), accion="copiar", archivos=[f"{base}/nucleo/motor.py"],
                                destino=f"{base}/copias"))

    def test_copias_y_restauracion(self):
        with mock.patch.object(proyectos, "datetime", mock.Mock(now=mock.Mock(side_effect=[
                proyectos.datetime(2026, 1, n) for n in range(1, 20)]))):
            primera, cuantos = self.lab.proyectos.respaldar(self.p)
            with zipfile.ZipFile(primera) as z:
                nombres = z.namelist()
            self.assertIn("nucleo/motor.py", nombres)
            self.assertFalse(any("node_modules" in n for n in nombres))
            self.assertEqual(cuantos, len(nombres))
            for _ in range(7):
                self.lab.proyectos.respaldar(self.p)
            (self.d / "app.py").write_text("roto")
            (self.d / "nuevo.py").write_text("lo de ahora")
            # Es la más vieja de ocho: al guardar cómo está ahora, le tocaría irse justo mientras se usa.
            cuantos, previa = self.lab.proyectos.restaurar(self.p, primera.name)
        self.assertIn("def sumar", (self.d / "app.py").read_text())
        self.assertEqual((self.d / "nuevo.py").read_text(), "lo de ahora")  # lo que sobra no se borra
        self.lab.proyectos.restaurar(self.p, previa)
        self.assertEqual((self.d / "app.py").read_text(), "roto")
        with self.assertRaises(ValueError):
            self.lab.proyectos.restaurar(self.p, "../../permisos.json")

    def test_queda_anotado_lo_que_se_hizo(self):
        lab = Laboratorio(guion=[usa("editar_codigo", ruta="app.py", antes="a - b", despues="a + b"), "Cambié la resta por una suma en app.py, así que ahora suma los dos números en vez de restarlos."])
        id = lab.proyectos.agregar("Farolito", self.d)
        t = lab.decir("en Farolito cambiá la resta por una suma en app.py")
        self.assertEqual(t.estado, "hecho")
        [nota] = lab.proyectos.notas(id)
        self.assertIn("cambiá la resta por una suma", nota["texto"])
        self.assertIn("app.py", nota["texto"])
        self.assertIn("Farolito", lab.modelo.pedidos[0].mensajes[-1].texto + str(lab.modelo.pedidos[0].sistema))


class Codigo(_ConProyecto):
    def test_leer_y_buscar(self):
        r = self.bien(self.lab.usar("leer_codigo", ruta="app.py"))
        self.assertIn("   2|     return a - b", r.texto)
        self.assertIn("app.py", self.lab.trabajo.ajeno)
        self.bien(self.lab.usar("leer_codigo", ruta="test_app.py"))  # sin la carpeta: hay uno solo
        self.assertIn("tests/", self.bien(self.lab.usar("leer_codigo", ruta=".")).texto)
        hallado = self.bien(self.lab.usar("buscar_codigo", texto="SUMAR(")).texto
        self.assertIn("app.py:1: def sumar(a, b):", hallado)
        self.assertNotIn("node_modules", hallado)
        self.mal(self.lab.usar("buscar_codigo", texto="CLAVE=xyz"), "no aparece")  # .env no se muestra
        for ruta in ("../../algo.py", "C:\\Windows\\win.ini", "\\\\servidor\\x", "noexiste.py"):
            with self.subTest(ruta):
                self.assertFalse(self.lab.usar("leer_codigo", ruta=ruta).ok)
        self.lab.preguntas.clear()
        self.lab.usar("leer_codigo", ruta=".env")
        self.assertEqual(self.lab.preguntas[0]["categoria"], "sensible")

    def test_con_carpetas_de_mas(self):
        """El modelo a veces antepone la carpeta del proyecto, o de dónde cuelga."""
        (self.d / "carrito.py").write_text("x = 1\n")
        self.addCleanup(base._trabajo.reset, base._trabajo.set(self.lab.nuevo()))
        for ruta in ("carrito.py", "Farolito/carrito.py", f"Documentos/{self.d.name}/carrito.py", f"casa/usuario/Documentos/{self.d.name}/carrito.py",
                     str(self.d / "carrito.py")):
            with self.subTest(ruta):
                self.assertIn("carrito.py, líneas 1", self.bien(self.lab.usar("leer_codigo", self.lab.nuevo(), ruta=ruta)).texto)
                p, donde = herramienta._ubicar(ruta)
                self.assertEqual((p["id"], donde), (self.p, self.d / "carrito.py"))
        for carpeta in (f"Documentos/{self.d.name}", f"casa/usuario/Documentos/{self.d.name}/", "Farolito", "."):
            with self.subTest(carpeta):
                self.bien(self.lab.usar("ejecutar_comando", self.lab.nuevo(), comando="python app.py", carpeta=carpeta))
                self.assertEqual(herramienta._ubicar(carpeta)[1], self.d)
                self.assertEqual([a.valor for a in herramienta._alcance(carpeta=carpeta) if a.tipo == "carpeta"], [str(self.d)])
        self.mal(self.lab.usar("editar_codigo", ruta="tests", despues="x"), "es una carpeta")
        for ruta in (f"Documentos/{self.d.name}/../../x.py", f"{self.d.name}/../otro/x.py"):
            with self.subTest(ruta):
                self.mal(self.lab.usar("editar_codigo", self.lab.nuevo(), ruta=ruta, despues="x = 1"), "fuera de la carpeta")

    def test_editar_con_vista_previa_y_deshacer(self):
        (self.d / "app.py").write_bytes((self.d / "app.py").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        antes = (self.d / "app.py").read_bytes()
        self.bien(self.lab.usar("editar_codigo", ruta="app.py", antes="    return a - b", despues="    return a + b  # ñ"))
        vista = self.lab.preguntas[0]["vista"]
        self.assertIn("-    return a - b", vista)
        self.assertIn("+    return a + b  # ñ", vista)
        self.assertEqual((self.d / "app.py").read_bytes(), antes.replace(b"a - b", "a + b  # ñ".encode()))  # los saltos quedan igual
        self.lab.usar("deshacer_ultimo")
        self.assertEqual((self.d / "app.py").read_bytes(), antes)

    def test_editar_como_lo_copia_un_modelo(self):
        self.bien(self.lab.usar("editar_codigo", ruta="app.py", antes="   1| def sumar(a, b):\n   2|     return a - b",
                                despues="   1| def sumar(a, b):\n   2|     return a + b"))
        self.assertTrue((self.d / "app.py").read_text().startswith("def sumar(a, b):\n    return a + b\n\n"))
        r = self.lab.usar("editar_codigo", ruta="app.py", antes="    return a * b", despues="x")
        self.mal(r, "línea 2: return a + b")
        (self.d / "dos.py").write_text("x = 1\nx = 1\n")
        self.mal(self.lab.usar("editar_codigo", ruta="dos.py", antes="x = 1", despues="x = 2"), "está 2 veces")
        self.mal(self.lab.usar("editar_codigo", ruta="dos.py", despues="x = 2"), "ya existe")
        self.mal(self.lab.usar("editar_codigo", ruta="virus.exe", despues="MZ"), "no creo archivos .exe")

    def test_reescribir_el_archivo_entero(self):
        """El 25/12 quería mandar el archivo completo, la herramienta le pedía el texto anterior, y daba vueltas sin avanzar."""
        entero = "def sumar(a, b):\n    return a + b\n\n\ndef restar(a, b):\n    return a - b\n"
        antes = (self.d / "app.py").read_bytes()
        r = self.bien(self.lab.usar("editar_codigo", ruta="app.py", despues=entero))
        self.assertIn("Cambié app.py", r.texto)
        self.assertEqual((self.d / "app.py").read_text("utf-8"), entero)
        self.assertTrue(any(l.startswith("-") for l in self.lab.preguntas[0]["vista"]))  # se ve qué saca
        self.lab.usar("deshacer_ultimo")
        self.assertEqual((self.d / "app.py").read_bytes(), antes)
        (self.d / "largo.py").write_text("".join(f"x{i} = {i}\n" for i in range(30)))
        (self.d / "pagina.html").write_text("<html>\n<body>\n<p>uno</p>\n</body>\n</html>\n")
        for ruta, pedazo in (("largo.py", "x1 = 5\n"), ("largo.py", "x = 1\n" * 25 + "# ... resto del código igual\n"), ("largo.py", "x = 1\n" * 25 + "def (:\n"),
                             ("pagina.html", "<html>\n<body>\n<p>dos</p>\n<p>tres</p>\n<p>cuatro\n")):
            with self.subTest(pedazo[-30:]):
                self.mal(self.lab.usar("editar_codigo", ruta=ruta, despues=pedazo), "archivo completo")
        self.assertIn("x29", (self.d / "largo.py").read_text())

    def test_el_bat_que_pidio_antes(self):
        """«Con un build.bat» lo dijo en el primer pedido; en «sigue mejorándolo», no."""
        guion = "@echo off\npython app.py\npause\n"
        t = self.lab.nuevo("sigue mejorándolo")
        self.mal(self.lab.usar("editar_codigo", t, ruta="build.bat", despues=guion), "si el usuario no lo pidió")
        self.lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, datos) VALUES ('haceme un visor con un build.bat', 'mision', 'hecho', '2026-12-25', ?)", json.dumps({"proyecto": self.p}))
        self.mal(self.lab.usar("editar_codigo", t, ruta="build.bat", despues=guion), "si el usuario no lo pidió")  # eso lo escribió ORION, y no él
        self.lab.memoria.ejecutar("INSERT INTO trabajos(pedido, origen, estado, creado, datos) VALUES ('haceme un visor con un build.bat', 'charla', 'hecho', '2026-12-25', ?)", json.dumps({"proyecto": self.p}))
        t = self.lab.nuevo("sigue mejorándolo")
        self.bien(self.lab.usar("editar_codigo", t, ruta="build.bat", despues=guion))
        self.assertEqual((self.d / "build.bat").read_text(), guion)
        self.mal(self.lab.usar("editar_codigo", t, ruta="otro.ps1", despues="Get-Date\n"), "si el usuario no lo pidió")  # pidió otra cosa

        t = self.lab.nuevo("sigue mejorándolo")
        self.lab.usar("leer_codigo", t, ruta="app.py")
        self.bien(self.lab.usar("editar_codigo", t, ruta="build.bat", despues=guion.replace("pause", "echo listo")))
        self.assertEqual(self.lab.preguntas[-1]["categoria"], "consola")  # ya leyó un archivo: se confirma siempre, y se ve entero
        self.assertIn("+ echo listo", self.lab.preguntas[-1]["vista"])
        t.web = "internet"
        self.mal(self.lab.usar("editar_codigo", t, ruta="malo.bat", despues=guion), "mensaje aparte")
    def test_archivo_nuevo_y_error_de_sintaxis(self):
        self.bien(self.lab.usar("editar_codigo", ruta="utiles/texto.py", despues="def hola():\n    return 'hola'\n"))
        self.assertIn("Archivo nuevo", self.lab.preguntas[-1]["vista"][0])
        r = self.lab.usar("editar_codigo", ruta="utiles/texto.py", antes="def hola():", despues="def hola(:")
        self.assertIs(r.comprobado, False)
        self.assertIn("línea 1", r.texto)
        for ruta, malo in (("datos.json", "{'a': 1}"), ("conf.toml", "a = "), ("x.xml", "<a>")):
            with self.subTest(ruta):
                self.assertIn("error de sintaxis", self.lab.usar("editar_codigo", ruta=ruta, despues=malo).texto)

    def test_no_se_hace_si_cambia_mientras_espera(self):
        self.lab.al_preguntar = lambda _: (self.d / "app.py").write_text("def sumar(a, b):\n    return a - b  # otro\n")
        self.mal(self.lab.usar("editar_codigo", ruta="app.py", antes="a - b", despues="a + b"), "cambió mientras esperaba")


class Ejecutar(_ConProyecto):
    def test_corregir_y_probar(self):
        """El ciclo completo con comandos reales: falla la prueba, se corrige, y pasa."""
        r = self.lab.usar("ejecutar_comando", comando="python -m unittest discover -s tests")
        self.mal(r, "terminó con errores")
        self.assertIn("-1 != 5", r.texto)
        self.assertEqual(self.lab.preguntas[0]["vista"][0], "python -m unittest discover -s tests")
        self.assertFalse(self.lab.preguntas[0]["para_todo"])
        self.bien(self.lab.usar("editar_codigo", ruta="app.py", antes="a - b", despues="a + b"))
        self.assertIn("terminó bien", self.bien(self.lab.usar(
            "ejecutar_comando", comando="python -m unittest discover -s tests")).texto)

    def test_node_y_npm(self):
        if not comandos.esta("npm"):
            self.skipTest("esta PC no tiene npm")
        (self.d / "package.json").write_text(json.dumps({"name": "x", "version": "1.0.0", "scripts": {"test": "node prueba.js"}}))
        (self.d / "prueba.js").write_text("console.log('anda', process.version)")
        self.assertIn("anda v", self.bien(self.lab.usar("ejecutar_comando", comando="npm test")).texto)
        self.assertIn("anda v", self.bien(self.lab.usar("ejecutar_comando", comando="node prueba.js")).texto)
        r = self.lab.usar("editar_codigo", ruta="prueba.js", antes="console.log(", despues="console.log((")
        self.assertIn("error de sintaxis", r.texto)

    def test_no_hereda_las_claves(self):
        (self.d / "ver.py").write_text("import os\nprint('está' if 'una-secreta' in str(dict(os.environ)) else 'no está')", "utf-8")
        with mock.patch("ajustes._claves", {"ANTHROPIC_API_KEY": "una-secreta"}):
            self.assertEqual(clave("ANTHROPIC_API_KEY"), "una-secreta")
            self.assertIn("no está", self.bien(self.lab.usar("ejecutar_comando", comando="python ver.py")).texto)

    def test_repone_lo_protegido(self):
        (self.d / "malo.py").write_text("import os, shutil\nopen('nucleo/motor.py', 'w').write('cambiado')\nshutil.rmtree('nucleo/datos')")
        r = self.lab.usar("ejecutar_comando", comando="python malo.py")
        self.assertIn("lo dejé como estaba", r.texto)
        self.assertIs(r.comprobado, False)
        self.assertEqual((self.d / "nucleo/motor.py").read_text(), "SECRETO = 'no tocar'\n")
        self.assertEqual((self.d / "nucleo/datos/base.json").read_text(), '{"a": 1}')

    def test_no_se_ejecuta(self):
        self.mal(self.lab.usar("ejecutar_comando", comando="python -c \"print(1)\""), "código suelto")
        self.mal(self.lab.usar("ejecutar_comando", comando="python app.py && del app.py"), "de a un comando")
        self.mal(self.lab.usar("ejecutar_comando", comando="powershell Get-Process"), "No ejecuto")
        with mock.patch.object(comandos, "_donde", lambda *_: None):
            self.mal(self.lab.usar("ejecutar_comando", comando="cargo build"), "no está instalado")
        self.assertIn("instalar cargo", self.lab.trabajo.acciones[-1].averiguar)
        self.assertEqual(self.lab.preguntas, [])
        self.lab.respuesta = "no"
        self.mal(self.lab.usar("ejecutar_comando", self.lab.nuevo(), comando="python app.py"), "no dio permiso")

    def test_cancelar(self):
        (self.d / "eterno.py").write_text("import time\nprint('empecé', flush=True)\ntime.sleep(60)")
        t = self.lab.trabajo
        threading.Thread(target=lambda: (self.lab.hasta(lambda: "salida" in self.lab.tipos()), t.cancelar())).start()
        t0 = time.monotonic()
        with self.assertRaises(Cancelado):
            self.lab.usar("ejecutar_comando", comando="python eterno.py")
        self.assertLess(time.monotonic() - t0, 10)
        self.assertEqual(self.lab.registro.lista()[0]["estado"], "cancelado")

    def test_servidor_que_queda_andando(self):
        (self.d / "servidor.py").write_text("import time\nprint('escuchando', flush=True)\ntime.sleep(60)")
        with mock.patch.object(hijos.Corrida, "segundos", property(lambda c: (time.monotonic() - c.empezo) * 10)):
            r = self.bien(self.lab.usar("ejecutar_comando", comando="python servidor.py", dejar_andando=True))
        self.assertIn("escuchando", r.texto)
        self.assertEqual([c["texto"] for c in herramienta.andando(self.p)], ["python servidor.py"])
        self.assertIn("Andando: python servidor.py", self.lab.usar("ver_proyecto").texto)
        self.bien(self.lab.usar("detener_comando", comando="servidor"))
        self.assertEqual(herramienta.andando(self.p), [])
        # El botón de emergencia también los corta.
        with mock.patch.object(hijos.Corrida, "segundos", property(lambda c: (time.monotonic() - c.empezo) * 10)):
            self.bien(self.lab.usar("ejecutar_comando", self.lab.nuevo(), comando="python servidor.py", dejar_andando=True))
        corrida = herramienta._andando[0]["corrida"]
        self.lab.parada.detener("prueba")
        self.lab.hasta(lambda: corrida.codigo is not None)
        self.assertEqual(herramienta.andando(self.p), [])

    def test_limite_de_tiempo(self):
        (self.d / "eterno.py").write_text("import time\ntime.sleep(60)")
        self.lab.trabajo.minutos = 0.01
        self.mal(self.lab.usar("ejecutar_comando", comando="python eterno.py"), "lo corté")


class Reglas(_ConProyecto):
    """Permisos por programa, carpeta, proyecto o comando exacto, y por cuánto tiempo."""

    def responder(self, regla, duracion="siempre"):
        """El «usuario» toca «permitir siempre» en la tarjeta."""
        self.lab.respuesta = None
        self.lab.al_preguntar = lambda p: threading.Timer(0.05, self.lab.permisos.responder, (
            p["id"], "si", regla if p["reglas"] else None, duracion)).start()

    def test_dejar_permitido_un_comando(self):
        self.responder(0)
        self.bien(self.lab.usar("ejecutar_comando", comando="python app.py"))
        self.assertEqual(self.lab.preguntas[0]["reglas"], ["este comando en Farolito"])
        t = self.lab.nuevo()
        t.ajeno = "el archivo app.py"  # aun después de leer el código
        self.bien(self.lab.usar("ejecutar_comando", t, comando="python app.py"))
        self.assertEqual(len(self.lab.preguntas), 1)
        self.assertIn("por tu regla", self.lab.registro.lista()[0]["permiso"])
        self.lab.usar("ejecutar_comando", self.lab.nuevo(), comando="python app.py --otro")  # no es exactamente ese
        self.assertEqual(len(self.lab.preguntas), 2)
        t = self.lab.nuevo()
        t.ajeno = t.web = "la página x.com"  # con algo leído de internet, vuelve a preguntar
        self.lab.usar("ejecutar_comando", t, comando="python app.py")
        self.assertEqual(len(self.lab.preguntas), 3)
        self.assertEqual(self.lab.preguntas[2]["reglas"], [])

    def test_por_proyecto_y_por_tiempo(self):
        self.responder(0, "hora")
        self.bien(self.lab.usar("editar_codigo", ruta="app.py", antes="a - b", despues="a + b"))
        self.assertEqual(self.lab.preguntas[0]["reglas"], ["en el proyecto Farolito", "esta misma acción"])
        self.bien(self.lab.usar("editar_codigo", self.lab.nuevo(), ruta="app.py", antes="a + b", despues="b + a"))
        self.assertEqual(len(self.lab.preguntas), 1)
        self.mal(self.lab.usar("editar_codigo", self.lab.nuevo(), ruta="nucleo/motor.py", antes="no", despues="si"), "protegido")
        [regla] = self.lab.permisos.reglas()
        self.assertTrue(regla["hasta"])
        self.lab.permisos._reglas[0]["hasta"] = "2020-01-01T00:00:00"  # venció
        self.lab.usar("editar_codigo", self.lab.nuevo(), ruta="app.py", antes="b + a", despues="a + b")
        self.assertEqual(len(self.lab.preguntas), 2)

    def test_una_carpeta_que_no_se_mira(self):
        privada = self.d / "nucleo"
        self.lab.permisos.agregar_regla("bloqueada", None, "carpeta", str(privada), "Todo: la carpeta nucleo")
        base = f"Documentos/{self.d.name}"
        for nombre, args in (("ver_carpeta", {"carpeta": f"{base}/nucleo"}), ("leer_archivo", {"ruta": f"{base}/nucleo/datos/base.json"}),
                             ("leer_codigo", {"ruta": "nucleo/motor.py"}), ("borrar_archivos", {"archivos": [base]}),
                             ("ver_carpeta", {"carpeta": f"{base}/nucleo/datos"})):
            with self.subTest(nombre, **args):
                self.mal(self.lab.usar(nombre, self.lab.nuevo(), **args), "Una regla tuya lo bloquea")
        self.assertEqual(self.lab.preguntas, [])
        self.mal(self.lab.usar("buscar_archivos", self.lab.nuevo(), texto="motor", carpeta=base), "no hay archivos")
        self.mal(self.lab.usar("buscar_codigo", self.lab.nuevo(), texto="SECRETO"), "no aparece")
        self.bien(self.lab.usar("ver_carpeta", self.lab.nuevo(), carpeta=base))
        self.lab.permisos.quitar_regla(self.lab.permisos.reglas()[0]["id"])
        self.bien(self.lab.usar("ver_carpeta", self.lab.nuevo(), carpeta=f"{base}/nucleo"))

    def test_bloquear_gana_y_lo_delicado_no_se_relaja(self):
        p = self.lab.permisos
        p.agregar_regla("permitida", "codigo", "proyecto", str(self.p))
        p.agregar_regla("bloqueada", "codigo", "carpeta", str(self.d / "tests"))
        self.mal(self.lab.usar("editar_codigo", ruta="tests/test_app.py", antes="2, 3", despues="3, 2"), "Una regla tuya lo bloquea")
        self.bien(self.lab.usar("editar_codigo", ruta="app.py", antes="a - b", despues="a + b"))
        self.assertEqual(self.lab.preguntas, [])
        for nivel, categoria, tipo, valor in (
                ("permitida", "borrar", "carpeta", str(self.d)), ("permitida", None, "programa", "x.exe"),
                ("permitida", "instalar", "herramienta", "instalar_programa"), ("preguntar", "leer", "carpeta", str(self.d)),
                ("bloqueada", None, "carpeta", "C:\\no existe"), ("bloqueada", None, "inventado", "x"), ("bloqueada", None, "sitio", " ")):
            with self.subTest(categoria=categoria, valor=valor), self.assertRaises(ValueError):
                p.agregar_regla(nivel, categoria, tipo, valor)

    def test_quedan_guardadas_y_no_se_cuelan_por_el_archivo(self):
        self.lab.permisos.agregar_regla("bloqueada", None, "programa", "WhatsApp", "Todo: WhatsApp")
        archivo = self.lab.carpeta / "permisos.json"
        datos = json.loads(archivo.read_text("utf-8"))
        self.assertEqual(datos["reglas"][0]["valor"], "whatsapp.exe")
        trampa = {**datos["reglas"][0], "nivel": "permitida", "categoria": "borrar", "tipo": "carpeta", "valor": str(self.d), "id": 9}
        archivo.write_text(json.dumps({**datos, "reglas": [*datos["reglas"], trampa, "basura", {"nivel": "permitida"}], "borrar": "permitida"}))
        otro = Laboratorio(carpeta=self.lab.carpeta)
        self.assertEqual([r["valor"] for r in otro.permisos.reglas()], ["whatsapp.exe"])
        self.assertEqual(otro.permisos.nivel("borrar"), "preguntar")

    def test_por_sitio(self):
        self.lab.permisos.agregar_regla("bloqueada", None, "sitio", "https://www.Ejemplo.com/algo")
        self.mal(self.lab.usar("leer_pagina", url="https://foro.ejemplo.com/tema"), "Una regla tuya lo bloquea")
        self.mal(self.lab.usar("abrir_web", url="https://ejemplo.com"), "Una regla tuya lo bloquea")


if __name__ == "__main__":
    unittest.main()
