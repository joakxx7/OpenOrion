"""Sacar el texto de documentos y crear documentos simples, sin Office ni programas extra."""

import re
import sys
import zipfile
from ctypes import (POINTER, Structure, byref, c_ulong, c_void_p, c_wchar_p, create_unicode_buffer, windll,
                    wintypes as w)
from xml.etree import ElementTree
from xml.sax.saxutils import escape

sys.coinit_flags = 0

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown

from windows import oficina
from windows.oficina import etiqueta

TEXTO = set(".txt .md .csv .json .log .ini .srt .xml .yaml .yml .html .htm .py .js .css .bat .ps1".split())
OFICINA = set(".docx .xlsx .pptx .odt .ods .odp".split())
LEGIBLES = TEXTO | OFICINA | {".pdf", ".rtf"}
_TOPE = 60 * 2**20


def leer(ruta):
    extension = ruta.suffix.lower()
    if extension not in LEGIBLES:
        raise ValueError(f"no sé leer archivos {extension or 'sin extensión'}")
    if ruta.stat().st_size > _TOPE:
        raise ValueError("ese archivo es demasiado grande para leerlo")
    if extension in OFICINA:
        return _oficina(ruta)
    if extension in (".pdf", ".rtf"):
        return _con_windows(ruta)
    crudo = ruta.read_bytes()
    if b"\0" in crudo[:1000] and not crudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise ValueError("ese archivo no es de texto")
    for codigo in ("utf-16" if crudo[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
        try:
            return crudo.decode(codigo)
        except UnicodeDecodeError:
            continue
    return crudo.decode("utf-8", "replace")


# ---------- Word, Excel, PowerPoint y OpenDocument ----------

def _parrafos(xml, parrafos, textos):
    salida = []
    for p in ElementTree.fromstring(xml).iter():
        if etiqueta(p) in parrafos:
            salida.append("".join(t.text or "" for t in p.iter() if etiqueta(t) in textos))
    return "\n".join(salida)


def _oficina(ruta):
    try:
        with zipfile.ZipFile(ruta) as z:
            oficina.cuidar(z)
            nombres = z.namelist()
            if "word/document.xml" in nombres:
                return _parrafos(z.read("word/document.xml"), {"p"}, {"t"})
            if "xl/workbook.xml" in nombres:
                return _planilla(z)
            if "content.xml" in nombres:
                raiz = ElementTree.fromstring(z.read("content.xml"))
                return "\n".join("".join(p.itertext()) for p in raiz.iter() if etiqueta(p) in ("p", "h"))
            hojas = sorted((n for n in nombres if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.sub(r"\D", "", n)))
            return "\n\n".join(f"Diapositiva {i}:\n{_parrafos(z.read(n), {'p'}, {'t'})}"
                               for i, n in enumerate(hojas, 1))
    except (zipfile.BadZipFile, ElementTree.ParseError):
        raise ValueError(oficina.DANADO) from None


def _planilla(z):
    """Cada celda con su lugar, para poder hablar de ellas: A1=Enero | B1=1200."""
    salida = []
    for nombre, filas in oficina.libro(z):
        salida.append(f"Hoja «{nombre}»:")
        salida += [" | ".join(f"{lugar}={valor}" for (lugar, _), valor in f.items()) for f in filas if f]
    return "\n".join(salida)


# ---------- PDF y RTF: con los lectores de texto que trae Windows para su buscador ----------

_LECTOR_PDF = GUID("{6C337B26-3E38-4F98-813B-FBA18BAB64F5}")


class _Pedazo(Structure):
    _fields_ = [("id", c_ulong), ("corte", c_ulong), ("marcas", c_ulong), ("idioma", c_ulong),
                ("conjunto", GUID), ("tipo", c_ulong), ("propiedad", c_void_p), ("origen", c_ulong),
                ("inicio", c_ulong), ("largo", c_ulong)]


class _Filtro(IUnknown):
    _iid_ = GUID("{89BCB740-6119-101A-BCB7-00DD010655AF}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Init", (["in"], c_ulong), (["in"], c_ulong), (["in"], c_void_p),
                  (["in"], POINTER(c_ulong))),
        COMMETHOD([], c_ulong, "GetChunk", (["in"], POINTER(_Pedazo))),
        COMMETHOD([], c_ulong, "GetText", (["in"], POINTER(c_ulong)), (["in"], w.LPWSTR)),
    ]


class _DesdeArchivo(IUnknown):
    _iid_ = GUID("{00000109-0000-0000-C000-000000000046}")
    _methods_ = [COMMETHOD([], HRESULT, "GetClassID", (["in"], c_void_p)), COMMETHOD([], HRESULT, "IsDirty"),
                 COMMETHOD([], HRESULT, "Load", (["in"], POINTER(IUnknown)))]


def _abrir_filtro(ruta):
    filtro = POINTER(_Filtro)()
    if ruta.suffix.lower() == ".rtf":
        return None if windll.query.LoadIFilter(str(ruta), None, byref(filtro)) else filtro
    flujo = POINTER(IUnknown)()
    if windll.shlwapi.SHCreateStreamOnFileEx(c_wchar_p(str(ruta)), 0x20, 0x80, 0, None, byref(flujo)):
        return None
    lector = comtypes.CoCreateInstance(_LECTOR_PDF, IUnknown, comtypes.CLSCTX_INPROC_SERVER)
    lector.QueryInterface(_DesdeArchivo).Load(flujo)
    return lector.QueryInterface(_Filtro)


def _con_windows(ruta):
    marcas = c_ulong()
    try:
        filtro = _abrir_filtro(ruta)
        if filtro is None:
            raise ValueError
        filtro.Init(0x3F, 0, None, byref(marcas))  # con todos los saltos de línea y espacios
    except (ValueError, comtypes.COMError):
        raise ValueError("no pude leer ese archivo: puede tener contraseña o estar dañado") from None
    partes, pedazo = [], _Pedazo()
    while True:
        fin = filtro.GetChunk(byref(pedazo))
        if fin == 0x80041700:  # no hay más
            break
        if fin or pedazo.marcas != 1:  # 1: texto; lo demás son propiedades
            if fin not in (0, 0x80041706, 0x80041707):
                break
            continue
        partes.append(" " if pedazo.corte == 1 else "\n")
        while True:
            largo, texto = c_ulong(4096), create_unicode_buffer(4097)
            r = filtro.GetText(byref(largo), texto)
            if r not in (0, 0x41709):
                break
            partes.append(texto[:largo.value])
    texto = "".join(partes).strip()
    if not texto:
        raise ValueError("ese archivo no tiene texto: son imágenes. Ábrelo y usa mirar_pantalla")
    return texto


# ---------- Crear ----------

CREABLES = {".txt", ".md", ".csv", ".docx"}


def crear(ruta, contenido):
    if ruta.suffix.lower() == ".docx":
        return _crear_word(ruta, contenido)
    # Excel necesita esa marca al principio para mostrar bien las tildes.
    codigo = "utf-8-sig" if ruta.suffix.lower() == ".csv" else "utf-8"
    with open(ruta, "x", encoding=codigo, newline="\r\n") as f:
        f.write(contenido)


def _crear_word(ruta, contenido):
    parrafos = []
    for linea in contenido.splitlines():
        titulo = re.match(r"(#{1,3})\s+(.*)", linea)
        negrita = f'<w:rPr><w:b/><w:sz w:val="{36 - 4 * len(titulo[1])}"/></w:rPr>' if titulo else ""
        texto = escape(titulo[2] if titulo else re.sub(r"\*\*(.+?)\*\*", r"\1", linea))
        parrafos.append(f'<w:p><w:r>{negrita}<w:t xml:space="preserve">{texto}</w:t></w:r></w:p>')
    cabeza = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    paquete = "http://schemas.openxmlformats.org/package/2006"
    with zipfile.ZipFile(ruta, "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{cabeza}<Types xmlns="{paquete}/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   'relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/'
                   'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", f'{cabeza}<Relationships xmlns="{paquete}/relationships"><Relationship '
                   'Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
                   'officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f'{cabeza}<w:document xmlns:w="http://schemas.openxmlformats.org/'
                   f'wordprocessingml/2006/main"><w:body>{"".join(parrafos)}</w:body></w:document>')
