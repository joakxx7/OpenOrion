"""Un Windows simulado, con estado: acá se ensaya sin tocar la PC del usuario.

Reemplaza las funciones de `windows/` que actúan o miran y deja las herramientas de ORION tal cual: sus permisos, sus
comprobaciones y lo que contestan son los de verdad. Lo que se abre, se mueve, se escribe o se cierra queda anotado acá, y con
eso se comprueba cada caso.
"""

import itertools
import re
import shutil
import struct
import time
from dataclasses import replace
from pathlib import Path

from herramientas import administracion, casa, control, descargas, programas
from memoria import normal
from modelos import PAPELES
from red import SinRed
from seguridad import comandos, consola
from web import catalogos
from web.catalogos import HF, OLLAMA, Modelo, NoEsta
from windows import abrir, apagado, captura, controles, credenciales, elevado, entrada, equipo, hijos, imagenes, papelera, preferencias, reproductor, salud, sonido, spotify, ventanas
from herramientas import github
from windows.preferencias import AJUSTES as _AJUSTES
from windows.ventanas import Monitor, Ventana

MONITORES = [Monitor(1, True, (0, 0, 1920, 1080), (0, 0, 1920, 1040)), Monitor(2, False, (1920, 0, 3840, 1080), (1920, 0, 3840, 1040))]
# En el menú Inicio: cómo se llama, su archivo, cómo se presenta el programa y cómo titula su ventana.
PROGRAMAS = {
    "Bloc de notas": ("notepad.exe", "Bloc de notas", "Sin título: Bloc de notas"),
    "Google Chrome": ("chrome.exe", "Google Chrome", "Nueva pestaña - Google Chrome"), "Brave": ("brave.exe", "Brave", "Nueva pestaña - Brave"),
    "Spotify": ("spotify.exe", "Spotify", "Spotify Premium"), "Discord": ("discord.exe", "Discord", "Amigos - Discord"),
    "Calculadora": ("calculatorapp.exe", "Calculadora", "Calculadora"), "Paint": ("mspaint.exe", "Paint", "Sin título - Paint"),
    "Explorador de archivos": ("explorer.exe", "Explorador de Windows", "Este equipo"), "Steam": ("steam.exe", "Steam", "Steam"),
    "Visual Studio Code": ("code.exe", "Visual Studio Code", "Bienvenido - Visual Studio Code"),
    "Word": ("winword.exe", "Microsoft Word", "Documento1 - Word"), "Excel": ("excel.exe", "Microsoft Excel", "Libro1 - Excel"),
    "VLC media player": ("vlc.exe", "VLC media player", "Reproductor multimedia VLC"), "Fotos": ("photos.exe", "Fotos", "Fotos")}
_ABRE = {"Bloc de notas": ".txt .md .csv .log", "Google Chrome": ".pdf .html", "Word": ".docx .rtf .odt", "Excel": ".xlsx .ods",
         "Fotos": ".jpg .jpeg .png .gif .webp .bmp", "Paint": ".jpg .jpeg .png .bmp", "VLC media player": ".mp3 .wav .mp4 .mkv .avi .flac"}
_CATALOGO = {"VideoLAN.VLC": "VLC media player", "Notepad++.Notepad++": "Notepad++", "OBSProject.OBSStudio": "OBS Studio",
             "7zip.7zip": "7-Zip", "GIMP.GIMP.3": "GIMP", "Audacity.Audacity": "Audacity", "Spotify.Spotify": "Spotify"}
_MODELOS = [  # los que hay para bajar
    Modelo("gemma4:12b", OLLAMA, "https://ollama.com/library/gemma4", int(7.5 * 2**30), 9_400_000, ("vision", "tools"), "Google's open model for a single GPU", "Gemma", "2026-10-02"),
    Modelo("qwen3-coder:30b", OLLAMA, "https://ollama.com/library/qwen3-coder", 18 * 2**30, 3_100_000, ("tools",), "Long context coding model", "Apache 2.0", "2026-08-01"),
    Modelo("llama3.2:3b", OLLAMA, "https://ollama.com/library/llama3.2", 2 * 2**30, 61_000_000, ("tools",), "Small general model from Meta", "Llama 3.2", "2024-09-25"),
    Modelo("unsloth/Qwen3-8B:Q4_K_M", HF, "https://huggingface.co/unsloth/Qwen3-8B-GGUF", 5 * 2**30, 820_000, ("tools", "thinking"), "", "apache-2.0", "2026-05-01")]
_numeros = itertools.count(1001)


class Control(controles.Control):
    """Un botón, un campo o una lista de una ventana simulada."""

    def __init__(self, tipo, nombre, valor="", opciones=(), marcado=None, habilitado=True, clave=False, al_pulsar=None, id="", area=None):
        self.tipo, self.nombre, self.valor, self.opciones, self.marcado = tipo, nombre, valor, list(opciones), marcado
        self.habilitado, self.clave, self.al_pulsar, self.id, self.area = habilitado, clave, al_pulsar, id, area
        self.elemento = self


class Simulada:
    """Una ventana abierta."""

    def __init__(self, titulo, programa, exe, monitor=1, estado="normal", controles=(), texto="", imagen=None, dibujados={}, despues=None, pregunta=False,
                 ruta="", administrador=False):
        self.id, self.pid = next(_numeros), next(_numeros)
        self.titulo, self.programa, self.exe, self.monitor, self.estado = titulo, programa, exe, monitor, estado
        self.controles, self.texto, self.imagen = list(controles), texto, imagen
        self.dibujados = dibujados        # {nombre: (x1, y1, x2, y2) en la imagen}: botones que Windows no conoce
        self.despues = despues            # lo que muestra al apretar uno de esos
        self.pregunta = pregunta          # si al cerrarla pregunta por los cambios sin guardar
        self.sitio = ""                   # lo que dice la barra de direcciones, si es un navegador
        self.pestanas = []                # cómo se llaman las suyas, si es un navegador. La primera es la que se ve
        self.ruta = ruta or rf"C:\Program Files\{programa}\{exe}"
        self.administrador = administrador  # Windows no deja que un programa común la mueva, la cierre ni la use
        i, a, _, _ = MONITORES[monitor - 1].area
        ancho, alto = struct.unpack(">II", imagen.read_bytes()[16:24]) if imagen else (900, 640)
        self.lugar = (i + 200, a + 120, i + 200 + ancho, a + 120 + alto)
        for n, c in enumerate(self.controles):
            c.area = c.area or (self.lugar[0] + 24, self.lugar[1] + 48 + n * 40, self.lugar[0] + 324, self.lugar[1] + 78 + n * 40)

    @property
    def marco(self):
        return MONITORES[self.monitor - 1].trabajo if self.estado == "maximizada" else self.lugar

    @property
    def parte(self):
        """Qué mitad o esquina del monitor ocupa, o ''."""
        return "" if self.estado != "normal" else ventanas.parte_de(self.id, self.lugar)

    def campo(self, nombre):
        return next(c for c in self.controles if c.nombre == nombre)


class Escritorio:
    """La PC simulada: qué hay abierto, cómo está puesto y qué pasó."""

    def __init__(self, carpeta):
        self._carpeta = carpeta             # para los archivos que van a la Papelera
        self.abiertas, self.cerradas = [], []  # las abiertas, de adelante hacia atrás
        self.volumen, self.silencio = 40, False
        self.musica, self.teclas, self.clics = [], [], []
        self.trabajan = {}  # {exe: % del procesador} de los que están haciendo algo
        self.paginas, self.archivos, self.energia, self.borrados = [], [], [], {}
        self.instalados = set()
        self.navegadores = {"Google Chrome": "chrome.exe", "Brave": "brave.exe"}
        self.demora = 0                     # segundos que tarda cada cosa que se hace con una ventana
        self.salud = {}                     # {área: [Hallazgo]}; lo que no esté, está bien
        self.casa = {}                      # {id: {"nombre", "estado"}}: lo que maneja Home Assistant, si hay
        self.comando = lambda orden, carpeta: (0, "")  # qué contesta un comando de programación: (código, salida)
        self.consola = lambda texto: (0, "")  # qué contesta un comando de Windows
        self.corridos = []                  # [(comando de Windows, si fue como administrador)]
        self.registro = {}                  # {clave: {valor: (dato, tipo)}}
        self.claves = {}                    # {nombre: {"valor", "usuario", "donde", "clase"}}: las que guardó el usuario
        self.llaves = {}                    # las de los conectores
        self.mouse = None                   # (ventana, sobre qué quedó)
        self.mostrados = []                 # los que mostró en su carpeta
        self.sin_programa = set()           # tipos de archivo cuyo programa elegido ya no está
        self.sitios = {}                    # {url: (nombre del archivo, contenido, quién lo firmó)}: lo que se puede descargar
        self.modelos, self.usa = {}, {}     # los de IA: {nombre: cuánto ocupa} y {para qué: cuál}
        self.windows = {"tema": [1, 1], "fondo de pantalla": r"C:\Windows\Web\azul.jpg", "brillo": {"1": 60}, "modo": [1, 1920, 1080, 60], "pantallas": "extender", "salida de sonido": "p1",
                        "microfono": "m1", "wifi": True, "bluetooth": False, "plan de energia": "g1", "apagar pantalla": 10, "suspender": 30, "impresora": "HP LaserJet", "velocidad del mouse": 10}
        self.inicio = {"Spotify": True, "Discord": True, "Steam": False}  # lo que se abre con Windows
        self.puestos = {"Steam": 900, "7-Zip": 6, "Barra gratis de búsqueda": 40}  # lo que se puede desinstalar, y cuánto ocupa
        self.servicios = {"Spooler": ["Cola de impresión", "Running", "Auto"], "WinDefend": ["Antivirus de Microsoft Defender", "Running", "Auto"]}
        self.sobra = {"papelera": (12, 300 * 2**20), "temporales": (800, 2 * 2**30)}
        self.copiado = ""
        self.video = {"va": 100, "dura": 600, "grande": False, "subtitulos": False, "anuncio": False}  # el de YouTube que se está viendo
        self.enlaces = []                   # los títulos que muestra la página, para elegir uno

    def __getitem__(self, id):
        for v in self.abiertas:
            if v.id == id:
                return v
        raise ValueError("esa ventana ya se cerró")

    # ---------- Para preparar y comprobar un caso ----------

    def abrir(self, programa, titulo="", **mas):
        exe, nombre, suyo = PROGRAMAS.get(programa) or (f"{normal(programa).replace(' ', '')}.exe", programa, programa)
        v = Simulada(titulo or suyo, nombre, exe, **mas)
        self.abiertas.insert(0, v)
        return v

    def de(self, programa):
        """Las ventanas abiertas de ese programa."""
        exe = PROGRAMAS[programa][0]
        return [v for v in self.abiertas if v.exe == exe]

    @property
    def activa(self):
        return next((v for v in self.abiertas if v.estado != "minimizada"), None)

    # ---------- Lo que reemplaza ----------

    def cambios(self):
        """Qué funciones de Windows ocupa, para `encierro.poner`."""
        return [
            (ventanas, dict(
                monitores=lambda: list(MONITORES), ventanas=lambda: [self._ver(v) for v in self.abiertas], ventana=lambda id: self._ver(self[id]),
                activa=lambda: self._ver(self.activa) if self.activa else None, monitor_de=lambda id: MONITORES[self[id].monitor - 1],
                marco=lambda id: self[id].marco, titulo_de=lambda id: self[id].titulo, emergentes=lambda id: [],
                ruta_de=lambda pid: next((v.ruta for v in self.abiertas if v.pid == pid), ""), orden_de=lambda pid: "",
                _clase=lambda id: "ConsoleWindowClass" if self[id].exe in ("cmd.exe", "powershell.exe") else "Simulada",
                con_mas_permisos=lambda id: self[id].administrador, manda_adelante=lambda: "",
                esta_activa=lambda id: self.activa is self[id], activar=self._activar, acomodar=self._acomodar, cerrar=self._cerrar,
                lugar_de=lambda id: [self[id].estado, self[id].monitor, *self[id].lugar], volver_a=self._volver)),
            (controles, dict(
                leer=self._leer, pulsar=self._pulsar, clic_en=lambda id, c, doble=False, derecho=False: self._pulsar(id, c),
                valor=lambda c: c.valor or (c.nombre if c.tipo == "texto" else ""), escribir=self._escribir, esta_marcado=lambda c: bool(c.marcado),
                marcar=self._marcar, elegir=self._elegir, en_punto=self._en_punto, con_foco=lambda: None, mismo=lambda a, b: a is b,
                documento=self._documento, sitio=lambda id: self[id].sitio, pestanas=lambda id: [controles.Pestana(n, i == 0) for i, n in enumerate(self[id].pestanas)],
                cerrar_pestana=lambda id, p, segundos=4: self[id].pestanas.remove(p.nombre) is None)),
            (entrada, dict(
                esperar_al_usuario=lambda comprobar, segundos=8: None, segundos_sin_usar=lambda: 999, soltar_todo=lambda: None,
                teclas=self._teclas, escribir=self._con_teclado, clic=self._clic, apuntar=self._apuntar, arrastrar=self._arrastrar,
                rueda=lambda id, x, y, pasos, comprobar=None: self.clics.append((self[id].titulo, f"rueda {pasos}")))),
            (elevado, dict(correr=lambda powershell, codigo, minutos=10, comprobar=None, al_decir=None: self._en_consola(consola.en_claro(codigo), True))),
            (administracion, dict(_valor=lambda raiz, ruta, nombre: self.registro.get(f"{raiz}\\{ruta}", {}).get(nombre), _escribir=self._anotar_en_registro, _hay_en=self._mirar_registro)),
            (credenciales, dict(lista=lambda: [{"nombre": n, **{k: v for k, v in c.items() if k != "valor"}} for n, c in self.claves.items()], valor=self._secreto,
                                 llave=lambda nombre: self.llaves.get(nombre, ""), guardar_llave=self.llaves.__setitem__, borrar_llave=lambda nombre: self.llaves.pop(nombre, None))),
            (descargas, dict(_mirar=self._hay_para_bajar, bajar=self._bajar, _marcar=lambda p, url: None, _antivirus=lambda p: "limpio", _de_donde=lambda p: "ejemplo.com",
                             _firma=lambda p: next((f for n, _, f in self.sitios.values() if n == Path(p).name), ""))),
            (reproductor, dict(mover=lambda id, s: self._en_el_video(id, va=max(0, min(self.video["dura"], self.video["va"] + s)))["va"], ir_a=self._ir_a, pantalla_completa=lambda id, si: self._poner_video(id, "grande", si),
                               subtitulos=lambda id, si: self._poner_video(id, "subtitulos", si), siguiente=lambda id: self._otra_pagina(id, self._en_el_video(id) and "El que sigue - YouTube"),
                               volver=lambda id: self._otra_pagina(id, self.anterior), enlaces=lambda id: [(x, x) for x in self.enlaces],
                               seguir=lambda id, x: self._otra_pagina(id, f"{x} - YouTube" if reproductor.es_youtube(self[id].titulo) else x))),
            (spotify, dict(controlar=lambda accion: "sin_sesion")),
            (github, dict(_leer=lambda ruta: {"items": []} if ruta.startswith("search/") else {"tag_name": "v1"})),
            (sonido, dict(volumen=lambda: (self.volumen, self.silencio), poner_volumen=self._volumen, silenciar=lambda si: self._volumen(None, si),
                          tecla_de_musica=self.musica.append)),
            (captura, dict(de_ventana=self._foto, de_monitor=self._foto_de_monitor, miniatura=lambda id: str(self[id].imagen).encode(),
                           distintas=lambda a, b: a != b)),
            (abrir, dict(instalados=lambda: [(n, exe) for n, (exe, _, _) in PROGRAMAS.items()], programa=self._programa, archivo=self._archivo, pagina=self._pagina, en_spotify=self._en_spotify, navegadores=lambda: dict(self.navegadores),
                         con_que=lambda tipo: [(n, n) for n, tipos in _ABRE.items() if tipo.lower() in tipos.split()], archivo_con=self._archivo_con, en_su_carpeta=self._en_su_carpeta,
                         con_programa=lambda exe, ruta: self._archivo(ruta),
                         configuracion=lambda pagina: self.paginas.append((f"ms-settings:{pagina}", "Configuración")))),
            (apagado, dict(bloquear=lambda: self.energia.append("bloquear"), suspender=lambda: self.energia.append("suspender"),
                           programar=lambda accion: self.energia.append(accion) or True)),
            (papelera, dict(mandar=self._borrar, recuperar=self._recuperar)),
            (equipo, dict(estado=self._estado, los_que_mas_usan=self._consumo, actividad=self._actividad, procesos=lambda: {v.pid: v.exe for v in self.abiertas},
                          mas_ram=lambda n: self._consumo(n)["por_memoria"], memoria=lambda: self._estado()["ram"], placa=lambda: self._estado()["gpu"],
                          unidades=lambda: ["C:"], libre=lambda letra: {"C:": 121}[letra], segundos_desde_inicio=lambda: 93780,
                          pantalla_completa=lambda: False, resumen=lambda: "Windows 10 Pro, Ryzen 7, 32 GB de RAM, placa RTX 3060 de 12 GB")),
            (salud, dict(revisar=lambda areas=(): {a: self.salud.get(a) or [salud.Hallazgo(salud.BIEN, f"{a}: sin problemas")] for a in areas},
                         servicios=lambda buscar="": [salud.Hallazgo(salud.BIEN, f"Servicio {buscar}: funcionando")],
                         procesos=lambda buscar="": [salud.Hallazgo(salud.BIEN, f"Proceso {buscar}: normal")], _wmi=self._wmi,
                         al_inicio=lambda: [{"nombre": n, "programa": n, "orden": f"{n}.exe", "activo": a, "donde": "usuario", "aprobado": "Run"} for n, a in self.inicio.items()])),
            (preferencias, dict(
                AJUSTES=self._ajustes(), terminar=self._terminar, se_puede_liberar=lambda: dict(self.sobra), liberar=lambda que, comprobar=None: self.sobra.update({que: (0, 0)}),
                instalados=lambda: [{"nombre": n, "version": "1.0", "de": "su autor", "mb": mb, "cuando": "", "clave": n, "orden": f"{n}.exe"} for n, mb in self.puestos.items()],
                sigue_instalado=lambda x: x["nombre"] in self.puestos, portapapeles=lambda: self.copiado, copiar=lambda texto: setattr(self, "copiado", texto),
                red=lambda: ["Ethernet (Placa de red): IP 192.168.0.10, router 192.168.0.1, DNS 192.168.0.1, 100 Mbps, MAC 00:11:22:33:44:55"])),
            (control, dict(AJUSTES=self._ajustes())),
            (hijos, dict(Corrida=self._corrida)),
            (comandos, dict(_donde=lambda programa, base=None: Path(rf"C:\Programas\{programa}.exe"))),
            (programas, dict(_winget=self._winget, _apps=None)),
            (catalogos, dict(buscar=self._buscar_modelos, resolver=self._resolver_modelo, sugeridos=lambda ficha, orden, trabajo=None, cuantos=8: _MODELOS[::2])),
            (casa, dict(clave=lambda nombre: "llave" if self.casa else "", _pedir=self._en_la_casa, _nombres={})),
        ]

    def poner_modelos(self, m, ajustes):
        """Instalar un modelo no baja nada, y elegir otro no cambia con cuál se está haciendo la prueba."""
        self.usa = {p: ajustes[f"modelos.{p}"] for p in PAPELES}
        self.modelos = {n: 5 * 2**30 for n in self.usa.values() if n}

        self.lugar_de = {}  # en qué carpeta pidió cada uno

        def instalar(modelo, para="", solo=False, carpeta=None):
            self.modelos[modelo.nombre], self.lugar_de[modelo.nombre] = modelo.bytes, carpeta
            if para in PAPELES:
                self.usa[para] = modelo.nombre
        m._hay, m._borrar, m.instalar = lambda: self.modelos, self.modelos.pop, instalar
        m.usos = lambda nombre: [p for p, n in self.usa.items() if n == nombre]
        m.poner = lambda clave, nombre: self.usa.update({clave.partition(".")[2]: nombre})
        m.esperar = lambda nombre, trabajo: dict(estado="anda", motivo="", velocidad=40, herramientas=True, ve=False, piensa=False, espanol=True, contexto=32768, ocupa=0, placa=0)

    def _buscar_modelos(self, que, ficha, trabajo=None, cuantos=5):
        palabras = normal(que).split()
        return [m for m in _MODELOS if any(p in normal(f"{m.nombre} {m.detalle}") for p in palabras)], []

    def _resolver_modelo(self, texto, ficha, trabajo=None):
        dicho = normal(texto).strip()
        for m in _MODELOS:
            if dicho in (normal(x) for x in (m.nombre, m.nombre.partition(":")[0], m.url, f"{m.nombre.partition(':')[0]}-GGUF")):
                return m
        parecidos = self._buscar_modelos(texto.replace(":", " "), ficha)[0]
        raise NoEsta(f"no encontré ningún modelo que se llame «{texto}»" + (f". Parecidos: {', '.join(m.nombre for m in parecidos)}" if parecidos else ""), parecidos)

    # --- Ventanas ---

    def _ver(self, v):
        return Ventana(v.id, v.titulo, v.programa, v.exe, v.pid, v.estado, v.monitor, v is self.activa)

    def _activar(self, id):
        v = self[id]
        self.abiertas.remove(v)
        self.abiertas.insert(0, v)
        v.estado = "normal" if v.estado == "minimizada" else v.estado
        return True

    def _acomodar(self, id, accion, numero=None):
        time.sleep(self.demora)
        v = self[id]
        if v.administrador:
            raise RuntimeError("ese programa corre como administrador, y Windows no deja que otro lo mueva ni le cambie el tamaño: esa parte te toca a ti")
        if accion == "minimizar":
            v.estado = "minimizada"
            return True
        estaba, v.monitor = v.monitor, ventanas.monitor(numero or v.monitor).numero
        if accion in ventanas._PARTES:
            v.estado, v.lugar = "normal", ventanas._parte(MONITORES[v.monitor - 1].trabajo, accion)
            return True
        corre = MONITORES[v.monitor - 1].area[0] - MONITORES[estaba - 1].area[0]
        v.lugar = (v.lugar[0] + corre, v.lugar[1], v.lugar[2] + corre, v.lugar[3])
        if accion == "maximizar":
            v.estado = "maximizada"
        elif accion == "restaurar" or v.estado == "minimizada":
            v.estado = "normal"
        return self._activar(id) if accion == "activar" else True

    def _volver(self, id, lugar):
        v = self[id]
        v.estado, v.monitor, v.lugar = lugar[0], lugar[1], tuple(lugar[2:])
        return True

    def _cerrar(self, id, segundos=4):
        time.sleep(self.demora)
        v = self[id]
        if v.pregunta or v.administrador:
            return False
        self.abiertas.remove(v)
        self.cerradas.append(v)
        return True

    # --- El video de YouTube ---

    anterior = ""  # cómo se llama la página a la que se puede volver

    def _en_el_video(self, id, **cambia):
        if not re.search(r".{3,} - YouTube", self[id].titulo):
            raise reproductor.SinVideo("no veo ningún video de YouTube en esa ventana")
        if self.video["anuncio"]:
            raise reproductor.SinVideo("está pasando un anuncio, y hasta que termine YouTube no deja moverse por el video")
        self.video.update(cambia)
        return self.video

    def _ir_a(self, id, segundo):
        if segundo and segundo >= self._en_el_video(id)["dura"]:
            raise reproductor.SinVideo(f"ese video dura {reproductor.reloj(self.video['dura'])}")
        return self._en_el_video(id, va=segundo)["va"]

    def _poner_video(self, id, que, si):
        ya = self._en_el_video(id)[que] == si
        self.video[que] = si
        return True, ya

    def _otra_pagina(self, id, titulo):
        if titulo:
            navegador = self[id].titulo.rpartition(" - ")[2]
            self.anterior, self[id].titulo = self[id].titulo.rpartition(" - ")[0], f"{titulo} - {navegador}"
        return titulo and self[id].titulo

    # --- Controles, teclado y mouse ---

    def _leer(self, id, buscar="", limite=60):
        palabras = normal(buscar).split()
        hallados = [c for c in self[id].controles if all(p in normal(f"{c.nombre} {c.id} {c.valor} {c.tipo}") for p in palabras)]
        hallados.sort(key=lambda c: c.tipo == "texto")
        return hallados[:limite], len(hallados)

    def _pulsar(self, id, c):
        self.clics.append((self[id].titulo, c.nombre))
        if c.tipo == "casilla":
            c.marcado = not c.marcado
        if c.al_pulsar:
            c.al_pulsar(self[id])
        return "control"

    def _escribir(self, id, c, texto, agregar=False, comprobar=lambda: None, clave=False):
        if c.clave and not clave:
            raise ValueError("ese campo es de contraseña: si el usuario la guardó, se escribe con usar_clave. Si no, la escribe él")
        self[id]  # si se cerró, no hay dónde escribir
        c.valor = c.valor + texto if agregar else texto
        return True, "control"

    def _marcar(self, c, si):
        if c.marcado is None:
            raise ValueError("ese control no se marca ni se desmarca")
        c.marcado = si
        return True

    def _elegir(self, id, c, opcion):
        elegida = next((o for o in c.opciones if normal(opcion) in normal(o)), None)
        if elegida is None:
            raise ValueError(f"no está la opción «{opcion}». Hay: {', '.join(c.opciones)}")
        c.valor = elegida
        return True

    def _en_punto(self, x, y, subir=False):
        v = self.activa
        return next((c for c in v.controles if c.area[0] <= x < c.area[2] and c.area[1] <= y < c.area[3]), None) if v else None

    def _documento(self, id, maximo=12000):
        v = self[id]
        return (v.texto or "\n".join(c.nombre + (f": {c.valor}" if c.valor else "") for c in v.controles if c.nombre))[:maximo]

    def _teclas(self, id, combinacion):
        entrada.interpretar(combinacion)
        self.teclas.append((self[id].titulo, normal(combinacion)))
        if normal(combinacion).replace(" ", "") == "alt+f4":
            self._cerrar(id)

    def _con_teclado(self, id, texto, comprobar=lambda: None):
        v = self[id]
        campo = next((c for c in v.controles if c.tipo == "campo" and not c.clave), None)
        if campo:
            campo.valor += texto
        else:
            v.texto += texto

    def _clic(self, id, x, y, doble=False, derecho=False):
        v, c = self[id], self._en_punto(x, y)
        a, b = x - v.lugar[0], y - v.lugar[1]
        dibujado = next((n for n, (x1, y1, x2, y2) in v.dibujados.items() if x1 <= a < x2 and y1 <= b < y2), f"({a}, {b})")
        self.clics.append((v.titulo, c.nombre if c else dibujado))
        if c and c.al_pulsar:
            c.al_pulsar(v)
        elif not c and v.despues and dibujado in v.dibujados:
            v.imagen, v.dibujados = v.despues, {}

    def _que_hay(self, v, x, y):
        a, b, c = x - v.lugar[0], y - v.lugar[1], self._en_punto(x, y)
        return c.nombre if c else next((n for n, (x1, y1, x2, y2) in v.dibujados.items() if x1 <= a < x2 and y1 <= b < y2), f"({a}, {b})")

    def _arrastrar(self, id, x1, y1, x2, y2, comprobar=None):
        self.clics.append((self[id].titulo, f"{self._que_hay(self[id], x1, y1)} → {self._que_hay(self[id], x2, y2)}"))

    def _apuntar(self, id, x, y):
        v, c = self[id], self._en_punto(x, y)
        a, b = x - v.lugar[0], y - v.lugar[1]
        self.mouse = v.titulo, c.nombre if c else next((n for n, (x1, y1, x2, y2) in v.dibujados.items() if x1 <= a < x2 and y1 <= b < y2), f"({a}, {b})")
        return True

    # --- Consola, Registro, contraseñas y descargas ---

    def _en_consola(self, texto, administrador=False):
        self.corridos.append((texto, administrador))
        return self.consola(texto)

    def _ajustes(self):
        """Los de Windows, con lo mismo para elegir que una PC común."""
        w, hay = self.windows, {
            "resolucion": lambda cual="": {f"{a}x{b}": [1, a, b, w["modo"][3]] for a, b in ((1920, 1080), (1600, 900), (1280, 720))},
            "frecuencia del monitor": lambda cual="": {f"{hz} Hz": [*w["modo"][:3], hz] for hz in (144, 60)},
            "salida de sonido": lambda cual="": {"Parlantes (Realtek)": "p1", "Auriculares (HyperX)": "p2"}, "microfono": lambda cual="": {"Micrófono (HyperX)": "m1", "Micrófono (Realtek)": "m2"},
            "plan de energia": lambda cual="": {"Equilibrado": "g1", "Alto rendimiento": "g2", "Economizador": "g3"}, "impresora": lambda cual="": {x: x for x in ("HP LaserJet", "Microsoft Print to PDF")}}

        def uno(que, a):
            donde = "modo" if que in ("resolucion", "frecuencia del monitor") else que
            return replace(a, leer=lambda cual="": self.inicio[preferencias.al_inicio(cual)["nombre"]] if que == "inicio" else w[donde], opciones=hay.get(que, a.opciones),
                           dejar=lambda valor, cual="": self.inicio.update({preferencias.al_inicio(cual)["nombre"]: valor}) if que == "inicio" else w.update({donde: valor}))
        return {que: uno(que, a) for que, a in _AJUSTES.items()}

    def _terminar(self, pids, segundos=4):
        self.abiertas = [v for v in self.abiertas if v.pid not in pids]
        return set()

    def _wmi(self, consulta, espacio=""):
        suyo = re.search(r"Name='(\w+)'", consulta)
        return [dict(Name=n, DisplayName=t, State=e, StartMode=i) for n, (t, e, i) in self.servicios.items() if not suyo or n == suyo[1]] if "Win32_Service" in consulta else []

    def _anotar_en_registro(self, raiz, ruta, nombre, valor):
        suyos = self.registro.setdefault(f"{raiz}\\{ruta}", {})
        if valor is None:
            suyos.pop(nombre, None)
        else:
            suyos[nombre] = tuple(valor)

    def _mirar_registro(self, raiz, ruta):
        esta = f"{raiz}\\{ruta}"
        hijas = sorted({k[len(esta) + 1:].split("\\")[0] for k in self.registro if k.startswith(esta + "\\")})
        if esta not in self.registro and not hijas:
            raise FileNotFoundError(esta)
        return [(n, d, t) for n, (d, t) in self.registro.get(esta, {}).items()], hijas

    def _secreto(self, nombre):
        credenciales.recordar_para_tapar(self.claves[nombre]["valor"])
        return self.claves[nombre]["valor"]

    def _hay_para_bajar(self, url):
        if url not in self.sitios:
            raise ValueError("no pude ver qué hay ahí: el sitio dice que esa página no existe")
        nombre, contenido, _ = self.sitios[url]
        return url, {"nombre": nombre, "bytes": len(contenido), "sitio": url.split("/")[2], "final": url}

    def _bajar(self, a, destino, avance=None, abrir=None):
        Path(destino).write_bytes(self.sitios[a.url][1])

    # --- Lo que se ve ---

    def _foto(self, id, maximo=1600, minimo=0, parte=None):
        v = self[id]
        if v.estado == "minimizada":
            raise ValueError("esa ventana está minimizada")
        if not v.imagen:
            raise RuntimeError("esa ventana no se dejó capturar")
        i, a, d, b = v.lugar
        area = (max(parte[0], i), max(parte[1], a), min(parte[2], d), min(parte[3], b)) if parte else v.lugar
        ancho, alto = area[2] - area[0], area[3] - area[1]
        escala = max(min(1, maximo / max(ancho, alto)), minimo / max(ancho, alto))
        medida, foto = (round(ancho * escala), round(alto * escala)), self._carpeta / f"foto{next(_numeros)}.png"
        imagenes.guardar_como(v.imagen, foto, *medida, (area[0] - i, area[1] - a, ancho, alto))
        return captura.Captura(foto.read_bytes(), *medida, area)

    def _foto_de_monitor(self, numero=None, maximo=1600):
        v = next((v for v in self.abiertas if v.monitor == (numero or 1) and v.imagen and v.estado != "minimizada"), None)
        if not v:
            raise RuntimeError("ese monitor no se dejó capturar")
        return self._foto(v.id, maximo)

    # --- Sonido, programas, archivos y lo demás ---

    def _volumen(self, porcentaje, silencio=None):
        self.volumen = self.volumen if porcentaje is None else porcentaje
        self.silencio = self.silencio if silencio is None else silencio

    def _programa(self, id):
        nombre = next(n for n, (exe, _, _) in PROGRAMAS.items() if exe == id)
        ya = self.de(nombre)
        if ya and nombre not in ("Bloc de notas", "Explorador de archivos"):
            self._activar(ya[0].id)
        else:
            self.abrir(nombre)

    def _archivo_con(self, ruta, programa):
        self.archivos.append(Path(ruta))
        self.abrir(programa, f"{Path(ruta).name} - {programa}")

    def _en_su_carpeta(self, ruta):
        self.mostrados.append(Path(ruta))
        self.abrir("Explorador de archivos", Path(ruta).parent.name)

    def _archivo(self, ruta):
        if Path(ruta).suffix.lower() in self.sin_programa:
            raise OSError(22, "No hay ninguna aplicación asociada", None, 1155)
        self.archivos.append(Path(ruta))
        if Path(ruta).is_dir():
            self.abrir("Explorador de archivos", Path(ruta).name)
            return
        programa = next((n for n, tipos in _ABRE.items() if Path(ruta).suffix.lower() in tipos.split()), "Bloc de notas")
        self.abrir(programa, f"{Path(ruta).name} - {programa}")

    def _en_spotify(self, url):
        self.paginas.append(url)
        self._programa("spotify.exe")

    def _pagina(self, url, navegador=None):
        cual = next((n for n, exe in self.navegadores.items() if exe == navegador), "Google Chrome")
        self.paginas.append(url)
        ya = self.de(cual)
        if ya:
            self._activar(ya[0].id)
        else:
            self.abrir(cual)
        self.abiertas[0].titulo = f"{url.split('/')[2]} - {cual}"
        if re.match(r"https://www\.youtube\.com/(?:watch|results)", url):
            self.abiertas[0].titulo = f"{'Un video' if '/watch' in url else 'Una búsqueda'} - YouTube - {cual}"
        elif url.startswith("https://www.google.com/search"):
            self.abiertas[0].titulo = f"Una búsqueda - Buscar con Google - {cual}"

    def _borrar(self, rutas):
        for r in map(Path, rutas):
            if not r.exists():
                raise ValueError(f"no existe {r}")
        for r in map(Path, rutas):
            self.borrados[r] = self._carpeta / f"papelera{next(_numeros)}"
            shutil.move(r, self.borrados[r])

    def _recuperar(self, rutas):
        for r in map(Path, rutas):
            shutil.move(self.borrados.pop(r), r)
        return [Path(r) for r in rutas]

    def _estado(self):
        return {"cpu": {"uso": 34, "ghz": 4.2, "temperatura": 61}, "ram": {"usada": 18.4, "total": 31.9, "uso": 58},
                "gpu": {"uso": 12, "temperatura": 47, "vatios": 38, "vram_usada": 7.4, "vram_total": 12.0, "nombre": "NVIDIA GeForce RTX 3060"},
                "discos": [{"disco": 0, "unidades": ["C:"], "uso": 3, "lee": 0.2, "escribe": 0.1, "temperatura": 39,
                            "espacio": [{"unidad": "C:", "libre": 121, "total": 238}]}], "red": {"baja": 0.4, "sube": 0.1}}

    def _actividad(self, exes, segundos=1):
        suyos = [v.exe for v in self.abiertas if v.exe in exes]
        return {"procesos": len(suyos), "sin_medir": 0, "cambian": 0, "placa": 0, "disco": 0, "cpu": max((self.trabajan.get(x, 0) for x in suyos), default=0)}

    def _consumo(self, cuantos=5, segundos=0.6):
        filas = [("Google Chrome", 9, 2100), ("Discord", 4, 640), ("Spotify", 2, 380), ("Steam", 1, 290)][:cuantos]
        return {"por_procesador": [{"programa": p, "cpu": c, "ram_mb": r} for p, c, r in filas],
                "por_memoria": [{"programa": p, "cpu": c, "ram_mb": r} for p, c, r in filas]}

    def _corrida(self, orden, carpeta, entorno=None, memoria=0):
        class Terminada:
            codigo, salida = (self._en_consola(consola.en_claro(orden[-1])) if orden[0] == consola.POWERSHELL else
                              self.comando(" ".join([Path(orden[0]).stem, *orden[1:]]), Path(carpeta)))
            segundos, empezo = 0.5, time.monotonic()

            def esperar(self, segundos):
                return True

            def cortar(self):
                pass
        return Terminada()

    def _en_la_casa(self, ruta, cuerpo=None):
        """Contesta como Home Assistant."""
        que, _, resto = ruta.partition("/")
        if (cuerpo or {}).get("entity_id", resto or None) not in {None, *self.casa}:
            raise SinRed("no existe", 404)
        if que == "states":
            fichas = {i: {"entity_id": i, "state": d["estado"], "attributes": {"friendly_name": d["nombre"], "device_class": d.get("clase")}} for i, d in self.casa.items()}
            return fichas[resto] if resto else list(fichas.values())
        aparato, servicio = self.casa[cuerpo["entity_id"]], resto.split("/")[1]
        if servicio in ("turn_on", "turn_off"):
            aparato["estado"] = servicio.removeprefix("turn_")
        aparato["estado"] = {"unlock": "unlocked", "lock": "locked", "open_cover": "opening", "close_cover": "closing", "alarm_arm_away": "arming",
                             "alarm_disarm": "disarmed"}.get(servicio, aparato["estado"])
        aparato.update({c: v for c, v in cuerpo.items() if c != "entity_id"})
        return []

    def _winget(self, orden, *args, espera=60):
        id = args[args.index("--id") + 1] if "--id" in args else ""
        if orden == "uninstall":
            return (0, "Desinstalado") if self.puestos.pop(args[args.index("--name") + 1], None) else (1, "No se encontró ningún paquete.")
        if orden == "search":
            hallados = [(n, i) for i, n in _CATALOGO.items() if normal(args[0]) in normal(f"{n} {i}")]
            return (0, "\n".join(["Nombre  Id  Versión", *(f"{n}  {i}  1.0" for n, i in hallados)])) if hallados else (1, "No se encontró ningún paquete.")
        if id not in _CATALOGO or (orden == "list" and id not in self.instalados):
            return 1, "No se encontró ningún paquete."
        if orden == "install":
            self.instalados.add(id)
        return 0, f"Encontrado {_CATALOGO[id]} [{id}]\nVersión: 1.0\nLicencia: libre"
