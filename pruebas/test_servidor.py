"""El servidor de punta a punta: quién puede entrar, y todo lo que la ventana le puede pedir."""

import json
import queue
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from comun import CarpetaDePrueba, Laboratorio, usa

import servidor
from api import Api
from canal import Canal
from windows import credenciales


class Servidor(unittest.TestCase):
    def setUp(self):
        self.canal, self.programa = Canal(), mock.Mock()
        self.lab = Laboratorio(respuesta=None, guion=[], canal=self.canal)
        self.s = servidor.crear(Api(self.lab, self.canal, self.programa), 0)
        threading.Thread(target=self.s.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.s.cerrar)
        self.base = f"http://127.0.0.1:{self.s.server_port}"

    def abrir(self, ruta, cuerpo=None, **cabeceras):
        pedido = urllib.request.Request(self.base + ruta, cuerpo, {k.replace("_", "-"): v for k, v in cabeceras.items()})
        return urllib.request.urlopen(pedido, timeout=10)

    def codigo(self, *args, **cabeceras):
        try:
            with self.abrir(*args, **cabeceras) as r:
                return r.status
        except urllib.error.HTTPError as e:
            e.close()
            return e.code

    def pedir(self, ruta, **datos):
        with self.abrir("/" + ruta, json.dumps(datos).encode(), X_Orion=self.s.llave) as r:
            return json.load(r)

    def falla(self, ruta, **datos):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.pedir(ruta, **datos)
        with e.exception:
            return e.exception.code, json.load(e.exception)["error"]

    def eventos(self, desde=0):
        """Se queda escuchando, como hace la ventana."""
        fila = queue.Queue()

        def leer():
            try:
                with self.abrir("/eventos", json.dumps({"desde": desde}).encode(), X_Orion=self.s.llave) as r:
                    for linea in r:
                        fila.put(json.loads(linea))
            except OSError:
                pass
        threading.Thread(target=leer, daemon=True).start()

        def hasta(tipo, espera=10):
            vistos, limite = [], time.monotonic() + espera
            while time.monotonic() < limite:
                try:
                    vistos.append(fila.get(timeout=0.5))
                except queue.Empty:
                    continue
                if vistos[-1]["tipo"] == tipo:
                    return vistos
            raise AssertionError(f"no llegó «{tipo}»: {vistos}")
        return hasta

    def tarea(self, hasta):
        """Cómo terminó lo que se hizo aparte. Primero avisa que empezó."""
        self.assertEqual(hasta("tarea")[-1]["estado"], "en curso")
        while (e := hasta("tarea")[-1])["estado"] == "en curso":
            pass
        return e

    def test_muchos_a_la_vez(self):
        """La ventana pide todos sus archivos de golpe, y ORION puede estar ocupado arrancando: ninguno se rechaza."""
        s = servidor.crear(Api(self.lab, self.canal, self.programa), 0)  # todavía no atiende a nadie
        self.addCleanup(s.server_close)
        for _ in range(60):
            self.enterContext(socket.create_connection(("127.0.0.1", s.server_port), 3))

    # ---------- Quién puede entrar ----------

    def test_puertas(self):
        llave = self.s.llave
        self.assertEqual(self.codigo(f"/?llave={llave}"), 200)
        self.assertEqual((self.codigo("/estilo.css"), self.codigo("/paneles/ajustes.js")), (200, 200))
        for ruta in ("/", "/?llave=x", "/?llave="):
            self.assertEqual(self.codigo(ruta), 403, ruta)
        for ruta in ("/../config.json", "/config.json", "/%2e%2e/api.py", "/ventana/index.html", "/..\\api.py", "/paneles/../../api.py", "/paneles/", "/paneles"):
            self.assertEqual(self.codigo(ruta), 404, ruta)
        self.assertEqual(self.codigo(f"/?llave={llave}", Host="malo.com"), 403)
        self.assertEqual(self.codigo("/estado", b"{}"), 403)
        self.assertEqual(self.codigo("/estado", b"{}", X_Orion="x"), 403)
        self.assertEqual(self.codigo("/estado", b"{}", X_Orion=llave, Origin="https://malo.com"), 403)
        self.assertEqual(self.codigo("/estado", b"{}", X_Orion=llave, Host=f"malo.com:{self.s.server_port}"), 403)
        self.assertEqual(self.codigo("/estado", b"{}", X_Orion=llave, Origin=self.base), 200)
        with self.abrir(f"/?llave={llave}") as r:
            self.assertIn("script-src 'self'", r.headers["Content-Security-Policy"])
            self.assertEqual(r.headers["Referrer-Policy"], "no-referrer")

    def test_pedidos_mal_hechos(self):
        self.assertEqual(self.falla("no_existe"), (400, "ese pedido no existe"))
        self.assertEqual(self.falla("atender", nombre="x", datos={})[0], 400)
        self.assertEqual(self.falla("cancelar", otra=1)[0], 400)
        self.assertEqual(self.falla("pedir", texto=" ")[0], 400)
        self.assertEqual(self.codigo("/estado", b"{no", X_Orion=self.s.llave), 400)
        self.assertEqual(self.codigo("/estado", b"[]", X_Orion=self.s.llave), 400)
        with self.assertRaises((urllib.error.URLError, ConnectionError)):
            self.abrir("/estado", b"x" * 300_000, X_Orion=self.s.llave)
        with mock.patch.object(self.lab.registro, "lista", side_effect=RuntimeError("roto")), self.assertLogs(level="ERROR"):
            self.assertEqual(self.falla("registro"), (500, "Tuve un problema: roto"))

    # ---------- Laboratorio y evolución ----------

    def test_laboratorio(self):
        for nombre, valor in {"instalados": {"qwen3.5:9b": 6_600_000_000, "qwen3.5:2b": 2_700_000_000}, "versiones": {}, "soltar": None}.items():
            self.enterContext(mock.patch.object(self.lab.motores.local, nombre, return_value=valor))
        hay = self.pedir("laboratorio")
        self.assertGreater(len(hay["pruebas"]), 100)
        self.assertEqual({p["categoria"] for p in hay["pruebas"]} - set(hay["categorias"]), set())
        self.assertEqual((hay["en_marcha"], hay["duracion"]), (None, None))
        self.assertIn({"clave": "pensar", "nombre": "Pensar antes de contestar", "actual": self.lab.ajustes["pensar"], "valores": ["nunca", "auto", "siempre"]}, hay["opciones"])
        for pedido, motivo in (({"cambios": {"segundo_plano": True}}, "no se puede probar"), ({"cambios": {"pensar": "a veces"}}, ""), ({"tipo": "otra"}, "no existe"),
                               ({"vueltas": 50}, "demasiadas"), ({"vueltas": "2"}, "demasiadas"), ({"tipo": "elegida"}, "ninguna prueba"),
                               ({"cambios": {"modelos.principal": "no-esta:1b"}}, "no está descargado")):
            codigo, dicho = self.falla("evaluacion_empezar", **pedido)
            self.assertEqual((codigo, motivo in dicho), (400, True), dicho)
        otro = next(v for v in ("auto", "siempre") if v != self.lab.ajustes["pensar"])
        id, antes = self.pedir("evaluacion_empezar", tipo="elegida", casos=["si_o_no"], cambios={"pensar": otro})["id"], self.lab.ajustes["pensar"]
        self.assertEqual(self.pedir("laboratorio")["en_marcha"]["total"], 1)
        self.assertIn("ya hay una", self.falla("evaluacion_empezar")[1])
        self.assertIn("detenla", self.falla("evaluacion_borrar", id=id)[1])
        self.assertIn("terminado de probar", self.falla("evaluacion_aplicar", id=id)[1])
        self.pedir("evaluacion_parar")
        una = self.pedir("evaluacion", id=id)
        self.assertEqual((una["estado"], una["motivo"], una["contra"]), ("cortada", "la detuviste", id - 1))
        self.assertIsNone(self.pedir("laboratorio")["en_marcha"])
        self.lab.memoria.ejecutar("UPDATE evaluaciones SET estado = 'lista'")
        self.assertEqual(self.pedir("evaluaciones_comparar", antes=id - 1, despues=id)["veredicto"], "sin pruebas en común")
        actual = lambda r: r["ajustes"]["pensar"]
        self.assertEqual(actual(self.pedir("evaluacion_aplicar", id=id)), otro)
        self.assertEqual(actual(self.pedir("evaluacion_volver", id=id)), antes)
        self.assertIn("no se está usando", self.falla("evaluacion_volver", id=id)[1])
        self.pedir("evaluacion_borrar", id=id)
        self.assertIn("no existe", self.falla("evaluacion", id=id)[1])

    def test_evolucion(self):
        self.lab.modelo.quedan += [usa("agregar_tarea", texto="Regar"), "Anotado."]
        self.lab.decir("anotá que tengo que regar")
        todo = self.pedir("evolucion")
        self.assertEqual((todo["dias"], todo["uso"]["total"]), (30, 1))
        for dias in (0, 5000, "mucho"):
            self.assertEqual(self.falla("evolucion", dias=dias)[0], 400, dias)
        with CarpetaDePrueba() as c, mock.patch("api.dialogos.elegir_archivo", side_effect=[str(c / "informe.md"), None]):
            self.assertEqual(self.pedir("evolucion_exportar")["archivo"], str(c / "informe.md"))
            self.assertIn("# ", (c / "informe.md").read_text("utf-8"))
            self.assertIsNone(self.pedir("evolucion_exportar")["archivo"])

    # ---------- Un pedido completo ----------

    def test_pedir_y_escuchar(self):
        n = self.pedir("estado")["n"]
        hasta = self.eventos(n)
        self.lab.modelo.quedan += ["Hola, acá estoy."]
        id = self.pedir("pedir", texto="contame algo", voz=True)["trabajo"]
        vistos = hasta("fin")
        self.assertEqual("".join(e["texto"] for e in vistos if e["tipo"] == "texto"), "Hola, acá estoy.")
        self.assertEqual({e["trabajo"] for e in vistos if "trabajo" in e}, {id})
        self.assertTrue(next(e for e in vistos if e["tipo"] == "trabajo")["voz"])
        self.assertEqual((vistos[-1]["pedido"], vistos[-1]["solo"]), ("contame algo", False))
        self.assertEqual([m["texto"] for m in self.pedir("estado")["charla"]], ["contame algo", "Hola, acá estoy."])
        self.assertEqual(self.eventos(n + 5000)("recargar", 3)[-1]["tipo"], "recargar")

    def test_permiso_con_clic(self):
        with CarpetaDePrueba() as c:
            viejo = c / "viejo.txt"
            viejo.write_text("x", encoding="utf-8")
            hasta = self.eventos()
            self.lab.modelo.quedan += [usa("borrar_archivos", archivos=[str(viejo)]), "Quedó en la Papelera."]
            self.pedir("pedir", texto=f"borrá viejo.txt de {c.name}")
            pregunta = hasta("permiso")[-1]
            self.assertIn("viejo.txt", " ".join(pregunta["vista"]))
            self.assertEqual([(p["id"], p["espera"]) for p in self.pedir("estado")["permisos"]], [(pregunta["id"], pregunta["espera"])])
            self.assertEqual(pregunta["espera"], 180)
            # Decir «sí» en voz alta no alcanza para algo delicado.
            self.assertIn("clic", self.pedir("pedir", texto="sí", voz=True)["respuesta"])
            self.assertTrue(viejo.exists())
            self.pedir("confirmar", id=pregunta["id"], respuesta="si")
            hasta("fin")
            self.assertFalse(viejo.exists())
            accion = self.pedir("registro")["acciones"][0]
            self.assertEqual((accion["permiso"], accion["se_puede_deshacer"]), ("lo permitiste", True))
            self.pedir("deshacer", id=accion["id"])
            self.assertTrue(viejo.exists())

    def test_emergencia(self):
        self.lab.modelo.quedan += [lambda p: p.trabajo.dormir(30)]
        id = self.pedir("pedir", texto="contame un cuento larguísimo")["trabajo"]
        hasta, t0 = self.eventos(), time.monotonic()
        self.pedir("detener")
        fin = hasta("fin")[-1]
        self.assertEqual((fin["trabajo"], fin["estado"]), (id, "cancelado"))
        self.assertLess(time.monotonic() - t0, 2)
        self.assertIn("detenido", self.falla("pedir", texto="hola")[1])
        self.assertTrue(self.pedir("estado")["parada"])
        self.pedir("reanudar")
        self.assertFalse(self.pedir("estado")["parada"])

    # ---------- Lo que va por su cuenta ----------

    def terminado(self, id):
        return self.lab.termino(id)

    def test_rutinas(self):
        todo = self.pedir("rutinas")
        self.assertEqual((todo["rutinas"], {"acciones", "eventos", "condiciones", "permisos", "plantillas"} - todo.keys()), ([], set()))
        datos = {"nombre": "Noche", "frases": ["me voy a dormir"], "pasos": [{"tipo": "decir", "que": "Que descanses."}],
                 "cuando": {"hora": "23:30"}, "permisos": []}
        fila = self.terminado(self.pedir("rutina_probar", datos=datos)["trabajo"])
        self.assertEqual((fila["simulado"], self.pedir("rutinas")["rutinas"]), (1, []))
        id = self.pedir("rutina_guardar", datos=datos)["id"]
        [r] = self.pedir("rutinas")["rutinas"]
        self.assertEqual((r["id"], r["por_que"], r["activa"]), (id, "todos los días a las 23:30", 1))
        self.assertEqual(self.terminado(self.pedir("pedir", texto="Me voy a dormir")["trabajo"])["respuesta"], "Que descanses.")
        self.assertEqual(self.terminado(self.pedir("rutina_lanzar", id=id)["trabajo"])["estado"], "hecho")
        self.pedir("rutina_activar", id=id, activa=False)
        self.pedir("rutina_guardar", id=id, datos={**datos, "nombre": "De noche"})
        [r] = self.pedir("rutinas")["rutinas"]
        self.assertEqual((r["nombre"], r["activa"], r["veces"]), ("De noche", 0, 2))
        self.assertIn("falta el nombre", self.falla("rutina_guardar", datos={})[1])
        self.pedir("rutina_borrar", id=id)
        self.assertIn("no existe", self.falla("rutina_lanzar", id=id)[1])

    def test_misiones(self):
        self.lab.modelo.quedan += [{"pasos": ["Contar hasta tres"]}, "Uno, dos, tres.", "Uno, dos, tres.", {"cumplido": True, "motivo": "contó"}, {"pasos": []}, "Listo: conté hasta tres."]
        id = self.pedir("mision_crear", objetivo="Contar hasta tres", minutos=5, prioridad="alta")["id"]
        fila = self.terminado(id)
        self.assertEqual(fila["estado"], "hecho", (fila["motivo"], fila["respuesta"]))
        self.assertEqual([m["id"] for m in self.pedir("misiones")["misiones"]], [id])
        self.assertEqual([m["id"] for m in self.pedir("estado")["sin_ver"]], [id])
        self.pedir("vistos")
        self.assertEqual(self.pedir("estado")["sin_ver"], [])
        self.assertIn("ya no se puede", self.falla("mision", id=id, accion="pausar")[1])
        for mal in ({"objetivo": " "}, {"objetivo": "x", "minutos": 99999}, {"objetivo": "x", "prioridad": "urgentísima"}):
            self.assertEqual(self.falla("mision_crear", **mal)[0], 400, mal)

    def test_ensenanza(self):
        self.assertTrue(self.pedir("ensenanza", activa=True, nombre="ordenar mis ventanas")["activo"])
        self.assertEqual(self.pedir("estado")["ensenanza"]["nombre"], "ordenar mis ventanas")
        self.assertIn("ya te estoy mirando", self.falla("ensenanza", activa=True)[1])
        self.assertFalse(self.pedir("ensenanza", activa=False)["activo"])

    def test_habilidades(self):
        paso = {"tipo": "accion", "herramienta": "poner_volumen", "argumentos": {"porcentaje": 30}}
        datos = {"nombre": "Volumen de noche", "cuando": "bajá todo para la noche", "categoria": "multimedia", "pasos": [paso],
                 "requisitos": [r"Tener C:\\Users\\Pepe\\cosas a mano"]}
        id = self.pedir("habilidad_guardar", datos=datos)["id"]
        self.pedir("habilidad_guardar", id=id, datos={"nombre": "Volumen nocturno"})
        self.assertEqual([v["datos"]["nombre"] for v in self.pedir("habilidad_versiones", id=id)["versiones"]], ["Volumen de noche"])
        self.pedir("habilidad_restaurar", id=id, version=1)
        [h] = self.pedir("habilidades", texto="volumen")["habilidades"]
        self.assertEqual((h["nombre"], h["estado"], h["permisos"], h["version"]), ("Volumen de noche", "hipótesis", ["sonido"], 3))
        fila = self.terminado(self.pedir("habilidad_usar", id=id, simulado=True)["trabajo"])
        self.assertIn("Haría esto", fila["respuesta"])
        with CarpetaDePrueba() as c, mock.patch("windows.dialogos.elegir_archivo", return_value=str(c / "h.json")) as cuadro:
            self.assertEqual(self.pedir("habilidades_exportar")["cuantas"], 1)
            texto = (c / "h.json").read_text("utf-8")
            self.assertNotIn("Pepe", texto)
            self.assertEqual(self.pedir("habilidades_importar"), {"nuevas": 0, "descartadas": 0})  # ya la tiene
            self.pedir("habilidad_borrar", id=id)
            self.assertEqual(self.pedir("habilidades_importar"), {"nuevas": 1, "descartadas": 0})
            [h] = self.pedir("habilidades")["habilidades"]
            self.assertEqual((h["estado"], h["origen"]), ("desactivada", "importada"))
            self.pedir("habilidad_activar", id=h["id"], activa=True)
            self.pedir("habilidad_autorizar", id=h["id"], si=True)
            (c / "h.json").write_text("{no", "utf-8")
            self.assertIn("no es de habilidades", self.falla("habilidades_importar")[1])
            cuadro.return_value = ""  # cerró el cuadro sin elegir
            self.assertEqual(self.pedir("habilidades_importar")["nuevas"], 0)
        self.assertEqual(self.pedir("habilidades")["habilidades"][0]["autorizada"], 1)

    def test_investigaciones(self):
        self.lab.memoria.ejecutar("INSERT INTO investigaciones(tema, tipo, momento, estado, informe, texto) VALUES (?, ?, ?, ?, ?, ?)", "Cómo volar",
                                  "pregunta", "2026-12-20T10:00:00", "terminada",
                                  json.dumps({"resumen": "Con alas.", "respaldo": "alto", "fuentes": [{"titulo": "Aves"}], "partes": []}), "Cómo volar")
        [i] = self.pedir("investigaciones", texto="volar")["investigaciones"]
        self.assertEqual((i["tema"], i["resumen"]), ("Cómo volar", "Con alas."))
        self.assertEqual(self.pedir("investigacion", id=i["id"])["informe"]["fuentes"], [{"titulo": "Aves"}])
        self.pedir("investigacion_borrar", id=i["id"])
        self.assertEqual(self.falla("investigacion", id=i["id"])[0], 400)
        with mock.patch("windows.abrir.pagina") as pagina:
            self.pedir("enlace", url="https://es.wikipedia.org/wiki/Ñandú")
            pagina.assert_called_once_with("https://es.wikipedia.org/wiki/%C3%91and%C3%BA")
            for mal in ("file:///C:/Windows/notepad.exe", "javascript:alert(1)", "https://yo:clave@sitio.com", "C:\\Windows\\notepad.exe"):
                self.assertEqual(self.falla("enlace", url=mal)[0], 400, mal)
            pagina.assert_called_once()

    def test_proyectos(self):
        with CarpetaDePrueba() as c, mock.patch("windows.dialogos.elegir_carpeta", return_value=str(c)) as cuadro:
            (c / "nucleo").mkdir()
            (c / "main.py").write_text("print('hola')", "utf-8")
            id = self.pedir("proyecto_crear", nombre="Farolito", descripcion="De prueba")["id"]
            todo = self.pedir("proyectos")
            self.assertEqual((todo["activo"], [(p["nombre"], p["existe"]) for p in todo["proyectos"]]), (id, [("Farolito", True)]))
            cuadro.return_value = str(c / "nucleo")
            self.assertEqual(self.pedir("proyecto_proteger", id=id)["protegidos"], ["nucleo"])
            cuadro.return_value = "C:\\Windows"
            self.assertIn("no está dentro", self.falla("proyecto_proteger", id=id)[1])
            with mock.patch("windows.dialogos.elegir_archivo", return_value=str(c / "main.py")):
                self.assertEqual(self.pedir("proyecto_proteger", id=id, carpeta=False)["protegidos"], ["nucleo", "main.py"])
            self.pedir("proyecto_guardar", id=id, datos={"estado": "Falta la portada", "protegidos": ["nucleo"]})
            self.pedir("memoria_guardar", texto="Usa el puerto 8080", tipo="proyecto", proyecto=id)
            p = self.pedir("proyecto", id=id)
            self.assertEqual((p["estado"], p["tecnologias"], p["protegidos"], [r["texto"] for r in p["recuerdos"]]),
                             ("Falta la portada", ["Python"], ["nucleo"], ["Usa el puerto 8080"]))
            self.assertEqual(self.pedir("memoria_buscar", texto="puerto", proyecto=0)["recuerdos"], [])
            hasta = self.eventos(self.pedir("estado")["n"])
            self.pedir("proyecto_respaldar", id=id)
            fin = self.tarea(hasta)
            self.assertEqual(fin["estado"], "listo", fin)
            (c / "main.py").write_text("roto", "utf-8")
            [copia] = self.pedir("proyecto", id=id)["respaldos"]
            self.pedir("proyecto_restaurar", id=id, archivo=copia["archivo"])
            fin = self.tarea(hasta)
            self.assertEqual(fin["estado"], "listo", fin)
            self.assertEqual((c / "main.py").read_text("utf-8"), "print('hola')")
            cuadro.return_value = ""  # cerró el cuadro sin elegir
            self.assertIsNone(self.pedir("proyecto_crear")["id"])
            self.pedir("proyecto_activar", id=None)
            self.assertIsNone(self.pedir("proyectos")["activo"])
            self.pedir("proyecto_borrar", id=id)
            self.assertEqual((self.pedir("proyectos")["proyectos"], self.pedir("memoria_buscar")["recuerdos"]), ([], []))
            self.assertTrue((c / "main.py").exists())
            self.assertEqual(self.falla("proyecto", id=id)[0], 400)

    def test_borrar_charlas_respeta_lo_que_sigue(self):
        self.lab.gaming.activo = True  # con el juego abierto, las misiones esperan en la cola
        self.lab.trabajos.hay_que_esperar = lambda: True
        id = self.pedir("mision_crear", objetivo="Algo para después")["id"]
        self.lab.modelo.quedan += ["Hola."]
        charla = self.pedir("pedir", texto="hola secreto")["trabajo"]
        self.terminado(charla)
        self.pedir("charlas_borrar")
        self.assertEqual((self.lab.trabajos.uno(id)["pedido"], self.lab.trabajos.uno(charla)["pedido"]), ("Algo para después", "[borrado]"))
        self.assertEqual(self.pedir("estado")["charla"], [])

    # ---------- Paneles ----------

    def test_agenda(self):
        self.pedir("agenda_agregar", tipo="tarea", texto="Regar")
        self.pedir("agenda_agregar", tipo="recordatorio", texto="Pagar la luz", cuando="mañana a las 9", repetir="mensual")
        self.assertIn("falta cuándo", self.falla("agenda_agregar", tipo="recordatorio", texto="x")[1])
        self.assertIn("no entendí", self.falla("agenda_agregar", tipo="recordatorio", texto="x", cuando="algún día")[1])
        a = self.pedir("agenda")
        self.assertEqual(([x["texto"] for x in a["tareas"]], a["proximos"][0]["repetir"]), (["Regar"], "mensual"))
        self.pedir("agenda_estado", id=a["tareas"][0]["id"], estado="hecha")
        self.assertEqual([x["texto"] for x in self.pedir("historial")["agenda"]], ["Regar"])

    def test_memoria(self):
        self.pedir("memoria_guardar", texto="Mi perro se llama Tango", tipo="persona")
        [r] = self.pedir("memoria_buscar", texto="perro")["recuerdos"]
        self.pedir("memoria_guardar", id=r["id"], texto="Mi perra se llama Milonga", tipo="persona")
        self.assertEqual([x["texto"] for x in self.pedir("memoria_buscar")["recuerdos"]], ["Mi perra se llama Milonga"])
        self.assertIn("contraseña", self.falla("memoria_guardar", texto="mi contraseña es tango1234")[1])
        self.pedir("memoria_borrar", id=r["id"])
        self.assertEqual(self.pedir("memoria_buscar")["recuerdos"], [])

    def test_permisos_y_ajustes(self):
        self.pedir("permiso_cambiar", categoria="sonido", nivel="bloqueada")
        self.assertIn("bloqueada", [c["nivel"] for c in self.pedir("permisos")["categorias"] if c["categoria"] == "sonido"])
        self.assertEqual(self.falla("permiso_cambiar", categoria="borrar", nivel="permitida")[0], 400)
        self.assertEqual(self.pedir("ajuste", clave="limites.hilos", valor=6)["ajustes"]["limites.hilos"], 6)
        for clave, valor in (("limites.hilos", 900), ("ollama_url", "http://malo.com"), ("carpetas", ["C:\\"]), ("puerto", 1)):
            self.assertEqual(self.falla("ajuste", clave=clave, valor=valor)[0], 400, clave)
        self.programa.poner_atajo.side_effect = ValueError("otro programa ya usa ctrl+alt+k")
        self.assertIn("ya usa", self.falla("ajuste", clave="atajo_hablar", valor="ctrl+alt+k")[1])
        self.assertEqual(self.pedir("estado")["ajustes"]["atajo_hablar"], "ctrl+alt+j")
        self.pedir("ajuste", clave="limites.hilos", valor=8)

    def test_salud_y_mediciones(self):
        from windows import medicion, salud
        with mock.patch.object(salud, "revisar", lambda: {"discos": [salud.Hallazgo("grave", "Un disco falla", "Copia todo", "x")]}):
            self.assertEqual(self.pedir("salud")["areas"]["discos"][0]["consejo"], "Copia todo")
        hasta, valores = self.eventos(), iter([100, 200])

        def carga(*_):
            v = next(valores)
            return {"disco": [v, v + 1, v - 1]}
        with mock.patch.object(medicion, "carga", carga), mock.patch.object(salud, "configuracion", lambda: {"RAM": "3200 MHz"}):
            for nombre in ("antes", "después"):
                self.pedir("medir", nombre=nombre, tipo="carga")
                fin = self.tarea(hasta)
                self.assertEqual(fin["estado"], "listo", fin)
        hechas = self.pedir("mediciones")["mediciones"]
        self.assertEqual([m["nombre"] for m in hechas], ["después", "antes"])
        f = self.pedir("mediciones_comparar", antes=hechas[1]["id"], despues=hechas[0]["id"])
        self.assertEqual((f["filas"][0]["mejor"], f["filas"][0]["cambio"], f["cambios"]), (True, 100, []))
        self.pedir("medicion_borrar", id=hechas[0]["id"])
        self.assertEqual(len(self.pedir("mediciones")["mediciones"]), 1)
        self.pedir("medir", nombre="larga", tipo="uso", segundos=600)
        self.pedir("cancelar_tarea")
        self.assertEqual(self.tarea(hasta)["estado"], "cancelado")
        self.assertEqual(self.falla("medir", nombre="x", tipo="uso", segundos="60")[0], 400)

    def test_claves(self):
        """Se guardan y se listan; el valor entra una vez y no vuelve a salir por ningún lado."""
        guardadas = {}
        with mock.patch.multiple(credenciales, guardar=lambda n, v, u, d, c: guardadas.update({n: (v, u, d, c)}), borrar=guardadas.pop,
                                 lista=lambda: [{"nombre": n, "usuario": u, "donde": d, "clase": c} for n, (_, u, d, c) in guardadas.items()]):
            self.pedir("clave_guardar", nombre="correo", valor="Perro#1234", usuario="ana", donde="mail.ejemplo.com")
            self.assertEqual(guardadas, {"correo": ("Perro#1234", "ana", "mail.ejemplo.com", "contraseña")})
            r = self.pedir("claves")
            self.assertEqual(r["claves"], [{"nombre": "correo", "usuario": "ana", "donde": "mail.ejemplo.com", "clase": "contraseña"}])
            self.assertNotIn("Perro#1234", json.dumps([r, self.pedir("estado"), self.pedir("registro"), self.lab.eventos]))
            self.pedir("clave_borrar", nombre="correo")
            self.assertEqual(guardadas, {})
        self.assertEqual(self.lab.guardado("perro#1234"), [])

    def test_reglas(self):
        with CarpetaDePrueba() as c, mock.patch("windows.dialogos.elegir_carpeta", return_value=str(c)):
            self.pedir("regla_agregar", nivel="bloqueada", tipo="programa", valor="WhatsApp")
            self.pedir("regla_agregar", nivel="bloqueada", tipo="carpeta", categoria="borrar")
            self.pedir("regla_agregar", nivel="permitida", tipo="sitio", valor="https://www.youtube.com/", categoria="abrir", duracion="hoy")
            todo = self.pedir("permisos")
            self.assertEqual([(r["texto"], bool(r["hasta"])) for r in todo["reglas"]], [
                ("Abrir: https://www.youtube.com/", True), (f"Borrar: la carpeta {c.name}", False), ("Todo: WhatsApp", False)])
            self.assertEqual(todo["reglas"][0]["valor"], "youtube.com")
            self.assertEqual({"tipos", "duraciones", "programas", "proyectos"} - todo.keys(), set())
            for mal in ({"nivel": "permitida", "tipo": "carpeta", "categoria": "borrar"}, {"nivel": "permitida", "tipo": "programa", "valor": "x"},
                        {"nivel": "permitida", "tipo": "comando", "valor": "x", "categoria": "comandos"},
                        {"nivel": "bloqueada", "tipo": "programa", "valor": " "}, {"nivel": "bloqueada", "tipo": "sitio", "valor": "x", "duracion": "?"}):
                self.assertEqual(self.falla("regla_agregar", **mal)[0], 400, mal)
            self.pedir("regla_borrar", id=todo["reglas"][0]["id"])
            self.assertEqual(len(self.pedir("permisos")["reglas"]), 2)

    def test_equipo_y_diagnostico(self):
        self.assertIn("uso", self.pedir("equipo")["cpu"])
        self.assertTrue(self.pedir("procesos")["por_memoria"])
        filas = {f["titulo"]: f["bien"] for f in self.pedir("diagnostico")["filas"]}
        self.assertTrue(filas["Permisos de Windows"])
        self.pedir("gaming", activo=True)
        self.assertTrue(self.pedir("estado")["gaming"]["activo"])
        self.pedir("gaming", activo=None)
        self.pedir("mostrar")
        self.programa.mostrar.assert_called_once()

    def test_oido(self):
        with mock.patch.object(self.lab.oido, "oir", return_value={"texto": "hola"}) as oir:
            datos = json.dumps({"llamar": True, "diciendo": "ñandú"}).encode()
            cuerpo = len(datos).to_bytes(4, "little") + datos + b"\x01\x02" * 100
            with self.abrir("/oir", cuerpo, X_Orion=self.s.llave) as r:
                self.assertEqual(json.load(r), {"texto": "hola"})
        oir.assert_called_once_with(b"\x01\x02" * 100, True, "ñandú", False)

    def test_voz(self):
        with mock.patch.object(self.lab.boca, "decir", return_value=(b"\x01\x02" * 50, 44100)) as decir:
            with self.abrir("/decir", json.dumps({"texto": "Hola", "velocidad": 1.2}).encode(), X_Orion=self.s.llave) as r:
                self.assertEqual((r.headers["Content-Type"], r.read()), ("application/octet-stream", (44100).to_bytes(4, "little") + b"\x01\x02" * 50))
        decir.assert_called_once_with("Hola", 1.2, tono=0)
        self.assertEqual(self.codigo("/decir", b'{"texto": "Hola"}'), 403)
        self.assertEqual(self.falla("decir", texto=" ")[0], 400)
        self.assertIn("boca", self.pedir("estado"))


class Hablarle(unittest.TestCase):
    """El atajo para hablar: un toque escucha una frase; mantenido, escucha hasta que se suelta."""

    def programa(self, privado=False):
        import principal
        p, self.avisos = object.__new__(principal.Programa), []
        p.canal, p.ventana, p.servidor, p.orion = mock.Mock(avisar=self.avisos.append), mock.Mock(id=7), mock.Mock(escuchando=1), mock.Mock()
        p.orion.privacidad.sin_microfono, p.orion.ajustes, p.orion.gaming.activo = privado, {"bolita.cuando": "hablar"}, False
        return p

    def tipos(self):
        return [a["tipo"] for a in self.avisos]

    def test_un_toque(self):
        self.programa().hablar(lambda: False)
        self.assertEqual(self.tipos(), ["hablar"])

    def test_mantenido(self):
        suelta = time.monotonic() + 0.8
        self.programa().hablar(lambda: time.monotonic() < suelta)
        self.assertEqual(self.tipos(), ["hablar", "hablar_sostenido", "hablar_fin"])
        self.assertAlmostEqual(time.monotonic(), suelta, delta=0.2)

    def test_en_modo_privado_no_abre_el_microfono(self):
        p = self.programa(privado=True)
        p.hablar(lambda: True)
        self.assertEqual(self.tipos(), ["aviso"])
        p.ventana.mostrar.assert_not_called()


class Globos(unittest.TestCase):
    """Lo que avisa el ícono junto al reloj, cuando la ventana no está a la vista."""

    def globos(self, a_la_vista=False, **evento):
        import principal
        p = object.__new__(principal.Programa)
        p.bandeja, p.ventana, p.orion = mock.Mock(), mock.Mock(a_la_vista=a_la_vista, sigue=True), mock.MagicMock()
        p._al_pasar_algo(evento)
        return [c.args for c in p.bandeja.globo.call_args_list]

    def test_lo_que_termino_por_su_cuenta(self):
        fin = {"tipo": "fin", "solo": True, "estado": "hecho", "pedido": "Contar los archivos", "respuesta": "Son 12.", "motivo": ""}
        self.assertEqual(self.globos(**fin), [("Terminé: Contar los archivos", "Son 12.")])
        self.assertEqual(self.globos(**{**fin, "estado": "falló", "respuesta": "", "motivo": "no había lugar"}),
                         [("No salió del todo: Contar los archivos", "no había lugar")])
        for cambio in ({"solo": False}, {"estado": "cancelado"}, {"estado": "en pausa"}, {"a_la_vista": True}):
            self.assertEqual(self.globos(**{**fin, **cambio}), [], cambio)

    def test_lo_que_espera_una_respuesta(self):
        for categoria, titulo in (("pregunta", "Necesito que me contestes"), ("borrar", "Necesito tu permiso")):
            self.assertEqual(self.globos(tipo="permiso", categoria=categoria, accion="Borrar viejo.txt"), [(titulo, "Borrar viejo.txt")])

    def test_cuando_mira_lo_dice_una_vez(self):
        self.assertEqual([len(self.globos(tipo="ensenanza", activo=True, segundos=s)) for s in (0, 5)], [1, 0])


if __name__ == "__main__":
    unittest.main()
