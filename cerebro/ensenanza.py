"""Modo enseñanza: mira lo que el usuario hace mientras él quiere mostrarlo, y lo convierte en los pasos de una rutina.

Es voluntario y visible: empieza y termina cuando lo dice el usuario, y se corta solo a los diez minutos. No escucha lo que
se teclea: anota clics y atajos, y de cada campo lee solamente cómo quedó. Nunca mira contraseñas, bancos ni juegos.
"""

import re
import threading
import time
from ctypes import byref, wintypes as w

from cerebro.habilidades import asdict_corto
from cerebro.planificacion import revisar_pasos
from herramientas import base, programas
from memoria import normal
from seguridad.permisos import Bloqueo
from windows import controles, entrada, ventanas

MAXIMO = 600   # segundos
_PASOS = 30
_ABRIENDO = 20  # segundos: lo que puede tardar en aparecer un programa que se abrió desde el menú Inicio
_u = entrada.user32
# El menú Inicio, la barra de tareas y el escritorio: ahí se elige qué abrir, y eso se ve en la ventana que aparece.
_CASCARA = {"Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Progman", "WorkerW", "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow",
            "MultitaskingViewFrame", "TaskListThumbnailWnd", "ForegroundStaging", "XamlExplorerHostIslandWindow"}
_BARRA = {"close": "cerrar", "cerrar": "cerrar", "minimize": "minimizar", "minimizar": "minimizar", "maximize": "maximizar",
          "maximizar": "maximizar", "restore": "restaurar", "restaurar": "restaurar", "minimize-restore": "minimizar",
          "maximize-restore": "maximizar"}
_DIRECCION = re.compile(r"\b(barra de direcc\w+|address and search bar|direccion\w*|buscar? o escrib\w+)\b")
_EDICION = {"a", "c", "v", "x", "z", "y", "izquierda", "derecha", "arriba", "abajo", "inicio", "fin", "retroceso"}
_TECLAS = {**{chr(c).lower(): c for c in (*range(0x41, 0x5B), *range(0x30, 0x3A))}, **{f"f{n}": 0x6F + n for n in range(1, 13)},
           "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "supr": 0x2E, "retroceso": 0x08, "espacio": 0x20, "izquierda": 0x25,
           "arriba": 0x26, "derecha": 0x27, "abajo": 0x28, "inicio": 0x24, "fin": 0x23}
_SUELTAS = ("enter", "esc", *(f"f{n}" for n in range(1, 13)))  # sin Ctrl, Alt ni Windows, solo estas: ninguna es texto
_EN_PALABRAS = {"pulsar": "Pulsar «{control}»", "doble clic": "Doble clic en «{control}»", "clic derecho": "Clic derecho en «{control}»",
                "marcar": "Marcar «{control}»", "desmarcar": "Desmarcar «{control}»", "elegir": "Elegir «{texto}» en «{control}»",
                "escribir": "Escribir «{texto}» en «{control}»", "agregar texto": "Agregar «{texto}» en «{control}»"}


class Ensenanza:
    def __init__(self, avisar, al_terminar=lambda: None):
        self._avisar, self._al_terminar = avisar, al_terminar
        self._candado = threading.Lock()
        self._hilo, self.activa = None, False
        self.nombre, self.pasos = "", []

    def empezar(self, nombre=""):
        """nombre: cómo se llama lo que va a mostrar, si lo dijo."""
        with self._candado:
            if self.activa:
                raise ValueError("ya te estoy mirando")
            self.nombre, self.pasos, self._abajo, self._pulsadas, self._avisadas = nombre, [], {}, set(), set()
            self._campo = self._lista = self._debajo = self._puntero = None
            self._cascara = self._ultimo_clic = 0
            self._en_la_x = (0, 0)  # (ventana, cuándo) si el puntero estuvo sobre su botón de cerrar
            self._tocado = (0, 0, 0)  # (x, y, cuándo) del último clic
            self._vistas, self._cambios = self._lugares(), {}
            self._exes = {v.exe for v, _ in self._vistas.values()}
            self._empezo, self._motivo, self._cortar = time.monotonic(), "", threading.Event()
            for vk in (1, 2, *_TECLAS.values()):  # lo que se apretó antes no cuenta
                _u.GetAsyncKeyState(vk)
            self.activa, self._hilo = True, threading.Thread(target=self._mirar, daemon=True, name="ensenanza")
            self._hilo.start()
        self._contar()

    def cortar(self, motivo=""):
        """Deja de mirar, sin esperar a que termine de ordenar los pasos."""
        if self.activa:
            self._motivo = self._motivo or motivo
            self._cortar.set()

    def terminar(self):
        """Deja de mirar. Devuelve los pasos, listos para el editor de rutinas."""
        self.cortar()
        if self._hilo:
            self._hilo.join(8)
        return self.pasos

    def estado(self):
        activa = self.activa and not self._cortar.is_set()  # cortada, puede faltarle ordenar los pasos, pero ya no mira
        return {"activo": activa, "nombre": self.nombre, "segundos": round(time.monotonic() - self._empezo) if activa else 0,
                "maximo": MAXIMO, "pasos": [p["que"] for p in self.pasos] if activa else self.pasos}

    def _contar(self, motivo=""):
        self._avisar({"tipo": "ensenanza", **self.estado(), "motivo": motivo})

    # ---------- Mirar ----------

    def _mirar(self):
        lento = foco = 0
        izquierdo, derecho = (2, 1) if _u.GetSystemMetrics(23) else (1, 2)  # con el mouse para zurdos van al revés
        self._izquierdo = izquierdo
        while not self._cortar.is_set():
            t = time.monotonic()
            if t - self._empezo > MAXIMO or len(self.pasos) >= _PASOS:
                self._motivo = "llegué al máximo que puedo mirar de una vez"
                break
            try:
                for boton in (izquierdo, derecho):
                    if self._recien(boton):
                        self._clic(t, boton == derecho)
                        self._debajo = None
                self._mirar_debajo(t)
                self._atajos(t)
                if t > foco:
                    foco = t + 0.15
                    self._mirar_campo()
                if t > lento:
                    lento = t + 0.5
                    self._mirar_ventanas(t)
            except (OSError, ValueError, RuntimeError, controles.Error):
                pass  # una ventana que se cerró justo mientras la miraba
            self._cortar.wait(0.012)
        for cerrar in (self._cerrar_lista, self._cerrar_campo, self._ultima_mirada):
            try:
                cerrar()
            except (OSError, ValueError, RuntimeError, controles.Error):
                pass
        try:
            self.pasos = _listos(self.pasos)
        finally:
            self.activa = False
        self._contar(self._motivo)
        self._al_terminar()

    def _ultima_mirada(self):
        """Lo que movió o cerró justo antes de decir que terminó."""
        for _ in range(2 * (not self._motivo)):  # dos veces: un cambio vale cuando se repite
            self._mirar_ventanas(time.monotonic())
            time.sleep(0.05)

    def _apretada(self, vk):
        """Si está abajo ahora. Windows cuenta una sola vez que hubo una pulsación corta: se guarda para _recien."""
        estado = _u.GetAsyncKeyState(vk)
        if estado & 1:
            self._pulsadas.add(vk)
        return bool(estado & 0x8000)

    def _recien(self, vk):
        """Si se acaba de apretar, aunque haya sido entre una mirada y otra."""
        abajo, antes = self._apretada(vk), self._abajo.get(vk, False)
        self._abajo[vk], corta = abajo, vk in self._pulsadas
        self._pulsadas.discard(vk)
        return not antes and (abajo or corta)

    def _al_soltar(self):
        """Espera a que termine el clic y el programa muestre el cambio."""
        limite = time.monotonic() + 1.5
        while self._apretada(self._izquierdo) and time.monotonic() < limite:
            time.sleep(0.01)
        time.sleep(0.15)

    def _anotar(self, herramienta, **argumentos):
        if herramienta == "usar_control":
            corto = {c: str(v)[:60] for c, v in argumentos.items()}
            que = f"{_EN_PALABRAS[argumentos['accion']].format(**corto)} ({corto['ventana']})"
        else:
            que = base.en_infinitivo(base.todas[herramienta].accion(argumentos))
        paso = {"tipo": "accion", "herramienta": herramienta, "argumentos": argumentos, "que": que}
        if not self.pasos or paso != self.pasos[-1]:
            self.pasos.append(paso)
            self._contar()

    def _agregar(self, tipo, que):
        if {"tipo": tipo, "que": que} not in self.pasos[-3:]:
            self.pasos.append({"tipo": tipo, "que": que})
            self._contar()

    @staticmethod
    def _vedada(v):
        """Bancos, contraseñas, consolas, juegos y lo demás que no se mira."""
        try:
            return programas.revisar_ventana(v) in ("sensible", "juegos")
        except (Bloqueo, base.MalPedido):
            return True

    def _se_puede(self, v):
        if v.exe in ventanas.juegos:
            self.cortar("no miro dentro de los juegos")
            return False
        nunca = self._vedada(v)
        if nunca and v.id not in self._avisadas:
            self._avisadas.add(v.id)
            self._agregar("confirmar", f"Haz tu parte en {v.programa}, que ahí no miro. ¿Sigo?")
        return not nunca

    # ---------- Clics ----------

    @staticmethod
    def _donde():
        """(x, y, la ventana que hay ahí)"""
        p = w.POINT()
        _u.GetCursorPos(byref(p))
        return p.x, p.y, _u.GetAncestor(_u.WindowFromPoint(p), 2)

    def _mirar_debajo(self, t):
        """Lee lo que hay bajo el puntero cuando se queda quieto: después de un clic rápido ya puede haber cambiado."""
        aca, antes = self._donde(), self._puntero
        self._puntero = aca
        if aca != antes or (self._debajo and self._debajo[0] == aca and t - self._debajo[1] < 0.3):
            return
        x, y, hwnd = aca
        if not hwnd or hwnd in ventanas.propias or ventanas._clase(hwnd) in _CASCARA:
            return
        v = ventanas.ventana(hwnd)
        if v.exe not in ventanas.juegos and not self._vedada(v):
            if not self._debajo or self._debajo[0] != aca:  # lo rápido primero, por si hace clic mientras se lee lo demás
                self._debajo = aca, t, v, ventanas.zona(v.id, x, y), None
            self._debajo = aca, t, v, *self._que_hay(v, x, y)
            if self._debajo[3] == "cerrar":
                self._en_la_x = v.id, t

    @staticmethod
    def _que_hay(v, x, y):
        """(botón de la barra de título o borde, control) en ese punto."""
        zona, c, marco = ventanas.zona(v.id, x, y), controles.en_punto(x, y, subir=True), ventanas.marco(v.id)
        if c and y - marco[1] < 45 and marco[2] - x < 160:  # hay programas que dibujan su propia barra
            zona = _BARRA.get(normal(c.id)) or _BARRA.get(normal(c.nombre)) or zona
        return zona, None if zona else c

    def _clic(self, t, derecho):
        aca = x, y, hwnd = self._donde()
        self._tocado = x, y, t
        visto = self._debajo if self._debajo and max(abs(self._debajo[0][0] - x), abs(self._debajo[0][1] - y)) <= 3 else None
        if self._cerrar_lista(x, y) or not (visto or hwnd) or hwnd in ventanas.propias:
            return
        self._cerrar_campo()
        if visto:
            _, _, v, zona, c = visto
            if not zona and c is None and hwnd == v.id:
                zona, c = self._que_hay(v, x, y)
        elif ventanas._clase(hwnd) in _CASCARA:
            self._cascara = t
            return
        else:
            v = ventanas.ventana(hwnd)
            if not self._se_puede(v):
                return
            zona, c = self._que_hay(v, x, y)
        doble, self._ultimo_clic = t - self._ultimo_clic < 0.5, t
        if zona == "borde":
            pass  # si la movió o la agrandó, se ve en la ventana
        elif zona:
            self._barra(v, zona)
        elif c is None or c.tipo in ("campo", "documento"):
            pass  # el fondo de una ventana; y lo que se escriba en un campo se anota al terminar
        elif not (c.nombre or c.id):
            self._agregar("pedido", f"Hacer clic en [completa qué] de {v.programa}")
        elif derecho:
            self._anotar("usar_control", ventana=v.programa, control=c.nombre or c.id, accion="clic derecho")
        else:
            self._usar(v, c, doble)

    def _barra(self, v, boton):
        if boton == "cerrar":
            self._en_la_x, self._tocado = (0, 0), (0, 0, 0)
            self._anotar("cerrar_programa", programa=v.programa)
            return
        antes = self._vistas.pop(v.id, None)  # ese cambio ya queda anotado acá
        maximizada = antes and antes[0].estado == "maximizada"
        self._anotar("acomodar_ventana", ventana=v.programa, accion="restaurar" if boton == "maximizar" and maximizada else boton)

    def _usar(self, v, c, doble):
        nombre, antes = c.nombre or c.id, self.pasos[-1].get("argumentos", {}) if self.pasos else {}
        if c.tipo == "casilla":  # vale cómo quedó
            self._al_soltar()
            try:
                marcada = controles.esta_marcado(c)
            except controles.Error:
                marcada = not c.marcado
            self._anotar("usar_control", ventana=v.programa, control=nombre, accion="marcar" if marcada else "desmarcar")
        elif c.tipo == "lista desplegable":
            self._anotar("usar_control", ventana=v.programa, control=nombre, accion="pulsar")
            self._lista = {"control": c, "ventana": v, "antes": controles.valor(c), "paso": self.pasos[-1], "lugares": []}
        elif doble and antes.get("control") == nombre and antes.get("accion") == "pulsar":
            self.pasos.pop()
            self._anotar("usar_control", ventana=v.programa, control=nombre, accion="doble clic")
        else:
            self._anotar("usar_control", ventana=v.programa, control=nombre, accion="pulsar")

    def _cerrar_lista(self, x=None, y=None):
        """Abrir una lista y elegir algo es un solo paso, y abrirla sin elegir nada no es ninguno. Dice si ese clic era en la lista."""
        d, self._lista = self._lista, None
        if not d:
            return False
        self._al_soltar()
        n = next((n for n, p in enumerate(self.pasos) if p is d["paso"]), None)
        quedo, en_la_lista = controles.valor(d["control"]), any(i <= x < der and a <= y < b for i, a, der, b in d["lugares"]) if x is not None else False
        if n is not None and quedo and quedo != d["antes"]:
            del self.pasos[n]
            self._anotar("usar_control", ventana=d["ventana"].programa, control=d["control"].nombre or d["control"].id, accion="elegir", texto=quedo)
        elif n is not None and not en_la_lista:
            del self.pasos[n]
        else:
            return False  # una lista propia del programa, que no dice qué tiene elegido: queda como dos clics
        return en_la_lista

    # ---------- Atajos ----------

    def _atajos(self, t):
        abajo = self._apretada
        ctrl, alt, win, mayus = abajo(0x11), abajo(0x12), abajo(0x5B) or abajo(0x5C), abajo(0x10)
        nuevas = [n for n, vk in _TECLAS.items() if self._recien(vk)]
        if win:
            self._cascara = t
        if not nuevas or (ctrl and alt) or win:  # Ctrl con Alt es AltGr: está escribiendo un símbolo
            return
        tecla = nuevas[0]
        if alt and tecla == "tab":
            self._cascara = t
            return
        if not (ctrl or alt) and tecla not in _SUELTAS:
            return
        v = ventanas.activa()
        if not v or v.id in ventanas.propias or ventanas._clase(v.id) in _CASCARA:
            return
        if self._campo and tecla in _EDICION:
            return  # es parte de lo que está escribiendo
        if not self._se_puede(v):
            return
        if self._campo:
            self._leer_campo()
        if self._cerrar_campo() != "direccion":
            combinacion = "+".join(n for n, si in (("ctrl", ctrl), ("alt", alt), ("shift", mayus and (ctrl or alt)), (tecla, True)) if si)
            entrada.interpretar(combinacion)  # las que ORION no usa, no se anotan
            self._anotar("presionar_teclas", ventana=v.programa, teclas=combinacion)

    # ---------- Campos ----------

    def _leer_campo(self):
        # Al apretar Enter muchos campos se vacían: vale lo último que se leyó.
        self._campo["valor"] = controles.valor(self._campo["control"])[:5000] or self._campo["valor"]

    def _mirar_campo(self):
        if self._lista:
            self._lista["lugares"] = [ventanas.marco(h) for h in ventanas.emergentes(self._lista["ventana"].id)] or self._lista["lugares"]
        c = controles.con_foco()
        if self._campo and c and controles.mismo(c, self._campo["control"]):
            self._leer_campo()
            return
        self._cerrar_campo()
        if not c or c.tipo not in ("campo", "documento"):
            return
        v = ventanas.activa()
        # Si quedó adelante sola, porque se cerró la que la tapaba, el usuario todavía no hizo nada en ella.
        if (not v or v.id in ventanas.propias or ventanas._clase(v.id) in _CASCARA
                or (c.tipo == "documento" and v.exe in programas.NAVEGADORES) or v.exe in ventanas.juegos or self._vedada(v)):
            return
        if c.clave:
            self._agregar("confirmar", f"Escribe tu contraseña en {v.programa}. ¿Sigo?")
            return
        inicial = controles.valor(c)[:5000]
        self._campo = {"control": c, "ventana": v, "inicial": inicial, "valor": inicial}

    def _cerrar_campo(self):
        """Anota lo que quedó escrito, si cambió."""
        x, self._campo = self._campo, None
        if not x or " ".join(x["valor"].split()) == " ".join(x["inicial"].split()) or not x["valor"].strip():
            return None
        c, v, valor = x["control"], x["ventana"], x["valor"]
        if v.exe in programas.NAVEGADORES and _DIRECCION.search(normal(c.nombre)):
            url = valor.strip()
            if re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+(:\d+)?(/\S*)?", url):
                self._anotar("abrir_web", url=url if "://" in url else f"https://{url}")
                return "direccion"
            return None  # una búsqueda: se ve en la página que se abrió
        agrega = x["inicial"].strip() and valor.startswith(x["inicial"])
        escrito = valor[len(x["inicial"]):] if agrega else valor
        if c.nombre or c.id:
            self._anotar("usar_control", ventana=v.programa, control=c.nombre or c.id,
                         accion="agregar texto" if agrega else "escribir", texto=escrito)
        else:
            self._anotar("escribir_texto", ventana=v.programa, texto=escrito)
        return None

    # ---------- Ventanas ----------

    @staticmethod
    def _lugares():
        return {v.id: (v, ventanas.marco(v.id)) for v in ventanas.ventanas() if v.id not in ventanas.propias}

    def _mirar_ventanas(self, t):
        if self._apretada(self._izquierdo):
            return  # todavía la está arrastrando
        ahora, desde_windows = self._lugares(), t - self._cascara < _ABRIENDO
        for id, (v, marco) in ahora.items():
            antes = self._vistas.get(id)
            if antes is None:
                self._vistas[id] = (v, marco)
                if v.exe not in self._exes and desde_windows and self._se_puede(v):
                    self._anotar("abrir_programa", nombre=v.programa)
                self._exes.add(v.exe)
                continue
            if v.activa and not antes[0].activa and desde_windows and self._se_puede(v):
                self._anotar("acomodar_ventana", ventana=v.programa, accion="activar")
                self._cascara = 0
            if (v.estado, v.monitor, marco) == (antes[0].estado, antes[0].monitor, antes[1]):
                self._cambios.pop(id, None)
            elif self._cambios.get(id) != (v.estado, v.monitor, marco):
                self._cambios[id] = (v.estado, v.monitor, marco)  # si en la próxima mirada sigue ahí, ya la soltó
                continue
            elif v.exe not in ventanas.juegos:
                self._movio(v, antes[0], marco)
                self._cambios.pop(id, None)
            self._vistas[id] = (v, marco)
        puntos = [self._donde()[:2], *[self._tocado[:2]] * (t - self._tocado[2] < 1.5)]  # dónde está el puntero y dónde hizo clic
        for id in self._vistas.keys() - ahora.keys():
            v, (_, arriba, derecha, _) = self._vistas.pop(id)
            en_la_esquina = any(0 <= derecha - x < 48 and 0 <= y - arriba < 40 for x, y in puntos)
            if (en_la_esquina or self._en_la_x[0] == id and t - self._en_la_x[1] < 1.5) and self._se_puede(v):
                self._barra(v, "cerrar")  # un toque tan corto que no se llegó a ver, pero la ventana se fue

    def _movio(self, v, antes, marco):
        otro = v.monitor if v.monitor != antes.monitor else None
        if v.estado in ("maximizada", "minimizada"):
            accion = "maximizar" if v.estado == "maximizada" else "minimizar"
        else:
            accion = ventanas.parte_de(v.id, marco) or ("mover" if otro else "")
        if accion:
            self._anotar("acomodar_ventana", ventana=v.programa, accion=accion, **({"monitor": otro} if otro else {}))


def _listos(pasos):
    """Los pasos que se pueden repetir, comprobados. Lo que no se guarda queda como una pausa para que lo haga el usuario."""
    salida = []
    for p in pasos:
        if p.get("herramienta") == "abrir_programa":
            p = _por_su_nombre(p)
        try:
            paso = asdict_corto(revisar_pasos([p])[0])
        except ValueError:
            paso = asdict_corto(revisar_pasos([{"tipo": "confirmar", "que": "Aquí escribiste algo que no guardo. Hazlo tú. ¿Sigo?"}])[0])
        if not salida or paso != salida[-1]:
            salida.append(paso)
    return salida


def _por_su_nombre(p):
    """Como figura en el menú Inicio; si no está ahí, queda en palabras."""
    try:
        nombre = programas.buscar_app(p["argumentos"]["nombre"])[0]
        return {**p, "argumentos": {"nombre": nombre}, "que": f"Abrir {nombre}"}
    except (ValueError, OSError):
        return {"tipo": "pedido", "que": p["que"]}
