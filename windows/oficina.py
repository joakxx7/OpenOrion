"""Lo de adentro de los archivos de Office y LibreOffice, sin tenerlos instalados: tablas con sus números y fechas, y documentos con su forma."""

import base64
import re
import zipfile
from ctypes import create_unicode_buffer, windll
from datetime import datetime, timedelta
from html import escape
from pathlib import PurePosixPath
from xml.etree import ElementTree
from xml.sax.saxutils import escape as en_xml

DANADO = "ese archivo está dañado o tiene contraseña"
IMAGENES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".bmp": "image/bmp", ".webp": "image/webp", ".svg": "image/svg+xml"}
_TOPE = 1200 * 2**20  # abierto: un archivo chico puede traer adentro uno enorme


def etiqueta(e):
    return e.tag.rpartition("}")[2]


def _dato(e, nombre, de=None):
    """Un atributo, sin mirar su prefijo: w:val, r:id…"""
    return next((v for c, v in e.attrib.items() if c.rpartition("}")[2] == nombre), de)


def cuidar(z):
    if sum(i.file_size for i in z.infolist()) > _TOPE:
        raise ValueError("ese archivo es demasiado grande para leerlo")


# ---------- Números como se escriben acá ----------

def _regional(cual):
    t = create_unicode_buffer(8)
    windll.kernel32.GetLocaleInfoEx(None, cual, t, 8)
    return t.value[:1]


def separador():
    """Con qué se separan las columnas de un CSV para que Excel lo abra bien en este país."""
    return _regional(0xC) or ","


def decimal():
    return _regional(0xE) or "."


def en_texto(x):
    return str(x).replace(".", decimal()) if isinstance(x, float) else str(x)


def _numero(v):
    try:
        x = float(v)
    except ValueError:
        return v
    return int(x) if x.is_integer() and abs(x) < 1e15 else float(f"{x:.15g}")


# ---------- Leer planillas ----------

def _es_fecha(id, propios):
    """(con día, con hora) si ese formato muestra una fecha: ahí el número de la celda es una cantidad de días."""
    codigo = re.sub(r'"[^"]*"|\[(?!h+\]|m+\]|s+\])[^\]]*\]|\\.|_.|\*.', "", propios.get(id, "").lower())
    if codigo and codigo not in ("general", "standard"):
        return bool(re.search("[dy]", codigo)), bool(re.search("[hs]", codigo))
    n = int(id or 0)
    return n in (14, 15, 16, 17, 22), n in (18, 19, 20, 21, 22, 45, 46, 47)


def _fecha(dias, con_dia, con_hora, desde):
    segundos = round(dias * 86400)
    if not con_dia:
        return f"{segundos // 3600}:{segundos // 60 % 60:02}" + (f":{segundos % 60:02}" if segundos % 60 else "")
    try:
        return f"{desde + timedelta(seconds=segundos):{'%d/%m/%Y %H:%M' if con_hora else '%d/%m/%Y'}}"
    except OverflowError:
        return dias


def _columna(letras):
    n = 0
    for x in letras:
        n = n * 26 + ord(x) - 64
    return n - 1


def libro(z):
    """Cada hoja de un Excel: su nombre y sus filas. Cada fila es {(referencia, columna): valor}."""
    hay = set(z.namelist())

    def leer(nombre):
        return ElementTree.fromstring(z.read(nombre)) if nombre in hay else ()
    comunes = ["".join(t.text or "" for t in e.iter() if etiqueta(t) == "t") for e in leer("xl/sharedStrings.xml")]
    estilos, hojas_ = leer("xl/styles.xml"), leer("xl/workbook.xml")
    propios = {e.get("numFmtId"): e.get("formatCode", "") for b in estilos if etiqueta(b) == "numFmts" for e in b}
    formas = [_es_fecha(x.get("numFmtId"), propios) for b in estilos if etiqueta(b) == "cellXfs" for x in b]
    desde = datetime(1904, 1, 1) if any(etiqueta(e) == "workbookPr" and e.get("date1904") in ("1", "true") for e in hojas_) else datetime(1899, 12, 30)
    enlaces = {e.get("Id"): e.get("Target", "") for e in leer("xl/_rels/workbook.xml.rels")}
    sueltas = iter(sorted((n for n in hay if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.sub(r"\D", "", n))))
    for e in hojas_.iter():
        if etiqueta(e) == "sheet":
            destino = enlaces.get(_dato(e, "id"))
            archivo = (destino.lstrip("/") if destino.startswith("/") else f"xl/{destino}") if destino else next(sueltas, "")
            if archivo in hay and "worksheets/" in archivo:  # las hojas que son solo un gráfico no tienen celdas
                yield e.get("name", ""), _filas(z, archivo, comunes, formas, desde)


def _filas(z, archivo, comunes, formas, desde):
    with z.open(archivo) as f:
        for _, fila in ElementTree.iterparse(f):
            if etiqueta(fila) != "row":
                continue
            celdas, n = {}, -1
            for c in fila:
                lugar = c.get("r", "")
                n = _columna(re.sub(r"\d", "", lugar)) if lugar else n + 1
                tipo, v = c.get("t", "n"), "".join(t.text or "" for t in c.iter() if etiqueta(t) in ("v", "t"))
                if v == "":
                    continue
                if tipo == "s":
                    v = comunes[int(v)] if v.isdigit() and int(v) < len(comunes) else v
                elif tipo == "b":
                    v = "VERDADERO" if v == "1" else "FALSO"
                elif tipo == "n":
                    v, forma = _numero(v), int(c.get("s", 0))
                    if forma < len(formas) and any(formas[forma]) and not isinstance(v, str):
                        v = _fecha(v, *formas[forma], desde)
                celdas[lugar, n] = v
            yield celdas
            fila.clear()


def _de_libreoffice(z):
    for tabla in ElementTree.fromstring(z.read("content.xml")).iter():
        if etiqueta(tabla) != "table":
            continue
        filas = []
        for fila in tabla.iter():
            if etiqueta(fila) != "table-row":
                continue
            celdas = []
            for c in fila:
                if etiqueta(c) in ("table-cell", "covered-table-cell"):
                    celdas += [_celda(c)] * min(int(_dato(c, "number-columns-repeated", 1)), 200)
            while celdas and celdas[-1] == "":
                celdas.pop()
            filas += [celdas] * min(int(_dato(fila, "number-rows-repeated", 1)), 1000 if celdas else 0)
        yield _dato(tabla, "name", ""), filas


def _celda(c):
    tipo = _dato(c, "value-type")
    if tipo in ("float", "currency", "percentage"):
        return _numero(_dato(c, "value", ""))
    if tipo == "date":
        dia, _, hora = _dato(c, "date-value", "").partition("T")
        return "/".join(reversed(dia.split("-"))) + (f" {hora[:5]}" if hora else "")
    return "\n".join("".join(p.itertext()) for p in c if etiqueta(p) == "p")


def hojas(ruta):
    """[(nombre, filas)] de una planilla de Excel o de LibreOffice: los números como números, y los huecos en su lugar."""
    try:
        with zipfile.ZipFile(ruta) as z:
            cuidar(z)
            if "content.xml" in z.namelist():
                return list(_de_libreoffice(z))
            salida = []
            for nombre, filas in libro(z):
                filas = [{n: v for (_, n), v in f.items()} for f in filas if f]
                salida.append((nombre, [[f.get(n, "") for n in range(max(f) + 1)] for f in filas]))
            return salida
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError):
        raise ValueError(DANADO) from None


# ---------- Crear un Excel ----------

_CABEZA = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_PAQUETE, _OFICIO = "http://schemas.openxmlformats.org/package/2006", "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_HOJA, _TIPO = "http://schemas.openxmlformats.org/spreadsheetml/2006/main", "application/vnd.openxmlformats-officedocument.spreadsheetml"
_ESTILOS = (f'<styleSheet xmlns="{_HOJA}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
            '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
            '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
            '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
            '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
            '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs></styleSheet>')


def _usa_coma(filas):
    """Si en esa tabla los decimales van con coma: lo dicen sus propios números y, si no alcanza, el idioma de la PC."""
    textos = [x.strip() for f in filas for x in f if isinstance(x, str)]
    con = {signo: any(re.fullmatch(rf"-?\d+\{signo}(?:\d{{1,2}}|\d{{4,}})", t) for t in textos) for signo in ",."}
    return con[","] if con[","] != con["."] else decimal() == ","


def _si_es_numero(x, coma):
    """Un número escrito como texto, como número. Un código con ceros adelante o larguísimo queda como está."""
    if not isinstance(x, str):
        return x
    t, (miles, parte) = x.strip(), (r"\.", ",") if coma else (",", r"\.")
    if not re.fullmatch(rf"-?(?:0|[1-9]\d*|[1-9]\d{{0,2}}(?:{miles}\d{{3}})+)(?:{parte}\d+)?", t) or sum(map(str.isdigit, t)) > 15:
        return x
    return _numero(t.replace(".", "").replace(",", ".") if coma else t.replace(",", ""))


def _letras(n):
    return (_letras(n // 26 - 1) if n > 25 else "") + chr(65 + n % 26)


def _una_hoja(filas):
    coma, anchos, renglones = _usa_coma(filas), {}, []
    titulos = len(filas) > 1 and all(isinstance(x, str) for x in filas[0])
    for i, fila in enumerate(filas, 1):
        celdas = []
        for n, x in enumerate(fila):
            if x is None or x == "":
                continue
            x, forma = _si_es_numero(x, coma), ' s="1"' if titulos and i == 1 else ""
            if isinstance(x, (int, float)) and not isinstance(x, bool):
                celdas.append(f'<c r="{_letras(n)}{i}"{forma}><v>{x}</v></c>')
            else:
                x = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(x))[:32000]
                celdas.append(f'<c r="{_letras(n)}{i}"{forma} t="inlineStr"><is><t xml:space="preserve">{en_xml(x)}</t></is></c>')
            anchos[n] = max(anchos.get(n, 6), min(60, max(map(len, str(x).split("\n")))))
        renglones.append(f'<row r="{i}">{"".join(celdas)}</row>')
    fija = '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>' if titulos else ""
    columnas = "".join(f'<col min="{n + 1}" max="{n + 1}" width="{a + 2}" customWidth="1"/>' for n, a in sorted(anchos.items()))
    return (f'{_CABEZA}<worksheet xmlns="{_HOJA}"><sheetViews><sheetView workbookViewId="0">{fija}</sheetView></sheetViews>'
            + (f"<cols>{columnas}</cols>" if columnas else "") + f'<sheetData>{"".join(renglones)}</sheetData></worksheet>')


def crear_excel(ruta, hojas):
    """hojas: [(nombre, filas)]. Los números van como números y lo demás como texto: nada de lo que traiga se vuelve una fórmula."""
    nombres = []
    for nombre, _ in hojas:
        base = re.sub(r"[\[\]:*?/\\]", " ", str(nombre)).strip(" '")[:31] or "Hoja"
        unico, n = base, 2
        while unico.lower() in map(str.lower, nombres):
            unico, n = f"{base[:27]} {n}", n + 1
        nombres.append(unico)
    cuales = range(1, len(nombres) + 1)
    with zipfile.ZipFile(ruta, "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", f'{_CABEZA}<Types xmlns="{_PAQUETE}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
                   f'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="{_TIPO}.sheet.main+xml"/>'
                   f'<Override PartName="/xl/styles.xml" ContentType="{_TIPO}.styles+xml"/>'
                   + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="{_TIPO}.worksheet+xml"/>' for i in cuales) + "</Types>")
        z.writestr("_rels/.rels", f'{_CABEZA}<Relationships xmlns="{_PAQUETE}/relationships"><Relationship Id="r1" Type="{_OFICIO}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'{_CABEZA}<workbook xmlns="{_HOJA}" xmlns:r="{_OFICIO}"><bookViews><workbookView/></bookViews><sheets>'
                   + "".join(f'<sheet name="{en_xml(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="r{i}"/>' for i, n in enumerate(nombres, 1)) + "</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", f'{_CABEZA}<Relationships xmlns="{_PAQUETE}/relationships">'
                   + "".join(f'<Relationship Id="r{i}" Type="{_OFICIO}/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in cuales)
                   + f'<Relationship Id="r0" Type="{_OFICIO}/styles" Target="styles.xml"/></Relationships>')
        z.writestr("xl/styles.xml", _CABEZA + _ESTILOS)
        for i, (_, filas) in enumerate(hojas, 1):
            z.writestr(f"xl/worksheets/sheet{i}.xml", _una_hoja(filas))


# ---------- Un documento de Word como página ----------

def word_en_html(ruta):
    try:
        with zipfile.ZipFile(ruta) as z:
            cuidar(z)
            return _Word(z).cuerpo()
    except (zipfile.BadZipFile, ElementTree.ParseError, KeyError):
        raise ValueError(DANADO) from None


def _ordinal(n, forma):
    if forma in ("lowerLetter", "upperLetter"):
        return chr((96 if forma[0] == "l" else 64) + (n - 1) % 26 + 1)
    if forma in ("lowerRoman", "upperRoman"):
        salida = ""
        for valor, letra in ((100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
            salida, n = salida + letra * (n // valor), n % valor
        return salida if forma[0] == "l" else salida.upper()
    return str(n)


class _Word:
    """Títulos, negritas, listas con su número, tablas e imágenes. Lo borrado con el control de cambios no sale."""

    def __init__(self, z):
        self._z, self._hay = z, set(z.namelist())
        self._enlaces = {e.get("Id"): e.get("Target", "") for e in self._leer("word/_rels/document.xml.rels")}
        self._titulos, self._de_lista, self._cuentas = {}, {}, {}
        for e in self._leer("word/styles.xml"):
            if etiqueta(e) == "style":
                nombre = next((_dato(x, "val", "") for x in e if etiqueta(x) == "name"), "").lower()
                nivel = re.fullmatch(r"heading ([1-6])", nombre)
                if nivel or nombre == "title":
                    self._titulos[_dato(e, "styleId")] = int(nivel[1]) if nivel else 1
                if numero := self._numero_de(e):
                    self._de_lista[_dato(e, "styleId")] = numero
        raiz = self._leer("word/numbering.xml")
        formas = {_dato(a, "abstractNumId"): {int(_dato(n, "ilvl", 0)): {etiqueta(x): _dato(x, "val") for x in n} for n in a if etiqueta(n) == "lvl"}
                  for a in raiz if etiqueta(a) == "abstractNum"}
        self._listas = {_dato(n, "numId"): formas.get(next((_dato(x, "val") for x in n if etiqueta(x) == "abstractNumId"), None), {}) for n in raiz if etiqueta(n) == "num"}

    def _leer(self, nombre):
        return ElementTree.fromstring(self._z.read(nombre)) if nombre in self._hay else ()

    def cuerpo(self):
        return "".join(self._bloques(x) for x in self._leer("word/document.xml") if etiqueta(x) == "body")

    def _bloques(self, padre):
        salida = []
        for e in padre:
            que = etiqueta(e)
            if que == "p":
                salida.append(self._parrafo(e))
            elif que == "tbl":
                salida.append("<table>" + "".join(self._fila(f) for f in e if etiqueta(f) == "tr") + "</table>")
            elif que in ("sdt", "sdtContent", "customXml", "ins"):
                salida.append(self._bloques(e))
        return "".join(salida)

    def _fila(self, f):
        celdas = []
        for c in f:
            if etiqueta(c) == "tc":
                ancho = next((_dato(y, "val", "1") for x in c if etiqueta(x) == "tcPr" for y in x if etiqueta(y) == "gridSpan"), "1")
                celdas.append(f'<td colspan="{int(ancho)}">{self._bloques(c)}</td>')
        return f"<tr>{''.join(celdas)}</tr>"

    # ---------- Párrafos ----------

    def _parrafo(self, p):
        ajustes = next((x for x in p if etiqueta(x) == "pPr"), None)
        datos = {etiqueta(x): x for x in ajustes} if ajustes is not None else {}
        estilo, tramos = _dato(datos["pStyle"], "val") if "pStyle" in datos else None, []
        self._tramos(p, tramos)
        escritos = [(negrita, tamano) for _, negrita, tamano, hay in tramos if hay]
        mayor = max((t for _, t in escritos), default=0) if all(n for n, _ in escritos) else 0
        nivel = self._titulos.get(estilo) or (1 if mayor >= 32 else 2 if mayor >= 28 else 3 if mayor >= 24 else 0)
        numero = self._numero_de(datos["numPr"]) if "numPr" in datos else self._de_lista.get(estilo)
        marca = self._marca(*numero) if numero else ""
        forma = {"center": "text-align: center", "right": "text-align: right", "end": "text-align: right", "both": "text-align: justify"}.get(
            _dato(datos["jc"], "val") if "jc" in datos else "", "")
        if marca and not nivel:
            forma = f"margin: 0 0 .3em {2 * numero[1] + 2}em; text-indent: -1.4em"
        contenido = (f"{escape(marca)} " if marca else "") + "".join(h for h, *_ in tramos)
        que = f"h{nivel}" if nivel else "p"
        return f"<{que}{f' style={chr(34)}{forma}{chr(34)}' if forma else ''}>{contenido or '<br>'}</{que}>"

    @staticmethod
    def _numero_de(e):
        """(lista, nivel) si ahí dice que es parte de una."""
        p = next((x for x in e.iter() if etiqueta(x) == "numPr"), None)
        datos = {etiqueta(x): _dato(x, "val") for x in p} if p is not None else {}
        return (datos["numId"], int(datos.get("ilvl") or 0)) if datos.get("numId", "0") != "0" else None

    def _marca(self, lista, nivel):
        formas = self._listas.get(lista, {})
        if nivel not in formas or formas[nivel].get("numFmt") == "bullet":
            return "•"
        cuenta = self._cuentas.setdefault(lista, {})
        desde = {n: int(formas.get(n, {}).get("start") or 1) for n in range(9)}
        cuenta[nivel] = cuenta.get(nivel, desde[nivel] - 1) + 1
        for n in [n for n in cuenta if n > nivel]:
            del cuenta[n]
        return re.sub(r"%(\d)", lambda m: _ordinal(cuenta.get(int(m[1]) - 1, desde.get(int(m[1]) - 1, 1)), formas.get(int(m[1]) - 1, {}).get("numFmt")),
                      formas[nivel].get("lvlText") or "")

    def _tramos(self, padre, salida):
        for r in padre:
            if etiqueta(r) == "r":
                salida.append(self._tramo(r))
            elif etiqueta(r) in ("hyperlink", "ins", "smartTag", "sdt", "sdtContent", "fldSimple"):
                self._tramos(r, salida)

    def _tramo(self, r):
        """(html, en negrita, tamaño, si tiene letras)"""
        ajustes = {etiqueta(x): _dato(x, "val", "1") for p in r if etiqueta(p) == "rPr" for x in p}
        partes, hay = [], False
        for x in r:
            que = etiqueta(x)
            if que == "t":
                partes.append(escape(x.text or "", quote=False))
                hay = hay or bool((x.text or "").strip())
            elif que in ("br", "cr"):
                partes.append('<span style="display: block; break-after: page"></span>' if _dato(x, "type") == "page" else "<br>")
            elif que in ("drawing", "pict", "AlternateContent", "object"):
                partes.append(self._dibujos(x, [0]))
            else:
                partes.append({"tab": "&emsp;", "noBreakHyphen": "-"}.get(que, ""))
        html = "".join(partes)
        for ajuste, marca in (("b", "strong"), ("i", "em"), ("u", "u")):
            if html and ajustes.get(ajuste, "0") not in ("0", "false", "none"):
                html = f"<{marca}>{html}</{marca}>"
        return html, ajustes.get("b", "0") not in ("0", "false"), int(ajustes.get("sz") or 0), hay

    def _dibujos(self, e, ancho):
        que = etiqueta(e)
        if que == "Fallback":  # lo mismo otra vez, para programas viejos
            return ""
        if que == "txbxContent":
            return self._bloques(e)
        if que == "extent":
            ancho[0] = int(e.get("cx", 0)) // 9525
        if que in ("blip", "imagedata"):
            destino = self._enlaces.get(_dato(e, "embed") or _dato(e, "id"), "")
            archivo = destino.lstrip("/") if destino.startswith("/") else f"word/{destino}"
            tipo = IMAGENES.get(PurePosixPath(archivo).suffix.lower())
            if tipo and archivo in self._hay:
                medida = f' width="{ancho[0]}"' if ancho[0] else ""
                return f'<img{medida} src="data:{tipo};base64,{base64.b64encode(self._z.read(archivo)).decode()}">'
        return "".join(self._dibujos(x, ancho) for x in e)
