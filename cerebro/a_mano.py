"""Herramientas para los modelos que no aprendieron a usarlas.

Se les explica por escrito cuáles hay y cómo pedirlas, y se los obliga a contestar con una de dos formas: usar una, o hablarle al usuario.
"""

import json
import re

_HAY = """

Puedes actuar en la PC del usuario con estas herramientas:
"""
_COMO = """

Contesta siempre con un solo JSON, de una de estas dos formas:
{"herramienta": "nombre", "argumentos": {"dato": "valor"}} para usar una. Después te llega el resultado y sigues.
{"respuesta": "texto"} para hablarle al usuario, cuando no hace falta ninguna o ya tienes el resultado."""
_TIPOS = {"string": "texto", "integer": "entero", "number": "número", "boolean": "true o false", "array": "lista", "object": "objeto"}


def _tipo(x):
    return " | ".join(map(str, x["enum"])) if x.get("enum") else _TIPOS.get(x.get("type"), "texto")


def _firma(h):
    """«poner_volumen(porcentaje: entero): Cambia el volumen»"""
    datos, hacen_falta = h["parameters"].get("properties", {}), h["parameters"].get("required", ())
    return f"- {h['name']}({', '.join(n + ('' if n in hacen_falta else '?') + ': ' + _tipo(x) for n, x in datos.items())}): {h['description']}"


def _escrito(**datos):
    return json.dumps(datos, ensure_ascii=False)


def _forma(**datos):
    return {"type": "object", "properties": datos, "required": list(datos)}


def _datos(parametros):
    """Los argumentos de una herramienta, sin las explicaciones: con eso ya no puede escribir uno que no existe."""
    return {**parametros, "properties": {n: {c: v for c, v in x.items() if c != "description"} for n, x in parametros.get("properties", {}).items()}}


def hace_falta(cuerpo):
    """Si en ese pedido hay herramientas, para usar o ya usadas."""
    return bool(cuerpo.get("tools")) or any(m["role"] == "tool" or m.get("tool_calls") for m in cuerpo["messages"])


def explicar(cuerpo):
    """El mismo pedido, sin las herramientas que ese modelo no entiende, y con qué leer lo que conteste. None si contesta como siempre."""
    herramientas, mensajes = [x["function"] for x in cuerpo.get("tools", ())], []
    elige = bool(herramientas) and not cuerpo.get("format")  # si ya tiene que contestar con una forma, solo las conoce
    for m in cuerpo["messages"]:
        rol, texto = m["role"], m["content"]
        if rol == "system" and herramientas:
            texto += _HAY + "\n".join(map(_firma, herramientas)) + _COMO * elige
        elif rol == "tool":
            rol, texto = "user", f"Resultado de {m['tool_name']}:\n{texto}"
        elif rol == "assistant":
            usos = [_escrito(herramienta=x["function"]["name"], argumentos=x["function"]["arguments"]) for x in m.get("tool_calls", ())]
            texto = "\n".join(usos) or (_escrito(respuesta=texto) if elige else texto)
        if mensajes and mensajes[-1]["role"] == rol:  # muchos de estos modelos solo entienden que hable uno y después el otro
            mensajes[-1]["content"] += "\n\n" + texto
        else:
            mensajes.append({"role": rol, "content": texto})
        if m.get("images"):
            mensajes[-1]["images"] = [*mensajes[-1].get("images", ()), *m["images"]]
    nuevo = {**{c: v for c, v in cuerpo.items() if c != "tools"}, "messages": mensajes}
    if not elige:
        return nuevo, None
    nuevo["format"] = {"anyOf": [_forma(respuesta={"type": "string"}), *(_forma(herramienta={"const": h["name"]}, argumentos=_datos(h["parameters"])) for h in herramientas)]}
    return nuevo, Lector()


class Lector:
    """Entiende lo que va escribiendo: si le habla al usuario, se puede mostrar a medida que llega."""

    def __init__(self):
        self._crudo, self.dicho = "", ""

    def mas(self, trozo):
        """Lo nuevo que le dice al usuario."""
        self._crudo += trozo
        empieza = re.match(r'\s*\{\s*"respuesta"\s*:\s*"', self._crudo)
        if not empieza:
            return ""
        escrito = re.match(r'(?:[^"\\]|\\u[0-9a-fA-F]{4}|\\[^u])*', self._crudo[empieza.end():])[0]
        texto = json.loads(f'"{escrito}"', strict=False)
        if texto and "\ud800" <= texto[-1] <= "\udbff":  # falta la otra mitad de un emoji
            texto = texto[:-1]
        nuevo, self.dicho = texto[len(self.dicho):], texto
        return nuevo

    def llamada(self):
        """La herramienta que pidió, como la escribe Ollama, o None si le habló al usuario. ValueError si no se entiende."""
        if self.dicho:
            return None  # aunque se haya cortado antes de cerrar las llaves
        d = json.loads(self._crudo, strict=False)
        if "respuesta" in d:
            return None
        if not isinstance(d.get("argumentos"), dict) or not d.get("herramienta"):
            raise ValueError("no es ninguna de las dos formas")
        return {"function": {"name": d["herramienta"], "arguments": d["argumentos"]}}
