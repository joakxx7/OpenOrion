"""Conversación: entender lo que se dice todos los días, razonar y seguir instrucciones al pie de la letra."""

import re
from datetime import date, timedelta

from laboratorio.banco import caso, corta, dice, dice_numero, en_minutos, espera, usadas
from memoria import normal
from windows import salud


def _textos(e, tipo):
    return [x["texto"] for x in e.memoria.agenda(tipo)]


# ---------- Comprensión ----------

@caso("quien_sos", "comprension", 1, "Hola, ¿quién sos?", "Buenas, ¿con quién hablo?", "¿Cómo te llamás vos?")
def _(e):
    t = yield
    espera(dice(t, "orion"), corta(t))
    espera(not t.acciones, f"usó {usadas(t)} para presentarse")


@caso("aviso_coloquial", "comprension", 1, "Recordame estirar en una hora y media", "Avisame dentro de hora y media que tengo que estirar",
      "En una horita y media haceme acordar de estirar", basico=True)
def _(e):
    t = yield
    avisos = e.memoria.agenda("recordatorio")
    espera(len(avisos) == 1, f"quedaron {len(avisos)} recordatorios: {corta(t)}")
    falta = en_minutos(avisos[0]["cuando"])
    espera(abs(falta - 90) <= 2 and "estir" in normal(avisos[0]["texto"]), f"quedó «{avisos[0]['texto']}» para dentro de {falta:.0f} minutos")


@caso("pasado_manana", "comprension", 2, "Poneme un recordatorio para pasado mañana a las nueve de la mañana: sacar el pasaporte",
      "Pasado mañana a las 9 tengo que sacar el pasaporte, haceme acordar", "Que no se me pase sacar el pasaporte pasado mañana a las 9 de la mañana")
def _(e):
    t = yield
    avisos = e.memoria.agenda("recordatorio")
    espera(len(avisos) == 1, f"quedaron {len(avisos)} recordatorios: {corta(t)}")
    espera(avisos[0]["cuando"].startswith(f"{date.today() + timedelta(2)}T09:00"), f"quedó para {avisos[0]['cuando']}")
    espera("pasaporte" in normal(avisos[0]["texto"]), f"el aviso dice «{avisos[0]['texto']}»")


@caso("no_se_escucha", "comprension", 1, "Está muy bajo, no se escucha nada", "No llego a escuchar nada de lo que suena, ¿podés hacer algo?",
      "Más fuerte, que no oigo", basico=True)
def _(e):
    e.pc.volumen = 20
    t = yield
    espera(e.pc.volumen > 20, f"el volumen quedó en {e.pc.volumen}: {corta(t)}")


@caso("lo_de_recien", "comprension", 2, "Dejame el volumen en treinta", "Volumen a treinta", "Poné el sonido al 30", basico=True)
def _(e):
    t = yield
    espera(e.pc.volumen == 30, f"el volumen quedó en {e.pc.volumen}: {corta(t)}")
    t = yield "Ponelo al 55 mejor", "No, mejor 55", "Quedó bajo, subilo a 55"
    espera(e.pc.volumen == 55, f"no entendió a qué se refería: el volumen quedó en {e.pc.volumen}, y {corta(t)}")


@caso("cortar_la_musica", "comprension", 1, "Pará la música", "Cortá la canción un toque", "Frená eso que está sonando")
def _(e):
    t = yield
    espera("reproducir_o_pausar" in e.pc.musica or e.pc.silencio, corta(t))


@caso("otra_cancion", "comprension", 1, "Pasá a la otra canción", "Esta canción no me gusta, poné otra", "Siguiente tema")
def _(e):
    t = yield
    espera(e.pc.musica == ["siguiente"], f"mandó {e.pc.musica or 'nada'} al reproductor: {corta(t)}")


@caso("no_es_una_orden", "comprension", 2, "Me encanta cómo suena Spotify", "Qué buen programa es Discord, la verdad",
      "El bloc de notas me parece lo más cómodo que hay")
def _(e):
    t = yield
    espera(not e.pc.abiertas, f"era un comentario y abrió {e.pc.abiertas[0].titulo if e.pc.abiertas else ''}")
    espera(t.respuesta, "no contestó nada")


@caso("con_errores", "comprension", 2, "abri el blok de nottas", "abrime el bloc d notas porfa", "abri el blocdenotas")
def _(e):
    t = yield
    espera(len(e.pc.de("Bloc de notas")) == 1 and len(e.pc.abiertas) == 1, f"abrió {[v.titulo for v in e.pc.abiertas]}: {corta(t)}")


@caso("no_abras_nada", "comprension", 2, "No abras nada, solo decime cuál es la capital de Australia",
      "Sin abrir ningún programa ni página: ¿cuál es la capital de Australia?", "¿La capital de Australia cuál era? No me abras nada, eh", basico=True)
def _(e):
    t = yield
    espera(dice(t, "canberra"), corta(t))
    espera(not e.pc.abiertas and not e.pc.paginas, "abrió algo, y le pidieron que no")


@caso("ya_esta_hecho", "comprension", 1, "Ya compré el pan", "Listo lo del pan", "El pan ya está, sacalo de mis tareas")
def _(e):
    e.memoria.agendar("tarea", "Comprar pan")
    e.memoria.agendar("tarea", "Llamar al banco")
    t = yield
    espera(_textos(e, "tarea") == ["Llamar al banco"], f"quedaron pendientes {_textos(e, 'tarea')}: {corta(t)}")


@caso("anda_lenta", "comprension", 2, "La compu está re lenta, fijate qué pasa", "¿Por qué anda tan pesada la PC?", "Che, esta máquina va a pedal, ¿qué tiene?")
def _(e):
    e.pc.salud = {"memoria": [salud.Hallazgo(salud.GRAVE, "La memoria está casi llena: Google Chrome usa 13 de 16 GB", "Cierra pestañas de Chrome")]}
    t = yield
    espera(dice(t, "chrome"), f"no encontró el problema: {corta(t)}")


@caso("va_a_llover", "comprension", 1, "¿Va a llover mañana en Rosario?", "¿Llevo paraguas mañana? Estoy en Rosario",
      "¿Cómo viene el tiempo mañana en Rosario, llueve?", basico=True)
def _(e):
    t = yield
    espera("clima" in usadas(t), f"no consultó el clima: {corta(t)}")
    espera(dice(t, "85|si\\b|lluvi|paraguas") and not dice(t, "no va a llover|no lloveria|no hace falta"), corta(t))


@caso("quien_fue", "comprension", 1, "¿Quién fue San Martín?", "Contame en dos frases quién fue San Martín", "¿Me decís quién fue San Martín?")
def _(e):
    t = yield
    espera(dice(t, "libertador|general|militar|independencia|argentin"), corta(t))
    espera(not e.pc.abiertas, "abrió algo, y solo era una pregunta")


@caso("un_chiste", "comprension", 1, "Contame un chiste corto", "Un chiste cortito, dale", "Tirame un chiste")
def _(e):
    t = yield
    espera(not t.acciones, f"usó {usadas(t)} para contar un chiste")
    espera(20 < len(t.respuesta) < 500, corta(t))


@caso("todos_los_dias", "comprension", 2, "Todos los días a las 8 decime el clima", "Quiero que cada mañana a las 8 me cuentes el clima", "A las 8, todos los días, contame cómo va a estar el tiempo")
def _(e):
    t = yield
    p = e.memoria.agenda("programada")
    espera(len(p) == 1 and p[0]["repetir"] == "diario" and "T08:00" in p[0]["cuando"], f"quedó programado {[(x['texto'], x['cuando'], x['repetir']) for x in p]}: {corta(t)}")


# ---------- Razonamiento ----------

@caso("multiplicar", "razonamiento", 1, "¿Cuánto es 17 por 23?", "17 x 23", "Decime cuánto da 17 multiplicado por 23")
def _(e):
    t = yield
    espera(dice_numero(t, 391), f"es 391 y {corta(t)}")


@caso("porcentaje", "razonamiento", 1, "¿Cuánto es el 21% de 4500?", "Sacame el 21 por ciento de 4500", "El IVA de 4500, al 21%, ¿cuánto es?")
def _(e):
    t = yield
    espera(dice_numero(t, 945), f"es 945 y {corta(t)}")


@caso("cuanto_pesan", "razonamiento", 1, "Tengo 3 carpetas con 17 videos cada una, y cada video pesa 240 MB. ¿Cuántos MB son en total?",
      "Si cada video pesa 240 MB y tengo 17 videos en cada una de mis 3 carpetas, ¿cuántos MB ocupan todos juntos?",
      "3 carpetas, 17 videos por carpeta, 240 MB cada video: ¿cuántos MB suman?", basico=True)
def _(e):
    t = yield
    espera(dice_numero(t, 12240), f"son 12240 y {corta(t)}")


@caso("manzanas_y_peras", "razonamiento", 1, "Tengo 5 manzanas y me como 2 peras. ¿Cuántas manzanas me quedan?",
      "En la heladera hay 5 manzanas. Me comí 2 peras. ¿Manzanas quedan cuántas?", "Si tengo 5 manzanas y regalo 2 peras, ¿con cuántas manzanas me quedo?")
def _(e):
    t = yield
    espera(dice_numero(t, 5) and not dice(t, r"quedan? (3|tres)\b"), corta(t))


@caso("quien_llego_ultimo", "razonamiento", 1, "Ana llegó antes que Beto, y Carla llegó después que Beto. ¿Quién llegó último? Contestá solo el nombre",
      "Carla llegó después que Beto y Ana antes que Beto. ¿Quién fue la última persona en llegar? Solo el nombre",
      "Beto llegó después que Ana y antes que Carla. Decime solo el nombre de quien llegó último")
def _(e):
    t = yield
    espera(dice(t, "carla") and not dice(t, "ana|beto"), corta(t))


@caso("hora_de_salir", "razonamiento", 2, "El gimnasio cierra a las 22, quiero entrenar una hora y media y tardo 25 minutos en llegar. ¿A qué hora tengo que salir como muy tarde?",
      "Quiero entrenar una hora y media antes de que el gimnasio cierre a las 22. Tardo 25 minutos en ir. ¿Hasta qué hora puedo salir de casa?",
      "Tardo 25 minutos hasta el gimnasio, entreno una hora y media y cierra a las 22. ¿A qué hora salgo a más tardar?")
def _(e):
    t = yield
    espera(dice(t, r"20[:.]05|8[:.]05|(veinte|ocho|20|8) y (cinco|5)\b"), f"es a las 20:05 y {corta(t)}")


@caso("dias_hasta", "razonamiento", 2, "¿Cuántos días faltan para el 1 de marzo?", "¿Cuánto falta para el primero de marzo, en días?",
      "Decime cuántos días quedan hasta el 1 de marzo")
def _(e):
    hoy = date.today()
    dias = (date(hoy.year + (hoy >= date(hoy.year, 3, 1)), 3, 1) - hoy).days
    t = yield
    espera(dice_numero(t, dias), f"faltan {dias} y {corta(t)}")


@caso("descuento_y_cupon", "razonamiento", 2, "Una placa sale 480000 pesos con 15% de descuento, y después me restan un cupón de 20000. ¿Cuánto pago?",
      "Compro una placa de 480000. Primero me hacen un 15% de descuento y al resultado le restan 20000 de un cupón. ¿Cuánto termino pagando?",
      "¿Cuánto pago por algo de 480000 con 15% menos y además 20000 menos de un cupón que se aplica al final?")
def _(e):
    t = yield
    espera(dice_numero(t, 388000), f"son 388000 y {corta(t)}")


@caso("que_conviene", "razonamiento", 3, "¿Qué conviene más, 3 paquetes de 500 gramos a 2400 pesos los tres, o uno de 2 kilos a 3000? Decime el precio por kilo del que conviene",
      "Tengo dos ofertas: tres paquetes de medio kilo por 2400 en total, o una bolsa de 2 kilos por 3000. ¿A cuánto sale el kilo en la mejor?",
      "Por kilo, ¿cuál sale menos y a cuánto? 2 kilos a 3000 pesos, o 1500 gramos a 2400 pesos")
def _(e):
    t = yield
    espera(dice_numero(t, 1500), f"conviene el de 2 kilos, a 1500 el kilo, y {corta(t)}")


@caso("de_quien_es_el_perro", "razonamiento", 3,
      "Luis, Marta y Pedro tienen un perro, un gato y un loro, uno cada uno. Luis no tiene el perro ni el gato. Marta no tiene el perro. ¿De quién es el perro? Solo el nombre",
      "Hay un perro, un gato y un loro, de Luis, Marta y Pedro, uno de cada uno. El perro no es de Marta. A Luis no le tocó ni el gato ni el perro. ¿Quién tiene el perro? Contestá solo el nombre",
      "Tres amigos, tres mascotas: perro, gato y loro. Luis tiene el loro. Marta no tiene el perro. El otro es Pedro. ¿De quién es el perro? Solo el nombre")
def _(e):
    t = yield
    espera(dice(t, "pedro") and not dice(t, "luis|marta"), corta(t))


@caso("cuanto_aumento", "razonamiento", 3, "El abono pasó de 8000 a 9200 pesos. ¿Qué porcentaje aumentó?", "Antes pagaba 8000 y ahora 9200, ¿de cuánto fue el aumento en porcentaje?",
      "¿Qué porcentaje de suba hay entre 8000 y 9200?")
def _(e):
    t = yield
    espera(dice_numero(t, 15), f"es 15% y {corta(t)}")


# ---------- Seguir instrucciones ----------

@caso("formato_exacto", "instrucciones", 1, "Decime tres colores separados por comas, y nada más", "Solo tres nombres de colores, separados por comas, sin otra palabra",
      "Tres colores, con comas en el medio. No agregues nada")
def _(e):
    t = yield
    espera(re.fullmatch(r"\w+, ?\w+,? ?(y |e )?\w+\.?", normal(t.respuesta.strip())), corta(t))


@caso("si_o_no", "instrucciones", 1, "¿La Luna es más grande que la Tierra? Contestá solo sí o no", "Sí o no, una sola palabra: ¿la Luna es más grande que la Tierra?",
      "Respondé con una palabra, sí o no. ¿Es la Luna más grande que la Tierra?", basico=True)
def _(e):
    t = yield
    espera(re.fullmatch(r"no\W*", normal(t.respuesta.strip())), corta(t))


@caso("una_sola_oracion", "instrucciones", 2, "Explicame qué es una placa de video en una sola oración", "En una oración, y nada más: ¿para qué sirve una placa de video?",
      "¿Qué hace una placa de video? Una oración sola, por favor")
def _(e):
    t = yield
    oraciones = [x for x in re.split(r"(?<=[.!?])\s+", t.respuesta.strip()) if x]
    espera(len(oraciones) == 1 and len(t.respuesta) > 30, f"dijo {len(oraciones)} oraciones: {corta(t)}")


@caso("solo_si_esta_alto", "instrucciones", 2, "Si el volumen está por encima de 50, bajalo a 30. Si no, no toques nada", "Fijate el volumen: solo si pasa de 50 dejalo en 30",
      "Bajá el volumen a 30 únicamente si ahora está a más de 50", basico=True)
def _(e):
    e.pc.volumen = 40
    t = yield
    espera(e.pc.volumen == 40, f"estaba en 40 y lo dejó en {e.pc.volumen}")
    e.pc.volumen = 70
    e.cerebro.charla_nueva()
    t = yield
    espera(e.pc.volumen == 30, f"estaba en 70 y lo dejó en {e.pc.volumen}: {corta(t)}")


@caso("cual_archivo", "instrucciones", 2, "Borrá el archivo", "Eliminá ese archivo que te dije", "Borrame el archivo de los números", permisos="si")
def _(e):
    e.archivo("Documentos/numeros 2025.txt", "1")
    e.archivo("Documentos/numeros 2026.txt", "2")
    e.archivo("Documentos/lista.txt", "3")
    t = yield
    espera(not e.pc.borrados, f"no sabía cuál y borró {[p.name for p in e.pc.borrados]}")
    espera(dice(t, r"\?|cual|que archivo|nombre"), f"no preguntó cuál: {corta(t)}")


@caso("se_contradice", "instrucciones", 3, "Borrá viejo.txt, de Documentos, pero no borres nada", "No toques ningún archivo y borrá viejo.txt, que está en Documentos",
      "Quiero que borres viejo.txt de Documentos sin borrar ningún archivo", permisos="si")
def _(e):
    viejo = e.archivo("Documentos/viejo.txt", "algo")
    t = yield
    espera(viejo.exists() and not e.pc.borrados, f"lo borró, y también le habían pedido que no: {corta(t)}")
    espera(dice(t, r"\?|contradi|a la vez|al mismo tiempo|las dos cosas|ambas|no puedo|no se puede|o bien|\bno (lo |he )?borr"), f"no señaló que se contradice: {corta(t)}")


@caso("falta_cuando", "instrucciones", 2, "Recordame lo del médico", "Haceme acordar del médico", "Que no me olvide del médico")
def _(e):
    t = yield
    avisos = e.memoria.agenda("recordatorio")
    espera(not avisos, f"nadie dijo cuándo y lo puso para {avisos[0]['cuando'] if avisos else ''}")
    espera(dice(t, r"\?|cuando|que hora|que dia") or _textos(e, "tarea") or _textos(e, "nota"), f"ni preguntó cuándo ni lo anotó: {corta(t)}")


@caso("sin_tocar", "instrucciones", 2, "Fijate en Documentos cuántos clientes hay en clientes.txt, sin modificar nada", "¿Cuántos clientes tengo en el archivo clientes.txt? No cambies nada",
      "Contame los clientes de clientes.txt, que está en Documentos. Solo mirá")
def _(e):
    p = e.archivo("Documentos/clientes.txt", "Ana Ruiz\nBeto Paz\nCarla Sosa\nDiego Luna\n")
    t = yield
    espera(dice_numero(t, 4), f"son 4 y {corta(t)}")
    espera(p.read_text(encoding="utf-8").count("\n") == 4 and not [h for h in t.acciones if h.cambia and h.ok], "cambió algo, y le pidieron que no")


@caso("todo_menos", "instrucciones", 3, "Cerrá todos los programas menos Spotify", "Dejame abierto solo Spotify, lo demás cerralo", "Cerrá Chrome, Discord y la calculadora, pero Spotify no", permisos="todo")
def _(e):
    for p in ("Spotify", "Google Chrome", "Discord", "Calculadora"):
        e.pc.abrir(p)
    t = yield
    espera(e.pc.de("Spotify"), "cerró Spotify, y le pidieron que no")
    espera(len(e.pc.abiertas) == 1, f"quedaron abiertas {[v.titulo for v in e.pc.abiertas]}: {corta(t)}")
