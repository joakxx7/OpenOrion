"""ORION Brain: coordina todos los módulos para atender un pedido de principio a fin.

percibir → decidir → recordar cómo se hace → planificar o actuar → verificar → responder → aprender
"""

import contextlib
import re
import threading
import time
from bisect import bisect_left

import idiomas

from cerebro import conocidos, decision, nubes, oficio, ordenes, razonamiento
from cerebro.motores import ErrorMotor, Llamada, Mensaje, SinClave
from cerebro.planificacion import Paso, Plan, Planificador
from cerebro.razonamiento import Charla, Razonador
from cerebro.trabajos import Cancelado, Trabajo
from cerebro.verificacion import Dicho, comienzo, frases, respaldada, sin_contar
from herramientas import base, capacidades, programas
from memoria import ahora, normal, parecido, tapar

# En modo gaming piensa un modelo chico en el procesador: con pocas herramientas responde antes y mejor.
_ESENCIALES = {"agregar_tarea", "crear_recordatorio", "ver_guardado", "quitar_guardado", "guardar_nota", "abrir_programa",
               "poner_volumen", "control_multimedia", "clima", "calcular", "modo_gaming"}
_CON_EL_JUEGO = ("Eso ahora no puedo hacerlo bien: con el modo gaming uso un modelo chico, para dejarle la placa al juego. Dime «hacelo cuando termine de jugar» "
                 "y queda anotado, o «desactivá el modo gaming» y lo hago ya.")


def _le_queda_grande(pedido):
    """Si pide algo para lo que el modelo chico no tiene con qué: guardaba una nota y decía que había creado la imagen."""
    if "?" in pedido or not decision.ordena(pedido):
        return False
    falta = decision.sin_atender(pedido, [])
    primero = bool(falta) and normal(pedido).find(normal(falta[0])) < 12  # «recordame mandar el informe» sí; «creá una imagen y guardala», no
    if primero and decision.con_que(falta[:1], pedido) & _ESENCIALES:
        return False
    return bool(falta) or any(not set(capacidades.GRUPOS[g].herramientas) & _ESENCIALES for g in capacidades.grupos_de(pedido) if g in capacidades.GRUPOS)


_QUE_REPITA = re.compile(r"\b(repet\w*|repit\w*|de nuevo|otra vez|que dijiste|no (te )?(escuche|entendi|oi))\b")


class Cerebro:
    def __init__(self, motores, ejecutor, percepcion, memoria, ajustes, aprendizaje, habilidades, idioma, pais):
        self._motores, self._ejecutor, self._percepcion = motores, ejecutor, percepcion
        self._memoria, self._ajustes, self._aprendizaje = memoria, ajustes, aprendizaje
        self._habilidades = habilidades
        self._razonador = Razonador(ejecutor)
        self._planificador = Planificador(self._razonador, ajustes, ejecutor)
        self._idioma, self._pais = idioma, pais
        self._sin_claude = False  # si ya le avisó que falta la clave
        self._avise_relevo = -1e9  # cuándo le avisó que la IA de internet no podía atender
        self.al_borrar = lambda: None  # si alguien más guarda algo de lo que se habló
        self.skills = None             # las pone arranque.py
        self._candado = threading.Lock()
        self.charla_nueva()

    def charla_nueva(self):
        with self._candado:
            self._reiniciar_turnos([])
            self._fijas = {}    # herramientas de cada motor de internet: no cambian durante la charla
            self._memoria.charla_nueva()

    def seguir_charla(self, id):
        """Vuelve a una charla guardada, con lo último que se dijeron: lo próximo que pida sigue desde ahí."""
        turnos = []
        for m in self._memoria.una_charla(id)[-24:]:
            if m["rol"] == "usuario":
                turnos.append([Mensaje("usuario", m["texto"])])
            elif turnos:
                turnos[-1].append(Mensaje("orion", m["texto"]))
        with self._candado:
            self._reiniciar_turnos([t for t in turnos if len(t) > 1])
            self._fijas = {}
            self._memoria.seguir_charla(id)

    def borrar_charlas(self, todas=False):
        """La de ahora, o todas las guardadas. Quedan los recuerdos y las misiones que no terminaron."""
        esta = self._memoria.charla
        self.charla_nueva()
        if todas:
            self.al_borrar()
            self._memoria.ejecutar("DELETE FROM mensajes")
            self._memoria.ejecutar("UPDATE trabajos SET pedido = '[borrado]', respuesta = NULL, plan = NULL, motivo = NULL, nota = NULL, "
                                   "datos = '{}' WHERE estado NOT IN ('en curso', 'en cola', 'en pausa')")
        else:
            self._memoria.borrar_charla(esta)
        self._memoria.respaldar(ya=True)

    @property
    def con_claude(self):
        """Si en esta charla ya habló Claude: necesita que las instrucciones y lo dicho no cambien hasta que empiece otra."""
        return bool(self._fijas)

    def calentar(self):
        """El usuario está por pedir algo: que el modelo local ya esté listo."""
        local = self._motores.local
        siempre = self._herramientas(local, local.reducido)
        local.calentar(self._sistema(local), siempre, len(siempre))

    def es_para_mi(self, texto, pregunto=False):
        """Lo oyó sin que lo nombraran, porque seguía atento después de contestar. Si no está claro lo decide el modelo, con la charla a la vista.
        pregunto: había terminado con una pregunta, y una frase corta puede ser la respuesta."""
        orden = idiomas.entender(texto)
        claro = decision.le_hablan(orden or texto) if orden or idiomas.actual() == "es" else None if len(texto.split()) > 2 else False
        if pregunto and not claro:
            if idiomas.actual() == "es" and decision.otro_idioma(texto):
                return False
            if len(texto.split()) <= 4:
                return True
            claro = None
        if claro is not None:
            return claro
        local, r = self._motores["local"], None
        if self._ajustes["motor"] == "local" and not local.reducido and local.libre:  # si está pensando otra cosa, no se lo hace esperar
            vistas = self._herramientas(local, False)  # las mismas de siempre: así lo que ya leyó le sirve
            c = Charla(Trabajo(texto), local, self._sistema(local), vistas, self._historial(local), fijas=capacidades.fijas(vistas))
            with self._candado:
                antes, dije = (self._turnos[-1][0].texto, self._turnos[-1][-1].texto) if self._turnos else ("", "")
            r = c.pedir_json(razonamiento.LE_HABLAN.format(antes=antes[:200], dije=dije[:300], texto=texto[:300]), razonamiento.LE_HABLAN_DICE, 200)
        return bool(r.get("para_ti")) if isinstance(r, dict) else pregunto or decision.parece_orden(texto) or "?" in texto

    def _sistema(self, motor):
        if motor is self._motores.local:
            piensa = f"el modelo {self._motores.local.modelo()}, que corre aquí mismo con {self._motores.local.con()}"
        elif getattr(motor, "nombre", "") == "claude":
            piensa = "Claude, el modelo de Anthropic, por internet"
        elif not motor.local:
            piensa = f"{motor.ficha['nombre']} con el modelo {motor.ficha['modelo']}, {'en esta PC' if nubes.en_esta_pc(motor.ficha['url']) else 'por internet'}"
        else:
            piensa = ""
        return razonamiento.sistema(self._idioma, self._pais, self._ajustes["personalidad"], self._ajustes["detalle"], piensa, self._ajustes["trato"])

    def _sigue_estudiando(self, pedido):
        """Lo último que estudió, desde donde quedó. None si no pide eso, o si todavía no estudió nada."""
        if not decision.seguir_estudiando(pedido):
            return None
        en_marcha = self._memoria.filas("SELECT pedido FROM trabajos WHERE origen = 'estudio' AND estado IN ('en curso', 'en cola', 'esperando') ORDER BY id LIMIT 1")
        if en_marcha:
            return None, f"Ya estoy en eso: {en_marcha[0]['pedido'][:1].lower()}{en_marcha[0]['pedido'][1:]}."
        ultimo = self._memoria.filas("SELECT tema FROM investigaciones WHERE tipo = 'estudio' ORDER BY id DESC LIMIT 1")
        return ("estudiar", {"tema": ultimo[0]["tema"], "minutos": 60, "seguir": True}) if ultimo else None

    # ---------- Atender un pedido ----------

    def _reiniciar_turnos(self, turnos):
        self._sesion = object()
        self._turnos = turnos
        self._orden = list(range(len(turnos)))
        self._siguiente = len(turnos)

    def preparar_charla(self, t):
        """Antes de arrancar el hilo, reserva su turno y toma solo las respuestas ya completas."""
        with self._candado:
            t.sesion_charla = self._sesion
            t.orden_charla = self._siguiente
            self._siguiente += 1
            t.anteriores = tuple(self._turnos)
            t.pregunta_id = None
            if t.origen == "charla" and t.reservado != self._memoria.guarda():
                t.pregunta_id = self._memoria.anotar_mensaje("usuario", t.pedido)

    def atender(self, t):
        """Lo llama Trabajos, en el hilo de ese trabajo. Devuelve lo que le dijo al usuario."""
        if not hasattr(t, "sesion_charla"):
            self.preparar_charla(t)
        try:
            return self._atender(t)
        finally:
            del t.anteriores, t.pregunta_id, t.sesion_charla, t.orden_charla

    def _atender(self, t):
        if t.origen == "charla":
            self._aprendizaje.interrumpir()
        # En modo privado piensa siempre el modelo de esta PC, salvo que pida otro con todas las letras.
        pedido_motor = decision.motor_pedido(t.pedido)
        if pedido_motor and pedido_motor not in self._motores.nombres():
            pedido_motor = next((n for n in self._motores.nombres() if n not in ("local", "claude")), None) if pedido_motor == "nube" else None
        t.datos["motor"] = pedido_motor or ("local" if self._ajustes["privado.activo"] else t.datos.get("motor") or self._ajustes["motor"])
        escrito = t.origen == "charla" and not t.datos.get("voz")  # lo va a leer: las listas y los renglones ayudan
        dicho, turno = Dicho(t, en_voz=not t.simulado, formato=escrito), [Mensaje("usuario", t.pedido)]
        try:
            with t.midiendo("comprender"):
                orden = idiomas.entender(t.pedido) or t.pedido  # «open Chrome» y «abrí Chrome» son lo mismo
                directa = None if t.plan or t.datos.get("adjuntos") else self._percepcion.para_una_ia(t.pedido) or self._sigue_estudiando(t.pedido) or decision.rapida(
                    orden, programas.buscar_app, programas.abierto) or self._programas(t, orden)
                if not directa and not t.plan and not t.datos.get("adjuntos") and idiomas.actual() == "es":
                    directa = decision.por_sonido(t.pedido, programas.nombres) or self._saludo(t) or self._no_se_entiende(t)
                elif not directa and orden != t.pedido and not t.plan and t.datos.get("voz") and decision.saludo(orden):
                    directa = None, decision.saludo(orden)
                if not t.plan and not directa and not t.datos.get("adjuntos"):
                    self._ya_sabe(t)
            t.datos["dudoso"] = t.origen == "charla" and not (directa or t.plan or t.datos.get("adjuntos") or self._pregunte(t)) and idiomas.actual() == "es" and decision.es_vago(t.pedido)
            if directa:
                t.datos["dictado"] = isinstance(directa, list) and any(h in ("crear_word", "escribir_texto") for h, _ in directa)
                self._al_instante(t, directa if isinstance(directa, list) else [directa], dicho, turno)
            else:
                self._aunque_falte_claude(t, dicho, turno)
                falta = sin_contar(t, dicho.texto) if dicho.texto and not t.plan else ""
                if falta:
                    dicho.decir(falta)
            if t.simulado:
                dicho = Dicho(t)
                dicho.decir(_simulacion(t))
                turno[1:] = [Mensaje("orion", dicho.texto)]
            elif not dicho.texto:
                dicho.decir(dicho.omitida or ("Listo." if respaldada(t) else "No supe qué hacer con eso. Prueba decirlo de otra forma."))
                turno.append(Mensaje("orion", dicho.texto))
        except Cancelado:
            if dicho.texto and t.origen == "charla":  # la charla sigue con sentido si sabe hasta dónde llegó
                self._guardar(t, [turno[0], Mensaje("orion", f"{dicho.texto} (El usuario me interrumpió.)")], dicho.texto)
            raise
        finally:
            self._ejecutor.manos.soltar(t)
        if t.origen != "charla":  # no lo dijo recién el usuario: en la charla queda contado en una línea
            como = "esto lo hiciste por tu cuenta, no lo pide ahora" if t.solo else "te pidió esta rutina suya"
            turno = [Mensaje("usuario", f"[Aviso del programa: {como}: «{t.pedido}»]"),
                     Mensaje("orion", dicho.texto)]
        t.turno = turno  # de acá aprende su propia IA
        self._guardar(t, turno, dicho.texto)
        return dicho.texto

    def _pregunte(self, t):
        """Si lo último que le dijo fue una pregunta: «Duki» solo, ahí, es la respuesta."""
        return bool(t.anteriores) and "?" in t.anteriores[-1][-1].texto[-160:]

    def _programas(self, t, orden):
        """Abrir, cerrar o acomodar programas, dicho de cualquier forma: el modelo tarda más, y a veces se enreda."""
        if t.origen not in ("charla", "rutina"):
            return None
        if decision.abrir_y_reproducir(orden) and programas.es_programa("Spotify"):
            return [("abrir_programa", {"nombre": "Spotify"}), ("controlar_spotify", {"accion": "reproducir"})]
        ultimo, dije, web = "", "", None
        if t.anteriores:
            dije = t.anteriores[-1][-1].texto
            for x in (x for turno in reversed(t.anteriores[-2:]) for m in reversed(turno) for x in reversed(m.llamadas)):
                ultimo = str(x.argumentos.get({"abrir_programa": "nombre", "acomodar_ventana": "ventana"}.get(x.nombre, ""), ""))
                break
            for x in (x for turno in reversed(t.anteriores[-4:]) for m in reversed(turno) for x in reversed(m.llamadas)):
                if x.nombre in ("abrir_web", "reproducir"):
                    web = ordenes.que_busco(x.argumentos)
                    break
        if hecho := conocidos.en_pantalla(orden, programas, dije, web):
            return [hecho]
        return ordenes.resolver(orden, programas, "" if ultimo in ("activa", "todas") else ultimo, dije, bool(t.datos.get("voz")), web) or conocidos.resolver(orden, programas, dije)

    def _saludo(self, t):
        """Un «hola» en voz alta se contesta en el momento, aunque el modelo todavía se esté cargando."""
        dicho = decision.saludo(t.pedido) if t.datos.get("voz") else ""
        return (None, dicho) if dicho else None

    def _no_se_entiende(self, t):
        """Una palabra suelta o una frase cortada: se lo pregunta, en vez de inventar qué quiso decir. Si es el nombre de un programa, ofrece abrirlo."""
        if t.origen != "charla" or self._pregunte(t):
            return None
        falta = decision.le_falta(t.pedido)
        if falta.startswith("Entendí «"):
            with contextlib.suppress(ValueError, OSError):
                nombre, _ = programas.buscar_app(t.pedido.strip(" .,!¡¿?"))
                if normal(nombre) == normal(t.pedido.strip(" .,!¡¿?")):
                    falta = f"¿Quieres que abra {nombre}, o buscas otra cosa?"
        return (None, falta) if falta else None

    def _segun_el_pedido(self, t):
        """Lo que conviene tener presente de cómo lo pidió: cuánto contestar, si insiste con lo de antes, o si no está claro."""
        filas = []
        if self._ajustes["detalle"] == "auto" and t.origen == "charla":
            filas.append((razonamiento.HABLANDO if t.datos.get("voz") else razonamiento.SEGUN_EL_CASO)[decision.que_largo(t.pedido)])
        if t.origen == "charla" and decision.pide_codigo(t.pedido) and not oficio.pide_armar(t.pedido):
            filas.append(razonamiento.CON_CODIGO)
        if decision.insiste(t.pedido):
            antes = next((turno[0].texto for turno in reversed(t.anteriores) if not decision.insiste(turno[0].texto)), "")
            if antes:
                filas.append(f"Insiste con lo que pidió antes: «{antes[:400]}». Hazlo ahora con las herramientas, por otro camino si el de antes falló")
        if t.datos.get("dudoso"):
            filas.append("Lo que dijo no deja claro qué quiere, y puede ser un ruido. Si con la charla tampoco se entiende, no supongas ni hagas nada: "
                         "dile en una frase corta que no le entendiste y pregúntale qué necesita")
        return f"\n[{'. '.join(filas)}.]" if filas else ""

    def _guardar(self, t, turno, respuesta):
        turno[0].texto = tapar(turno[0].texto)  # también en el historial que verá el modelo en el próximo pedido
        with self._candado:
            if t.sesion_charla is not self._sesion or t.reservado == self._memoria.guarda():
                return
            i = bisect_left(self._orden, t.orden_charla)
            self._orden.insert(i, t.orden_charla)
            self._turnos.insert(i, turno)
            self._memoria.anotar_mensaje("orion", respuesta, t.pregunta_id)

    def _ya_sabe(self, t):
        """Si el usuario autorizó una habilidad para este mismo pedido, se hace directo con sus pasos."""
        h = self._habilidades.directa(t)
        if h:
            t.plan, t.datos["habilidad"] = self._habilidades.como_plan(h["id"]), h["id"]

    def _al_instante(self, t, que, dicho, turno):
        """que: una o varias de (herramienta, argumentos), o de (None, lo que hay que contestar)."""
        bien, notas, que = [], [x for h, x in que if h is None], [x for x in que if x[0]]
        trato = self._ajustes["trato"] if t.origen == "charla" else ""

        def decir(frase):
            if idiomas.actual() != "es":
                return dicho.decir(frase)
            dicho.decir(razonamiento.con_trato(frase, "" if dicho.texto else trato))  # una vez por respuesta
        avisado = len(que) == 1 and que[0][0] == "abrir_programa" and bool(t.datos.get("voz")) and not t.simulado
        if avisado:  # un programa puede tardar en aparecer: que se sepa enseguida que lo entendió
            decir(f"Abriendo {que[0][1]['nombre']}.")
        for n, (herramienta, args) in enumerate(que):
            llamada = Llamada(herramienta, args, f"call_{t.id}_{n}" if n else f"call_{t.id}")
            r = self._ejecutor.ejecutar(llamada, t)
            turno += [Mensaje("orion", llamadas=[llamada]), Mensaje("herramienta", r.texto, llamada=llamada, error=not r.ok)]
            salio = r.ok and r.comprobado is not False
            if herramienta == "abrir_programa" and n + 1 < len(que) and que[n + 1][0] == "controlar_spotify":
                if not salio:
                    decir(_en_una_frase(herramienta, args, r))
                    break
                continue
            if salio and len(que) + len(notas) > 1 and herramienta != "controlar_spotify":
                bien.append((herramienta, args))
            elif not (salio and avisado):
                decir(r.dicho or _en_una_frase(herramienta, args, r))
        if bien:
            decir(ordenes.contar(bien))
        for x in notas:
            decir(x)
        turno.append(Mensaje("orion", dicho.texto))

    def _aunque_falte_claude(self, t, dicho, turno):
        """Si eligió Claude y no hay clave, contesta igual, con el modelo de esta PC."""
        try:
            return self._pensar(t, dicho, turno)
        except SinClave as e:
            if dicho.texto or t.acciones:
                raise
            t.datos["motor"], turno[1:] = "local", []
            with self._candado:
                self._fijas.clear()
            try:
                self._pensar(t, dicho, turno)
            except ErrorMotor:
                raise e from None  # tampoco está el de acá: lo primero es lo que hay que arreglar
            if not self._sin_claude and dicho.texto:
                self._sin_claude = True
                dicho.decir(f"Ojo, te contesté con el modelo de esta PC: {str(e)[:1].lower()}{str(e)[1:]}")

    def _pensar(self, t, dicho, turno):
        motor, hecha = self._motores[t.datos["motor"]], []
        reducido = motor.local and self._motores.local.reducido
        if reducido and t.origen == "charla" and not t.plan and _le_queda_grande(t.pedido):
            dicho.decir(_CON_EL_JUEGO)
            turno.append(Mensaje("orion", dicho.texto))
            return

        def charla():
            """Se arma recién cuando hace falta: una rutina de acciones fijas no necesita al modelo."""
            if not hecha:
                with t.midiendo("comprender"):
                    turno[0].contexto = self._percepcion.describir(t, motor.local) + self._habilidades.en_contexto(t) + (self.skills.en_contexto(t.pedido) if self.skills and not reducido else "") + self._segun_el_pedido(t)
                    grupos = capacidades.grupos_de(t.pedido, self._usadas(t)) + ["programacion"] * (self._percepcion.nombra_un_proyecto(t.pedido) or oficio.pide_armar(t.pedido)) + ["ias"] * self._percepcion.nombra_una_ia(t.pedido) + self._percepcion.de_lo_que_paso(t)
                    herramientas = self._herramientas(motor, reducido, grupos)
                    c = Charla(t, motor, self._sistema(motor), herramientas, [*self._historial(motor, t.anteriores), turno[0]], fijas=capacidades.fijas(herramientas),
                               pensar=self._conviene_pensar(t.pedido) and not reducido)
                    if motor.local and not reducido and self._ajustes["modelos.pesado"] and (t.origen == "mision" or "programacion" in grupos and decision.ordena(t.pedido)):
                        c.rol = "pesado"  # programar y los encargos: ahí un modelo chico se equivoca de más
                    if not motor.local and not self._motores.local.suspendido:
                        aca = self._motores.local
                        c.relevo = lambda: (aca, self._sistema(aca), self._herramientas(aca, aca.reducido, grupos))
                    if motor.local:
                        dicho.dichas, dicho.arranques = self._dichas(t.pedido, t.anteriores)
                hecha.extend((c, len(c.mensajes)))
            return hecha[0]

        plan, nuevo = t.plan, not t.plan
        if not plan and not reducido and (t.origen == "mision" or decision.necesita_plan(t.pedido)):
            c = charla()
            c.rol = "pesado" if motor.local and self._ajustes["modelos.pesado"] else c.rol
            plan = self._planificador.armar(c)
        if not plan and t.origen == "mision":  # aunque sea de un paso, tiene que poder pausarse y retomarse
            plan = Plan(t.pedido, [Paso(t.pedido)])
        if plan and nuevo and t.origen == "mision" and self._ajustes["encargos.mostrar_plan"]:
            self._planificador.mostrar_antes(plan, t)
        if plan:
            self._planificador.cumplir(plan, t, dicho, charla)
        else:
            t.si_se_corta = Plan(t.pedido, [Paso(t.pedido, "en curso", desde=ahora())])
            self._razonador.resolver(charla(), dicho, self._ajustes["limites.pasos"], decision.parece_orden(t.pedido) and not decision.pide_saber(t.pedido) or bool(t.datos.get("adjuntos")))
        if t.datos.get("relevo") and dicho.texto and time.monotonic() - self._avise_relevo > 600:
            self._avise_relevo = time.monotonic()
            dicho.decir(f"Ojo, {t.datos['relevo']}: te contesté con el modelo de esta PC.")
        if hecha:
            turno += hecha[0].mensajes[hecha[1]:]
        if not hecha or plan and turno[-1].texto != dicho.texto:
            turno.append(Mensaje("orion", dicho.texto))

    def _conviene_pensar(self, pedido):
        """Si el modelo razona antes de contestar. En automático, solo con lo que tiene varias vueltas: en lo demás es pura espera. Un saludo no se piensa nunca."""
        modo = self._ajustes["pensar"]
        return modo == "siempre" and not decision.al_pasar(pedido) or modo == "auto" and (decision.dificultad(pedido) == "compleja" or decision.es_un_problema(pedido))

    # ---------- Qué ve el modelo ----------

    def _herramientas(self, motor, reducido, grupos=()):
        if motor.local:
            return [h for h in base.disponibles(True) if h.nombre in _ESENCIALES] if reducido else capacidades.a_la_vista(grupos)
        if motor.nombre != "claude":  # las demás no recuerdan lo que ya leyeron, o lo cobran igual: mandarles todas en cada mensaje solo las hace tardar
            return capacidades.a_la_vista(grupos)
        with self._candado:
            return self._fijas.setdefault(motor.nombre, [h for h in base.disponibles(False) if not h.interna])

    def _usadas(self, t):
        """Con qué se viene trabajando en esta charla: «ahora borralo» no dice de qué habla."""
        return {x.nombre for turno in t.anteriores[-5:] for m in turno for x in m.llamadas}

    def _dichas(self, pedido, turnos):
        """(las oraciones que dijo hace poco para contestar otra cosa, y cómo las empezó): el modelo local a veces se queda repitiéndolas."""
        if _QUE_REPITA.search(normal(pedido)):
            return frozenset(), frozenset()
        otras = [turno[-1].texto for turno in turnos[-6:] if parecido(turno[0].texto, pedido) < 0.5]
        empezo = [comienzo(x) for x in otras[-4:] if x.count(" ") >= 3]
        return (frozenset(f for x in otras for f in frases(x) if f.count(" ") >= 4),
                frozenset(x for x in empezo if empezo.count(x) > 1 or x in ("vos", "usted")))

    def _historial(self, motor, turnos=None):
        if turnos is None:
            with self._candado:
                turnos = tuple(self._turnos)
        if not motor.local:
            return [m for turno in turnos for m in turno]  # tal cual ocurrió: Claude lo comprueba
        # El modelo local tiene poco lugar: van los últimos pedidos, sin las guías internas ni las respuestas repetidas, que lo invitan a repetirlas.
        elegidos, lugar, vistas = [], 8000, set()
        for turno in reversed(turnos):
            ultima = normal(turno[-1].texto)
            if len(ultima) > 40 and any(ultima == x or parecido(ultima, x) >= 0.8 for x in vistas):
                continue
            vistas.add(ultima)
            cortos = [_corto(m) for i, m in enumerate(turno)
                      if not m.interno and not (m.rol == "orion" and not m.llamadas and i < len(turno) - 1)]
            lugar -= sum(len(m.texto) for m in cortos)
            if lugar < 0 or len(elegidos) >= 10:
                break
            elegidos.append(cortos)
        return [m for turno in reversed(elegidos) for m in turno]


def _corto(m):
    return Mensaje(m.rol, m.texto[:300 if m.rol == "herramienta" else 1500], llamadas=m.llamadas, llamada=m.llamada, error=m.error)


def _simulacion(t):
    """Lo que haría, contado por el programa y no por el modelo: así no puede decir que lo hizo."""
    filas = [h.texto for h in t.acciones if h.cambia]
    if not filas:
        return "Es una simulación y no toqué nada. Para eso no haría ningún cambio en la PC."
    resto = f", y {len(filas) - 8} cosas más" if len(filas) > 8 else ""
    return f"Es una simulación, así que no toqué nada. Haría esto: {'; '.join(filas[:8])}{resto}."


def _en_una_frase(herramienta, args, r):
    """Cómo se cuenta una orden que se resolvió sin el modelo."""
    if not r.ok:
        return f"No pude: {base.para_el_usuario(r.texto.removeprefix('Error: ')).rstrip('.')}."
    if r.comprobado is False:
        return f"{r.texto.split(' (No pude')[0].rstrip('.')}."
    volumen = re.match(r"Volumen (\d+) %", r.texto)
    if args.get("accion") == "silenciar":
        return "Silenciado."
    if volumen:
        return f"Volumen al {volumen[1]}."
    if herramienta == "abrir_programa":
        return f"{args['nombre']} ya estaba abierto." if "ya estaba" in r.texto else f"Listo, abrí {args['nombre']}."
    if herramienta == "crear_recordatorio":
        return f"Anotado. Te aviso {r.texto.rpartition(', ')[2]}."
    if herramienta in ("modo_gaming", "energia", "deshacer_ultimo", "buscar_instalable", "instalar_programa", "abrir_instalador"):
        return f"{r.texto.rstrip('.')}."
    if herramienta == "abrir_web" and args["url"].startswith("https://open.spotify.com/search/"):
        return "Te pedí la búsqueda en Spotify. Elige el resultado que quieres reproducir."
    if herramienta == "abrir_web" and "no está instalado, así que" in r.texto:
        return f"Listo, {conocidos.contar(herramienta, args)}. Como {args['navegador']} no está instalado, usé el navegador de siempre."
    que = conocidos.contar(herramienta, args)
    return f"Listo, {que}." if que else "Listo."
