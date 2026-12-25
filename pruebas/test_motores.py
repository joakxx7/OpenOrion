"""Claude y Ollama de mentira: se prueba lo que ORION les manda y cómo entiende lo que contestan, sin gastar."""

import contextlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from comun import CASA, Laboratorio
from sitio import Sitio, en_json, en_lineas

from api import Api
from cerebro import motores, nubes, servidor_modelo
from cerebro.motores import ErrorMotor, Llamada, Mensaje, Pedido, _parametros
from cerebro.trabajos import Cancelado, Trabajo
from herramientas import base
from windows import equipo


def de_claude(razon, *bloques):
    """Una respuesta de Claude, en el formato en que llega de a poco."""
    eventos = [{"type": "message_start", "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "x", "content": [], "stop_reason": None,
        "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}}]
    for i, b in enumerate(bloques):
        if b["type"] == "text":
            vacio, delta = {**b, "text": ""}, {"type": "text_delta", "text": b["text"]}
        else:
            vacio, delta = {**b, "input": {}}, {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}
        eventos += [{"type": "content_block_start", "index": i, "content_block": vacio},
                    {"type": "content_block_delta", "index": i, "delta": delta}, {"type": "content_block_stop", "index": i}]
    eventos += [{"type": "message_delta", "usage": {"output_tokens": 1}, "delta": {"stop_reason": razon, "stop_sequence": None}},
                {"type": "message_stop"}]
    return 200, {"Content-Type": "text/event-stream"}, "".join(
        f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in eventos).encode()


def de_openai(texto_final="", llamadas=(), razon="stop", trozos_texto=2):
    """Una respuesta estilo OpenAI, de a pedazos como llega de verdad."""
    eventos = []
    corte = max(1, len(texto_final) // trozos_texto) if texto_final else 0
    for i in range(0, len(texto_final), corte or 1):
        eventos.append({"choices": [{"delta": {"content": texto_final[i:i + corte]}}]})
    for i, (nombre, args) in enumerate(llamadas):
        eventos.append({"choices": [{"delta": {"tool_calls": [
            {"index": i, "id": f"call_{nombre}", "function": {"name": nombre, "arguments": json.dumps(args)}}]}}]})
    eventos.append({"choices": [{"delta": {}, "finish_reason": razon}], "usage": {"prompt_tokens": 5, "completion_tokens": 3}})
    cuerpo = "".join(f"data: {json.dumps(e)}\n\n" for e in eventos) + "data: [DONE]\n\n"
    return 200, {"Content-Type": "text/event-stream"}, cuerpo.encode()


def en_lineas_sse(*eventos):
    return 200, {"Content-Type": "text/event-stream"}, "".join(f"data: {json.dumps(e)}\n\n" for e in (*eventos, {"choices": []})).encode()


def texto(t):
    return {"type": "text", "text": t}


def usa(nombre, **args):
    return {"type": "tool_use", "id": f"toolu_{nombre}", "name": nombre, "input": args}


class ConSitio(unittest.TestCase):
    """El laboratorio completo, hablando con un sitio que contesta lo que dice self.respuestas."""

    def setUp(self):
        self.respuestas, self.muda, self.sigue = [], "", threading.Event()
        self.addCleanup(self.sigue.set)
        self.sitio = Sitio(self.atender)
        self.sitio.__enter__()
        self.addCleanup(self.sitio.__exit__)
        propio = CASA / "config.json"
        # Sin aprender de fondo: si la PC anda lenta, ese pedido se cuela y se lleva una de las respuestas.
        propio.write_text(json.dumps({"ollama_url": self.sitio.url, "segundo_plano": False}), encoding="utf-8")
        self.addCleanup(propio.unlink)
        self.lab = Laboratorio()

    def atender(self, ruta, cuerpo, cabeceras):
        if self.muda and ruta.startswith(self.muda):  # recibe el pedido y no contesta nunca
            self.sigue.wait(20)
            return en_json({})
        if ruta == "/api/tags":
            return en_json({"models": [{"name": m, "size": 1} for m in ("qwen3.5:9b", "qwen3.5:2b")]})
        if ruta == "/api/show":
            return en_json({"capabilities": ["tools", "vision", "thinking"]})
        if ruta == "/api/ps":
            return en_json({"models": []})
        return self.respuestas.pop(0)

    def una_nube(self, **extra):
        """Deja puesta una nube de prueba que apunta al sitio, y elige como clave una variable de entorno."""
        os.environ["NUBE_DE_PRUEBA"] = "clave-secreta"
        self.addCleanup(os.environ.pop, "NUBE_DE_PRUEBA", None)
        self.lab.ajustes.cambiar("nubes", [{"id": "prueba", "nombre": "Prueba", "url": self.sitio.url,
                                            "clave": "NUBE_DE_PRUEBA", "modelo": "modelito", **extra}])
        self.lab.motores.recargar()

    def pedidos(self, ruta):
        return [c for r, c, _ in self.sitio.pedidos if r.startswith(ruta)]

    def cancelar_si_no_contesta(self, motor, ruta):
        """Cuántos segundos tarda en soltar un pedido que quedó esperando en esa dirección."""
        self.muda, t, fin = ruta, Trabajo("x"), []

        def pedir():
            try:
                self.lab.motores[motor].responder(Pedido("s", [Mensaje("usuario", "x")], t))
            except BaseException as e:
                fin.append(type(e))
        hilo, antes = threading.Thread(target=pedir, daemon=True), len(self.pedidos(ruta))
        hilo.start()
        self.lab.hasta(lambda: len(self.pedidos(ruta)) > antes, 10)
        t0 = time.monotonic()
        t.cancelar()
        hilo.join(5)
        self.muda = ""
        self.assertEqual(fin, [Cancelado], ruta)
        return time.monotonic() - t0

    def decir(self, pedido, motor):
        listo = threading.Event()
        t = self.lab.trabajos.lanzar(pedido, al_terminar=lambda _: listo.set(), motor=motor)
        self.assertTrue(listo.wait(15), "no terminó")
        return t


class Claude(ConSitio):
    def setUp(self):
        super().setUp()
        os.environ.update(ANTHROPIC_API_KEY="clave-de-prueba", ANTHROPIC_BASE_URL=self.sitio.url)
        self.addCleanup(os.environ.pop, "ANTHROPIC_API_KEY")
        self.addCleanup(os.environ.pop, "ANTHROPIC_BASE_URL")

    def test_usa_una_herramienta(self):
        self.respuestas += [de_claude("tool_use", texto("Voy."), usa("agregar_tarea", texto="Comprar pan")),
                            de_claude("end_turn", texto("Anotado: comprar pan."))]
        t = self.decir("sumá comprar pan a mis cosas por hacer", "claude")
        self.assertEqual(t.estado, "hecho", t.respuesta)
        self.assertIn("Anotado: comprar pan.", t.respuesta)
        self.assertEqual([x["texto"] for x in self.lab.memoria.agenda("tarea")], ["Comprar pan"])
        primero, segundo = self.pedidos("/v1/messages")
        self.assertEqual(primero["model"], "claude-opus-5-6")
        self.assertEqual(segundo["messages"][:len(primero["messages"])], primero["messages"])  # la charla solo crece
        self.assertEqual(segundo["tools"], primero["tools"])
        resultado = segundo["messages"][-1]["content"][0]
        self.assertEqual((resultado["type"], resultado["tool_use_id"], resultado["is_error"]),
                         ("tool_result", "toolu_agregar_tarea", False))

    def test_cambiar_de_motor_conserva_el_hilo(self):
        self.respuestas += [
            de_claude("end_turn", texto("Hola, Ana.")),
            en_lineas({"message": {"content": "Eres Ana."}}, {"done": True}), de_claude("end_turn", texto("Seguro."))]
        self.decir("hola, soy Ana", "claude")
        self.decir("¿cómo me llamo?", "local")
        self.decir("¿seguro?", "claude")
        self.assertIn("Hola, Ana.", json.dumps(self.pedidos("/api/chat")[-1], ensure_ascii=False))
        self.assertIn("Eres Ana.", json.dumps(self.pedidos("/v1/messages")[-1], ensure_ascii=False))
        self.assertEqual([m["role"] for m in self.pedidos("/v1/messages")[-1]["messages"]], ["user", "assistant"] * 2 + ["user"])

    def test_errores_en_palabras(self):
        self.respuestas += [
            en_json({"type": "error", "error": {"type": "authentication_error", "message": "x"}}, 401),
            en_lineas({"message": {"content": "Acá estoy."}}, {"done": True}),
            de_claude("refusal", texto("")), de_claude("end_turn", texto("Bien."))]
        self.assertRegex(self.decir("hola", "claude").respuesta, "^Acá estoy. Ojo, .*la clave de Claude no es válida")  # contesta igual, con el de esta PC
        self.assertIn("no puede ayudar con ese pedido", self.decir("hola", "claude").respuesta)
        self.assertEqual(self.decir("hola", "claude").respuesta, "Bien.")
        self.assertEqual(len(self.pedidos("/v1/messages")[-1]["messages"]), 3)  # el único que se contestó; los intentos fallidos no ensucian la charla

    def test_cancelar_es_inmediato_aunque_no_conteste(self):
        self.assertLess(self.cancelar_si_no_contesta("claude", "/v1/messages"), 0.5)

    def test_un_json_con_forma(self):
        self.respuestas.append(de_claude("end_turn", texto('{"n": 3}')))
        esquema = {"type": "object", "properties": {"n": {"type": "integer", "minimum": 1}}, "required": ["n"]}
        self.lab.motores["claude"].responder(Pedido("s", [Mensaje("usuario", "x")], Trabajo("x"), esquema=esquema))
        formato = self.pedidos("/v1/messages")[0]["output_config"]["format"]["schema"]
        self.assertEqual(formato["properties"]["n"], {"type": "integer"})
        self.assertFalse(formato["additionalProperties"])


class Ollama(ConSitio):
    def pensar(self, trabajo=None, **datos):
        trozos = []
        r = self.lab.motores.local.responder(Pedido("s", [Mensaje("usuario", "hola")], trabajo or Trabajo("x"), **datos), trozos.append)
        return r, trozos

    def test_texto_de_a_poco_y_herramientas(self):
        self.respuestas.append(en_lineas(
            {"message": {"content": "Ya "}}, {"message": {"content": "voy."}},
            {"message": {"content": "", "tool_calls": [{"function": {"name": "calcular", "arguments": {"cuenta": "2+2"}}}]}},
            {"done": True, "eval_count": 10, "eval_duration": 5e8}))
        r, trozos = self.pensar()
        self.assertEqual((r.texto, trozos), ("Ya voy.", ["Ya ", "voy."]))
        self.assertEqual((r.llamadas[0].nombre, r.llamadas[0].argumentos), ("calcular", {"cuenta": "2+2"}))
        self.assertRegex(r.llamadas[0].id, r"^call_")
        self.assertEqual(self.lab.motores.local.ultimo_uso["por_segundo"], 20)

    def test_no_se_queda_pensando_para_siempre(self):
        self.lab.ajustes.cambiar("pensar", "siempre")
        self.respuestas += [en_lineas({"message": {"content": "", "thinking": "Primero sumo. "}}, {"message": {"content": "", "thinking": "Da 391."}}, {"message": {"content": "", "thinking": "¿O no?"}}, {"done": True}),
                            en_lineas({"message": {"content": "Son 391."}}, {"done": True})]
        with mock.patch.object(motores, "_PIENSA_HASTA", -1):
            self.assertEqual(self.decir("tengo 17 cajas con 23 tornillos cada una, ¿cuántos son?", "local").respuesta, "Son 391.")
        una, otra = self.pedidos("/api/chat")
        self.assertEqual((una["think"], otra["think"]), (True, False))
        self.assertIn("Tus notas: Primero sumo.", otra["messages"][-1]["content"])

    def test_razona_antes_de_contestar(self):
        self.lab.ajustes.cambiar("pensar", "siempre")
        self.respuestas += [
            en_lineas({"message": {"content": "", "thinking": "Hay que sumar. "}}, {"message": {"content": "", "thinking": "Uso la herramienta."}},
                      {"message": {"content": "", "tool_calls": [{"function": {"name": "calcular", "arguments": {"cuenta": "17*23"}}}]}}, {"done": True}),
            en_lineas({"message": {"content": "Son 391."}}, {"done": True}), en_lineas({"message": {"content": "De nada."}}, {"done": True})]
        self.assertEqual(self.decir("tengo 17 cajas con 23 tornillos cada una, contalos", "local").respuesta, "Son 391.")
        self.decir("sos un crack", "local")
        una, otra, despues = self.pedidos("/api/chat")
        self.assertEqual([x["think"] for x in (una, otra, despues)], [True, True, False])  # un comentario al pasar no se piensa
        self.assertGreater(una["options"]["num_predict"], 4000)
        # Al volver de la herramienta sigue con lo que venía pensando; en el pedido siguiente ya no hace falta.
        self.assertEqual([m.get("thinking") for m in otra["messages"] if m["role"] == "assistant"], ["Hay que sumar. Uso la herramienta."])
        self.assertNotIn("thinking", json.dumps(despues["messages"]))
        for modo, espera in {"nunca": (False, False), "auto": (False, True), "siempre": (True, True)}.items():
            self.lab.ajustes.cambiar("pensar", modo)
            self.assertEqual(tuple(map(self.lab.cerebro._conviene_pensar, ("Subí el volumen", "¿Qué conviene más, 3 por 1200 o 5 por 1900?"))), espera, modo)

    def test_problemas_en_palabras(self):
        self.respuestas += [en_json({"error": "no está"}, 404), en_lineas({"message": {"content": "Ho"}}, {"error": "sin memoria"}),
                            (200, {"Content-Length": 900}, b'{"message": {"content": "Ho"}}\n{"mess')]
        for espera in ("Falta descargar el modelo", "sin memoria", "Se cortó la comunicación"):
            with self.assertRaisesRegex(ErrorMotor, espera):
                self.pensar()

    def test_cancelar(self):
        t = Trabajo("x")
        self.respuestas.append(en_lineas(*[{"message": {"content": "la "}}] * 50))
        with self.assertRaises(Cancelado):
            self.lab.motores.local.responder(Pedido("s", [Mensaje("usuario", "x")], t), lambda _: t.cancelar())

    def test_cancelar_es_inmediato_aunque_no_conteste(self):
        for ruta in ("/api/tags", "/api/ps", "/api/chat"):
            self.assertLess(self.cancelar_si_no_contesta("local", ruta), 0.5, ruta)

    def test_modo_gaming_usa_el_procesador(self):
        local = self.lab.motores.local
        local.reducido = True
        self.respuestas.append(en_lineas({"message": {"content": "ok"}}, {"done": True}))
        self.pensar()
        pedido = self.pedidos("/api/chat")[-1]
        self.assertEqual((pedido["model"], pedido["options"]["num_gpu"], pedido["options"]["num_thread"]), ("qwen3.5:2b", 0, 4))
        local.suspendido = True
        with self.assertRaisesRegex(ErrorMotor, "modo gaming"):
            self.pensar()

    def test_si_se_queda_repitiendo(self):
        trabado = {"error": "prediction aborted, token repeat limit reached"}
        bien = en_lineas({"message": {"content": "Listo."}}, {"done": True})
        self.respuestas += [en_lineas(trabado), bien, en_lineas({"message": {"content": "Va un chiste sobre programadores. Ja" + "ja" * 40}}, trabado),
                            en_lineas(trabado), en_lineas(trabado)]
        self.assertEqual(self.pensar()[0].texto, "Listo.")
        una, otra = (p["options"] for p in self.pedidos("/api/chat"))
        self.assertNotIn("repeat_penalty", una)
        self.assertGreater(otra["temperature"], una["temperature"])
        self.assertEqual(self.pensar()[0].texto, "Va un chiste sobre programadores. Jaja")  # lo que ya había dicho sirve
        with self.assertRaisesRegex(ErrorMotor, "repitiendo lo mismo"):
            self.pensar()

    def test_deja_de_escribir_cuando_alcanza(self):
        self.respuestas.append(en_lineas(*({"message": {"content": x}} for x in ("uno ", "dos ", "tres ", "cuatro")), {"done": True}))
        r, trozos = self.pensar(basta=lambda texto: "dos" in texto)
        self.assertEqual((r.texto, trozos), ("uno dos", ["uno ", "dos "]))

    def test_si_escribe_mal_una_llamada(self):
        """Pasa una o dos veces cada cien: Ollama no la entiende y corta con un error."""
        rota = 500, {}, b'{"error":"expected element type <function> but have <parameter>"}'
        a_mitad = en_lineas({"message": {"content": "Voy a borrarlos."}}, {"error": "XML syntax error on line 2: unexpected end element </parameter>"})
        llamada = en_lineas({"message": {"tool_calls": [{"function": {"name": "poner_volumen", "arguments": {"nivel": 30}}}]}}, {"done": True})
        self.respuestas += [rota, llamada, a_mitad, llamada, a_mitad, en_lineas({"message": {"content": "Ya está."}}, {"done": True}), rota, rota, rota]
        r, dicho = self.pensar()
        self.assertEqual((r.llamadas[0].nombre, "".join(dicho)), ("poner_volumen", ""))
        self.assertEqual("".join(self.pensar()[1]), "Voy a borrarlos.")  # lo que ya se vio no se repite
        self.assertEqual("".join(self.pensar()[1]), "Voy a borrarlos.\n\nYa está.")
        with self.assertRaisesRegex(ErrorMotor, "no logró escribir bien esa orden"):
            self.pensar()

    def test_solo_en_esta_pc(self):
        (CASA / "config.json").write_text('{"ollama_url": "http://192.168.0.7:11434"}', encoding="utf-8")
        with self.assertRaisesRegex(ErrorMotor, re.escape("127.0.0.1")):
            Laboratorio()


GRANDE, CHICO, OJOS = "a" * 64, "b" * 64, "c" * 64


class ConMotorPropio(ConSitio):
    """El Ollama que abre ORION, de mentira: qué carga, qué guarda y qué suelta."""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.estados, self.cargado, self.modelos = Path(carpeta.name), "", {"qwen3.5:9b": GRANDE, "qwen3.5:2b": CHICO}
        self.falla_reponer = False
        super().setUp()
        poner = [mock.patch.dict(os.environ, ORION_MOTOR=f"{self.sitio.url}|{os.getpid()}|{self.estados}"),
                 mock.patch.object(servidor_modelo.Servidor, "puerto_de", lambda _, archivo: int(self.sitio.url.rpartition(":")[2])),
                 mock.patch.object(servidor_modelo, "en_ram", lambda: 512)]
        for p in poner:
            p.start()
            self.addCleanup(p.stop)
        self.lab = Laboratorio()
        self.local = self.lab.motores.local

    def atender(self, ruta, cuerpo, cabeceras):
        if self.muda and ruta.startswith(self.muda):
            self.sigue.wait(20)
        if ruta == "/api/tags":
            return en_json({"models": [{"name": m, "size": 1, "digest": h} for m, h in self.modelos.items()]})
        if ruta == "/api/show":
            texto = cuerpo["model"].startswith("orion-texto:")
            archivos = [self.modelos[cuerpo["model"]], *[OJOS] * (not texto)]
            return en_json({"capabilities": ["completion", "tools", "thinking", *["vision"] * (not texto)], "renderer": "qwen3.5", "parser": "qwen3.5",
                            "modelfile": "".join(f"FROM C:\\blobs\\sha256-{x}\n" for x in archivos) + "TEMPLATE x\n",
                            "parameters": "top_k                          20\nstop                           \"<fin>\""})
        if ruta == "/api/create":
            self.modelos[cuerpo["model"]] = cuerpo["files"]["model.gguf"].removeprefix("sha256:")
            return en_json({"status": "success"})
        if ruta == "/api/delete":
            del self.modelos[cuerpo["model"]]
            return 200, {}, b""
        if ruta == "/api/ps":
            return en_json({"models": [{"name": self.cargado, "size_vram": 5 * 2**30}] if self.cargado else []})
        if ruta == "/api/generate":
            self.cargado = "" if cuerpo["keep_alive"] == 0 else cuerpo["model"]
            return en_json({"done": True})
        if cuerpo and cuerpo.get("_debug_render_only"):
            return en_json({"_debug_info": {"rendered_template": json.dumps(cuerpo["tools"]) + cuerpo["messages"][0]["content"] + cuerpo["messages"][1]["content"]}})
        if ruta == "/tokenize":
            return en_json({"tokens": [ord(x) for x in cuerpo["content"]]})
        if ruta == "/completion":
            return en_json({})
        if ruta.startswith("/slots/0"):
            archivo = self.estados / cuerpo["filename"]
            if ruta.endswith("save"):
                archivo.write_bytes(b"x")
            elif self.falla_reponer or not archivo.is_file():
                return en_json({"error": "no sirve"}, 400)
            return en_json({})
        return en_lineas({"message": {"content": "Hola."}}, {"done": True, "load_duration": 0})

    def pedir(self, sistema="Eres ORION. " * 40, fijas=None, **datos):
        herramientas = datos.pop("herramientas", self.lab.cerebro._herramientas(self.local, False)[:3])
        r = self.local.responder(Pedido(sistema, [Mensaje("usuario", "hola", imagenes=datos.pop("imagenes", []))], Trabajo("x"), herramientas,
                                        len(herramientas) if fijas is None else fijas, **datos))
        self.assertEqual(r.texto, "Hola.")
        return [c for ruta, c, _ in self.sitio.pedidos if ruta == "/api/chat" and "_debug_render_only" not in c][-1]

    def rutas(self):
        """Lo que se le pidió desde la última vez, sin las consultas."""
        nuevos, self.sitio.pedidos[:] = [r for r, c, _ in self.sitio.pedidos], []
        return [r.removeprefix("/api/").removeprefix("/slots/0?action=") for r in nuevos if r not in ("/api/tags", "/api/show", "/api/ps")]

    def test_carga_solo_lo_que_hace_falta(self):
        self.assertEqual(self.pedir()["model"], "orion-texto:qwen3.5-9b-aaaaaaaa")  # sin la parte que mira
        crear, = self.pedidos("/api/create")
        self.assertEqual((crear["files"], crear["renderer"], crear["parameters"]), ({"model.gguf": f"sha256:{GRANDE}"}, "qwen3.5", {"top_k": 20, "stop": ["<fin>"]}))
        self.assertEqual((self.local.en_memoria()["nombre"], self.local.cargados()[0]["name"], self.local.ultimo_uso["modelo"]), ("qwen3.5:9b",) * 3)
        self.assertEqual(set(self.local.instalados()), {"qwen3.5:9b", "qwen3.5:2b"})
        self.assertEqual(self.pedir(imagenes=[b"x"])["model"], "qwen3.5:9b")
        self.assertEqual(self.cargado, "qwen3.5:9b")
        self.assertEqual(self.pedir()["model"], "qwen3.5:9b")  # mientras siga cargado, sirve para todo
        self.local.soltar()
        self.assertEqual((self.cargado, self.local.en_memoria()), ("", None))
        self.assertEqual(self.pedir()["model"], "orion-texto:qwen3.5-9b-aaaaaaaa")
        self.assertEqual(len(self.pedidos("/api/create")), 1)

    def test_un_modelo_por_vez(self):
        self.pedir()
        self.local.reducido = True
        pedido = self.pedir()
        self.assertEqual((pedido["model"], self.cargado, pedido["options"]["num_gpu"]), ("orion-texto:qwen3.5-2b-bbbbbbbb",) * 2 + (0,))
        self.assertIn({"model": "orion-texto:qwen3.5-9b-aaaaaaaa", "keep_alive": 0}, self.pedidos("/api/generate"))

    def test_se_actualizo_o_se_quito_un_modelo(self):
        self.modelos |= {"orion-texto:qwen3.5-9b-dddddddd": "d" * 64, "orion-texto:qwen3-8b-eeeeeeee": "e" * 64, "orion-texto:qwen3.5-2b-bbbbbbbb": CHICO}
        self.pedir()
        self.assertEqual({m for m in self.modelos if "texto" in m}, {"orion-texto:qwen3.5-9b-aaaaaaaa", "orion-texto:qwen3.5-2b-bbbbbbbb"})

    def test_lo_que_no_cambia_se_lee_una_sola_vez(self):
        self.pedir()
        self.assertEqual(self.rutas(), ["create", "generate", "chat", "/tokenize", "chat", "/tokenize", "chat", "/tokenize",
                                        "/completion", "save", "/completion", "save", "chat"])
        self.assertEqual(len(list(self.estados.glob("*.bin"))), 2)
        self.pedir()
        self.assertEqual(self.rutas(), ["chat"])  # sigue la misma charla
        for _ in range(2):
            self.pedir("Resume esto.", herramientas=[])
        self.rutas()
        self.pedir()
        self.assertEqual(self.rutas(), ["restore", "chat"])  # hubo otros en el medio: se repone
        self.local.soltar()
        self.rutas()
        self.pedir()
        self.assertEqual(self.rutas(), ["generate", "restore", "chat"])

    def test_con_herramientas_de_mas(self):
        todas = base.disponibles()
        self.pedir(herramientas=todas[:3])
        largos = {p.name for p in self.estados.glob("*.bin")}
        self.local.soltar()
        self.rutas()
        self.pedir(herramientas=todas[:5], fijas=3)  # reusa lo leído hasta la tercera
        self.assertEqual(self.rutas(), ["generate", "restore", "chat"])
        self.assertEqual({p.name for p in self.estados.glob("*.bin")}, largos)
        cortos = [c["prompt"] for c in self.pedidos("/completion")]
        self.assertEqual(cortos, [])

    def test_si_no_se_puede_reponer_sigue_igual(self):
        self.pedir()
        self.falla_reponer = True
        self.local.soltar()
        self.pedir()
        self.assertEqual(len(list(self.estados.glob("*.bin"))), 1)  # el que no servía se borra
        self.rutas()
        self.pedir("Otra cosa. " * 60)
        self.assertEqual(self.rutas(), ["chat"])  # hasta la próxima carga no insiste
        self.falla_reponer = False
        self.local.soltar()
        self.pedir()
        self.assertEqual(len(list(self.estados.glob("*.bin"))), 2)

    def test_deja_la_placa_si_otro_la_necesita(self):
        placa = {"vram_total": 12, "vram_usada": 7, "uso": 5}
        with mock.patch.object(equipo, "placa", lambda: placa):
            self.pedir()
            for _ in range(5):
                self.local.hacer_lugar()
            self.assertTrue(self.cargado)
            for cambio in ({"uso": 90}, {"vram_usada": 11.4}):
                self.pedir()
                placa.update(cambio)
                self.local.hacer_lugar()
                self.local.hacer_lugar()
                self.assertTrue(self.cargado)  # un pico no alcanza
                self.local.hacer_lugar()
                self.assertEqual(self.cargado, "")
                placa.update(uso=5, vram_usada=2)

    def test_calentar_y_apagar(self):
        self.lab.cerebro.calentar()
        self.assertEqual((self.cargado, self.local.en_memoria()["nombre"]), ("orion-texto:qwen3.5-9b-aaaaaaaa", "qwen3.5:9b"))
        self.rutas()
        self.lab.cerebro.calentar()
        self.assertEqual(self.rutas(), [])
        self.lab.decir("contame algo")
        self.assertEqual(self.rutas(), ["chat"])  # justo lo que ya había leído
        self.local.apagar()
        self.assertIsNone(self.local.en_memoria())

    def test_cancelar_mientras_carga(self):
        for ruta in ("/api/tags", "/api/ps", "/api/generate", "/api/chat"):
            self.cargado = ""
            self.assertLess(self.cancelar_si_no_contesta("local", ruta), 0.5, ruta)
            self.sigue.set()  # lo que quedó a medias termina, y el siguiente pedido no se traba
            self.pedir()
            self.sigue.clear()


SERVIDOR = """
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
aqui = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(aqui, "abiertos.txt"), "a") as f:
    f.write(json.dumps({"orden": sys.argv[1:], "entorno": dict(os.environ)}) + "\\n")
if os.path.exists(os.path.join(aqui, "falla")):
    sys.exit(1)
class M(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"version": "9"}')
        if self.path == "/morir": threading.Thread(target=lambda: os._exit(0)).start()
HTTPServer(("127.0.0.1", int(os.environ["OLLAMA_HOST"].split(":")[1])), M).serve_forever()
"""


class AbrirElMotor(unittest.TestCase):
    """Con un programa de mentira en el lugar de Ollama."""

    def setUp(self):
        carpeta = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        (self.carpeta / "servidor.py").write_text(SERVIDOR, encoding="utf-8")
        (self.carpeta / "ollama.cmd").write_text(f'@"{sys.executable}" "%~dp0servidor.py" %*', encoding="mbcs")
        for p in (mock.patch.dict(os.environ, ORION_MOTOR="", UNA_API_KEY="secreta", OLLAMA_MODELS="D:\\modelos"),
                  mock.patch.object(servidor_modelo, "programa", lambda: self.carpeta / "ollama.cmd"),
                  mock.patch.object(servidor_modelo, "abrir_ollama", lambda url: False)):
            p.start()
            self.addCleanup(p.stop)
        self.servidor = servidor_modelo.Servidor({"ollama_url": servidor_modelo.DE_FABRICA})
        self.servidor.estados = self.carpeta / "estados"
        self.addCleanup(self.servidor.cerrar)

    def abiertos(self):
        try:
            return [json.loads(l) for l in (self.carpeta / "abiertos.txt").read_text().splitlines()]
        except FileNotFoundError:
            return []

    def test_lo_abre_en_un_puerto_suyo_y_lo_cierra(self):
        s = self.servidor
        self.assertEqual((s.propio, s.url, s.para_otro()), (False, servidor_modelo.DE_FABRICA, "no"))
        self.assertTrue(s.encender() and s.encender())
        uno, = self.abiertos()
        entorno = uno["entorno"]
        self.assertEqual(uno["orden"], ["serve"])
        self.assertEqual("http://" + entorno["OLLAMA_HOST"], s.url)
        self.assertNotEqual(s.url, servidor_modelo.DE_FABRICA)
        self.assertEqual((entorno["OLLAMA_MODELS"], entorno["OLLAMA_NO_CLOUD"], entorno["OLLAMA_MAX_LOADED_MODELS"]), ("D:\\modelos", "1", "1"))
        self.assertNotIn("UNA_API_KEY", entorno)
        self.assertEqual(servidor_modelo.pedir(s.url + "/api/version"), {"version": "9"})
        with mock.patch.dict(os.environ, ORION_MOTOR=s.para_otro()):  # el laboratorio usa el mismo, y no lo cierra
            otro = servidor_modelo.Servidor({"ollama_url": servidor_modelo.DE_FABRICA})
        self.assertTrue(otro.encender() and otro.url == s.url and otro.estados == s.estados)
        otro.cerrar()
        servidor_modelo.pedir(s.url + "/api/version")
        antes = s.url
        s.cerrar()
        self.assertFalse(s.propio)
        with self.assertRaises(OSError):
            servidor_modelo.pedir(antes + "/api/version", espera=1)

    def test_si_se_cierra_solo_lo_vuelve_a_abrir(self):
        self.servidor.encender()
        with contextlib.suppress(OSError):
            servidor_modelo.pedir(self.servidor.url + "/morir")
        self.assertTrue(self.servidor._corrida.esperar(5))
        self.assertTrue(self.servidor.encender())
        self.assertEqual(len(self.abiertos()), 2)
        servidor_modelo.pedir(self.servidor.url + "/api/version")

    def test_si_no_se_puede_queda_el_de_siempre(self):
        (self.carpeta / "falla").touch()
        self.assertFalse(self.servidor.encender() or self.servidor.abrir())
        self.assertEqual((len(self.abiertos()), self.servidor.url), (2, servidor_modelo.DE_FABRICA))  # y no insiste cada vez

    def test_cuando_no_corresponde(self):
        for url, motor in (("http://127.0.0.1:9999", ""), (servidor_modelo.DE_FABRICA, "no")):
            with mock.patch.dict(os.environ, ORION_MOTOR=motor):
                self.assertFalse(servidor_modelo.Servidor({"ollama_url": url}).encender())
        self.assertEqual(self.abiertos(), [])

    def test_en_que_puerto_atiende_cada_modelo(self):
        ordenes = {5: "x --model C:\\blobs\\sha256-aaa --port 5005", 6: "x --model sha256-bbb --port 6006", 7: "conhost.exe"}
        with mock.patch.object(equipo, "hijos_de", lambda pid: ordenes), mock.patch.object(servidor_modelo.ventanas, "orden_de", ordenes.get):
            self.assertEqual([self.servidor.puerto_de(x) for x in ("aaa", "bbb", "ccc")], [5005, 6006, 0])

    def test_valores_de_fabrica(self):
        self.assertEqual(_parametros('temperature    1\nstop   "<a>"\nstop   "<b>"\ntop_p  0.95'), {"temperature": 1, "stop": ["<a>", "<b>"], "top_p": 0.95})
        self.assertEqual(_parametros(""), {})


class Nube(ConSitio):
    """Otra IA por internet, en el idioma de OpenAI: piensa ella y no toca la placa."""

    def test_responde_y_manda_bien_el_pedido(self):
        self.una_nube()
        self.respuestas.append(de_openai("Hola, soy la nube."))
        t = self.decir("hola", "prueba")
        self.assertEqual((t.estado, t.respuesta), ("hecho", "Hola, soy la nube."))
        p = self.pedidos("/chat/completions")[0]
        self.assertEqual((p["model"], p["stream"]), ("modelito", True))
        self.assertEqual(p["messages"][0]["role"], "system")
        self.assertTrue(p["messages"][-1]["content"].endswith("hola"))

    def test_usa_una_herramienta(self):
        self.una_nube()
        self.respuestas += [de_openai("Voy.", [("agregar_tarea", {"texto": "Comprar pan"})], razon="tool_calls"),
                            de_openai("Anotado: comprar pan.")]
        t = self.decir("sumá comprar pan a mis cosas", "prueba")
        self.assertEqual(t.estado, "hecho", t.respuesta)
        self.assertIn("Anotado: comprar pan.", t.respuesta)
        self.assertEqual([x["texto"] for x in self.lab.memoria.agenda("tarea")], ["Comprar pan"])
        segundo = self.pedidos("/chat/completions")[1]
        self.assertEqual(segundo["messages"][-1]["role"], "tool")

    def test_la_clave_va_en_la_cabecera_y_no_en_otro_lado(self):
        self.una_nube()
        self.respuestas.append(de_openai("Listo."))
        self.decir("hola", "prueba")
        cabeceras = next({k.lower(): v for k, v in c.items()} for r, _, c in self.sitio.pedidos if r.startswith("/chat/completions"))
        self.assertEqual(cabeceras.get("authorization"), "Bearer clave-secreta")
        # la clave no queda guardada en la configuración ni vuelve en lo que ve la ventana
        self.assertNotIn("clave-secreta", json.dumps(self.lab.ajustes["nubes"]))

    def test_sin_clave_cae_al_local(self):
        self.una_nube(url="https://nube.invalid/v1")
        os.environ.pop("NUBE_DE_PRUEBA", None)
        self.respuestas.append(en_lineas({"message": {"content": "Acá estoy, en esta PC."}}, {"done": True}))
        self.assertIn("Acá estoy, en esta PC.", self.decir("hola", "prueba").respuesta)

    def test_reintenta_si_rechaza_max_tokens(self):
        self.una_nube()
        self.respuestas += [en_json({"error": {"message": "use max_completion_tokens instead of max_tokens"}}, 400),
                            de_openai("Ahora sí.")]
        self.assertEqual(self.decir("hola", "prueba").respuesta, "Ahora sí.")
        self.assertNotIn("max_tokens", self.pedidos("/chat/completions")[1])
        self.assertIn("max_completion_tokens", self.pedidos("/chat/completions")[1])

    def _pide(self, *mensajes, **mas):
        dicho = []
        r = self.lab.motores["prueba"].responder(Pedido("Eres ORION.", [Mensaje("usuario", "x"), *mensajes], Trabajo("x"), **mas), dicho.append)
        return r, "".join(dicho)

    def _segundo_paso(self, delta, **mas):
        """Pide una herramienta con ese pedazo, y devuelve cómo se le mandó de vuelta lo que había dicho."""
        self.una_nube()
        self.respuestas += [en_lineas_sse({"choices": [{"delta": delta, "finish_reason": "tool_calls"}]}), de_openai("Listo.")]
        r, _ = self._pide()
        self._pide(r.como_mensaje(), *(Mensaje("herramienta", "hecho", llamada=x) for x in r.llamadas))
        return r, self.pedidos("/chat/completions")[1]["messages"][2:]

    def test_gemini_recibe_de_vuelta_sus_firmas(self):
        firma = {"google": {"thought_signature": "abc123"}}
        r, vuelta = self._segundo_paso({"tool_calls": [{"index": 0, "id": "f1", "function": {"name": "uno", "arguments": "{}"}, "extra_content": firma},
                                                       {"index": 0, "id": "f2", "function": {"name": "dos", "arguments": '{"a": 1}'}}]})  # Gemini numera todas igual
        self.assertEqual([(x.nombre, x.argumentos) for x in r.llamadas], [("uno", {}), ("dos", {"a": 1})])
        self.assertEqual([(x["id"], x.get("extra_content")) for x in vuelta[0]["tool_calls"]], [("f1", firma), ("f2", None)])
        self.assertEqual([x["tool_call_id"] for x in vuelta[1:]], ["f1", "f2"])

    def test_deepseek_recibe_de_vuelta_lo_que_razono(self):
        r, vuelta = self._segundo_paso({"reasoning_content": "Primero miro.", "tool_calls": [{"index": 0, "id": "d1", "function": {"name": "uno", "arguments": "{}"}}]})
        self.assertEqual((r.pensado, vuelta[0]["reasoning_content"]), ("Primero miro.", "Primero miro."))

    def test_lo_de_otro_modelo_va_sin_razonamiento_y_con_nombres_que_todas_aceptan(self):
        self.una_nube()
        self.respuestas.append(de_openai("Listo."))
        x = Llamada("uno", {}, "call_0123456789abcdef")
        self._pide(Mensaje("orion", "", llamadas=[x], pensado="cosas"), Mensaje("herramienta", "hecho", llamada=x))
        suyo, resultado = self.pedidos("/chat/completions")[0]["messages"][2:]
        self.assertNotIn("reasoning_content", suyo)
        self.assertRegex(suyo["tool_calls"][0]["id"], r"^[a-zA-Z0-9]{9}$")
        self.assertEqual(resultado["tool_call_id"], suyo["tool_calls"][0]["id"])

    def test_si_reclama_la_firma_o_el_razonamiento_lo_arregla(self):
        x = Llamada("uno", {}, "a")
        for reclamo, donde in (("Function call is missing a thought_signature in functionCall parts", lambda m: m["tool_calls"][0]["extra_content"]["google"]["thought_signature"]),
                               ("The reasoning_content in the thinking mode must be passed back to the API", lambda m: m["reasoning_content"])):
            with self.subTest(reclamo):
                self.una_nube()
                self.respuestas += [en_json({"error": {"message": reclamo}}, 400), de_openai("Ahora sí.")]
                self.assertEqual(self._pide(Mensaje("orion", "", llamadas=[x]), Mensaje("herramienta", "hecho", llamada=x))[0].texto, "Ahora sí.")
                self.assertTrue(donde(self.pedidos("/chat/completions")[-1]["messages"][2]))

    def test_si_no_acepta_formatos_lo_pide_por_escrito(self):
        self.una_nube()
        forma = {"type": "object", "properties": {"n": {"type": "integer", "minimum": 1}}, "required": ["n"]}
        no = en_json({"error": {"message": "This response_format type is unavailable now"}}, 400)
        self.respuestas += [no, no, de_openai('Claro:\n```json\n{"n": 3}\n```')]
        self.assertEqual(json.loads(self._pide(esquema=forma)[0].texto), {"n": 3})
        uno, dos, tres = self.pedidos("/chat/completions")
        self.assertNotIn("minimum", json.dumps(uno["response_format"]))
        self.assertEqual((dos["response_format"], "response_format" in tres), ({"type": "json_object"}, False))
        self.assertIn('"n"', tres["messages"][0]["content"])

    def test_una_que_no_sabe_usar_herramientas_igual_las_usa(self):
        self.una_nube()
        self.respuestas += [en_json({"error": {"message": "No endpoints found that support tool use."}}, 404), de_openai('{"herramienta": "agregar_tarea", "argumentos": {"texto": "Comprar pan"}}'),
                            de_openai('{"respuesta": "Anotado: comprar pan."}')]
        t = self.decir("sumá comprar pan a mis cosas", "prueba")
        self.assertIn("Anotado: comprar pan.", t.respuesta)
        self.assertEqual([x["texto"] for x in self.lab.memoria.agenda("tarea")], ["Comprar pan"])
        self.assertEqual(["tools" in p for p in self.pedidos("/chat/completions")], [True, False, False])  # ya sabe que no puede: no vuelve a probar

    def test_si_esta_saturada_insiste(self):
        self.una_nube()
        self.respuestas += [en_json({"error": {"message": "overloaded"}}, 503), de_openai("Hola.")]
        with mock.patch.object(type(self.lab.motores["prueba"]), "_ESPERAS", (0.01,)):
            self.assertEqual(self._pide()[0].texto, "Hola.")

    def test_si_no_puede_atender_sigue_el_de_esta_pc(self):
        """25/12: Gemini saturado dejó un pedido por la mitad."""
        self.una_nube()
        no = en_json({"error": {"message": "This model is currently experiencing high demand."}}, 503)
        self.respuestas += [no, no, en_lineas({"message": {"content": "Acá sigo yo."}}, {"done": True})]
        with mock.patch.object(type(self.lab.motores["prueba"]), "_ESPERAS", (0.01,)):
            t = self.decir("contame algo de la Luna", "prueba")
        self.assertEqual(t.estado, "hecho", t.respuesta)
        self.assertTrue(t.respuesta.startswith("Acá sigo yo."), t.respuesta)
        self.assertIn("saturado: te contesté con el modelo de esta PC", t.respuesta)
        self.respuestas += [no, en_lineas({"message": {"content": "Otra vez yo."}}, {"done": True})]
        self.assertEqual(self.decir("y contame algo de Marte", "prueba").respuesta, "Otra vez yo.")  # hace poco no podía: prueba una sola vez, y no repite el aviso
        self.assertEqual(len(self.pedidos("/chat/completions")), 3)

    def test_sin_saldo_tambien_sigue_el_de_esta_pc(self):
        """25/12: Gemini se quedó sin saldo y cada pedido terminaba en un error."""
        self.una_nube()
        self.respuestas += [en_json({"error": {"message": "Your prepayment credits are depleted."}}, 429), en_lineas({"message": {"content": "Acá sigo yo."}}, {"done": True})]
        t = self.decir("contame algo de la Luna", "prueba")
        self.assertEqual(t.estado, "hecho", t.respuesta)
        self.assertTrue(t.respuesta.startswith("Acá sigo yo."), t.respuesta)
        self.assertIn("se quedó sin saldo: te contesté con el modelo de esta PC", t.respuesta)
        self.assertEqual(len(self.pedidos("/chat/completions")), 1)  # insistir no lo arregla
        self.respuestas += [en_json({"error": {"message": "You exceeded your current quota, please check your plan and billing details."}}, 429), en_lineas({"message": {"content": "Otra."}}, {"done": True})]
        self.lab.cerebro._avise_relevo = -1e9
        self.assertIn("al límite de uso", self.decir("y contame algo de Marte", "prueba").respuesta)  # ir muy seguido no es quedarse sin saldo

    def test_no_le_manda_todas_las_herramientas(self):
        self.una_nube()
        self.respuestas.append(de_openai("Hola."))
        self.decir("hola", "prueba")
        suyas = [x["function"]["name"] for x in self.pedidos("/chat/completions")[0]["tools"]]
        self.assertLess(len(suyas), 60)
        self.assertIn("mas_herramientas", suyas)

    def test_a_gemini_le_pide_que_razone_poco(self):
        self.una_nube()
        m = motores.MotorRemoto(self.lab.ajustes, nubes.ficha({"id": "google"}))
        pide = lambda **x: m._armar(Pedido("s", [Mensaje("usuario", "x")], Trabajo("x"), **x), [])[0]
        self.assertEqual((pide()["reasoning_effort"], "reasoning_effort" in pide(dificil=True)), ("low", False))
        m = self.lab.motores["prueba"]
        self.assertNotIn("reasoning_effort", m._armar(Pedido("s", [], Trabajo("x")), [])[0])  # de las demás no se sabe si lo aceptan
        m._razona = True
        self.respuestas += [en_json({"error": {"message": "Invalid value for reasoning_effort"}}, 400), de_openai("Hola.")]
        self.assertEqual(self._pide()[0].texto, "Hola.")
        self.assertEqual(["reasoning_effort" in p for p in self.pedidos("/chat/completions")], [True, False])

    def test_al_elegir_otra_ia_se_libera_la_placa(self):
        self.una_nube()
        local = self.lab.motores.local
        self.lab.ajustes.cambiar("limites.minutos_cargado", 30)
        self.assertEqual(local._opciones("x")["keep_alive"], "30m")
        with mock.patch.object(local, "soltar") as soltar:
            self.lab.poner("motor", "prueba")
            for _ in range(50):
                if soltar.called:
                    break
                time.sleep(.02)
            soltar.assert_called_once()
        self.assertEqual(local._opciones("x")["keep_alive"], "3m")

    def test_una_que_contesta_todo_junto_o_piensa_en_voz_alta(self):
        self.una_nube()
        self.respuestas += [en_json({"choices": [{"message": {"content": "<think>mmm</think>Hola."}}]}), de_openai("<think>mmm</think>Chau.")]
        self.assertEqual([(r.texto, dicho, r.pensado) for r, dicho in (self._pide(), self._pide())], [("Hola.", "Hola.", "mmm"), ("Chau.", "Chau.", "mmm")])

    def test_un_programa_de_esta_pc_no_necesita_clave(self):
        self.una_nube()
        os.environ.pop("NUBE_DE_PRUEBA", None)
        self.respuestas.append(de_openai("Hola."))
        self.assertEqual(self._pide()[0].texto, "Hola.")
        self.assertNotIn("authorization", {k.lower() for k in self.sitio.pedidos[-1][2]})

    def test_se_conecta_desde_ajustes_una_que_no_esta_en_la_lista(self):
        a = Api(self.lab, mock.Mock(), mock.Mock())
        self.respuestas.append(en_json({"data": [{"id": "grande-2"}, {"id": "grande-2-mini"}, {"id": "grande-embed"}]}))
        r = a.nube_guardar("", nombre="Mi Servidor", url=self.sitio.url + "/chat/completions", clave_valor="secretisima")
        self.assertEqual((r["id"], r["modelo"]), ("mi-servidor", "grande-2-mini"))
        self.assertEqual(self.lab.motores["mi-servidor"].ficha["url"], self.sitio.url)
        self.assertNotIn("secretisima", json.dumps([a.nubes(), self.lab.ajustes["nubes"]]))
        self.respuestas.append(de_openai("Hola."))
        self.assertEqual(self.lab.motores["mi-servidor"].responder(Pedido("s", [Mensaje("usuario", "x")], Trabajo("x"))).texto, "Hola.")
        self.assertEqual({k.lower(): v for k, v in self.sitio.pedidos[-1][2].items()}["authorization"], "Bearer secretisima")
        for nombre, url in (("OpenAI", "https://x.com"), ("Mi servidor", "https://x.com"), ("", "https://x.com"), ("Otra", "http://192.168.1.4/v1")):
            with self.assertRaises(ValueError, msg=nombre):
                a.nube_guardar("", nombre=nombre, url=url, modelo="m")
        a.nube_borrar("mi-servidor")
        self.assertNotIn("mi-servidor", self.lab.motores.nombres())

    def test_una_clave_mala_se_reconoce_aunque_conteste_400(self):
        self.una_nube()
        for dice in ("API key not valid. Please pass a valid API key.", "Please pass a valid API key", "Incorrect API key provided."):
            self.respuestas.append(en_json([{"error": {"message": dice}}], 400))
            with self.assertRaisesRegex(motores.SinClave, "La clave de Prueba"):
                self._pide()

    def test_el_modelo_que_no_existe_se_explica(self):
        self.una_nube()
        self.respuestas.append(en_json({"error": {"message": "model not found"}}, 404))
        self.respuestas.append(en_lineas({"message": {"content": "Sigo acá."}}, {"done": True}))
        self.assertRegex(self.decir("hola", "prueba").respuesta, "no encontró el modelo")

    def test_cancelar_es_inmediato_aunque_no_conteste(self):
        self.una_nube()
        self.assertLess(self.cancelar_si_no_contesta("prueba", "/chat/completions"), 0.5)


class QueNubes(unittest.TestCase):
    def test_todas_estan_bien_escritas(self):
        for id, base in nubes.CONOCIDAS.items():
            f = nubes.ficha({"id": id, "modelo": base["modelo"] or "x"})
            self.assertEqual(nubes.en_esta_pc(f["url"]), not base["sacar"], id)
            self.assertRegex(f["clave"], r"^[A-Z0-9_]+$")

    def test_solo_https_o_esta_pc(self):
        for mala in ("http://ejemplo.com/v1", "http://localhost.malo.com/v1", "http://127.0.0.1.malo.com", "ftp://x", ""):
            with self.assertRaises(ValueError, msg=mala):
                nubes.ficha({"id": "x", "url": mala, "modelo": "m"})
        self.assertEqual([nubes.direccion(x) for x in ("api.uno.com/v1/chat/completions", "localhost:8080/v1/", "https://a.b/v1/models")], ["https://api.uno.com/v1", "http://localhost:8080/v1", "https://a.b/v1"])

    def test_una_a_medida_no_recibe_la_clave_de_otra(self):
        self.assertEqual(nubes.clave_de("anthropic"), "NUBE_ANTHROPIC_API_KEY")

    def test_con_cual_empezar(self):
        self.assertEqual(nubes.sugerido(["gemini-2.5-flash", "gemini-3.8-flash", "gemini-4-carbon", "gemini-3.9-flash-preview"]), "gemini-3.8-flash")
        self.assertEqual(nubes.sugerido(["a", "b"], "b"), "b")
        self.assertEqual(nubes.sugerido([]), "")

    def test_lee_las_dos_formas_de_lista(self):
        self.assertEqual(nubes.modelos_de([{"id": "uno"}, {"id": "uno-embed"}]), ["uno"])
        self.assertEqual(nubes.modelos_de({"data": [{"id": "models/gemini-3.8-flash"}, {"id": "models/lyria-4"}]}), ["gemini-3.8-flash"])


if __name__ == "__main__":
    unittest.main()
