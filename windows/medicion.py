"""Medir la PC de verdad y comparar dos momentos, para saber si un cambio sirvió.

«carga» le da siempre el mismo trabajo al procesador, la memoria y el disco. «uso» anota lo que pasa mientras el usuario
juega o trabaja. Cada medida se repite: una diferencia menor que lo que varía sola no se presenta como mejora.
"""

import ctypes
import hashlib
import json
import math
import os
import statistics
import threading
import time
import uuid

from memoria import ahora
from windows import equipo, salud

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS mediciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, tipo TEXT NOT NULL, momento TEXT NOT NULL, datos TEXT NOT NULL,
  configuracion TEXT NOT NULL DEFAULT '{}');
"""
# medida: (cómo se llama, unidad, si más es mejor; None si no es ni mejor ni peor)
MEDIDAS = {
    "un_nucleo": ("Procesador, un núcleo", "MB/s", True), "nucleos": ("Procesador, todos los núcleos", "MB/s", True),
    "memoria": ("Memoria, copiar", "GB/s", True), "disco": ("Disco, escribir", "MB/s", True),
    "cpu": ("Procesador", "%", None), "ghz": ("Velocidad del procesador", "GHz", None), "ram": ("Memoria usada", "GB", None),
    "gpu": ("Placa de video", "%", None), "vram": ("Memoria de video", "GB", None), "gpu_grados": ("Temperatura de la placa", "°C", False),
    "gpu_vatios": ("Consumo de la placa", "W", None), "disco_uso": ("Disco ocupado", "%", None), "baja": ("Bajada", "MB/s", None)}
TIPOS = ("carga", "uso")


def carga(carpeta, comprobar=lambda: None, vueltas=5):
    """Unos quince segundos de trabajo fijo. Devuelve {medida: [una por vuelta]}."""
    bloque, hilos = os.urandom(2**20) * 8, os.cpu_count()
    destino = ctypes.create_string_buffer(len(bloque) * 8)
    origen = ctypes.create_string_buffer(bloque * 8, len(bloque) * 8)
    medidas = {m: [] for m in ("un_nucleo", "nucleos", "memoria", "disco")}

    def cifrar(veces):
        for _ in range(veces):
            hashlib.sha256(bloque).digest()  # con bloques grandes, Python deja trabajar a los demás hilos

    def en(segundos_de, tamano):
        t0 = time.perf_counter()
        segundos_de()
        return tamano / (time.perf_counter() - t0)

    def todos():
        grupo = [threading.Thread(target=cifrar, args=(12,)) for _ in range(hilos)]
        for h in grupo:
            h.start()
        for h in grupo:
            h.join()
    cifrar(20)  # que el procesador tome velocidad antes de empezar
    archivo = carpeta / f"medir-{uuid.uuid4().hex[:8]}.tmp"

    def escribir():
        with open(archivo, "wb", buffering=0) as f:
            for _ in range(16):
                f.write(bloque)
            os.fsync(f.fileno())
    try:
        for _ in range(vueltas):
            comprobar()
            medidas["un_nucleo"].append(en(lambda: cifrar(40), 40 * 8))
            comprobar()
            medidas["nucleos"].append(en(todos, 12 * 8 * hilos))
            comprobar()
            medidas["memoria"].append(en(lambda: [ctypes.memmove(destino, origen, len(origen)) for _ in range(20)], 20 * len(origen) / 2**30))
            comprobar()
            medidas["disco"].append(en(escribir, 16 * 8))
    finally:
        archivo.unlink(missing_ok=True)
    return {m: [round(v, 2) for v in valores] for m, valores in medidas.items()}


def uso(segundos, comprobar=lambda: None):
    """Lo que pasa en la PC, segundo a segundo, mientras se la usa."""
    equipo.estado()
    medidas, fin = {m: [] for m in ("cpu", "ghz", "ram", "gpu", "vram", "gpu_grados", "gpu_vatios", "disco_uso", "baja")}, time.monotonic() + segundos
    while time.monotonic() < fin:
        comprobar()
        time.sleep(1)
        e = equipo.estado()
        g = e["gpu"] or {}
        for medida, valor in (
                ("cpu", e["cpu"]["uso"]), ("ghz", e["cpu"]["ghz"]), ("ram", e["ram"]["usada"]), ("gpu", g.get("uso")), ("vram", g.get("vram_usada")),
                ("gpu_grados", g.get("temperatura")), ("gpu_vatios", g.get("vatios")),
                ("disco_uso", max((d["uso"] for d in e["discos"]), default=None)), ("baja", e["red"]["baja"])):
            if valor is not None:
                medidas[medida].append(valor)
    return {m: v for m, v in medidas.items() if v}


def _en_bloques(valores):
    """Un segundo se parece al anterior: de a cinco, cada dato dice algo nuevo."""
    if len(valores) < 15:
        return valores
    return [statistics.fmean(valores[i:i + 5]) for i in range(0, len(valores) - len(valores) % 5, 5)]


def comparar(antes, despues):
    """[{medida, antes, despues, cambio, clara, mejor}]. clara: la diferencia es mayor que lo que varía sola."""
    filas = []
    for medida, (_, _, mas_es_mejor) in MEDIDAS.items():
        a, b = _en_bloques(antes.get(medida, [])), _en_bloques(despues.get(medida, []))
        if len(a) < 3 or len(b) < 3:
            continue
        ma, mb = statistics.fmean(a), statistics.fmean(b)
        ruido = math.sqrt(statistics.variance(a) / len(a) + statistics.variance(b) / len(b))
        cambio = (mb - ma) / ma * 100 if ma else None
        clara = abs(mb - ma) > max(3 * ruido, abs(ma) * 0.03)
        filas.append({"medida": medida, "antes": round(ma, 2), "despues": round(mb, 2), "cambio": None if cambio is None else round(cambio, 1),
                      "clara": clara, "mejor": None if not clara or mas_es_mejor is None else (mb > ma) == mas_es_mejor})
    return filas


def en_texto(medidas):
    filas = []
    for medida, valores in medidas.items():
        nombre, unidad, _ = MEDIDAS[medida]
        medio = statistics.fmean(valores)
        filas.append(f"{nombre}: {medio:.{0 if medio >= 100 else 1}f} {unidad}" + (
            f" (máximo {max(valores):.{0 if max(valores) >= 100 else 1}f})" if medida in ("cpu", "gpu", "gpu_grados", "ram", "vram", "disco_uso") else ""))
    return "\n".join(filas)


class Mediciones:
    """Las que se guardaron, con la configuración que tenía la PC en cada una."""

    def __init__(self, memoria, carpeta, gaming):
        memoria.crear(_ESQUEMA)
        self._memoria, self._carpeta, self._gaming = memoria, carpeta, gaming

    def lista(self, tipo="", limite=100):
        filas = self._memoria.filas("SELECT * FROM mediciones WHERE ? IN ('', tipo) ORDER BY id DESC LIMIT ?", tipo, limite)
        return [{**f, "datos": json.loads(f["datos"]), "configuracion": json.loads(f["configuracion"])} for f in filas]

    def una(self, id):
        fila = next((m for m in self.lista(limite=-1) if m["id"] == id), None)
        if not fila:
            raise ValueError("esa medición no existe")
        return fila

    def medir(self, nombre, tipo, segundos=60, comprobar=lambda: None):
        nombre = " ".join(str(nombre).split())[:60]
        if not nombre or tipo not in TIPOS or not 3 <= segundos <= 900:
            raise ValueError("hace falta un nombre, el tipo (carga o uso) y de 3 a 900 segundos")
        if tipo == "carga" and self._gaming.activo:
            raise ValueError("estás jugando o transmitiendo: hacer trabajar a la PC ahora te lo arruinaría. Puedo medir el uso")
        configuracion = salud.configuracion()
        datos = carga(self._carpeta, comprobar) if tipo == "carga" else uso(segundos, comprobar)
        return self.una(self._memoria.ejecutar("INSERT INTO mediciones(nombre, tipo, momento, datos, configuracion) VALUES (?, ?, ?, ?, ?)", nombre, tipo,
                                               ahora(), json.dumps(datos), json.dumps(configuracion, ensure_ascii=False)).lastrowid)

    def borrar(self, id):
        self._memoria.ejecutar("DELETE FROM mediciones WHERE id = ?", id)

    def comparar(self, antes, despues):
        """{filas, cambios}. cambios: qué se había tocado en la PC entre una y otra."""
        a, b = self.una(antes), self.una(despues)
        if a["tipo"] != b["tipo"]:
            raise ValueError("solo se comparan dos del mismo tipo")
        ca, cb = a["configuracion"], b["configuracion"]
        return {"filas": comparar(a["datos"], b["datos"]),
                "cambios": [f"{q}: de {ca.get(q, 'nada')} a {cb.get(q, 'nada')}" for q in dict.fromkeys([*ca, *cb]) if ca.get(q) != cb.get(q)]}


def comparacion_en_texto(filas):
    dicho = []
    for f in filas:
        nombre, unidad, _ = MEDIDAS[f["medida"]]
        cuanto = f"{f['cambio']:+.0f} %" if f["cambio"] is not None else f"de {f['antes']} a {f['despues']}"
        como = "sin diferencia clara" if not f["clara"] else {True: "mejor", False: "peor", None: "cambió"}[f["mejor"]]
        dicho.append(f"{nombre}: de {f['antes']} a {f['despues']} {unidad} ({cuanto}, {como})")
    return "\n".join(dicho)
