"""El internet del laboratorio: solo existen las páginas de cada caso, siempre iguales. Nada sale de la PC."""

import json
import re
import socket
from email.message import Message
from urllib.parse import parse_qs, urlsplit

import red
from memoria import normal
from web.buscadores import Hallazgo

_HTML = ('<!doctype html><html lang="es"><head><title>{titulo}</title><meta property="article:modified_time" content="{fecha}"></head>'
         '<body><article><h1>{titulo}</h1>{cuerpo}</article></body></html>')


def _raices(texto):
    return {p[:5] for p in re.findall(r"\w{3,}", normal(texto))}


class Internet:
    def __init__(self):
        self.paginas = {}     # dirección: (título, fecha, texto)
        self.pedidos = []     # direcciones que se leyeron
        self.consultas = []   # lo que se buscó
        self.fallan = 0       # cuántas conexiones más se van a cortar; -1 es sin internet
        self.grados = 21
        self.lugares = {}     # nombre de una ciudad: las que se llaman así

    def publicar(self, *paginas):
        for url, titulo, fecha, texto in paginas:
            self.paginas[url] = titulo, fecha, texto

    def cambios(self):
        return [(red, {"_una_vez": self._una_vez, "hay_internet": lambda: self.fallan >= 0})]

    def _una_vez(self, url, cabeceras, datos, espera, maximo, publica):
        """Ocupa el lugar de un intento de conexión: los reintentos y las explicaciones de red.traer son los de verdad."""
        self.pedidos.append(url)
        if self.fallan < 0:
            raise socket.gaierror(11001, "getaddrinfo failed")
        if self.fallan:
            self.fallan -= 1
            raise ConnectionResetError(10054, "se cortó")
        lugar, tipo = urlsplit(url), "application/json"
        if lugar.hostname == "geocoding-api.open-meteo.com":
            nombre = parse_qs(lugar.query)["name"][0]
            cuerpo = json.dumps({"results": self.lugares.get(normal(nombre)) or [
                {"name": nombre, "admin1": "Santa Fe", "country": "Argentina", "latitude": -32.9, "longitude": -60.6}]})
        elif lugar.hostname == "api.open-meteo.com":
            cuerpo = json.dumps({
                "current": {"temperature_2m": self.grados, "apparent_temperature": self.grados + 1, "relative_humidity_2m": 60, "wind_speed_10m": 12,
                            "weather_code": 2},
                "daily": {"temperature_2m_max": [26, 24, 19], "temperature_2m_min": [15, 14, 12], "precipitation_probability_max": [10, 85, 40],
                          "weather_code": [2, 63, 3]}})
        elif url.rstrip("/") in self.paginas:
            titulo, fecha, texto = self.paginas[url.rstrip("/")]
            partes = "".join(f"<h2>{l[3:]}</h2>" if l.startswith("## ") else f"<p>{l}</p>" for l in texto.split("\n") if l)
            cuerpo, tipo = _HTML.format(titulo=titulo, fecha=fecha, cuerpo=partes), "text/html"
        else:
            raise red.SinRed(f"{lugar.hostname} dice que esa página no existe", 404)
        m = Message()
        m["Content-Type"] = f"{tipo}; charset=utf-8"
        return m, cuerpo.encode(), url

    def buscar(self, consulta, donde="general", cuantos=8, trabajo=None):
        """Ocupa el lugar del buscador: encuentra según las palabras, así que una mala búsqueda no encuentra nada."""
        self.consultas.append(consulta)
        if self.fallan < 0:
            raise red.SinRed("no hay conexión a internet")
        if donde in ("wikipedia", "github"):
            return []
        buscadas, hallados = _raices(consulta), []
        for url, (titulo, fecha, texto) in self.paginas.items():
            if ("youtube.com/watch" in url) != (donde == "videos"):
                continue
            puntos = 2 * len(buscadas & _raices(titulo)) + len(buscadas & _raices(texto))
            if puntos >= min(3, 2 * len(buscadas)) > 0:  # con una sola palabra, alcanza con que esté en el título
                hallados.append((puntos, Hallazgo(titulo, url, " ".join(texto.replace("#", "").split())[:220], fecha)))
        return [h for _, h in sorted(hallados, key=lambda x: -x[0])][:cuantos]
