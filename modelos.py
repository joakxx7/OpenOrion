"""Los modelos de IA que ORION se instala: los baja de donde los publican, los prueba en esta PC y recién ahí quedan para usar.

Los de la biblioteca de Ollama los baja y los abre Ollama. Los de Hugging Face, y los que ya haya en el disco, los abre cerebro/llamacpp.py.
Lo que falta instalar queda anotado: si se corta internet, empieza un juego o se cierra ORION, después sigue desde donde quedó.
"""

import json
import logging
import re
import shutil
import struct
import threading
import time
import zipfile
import zlib
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path

import lugares
import red
from ajustes import AQUI
from cerebro import llamacpp
from cerebro.motores import ErrorMotor, Mensaje, Pedido
from cerebro.trabajos import Cancelado, Trabajo
from componentes import Archivo, Cancelada, ErrorComponente, Preparador, SinConexion
from herramientas import base
from memoria import ahora, normal
from mejoras import DE_PROGRAMA
from web import catalogos
from web.catalogos import AQUI_MISMO, OLLAMA
from windows import energia, entrada, equipo

# Para qué puede usar cada uno, y cómo se dice.
PAPELES = {"principal": "para pensar", "ligero": "en modo gaming", "vision": "para mirar la pantalla", "pesado": "para programar y los encargos"}
COMPARAR = "comparar"    # en lugar de un papel: probarlo contra el de ahora, y quedarse con el que ande mejor
_INSISTIR = 90           # segundos antes de volver a probar, si se cortó internet
_CADA = 7                # días entre una búsqueda y otra de algo mejor, por su cuenta
_QUIETA = 600            # segundos sin que nadie use la PC para ponerse a buscar
_LENTO = 8               # palabras por segundo: por debajo, el modelo se siente lento y conviene ofrecer otro
_MIRAR_LENTO = 600       # segundos entre una revisión de la velocidad y la siguiente
_LIBRES = 20 * 2**30     # lo que tiene que quedar en el disco después de bajar uno que nadie pidió
_POCO = 12288            # con menos contexto que esto no le entran todas las herramientas
_RELEASES = "https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=5"
_DE_LLAMACPP = "https://github.com/ggml-org/llama.cpp/releases/download/"

_DE_SIEMPRE = re.compile(r"\b(?:el|la|los|las|de|que|en|una?|es|para|con|por|del|al)\b")
_QUIEN = "Eres ORION, el asistente de una PC con Windows. Contestas en español, corto y claro."
_CAPITAL = {"type": "object", "required": ["capital"], "properties": {"capital": {"type": "string"}}}


def pesa(bytes):
    return (f"{bytes / 2**30:.1f} GB" if bytes >= 2**30 else f"{bytes / 2**20:.0f} MB").replace(".", ",")


def como_entra(bytes, ficha=None):
    """Cómo le va a andar en esta PC, antes de bajarlo."""
    return {"placa": "entra entero en la placa de video", "repartido": "no entra entero en la placa: se reparte con la memoria y contesta más lento",
            "apenas": "es más grande que la memoria de esta PC: puede no abrir, o tardar minutos en cada respuesta"}.get(
                catalogos.como_entra(bytes, ficha or equipo.ficha()), "")


def contar(p):
    """Cómo salió la prueba, en palabras."""
    if p["estado"] != "anda":
        return p["motivo"]
    v = p["velocidad"]
    ritmo = "rápido" if v >= 25 else "a buen ritmo" if v >= 10 else "lento" if v >= 4 else "muy lento"
    hace = [x for x, si in (("usa mis herramientas", p["herramientas"]), ("ve imágenes", p["ve"]), ("siempre razona antes de contestar", p["piensa"])) if si]
    peros = [x for x, si in (("no logró usar mis herramientas, así que sirve solo para charlar", not p["herramientas"]), ("no habla bien español", not p["espanol"]),
                             ("recuerda poco de la charla", 0 < p["contexto"] < _POCO)) if si]
    placa = "" if not p["ocupa"] else f"usa {pesa(p['placa'])} de la placa" if p["placa"] else "trabaja en el procesador"
    return "; ".join(filter(None, [f"contesta {ritmo} ({v:.0f} tokens por segundo)", " y ".join(hace), placa, ", ".join(peros)]))


def _circulo(lado=224):
    """Un círculo rojo sobre blanco: para ver si de verdad ve."""
    medio = lado / 2
    filas = b"".join(b"\0" + b"".join(b"\xe0\x10\x18" if (x - medio) ** 2 + (y - medio) ** 2 < (lado * 0.36) ** 2 else b"\xff\xff\xff" for x in range(lado)) for y in range(lado))

    def parte(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))
    return b"\x89PNG\r\n\x1a\n" + parte(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 2, 0, 0, 0)) + parte(b"IDAT", zlib.compress(filas)) + parte(b"IEND", b"")


class Modelos:
    """De a uno y aparte. Le deja el lugar al usuario en todo: la conexión mientras juega, y el modelo cuando pide algo."""

    def __init__(self, memoria, ajustes, motores, evaluaciones, gaming, trabajos, parada, avisar):
        self._memoria, self._ajustes, self._motores, self._evaluaciones = memoria, ajustes, motores, evaluaciones
        self._gaming, self._trabajos, self._parada, self._avisar = gaming, trabajos, parada, avisar
        self.poner = ajustes.cambiar  # el programa pone el suyo, que además le avisa a la ventana
        self.apodos = dict            # {cómo llama el usuario a sus IA propias: su nombre acá}
        self.otro_trabaja = lambda: False  # si otra parte de ORION está usando la placa por su cuenta
        self._candado = threading.RLock()
        self._cola = memoria.meta("modelos") or []
        self._hilo, self._cancelado, self._interno = None, threading.Event(), None
        self._va, self._proxima, self._cerrado = {}, 0, False
        self._miro_lento = 0  # cuándo toca volver a fijarse si el modelo va lento
        self._mudanza = {}  # cómo va, mientras los pasa a otra carpeta
        evaluaciones.cede = lambda: bool(self._interno)

    @property
    def _local(self):
        return self._motores.local

    def _hay(self):
        """{nombre: cuánto ocupa} de los instalados."""
        return self._local.instalados()

    @property
    def trabajando(self):
        return bool(self._hilo) and self._hilo.is_alive()

    # ---------- Los que hay ----------

    def lista(self):
        """Los instalados, para qué se usa cada uno y cómo salió su prueba, y los que se están instalando."""
        directos, vistos = llamacpp.anotados(), llamacpp.probados()
        cargados = {m["name"]: m.get("size_vram", 0) for m in self._local.cargados()}
        with self._candado:
            cola = [{"nombre": x["nombre"], "bytes": x["bytes"], "para": x["para"], "solo": x["solo"], **(self._va or {"paso": "Empezando"} if n == 0 else {"paso": "En espera"})} for n, x in enumerate(self._cola)]
        return {"instalados": [{"nombre": n, "bytes": b, "con": "llama.cpp" if n in directos else "Ollama", "usos": self.usos(n), "cargado": n in cargados,
                                "placa": cargados.get(n, 0), "prueba": contar(vistos[n]) if vistos.get(n, {}).get("momento") else ""} for n, b in sorted(self._hay().items())],
                "cola": cola, "propuesto": self._memoria.meta("modelos_propuesto") or None, "mudanza": self._mudanza or None,
                "lugar": {"carpeta": str(lugares.ahora()), "libre": lugares.libre(lugares.ahora()), "de_siempre": not lugares.viajes(None)}}

    def usos(self, nombre):
        return [p for p in PAPELES if self._ajustes[f"modelos.{p}"] == nombre]

    def cual(self, dicho):
        """El instalado que se llama así. Alcanza con una parte del nombre, si hay uno solo."""
        hay, buscado = list(self._hay()), normal(dicho).strip()
        buscado = self.apodos().get(buscado, buscado)
        cuales = [n for n in hay if normal(n) == buscado] or [n for n in hay if normal(n).startswith(buscado)] or [
            n for n in hay if all(p in normal(n) for p in re.findall(r"[\w.]+", buscado))]
        if len(cuales) != 1 or not buscado:
            raise ValueError(f"{'hay varios que se llaman así' if cuales else f'no tengo instalado ningún modelo «{dicho}»'}. Tengo: {', '.join(cuales or hay) or 'ninguno'}")
        return cuales[0]

    def usar(self, dicho, para="principal"):
        """Desde ahora ese es el que hace eso. Devuelve cómo se llama."""
        nombre = self.cual(dicho)
        visto = llamacpp.probados().get(nombre) or {}
        if visto.get("estado", "anda") != "anda":
            raise ValueError(f"{nombre} no sirve para eso: {visto['motivo'].lower()}")
        if para == "vision" and visto.get("ve") is False:
            raise ValueError(f"{nombre} no ve imágenes")
        self.poner(f"modelos.{para}", nombre)
        self._local.soltar()  # el de antes, si estaba cargado
        return nombre

    def quitar(self, dicho):
        nombre = self.cual(dicho)
        if nombre in self.apodos().values():
            raise ValueError(f"{nombre} es una IA propia: se borra en Evolución, en IA propia. Bórrala con manejar_ia")
        if usos := self.usos(nombre):
            raise ValueError(f"{nombre} es el que uso {' y '.join(PAPELES[p] for p in usos)}. Primero elige otro para eso")
        self._borrar(nombre)
        return nombre

    def _borrar(self, nombre):
        """Del disco, si lo bajó ORION. Uno que ya estaba en la PC queda donde está: solo se deja de usar."""
        d = llamacpp.anotados().get(nombre)
        if not d:
            self._local.quitar(nombre)
        else:
            if self._local.directo.nombre == nombre:
                self._local.directo.cerrar()
            llamacpp.anotar(nombre)
            suya = Path(d["archivo"]).parent
            if suya.parent == llamacpp.LUGAR or d.get("bajado"):
                _sacar_carpeta(suya)
            self._local.olvidar()
        llamacpp.anotar_prueba(nombre)

    # ---------- Pedir uno ----------

    def instalar(self, m, para="", solo=False, carpeta=None):
        """m: el que eligió catalogos.resolver(). Lo anota y lo empieza a bajar aparte. solo: nadie lo pidió, así que trabaja nada más que con la PC quieta.

        carpeta: dónde lo quiere el usuario. Los de Ollama van todos juntos: si lo pide en otra, se pasan todos.
        """
        if para and para != COMPARAR and para not in PAPELES:
            raise ValueError("no sé para qué lo quieres usar")
        with self._candado:
            if m.nombre in self._hay():
                raise ValueError(f"{m.nombre} ya está instalado")
            if any(x["nombre"] == m.nombre for x in self._cola):
                raise ValueError(f"ya estoy instalando {m.nombre}")
            if self._mudanza:
                raise ValueError("estoy pasando los modelos a otra carpeta. Pídemelo cuando termine")
            if (self._memoria.meta("modelos_propuesto") or {}).get("nombre") == m.nombre:
                self._memoria.meta("modelos_propuesto", {})
            self._cola.append({**json.loads(json.dumps(asdict(m))), "para": para, "solo": solo, "paso": "bajar", "lugar": str(carpeta or "")})
            self._guardar()
            self._proxima = 0
        self.revisar()

    def esperar(self, nombre, trabajo):
        """Para una misión que lo necesita para seguir. Devuelve cómo salió su prueba, o None si no quedó instalado."""
        antes = trabajo.estado
        trabajo.poner_estado("esperando", f"que se instale {nombre}")
        try:
            while any(x["nombre"] == nombre and x["paso"] != COMPARAR for x in self._cola):
                trabajo.dormir(0.5)
        finally:
            trabajo.poner_estado(antes)
        return llamacpp.probados().get(nombre) if nombre in self._hay() else None

    def cancelar(self, cual=""):
        """El usuario no lo quiere más: lo que se haya bajado se borra. cual: el nombre, o el título de su tarjeta. Devuelve si había algo."""
        with self._candado:
            if self._mudanza and cual in ("", self._mudanza["titulo"]):
                self._cancelado.set()
                return True
            x = next((x for x in self._cola if cual in ("", x["nombre"], _titulo(x))), None)
            if not x:
                return False
            andando = self.trabajando and x is self._cola[0]
            self._sacar(x)
            if andando:
                self._frenar()  # al terminar, su hilo limpia
                return True
        if x.get("evaluacion"):
            self._evaluaciones.parar()
        self._limpiar(x)
        self._contar(x, estado="cancelado")
        return True

    # ---------- Dónde se guardan ----------

    def mudar(self, base):
        """Los pasa todos a esa carpeta, aparte. None: al lugar de siempre."""
        with self._candado:
            if self.trabajando or self._cola:
                raise ValueError("estoy instalando un modelo. Cuando termine los paso")
            if not lugares.revisar(base):
                raise ValueError("los modelos ya están ahí")
            self._mudanza = {"titulo": f"Pasar los modelos a {base or 'su lugar de siempre'}", "paso": "Empezando", "detalle": "", "total": 0}
            self._aparte(self._mudar, base)

    def _mudar(self, base, cancelado):
        def contar(estado="en curso", **como):
            self._mudanza.update(como)
            self._avisar({"tipo": "tarea", "estado": estado, **self._mudanza})
        try:
            contar()
            self._llevar(base, contar, cancelado)
            contar("listo", total=1)
            self._aviso("Los modelos ya están en su lugar", f"Quedaron en {lugares.ahora()}. Los próximos también van ahí. Si tienes abierto Ollama, ciérralo y vuelve a abrirlo.")
        except Cancelada:
            contar("cancelado")
        except (OSError, ValueError) as e:
            contar("error", error=f"no pude pasarlos, así que siguen donde estaban: {e}")
        finally:
            self._mudanza = {}

    def _llevar(self, base, contar, cancelado):
        def comprobar():
            while self._gaming.activo or self._parada.activa or cancelado.is_set():  # mover varios gigas se nota en un juego: espera
                if cancelado.wait(0.5):
                    raise Cancelada

        def soltar():
            limite = time.monotonic() + 120
            while self._trabajos.ocupado and time.monotonic() < limite:  # que termine lo que está contestando
                comprobar()
                time.sleep(0.2)
            self._local.apagar()
        lugares.pasar(base, lambda hecho, total: contar(paso="Pasando los modelos", detalle=f"{pesa(hecho)} de {pesa(total)}", total=hecho / max(1, total)), comprobar, soltar)
        self._local.olvidar()

    # ---------- Trabajar ----------

    def revisar(self):
        """Cada pocos segundos: sigue con lo que falte, o se detiene si alguien necesita la PC."""
        with self._candado:
            if self._cerrado:
                return
            x = next(iter(self._cola), None)
            espera = x and self._en_espera(x)
            if self.trabajando:
                if espera and not self._cancelado.is_set():
                    self._frenar()
            elif espera:
                self._pausado(x, espera)
            elif x and x["paso"] == COMPARAR:
                self._comparar(x)
            elif x and time.monotonic() >= self._proxima:
                self._aparte(self._seguir, x)
            elif not x and self._toca_buscar():
                self._memoria.meta("modelos_busque", ahora())
                self._aparte(self._buscar_mejor)
        self._avisar_si_lento()

    def _mas_liviano_que(self, nombre):
        """Un modelo instalado que pese bastante menos que el de ahora, para ir más rápido. '' si no hay otro mejor."""
        hay = self._hay()
        peso = hay.get(nombre, 0)
        candidatos = {n: b for n, b in hay.items() if b and peso and b <= peso * 0.6 and n != nombre and n not in self.apodos().values()}
        return min(candidatos, key=candidatos.get) if candidatos else ""

    def _avisar_si_lento(self):
        """Cada tanto: si el modelo de ahora viene contestando lento en esta PC, lo dice una sola vez y ofrece uno más liviano o una IA por internet."""
        if time.monotonic() < self._miro_lento or self._ajustes["motor"] != "local" or self._gaming.activo or self.trabajando or self._cola:
            return
        self._miro_lento = time.monotonic() + _MIRAR_LENTO
        actual = self._ajustes["modelos.principal"]
        if not actual or self._memoria.meta("modelo_lento_avisado") == actual:
            return
        vels = [f["velocidad"] for f in self._memoria.filas(
            "SELECT velocidad FROM trabajos WHERE modelo = ? AND velocidad > 0 AND terminado > datetime('now', 'localtime', '-7 days') ORDER BY id DESC LIMIT 8", actual)]
        if len(vels) < 4:
            return
        media = sorted(vels)[len(vels) // 2]
        if media >= _LENTO:
            return
        self._memoria.meta("modelo_lento_avisado", actual)
        liviano = self._mas_liviano_que(actual)
        oferta = (f"Si quieres voy más rápido con {liviano}, que ya tienes instalado: elígelo aquí" if liviano
                  else "Si quieres, conecta otra IA por internet en Ajustes, Inteligencia: piensa ella y no gasta tu placa")
        self._aviso("Te contesto algo lento", f"{actual} viene respondiendo despacio en esta PC, unas {media:.0f} palabras por segundo. {oferta}.")

    def _aparte(self, hacer, *datos):
        self._cancelado = threading.Event()
        self._hilo = threading.Thread(target=hacer, args=(*datos, self._cancelado), daemon=True, name="modelos")
        self._hilo.start()

    def _en_espera(self, x):
        """Por qué ahora no puede seguir. «» si puede."""
        if self._parada.activa:
            return "Sigue cuando me reanudes"
        if self._gaming.activo:
            return "Sigue cuando termines de jugar"
        if x["paso"] != "bajar" and self.otro_trabaja():
            return "Lo pruebo cuando termine de enseñarle a tu IA"
        return "Sigue cuando no estés usando la PC" if x["solo"] and entrada.segundos_sin_usar() < 60 else ""

    def _pausado(self, x, motivo):
        if self._va.get("detalle") != motivo:
            self._contar(x, paso="En pausa", detalle=motivo, total=self._va.get("total"))

    def _frenar(self):
        self._cancelado.set()
        self.ceder()

    interrumpir = _frenar

    def ceder(self):
        """El usuario necesita el modelo ya: la prueba que esté haciendo se corta, y se repite después."""
        if interno := self._interno:
            interno.cancelar()

    def cerrar(self):
        """Se cierra ORION. Sigue la próxima vez, desde donde quedó."""
        self._cerrado = True
        self._frenar()
        if self.trabajando:
            self._hilo.join(5)

    def _guardar(self):
        self._memoria.meta("modelos", self._cola)

    def _sacar(self, x):
        with self._candado:
            if x in self._cola:
                self._cola.remove(x)
                self._guardar()

    def _contar(self, x, estado="en curso", **como):
        """Una tarjeta con el avance. De los que instala por su cuenta no: eso se mira en Ajustes, si se quiere."""
        self._va = {"paso": "", "detalle": "", "total": None, **como} if estado == "en curso" else {}
        if not x["solo"]:
            self._avisar({"tipo": "tarea", "titulo": _titulo(x), "estado": estado, **como, **({"total": self._va["total"]} if self._va else {})})
        elif estado != "en curso":
            self._avisar({"tipo": "modelos"})

    def _aviso(self, titulo, texto):
        self._avisar({"tipo": "aviso", "titulo": titulo, "texto": texto, "panel": "ajustes", "vista": "modelos"})

    def _seguir(self, x, cancelado):
        """Uno, desde donde haya quedado hasta que se pueda usar."""
        try:
            if x["paso"] == "bajar":
                if x["sitio"] == OLLAMA and x.get("lugar"):
                    self._llevar(Path(x["lugar"]), lambda **como: self._contar(x, **como), cancelado)
                    x["lugar"] = ""
                    self._guardar()
                self._bajar(x, cancelado)
                self._anotar(x)
                x["paso"] = "probar"
                self._guardar()
            self._quedo(x, self._probar(x, cancelado))
        except Cancelada:
            if x in self._cola:  # solo se detuvo
                self._pausado(x, self._en_espera(x) or "Sigue la próxima vez que me abras")
            else:
                self._limpiar(x)
                self._contar(x, estado="cancelado")
        except SinConexion as e:
            self._proxima = time.monotonic() + _INSISTIR
            self._contar(x, paso="En pausa", detalle="Sigue cuando vuelva internet" if not red.hay_internet() else f"{str(e).partition('. ')[0]}. Vuelvo a probar enseguida", total=self._va.get("total"))
        except Exception as e:
            if isinstance(e, DE_PROGRAMA) and not isinstance(e, ValueError):
                logging.error("Instalando %s", x["nombre"], exc_info=e)
            self._sacar(x)
            self._limpiar(x)
            self._contar(x, estado="error", error=str(e) or type(e).__name__)

    # --- Bajarlo ---

    def _bajar(self, x, cancelado):
        p = Preparador(self._ajustes, lambda d: self._contar(x, **d), cancelado, self._local.servidor)
        try:
            if x["sitio"] == OLLAMA:
                p.bajar_modelo(x["nombre"], x["bytes"] / 2**20)
            elif x["sitio"] != AQUI_MISMO:
                p.bajar_partes([Archivo(*a) for a in (*x["archivos"], *filter(None, [x["mirar"]]))], _carpeta(x), f"Descargando el modelo {x['nombre']}")
        finally:
            x["capas"] = sorted(p.capas)  # para borrar lo que haya, si se arrepiente

    def _anotar(self, x):
        """Los que no son de Ollama se abren directo."""
        if x["sitio"] == OLLAMA:
            self._local.olvidar()
            return

        def donde(a):
            return "" if not a else a[1] if x["sitio"] == AQUI_MISMO else str(_carpeta(x) / a[0])
        primero = x["archivos"][0]
        llamacpp.anotar(x["nombre"], {"archivo": donde(primero), "mirar": donde(x["mirar"]), "bytes": x["bytes"], "huella": primero[2] or f"{x['nombre']}-{x['bytes']}",
                                      "sabe": ["completion"], "contexto": 0, "motor": "ollama", "url": x["url"], "licencia": x["licencia"], "bajado": x["sitio"] != AQUI_MISMO})
        self._local.olvidar()

    def _limpiar(self, x):
        """Lo que quedó de uno que no se va a usar."""
        if x["nombre"] in self._local.instalados():
            self._borrar(x["nombre"])
        elif x["sitio"] == OLLAMA:
            guardados = llamacpp.de_ollama()
            de_otros = "".join(p.read_text("utf-8", "replace") for p in (guardados / "manifests").rglob("*") if p.is_file())
            for capa in x.get("capas", ()):
                if capa not in de_otros:
                    _insistir(lambda capa=capa: [p.unlink() for p in (guardados / "blobs").glob(f"{capa.replace(':', '-')}*")])
        elif x["sitio"] != AQUI_MISMO:
            _sacar_carpeta(_carpeta(x))

    def _traer_llamacpp(self, x, cancelado):
        """El programa de llama.cpp, de su página en GitHub. Sale casi todos los días: entiende los modelos nuevos antes que Ollama."""
        que = "vulkan" if equipo.ficha()["vram"] >= 2 else "cpu"
        for version in red.traer_json(_RELEASES):
            a = next((a for a in version["assets"] if re.fullmatch(rf"llama-b\d+-bin-win-{que}-x64\.zip", a["name"])), {})
            if (a.get("digest") or "").startswith("sha256:") and a["browser_download_url"].startswith(_DE_LLAMACPP):
                break
        else:
            raise ErrorComponente("no encontré el programa de llama.cpp para Windows en su página")
        p = Preparador(self._ajustes, lambda d: self._contar(x, **d), cancelado, self._local.servidor)
        p.bajar_partes([Archivo(a["name"], a["browser_download_url"], a["digest"][7:], a["size"])], llamacpp.LUGAR, "Descargando el motor llama.cpp")
        paquete, destino = llamacpp.LUGAR / a["name"], llamacpp.OFICIAL.parent
        self._local.directo.cerrar()
        _sacar_carpeta(destino)
        destino.mkdir(parents=True)
        with zipfile.ZipFile(paquete) as z:
            for ruta in z.namelist():
                nombre = Path(ruta).name  # solo el nombre: nada puede salir de la carpeta
                if re.fullmatch(r"llama-server\.exe|[\w.-]+\.dll", nombre):
                    (destino / nombre).write_bytes(z.read(ruta))
        for dll in (AQUI / "bibliotecas").glob("*.dll"):  # de Microsoft: una PC recién instalada no las trae
            shutil.copy2(dll, destino / dll.name)
        paquete.unlink()
        llamacpp.olvidar_programas()

    # --- Probarlo ---

    def _probar(self, x, cancelado):
        """Que se haya bajado no quiere decir que ande. Un pedido del usuario siempre pasa primero: si llega uno en el medio, la prueba se corta y se repite después."""
        nombre, otro_motor = x["nombre"], False
        while True:
            self._contar(x, paso=f"Probando {nombre}", detalle="Lo abro y le pido unas pocas cosas")
            while self._trabajos.ocupado:
                if cancelado.wait(0.3):
                    raise Cancelada
            self._interno = t = Trabajo(f"Probar {nombre}", "interno")
            try:
                if cancelado.is_set():
                    raise Cancelada
                visto = self._examen(nombre, t)
            except Cancelado:
                if cancelado.is_set():
                    raise Cancelada from None
                continue
            except ErrorMotor as e:
                if "todavía no entiende" in str(e) and nombre in llamacpp.anotados() and not otro_motor:
                    otro_motor = True
                    self._traer_llamacpp(x, cancelado)
                    llamacpp.anotar(nombre, {**llamacpp.anotados()[nombre], "motor": "llama.cpp"})
                    self._local.olvidar()
                    continue
                visto = {"estado": "no anda", "motivo": str(e).rstrip(".")}
            finally:
                self._interno = None
            visto["momento"] = ahora()
            llamacpp.anotar_prueba(nombre, visto)
            self._local.olvidar()
            self._local.soltar()
            return visto

    def _examen(self, nombre, t):
        """Qué sabe hacer de verdad, más allá de lo que diga su página."""
        directo = nombre in llamacpp.anotados()
        if not directo and "completion" not in self._local.que_sabe(nombre):
            return {"estado": "no conversa", "motivo": "No conversa: sirve para buscar en textos"}
        motor = self._motores["local"]

        def pedir(dicho, imagenes=(), **mas):
            return motor.responder(Pedido(_QUIEN, [Mensaje("usuario", dicho, imagenes=list(imagenes))], t, rol=f"={nombre}", maximo=300, **mas))
        faro = "Explícame en dos oraciones qué es un faro."
        r = pedir(faro)
        if directo:
            d, f = llamacpp.anotados()[nombre], self._local.directo.ficha()
            llamacpp.anotar(nombre, {**d, **f, "sabe": [*f["sabe"], *(["vision"] if d["mirar"] and "vision" not in f["sabe"] else [])]})  # lo de mirar se abre solo si hace falta
            self._local.olvidar()
        piensa = bool(r.pensado)
        if piensa and directo:  # razona aunque no se le pida: este motor lo sabe frenar
            llamacpp.anotar(nombre, {**llamacpp.anotados()[nombre], "frenar": True})
            self._local.directo.cerrar()
            self._local.olvidar()
            r = pedir(faro)
            piensa = bool(r.pensado)
        if piensa:  # si no hay forma de frenarlo, hay que darle lugar para que llegue a contestar
            llamacpp.anotar_prueba(nombre, {"estado": "anda", "piensa": True})
            self._local.olvidar()
            r = pedir(faro)
        if not r.texto.strip():
            return {"estado": "no anda", "motivo": "Contestó vacío"}
        ritmo = t.uso.get("por_segundo") or 0
        ocupa = next((m for m in self._local.cargados() if m["name"] == nombre), {})
        sabe, ofrecidas = self._local.que_sabe(nombre), [base.todas[n] for n in ("poner_volumen", "abrir_programa", "crear_recordatorio")]

        def bien(comprobar):
            try:
                return bool(comprobar())
            except (ErrorMotor, ValueError, KeyError, TypeError):
                return False

        def usa_herramientas():
            return bien(lambda: all([(x.nombre, normal(str(x.argumentos[dato]))) for x in pedir(dicho, herramientas=ofrecidas).llamadas] == [(cual, valor)] for dicho, cual, dato, valor in (
                ("Pon el volumen al 40%.", "poner_volumen", "porcentaje", "40"), ("Abre Spotify.", "abrir_programa", "nombre", "spotify"))))
        usa, a_mano = usa_herramientas() or usa_herramientas(), False  # una vez puede fallar por azar
        if not usa and "tools" in sabe:  # dice que sabe, pero así no le sale: se le explican por escrito, como a los que no saben
            llamacpp.anotar_prueba(nombre, {"estado": "anda", "piensa": piensa, "a_mano": True})
            self._local.olvidar()
            usa = a_mano = usa_herramientas() or usa_herramientas()
        return {"estado": "anda", "motivo": "", "velocidad": ritmo, "carga": t.uso.get("carga") or 0, "ocupa": ocupa.get("size", 0), "placa": ocupa.get("size_vram", 0),
                "piensa": piensa, "contexto": self._local.recuerda(nombre),
                "espanol": len(_DE_SIEMPRE.findall(normal(r.texto))) >= 3 and len(set(normal(r.texto).split())) >= 9,  # los muy chicos repiten lo mismo sin parar
                "herramientas": usa, "a_mano": a_mano,
                "json": bien(lambda: "par" in normal(json.loads(pedir("¿Cuál es la capital de Francia?", esquema=_CAPITAL).texto)["capital"])),
                "ve": "vision" in sabe and bien(lambda: re.search(r"\b(?:roj|red\b)", normal(pedir("¿De qué color es el círculo? Contesta con una sola palabra.", [_circulo()]).texto)))}

    def _quedo(self, x, visto):
        """Ya se sabe cómo anda: se usa, se compara, o se borra y se cuenta por qué."""
        nombre, anda = x["nombre"], visto["estado"] == "anda"
        if x["para"] == COMPARAR and anda and nombre != self._local.modelo():
            x["paso"] = COMPARAR
            self._guardar()
            return
        self._sacar(x)
        if visto["estado"] == "no anda" or x["solo"] and not anda:
            self._limpiar(x)
            self._contar(x, estado="error", error=f"no funciona en esta PC: {visto['motivo'][0].lower()}{visto['motivo'][1:]}" + (". Lo borré para que no ocupe lugar" if x["sitio"] != AQUI_MISMO else ""))
            return
        uso = f"Para usarlo, dime «usá el modelo {nombre}» o elígelo en Ajustes, en Modelos de IA."
        if x["para"] in PAPELES and anda:
            if visto["ve" if x["para"] == "vision" else "herramientas"]:
                self.usar(nombre, x["para"])
                uso = f"Desde ahora lo uso {PAPELES[x['para']]}."
            else:
                uso = f"No lo puse a trabajar {PAPELES[x['para']]}, porque no le sale. " + ("" if x["para"] == "vision" else uso)
        como = contar(visto)
        self._contar(x, estado="listo")
        self._aviso(f"Instalé {nombre}", f"{como[0].upper()}{como[1:]}. {uso if anda else ''}".strip())

    # ---------- Compararlo con el de ahora ----------

    def _comparar(self, x):
        """Las mismas pruebas para los dos, en el laboratorio. Se queda el que ande mejor de verdad, no el que diga su página."""
        if not x.get("evaluacion"):
            if not self._evaluaciones.en_marcha():
                try:
                    x["evaluacion"] = self._evaluaciones.empezar("rapida", cambios={"modelos.principal": x["nombre"]}, automatica=x["solo"])
                    self._guardar()
                except ValueError as e:
                    self._sacar(x)
                    self._contar(x, estado="error", error=f"quedó instalado, pero no lo pude comparar: {e}")
            return
        marcha = self._evaluaciones.en_marcha()
        estado, contra = self._evaluaciones.como_va(x["evaluacion"])
        if estado in ("en curso", "en cola"):
            hechos, total = (marcha["hechos"], marcha["total"]) if marcha else (0, 1)
            quien = x["nombre"] if marcha and marcha["id"] == x["evaluacion"] else "el de ahora"
            self._contar(x, paso=f"Comparando: le toca a {quien}", detalle=f"{hechos} de {total} pruebas", total=hechos / total)
            return
        self._sacar(x)
        nombre = x["nombre"]
        if estado != "lista" or not contra:
            if x["solo"]:
                self._limpiar(x)
            self._contar(x, estado="error", error="no pude terminar de compararlo con el de ahora. " + ("Quedó instalado" if not x["solo"] else "Lo borré"))
            return
        c = self._evaluaciones.comparar(contra, x["evaluacion"])
        tiempo = c["tiempo"] if c["tiempo"] and c["tiempo"]["clara"] else None
        cuenta = f"De {c['pares']} pruebas acertó {c['bien_despues']}, y el que tenía {c['bien_antes']}" + (
            f"; tardó {abs(tiempo['cambio'])} % {'menos' if tiempo['cambio'] < 0 else 'más'}" if tiempo else "")
        # Sin una diferencia clara en los aciertos, solo vale la pena cambiar por uno bastante más rápido.
        mejor = c["veredicto"] == "mejor" or c["veredicto"] in ("igual", "sin diferencia clara") and len(c["mejoraron"]) >= len(c["empeoraron"]) and tiempo and tiempo["cambio"] <= -15
        self._contar(x, estado="listo")
        if mejor:
            antes = self._local.modelo()
            self.usar(nombre)
            self._aviso("Encontré un modelo mejor", f"Ahora pienso con {nombre}. {cuenta}. {antes} sigue instalado, por si quieres volver.")
        elif x["solo"]:
            self._limpiar(x)
            self._aviso("Probé un modelo nuevo", f"{nombre} no me hizo contestar mejor. {cuenta}. Me quedo con el que tenía, y al nuevo lo borré.")
        else:
            self._aviso("Terminé de comparar", f"{nombre} no anduvo mejor. {cuenta}. Sigo con el de antes; el nuevo queda instalado por si lo quieres usar.")

    # ---------- Buscar uno mejor por su cuenta ----------

    def _toca_buscar(self):
        if self._ajustes["modelos_solo"] == "no" or self._gaming.activo or self._parada.activa or self._trabajos.ocupado or entrada.segundos_sin_usar() < _QUIETA:
            return False
        ultima = self._memoria.meta("modelos_busque") or ""
        return ultima < (datetime.now() - timedelta(days=_CADA)).isoformat() and energia.enchufada() and not self._evaluaciones.en_marcha()

    def _buscar_mejor(self, cancelado):
        """El que más se está usando de los que salieron después del de ahora, si entra cómodo en la placa y todavía no lo probó."""
        try:
            m = self.candidato()
        except (OSError, ValueError, KeyError) as e:
            logging.info("Buscando modelos: %s", e)
            self._memoria.meta("modelos_busque", (datetime.now() - timedelta(days=_CADA - 1)).isoformat())  # mañana prueba de nuevo
            return
        if not m or cancelado.is_set():
            return
        self._memoria.meta("modelos_vistos", [*(self._memoria.meta("modelos_vistos") or []), m.nombre][-200:])
        if self._ajustes["modelos_solo"] == "sola":
            if shutil.disk_usage(llamacpp.de_ollama().anchor).free - m.bytes > _LIBRES:
                self.instalar(m, COMPARAR, solo=True)
            return
        self._memoria.meta("modelos_propuesto", {"nombre": m.nombre, "bytes": m.bytes, "url": m.url, "detalle": m.detalle})
        self._aviso("Hay un modelo nuevo para probar", f"{m.nombre} pesa {pesa(m.bytes)} y entra en tu placa. Si quieres, lo bajo, lo comparo con el de ahora y me quedo con el que ande mejor.")

    def candidato(self):
        ficha, vistos = equipo.ficha(), {*(self._memoria.meta("modelos_vistos") or []), *self._local.instalados()}
        hay = catalogos.destacados()
        actual = next((m for m in hay if m.nombre == self._local.modelo().partition(":")[0]), None)
        desde = actual.fecha if actual else (date.today() - timedelta(days=270)).isoformat()
        nuevos = [m for m in hay if m.fecha >= desde and m is not actual]
        for m in sorted(nuevos, key=uso_por_dia, reverse=True)[:12]:
            justo = catalogos.con_su_medida(m, ficha)
            if justo and justo.nombre not in vistos and 0.25 <= justo.bytes / max(1, ficha["vram"] * 2**30) <= catalogos.COMODO:
                return justo
        return None


def uso_por_dia(m):
    """Cuánto se está bajando: el total solo premia a los más viejos."""
    dias = (date.today() - date.fromisoformat(m.fecha)).days if m.fecha else 3650
    return m.descargas / max(14, dias)


def _titulo(x):
    return f"Instalar {x['nombre']}"


def _carpeta(x):
    return Path(x.get("lugar") or llamacpp.LUGAR) / re.sub(r"[^\w.-]+", "-", x["nombre"])


def _insistir(hacer, veces=20):
    """Un archivo recién soltado por otro programa puede tardar un momento en dejarse borrar."""
    for _ in range(veces):
        try:
            return hacer()
        except OSError:
            time.sleep(0.25)
    return None


def _sacar_carpeta(carpeta):
    if carpeta.exists():
        _insistir(lambda: shutil.rmtree(carpeta))
