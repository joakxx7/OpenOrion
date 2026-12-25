"""El otro motor: abre un modelo con llama-server, sin Ollama en el medio.

Es para los de Hugging Face, que ya traen escrito cómo usar herramientas, y para los que Ollama no entiende. Usa el llama-server que trae
Ollama o, si ese no puede, el de llama.cpp. Atiende en un puerto que solo se ve desde esta PC, con una llave al azar, y se cierra junto con ORION.
"""

import json
import os
import re
import secrets
import socket
import threading
import time
import urllib.request
from pathlib import Path

import red
from ajustes import CARPETA, escribir, leer
from cerebro import servidor_modelo
from cerebro.servidor_modelo import programa  # estos dos, los de verdad: en el laboratorio los demás ven unos simulados
from windows import equipo, ollama
from windows.hijos import Corrida

LUGAR = Path(os.environ.get("ORION_MODELOS") or CARPETA / "modelos")
OFICIAL = LUGAR / "llama.cpp" / "llama-server.exe"
_LEIDO = CARPETA / "modelos" / "leido"
_ANOTADOS, _PROBADOS = LUGAR / "modelos.json", LUGAR / "probados.json"
_PACIENCIA = 900   # segundos que puede tardar en abrir uno enorme desde un disco lento


class Problema(Exception):
    """Por qué no se pudo abrir ese modelo, para contárselo al usuario."""


# ---------- Qué modelos se abren así ----------

def anotados():
    """{nombre: datos} de los que se abren sin Ollama, si su archivo sigue en el disco."""
    return {n: d for n, d in leer(_ANOTADOS).items() if Path(d["archivo"]).is_file()}


def anotar(nombre, datos=None):
    """Lo suma a la lista, o lo saca si no se dan datos."""
    _apuntar(_ANOTADOS, nombre, datos)


def probados():
    """{nombre: cómo salió su prueba en esta PC}, también de los de Ollama. Lo escribe modelos.py."""
    return leer(_PROBADOS)


def anotar_prueba(nombre, datos=None):
    _apuntar(_PROBADOS, nombre, datos)


def _apuntar(lista, nombre, datos):
    LUGAR.mkdir(parents=True, exist_ok=True)
    escribir(lista, {n: d for n, d in leer(lista).items() if n != nombre} | ({nombre: datos} if datos else {}))


def de_ollama():
    """Donde Ollama guarda los suyos."""
    return ollama.carpeta()


def marca(d):
    """Qué modelo es, para no mezclar lo que leyó uno con lo de otro: varias IA propias salen del mismo archivo."""
    return d["archivo"] + (d["huella"] if d.get("aprendido") else "")


# ---------- Con qué abrirlos ----------

def programas():
    """Los llama-server que hay en esta PC."""
    ollama = programa()
    propio = ollama and ollama.parent / "lib/ollama/llama-server.exe"
    return [p for p in (propio, OFICIAL) if p and p.is_file()]


_ven = {}


def olvidar_programas():
    """Se instaló otro: hay que volver a fijarse qué placa ve."""
    _ven.clear()


def _para_la_placa(exe):
    """Con qué variables ese programa ve la placa, o None si no la ve. Según el controlador anda una forma u otra: se prueban una vez."""
    if exe not in _ven:
        formas = ("cuda_*/ggml-cuda.dll",) if equipo.placa() else ("rocm*/ggml-hip.dll", "vulkan*/ggml-vulkan.dll")
        hay = [p for forma in formas for p in sorted(exe.parent.glob(forma), reverse=True)]
        opciones = [{"GGML_BACKEND_PATH": str(p), "PATH": f"{p.parent}{os.pathsep}{os.environ.get('PATH', '')}"} for p in hay] + [{}]
        _ven[exe] = next((x for x in opciones if _la_ve(exe, x)), None)
    return _ven[exe]


def _la_ve(exe, variables):
    c = Corrida([str(exe), "--list-devices"], exe.parent, _entorno(variables))
    try:
        return c.esperar(25) and bool(re.search(r"(?m)^\s*\w+\d+: .*\d MiB", c.salida))
    finally:
        c.cortar()


def _entorno(variables):
    return {c: v for c, v in os.environ.items() if not c.upper().endswith(("_KEY", "_TOKEN")) and not c.upper().startswith("LLAMA_")} | variables


def _formas(d, contexto, hilos, placa, mira, estados):
    """Las maneras de abrirlo, de la mejor a la más simple: no todos los modelos la aceptan."""
    entero = ["--load-mode", "none"] if d["bytes"] < (equipo.memoria()["total"] - 6) * 2**30 else []  # leído de corrido abre en la mitad del tiempo
    for exe in sorted(programas(), key=lambda p: d.get("motor") == "llama.cpp" and p != OFICIAL):
        variables = _para_la_placa(exe) if placa else None
        orden = [str(exe), "-m", d["archivo"], "-c", str(contexto), "-t", str(hilos), "-np", "1", "-cram", str(servidor_modelo.en_ram()), "-ctxcp", "6",
                 "--slot-save-path", str(estados), "--host", "127.0.0.1", "--no-ui", "--offline"]
        orden += ["--mmproj", d["mirar"]] if mira else ["-ub", "256"]  # con más de a una vez no va más rápido, y ocupa más
        orden += ["-dev", "none"] if variables is None else []
        orden += ["--reasoning-budget", "0"] if d.get("frenar") else []
        orden += ["--lora", d["aprendido"]] if d.get("aprendido") else []
        for ahorro in (["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", *entero], []):  # lo que lleva leído ocupa la mitad
            yield orden + ahorro, variables or {}


def _explicar(salida):
    raro = re.search(r"unknown (?:model architecture|pre-tokenizer type): '([^']+)'", salida)
    if raro:
        return f"es de un tipo («{raro[1]}») que este motor todavía no entiende"
    if re.search(r"(?i)out of memory|failed to allocate|unable to allocate|bad_alloc", salida):
        return "no entra en la memoria de esta PC"
    if re.search(r"(?i)invalid magic|corrupt|not within the file bounds|failed to read", salida):
        return "el archivo está incompleto o dañado"
    fallas = [re.sub(r"^[\d.]+ \w\s+", "", x).strip() for x in salida.splitlines() if re.search(r"(?i)\berror\b|failed", x)]
    return "el motor no lo pudo abrir" + (f": {' '.join(fallas[-1].split())[:200]}" if fallas else "")


class Directo:
    """El llama-server de ORION, con un solo modelo por vez."""

    def __init__(self):
        self._candado = threading.RLock()
        self._corrida, self._con, self._formas, self._puerto, self._llave, self._listo = None, None, None, 0, "", False
        self._empezo, self._antes, self.ocupa, self.pesa, self.tardo = 0.0, 0, 0, 0, 0.0
        self.estados = _LEIDO
        self.recuerda = servidor_modelo.en_ram() // 512
        self.comienzos = _Comienzos(self)

    @property
    def nombre(self):
        """El que está abierto o abriéndose, o ''."""
        con = self._con
        return con[0] if con else ""

    @property
    def abierto(self):
        """El que está listo para contestar, o ''."""
        return self.nombre if self._listo and self._anda() else ""

    @property
    def url(self):
        return f"http://127.0.0.1:{self._puerto}"

    @property
    def cabeceras(self):
        return {"Content-Type": "application/json", "Authorization": f"Bearer {self._llave}"}

    def puerto_de(self, archivo):
        return self._puerto

    def _anda(self):
        corrida = self._corrida
        return bool(corrida) and not corrida.esperar(0)

    def abrir(self, nombre, contexto, hilos, placa=True, mira=False):
        """Que quede ese abierto. Va por pasos, para poder cancelar en el medio: si se cancela, sigue abriéndose y la próxima vez ya está."""
        d = anotados().get(nombre)
        if not d:
            raise Problema("falta su archivo")
        puede = d.get("recursos") or {}  # los que le dio el usuario, si es una IA propia
        hilos, placa = puede.get("hilos") or hilos, placa and puede.get("placa", True)
        con, tiene = (nombre, contexto, hilos, placa, d.get("huella")), self._con
        if tiene and tiene[:5] == con and self._anda() and tiene[5] >= bool(mira and d.get("mirar")):
            con = tiene  # si ya está abierto con la parte que mira imágenes, sirve igual: cambiarlo tardaría más
        else:
            con += (bool(mira and d.get("mirar")),)
            self.cerrar()
            self.estados.mkdir(parents=True, exist_ok=True)
            self._antes, self._empezo = (equipo.placa() or {}).get("vram_usada", 0), time.monotonic()
            self._con, self._formas, self.pesa = con, _formas(d, contexto, hilos, placa, con[5], self.estados), d["bytes"]
            self._siguiente("")
        while not self._listo:
            yield
            corrida = self._corrida
            if not corrida or self._con != con:
                raise Problema("se canceló mientras se abría")
            if corrida.esperar(0.1):
                self._siguiente(corrida.salida)
            elif self._contesta():
                self._listo, self.tardo = True, time.monotonic() - self._empezo
                self.ocupa = max(0, round(((equipo.placa() or {}).get("vram_usada", 0) - self._antes) * 2**30))
                self.comienzos.nuevo(marca(d))
            elif time.monotonic() - self._empezo > _PACIENCIA:
                self.cerrar()
                raise Problema("tardó demasiado en abrir")

    def _siguiente(self, salida):
        """Lo abre de la próxima forma. Si ya no quedan, cuenta qué pasó con la última."""
        forma = next(self._formas, None)
        if not forma:
            self.cerrar()
            raise Problema(_explicar(salida) if salida else "falta Ollama, que trae el programa que los abre")
        orden, variables = forma
        with socket.create_server(("127.0.0.1", 0)) as s:
            self._puerto = s.getsockname()[1]
        self._llave = secrets.token_hex(16)
        self._corrida = Corrida([*orden, "--port", str(self._puerto)], Path(orden[0]).parent, _entorno(variables) | {"LLAMA_API_KEY": self._llave})

    def _contesta(self):
        try:
            red.en_esta_pc(f"{self.url}/health", 2).close()
            return True
        except OSError:
            return False

    def cerrar(self):
        with self._candado:
            corrida, self._corrida, self._con, self._listo, self.ocupa = self._corrida, None, None, False, 0
        if corrida:
            corrida.cortar()

    def pedir(self, ruta, cuerpo=None, espera=60):
        pedido = urllib.request.Request(self.url + ruta, json.dumps(cuerpo).encode() if cuerpo is not None else None, self.cabeceras)
        with red.en_esta_pc(pedido, espera) as r:
            return json.loads(r.read())

    def escrito(self, cuerpo):
        """Un pedido para Ollama, tal como lo lee ese modelo."""
        return self.pedir("/apply-template", {"messages": _mensajes(cuerpo["messages"]), "tools": cuerpo["tools"], "chat_template_kwargs": _razona(cuerpo)})["prompt"]

    def ficha(self):
        """Qué sabe hacer el que está abierto, según lo que trae escrito, y cuánto puede recordar."""
        p, m = self.pedir("/props"), self.pedir("/v1/models")
        caps, plantilla = p.get("chat_template_caps") or {}, p.get("chat_template") or ""
        sabe = ["completion", *(["tools"] if caps.get("supports_tools") else []), *(["vision"] if (p.get("modalities") or {}).get("vision") else []),
                *(["thinking"] if re.search(r"enable_thinking|<think>|reasoning_effort", plantilla) else [])]
        return {"sabe": sabe, "contexto": ((m.get("data") or [{}])[0].get("meta") or {}).get("n_ctx_train", 0)}


class _Comienzos(servidor_modelo.Comienzos):
    """Lo que se lee igual en cada pedido, guardado en el disco: lo mismo que con Ollama, hablando directamente con el motor."""

    def _motor(self, ruta, cuerpo, espera=60):
        return self._servidor.pedir(ruta, cuerpo, espera)

    def _en_fichas(self, modelo, opciones, sistema, herramientas, dicho):
        texto = self._servidor.escrito({"messages": [{"role": "system", "content": sistema}, {"role": "user", "content": dicho}], "tools": herramientas})
        return self._motor("/tokenize", {"content": texto, "add_special": True, "parse_special": True})["tokens"]


directo = Directo()


# ---------- Hablarle como a Ollama ----------

_IMAGENES = {"/9j/": "jpeg", "iVBO": "png", "R0lG": "gif", "UklG": "webp"}


def _mensajes(de_ollama):
    """Los mismos mensajes. Acá cada resultado dice a qué llamada responde; en Ollama va por el orden."""
    salida, esperan, numero = [], [], 0
    for m in de_ollama:
        nuevo = {"role": m["role"], "content": m["content"]}
        if m.get("images"):
            nuevo["content"] = [*({"type": "image_url", "image_url": {"url": f"data:image/{_IMAGENES.get(x[:4], 'png')};base64,{x}"}} for x in m["images"]),
                                {"type": "text", "text": m["content"]}]
        if m.get("thinking"):
            nuevo["reasoning_content"] = m["thinking"]
        if m.get("tool_calls"):
            nuevo["tool_calls"] = []
            for f in (x["function"] for x in m["tool_calls"]):
                numero += 1
                esperan.append((f["name"], f"call_{numero}"))
                nuevo["tool_calls"].append({"id": f"call_{numero}", "type": "function",
                                            "function": {"name": f["name"], "arguments": json.dumps(f["arguments"], ensure_ascii=False)}})
        if m["role"] == "tool":
            cual = next((x for x in esperan if x[0] == m["tool_name"]), (m["tool_name"], f"call_{numero}"))
            esperan = [x for x in esperan if x != cual]
            nuevo |= {"name": cual[0], "tool_call_id": cual[1]}
        salida.append(nuevo)
    return salida


def _razona(cuerpo):
    return {"enable_thinking": bool(cuerpo.get("think"))}


class Traductor:
    """Le da a llama-server el pedido que entiende Ollama, y entrega lo que contesta como lo haría Ollama."""

    def __init__(self, cuerpo, motor):
        o = cuerpo["options"]
        self.cuerpo = {"stream": True, "cache_prompt": True, **{c: o[c] for c in ("temperature", "seed", "repeat_penalty") if c in o}}
        self._llamadas, self._cola, self._van = {}, "", 0
        if cuerpo.get("tools") and cuerpo.get("format"):  # las dos cosas a la vez, solo si se le da ya escrito
            self.ruta = "/completion"
            self.cuerpo |= {"prompt": motor.escrito(cuerpo), "json_schema": cuerpo["format"], "n_predict": o["num_predict"]}
            return
        self.ruta = "/v1/chat/completions"
        self.cuerpo |= {"messages": _mensajes(cuerpo["messages"]), "stream_options": {"include_usage": True}, "max_tokens": o["num_predict"],
                        "chat_template_kwargs": _razona(cuerpo)}
        if cuerpo.get("tools"):
            self.cuerpo |= {"tools": cuerpo["tools"], "parallel_tool_calls": True}
        if cuerpo.get("format"):
            self.cuerpo["response_format"] = {"type": "json_schema", "json_schema": {"name": "respuesta", "strict": True, "schema": cuerpo["format"]}}

    def leer(self, linea):
        """Lo que diría Ollama en lugar de esa línea. None si no dice nada."""
        clase, _, dato = linea.decode("utf-8", "replace").strip().partition(":")
        if clase not in ("data", "error") or dato.strip() == "[DONE]":
            return None
        d = json.loads(dato)
        if d.get("error") or clase == "error":
            error = d.get("error", d)
            return {"error": error.get("message") or json.dumps(error) if isinstance(error, dict) else str(error)}
        if self.ruta == "/completion" and not d.get("stop"):
            return {"message": {"content": d.get("content", "")}}
        if not d.get("choices"):  # lo último: cuánto leyó y escribió
            t, usado = d.get("timings") or {}, d.get("usage") or {"prompt_tokens": d.get("tokens_evaluated", 0), "completion_tokens": d.get("tokens_predicted", 0)}
            return {"done": True, "message": {}, "prompt_eval_count": usado["prompt_tokens"], "prompt_eval_duration": t.get("prompt_ms", 0) * 1e6,
                    "eval_count": usado["completion_tokens"], "eval_duration": t.get("predicted_ms", 0) * 1e6}
        x = d["choices"][0]
        delta = x.get("delta") or {}
        for parte in delta.get("tool_calls") or []:
            llamada, f = self._llamadas.setdefault(parte.get("index", 0), {"id": "", "function": {"name": "", "arguments": ""}}), parte.get("function") or {}
            llamada["id"] = parte.get("id") or llamada["id"]
            llamada["function"]["name"] += f.get("name") or ""
            llamada["function"]["arguments"] += f.get("arguments") or ""
        if self._repite(delta.get("content") or delta.get("reasoning_content") or ""):
            return {"error": "repeat limit"}
        m = {"content": delta.get("content") or "", "thinking": delta.get("reasoning_content") or ""}
        if x.get("finish_reason"):
            m["tool_calls"] = [self._llamadas[i] for i in sorted(self._llamadas)]
        return {"message": m}

    def _repite(self, trozo):
        """Ollama corta solo cuando el modelo se queda diciendo siempre lo mismo. Este motor no."""
        self._cola, self._van = (self._cola + trozo)[-600:], self._van + 1
        vuelta = self._van % 32 == 0 and re.search(r"(?s)(\S.{0,60}?)\1{7,}$", self._cola)
        return bool(vuelta) and len(vuelta[0]) > 280
