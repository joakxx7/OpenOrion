"""El panel de archivos del chat: abrir uno para verlo, guardarlo con lo que escribió el usuario, y mandar a la ventana imágenes, audio y video por partes.

Solo se llega a lo que ORION ya puede tocar: las carpetas autorizadas, los proyectos y lo que el usuario le pasó a la charla. Acá nada se guarda solo:
cada cambio sale de un clic suyo, deja una copia de cómo estaba y se deshace desde Registro.
"""

import base64
import codecs
import hashlib
import logging
import os
import re
import secrets
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

from ajustes import AQUI, CARPETA
from cambios import CODIGO
from herramientas import archivos
from seguridad.permisos import Bloqueo
from windows import abrir, carpetas, documentos

EDITABLE = 1_000_000     # hasta acá se edita
_MIRABLE = 40_000_000    # hasta acá se muestra el comienzo
_COMIENZO = 300_000      # y cuánto
_IMAGEN = 30_000_000
_FICHAS = 300            # los últimos archivos que la ventana puede pedir
_TROZO = 256 * 1024

_MEDIOS = {
    "imagen": {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp", ".svg": "image/svg+xml",
               ".ico": "image/x-icon", ".avif": "image/avif"},
    "video": {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".mkv": "video/x-matroska", ".ogv": "video/ogg"},
    "audio": {".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".aac": "audio/aac", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac"}}
_DE_MEDIO = {e: (que, mime) for que, cuales in _MEDIOS.items() for e, mime in cuales.items()}
_ESCRITOS = CODIGO | set(".txt .md .markdown .csv .tsv .log .srt .vtt .rst .tex .properties .gradle .graphql .proto .gitignore .editorconfig".split())
# Programas, instaladores y lo que Windows abre como si fuera uno: ni se muestran por dentro ni se guardan.
_PROGRAMAS = set(".exe .dll .com .scr .msi .msix .appx .msp .cpl .sys .drv .ocx .pif .lnk .url .scf .reg .hta .jar .vbe .jse .wsf .wsh .msc .gadget .application "
                 ".appref-ms .library-ms .searchconnector-ms .settingcontent-ms .inf .iso .img .vhd .vhdx .apk".split())
# Donde suele haber contraseñas: aunque estén en una carpeta permitida, no pasan por la ventana.
_CLAVES = re.compile(r"(?i)^(?:claves\.env|\.env(?:\..*)?|.*\.(?:env|pem|key|pfx|p12|kdbx|ovpn|ppk|jks|keystore)|id_(?:rsa|dsa|ecdsa|ed25519).*|\.netrc|\.npmrc|\.pypirc|\.git-credentials)$")
_NO_VALE = re.compile(r"(?i)^(?:con|prn|aux|nul|com\d|lpt\d)(?:\.|$)")
_FIRMAS = ((b"\x89PNG\r\n\x1a\n", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"GIF87a", ".gif"), (b"GIF89a", ".gif"), (b"BM", ".bmp"))
_CON_MARCA = ((codecs.BOM_UTF8, "utf-8"), (codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be"))
_NOMBRES = {"utf-8": "UTF-8", "utf-16-le": "UTF-16", "utf-16-be": "UTF-16", "cp1252": "Windows"}
_CORTES = {"\r\n": "Windows", "\n": "Unix", "\r": "Mac antiguo"}


def huella(crudo):
    return hashlib.sha256(crudo).hexdigest()


def _leer(crudo):
    """(texto, codificación, marca del principio). ValueError si no es texto."""
    for marca, codigo in _CON_MARCA:
        if crudo.startswith(marca):
            break
    else:
        marca, codigo = b"", "utf-8"
        if b"\0" in crudo[:8192]:
            raise ValueError("ese archivo no es de texto")
    for c in (codigo,) if marca else (codigo, "cp1252"):
        try:
            return crudo[len(marca):].decode(c), c, marca
        except UnicodeDecodeError:
            continue
    raise ValueError("ese archivo tiene letras que no sé leer")


def _renglones(texto):
    """[(renglón, con qué termina)]. El último no termina con nada."""
    partes = re.split(r"(\r\n|\n|\r)", texto)
    return list(zip(partes[::2], [*partes[1::2], ""]))


def _corte(texto):
    """El fin de línea que más se repite."""
    cuantos = {"\r\n": texto.count("\r\n")}
    cuantos["\n"], cuantos["\r"] = texto.count("\n") - cuantos["\r\n"], texto.count("\r") - cuantos["\r\n"]
    mejor = max(cuantos, key=cuantos.get)
    return mejor if cuantos[mejor] else "\n"


def _con_sus_cortes(antes, nuevo):
    """El texto nuevo, que viene con «\\n», con los fines de línea que tenía el archivo. Los renglones que no cambiaron quedan byte por byte como estaban."""
    viejos, nuevos, fin = _renglones(antes), nuevo.replace("\r\n", "\n").replace("\r", "\n").split("\n"), _corte(antes)
    if len({c for _, c in viejos} - {""}) < 2:
        return fin.join(nuevos)
    desde = 0
    while desde < min(len(viejos), len(nuevos)) and viejos[desde][0] == nuevos[desde]:
        desde += 1
    hasta = 0
    while hasta < min(len(viejos), len(nuevos)) - desde and viejos[-1 - hasta][0] == nuevos[-1 - hasta]:
        hasta += 1
    cortes = [viejos[n][1] for n in range(desde)] + [fin] * (len(nuevos) - desde - hasta) + [viejos[len(viejos) - hasta + n][1] for n in range(hasta)]
    return "".join(r + (c or fin) for r, c in zip(nuevos[:-1], cortes)) + nuevos[-1]


class Visor:
    def __init__(self, orion):
        self.j = orion
        self._fichas, self._candado, self._guardando = {}, threading.Lock(), threading.Lock()

    # ---------- Hasta dónde se llega ----------

    def _permitidas(self):
        return {**self.j.adjuntos.carpetas(), **carpetas.autorizadas(self.j.ajustes["carpetas"]), **self.j.proyectos.carpetas()}

    def ubicar(self, ruta):
        """La ruta verdadera, con los enlaces ya resueltos, si se puede mirar. Si no, explica por qué."""
        dicha = str(ruta).strip().strip('"')
        if not dicha or len(dicha) > 1000 or "\0" in dicha or re.search(r":.*:", dicha):  # «nota.txt:oculto» es otra cosa pegada al archivo
            raise ValueError("esa ruta no sirve")
        try:
            suyo = self.j.adjuntos.archivo(dicha)
            p = suyo.resolve() if suyo else carpetas.ubicar(dicha, self._permitidas())
            if suyo and p != suyo:  # se lo pasó, y después alguien lo cambió por un enlace a otro lado
                p = carpetas.ubicar(str(p), self._permitidas())
        except FileNotFoundError:
            raise ValueError(f"{Path(dicha).name} ya no está ahí: lo movieron, lo borraron o cambió de nombre") from None
        except ValueError as e:
            raise ValueError(f"{Path(dicha).name} está fuera de las carpetas que me autorizaste. Pásamelo con el clip y lo abro" if "autorizadas" in str(e) else str(e)) from None
        return self._cuidar(p)

    @staticmethod
    def _cuidar(p):
        suyas = [x.resolve() for x in carpetas.personales().values()]
        programa = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else AQUI.resolve()
        for lugar, que in ((AQUI.resolve(), "es parte de ORION"), (programa, "es parte de ORION"), (Path(CARPETA).resolve(), "guarda los datos de ORION")):
            if (p == lugar or lugar in p.parents) and not any(lugar in s.parents and s in p.parents for s in suyas):
                raise ValueError(f"{p.name} {que}, y desde acá no se toca")
        if carpetas.reservada(p) or _CLAVES.match(p.name):
            raise ValueError(f"{p.name} puede tener claves: ábrelo tú, que no pasan por la charla")
        return p

    def _archivo(self, ruta):
        p = self.ubicar(ruta)
        if not p.is_file():
            raise ValueError(f"{p.name} es una carpeta")
        return p

    def _protegido(self, p):
        """Por qué ese archivo no se cambia, o «»."""
        try:
            self.j.proyectos.cuidar(p)
        except Bloqueo as e:
            return str(e)
        return "" if os.access(p, os.W_OK) or not p.exists() else "está marcado como solo lectura en Windows"

    # ---------- Abrir ----------

    def abrir(self, ruta, como_texto=False):
        """Lo que la ventana necesita para mostrarlo. como_texto: el código de un dibujo .svg, en vez del dibujo."""
        p = self._archivo(ruta)
        extension, como = p.suffix.lower(), p.stat()
        datos = {"ruta": str(p), "nombre": p.name, "donde": str(p.parent), "tamano": como.st_size, "se_abre": extension in archivos._ABRIBLES}
        if extension in _DE_MEDIO and not (como_texto and extension == ".svg"):
            que, _ = _DE_MEDIO[extension]
            return {**datos, "tipo": que, "url": self.ficha(p), "tiene_texto": extension == ".svg"}
        if extension in _PROGRAMAS:
            return {**datos, "tipo": "otro", "nota": "Es un programa o algo que Windows abre como si fuera uno. Desde acá no lo toco."}
        if extension in documentos.OFICINA | {".pdf", ".rtf"}:
            try:
                texto = documentos.leer(p)
            except ValueError as e:
                return {**datos, "tipo": "otro", "nota": f"{str(e)[:1].upper()}{str(e)[1:]}."}
            return {**datos, "tipo": "documento", "texto": texto[:_COMIENZO], "nota": "Es solo el texto, sin el diseño. Para verlo como es, ábrelo con su programa." +
                    (" Es largo: acá va el comienzo." if len(texto) > _COMIENZO else "")}
        if como.st_size > _MIRABLE:
            return {**datos, "tipo": "otro", "nota": "Es demasiado grande para mostrarlo acá."}
        entero = como.st_size <= EDITABLE
        with open(p, "rb") as f:
            crudo = f.read() if entero else f.read(_COMIENZO)
        try:
            texto, codigo, marca = _leer(crudo) if entero else (*self._comienzo(crudo), b"")
        except ValueError:
            return {**datos, "tipo": "otro", "nota": "No es un archivo de texto, así que no lo puedo mostrar acá."}
        por_que = "Es largo: acá va el comienzo, y no se puede editar." if not entero else self._protegido(p)
        return {**datos, "tipo": "texto", "texto": texto.replace("\r\n", "\n").replace("\r", "\n"), "huella": huella(crudo) if entero else "", "editable": not por_que,
                "nota": por_que and f"{por_que[:1].upper()}{por_que[1:].rstrip('.')}.", "codificacion": _NOMBRES[codigo], "fin": _CORTES[_corte(texto)]}

    @staticmethod
    def _comienzo(crudo):
        """Un pedazo puede quedar cortado en el medio de una letra."""
        if b"\0" in crudo[:8192] and not crudo.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
            raise ValueError("ese archivo no es de texto")
        codigo = "utf-16-le" if crudo.startswith(codecs.BOM_UTF16_LE) else "utf-16-be" if crudo.startswith(codecs.BOM_UTF16_BE) else "utf-8"
        return crudo.decode(codigo, "replace").lstrip("\ufeff").rstrip("\ufffd"), codigo

    # ---------- Guardar: siempre porque el usuario apretó el botón ----------

    def guardar(self, ruta, texto, huella_vista, pisar=False):
        """Guarda lo que escribió, con la codificación y los fines de línea que tenía. Si el archivo cambió desde que lo abrió no lo pisa: lo avisa.

        pisar: ya lo sabe, y quiere quedarse con lo suyo.
        """
        if not isinstance(texto, str) or len(texto) > EDITABLE * 2:
            raise ValueError("es demasiado largo para guardarlo desde acá")
        with self._guardando:
            p = self._archivo(ruta)
            if p.suffix.lower() in _PROGRAMAS or p.stat().st_size > EDITABLE:
                raise ValueError(f"{p.name} no se edita desde acá")
            if por_que := self._protegido(p):
                raise ValueError(f"no lo guardé: {por_que}")
            crudo = p.read_bytes()
            if huella(crudo) != huella_vista and not pisar:
                return {"cambio": True}
            antes, codigo, marca = _leer(crudo)
            nuevo, nota = _con_sus_cortes(antes, texto), ""
            try:
                final = marca + nuevo.encode(codigo)
            except UnicodeEncodeError:  # escribió una letra que la codificación de antes no tiene
                final, nota = nuevo.encode("utf-8"), "Tenía letras que el formato de antes no admite: quedó en UTF-8."
            if final == crudo:
                return {"huella": huella(crudo), "igual": True}
            id = self._anotar(f"Guardaste {p.name} desde el chat", p, lambda: {"con": "contenido", "ruta": str(p), "respaldo": archivos._respaldar(p)}, lambda: self._escribir(p, final))
            return {"huella": huella(final), "deshacer": id, "tamano": len(final), "nota": nota}

    @staticmethod
    def _escribir(p, crudo):
        """Entero o nada: si se corta a la mitad, queda el de antes."""
        temporal = p.with_name(f"{p.name}.{secrets.token_hex(4)}.orion-tmp")
        try:
            with open(temporal, "xb") as f:
                f.write(crudo)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporal, p)
        except OSError as e:
            raise ValueError(f"Windows no me dejó guardar {p.name}: {'lo está usando otro programa, o no hay permiso' if isinstance(e, PermissionError) else e.strerror or e}") from None
        finally:
            try:
                temporal.unlink(missing_ok=True)
            except OSError:
                logging.exception("Quedó un temporal: %s", temporal)

    def _anotar(self, detalle, p, como_deshacer, hacer):
        """Queda en Registro, con su «Deshacer». Lo hizo el usuario: no es de ningún trabajo."""
        r = self.j.registro
        quien = SimpleNamespace(id=None, reservado=not self.j.memoria.guarda())
        id = r.empezar(quien, "guardar_desde_el_chat", detalle, {"ruta": str(p)}, "lo hizo el usuario")
        try:
            deshacer = como_deshacer()
            hacer()
        except BaseException as e:
            r.terminar(id, "falló", str(e) or type(e).__name__)
            raise
        r.terminar(id, "hecho", str(p), True, deshacer)
        return id

    def nuevo(self, nombre, texto):
        """Un bloque de código del chat, como archivo. Va a Documentos, en la carpeta ORION. Nunca pisa otro."""
        if not isinstance(texto, str) or len(texto) > EDITABLE * 2:
            raise ValueError("es demasiado largo para guardarlo desde acá")
        limpio = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", re.split(r"[\\/]", str(nombre))[-1])
        limpio = " ".join(limpio.split())[-100:].strip().rstrip(" .")
        if not limpio or _NO_VALE.match(limpio):
            raise ValueError("ese nombre no sirve para un archivo")
        if _CLAVES.match(limpio):
            raise ValueError("un archivo con ese nombre es de claves: créalo tú")
        extension = limpio.lower() if limpio.startswith(".") and limpio.count(".") == 1 else Path(limpio).suffix.lower()  # «.gitignore» es todo extensión
        if not extension:
            limpio, extension = f"{limpio}.txt", ".txt"
        if extension not in _ESCRITOS:
            raise ValueError(f"desde acá no guardo archivos {extension}. Ponle el de su lenguaje, o .txt")
        crudo = texto.replace("\r\n", "\n").replace("\r", "\n")
        crudo = crudo if crudo.endswith("\n") or not crudo else crudo + "\n"
        if extension in (".bat", ".txt", ".csv", ".ps1"):
            crudo = crudo.replace("\n", "\r\n")
        # Excel y PowerShell necesitan esa marca al principio para leer bien las tildes.
        return self._crear(self._lugar("Documentos"), limpio, crudo.encode("utf-8-sig" if extension in (".csv", ".ps1") else "utf-8"))

    def imagen(self, titulo, datos):
        """Una imagen que está en la charla y no en la PC: queda una copia en Imágenes, en la carpeta ORION."""
        m = re.fullmatch(r"data:image/[\w.+-]+;base64,([A-Za-z0-9+/=\s]+)", datos) if isinstance(datos, str) and len(datos) < _IMAGEN * 1.4 else None
        try:
            crudo = base64.b64decode(m[1], validate=False) if m else b""
        except ValueError:
            crudo = b""
        extension = next((e for firma, e in _FIRMAS if crudo.startswith(firma)), ".webp" if crudo[:4] == b"RIFF" and crudo[8:12] == b"WEBP" else "")
        if not extension or len(crudo) > _IMAGEN:
            raise ValueError("esa imagen no la puedo guardar")
        nombre = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(titulo)).split())[:80].strip(" .") or "Imagen"
        return self._crear(self._lugar("Imágenes"), (f"{nombre} -" if _NO_VALE.match(nombre) else nombre) + extension, crudo)

    @staticmethod
    def _lugar(cual):
        suyas = carpetas.personales()
        return (suyas.get(cual) or suyas.get("Documentos") or Path.home()) / "ORION"

    def _crear(self, carpeta, nombre, crudo):
        with self._guardando:
            try:
                carpeta.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise ValueError(f"no pude crear la carpeta {carpeta}: {e.strerror or e}") from None
            p = archivos._libre(self._cuidar((carpeta / nombre).resolve()))
            if carpetas.personales() and not any(b.resolve() in p.parents for b in carpetas.personales().values()):
                raise ValueError("esa carpeta lleva a otro lado, y ahí no guardo")
            if por_que := self._protegido(p):
                raise ValueError(f"no lo guardé: {por_que}")
            id = self._anotar(f"Guardaste {p.name} desde el chat", p, lambda: {"con": "a_papelera", "rutas": [str(p)]}, lambda: self._escribir(p, crudo))
        return {"ruta": str(p), "nombre": p.name, "donde": str(p.parent), "tamano": len(crudo), "deshacer": id}

    # ---------- Lo demás de los botones ----------

    def adjuntar(self, ruta):
        """«Pedirle un cambio a ORION»: es como volver a pasárselo con el clip."""
        return {"adjunto": self.j.adjuntos.sumar(self.ubicar(ruta))}

    def con_su_programa(self, ruta):
        """Solo documentos, imágenes, audio y video: nada que ejecute código."""
        p = self._archivo(ruta)
        if p.suffix.lower() not in archivos._ABRIBLES:
            raise ValueError(f"los archivos {p.suffix or 'sin extensión'} ábrelos tú, desde su carpeta")
        abrir.archivo(str(p))

    # ---------- Los bytes, para la ventana ----------

    def ficha(self, p):
        """Una dirección que solo conoce esta ventana y lleva a ese archivo, y a ninguno más."""
        with self._candado:
            clave = next((c for c, x in self._fichas.items() if x == p), None) or secrets.token_urlsafe(24)
            self._fichas.pop(clave, None)
            self._fichas[clave] = p  # la más nueva, al final
            while len(self._fichas) > _FICHAS:
                del self._fichas[next(iter(self._fichas))]
        return f"/ver/{clave}"

    def mandar(self, m, clave):
        """Contesta un GET a /ver/<clave>. m: el manejador del servidor. Un video se pide por partes, y así se puede adelantar."""
        with self._candado:
            p = self._fichas.get(clave)
        try:
            p = p and self._archivo(str(p))  # si le sacó el permiso a esa carpeta, deja de verse
            f = open(p, "rb") if p else None
        except (OSError, ValueError):
            f = None
        if not f:
            return self._cabeza(m, 404, {"Content-Length": "0"})
        with f:
            total = os.fstat(f.fileno()).st_size
            desde, hasta, parte = 0, total - 1, m.headers.get("Range")
            if parte:
                pedido = re.fullmatch(r"\s*bytes=(\d*)-(\d*)\s*", parte)
                if pedido and (pedido[1] or pedido[2]):  # varios pedazos juntos, o algo raro: se manda entero
                    if pedido[1]:
                        desde, hasta = int(pedido[1]), min(int(pedido[2] or total - 1), total - 1)
                    else:
                        desde = max(0, total - int(pedido[2]))
                    if desde > hasta:
                        return self._cabeza(m, 416, {"Content-Range": f"bytes */{total}", "Content-Length": "0"})
                else:
                    parte = None
            self._cabeza(m, 206 if parte else 200, {"Content-Type": _DE_MEDIO[p.suffix.lower()][1], "Accept-Ranges": "bytes", "Content-Length": str(hasta - desde + 1),
                                                    **({"Content-Range": f"bytes {desde}-{hasta}/{total}"} if parte else {})})
            f.seek(desde)
            falta = hasta - desde + 1
            try:
                while falta > 0 and (pedazo := f.read(min(_TROZO, falta))):
                    m.wfile.write(pedazo)
                    falta -= len(pedazo)
            except OSError:
                pass  # adelantó el video o cerró el panel: pide otro pedazo si lo necesita
            if falta:
                m.close_connection = True

    @staticmethod
    def _cabeza(m, codigo, cabeceras):
        m.send_response(codigo)
        # «sandbox»: un .svg puede traer código. Dentro de una imagen no corre, y así tampoco si alguien abre su dirección suelta.
        for nombre, valor in {**cabeceras, "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:; sandbox",
                              "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin"}.items():
            m.send_header(nombre, valor)
        m.end_headers()
