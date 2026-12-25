"""Cuánto usa la PC el usuario, y pausas guiadas para aflojar."""

from datetime import date, timedelta

from cerebro.bienestar import en_horas
from herramientas.base import Resultado, entero, herramienta, servicios, texto, trabajo

EJERCICIOS = {"respirar": "Vamos. Sigue al orbe: cuando crece, toma aire; cuando se achica, suéltalo despacio.",
              "estirar": "Vamos con una pausa para estirar. Te voy diciendo cada movimiento.", "vista": "Vamos a descansar la vista un momento. Te voy diciendo qué hacer."}


@herramienta("Mirando cuánto usaste la PC", "Cuánto tiempo estuvo el usuario frente a la PC y con qué programas.", "informacion", lee=True,
             periodo=texto("De cuándo", ["hoy", "ayer", "semana"]))
def ver_tiempo_de_pantalla(periodo):
    b, hoy = servicios.bienestar, date.today()
    if not servicios.ajustes["bienestar.tiempo"]:
        return "No lo estoy anotando: está apagado en Equipo, en la pestaña Tiempo"
    desde, hasta = {"hoy": (hoy, hoy), "ayer": (hoy - timedelta(days=1),) * 2, "semana": (hoy - timedelta(days=6), hoy)}[periodo]
    programas, total = b.programas(desde, hasta), sum(s for d, s in b.dias(7) if desde <= d <= hasta)
    if not total:
        return f"No tengo nada anotado de {'esta semana' if periodo == 'semana' else periodo}. Empiezo a contar cuando ORION está abierto"
    partes = [f"{'En los últimos siete días' if periodo == 'semana' else periodo.capitalize()}: {en_horas(total)}"]
    if periodo == "semana":
        con_algo = [s for _, s in b.dias(7) if s]
        partes.append(f"Promedio por día de uso: {en_horas(sum(con_algo) / len(con_algo))}")
    if periodo == "hoy" and b.seguido >= 60:
        partes.append(f"Sin parar ahora: {en_horas(b.seguido)}")
    return "\n".join([*partes, "Lo que más usó: " + "; ".join(f"{p}, {en_horas(s)}" for p, s in programas if s >= 60)])


@herramienta("Preparando una pausa",
             "Guía una pausa en la ventana de ORION, con el orbe y la voz: respirar para relajarse, estirar el cuerpo o descansar la vista. Úsala si la pide, o si el usuario "
             "dice que está estresado, nervioso, agotado o con la vista cansada.", "informacion",
             ejercicio=texto("Cuál", list(EJERCICIOS)), minutos=entero("Cuántos minutos, si lo dijo", 1, 10, opcional=True))
def ejercicio_de_pausa(ejercicio, minutos=1):
    trabajo().emitir("ejercicio", ejercicio=ejercicio, minutos=minutos)
    return Resultado("La pausa guiada empezó en la ventana de ORION", True, dicho=EJERCICIOS[ejercicio])
