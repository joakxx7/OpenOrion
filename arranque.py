"""Arma ORION: crea cada módulo y lo conecta con los demás. Acá se ve la arquitectura completa."""

import logging
import re
import threading
import time

import actualizar
import herramientas
import idiomas
import propio
import red
from adjuntos import Adjuntos
from ajustes import Ajustes
from boca import VOCES, Boca
from cerebro import decision
from celular import Celular
from cerebro.aprendido import Aprendido
from cerebro.aprendizaje import Aprendizaje
from cerebro.bienestar import Bienestar
from cerebro.cerebro import Cerebro
from cerebro.curiosidad import Curiosidad
from cerebro.ejecutor import Ejecutor
from cerebro.ensenanza import Ensenanza
from cerebro.habilidades import Habilidades
from cerebro.habitos import Habitos
from cerebro.investigacion import Investigador
from cerebro.motores import Motores
from cerebro.percepcion import Percepcion
from cerebro.planes import Planes
from cerebro.planificacion import Paso, Plan
from cerebro.programador import Programador
from cerebro.proyectos import Proyectos
from cerebro.resumen import Resumen
from cerebro.rutinas import Rutinas
from cerebro.trabajos import AL_DEJAR_DE_JUGAR, CORTADO, SIN_INTERNET, Trabajos
from conectores import Conectores
from creador import Creador
from cuaderno import Cuaderno
from extensiones import Extensiones
from gaming import Gaming
from guardia import Guardia
from herramientas import programas
from herramientas import proyectos as comandos
from herramientas.base import servicios
from ias import Ias
from laboratorio.evaluaciones import Evaluaciones
from mejoras import Mejoras
from memoria import abrir
from modelos import Modelos
from seguridad.parada import Parada
from seguridad.permisos import CATEGORIAS, Permisos
from seguridad.privacidad import Privacidad
from seguridad.registro import Registro
from skills import Skills
from taller import Taller
from voz import Oido
from web.buscadores import Buscador
from web.navegador import Navegador
from web.paginas import Lector
from windows import captura, carpetas, energia, entrada, equipo
from windows.medicion import Mediciones


class Orion:
    def __init__(self, carpeta, avisar):
        """carpeta: dónde viven los datos del usuario. avisar(evento): cómo se entera la ventana."""
        carpeta.mkdir(parents=True, exist_ok=True)
        herramientas.cargar()
        self.avisar = avisar
        self.salir = lambda reabrir=False: None  # lo pone el programa
        self.ajustes = Ajustes(carpeta)
        self.idioma, self.pais = equipo.idioma(self.ajustes["idioma"])
        self.memoria = abrir(carpeta / "orion.db", lambda texto: avisar({"tipo": "aviso_interno", "texto": texto}))
        self.memoria.importar(carpeta / "datos.json")
        # Hasta la 3.6.6 solo hablaba español: quien ya lo usaba así, con Windows en otro idioma, lo sigue teniendo en español hasta que lo cambie.
        if self.ajustes["idioma"] == "auto" and not self.idioma.startswith("es") and not self.memoria.meta("idioma_elegido") and self.memoria.filas("SELECT 1 FROM mensajes LIMIT 1"):
            self.ajustes.cambiar("idioma", "es")
            self.idioma, self.pais = equipo.idioma("es")
        self.memoria.meta("idioma_elegido", True)
        idiomas.poner(self.idioma)

        # Seguridad: no depende del modelo ni de las herramientas.
        self.parada = Parada(avisar)
        self.permisos = Permisos(carpeta / "permisos.json", avisar)
        self.privacidad = p = Privacidad(self.ajustes)
        self.memoria.guarda, self.memoria.recuerda, self.permisos.prohibido = p.guarda, p.recuerda, p.prohibe
        captura.impedida = lambda: p.sin_pantalla
        self.registro = Registro(self.memoria, avisar)
        self.ejecutor = Ejecutor(self.permisos, self.registro, self.parada)

        # ORION Brain
        self.motores = Motores(self.ajustes)
        self.gaming = Gaming(self.ajustes, self.motores.local, avisar)
        self.habilidades = Habilidades(self.memoria, avisar)
        self.habitos = Habitos(self.memoria, avisar)
        self.planes = Planes(self.memoria)
        self.bienestar = Bienestar(self.memoria, self.ajustes, self.gaming, avisar)
        self._dejo_de_jugar = time.monotonic()
        self.celular = Celular(self, avisar)
        self.resumen = Resumen(self.memoria, self.ajustes, self.gaming, self.bienestar, avisar)
        self.proyectos = Proyectos(self.memoria, carpeta, avisar)
        self.aprendizaje = Aprendizaje(self.memoria, self.motores.local, self.ajustes, self.habilidades, avisar)
        percepcion = Percepcion(self.memoria, self.gaming, self.proyectos, self.privacidad)
        self.adjuntos = percepcion.adjuntos = Adjuntos(self.proyectos, lambda: {**carpetas.autorizadas(self.ajustes["carpetas"]), **self.proyectos.carpetas()})
        self.cerebro = Cerebro(self.motores, self.ejecutor, percepcion, self.memoria, self.ajustes, self.aprendizaje, self.habilidades,
                               self.idioma, self.pais)
        # Internet: el navegador es propio y no tiene las sesiones del usuario.
        self.navegador = Navegador(carpeta / "navegador")
        self.buscador, self.lector = Buscador(self.ajustes), Lector(self.memoria, self.navegador)
        self.buscador.privadas = lambda: [p["nombre"] for p in self.proyectos.lista()]
        self.investigador = Investigador(self.memoria, self.motores, self.buscador, self.lector, self.navegador, equipo.resumen())

        self.trabajos = Trabajos(self.memoria, self.ajustes, self.parada, avisar)
        self.trabajos.atender, self.trabajos.al_cerrar = self.cerebro.atender, self._al_cerrar
        self.trabajos.preparar_charla = self.cerebro.preparar_charla
        self.rutinas = Rutinas(self.memoria, self.trabajos, self.gaming, avisar)
        self.ensenanza = Ensenanza(avisar, self.trabajos.despachar)
        # Mientras el usuario muestra algo, que nadie más mueva las ventanas.
        self.trabajos.leer_plan = Plan.leer
        self.trabajos.hay_que_esperar = lambda: self.gaming.activo or self.ensenanza.activa
        self.rutinas.hay_que_esperar = lambda: self.ensenanza.activa
        self.gaming.al_cambiar(self._por_el_juego)
        self.programador = Programador(self.memoria, self.trabajos, self.rutinas, avisar)
        self.programador.temprano = self.habitos.temprano
        self.oido = Oido(self.ajustes, self.idioma, lambda: [x["nombre"] for x in (*self.rutinas.lista(), *self.proyectos.lista())])
        self.gaming.al_cambiar(self.oido.reducir)
        self.boca = Boca(self.ajustes)
        self.gaming.al_cambiar(self.boca.reducir)
        self.mediciones = Mediciones(self.memoria, carpeta, self.gaming)
        self.guardia = Guardia(self.memoria, self.ajustes, self.gaming, avisar)
        self.versiones = actualizar.Vigia(self.memoria, self.ajustes, self.gaming, avisar)
        self.extensiones = Extensiones(self.memoria, carpeta, avisar)
        self.taller = Taller(self.memoria, self.motores, carpeta, avisar)
        self.skills = self.cerebro.skills = Skills(self.memoria, self.motores, carpeta, avisar)
        self.conectores = Conectores(self.memoria, carpeta, avisar)
        self.evaluaciones = Evaluaciones(self.memoria, self.ajustes, carpeta, self.motores, self.gaming, self.trabajos, self.parada, avisar)
        self.mejoras = Mejoras(self.memoria, self.ajustes, self.motores, self.evaluaciones, self.gaming, self.trabajos, self.parada, avisar)
        self.modelos = Modelos(self.memoria, self.ajustes, self.motores, self.evaluaciones, self.gaming, self.trabajos, self.parada, avisar)
        self.modelos.poner = self.poner
        self.ias = Ias(self.memoria, self.ajustes, self.motores, self.evaluaciones, self.gaming, self.trabajos, self.parada, avisar, carpeta, self.idioma, self.pais)
        self.ias.poner, self.modelos.apodos, self.cerebro.al_borrar, percepcion.ias = self.poner, self.ias.apodos, self.ias.olvidar_lo_hablado, self.ias
        self.ias.otro_trabaja, self.modelos.otro_trabaja = lambda: self.modelos.trabajando or self.mejoras.trabajando, lambda: self.ias.trabajando
        self.aprendido = Aprendido(self.memoria, self.habilidades)
        self.creador = Creador(carpeta / "creador", self.ajustes, lambda: self.motores.local.soltar(), lambda: self.gaming.activo)
        self.cuaderno = Cuaderno(self.memoria, carpeta)  # después de los demás: mira las tablas que ellos crean
        self.cuaderno.ocupado = lambda: self.trabajos.ocupado or self.gaming.activo
        self.curiosidad = Curiosidad(self.memoria, self.ajustes, self.motores, self.investigador, self.proyectos, self.gaming, self.trabajos, self.parada)
        self.curiosidad.otro_trabaja = lambda: bool(self.modelos.trabajando or self.mejoras.trabajando or self.ias.trabajando or self.evaluaciones.en_marcha() or self.ensenanza.activa)
        self.trabajos.al_empezar = self._ceder_el_modelo

        self.parada.al_parar(self.trabajos.cancelar)
        self.parada.al_parar(entrada.soltar_todo)
        self.parada.al_parar(self.navegador.cerrar)
        self.parada.al_parar(self.ensenanza.cortar)
        self.parada.al_parar(comandos.parar_todos)
        self.parada.al_parar(self.evaluaciones.cortar)
        self.parada.al_parar(self.mejoras.interrumpir)
        self.parada.al_parar(self.modelos.interrumpir)
        self.parada.al_parar(self.ias.interrumpir)
        self.parada.al_parar(self.curiosidad.ceder)
        self.parada.al_parar(self.conectores.cerrar)
        self.parada.al_parar(self.creador.cortar)
        self.parada.al_reanudar(self._al_reanudar)
        servicios.__dict__.update(adjuntos=self.adjuntos, memoria=self.memoria, ajustes=self.ajustes, registro=self.registro,
                                  permisos=self.permisos, parada=self.parada, motores=self.motores, gaming=self.gaming,
                                  navegador=self.navegador, buscador=self.buscador, lector=self.lector, investigador=self.investigador,
                                  trabajos=self.trabajos, habilidades=self.habilidades, rutinas=self.rutinas,
                                  proyectos=self.proyectos, mediciones=self.mediciones, ejecutor=self.ejecutor, cerebro=self.cerebro,
                                  taller=self.taller, skills=self.skills, conectores=self.conectores, mejoras=self.mejoras, modelos=self.modelos, ias=self.ias, aprendido=self.aprendido, creador=self.creador, habitos=self.habitos, planes=self.planes, bienestar=self.bienestar,
                                  programa=self)
        self._cortar, self._proxima_red = threading.Event(), 0

    def empezar(self):
        self.memoria.limpiar_charlas(self.ajustes["dias_charlas"])
        self.memoria.respaldar()
        self.programador.empezar()
        self.trabajos.despachar()
        logging.getLogger().addHandler(self.mejoras.vigia)
        threading.Thread(target=self._vigilar, daemon=True, name="vigilar").start()
        threading.Thread(target=programas.preparar, daemon=True, name="programas").start()

    def _vigilar(self):
        """Cada pocos segundos: si se abrió un juego, si hay modelos que ya no hacen falta y si toca mirar la salud de la PC."""
        while not self._cortar.is_set():
            try:
                self.gaming.revisar()
                energia.mantener_despierta(energia.enchufada() and (self.trabajos.ocupado or self.modelos.trabajando or self.ias.trabajando or bool(self.evaluaciones.en_marcha())))
                if not self.trabajos.activos():
                    self.motores.local.hacer_lugar()
                self.oido.descansar()
                self.boca.descansar()
                self.navegador.descansar()
                self.conectores.descansar()
                self.guardia.revisar()
                self.versiones.revisar()
                self.bienestar.revisar()
                self.resumen.revisar()
                self.lo_de_despues_de_jugar()
                self.celular.revisar()
                self.evaluaciones.revisar()
                if not self.ias.trabajando:
                    self.mejoras.revisar()
                self.modelos.revisar()
                self.ias.revisar()
                self.aprendido.revisar()
                self.cuaderno.revisar()
                self.curiosidad.revisar()
                self.revisar_internet()
                if propio.por_volver and not self.trabajos.ocupado and not self.gaming.activo:  # un cambio de su código dio un error: se reinicia con lo de antes
                    self.salir(True)
                    return
            except Exception as e:  # un tropiezo no puede dejarlo sin vigilar
                self.avisar({"tipo": "aviso_interno", "texto": f"Vigilancia: {e}"})
            self._cortar.wait(4)

    def _ceder_el_modelo(self):
        """Empieza un pedido: lo que ORION hace por su cuenta espera."""
        self.evaluaciones.ceder()
        self.mejoras.interrumpir()
        self.modelos.ceder()
        self.ias.ceder()
        self.curiosidad.ceder()

    def revisar_internet(self, cada=60):
        """Si una misión se detuvo porque no había internet, sigue cuando vuelve."""
        if time.monotonic() >= self._proxima_red and not self.parada.activa and self.trabajos.en_pausa(SIN_INTERNET):
            self._proxima_red = time.monotonic() + cada
            if red.hay_internet():
                self.trabajos.seguir(motivo=SIN_INTERNET)

    def terminar(self):
        self._cortar.set()
        self.celular.terminar()
        self.modelos.cerrar()
        self.ias.cerrar()
        self.creador.cortar()
        self.evaluaciones.cerrar()
        self.ensenanza.cortar()
        self.programador.terminar()
        self.trabajos.cerrar()
        comandos.parar_todos()
        self.oido.cerrar()
        self.boca.cerrar()
        self.navegador.cerrar()
        self.conectores.cerrar()
        self.motores.local.apagar()  # devuelve la memoria de video
        self.bienestar.asentar()
        self.cuaderno.cerrar()
        self.memoria.asentar()

    def _al_cerrar(self, trabajo):
        """Terminó un trabajo: queda anotado en su proyecto, y se aprende de cómo salió. En modo privado, nada de eso."""
        if trabajo.reservado or not self.memoria.guarda():
            return None
        self.proyectos.despues(trabajo)
        self.habitos.despues(trabajo)
        self.bienestar.salio(trabajo)
        self.ias.despues(trabajo)
        return self.aprendizaje.despues(trabajo)

    def _por_el_juego(self, activo):
        """Lo que va por su cuenta y usa el modelo se detiene mientras dure el juego, y después sigue solo."""
        if activo:
            self.ensenanza.cortar("empezó un juego")
            self.trabajos.pausar(motivo="modo gaming", ya=True, livianos=False)
            self.memoria.meta("jugaba", True)
        elif not self.parada.activa:
            self.trabajos.seguir(motivo="modo gaming")
            self._dejo_de_jugar = time.monotonic()

    def lo_de_despues_de_jugar(self, tras=120):
        """Empieza lo que dejó para cuando terminara. Espera un par de minutos: quizá solo minimizó el juego. También si ORION se cerró con el juego abierto."""
        if self.gaming.activo or self.parada.activa or time.monotonic() - self._dejo_de_jugar < tras or not self.memoria.meta("jugaba"):
            return 0
        self.memoria.meta("jugaba", False)
        return self.trabajos.seguir(motivo=AL_DEJAR_DE_JUGAR)

    def _para_cuando_no_juegue(self, que, ultimo, datos):
        """Lo deja anotado y contesta. que: «» si es lo último que pidió."""
        if not self.memoria.guarda():
            return "En modo privado no puedo dejarlo anotado. Pídemelo cuando salgas de ahí."
        que = que or str(ultimo.get("pedido") or "")
        if not que or que.startswith("["):
            return "¿Qué quieres que haga cuando termines?"
        aviso = decision.aviso_suelto(que)
        self.trabajos.postergar(que, AL_DEJAR_DE_JUGAR, Plan(que, [Paso(f"Me pediste que te recuerde esto: {aviso}", tipo="decir")], fijo=True) if aviso else None, **datos)
        return f"Anotado: «{que[:120]}». " + ("Lo hago un par de minutos después de que cierres el juego." if self.gaming.activo else "Lo hago cuando termines de jugar, o cuando me digas «ya terminé de jugar».")

    def _al_reanudar(self):
        self._por_el_juego(self.gaming.activo)  # el juego pudo terminar mientras estaba detenido
        self.trabajos.despachar()

    # ---------- Ajustes que cambia el usuario ----------

    def poner(self, clave, valor):
        """Cambia un ajuste, con todo lo que arrastra. Ninguna herramienta llega acá: el modelo no puede hacerlo."""
        guardaba = self.memoria.guarda()
        self.ajustes.cambiar(clave, valor)
        if clave.startswith("gaming."):
            self.gaming.revisar()
        if clave == "motor" and valor != "local":
            self.motores.local.dejar()
        if clave == "celular.activo":
            self.celular.revisar(ya=True)
        if clave.startswith("modelos.oido") or clave in ("limites.hilos", "gaming.hilos") or self.privacidad.sin_microfono:
            self.oido.cerrar()
        if self.privacidad.sin_pantalla:
            self.ensenanza.cortar("entraste en modo privado")
        if clave == "idioma":
            self.idioma, self.pais = equipo.idioma(self.ajustes["idioma"])
            idiomas.poner(self.idioma)
            for quien in (self.cerebro, self.ias):
                quien._idioma, quien._pais = self.idioma, self.pais
            self.oido.en_idioma(self.idioma)
        otra = self.memoria.guarda() != guardaba or clave in ("personalidad", "detalle", "trato", "idioma") and self.cerebro.con_claude
        if otra:  # lo de una charla privada no pasa a la siguiente, ni al revés
            self.cerebro.charla_nueva()
        self.avisar({"tipo": "ajustes", "ajustes": self.ajustes.editables(), "charla_nueva": otra})

    def _cambiar_modo(self, clave, valor):
        """«Modo privado», «respondeme más corto»: lo pidió el usuario con sus palabras. Devuelve qué se le contesta."""
        if clave == "voz":
            return self.cambiar_voz(valor)
        if clave in ("bolita.tamano", "bolita.transparencia"):  # el valor es cuánto más, o cuánto menos
            antes, (minimo, maximo) = self.ajustes[clave], self.ajustes.opciones(clave)
            nuevo, como = max(minimo, min(maximo, antes + valor)), {"bolita.tamano": ("más grande", "más chica"), "bolita.transparencia": ("más transparente", "menos transparente")}[clave][valor < 0]
            if nuevo == antes:
                return f"La bolita ya no puede ser {como}."
            self.poner(clave, nuevo)
            return f"Listo, la bolita quedó {como}."
        if clave == "bolita.forma" and valor != self.ajustes[clave]:
            self.poner(clave, valor)
            return "Listo, la bolita cambia de forma sola según lo que esté haciendo." if valor == "sola" else "Listo, le cambié la forma a la bolita."
        if self.ajustes[clave] == valor:
            return "Ya estaba así."
        if clave in ("circulo.color", "circulo.estilo"):
            self.poner(clave, valor)
            return "Listo, cambié de color. La bolita también." if clave == "circulo.color" else "Listo, cambié de estilo."
        self.poner(clave, valor)
        if clave == "privado.activo":
            if not valor:
                return "Listo, salí del modo privado. Lo que hablamos ahí no quedó guardado." if self.ajustes["privado.memoria"] else "Listo, salí del modo privado."
            apaga = self.privacidad.que_apaga()
            que = ": " + (f"{', '.join(apaga[:-1])} y {apaga[-1]}" if len(apaga) > 1 else apaga[0]) if apaga else ""
            return f"Modo privado{que}. Para salir, escribe «salir del modo privado» o toca la marca de arriba."
        return {"trato": {"señor": "Como diga, señor.", "señora": "Como diga, señora.", "": "Listo, sin tratamientos."},
                "bolita.cuando": {"siempre": "Listo, la bolita queda siempre a la vista cuando mi ventana no lo está.", "nunca": "Listo, la bolita no sale más. Para que vuelva, dime «mostrá la bolita».",
                                  "hablar": "Listo, la bolita aparece cuando me hablas con mi ventana en segundo plano."},
                "silencio": {True: "De acuerdo, te contesto solo por escrito.", False: "Listo, vuelvo a hablar."},
                "personalidad": {"clasica": "Listo, vuelvo a ser el de siempre.", "profesional": "Entendido. Desde ahora, tono profesional.",
                                 "relajada": "Dale, más relajado entonces.", "tecnica": "Hecho: desde ahora, más técnico y con datos precisos.",
                                 "gaming": "¡Vamos! Modo compañero de equipo."},
                "detalle": {"auto": "Listo: corto cuando alcanza, y con detalle cuando hace falta.", "breve": "Listo, corto.", "normal": "Listo, respuestas normales.",
                            "detallado": "De acuerdo, desde ahora te explico las cosas con más detalle."}}[clave][valor]

    def cambiar_voz(self, cual="otra"):
        """Usa una voz base, rota entre ellas o elige un perfil local por su nombre."""
        if not self.boca.disponible:
            return "Para eso falta instalar mi voz. Está en Ajustes, en Componentes."
        perfiles = {"relator": "Relator deportivo", "calma": "Calma", "narrador": "Narrador"}
        if cual in perfiles:
            self.poner("voz", cual)
            return f"Seleccioné la voz {perfiles[cual]}."
        ahora = int(self.ajustes["voz"]) if self.ajustes["voz"].isdigit() else -1
        entre = {"grave": range(5, VOCES), "aguda": range(5)}.get(cual, range(VOCES))
        nueva = int(cual) if cual.isdigit() else next((n for n in entre if n > ahora), entre[0])
        self.poner("voz", str(min(nueva, VOCES - 1)))
        return f"Listo, ahora hablo así. Es la voz {nueva + 1} de {VOCES}."

    # ---------- Lo que dice el usuario ----------

    def opinar(self, id, valor, nota=""):
        """Cómo salió, según el usuario: corrige lo que ORION haya aprendido de ese trabajo."""
        self.habilidades.opinion(self.trabajos.valorar(id, valor, nota), valor)
        if valor < 0:
            self.ias.descartar(id)

    def _opina(self, texto):
        valor = decision.opina(texto) if self.memoria.guarda() else 0
        ultimo = next(iter(self.trabajos.historial(1, "charla")), None) if valor else None
        if ultimo and ultimo["terminado"] and ultimo["estado"] != "cancelado":
            self.opinar(ultimo["id"], valor, texto if valor < 0 else "")

    def ensenar(self, nombre=""):
        """Empieza a mirar lo que hace el usuario, para convertirlo en una rutina."""
        if self.parada.activa:
            raise ValueError("ORION está detenido. Reanúdalo para seguir.")
        if self.gaming.activo:
            raise ValueError("no miro la pantalla mientras juegas o transmites")
        if self.privacidad.sin_pantalla:
            raise ValueError("en modo privado no miro la pantalla")
        if any(t.estado != "esperando" for t in self.trabajos.activos()):
            raise ValueError("espera a que termine lo que estoy haciendo, y empezamos")
        self.ensenanza.empezar(nombre)

    def usar_habilidad(self, id, simulado=False):
        h = self.habilidades.una(id)
        return self.trabajos.lanzar(h["cuando"], plan=self.habilidades.como_plan(id), simulado=simulado, habilidad=id)

    def pedir(self, texto, simulado=False, **datos):
        r = self._pedir(texto, simulado, **datos)
        return {**r, "respuesta": idiomas.t(r["respuesta"])} if r.get("respuesta") else r

    def _pedir(self, texto, simulado=False, **datos):
        """Atiende algo dicho o escrito. Devuelve {"trabajo": n} o {"respuesta": texto}. En datos, suelto: lo oyó sin que lo nombraran, y puede no ser para él."""
        texto = "\n".join(" ".join(x.split()) for x in texto.strip().splitlines())
        if not texto:
            raise ValueError("no dijiste nada")
        orden = idiomas.entender(texto) or texto  # las órdenes cortas en inglés o en portugués, como se dicen en español
        lejos = datos.get("celular")  # desde el celular no se aprueba ni se cambia nada de lo que cuida
        if lejos and self.ensenanza.activa:
            return {"respuesta": "Estoy mirando lo que haces en la PC. Termina eso primero."}
        if self.ensenanza.activa:
            if not decision.termino_de_mostrar(orden) and not decision.es_parar(orden):
                return {"respuesta": "Te estoy mirando. Cuando acabes, dime «terminé»."}
            n = len(self.ensenanza.terminar())
            return {"respuesta": f"Listo, anoté {n} paso{'s' * (n != 1)}. Revísalos y guarda la rutina." if n else
                    "Listo, pero no llegué a ver ningún paso."}
        if decision.es_parar(orden):
            todo = "todo" in decision.normal(orden)
            paro = (self.trabajos.cancelar if todo else self.trabajos.cancelar_charla)()
            siguen = [] if paro else self.trabajos.activos()
            return {"respuesta": "Listo, paré." if paro else
                    f"Sigo con «{siguen[0].pedido[:60]}». Si quieres que corte eso, dime «pará todo»." if siguen else "De acuerdo.",
                    "parar": True}
        pendientes = self.permisos.pendientes()
        si = decision.si_o_no(orden) if pendientes else None
        ultimo = next(iter(self.trabajos.historial(1, "charla")), {})
        if si and lejos:
            return {"respuesta": "Eso se aprueba con un clic en la PC."}
        if si is not None:
            trabajo = pendientes[0].get("trabajo")
            # Un rechazo único también vale desde el celular, aunque no venga el trabajo.
            if len(pendientes) > 1 or (si and (trabajo is None or ultimo.get("id", 0) > trabajo or any(
                    t.origen == "charla" and t.id != trabajo for t in self.trabajos.activos()))):
                return {"respuesta": "Hay varios pedidos. Elige en la pantalla a cuál le respondes."}
            return self._confirmar(pendientes[0], si)
        if "oido" in datos and re.fullmatch(r"\W*(?:no\W*)+", decision.normal(orden)) and not str(ultimo.get("respuesta") or "").rstrip().endswith("?"):
            return {"respuesta": ""}  # un «no, no» suelto cerca del micrófono no pide nada
        if datos.pop("suelto", False) and not self.rutinas.por_frase(texto) and not self.cerebro.es_para_mi(texto, decision.pregunto(ultimo.get("respuesta"))):
            return {"respuesta": "", "ajeno": True}  # alguien habla cerca del micrófono, y no con él
        if decision.que_siga(orden) and not lejos and self.trabajos.en_pausa(CORTADO):
            n = self.trabajos.seguir(motivo=CORTADO)
            return {"respuesta": "Sigo con lo que quedó a medias." if n == 1 else f"Sigo con los {n} encargos que quedaron a medias."}
        if decision.que_siga(orden) and ultimo.get("pedido") and ultimo["estado"] in ("cancelado", "interrumpido"):
            texto = ultimo["pedido"]
        if decision.pide_resumen(orden):
            return {"respuesta": self.resumen.del_dia()}
        cambio = decision.modo(orden)
        if cambio and lejos and cambio[0].startswith("privado."):
            return {"respuesta": "Eso cámbialo en la PC."}
        if cambio:
            return {"respuesta": self._cambiar_modo(*cambio)}
        if decision.que_se_luzca(texto) and not lejos:
            self.avisar({"tipo": "lucirse"})
            return {"respuesta": "Mira, estas son algunas de mis formas."}
        que = decision.ensenar(texto)
        if que is not None and lejos:
            return {"respuesta": "Para eso tienes que estar en la PC."}
        if que is not None:
            self.ensenar(que)
            return {"respuesta": "De acuerdo, te miro. Hazlo con calma y al final dime «terminé»."}
        if not datos.get("adjuntos"):
            luego = decision.al_dejar_de_jugar(texto)
            if luego is not None:
                return {"respuesta": self._para_cuando_no_juegue(luego, ultimo, {})}
            if decision.dejo_de_jugar(texto) and self.trabajos.en_pausa(AL_DEJAR_DE_JUGAR):
                self.memoria.meta("jugaba", False)
                self.gaming.pedir(False, por_ahora=True)  # así usa el modelo grande, aunque el juego siga abierto
                n = self.trabajos.seguir(motivo=AL_DEJAR_DE_JUGAR)
                return {"respuesta": f"Dale, me pongo con {'lo que dejaste' if n == 1 else f'las {n} cosas que dejaste'} para ahora."}
        self._opina(texto)
        self.bienestar.oir(texto)
        ensayo = idiomas.ensayo(texto) or decision.simular(texto)
        texto, simulado = ensayo or texto, bool(simulado or ensayo)
        rutina = self.rutinas.por_frase(texto)
        if rutina:
            return {"trabajo": self.rutinas.lanzar(rutina[0]["id"], simulado=simulado, dichos=rutina[1], **datos).id}
        return {"trabajo": self.trabajos.lanzar(texto, simulado=simulado, **datos).id}

    def _confirmar(self, pregunta, si):
        """Lo delicado se confirma solo con un clic: una voz en la tele no puede autorizarlo."""
        if si and CATEGORIAS[pregunta["categoria"]].siempre_pregunta:
            return {"respuesta": "Para eso necesito que lo confirmes con un clic."}
        self.permisos.responder(pregunta["id"], "si" if si else "no")
        return {"respuesta": ""}
