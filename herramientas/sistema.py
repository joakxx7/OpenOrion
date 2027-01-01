"""Estado de la PC, sonido, modo gaming, apagado y cuentas."""

import re
import time

import cuentas
from herramientas.base import MalPedido, Resultado, entero, herramienta, servicios, texto, trabajo
from herramientas.programas import es_programa
from memoria import normal
from seguridad.registro import reversion
from windows import apagado, equipo, sonido
from windows import spotify


@herramienta("Spotify · {accion}", "Controla solo la sesión de Spotify para Windows. No cambia el volumen ni controla otros programas.",
             "sonido", repetible=True, accion=texto("Acción en Spotify", ["reproducir", "pausar", "siguiente", "anterior", "estado"]))
def controlar_spotify(accion):
    estado = spotify.controlar(accion)
    if estado == "sin_sesion":
        if not es_programa("Spotify"):
            raise ValueError("Spotify no está instalado en esta PC. Si lo tienes abierto en el navegador, dime «pausá la música» o «siguiente canción»")
        raise ValueError("necesito una sesión de Spotify para Windows. Abre Spotify y elige qué escuchar")
    if estado == "rechazado":
        raise ValueError("Spotify no aceptó esa acción. Revisa la reproducción en la aplicación")
    palabras = {"Playing": "reproduciendo", "Paused": "en pausa", "Stopped": "detenido", "Closed": "cerrado",
                "Changing": "cambiando de pista", "Opened": "abierto"}
    frase = "Spotify está " + palabras.get(estado, "sin estado confirmado") + "."
    esperado = {"reproducir": "Playing", "pausar": "Paused"}.get(accion)
    if accion in ("siguiente", "anterior"):
        frase = f"Spotify aceptó pasar a la pista {accion}."
    return Resultado(frase, estado == esperado if esperado else True if accion == "estado" and estado in palabras else None, dicho=frase)

# ---------- Estado ----------


def _dato_equipo(dato, unidad):
    if unidad and dato != "espacio":
        raise MalPedido("la unidad solo se usa al consultar el espacio")
    if dato == "espacio":
        unidades = equipo.unidades()
        if unidad:
            if not re.fullmatch(r"[a-zA-Z]:?", unidad):
                raise ValueError("indica una letra de unidad local")
            letra = unidad[0].upper() + ":"
            if letra not in unidades:
                raise ValueError(f"no encontré {letra} entre los discos locales")
            unidades = [letra]
        lineas = []
        for letra in unidades:
            try:
                gb = equipo.libre(letra)
                libre = f"{gb:.1f} GB" if gb >= 1 else f"{gb * 1024:.0f} MB"
                lineas.append(f"En el disco {letra.rstrip(':')} quedan {libre} libres")
            except OSError:
                lineas.append(f"No pude medir el espacio en el disco {letra.rstrip(':')}")
        if not lineas:
            raise ValueError("no encontré discos locales")
        return ". ".join(lineas) + "."
    if dato == "inicio":
        dias, resto = divmod(equipo.segundos_desde_inicio(), 86400)
        horas, resto = divmod(resto, 3600)
        partes = [f"{n} {nombre}" + ("s" if n != 1 else "") for n, nombre in
                  ((dias, "día"), (horas, "hora"), (resto // 60, "minuto")) if n]
        return "Windows se inició hace " + (", ".join(partes) or "menos de un minuto") + "."
    if dato == "ram":
        m = equipo.memoria()
        return f"Usas {m['usada']} de {m['total']} GB de RAM ({m['uso']} %). Quedan unos {m['total'] - m['usada']:.1f} GB disponibles."
    if dato == "vram":
        gpu = equipo.placa()
        if not gpu:
            raise ValueError("no pude leer la memoria de la placa de video")
        libre = gpu["vram_total"] - gpu["vram_usada"]
        return f"Usas {gpu['vram_usada']} de {gpu['vram_total']} GB de VRAM. Quedan unos {libre:.1f} GB disponibles."
    if dato == "programas_ram":
        filas, recurso, clave, medida = equipo.mas_ram(5), "RAM", "ram_mb", "MB"
    elif dato == "programas_cpu":
        filas = [f for f in equipo.los_que_mas_usan(5)["por_procesador"] if f["cpu"] > 0]
        recurso, clave, medida = "procesador", "cpu", "%"
    else:
        raise MalPedido("dato del equipo desconocido")
    if not filas:
        return f"No detecté programas con uso medible de {recurso} en esta lectura."
    lista = ", ".join(f"{f['programa']} ({f[clave]} {medida})" for f in filas)
    return f"Mayor uso de {recurso} en esta lectura: {lista}."


@herramienta("Revisando la PC",
             "Uso y temperatura de procesador y placa de video, memoria, discos, red, y qué programas consumen más.",
             "informacion", lee=True,
             dato=texto("Solo este dato. Sin él, informe completo", ["espacio", "inicio", "ram", "vram", "programas_ram", "programas_cpu"], opcional=True),
             unidad=texto("Letra del disco local para el espacio libre", largo=2, opcional=True))
def ver_equipo(dato="", unidad=""):
    if dato or unidad:
        frase = _dato_equipo(dato or "espacio", unidad)
        return Resultado(frase, dicho=frase)
    uso = equipo.los_que_mas_usan(4)
    e = equipo.estado()
    cpu, gpu, ram = e["cpu"], e["gpu"], e["ram"]
    sin = "temperatura sin dato (Windows no la informa)"
    filas = [f"Procesador: {cpu['uso']} %, {cpu['ghz']} GHz, " + (f"{cpu['temperatura']} °C" if cpu["temperatura"] else sin),
             f"Memoria: {ram['usada']} de {ram['total']} GB ({ram['uso']} %)"]
    if gpu:
        filas.append(f"Placa de video: {gpu['uso']} %, {gpu['temperatura']} °C, {gpu['vatios']} W, memoria "
                     f"{gpu['vram_usada']} de {gpu['vram_total']} GB")
    for d in e["discos"]:
        espacio = ", ".join(f"{x['unidad']} {x['libre']} GB libres de {x['total']}" for x in d["espacio"])
        filas.append(f"Disco {d['disco']} ({espacio}): uso {d['uso']} %" + (
            f", {d['temperatura']} °C" if d["temperatura"] else ""))
    filas.append(f"Red: baja {e['red']['baja']} MB/s, sube {e['red']['sube']} MB/s")
    filas.append("Más procesador: " + ", ".join(f"{p['programa']} {p['cpu']} %" for p in uso["por_procesador"]))
    filas.append("Más memoria: " + ", ".join(f"{p['programa']} {p['ram_mb']} MB" for p in uso["por_memoria"]))
    placa = f", y la placa de video al {gpu['uso']} % y {gpu['temperatura']} grados" if gpu else ""
    return Resultado("\n".join(filas), dicho=f"El procesador está al {cpu['uso']} %, la memoria al {ram['uso']} %{placa}.")


@herramienta(lambda modo: {"activar": "Activando el modo gaming", "desactivar": "Desactivando el modo gaming",
                           "automatico": "Dejando el modo gaming en automático"}.get(modo, "Cambiando el modo gaming"),
             "Activa o desactiva el modo gaming: ORION libera la placa de video y deja las tareas de fondo para "
             "que el juego o el directo vayan mejor.", "informacion",
             modo=texto("Qué hacer. «automatico» lo activa solo cuando detecta un juego", ["activar", "desactivar", "automatico"]))
def modo_gaming(modo):
    servicios.gaming.pedir({"activar": True, "desactivar": False, "automatico": None}[modo])
    return Resultado(servicios.gaming.en_palabras(), True)


# ---------- Sonido ----------

@reversion("volumen")
def _volver_volumen(porcentaje, silencio):
    sonido.poner_volumen(porcentaje, silencio)
    return f"Volumen al {porcentaje}"


def _cambiar_volumen(porcentaje=None, silencio=None):
    antes = sonido.volumen()
    sonido.poner_volumen(antes[0] if porcentaje is None else porcentaje, silencio)
    quedo = sonido.volumen()
    bien = ((porcentaje is None or abs(quedo[0] - porcentaje) <= 1) and (silencio is None or quedo[1] == silencio))
    return Resultado(f"Volumen {quedo[0]} %{', silenciado' * quedo[1]} (antes {antes[0]} %)", bien,
                     {"con": "volumen", "porcentaje": antes[0], "silencio": antes[1]})


@herramienta("Poniendo el volumen al {porcentaje} %", "Pone el volumen de la PC en un porcentaje exacto.", "sonido",
             repetible=True, porcentaje=entero("De 0 a 100", 0, 100))
def poner_volumen(porcentaje):
    return _cambiar_volumen(porcentaje, False if porcentaje else None)


_A_CUANTO = re.compile(r"(?:\b(?:volumen|sonido|musica|audio)\b[^.,;]{0,20}?|\b(?:sub|baj|pon|dej)\w*l[oa]s?\b(?: \w+){0,2}?) (?:a|al|en|hasta)(?: el)? "
                       r"(\d{1,3})\b(?! ?(?:min|hor|hs\b|seg|dia))")


_SONANDO = {"subir_volumen": "Subiendo el volumen", "bajar_volumen": "Bajando el volumen", "silenciar": "Silenciando la PC", "activar_sonido": "Activando el sonido",
            "reproducir_o_pausar": "Apretando play o pausa", "siguiente": "Pasando a la canción siguiente", "anterior": "Volviendo a la canción anterior"}


@herramienta(lambda accion: _SONANDO.get(accion, "Controlando el sonido"),
             "Sube o baja el volumen de a 10 puntos, cuando no dicen a cuánto. También silencia, y controla la música o el video que suena.", "sonido",
             repetible=True, accion=texto("Qué hacer", ["subir_volumen", "bajar_volumen", "silenciar",
                                                       "activar_sonido", "reproducir_o_pausar", "siguiente", "anterior"]))
def control_multimedia(accion):
    ahora, t = sonido.volumen()[0], trabajo()
    dijo = accion in ("subir_volumen", "bajar_volumen") and "a_cuanto" not in t.datos and _A_CUANTO.search(normal(t.pedido))
    if dijo:
        t.datos["a_cuanto"] = dijo[1]  # se le dice una sola vez: si insiste, puede que hablara de otra cosa
        raise MalPedido(f"el usuario dijo a cuánto: usa poner_volumen con {dijo[1]}")
    if accion == "subir_volumen":
        return _cambiar_volumen(min(100, ahora + 10), False)
    if accion == "bajar_volumen":
        return _cambiar_volumen(max(0, ahora - 10))
    if accion in ("silenciar", "activar_sonido"):
        return _cambiar_volumen(silencio=accion == "silenciar")
    sonido.tecla_de_musica(accion)
    return "Orden enviada al reproductor"


# ---------- Apagar y suspender ----------

@herramienta(lambda accion: {"bloquear": "Bloqueando la PC", "suspender": "Suspendiendo la PC", "reiniciar": "Reiniciando la PC", "apagar": "Apagando la PC",
                             "cancelar apagado": "Cancelando el apagado"}.get(accion, "Apagando la PC"), "Bloquea, suspende, reinicia o apaga la PC, o cancela un apagado pendiente.",
             lambda accion: "informacion" if accion == "cancelar apagado" else "sistema",
             vista=lambda accion: [f"{accion.capitalize()} la PC", "Guarda antes lo que tengas abierto"]
             + ["Queda un minuto para cancelarlo"] * (accion in ("apagar", "reiniciar")),
             accion=texto("Qué hacer", ["bloquear", "suspender", "reiniciar", "apagar", "cancelar apagado"]))
def energia(accion):
    if accion == "bloquear":
        apagado.bloquear()
        return Resultado("PC bloqueada", True)
    if accion == "suspender":
        time.sleep(3)  # para que se escuche la respuesta anterior
        apagado.suspender()
        return "PC suspendida"
    if not apagado.programar(accion):
        return "No había ningún apagado pendiente"
    return Resultado("Apagado cancelado" if accion == "cancelar apagado" else
                     f"La PC se va a {accion} en un minuto. Se cancela pidiéndomelo", True)


# ---------- Cuentas ----------

@herramienta("Calculando {cuenta}", "Resuelve cuentas con números, horarios y fechas. Úsala siempre, también para las fáciles.", "informacion",
             lee=True, cuenta=texto("Una sola cuenta, por ejemplo: (9200-8000)/8000*100, 480000*0.85-20000, 22:00 - 1h30m - 25min, "
                                    "1 de marzo - hoy, hoy + 45 dias", largo=300))
def calcular(cuenta):
    return f"{cuenta} = {cuentas.resolver(cuenta)}"
