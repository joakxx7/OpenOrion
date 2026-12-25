"""Mide cuánto usa ORION de verdad: quieto, con el modelo cargado, respondiendo y en modo gaming."""

import threading
import time

from cerebro.motores import Mensaje, Pedido
from cerebro.trabajos import Trabajo
from windows import equipo

_PREGUNTA = "Explica en un párrafo largo cómo se forma una tormenta."


def _muestrear(segundos, trabajo, mientras=None):
    """Promedios de un rato. mientras: algo que tiene que estar pasando a la vez."""
    listo = threading.Event()
    if mientras:
        threading.Thread(target=lambda: (mientras(), listo.set()), daemon=True).start()
    equipo.estado()
    muestras, limite = [], time.monotonic() + segundos
    while time.monotonic() < limite and not listo.is_set():
        trabajo.dormir(0.5)
        muestras.append(equipo.estado())
    if mientras:
        listo.wait(60)

    def media(leer):
        valores = [v for v in map(leer, muestras) if v is not None]
        return round(sum(valores) / len(valores), 1) if valores else None

    def placa(cual):
        return lambda e: e["gpu"][cual] if e["gpu"] else None
    return {"cpu": media(lambda e: e["cpu"]["uso"]), "ram": media(lambda e: e["ram"]["usada"]), "gpu": media(placa("uso")),
            "vram": media(placa("vram_usada")), "vatios": media(placa("vatios")), "grados": media(placa("temperatura"))}


def medir(motor, trabajo, avisar):
    """Tarda menos de un minuto. Deja el motor como estaba."""
    antes = motor.reducido, motor.suspendido
    filas = []

    def etapa(nombre, segundos, mientras=None):
        trabajo.comprobar()
        avisar({"tipo": "impacto", "etapa": nombre, "filas": list(filas)})
        filas.append({"etapa": nombre, **_muestrear(segundos, trabajo, mientras)})

    def responder():
        motor.responder(Pedido("Responde en español.", [Mensaje("usuario", _PREGUNTA)], trabajo, maximo=350))
        filas_extra.append(motor.ultimo_uso["por_segundo"])
    filas_extra = []
    try:
        motor.suspendido = motor.reducido = False
        motor.soltar()
        trabajo.dormir(2)
        etapa("Sin el modelo cargado", 5)
        motor.calentar()
        etapa("Modelo cargado, sin usarlo", 5)
        etapa("Respondiendo", 30, responder)
        filas[-1]["por_segundo"] = filas_extra.pop()
        motor.soltar()
        motor.reducido = True
        try:
            motor.modelo()
            motor.calentar()
            etapa("Respondiendo en modo gaming", 30, responder)
            filas[-1]["por_segundo"] = filas_extra.pop()
        except Exception as e:  # falta el modelo chico
            filas.append({"etapa": "Respondiendo en modo gaming", "nota": str(e)})
    finally:
        motor.reducido, motor.suspendido = antes
        motor.soltar()
    avisar({"tipo": "impacto", "etapa": "", "filas": filas})
    return filas