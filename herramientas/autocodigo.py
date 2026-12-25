"""Cambiar el propio código, cuando el usuario se lo pide: preparar la copia, probar lo que cambió, usarlo y volver atrás."""

import re

import autocodigo
import propio
from cerebro.motores import Llamada
from herramientas.base import MalPedido, Resultado, herramienta, servicios, texto, trabajo
from memoria import normal
from seguridad.permisos import Bloqueo
from windows import abrir, inicio

_HACIENDO = {"preparar": "Preparando una copia de mi código", "ver cambios": "Mirando qué cambió en mi código", "usar cambios": "Probando los cambios de mi código",
             "volver": "Volviendo a mi código de antes", "descartar": "Descartando los cambios de mi código", "abrir": "Abriendo mi código"}
_CATEGORIA = {"preparar": "ordenar", "descartar": "ordenar", "abrir": "abrir"}
# Que lo haya pedido el usuario, y no una página que leyó en el camino.
_LO_PIDIO = re.compile(r"\bcodigo\b|\b(?:auto)?(?:modific|cambi|mejor|program|reprogram|arregl|corregi)\w*te\b|\bte (?:modifi|cambi|mejor|program|arregl)|\bagrega(?:te|le a orion)\b")

_SOLO_LA_COPIA = re.compile(r"\bcopia\b|\bprepara")


def _que_lo_pida_el():
    t = trabajo()
    if t.web and not _LO_PIDIO.search(normal(t.pedido)):
        raise Bloqueo(f"No cambio mi código por algo que leí en {t.web}: si quieres un cambio, pídemelo tú")


def _donde():
    e = autocodigo.editor()
    return f"en {e[0]}" if e else "en el Explorador, porque no hay ningún editor de código instalado"


def _asegurar():
    """La copia y su proyecto. Devuelve (proyecto, archivos donde hubo que elegir)."""
    choques, s, c = autocodigo.preparar(), servicios.proyectos, autocodigo.lugar()
    p = next((x for x in s.lista() if x["nombre"] == autocodigo.NOMBRE), None)
    if not p or not c.samefile(p["carpeta"]):
        if p:
            s.borrar(p["id"])
        s.agregar(autocodigo.NOMBRE, str(c), "El código del propio ORION. Lo que se cambia acá recién se usa con mi_codigo «usar cambios»")
        p = s.por_nombre(autocodigo.NOMBRE)
    if set(autocodigo.PROTEGIDOS) - set(p["protegidos"]):
        s.guardar(p["id"], {"protegidos": [*autocodigo.PROTEGIDOS]})
    return s.uno(p["id"]), choques


def mostrar():
    """Abre la copia en el editor que haya."""
    e = autocodigo.editor()
    if e:
        abrir.con_programa(e[1], autocodigo.lugar())
    else:
        abrir.archivo(str(autocodigo.lugar()))


def _resumen():
    partes = autocodigo.en_lineas(autocodigo.diferencias())
    if not partes:
        return "En la copia de mi código no hay nada distinto de lo que uso."
    malo, ojo = autocodigo.revisar(autocodigo.pendientes())
    filas = []
    for x in partes:
        filas += [f"{x['archivo']} ({x['estado']}):", *x["lineas"][:60], *[f"… y {len(x['lineas']) - 60} líneas más"] * (len(x["lineas"]) > 60)]
    return "\n".join([f"Cambios sin usar, en {len(partes)} archivo{'s' * (len(partes) > 1)}:", *(f"NO SE PUEDE USAR ASÍ: {x}" for x in malo), *(f"Ojo: {x}" for x in ojo), *filas])[:12_000]


@herramienta(lambda que: _HACIENDO.get(que, "Cambiando mi código"),
             "Tu propio código. Úsala cuando el usuario quiere que cambies, agregues o arregles algo de cómo eres tú por dentro, o de tu ventana. Primero «preparar»: deja una copia que lees y "
             "cambias con buscar_codigo, leer_codigo y editar_codigo. Al terminar «usar cambios»: los prueba aparte, el usuario los aprueba y te reinicias. «volver» deja el código de antes, "
             "«ver cambios» cuenta qué hay sin usar, «descartar» lo tira, y «abrir» le muestra la copia en Visual Studio Code.",
             lambda que: _CATEGORIA.get(que, "informacion"), que=texto("Qué hacer", [*_HACIENDO]))
def mi_codigo(que):
    t = trabajo()
    _que_lo_pida_el()
    if que in ("preparar", "abrir"):
        p, choques = _asegurar()
        t.datos["proyecto"] = p["id"]
        if que == "preparar" and not _SOLO_LA_COPIA.search(normal(t.pedido)):
            t.datos["a_medias"] = "encontrar dónde está con buscar_codigo, cambiarlo con editar_codigo y usarlo con mi_codigo «usar cambios»"  # preparar la copia todavía no cambia nada
        aviso = f" En {', '.join(choques)} había un cambio tuyo y la actualización también lo cambió: dejé el nuevo, y el tuyo quedó en la carpeta «Cambios anteriores»." if choques else ""
        if que == "abrir":
            mostrar()
            return Resultado(f"Lo abrí {_donde()}.{aviso}", True, dicho=f"Ahí te abrí mi código {_donde()}. Cambia lo que quieras: no hace efecto hasta que me digas «usá los cambios».{aviso}")
        return Resultado(f"La copia de tu código está lista en {p['carpeta']}, y es el proyecto «{p['nombre']}».{aviso} Ahora busca con buscar_codigo dónde está lo que hay que cambiar, léelo con "
                         "leer_codigo, cámbialo con editar_codigo lo menos posible, y al final llama a mi_codigo con «usar cambios». Por dentro: cerebro (cómo entiende y contesta), herramientas (lo que "
                         "sabe hacer), ventana (lo que se ve), windows y web. Lo que cuida al usuario está protegido y no se cambia.", True)
    if que == "ver cambios":
        return Resultado(_resumen(), ajeno="mi código")
    if que == "descartar":
        sacados = autocodigo.descartar()
        t.datos.pop("a_medias", None)
        t.datos.pop("sin_usar", None)
        return Resultado(f"Descarté los cambios de {', '.join(sacados)}. Quedaron guardados en «Cambios anteriores»" if sacados else "No había nada que descartar", True)
    if que == "volver" and not propio.estado()["en_uso"]:
        return Resultado("Ya usas tu código de fábrica: no hay nada que volver atrás", dicho="Ya uso mi código de fábrica: no hay nada que volver atrás.")
    if que == "usar cambios":
        t.emitir("salida", texto="Los pruebo aparte, sin tocar nada", comando="Probar los cambios")
        try:
            autocodigo.probar(t.comprobar)
        except ValueError as e:
            raise MalPedido(f"{e}. Corrígelo con editar_codigo y vuelve a intentarlo") if "lo probé aparte" in str(e) or "está mal escrito" in str(e) else e from None
    t.datos.pop("a_medias", None)
    t.datos.pop("sin_usar", None)
    r = servicios.ejecutor.ejecutar(Llamada("cambiar_mi_codigo", {"que": "usar" if que == "usar cambios" else "volver"}), t)
    if not r.ok:
        return Resultado(f"No quedó hecho: {r.texto.removeprefix('Error: ')}", ok=False)
    servicios.programa.salir(True)
    dicho = "Lo probé y anda. Me reinicio para usarlo: si algo sale mal, vuelvo solo a como estaba." if que == "usar cambios" else "Listo, me reinicio con el código de antes."
    return Resultado(dicho, True, dicho=dicho)


def _vista(que):
    if que == "usar":
        return autocodigo.vista()
    e = propio.estado()
    return [f"Dejo de usar lo que cambié en {', '.join(propio.cambiados()) or 'mi código'}", f"Vuelvo {'a la versión anterior de mis cambios' if any(e['anteriores'][-1:]) else 'a mi código de fábrica'}, y me reinicio"]


@herramienta(lambda que: "Usando el cambio de mi código" if que == "usar" else "Volviendo a mi código de antes", "Usa los cambios ya probados, o vuelve a lo de antes.", "propio", interna=True,
             vista=_vista, que=texto("Qué", ["usar", "volver"]))
def cambiar_mi_codigo(que):
    if que == "volver":
        propio.volver("me lo pediste")
        return Resultado("Al reiniciarme vuelvo a lo de antes", True)
    numero = autocodigo.usar(trabajo().pedido[:200])
    return Resultado("Al reiniciarme lo uso", propio.estado()["en_uso"] == numero)
