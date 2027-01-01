"""ORION.exe empieza acá: una sola copia abierta, el servidor, la ventana y el ícono junto al reloj."""

import sys

if __name__ == "__main__" and sys.argv[1:] == ["--taller"]:  # el lado encerrado del taller: no necesita nada más de ORION, y así abre enseguida
    import taller_hijo
    taller_hijo.abrir()

import argparse
import ctypes
import faulthandler
import hashlib
import logging
import os
import signal
import tempfile
import threading
import time
import urllib.request
from logging.handlers import RotatingFileHandler
from pathlib import Path

import mudanza

_NO_SE_PUDO = _MUDANZA = ""  # va antes que los demás módulos: al importarse ya miran dónde están los datos
if __name__ == "__main__":
    if "--despues-de" in sys.argv:  # se está reiniciando: que termine el de antes
        mudanza.esperar(int(sys.argv[sys.argv.index("--despues-de") + 1]))
    if not os.environ.get("ORION_HOME") and not mudanza.SIN_MUDAR & {x.partition("=")[0] for x in sys.argv}:
        _NO_SE_PUDO = mudanza.mudar()
    if {x for x in sys.argv[1:] if x.startswith("--")} <= {"--despues-de", "--sin-ventana"}:
        _MUDANZA = mudanza.cumplir()

import propio

try:
    if __name__ == "__main__":
        propio.empezar(sys.argv[1:])
    import actualizar
    import componentes
    import red
    import servidor
    from ajustes import AQUI, CARPETA, SIN_SALIR_SOLO, Ajustes, cargar_claves, escribir, leer
    from api import Api
    from arranque import Orion
    from canal import Canal
    from ventana import Ventana
    from windows import credenciales, dialogos, encerrado, entrada, equipo, inicio, ventanas
    from windows.bandeja import Bandeja
    from windows.bolita import Bolita
except Exception as e:
    if os.environ.get("ORION_PROPIO"):  # un ORION de prueba: que quede anotado qué pasó, sin mostrar nada
        import traceback
        (propio.CARPETA / "errores.log").write_text(traceback.format_exc(), "utf-8")
        os._exit(1)
    if propio.no_abrio(e, cargando=True):
        os._exit(1)
    raise

SESION = CARPETA / "sesion.json"  # cómo hablarle al ORION, o al Jarvis de antes, que está abierto
_SOSTENIDO, _MAXIMO = 0.35, 60     # segundos: desde cuándo el atajo cuenta como mantenido, y hasta cuándo se lo espera
_ASENTADO = 20                     # segundos con la ventana andando para dar por bueno un cambio de su código


class Programa:
    _tapada = False   # si hay otra ventana encima de la de ORION, o está minimizada

    def __init__(self):
        self.canal = Canal()
        self.orion = Orion(CARPETA, self.canal.avisar)
        self.servidor = servidor.crear(Api(self.orion, self.canal, self), self.orion.ajustes["puerto"])
        self.ventana = Ventana(self.servidor.url)
        self.bandeja = Bandeja(AQUI / "icono.ico", self._menu)
        self.bolita = Bolita(self._clic_en_la_bolita, self.mostrar, self._rueda_en_la_bolita, self._menu_de_la_bolita,
                             lambda datos: self.canal.avisar({"tipo": "bolita", **datos}),
                             lambda lugar: self.orion.memoria.meta("bolita", lugar), self.orion.memoria.meta("bolita"))
        entrada.apartar = self.bolita.apartar
        self._salir = threading.Event()
        self.orion.salir = self.despedirse

    def correr(self, con_ventana=True):
        """Vuelve cuando el usuario elige salir."""
        self.canal.al_avisar(self._al_pasar_algo)
        threading.Thread(target=self.servidor.serve_forever, daemon=True, name="servidor").start()
        escribir(SESION, {"puerto": self.servidor.server_port, "llave": self.servidor.llave, "pid": os.getpid()})
        self.bandeja.empezar()
        self.bolita.empezar()
        for clave in ("atajo_parada", "atajo_hablar"):
            try:
                self.poner_atajo(clave)
            except ValueError as e:
                self.canal.avisar({"tipo": "aviso_interno", "texto": str(e)})
        self.orion.empezar()
        if _MUDANZA:
            self.canal.avisar({"tipo": "aviso", "titulo": "Mudanza", "texto": _MUDANZA})
        if dicho := propio.aviso():
            self.canal.avisar({"tipo": "aviso", "titulo": "Mi código", "texto": dicho, "panel": "evolucion", "vista": "mejoras"})
        actualizar.ordenar()
        if self.orion.ajustes["motor"] == "local":
            threading.Thread(target=self.orion.motores.local.servidor.abrir, daemon=True, name="motor").start()
        try:
            if con_ventana:
                self._primera_vez()
                self.ventana.cerrar_anteriores()
                self.ventana.mostrar()
            self._acompanar(con_ventana)
        finally:
            for cerrar in (self.ventana.cerrar, self.servidor.cerrar, self.orion.terminar, self.bolita.terminar, self.bandeja.terminar, SESION.unlink):
                try:
                    cerrar()
                except Exception:
                    logging.exception("Al cerrar")

    def _acompanar(self, con_ventana=True):
        abierta, tapada, anda, vuelta = False, False, 0, 0
        while not self._salir.wait(1):
            sigue = self.ventana.sigue
            anda += bool(self.servidor.escuchando) or not con_ventana
            if anda == _ASENTADO and propio.confirmar():
                self.canal.avisar({"tipo": "aviso", "titulo": "Mi código", "texto": "Ya estoy usando el cambio y anda bien. Se saca cuando quieras.", "panel": "evolucion", "vista": "mejoras"})
            if sigue and ventanas.tapada(self.ventana.id) != tapada:
                tapada = not tapada
                self.canal.avisar({"tipo": "tapada", "si": tapada})
            elif tapada and vuelta % 5 == 0:  # se repite: si deja de llegar, la ventana vuelve a dibujar sola
                self.canal.avisar({"tipo": "tapada", "si": True})
            vuelta += 1
            self._tapada = tapada
            if abierta and not sigue:
                tapada = False
                if self.orion.ajustes["bolita.cuando"] == "siempre":
                    self.bolita.dormir()
                else:
                    self.bolita.ocultar()
                if not self.orion.ajustes["seguir_al_cerrar"]:
                    return
                if not self.orion.memoria.meta("aviso_bandeja"):
                    self.orion.memoria.meta("aviso_bandeja", True)
                    self.bandeja.globo("Sigo acá", "Los recordatorios y los atajos siguen andando. Para cerrarme del todo: "
                                                   "clic derecho en este ícono y Salir.")
            abierta = sigue

    def _primera_vez(self):
        """El inicio con Windows se activa una sola vez; después manda lo que elija el usuario en Ajustes."""
        marca = CARPETA / "arranque_configurado"
        if inicio.ES_EXE and not marca.exists():
            inicio.poner(True)
            marca.touch()

    # ---------- Lo que pueden pedir la ventana, el ícono y los atajos ----------

    def mostrar(self):
        self.bolita.ocultar()
        self.ventana.mostrar()

    def salir(self):
        self._salir.set()

    def despedirse(self, reabrir=False):
        """Lo pidió el usuario hablando: primero termina de contestarle."""
        def irse():
            limite = time.monotonic() + 60
            while self.orion.trabajos.ocupado and time.monotonic() < limite and not self._salir.wait(0.2):
                pass
            self._salir.wait(4)
            if reabrir:
                propio.reabrir()
            self._salir.set()
        threading.Thread(target=irse, daemon=True, name="salir").start()

    def hablar(self, sigue=lambda: False):
        """Abre el micrófono de la ventana, esté minimizada o cerrada. Con el atajo mantenido, escucha hasta que lo suelten."""
        if self.orion.privacidad.sin_microfono:
            return self.canal.avisar({"tipo": "aviso", "titulo": "El micrófono está apagado",
                                      "texto": "Es por el modo privado. Escríbeme, o sal del modo privado con un clic derecho en este ícono."})
        empezo = time.monotonic()
        fondo = self.orion.ajustes["bolita.cuando"] != "nunca" and not self.orion.gaming.activo and (self._tapada or not self.ventana.a_la_vista)
        if not self.ventana.id:
            self.ventana.mostrar(minimizada=fondo)
        while not self.servidor.escuchando and time.monotonic() < empezo + 15:
            time.sleep(0.1)
        self.canal.avisar({"tipo": "hablar", **({"fondo": True} if fondo else {})})
        time.sleep(max(0, empezo + _SOSTENIDO - time.monotonic()))
        if sigue():
            self.canal.avisar({"tipo": "hablar_sostenido"})
            while sigue() and time.monotonic() < empezo + _MAXIMO:
                time.sleep(0.02)
            self.canal.avisar({"tipo": "hablar_fin"})

    def _clic_en_la_bolita(self, modo):
        if modo in ("permiso", "pregunta") or self.orion.ajustes["bolita.clic"] == "abrir":
            self.mostrar()   # lo delicado se contesta viendo qué es
        elif modo in ("atento", "escucha"):
            self.canal.avisar({"tipo": "bolita", "gesto": "dejar"})
        else:
            self.hablar()

    def _rueda_en_la_bolita(self, pasos):
        mide = self.orion.ajustes["bolita.tamano"]
        nuevo = max(64, min(180, mide + 10 * pasos))
        if nuevo != mide:
            self.orion.poner("bolita.tamano", nuevo)

    def _menu_de_la_bolita(self):
        def gesto(cual):
            self.canal.avisar({"tipo": "bolita", "gesto": cual})

        def detener():
            gesto("callar")
            self.orion.trabajos.cancelar(None)

        def configurar():
            self.mostrar()
            self.canal.avisar({"tipo": "abrir", "panel": "ajustes", "vista": "bolita"})

        def otra_forma():
            formas = self.orion.ajustes.opciones("bolita.forma")
            self.orion.poner("bolita.forma", formas[(formas.index(self.orion.ajustes["bolita.forma"]) + 1) % len(formas)])

        def ocultar():
            gesto("ocultar")
            self.bolita.ocultar()
        return [("Hablarle", self.hablar, False), ("Abrir ORION", self.mostrar, False), ("Detener lo que está haciendo", detener, False), None,
                ("Cambiar de forma", otra_forma, False), ("Configurar la bolita", configurar, False), ("Ocultar la bolita", ocultar, False)]

    def poner_atajo(self, clave):
        numero, funcion = {"atajo_parada": (1, lambda _: self.orion.parada.detener("el atajo de emergencia")),
                           "atajo_hablar": (2, self.hablar)}[clave]
        self.bandeja.poner_atajo(numero, self.orion.ajustes[clave], funcion)

    def _menu(self):
        j = self.orion
        detener = (("Reanudar", j.parada.reanudar, False) if j.parada.activa else
                   ("Detener todo", lambda: j.parada.detener("el ícono"), False))
        return [("Abrir ORION", self.mostrar, False), ("Hablarle", self.hablar, False), None,
                ("Modo gaming", lambda: j.gaming.pedir(not j.gaming.activo), j.gaming.activo),
                ("Modo privado", lambda: j.poner("privado.activo", not j.privacidad.activa), j.privacidad.activa), detener, None,
                *[("Volver a mi código de antes", self._codigo_de_antes, False)] * bool(propio.en_uso()), ("Salir", self.salir, False)]

    def _codigo_de_antes(self):
        """Desde el ícono: sirve aunque un cambio haya roto la ventana."""
        propio.volver("lo sacaste desde el ícono")
        self.despedirse(True)

    def _al_pasar_algo(self, e):
        tipo = e["tipo"]
        if tipo == "aviso_interno":
            logging.warning(e["texto"])
        elif tipo in ("gaming", "parada", "ajustes", "ensenanza"):
            j = self.orion
            self.bandeja.poner_texto("ORION (detenido)" if j.parada.activa else "ORION (te está mirando)" if j.ensenanza.activa else
                                     "ORION (modo privado)" if j.privacidad.activa else "ORION (modo gaming)" if j.gaming.activo else "ORION")
            if tipo == "ensenanza" and e["activo"] and not e["segundos"]:
                self.bandeja.globo("Te estoy mirando", "Haz la tarea con calma. Al final dime «terminé», o ábreme y toca Terminé.")
        elif tipo == "fin" and e["solo"] and e["estado"] not in ("cancelado", "en pausa") and not self.ventana.a_la_vista:
            self.bandeja.globo(f"{'Terminé' if e['estado'] == 'hecho' else 'No salió del todo'}: {e['pedido'][:50]}", e["respuesta"] or e["motivo"])
        elif tipo in ("aviso", "pausa") and not self.ventana.a_la_vista:
            self.bandeja.globo(e["titulo"], e["texto"])
        elif tipo in ("recordatorio", "permiso") and not self.ventana.a_la_vista:
            es_permiso = tipo == "permiso"
            titulo = "Recordatorio" if not es_permiso else "Necesito que me contestes" if e["categoria"] == "pregunta" else "Necesito tu permiso"
            self.bandeja.globo(titulo, e["accion" if es_permiso else "texto"])
            if not self.ventana.sigue and not self.orion.ajustes["silencio"]:  # con la ventana abierta, aunque esté minimizada, lo dice ella
                dicho = f"{titulo} para seguir." if es_permiso else f"{titulo}: {e['texto']}"
                threading.Thread(target=self.orion.boca.en_voz_alta, args=(dicho,), daemon=True).start()


# ---------- Una sola copia ----------

def _marcar(nombre):
    """Deja una marca en Windows. Devuelve si ya estaba."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes, k.CreateMutexW.restype = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p], ctypes.c_void_p
    k.CreateMutexW(None, False, nombre)  # Windows la borra cuando se cierra el programa
    return ctypes.get_last_error() == 183


def _hay_un_jarvis(huella):
    """Si está abierta la versión que se llamaba así, con estos mismos datos."""
    k = ctypes.WinDLL("kernel32")
    k.OpenMutexW.argtypes, k.OpenMutexW.restype = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p], ctypes.c_void_p
    return bool(k.OpenMutexW(0x100000, False, "Jarvis-" + huella))


def _al_abierto(ruta, espera=15):
    """Le manda un pedido al ORION que ya está abierto."""
    limite = time.monotonic() + espera
    while True:
        s = leer(SESION)
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(s["pid"])  # solo así Windows deja que se ponga adelante
            pedido = urllib.request.Request(f"http://127.0.0.1:{s['puerto']}/{ruta}", b"{}", {"X-Orion": s["llave"], "X-Jarvis": s["llave"]})
            red.en_esta_pc(pedido, 25).close()
            return
        except (KeyError, OSError):
            if time.monotonic() > limite:
                raise RuntimeError("ya está abierto, pero no responde. Ciérralo desde el Administrador de tareas y "
                                   "vuelve a abrirlo") from None
            time.sleep(0.3)


def _primera_version(pid):
    """No entiende pedidos, y sin su ventana tarda un par de minutos en irse. Guarda cada cambio al momento: no pierde nada."""
    return (Path(ventanas.ruta_de(pid)).parent / "_internal" / "ventana.html").is_file()


def _cerrar(abierto, carpeta, espera=25):
    """Le pide que se cierre y espera a que termine, junto con lo que quede de esa carpeta: así se pueden reemplazar los archivos."""
    dentro = os.path.normcase(os.path.abspath(carpeta)) + os.sep

    def quedan():
        return {pid for pid, exe in equipo.procesos().items() if exe in ("orion.exe", "jarvis.exe") and pid != os.getpid()
                and (pid == suyo or os.path.normcase(ventanas.ruta_de(pid)).startswith(dentro))}
    suyo, limite = leer(SESION).get("pid") if abierto else None, time.monotonic() + espera
    if abierto:
        _al_abierto("salir", 3)
    elif viejas := {pid for pid in quedan() if _primera_version(pid)}:
        Ventana.cerrar_anteriores()
        time.sleep(1)
        for pid in viejas & quedan():
            os.kill(pid, signal.SIGTERM)
    while quedan():
        if time.monotonic() > limite:
            raise RuntimeError("sigue abierto")
        time.sleep(0.1)


def _comprobar(taller=False):
    """Para el instalador: que dentro del programa no falte nada. No toca los datos del usuario."""
    import anthropic  # noqa: F401
    from herramientas import base, cargar
    from laboratorio import banco
    from memoria import Memoria
    from windows import controles, equipo, habla, salud
    cargar()
    with tempfile.TemporaryDirectory() as c:
        m = Memoria(Path(c) / "prueba.db")
        m.recordar("El proyecto se llama Faro", "proyecto")
        encontrado = m.recuerdos("faro")
        m.cerrar()
    controles.en_punto(1, 1)
    habla.boca()
    equipo.estado()
    salud.discos()
    faltan = [n for n in ("ventana/index.html", "ventana/orion.js", "ventana/paneles/ajustes.js", "ventana/estilo.css", "icono.ico", "config.json",
                          "extensiones_de_ejemplo/pomodoro.json", "laboratorio/imagenes/factura.png") if not (AQUI / n).is_file()]
    if inicio.ES_EXE and len(list((AQUI / "bibliotecas").glob("*.dll"))) < 4:
        faltan.append("bibliotecas")
    if inicio.ES_EXE and not (AQUI / "codigo/cerebro/decision.py").is_file():
        faltan.append("codigo")
    if taller and _en_el_taller() != "[2026, 5, 'á']":
        faltan.append("taller")
    if faltan or not encontrado or len(base.todas) < 40 or len(banco.cargar()) < 100:
        raise RuntimeError(f"faltan partes del programa: {', '.join(faltan) or 'módulos'}")


def _en_el_taller():
    """Una herramienta mínima, que usa un poco de todo lo que tiene que haber adentro."""
    from cerebro.trabajos import Trabajo
    from taller import correr
    return correr("import datetime, json, statistics\ndef hacer(x):\n    ano = datetime.datetime.strptime('3/2/2026', '%d/%m/%Y').year\n"
                  "    return str([ano, statistics.median([1, 5, 9]), json.loads(x)])", {"x": '"\\u00e1"'}, None, Trabajo("comprobar"))


def _anotar_errores(carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s", handlers=[
        RotatingFileHandler(carpeta / "errores.log", maxBytes=500_000, backupCount=1, encoding="utf-8")])
    faulthandler.enable(open(carpeta / "caida.log", "w", encoding="utf-8"))  # si se cierra de golpe, queda dónde
    threading.excepthook = lambda x: logging.error("En %s", x.thread and x.thread.name,
                                                   exc_info=(x.exc_type, x.exc_value, x.exc_traceback))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--sin-ventana", action="store_true")
    p.add_argument("--comprobar", action="store_true")
    p.add_argument("--mirar", default="")  # el instalador, antes de copiar nada: qué PC es y si ORION puede andar acá
    p.add_argument("--mudar", action="store_true")  # solo pasa los datos de Jarvis, y ya se hizo al empezar
    p.add_argument("--elegir", action="store_true")  # guarda el perfil y no descarga nada
    p.add_argument("--sin-internet-solo", action="store_true")  # eligió, al instalar, que no salga a internet si no se lo piden
    p.add_argument("--quitar-modelos", action="store_true")
    p.add_argument("--quitar-los-mios", action="store_true")  # los que no son de Ollama: esos no los usa nadie más
    p.add_argument("--quitar-claves", action="store_true")  # las contraseñas que guardó en Windows
    p.add_argument("--cerrar", action="store_true")
    p.add_argument("--carpeta", default=os.path.dirname(sys.executable))  # la del programa que hay que cerrar
    p.add_argument("--preparar", action="store_true")
    p.add_argument("--reparar", action="store_true")
    p.add_argument("--perfil", default="", choices=["", *componentes.PERFILES])
    p.add_argument("--modelos-en", default="")  # la carpeta que eligió para los modelos
    p.add_argument("--estado", default="")
    p.add_argument("--laboratorio", default="")
    p.add_argument("--despues-de", type=int, default=0)  # el ORION que se está cerrando
    a, _ = p.parse_known_args()
    _anotar_errores(Path(a.mirar).parent if a.mirar else CARPETA)
    if _NO_SE_PUDO:
        raise RuntimeError(_NO_SE_PUDO)
    if a.mudar:
        return None
    if a.comprobar:
        _comprobar(taller=True)
        if propio.en_uso():  # con el código cambiado, además de estar todo, tiene que andar
            import autocodigo
            autocodigo.ensayar()
        return None
    if a.mirar:
        problema = ""
        try:
            _comprobar()
        except Exception as e:
            logging.exception("No pasa la comprobación")
            problema = f"ORION no puede andar en esta PC: {e}"
        with tempfile.TemporaryDirectory() as vacia:  # así lee los ajustes del usuario sin crearle la carpeta
            return componentes.mirar_la_pc(Ajustes(Path(vacia)), Path(a.mirar), problema)
    if a.elegir:
        return componentes.Preparador(Ajustes()).elegir(a.perfil)
    if a.sin_internet_solo:
        ajustes = Ajustes()
        for clave, valor in SIN_SALIR_SOLO.items():
            ajustes.cambiar(clave, valor)
        return None
    if a.quitar_modelos or a.quitar_los_mios:
        return componentes.Preparador(Ajustes()).quitar_modelos(de_ollama=a.quitar_modelos)
    if a.quitar_claves:
        for c in credenciales.lista():
            credenciales.borrar(c["nombre"])
        credenciales.borrar_llaves()
        encerrado.olvidar()
        return None
    if a.laboratorio:  # lo abre el propio ORION, para probarse sin tocar nada de la PC
        from laboratorio import corrida
        return corrida.correr(Path(a.laboratorio))
    if a.preparar:
        _marcar("OrionPreparando")  # mientras exista, el instalador sabe que sigue trabajando
        return componentes.desde_el_instalador(Ajustes(), a.perfil, a.estado, a.reparar, a.modelos_en)
    _marcar("OrionAsistente")  # la mira el instalador para no pisar un programa abierto
    huella = hashlib.sha256(str(CARPETA).lower().encode()).hexdigest()[:16]
    abierto = _marcar("Orion-" + huella) or _hay_un_jarvis(huella)
    if a.cerrar:
        return _cerrar(abierto, a.carpeta)
    if abierto:
        return _al_abierto("mostrar")
    cargar_claves()
    return Programa().correr(not a.sin_ventana)


if __name__ == "__main__":
    try:
        codigo = main()
    except Exception as e:
        logging.exception("No pudo arrancar")
        if propio.no_abrio(e):
            logging.shutdown()
            os._exit(1)
        if os.environ.get("ORION_PROPIO"):
            logging.shutdown()
            os._exit(1)
        if not inicio.ES_EXE:
            raise
        if len(sys.argv) == 1 or "--despues-de" in sys.argv:
            dialogos.avisar_problema(f"ORION no pudo arrancar: {e}.")
        codigo = 1
    logging.shutdown()
    os._exit(codigo or 0)  # sin esperar a hilos que puedan estar leyendo de la red
