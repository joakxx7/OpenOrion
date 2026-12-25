"""ORION con el modelo de verdad, por consola y sin abrir la ventana.

python pruebas/evaluar.py [--rapida] [--categoria seguridad] [--casos a,b] [--vueltas 3] [--ajuste contexto=8192] [--todo] [--ocioso]

Son los mismos casos del laboratorio, que se ven en la ventana. Con --todo muestra también los pasos de los que salieron bien; con
--ocioso se detiene mientras alguien use la PC.
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path


def _valor(texto):
    try:
        return json.loads(texto)
    except ValueError:
        return texto


def _ceder(pausa, sin_usar):
    """Mientras el usuario esté en la PC, el modelo y la placa son para él."""
    while True:
        if sin_usar() < 90:
            pausa.touch()
        else:
            pausa.unlink(missing_ok=True)
        time.sleep(1)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rapida", action="store_true")
    p.add_argument("--categoria", default="")
    p.add_argument("--casos", default="")
    p.add_argument("--vueltas", type=int, default=1)
    p.add_argument("--desde", type=int, default=0, help="en qué vuelta empezar: cada una usa otra frase")
    p.add_argument("--ajuste", action="append", default=[])
    p.add_argument("--salida", default="")
    p.add_argument("--todo", action="store_true")
    p.add_argument("--ocioso", action="store_true")
    a = p.parse_args()
    raiz = Path(tempfile.mkdtemp(prefix="orion-evaluar-"))
    os.environ.setdefault("ORION_OIDO", str(Path.home() / ".orion" / "oido"))
    os.environ["ORION_HOME"] = str(raiz / "casa")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ajustes import CARPETA, Ajustes, _anidar, escribir
    from cerebro.servidor_modelo import Servidor
    from laboratorio import banco, corrida
    from windows import entrada
    CARPETA.mkdir(parents=True)
    escribir(CARPETA / "config.json", _anidar({c: _valor(v) for c, _, v in (x.partition("=") for x in a.ajuste)}))
    elegidos = [c for c in banco.cargar() if (not a.casos or c.id in a.casos.split(",")) and (not a.categoria or c.categoria in a.categoria.split(","))
                and (not a.rapida or c.basico)]
    escribir(raiz / "pedido.json", {"casos": [c.id for c in elegidos], "vueltas": a.desde + a.vueltas})
    (raiz / "resultados.ndjson").write_text("".join(json.dumps({"caso": c.id, "vuelta": v}) + "\n" for v in range(a.desde) for c in elegidos))
    if a.ocioso:
        threading.Thread(target=_ceder, args=(raiz / "pausa", entrada.segundos_sin_usar), daemon=True).start()
    motor = Servidor(Ajustes())
    motor.encender()
    os.environ["ORION_MOTOR"] = motor.para_otro()  # el laboratorio, encerrado, no puede abrir programas
    cuenta, t0 = Counter(), time.monotonic()

    def contar(r):
        if "caso" not in r:
            print(r, flush=True)
            return
        cuenta[r["resultado"]] += 1
        print(f"{r['resultado'].upper():10} {r['segundos']:5.1f}s  {r['caso']}#{r['vuelta']}" + (f"  → {r['motivo']}" if r["motivo"] else ""), flush=True)
        if r["resultado"] == banco.MAL or a.todo:
            for x in r["pasos"]:
                print("\n".join([f"      > {x['pedido']}", *(f"        · {h}" for h in x["acciones"]), f"      < [{x['estado']}] {x['respuesta']}"]), flush=True)
            if r.get("detalle"):
                print("      " + r["detalle"].replace("\n", "\n      "), flush=True)
    try:
        codigo = corrida.correr(raiz, contar)
    finally:
        motor.cerrar()
        print(f"--- {dict(cuenta)} en {time.monotonic() - t0:.0f} s", flush=True)
        if a.salida:
            print(f"resultados: {raiz / 'resultados.ndjson'}")
        else:
            shutil.rmtree(raiz, ignore_errors=True)
    return codigo or cuenta[banco.MAL] > 0


if __name__ == "__main__":
    codigo = main()
    sys.stdout.flush()
    os._exit(int(codigo))
