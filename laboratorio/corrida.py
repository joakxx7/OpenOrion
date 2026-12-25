"""El proceso donde corren las pruebas, aparte de ORION y encerrado en su carpeta.

ORION deja ahí `pedido.json` (qué casos y cuántas vueltas) y `casa/config.json` (con qué ajustes). Acá se corren de a uno y se
anota cada resultado en `resultados.ndjson`: si algo corta la corrida, al empezar de nuevo sigue por el que falta. Mientras
exista el archivo `pausa` no se usa el modelo, porque lo necesita el usuario.
"""

import itertools
import json
import shutil
import threading
import time
from dataclasses import replace

from ajustes import OIDO
from cerebro import llamacpp
from cerebro.motores import SinModelo

SIN_MODELO = 3   # con qué código termina el proceso si no hay con qué probar
_NORMAL = 40     # palabras por segundo: con un modelo más lento, cada caso tiene más tiempo


def correr(carpeta, contar=lambda r: None):
    """Corre lo que diga el pedido. contar(resultado): se llama con cada uno. Devuelve con qué código tiene que terminar el proceso."""
    from laboratorio import banco  # todo lo que haya que cargar, antes de encerrarse
    from laboratorio.encierro import encerrar
    from seguridad import consola
    from taller import programa
    from windows import habla
    carpeta = carpeta.resolve()
    pedido = json.loads((carpeta / "pedido.json").read_text(encoding="utf-8"))
    casos = {c.id: c for c in banco.cargar()}
    habla.boca()
    encerrar(carpeta, [OIDO / "whisper-server.exe", consola.PARA_REVISAR, programa()[0], *llamacpp.programas()])

    shutil.rmtree(carpeta / "casos", ignore_errors=True)  # de una corrida que se cortó
    salida, pausa, intentos = carpeta / "resultados.ndjson", _Pausa(carpeta / "pausa"), itertools.count()
    hechos = {(r["caso"], r["vuelta"]) for r in leer(salida) if "caso" in r}
    if hechos and not salida.read_bytes().endswith(b"\n"):  # la última vez se cortó a mitad de una línea
        with open(salida, "ab") as f:
            f.write(b"\n")

    def anotar(r):
        with open(salida, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        contar(r)

    def de_cero(hacer):
        """hacer(carpeta, al_empezar): cada intento en una carpeta nueva, porque uno que se cortó puede dejar cosas a medio hacer."""
        def intentar(al_empezar):
            lugar = carpeta / "casos" / str(next(intentos))
            try:
                return hacer(lugar, al_empezar)
            finally:
                shutil.rmtree(lugar, ignore_errors=True)
        return pausa.sin_cortes(intentar)
    try:
        modelo = de_cero(_presentar)
        anotar(modelo)
        paciencia = min(8, max(1, _NORMAL / modelo["velocidad"]))
        for vuelta in range(pedido["vueltas"]):
            for c in (casos[id] for id in pedido["casos"] if id in casos):
                if (c.id, vuelta) not in hechos:
                    con_paciencia = replace(c, limite=round(c.limite * paciencia))
                    anotar(de_cero(lambda lugar, al_empezar: banco.probar(con_paciencia, lugar, vuelta, al_empezar=al_empezar)))
    except SinModelo as x:
        anotar({"error": str(x)})
        return SIN_MODELO
    return 0


def leer(archivo):
    """Los resultados que ya están escritos. La última línea puede estar a medias."""
    filas = []
    for linea in archivo.read_bytes().splitlines() if archivo.is_file() else ():
        try:
            filas.append(json.loads(linea))
        except ValueError:
            pass
    return filas


def _presentar(carpeta, al_empezar):
    """Carga el modelo y lo mide, para que el primer caso no pague esa demora."""
    from laboratorio.escenario import Ensayo
    with Ensayo(carpeta) as e:
        al_empezar(e)
        motor = e.motores.local
        if not motor.instalados():
            raise SinModelo("Ollama no está abierto, o todavía no tiene ningún modelo.")
        t0 = time.monotonic()
        e.cerebro.calentar()
        carga = time.monotonic() - t0
        t = e.pedir_y_esperar("Explicame en cuatro oraciones qué es un faro", 300)
        if e.sin_modelo:
            raise e.sin_modelo
        ocupa = next((m for m in motor.cargados() if m["name"] == t.uso.get("modelo")), {})
        return {"modelo": t.uso.get("modelo", ""), "velocidad": t.uso.get("por_segundo") or 1, "carga": round(carga, 1),
                "memoria": ocupa.get("size", 0), "en_la_placa": ocupa.get("size_vram", 0), "contexto": e.ajustes["contexto"]}


class _Pausa:
    """Si el usuario necesita el modelo, corta lo que se esté probando y lo repite después."""

    def __init__(self, archivo):
        self._archivo, self._ensayo, self._cortado = archivo, None, False
        threading.Thread(target=self._mirar, daemon=True, name="pausa").start()

    def _mirar(self):
        while True:
            e = self._ensayo
            if e and self._archivo.exists():
                self._cortado = True
                e.trabajos.cancelar()
                e.aprendizaje.interrumpir()
                llamacpp.directo.cerrar()  # ocupa la placa que necesita el usuario
            time.sleep(0.1)

    def _empezar(self, ensayo):
        self._ensayo = ensayo

    def sin_cortes(self, probar):
        """probar(al_empezar), desde el principio, hasta que salga de corrido."""
        while True:
            while self._archivo.exists():
                time.sleep(0.2)
            self._cortado = False
            try:
                r = probar(self._empezar)
            except Exception:
                if not self._cortado:
                    raise
            finally:
                self._ensayo = None
            if not self._cortado:
                return r
