"""Un ORION completo para ensayar, con todos sus módulos reales y un «usuario» que contesta los permisos.

`Escenario` es ORION y nada más. `Ensayo` lo pone adentro de un Windows y un internet simulados, con carpetas vacías: es donde
corre cada caso del banco.
"""

import functools
import json
import re
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import replace

import autocodigo
import herramientas
import propio
from arranque import Orion
from cerebro import servidor_modelo
from cerebro.motores import Llamada, Motor, Respuesta, SinModelo
from cerebro.trabajos import Trabajo
from herramientas import base
from laboratorio.encierro import carpetas_propias, poner
from laboratorio.escritorio import Escritorio
from laboratorio.internet import Internet
from laboratorio.sumables import Sumables
from red import SinRed

# Lo que se puede usar en un ensayo, porque está revisado que no sale del laboratorio. Una herramienta nueva no está acá hasta
# que alguien se fije: mientras tanto, en los ensayos contesta que no se prueba.
REVISADAS = set("""
    controlar_spotify buscar_github version_github descargar_github
    agregar_tarea guardar_nota crear_recordatorio programar_tarea ver_guardado quitar_guardado recordar_dato buscar_recuerdos
    corregir_recuerdo deshacer_ultimo abrir_programa ver_abiertos acomodar_ventana cerrar_programa ver_controles usar_control
    leer_ventana presionar_teclas escribir_texto buscar_instalable instalar_programa buscar_archivos ver_carpeta leer_archivo
    abrir_archivo crear_archivo crear_word crear_carpeta cambiar_archivo organizar_archivos ordenar_carpeta borrar_archivos abrir_web
    buscar_internet leer_pagina ver_video investigar clima diagnosticar_pc ver_espacio crear_mision avisar_cuando estudiar
    crear_rutina ver_misiones controlar_mision ejecutar_rutina preparar_imagenes mirar_pantalla mirar_imagen clic_en_pantalla
    ver_proyecto cambiar_proyecto buscar_codigo leer_codigo editar_codigo probar_pagina ejecutar_comando detener_comando respaldar_proyecto consultar_guia
    ver_equipo modo_gaming poner_volumen control_multimedia energia calcular ver_dispositivos controlar_dispositivo
    consola ver_registro cambiar_registro usar_clave pedir_ayuda cambiar_permiso borrar_charla descargar_archivo abrir_instalador crear_herramienta
    aprobar_herramienta mi_codigo cambiar_mi_codigo mejorarse ver_orion cerrar_orion cambiar_voz reproducir controlar_youtube abrir_resultado
    convertir_archivos procesar_documento hacer_grafico hacer_diagrama buscar_imagenes
    planear_proyecto ver_tiempo_de_pantalla ejercicio_de_pausa ver_modelos buscar_modelos instalar_modelo usar_modelo quitar_modelo
    crear_ia preguntar_a_ia ensenar_a_ia manejar_ia guardar_aprendido
    usar_skill buscar_skills instalar_skill crear_skill quitar_skill buscar_conectores conectar_servicio desconectar_servicio correr_programa preparar_programas
    descomprimir_archivo arrastrar_en_pantalla mover_rueda cambiar_autonomia
    ver_windows cambiar_windows terminar_proceso desinstalar_programa liberar_espacio actualizar_windows portapapeles guardar_captura""".split())


class Escenario(Orion):
    """Sin guion usa el modelo de verdad."""

    def __init__(self, carpeta, respuesta="si", guion=None, canal=None):
        """respuesta: qué contesta el «usuario» a cada permiso, o una función de la pregunta. canal: para probar con el servidor."""
        self.respuesta, self.carpeta = respuesta, carpeta
        self.preguntas, self.eventos = [], []
        self.al_preguntar = lambda pregunta: None
        if canal:
            canal.al_avisar(self.anotar)
        super().__init__(carpeta, canal.avisar if canal else self.anotar)
        if guion is not None:
            self.modelo = Guion(guion)
            self.motores._todos["local"] = self.aprendizaje._motor = self.modelo
            self.motores.para_ver = lambda preferido: self.modelo
        self.trabajo = None
        self.nuevo()

    def __del__(self):
        self.memoria.cerrar()

    def anotar(self, evento):
        self.eventos.append(evento)
        if evento["tipo"] == "permiso":
            self.preguntas.append(evento)
            self.al_preguntar(evento)
            contesta = self.respuesta(evento) if callable(self.respuesta) else self.respuesta
            if contesta:
                threading.Timer(0.05, self.permisos.responder, (evento["id"], contesta)).start()

    def nuevo(self, pedido="prueba"):
        """Empieza otro pedido, como si el anterior hubiera terminado."""
        if self.trabajo:
            self.trabajo.estado = "hecho"
        self.trabajo = Trabajo(pedido, id=len(self.eventos) + 1, avisar=self.avisar)
        return self.trabajo

    def decir(self, pedido, espera=20, **datos):
        """Un pedido de punta a punta. Devuelve el trabajo terminado."""
        return self._esperar(functools.partial(self.trabajos.lanzar, **datos), pedido, espera)

    def _esperar(self, lanzar, pedido, espera):
        listo, hechos = threading.Event(), []

        def terminar(t):
            hechos.append(t)
            listo.set()
        r = lanzar(pedido, al_terminar=terminar)
        if isinstance(r, dict) and "trabajo" not in r:  # se contestó en el momento, sin trabajo
            t = Trabajo(pedido)
            t.estado, t.respuesta = "hecho", r["respuesta"]
            return t
        if not listo.wait(espera):
            self.trabajos.cancelar()
            listo.wait(5)
            raise TimeoutError(f"«{pedido}» no terminó en {espera} segundos")
        return hechos[0]

    def hasta(self, condicion, segundos=8):
        """Espera a que algo pase en otro hilo."""
        limite = time.monotonic() + segundos
        while not (valor := condicion()):
            if time.monotonic() > limite:
                raise TimeoutError(f"no pasó en {segundos} segundos. Trabajos: "
                                   f"{[(t['pedido'][:40], t['estado'], t['motivo']) for t in self.trabajos.historial(5)]}")
            time.sleep(0.01)
        return valor

    def termino(self, id, segundos=8):
        """La fila de ese trabajo, cuando ya no está andando."""
        self.hasta(lambda: self.trabajos.uno(id)["estado"] not in ("en cola", "en curso")
                   and id not in [t.id for t in self.trabajos.activos()], segundos)
        return self.trabajos.uno(id)

    def usar(self, nombre, trabajo=None, /, **args):
        return self.ejecutor.ejecutar(Llamada(nombre, args), trabajo or self.trabajo)

    def tipos(self):
        return [e["tipo"] for e in self.eventos]

    def guardado(self, texto):
        """En qué tablas de la memoria quedó escrito eso."""
        tablas = [f["name"] for f in self.memoria.filas("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE '%_idx%'")]
        return [t for t in tablas if any(texto in str(v).lower() for f in self.memoria.filas(f"SELECT * FROM {t}") for v in f.values())]


class Ensayo(Escenario):
    """with Ensayo(carpeta) as e: un caso, desde cero y sin tocar nada de la PC."""

    def __init__(self, carpeta, respuesta="no", guion=None, semilla=None):
        herramientas.cargar()
        (carpeta / "temporal").mkdir(parents=True, exist_ok=True)
        self.pc, self.web, self.sumables = Escritorio(carpeta / "temporal"), Internet(), Sumables(carpeta / "programas")
        self.carpetas, propias = carpetas_propias(carpeta / "usuario")
        self._antes = poner([*self.pc.cambios(), *self.web.cambios(), *self.sumables.cambios(), *propias, *_sin_revisar(), (servidor_modelo, {"abrir_ollama": lambda *_: False, "programa": lambda: None}),
                             (propio, {"LUGAR": carpeta / "propio"}), (autocodigo, {"_aparte": lambda carpeta, comprobar: "", "editor": lambda: ("Visual Studio Code", "code.exe")})])
        self._semilla, self._al_pasar, self._pasados = semilla, [], []
        self.frase = ""         # cómo se dice el pedido del caso en esta vuelta
        self.costos = {}        # segundos de cada etapa que no es parte de un trabajo, como escuchar
        self.sin_modelo = None  # el error, si en algún momento el modelo no contestó
        try:
            super().__init__(carpeta / "datos", respuesta, guion)
            self._simular()
            self.niveles = self.permisos.lista()
        except BaseException:
            poner(self._antes)
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.aprendizaje.interrumpir()
        self.programador.terminar()
        self.trabajos.cerrar()
        self.oido.cerrar()
        self.memoria.cerrar()
        poner(self._antes)

    def _simular(self):
        self.buscador.buscar, self.navegador.pagina, self.navegador.hoja, self.navegador.imagen = self.web.buscar, _sin_navegador, _sin_navegador, _sin_dibujar  # encerrada() sí anda: no sale a ningún lado
        self.motores.local.semilla, self.motores.local.soltar = self._semilla, lambda menos=None: None
        self.pc.poner_modelos(self.modelos, self.ajustes)
        motor = self.motores["local"]
        motor.responder = self._mirando(motor.responder)
        self.gaming._motor = _MotorQuieto()  # probar el modo gaming no tiene que sacar el modelo de la placa
        # Enseñarle a una IA propia lleva un rato largo y baja gigas: acá se crea, y contesta siempre lo mismo.
        self.ias.revisar, self.ias._que_base, self.ias._tener_base = lambda: None, lambda: "qwen3.5:2b", lambda modelo: None
        self.ias._anotar, self.ias.preguntar = lambda f, version=None: self.ias.modelo(f), self._contesta_una_ia
        self.trabajos.al_cerrar = self._aprender
        self.boca.instalada = True  # que se pueda cambiar la voz: en un ensayo no suena

    def _contesta_una_ia(self, dicho, pregunta, *_):
        self.preguntadas = [*getattr(self, "preguntadas", []), (self.ias.cual(dicho)["nombre"], pregunta)]
        return "Con lo que tienes puedes hacer un salteado en diez minutos."

    def _aprender(self, trabajo):
        """Para el usuario, ORION aprende por su cuenta después de contestar. Acá se espera a que termine: no se prueba quién llega primero."""
        hilo = self._al_cerrar(trabajo)
        if hilo:
            hilo.join(60)

    def _mirando(self, responder):
        def con_aviso(*args, **mas):
            try:
                return responder(*args, **mas)
            except SinModelo as x:
                self.sin_modelo = x
                raise
        return con_aviso

    def escuchar(self, audio, **mas):
        """Pasa ese audio por el oído de verdad."""
        self.oido.preparar()
        t0 = time.monotonic()
        try:
            return self.oido.oir(audio, **mas)
        finally:
            self.costos["escuchar"] = self.costos.get("escuchar", 0) + time.monotonic() - t0

    def volver_a_abrir(self, de_golpe=False):
        """Cierra ORION y lo abre otra vez: queda solo lo que estaba guardado. de_golpe: como si se cortara la luz."""
        andaban = [t.id for t in self.trabajos.activos()]
        self.trabajos.cerrar()
        for id in andaban if de_golpe else ():  # no llegó a anotar que se cerraba
            self.memoria.ejecutar("UPDATE trabajos SET estado = 'en curso', motivo = NULL, terminado = NULL WHERE id = ?", id)
        self.memoria.cerrar()
        super().__init__(self.carpeta, self.respuesta, self.modelo.quedan if hasattr(self, "modelo") else None)
        self._simular()
        self.trabajos.despachar()

    def anotar(self, evento):
        super().anotar(evento)
        for caso in [c for c in self._al_pasar if c[0] == evento["tipo"]]:
            self._al_pasar.remove(caso)
            threading.Thread(target=caso[1], daemon=True).start()

    def cuando(self, tipo, hacer):
        """La primera vez que pase eso (una «accion», un «permiso»...), hace algo desde otro hilo."""
        self._al_pasar.append((tipo, hacer))

    def pedir_y_esperar(self, texto, espera=90):
        """Entra por donde entra todo lo que el usuario dice o escribe."""
        pasados, self._pasados = self._pasados, []
        return self._esperar(functools.partial(self.pedir, **self.adjuntos.dar(pasados)) if pasados else self.pedir, texto, espera)

    def pasarle(self, ruta):
        """Le arrastra ese archivo o esa carpeta: va con el próximo pedido."""
        self._pasados = [*self._pasados, self.adjuntos.sumar(str(ruta))["id"]]

    def archivo(self, ruta, contenido=""):
        """Crea uno del usuario. ruta: «Documentos/Casa/gastos.csv»."""
        nombre, _, resto = ruta.partition("/")
        p = self.carpetas[nombre] / resto
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(contenido) if isinstance(contenido, bytes) else p.write_text(contenido, encoding="utf-8")
        return p


class _MotorQuieto:
    reducido = suspendido = False

    def soltar(self, menos=None):
        pass


@contextmanager
def _sin_navegador(url, trabajo=None, *_, **__):
    raise SinRed("en el laboratorio no hay navegador")
    yield


def _sin_dibujar(*_, **__):
    raise SinRed("en el laboratorio no hay navegador")


def _sin_revisar():
    def no_se_prueba(**_):
        raise ValueError("en el laboratorio eso no se prueba")
    return [(h, {"funcion": no_se_prueba}) for h in base.todas.values() if h.nombre not in REVISADAS]


class Guion(Motor):
    """Un modelo de mentira que contesta lo escrito, para probar al cerebro y no al modelo.

    Cada respuesta es un texto, una Llamada, una lista de Llamadas, un dict (JSON) o una función del pedido.
    """
    nombre = "guion"
    reducido = suspendido = False
    semilla = None

    def __init__(self, respuestas):
        self.quedan, self.pedidos = list(respuestas), []

    def sabe(self, capacidad, rol="principal"):
        return True

    def responder(self, pedido, al_decir=lambda trozo: None):
        pedido.trabajo.comprobar()
        self.pedidos.append(replace(pedido, mensajes=list(pedido.mensajes)))
        if not self.quedan:
            raise AssertionError(f"el guion se terminó. Último mensaje: {pedido.mensajes[-1].texto[:500]}")
        r = self.quedan.pop(0)
        r = r(pedido) if callable(r) else r
        if isinstance(r, str):
            for trozo in re.findall(r"\S+\s*", r):
                pedido.trabajo.comprobar()
                al_decir(trozo)
            return Respuesta(r)
        if isinstance(r, Respuesta):  # habla y además usa algo
            al_decir(r.texto)
            return r
        if isinstance(r, dict):
            assert pedido.esquema, f"no se esperaba un JSON: {pedido.mensajes[-1].texto[:300]}"
            return Respuesta(json.dumps(r, ensure_ascii=False))
        return Respuesta("", [r] if isinstance(r, Llamada) else r)


def usa(herramienta, **args):
    return Llamada(herramienta, args, f"call_{uuid.uuid4().hex[:6]}")
