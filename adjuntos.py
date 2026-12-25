"""Lo que el usuario le pasa a la charla: archivos y carpetas, con el botón, arrastrándolos o pegándolos.

Con elegirlo queda autorizado: ORION puede leerlo y cambiarlo mientras dure la charla, aunque esté fuera de sus carpetas. Eso y nada más.
"""

import re
import threading
import time
from pathlib import Path

from cambios import CODIGO
from cerebro import proyectos
from memoria import normal
from windows import carpetas

RECIBIDOS = "Recibidos por ORION"
_TANTOS = 20           # de una vez
_RECUERDA = 40         # los últimos que se pasaron en la charla
_DE_ENTRADA, _LETRAS = 6, 9000  # hasta tantos archivos, y de tanto en total, se leen sin esperar a que el modelo lo pida
_SOLO_LO_MUEVE = re.compile(r"\b(?:move|mueve|copia|manda|envia|subi|sube|comprimi|comprime|converti|convierte|renombra|borra|elimina|abri|abre|guarda|organiza|ordena|imprimi|imprime|pone|pon)(?:me|le|se)?(?:lo|la|los|las)?\b")
_BUSCANDO = 3          # segundos buscando de dónde salió lo que se arrastró
_CLASES = [
    ("imagen", ".png .jpg .jpeg .webp .gif .bmp", "míralo con mirar_imagen", ("imagenes",)),
    ("sonido o video", ".mp3 .wav .m4a .ogg .flac .mp4 .mkv .webm .avi .mov", "usa procesar_documento para lo que se dice, o convertir_archivos", ("documentos",)),
    ("comprimido", ".zip .tar .gz .tgz .7z .rar", "ábrelo con descomprimir_archivo", ("archivos", "crear")),
    ("texto", ".txt .md .csv .log", "léelo con leer_archivo; para cambiar una parte, usa editar_codigo", ("archivos", "documentos", "programacion")),
    ("documento", ".docx .doc .xlsx .xls .pptx .ppt .pdf .odt .ods .rtf .epub", "léelo con leer_archivo; para cambiarlo, usa correr_programa y pásaselo en «archivos»",
     ("archivos", "documentos", "crear"))]


def _clase(p):
    if p.suffix.lower() in CODIGO:
        return "código", "léelo con leer_codigo y cámbialo con editar_codigo", ("programacion",)
    for que, cuales, como, grupos in _CLASES:
        if p.suffix.lower() in cuales.split():
            return que, como, grupos
    return "archivo", "léelo con leer_archivo", ("archivos", "documentos", "programacion")


class Adjuntos:
    def __init__(self, suyos, permitidas):
        """suyos: los proyectos del usuario. permitidas: las carpetas donde ya se puede buscar."""
        self._proyectos, self._permitidas = suyos, permitidas
        self._mesa, self._dados, self._ultimo = {}, [], 0
        self._candado = threading.Lock()

    # ---------- Sobre la mesa: elegido, y todavía sin mandar ----------

    def sumar(self, ruta):
        """ruta: algo que el usuario acaba de elegir. Devuelve cómo mostrarlo."""
        p = carpetas.elegida(str(ruta))
        with self._candado:
            if len(self._mesa) >= _TANTOS:
                raise ValueError(f"son demasiados juntos: pásame hasta {_TANTOS}, o la carpeta entera")
            ya = next((id for id, x in self._mesa.items() if x == p), None)
            if ya is None:
                self._ultimo += 1
                ya = self._ultimo
                self._mesa[ya] = p
        return {"id": ya, "nombre": p.name, "carpeta": p.is_dir(), "donde": str(p.parent), "tamano": 0 if p.is_dir() else p.stat().st_size}

    def quitar(self, id):
        with self._candado:
            self._mesa.pop(id, None)

    def ubicar(self, nombre, tamano=0, fecha=0, adentro=None):
        """Lo que se arrastra llega sin decir de dónde salió. Si se encuentra el original se trabaja sobre ese, y no sobre una copia.

        adentro: si es una carpeta, los nombres de lo primero que tiene.
        """
        hallados, limite = {}, time.monotonic() + _BUSCANDO
        for base in self._permitidas().values():
            for p in _recorrer(base, limite):
                if p.name == nombre and self._es_ese(p, tamano, fecha, adentro):
                    hallados[p.resolve()] = True
        return self.sumar(next(iter(hallados))) if len(hallados) == 1 else None

    @staticmethod
    def _es_ese(p, tamano, fecha, adentro):
        try:
            if adentro is not None:
                return p.is_dir() and set(adentro) <= {x.name for x in p.iterdir()}
            como = p.stat()
            return p.is_file() and como.st_size == tamano and abs(como.st_mtime * 1000 - fecha) < 1000
        except OSError:
            return False

    def recibir(self, nombre, contenido):
        """No se encontró el original, o se pegó: queda una copia en Documentos, a la vista."""
        limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(nombre)).strip(" .")[-120:]
        if not limpio or re.match(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)", limpio):
            raise ValueError("ese archivo no tiene un nombre que sirva")
        lugar = carpetas.personales().get("Documentos", Path.home()) / RECIBIDOS
        lugar.mkdir(parents=True, exist_ok=True)
        p, n = lugar / limpio, 2
        while p.exists():
            p, n = lugar / f"{Path(limpio).stem} ({n}){Path(limpio).suffix}", n + 1
        p.write_bytes(contenido)
        return {**self.sumar(p), "copia": True}

    # ---------- Ya con un pedido ----------

    def dar(self, ids):
        """Los manda con un pedido. Devuelve lo que ese trabajo tiene que saber."""
        with self._candado:
            suyos = [self._mesa.pop(id) for id in dict.fromkeys(ids) if id in self._mesa]
            self._dados = [*(p for p in self._dados if p not in suyos), *suyos][-_RECUERDA:]
        if not suyos:
            return {}
        proyecto = next(filter(None, (self._como_proyecto(p) for p in suyos if p.is_dir())), None)
        return {"adjuntos": [str(p) for p in suyos], **({"proyecto": proyecto} if proyecto else {})}

    def _como_proyecto(self, p):
        """Una carpeta con código queda como proyecto: así recuerda qué es y qué le fue haciendo."""
        suyo = next((x["id"] for x in self._proyectos.lista() if Path(x["carpeta"]) == p), None)
        if suyo is None and proyectos.mirar(p)["tecnologias"]:
            for n in range(1, 6):
                try:
                    suyo = self._proyectos.agregar(p.name if n == 1 else f"{p.name} ({n})", p)
                    break
                except ValueError:
                    continue  # ya hay otro con ese nombre
        if suyo:
            self._proyectos.activar(suyo)
        return suyo

    def olvidar(self):
        """Empieza otra charla."""
        with self._candado:
            self._dados = []

    def carpetas(self):
        with self._candado:
            return {p.name: p for p in self._dados if p.is_dir()}

    @property
    def archivos(self):
        with self._candado:
            return [p for p in self._dados if p.is_file()]

    def archivo(self, dicha):
        """El que nombró el modelo, si es uno de los que le pasaron. None si no."""
        limpia = dicha.strip().strip('"').replace("/", "\\")
        ruta = Path(limpia)
        if ruta.is_absolute():
            return next((p for p in self.archivos if normal(str(p)) == normal(limpia)), None)
        carpeta, _, nombre = limpia.rpartition("\\")
        suyos = [p for p in reversed(self.archivos) if not carpeta or normal(p.parent.name) == normal(carpeta.rpartition("\\")[2])]
        return next((p for como in (lambda p: p.name, lambda p: p.stem) for p in suyos if normal(como(p)) == normal(nombre)), None)

    def grupos(self, t):
        """Qué herramientas hacen falta para lo que le pasaron con ese pedido."""
        return list(dict.fromkeys(g for x in t.datos.get("adjuntos", ()) for g in (("programacion", "archivos") if Path(x).is_dir() else _clase(Path(x))[2])))

    @staticmethod
    def para_leer(t):
        """Lo que conviene leer antes de pensar, si es poco: [(herramienta, argumentos)]. Sin haberlo leído todo, contesta o corrige a medias."""
        if _SOLO_LO_MUEVE.search(normal(t.pedido)):
            return []
        leer, pesa = [], 0
        for x in map(Path, t.datos.get("adjuntos", ())):
            de_codigo = x.is_dir() and proyectos.mirar(x)["tecnologias"]
            for p in ([p for p in _recorrer(x, time.monotonic() + 1) if p.is_file()] if de_codigo else [x] if x.is_file() else ()):
                clase = _clase(p)[0]
                if p.name.startswith(".") or clase not in ("código", "texto"):
                    continue
                pesa += p.stat().st_size
                leer.append(("leer_codigo" if de_codigo or clase == "código" else "leer_archivo", {"ruta": str(p.relative_to(x)) if de_codigo else p.name}))
                if len(leer) > _DE_ENTRADA or pesa > _LETRAS:
                    return []
        return leer

    def en_contexto(self, t):
        """Lo que el modelo tiene que saber de lo que le pasaron."""
        suyos = [Path(x) for x in t.datos.get("adjuntos", ())]
        filas = [f"- {self._en_palabras(p)}" for p in suyos]
        antes = [p.name for p in [*self.archivos, *self.carpetas().values()] if p not in suyos][-6:]
        return ([f"Con este pedido el usuario te pasó {'esto' if len(suyos) == 1 else 'estas cosas'}. Si dice «esto», «el archivo» o «el proyecto», es de lo que habla:", *filas] if filas else []) + (
            [f"Antes, en esta charla, te pasó: {', '.join(antes)}"] if antes else [])

    @staticmethod
    def _en_palabras(p):
        if p.is_dir():
            de_codigo = proyectos.mirar(p)["tecnologias"]
            return f"«{p.name}», {'un proyecto: míralo con ver_proyecto, léelo con leer_codigo y cámbialo con editar_codigo' if de_codigo else 'una carpeta: mírala con ver_carpeta'}"
        que, como, _ = _clase(p)
        return f"«{p.name}», {que}: {como}"


def _recorrer(base, limite):
    pendientes = [base]
    while pendientes and time.monotonic() < limite:
        actual = pendientes.pop(0)
        try:
            hijos = list(actual.iterdir())
        except OSError:
            continue
        for p in hijos:
            yield p
            if not p.name.startswith((".", "$")) and p.name.lower() != "node_modules" and not carpetas.reservada(Path(p.name)) and p.is_dir() and not p.is_junction():
                pendientes.append(p)
