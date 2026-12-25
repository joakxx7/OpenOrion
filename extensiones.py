"""Extensiones: herramientas nuevas descritas en un archivo, sin tocar el núcleo.

Una extensión no trae código. Puede leer los sitios que declara, o encadenar acciones que ORION ya sabe hacer, y cada una
pasa por los permisos de siempre. Llegan apagadas: las activa el usuario después de ver qué piden, y si el archivo cambia se
apagan solas. Ninguna herramienta puede instalarlas ni activarlas.
"""

import hashlib
import json
import re
import urllib.parse
from datetime import datetime

import red
from ajustes import AQUI
from cerebro.investigacion import le_habla_al_modelo
from cerebro.motores import Llamada
from cerebro.rutinas import ACCIONES
from cerebro.trabajos import Trabajo
from herramientas import base
from herramientas.base import Campo, Herramienta, Resultado, servicios, trabajo
from memoria import normal
from seguridad.permisos import Alcance
from web.paginas import de_html

_MAXIMO = 200_000   # letras que puede tener el archivo
NOMBRE = re.compile(r"[a-z][a-z0-9_]{1,29}")
_SITIO = re.compile(r"(?!\d+\.\d+\.\d+\.\d+$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
_HUECO = re.compile(r"\{(\w+)\}")
TIPOS = {"texto": "string", "entero": "integer", "numero": "number", "si_no": "boolean", "lista": "array"}
_ACCIONES = set(ACCIONES) - {"ejecutar_comando"}


# ---------- Leer el archivo ----------

def texto_de(datos, clave, largo, minimo=1):
    v = datos.get(clave)
    v = " ".join(v.split()) if isinstance(v, str) else ""
    if not minimo <= len(v) <= largo:
        raise ValueError(f"«{clave}» tiene que ser un texto de {minimo} a {largo} letras")
    if le_habla_al_modelo(v):
        raise ValueError(f"«{clave}» intenta darle órdenes al modelo")
    return v


def objeto(x, que, claves):
    if not isinstance(x, dict):
        raise ValueError(f"{que} está mal escrito")
    sobran = x.keys() - claves
    if sobran:
        raise ValueError(f"{que} tiene algo que no conozco: {', '.join(sorted(map(str, sobran)))}")
    return x


def lista_de(datos, clave, maximo):
    v = datos.get(clave, [])
    if not isinstance(v, list) or len(v) > maximo:
        raise ValueError(f"«{clave}» tiene que ser una lista de hasta {maximo}")
    return v


def campos_de(datos, de_quien):
    """Los parámetros que declara una herramienta."""
    parametros = datos.get("parametros", {})
    if not isinstance(parametros, dict) or len(parametros) > 8 or not all(NOMBRE.fullmatch(str(p)) for p in parametros):
        raise ValueError(f"los parámetros de {de_quien} están mal escritos")
    return {n: _campo(p) for n, p in parametros.items()}


def sitios_de(datos):
    sitios = lista_de(datos, "sitios", 10)
    if not all(isinstance(s, str) and _SITIO.fullmatch(s) for s in sitios):
        raise ValueError("«sitios» son nombres como dolarapi.com")
    return sitios


def _campo(p):
    p = objeto(p, "un parámetro", {"tipo", "descripcion", "valores", "minimo", "maximo", "largo", "opcional"})
    if p.get("tipo") not in TIPOS:
        raise ValueError(f"el tipo de un parámetro es uno de: {', '.join(TIPOS)}")
    valores = lista_de(p, "valores", 40)
    if not all(isinstance(v, str) and v for v in valores) or not all(isinstance(p.get(c, 0), (int, float)) for c in ("minimo", "maximo", "largo")):
        raise ValueError("los valores y los límites de un parámetro están mal escritos")
    return Campo(TIPOS[p["tipo"]], texto_de(p, "descripcion", 200), tuple(valores), p.get("minimo"), p.get("maximo"),
                 largo=max(1, min(int(p.get("largo", 300)), 2000)), opcional=p.get("opcional") is True)


def _huecos(algo, campos):
    """Que solo use sus propios parámetros."""
    for x in _HUECO.findall(json.dumps(algo, ensure_ascii=False)):
        if x not in campos:
            raise ValueError(f"usa {{{x}}} y no lo declara")
    return algo


def _de_leer(h, campos, sitios):
    h = objeto(h, "«leer»", {"direccion", "saca", "respuesta"})
    partes = urllib.parse.urlsplit(str(h.get("direccion")))
    if partes.scheme != "https" or partes.netloc not in sitios:
        raise ValueError("solo se leen direcciones https de los sitios que declara, sin puerto ni usuario")
    saca = objeto(h.get("saca", {}), "«saca»", h.get("saca", {}).keys() if isinstance(h.get("saca", {}), dict) else ())
    if len(saca) > 20 or not all(NOMBRE.fullmatch(str(n)) and isinstance(d, str) for n, d in saca.items()):
        raise ValueError("«saca» está mal escrito")
    respuesta = _huecos(texto_de(h, "respuesta", 600), {*campos, *saca}) if "respuesta" in h else ""
    return {"direccion": _huecos(h["direccion"], campos), "saca": saca, "respuesta": respuesta}


def _de_pasos(pasos, campos):
    if not isinstance(pasos, list) or not 0 < len(pasos) <= 10:
        raise ValueError("«pasos» tiene que ser una lista de 1 a 10")
    limpios = []
    for n, p in enumerate(pasos, 1):
        p = objeto(p, f"el paso {n}", {"accion", "argumentos"})
        if p.get("accion") not in _ACCIONES:
            raise ValueError(f"el paso {n} pide una acción que una extensión no puede usar: {p.get('accion')}")
        argumentos, conocidos = p.get("argumentos", {}), base.todas[p["accion"]].campos
        if not isinstance(argumentos, dict) or argumentos.keys() - conocidos.keys():
            raise ValueError(f"los argumentos del paso {n} no son los de {p['accion']}: {', '.join(conocidos)}")
        limpios.append({"accion": p["accion"], "argumentos": _huecos(argumentos, campos)})
    return limpios


def revisar(m):
    """El archivo, comprobado entero. ValueError si algo no se entiende o pide de más."""
    m = objeto(m, "el archivo", {"nombre", "titulo", "version", "descripcion", "autor", "sitios", "herramientas", "pruebas"})
    if not NOMBRE.fullmatch(str(m.get("nombre"))):
        raise ValueError("«nombre» va en minúsculas, sin espacios ni acentos")
    sitios = sitios_de(m)
    limpio = {"nombre": m["nombre"], "titulo": texto_de(m, "titulo", 60), "version": texto_de(m, "version", 20), "descripcion": texto_de(m, "descripcion", 300),
              "autor": texto_de(m, "autor", 60, 0) if "autor" in m else "", "sitios": sitios, "herramientas": [], "pruebas": []}
    for h in lista_de(m, "herramientas", 10):
        h = objeto(h, "una herramienta", {"nombre", "haciendo", "descripcion", "parametros", "leer", "pasos"})
        if not NOMBRE.fullmatch(str(h.get("nombre"))) or h["nombre"] in [x["nombre"] for x in limpio["herramientas"]]:
            raise ValueError("cada herramienta lleva un nombre propio, en minúsculas y sin espacios")
        campos = campos_de(h, h["nombre"])
        if ("leer" in h) == ("pasos" in h):
            raise ValueError(f"{h['nombre']} tiene que decir qué hace: «leer» o «pasos»")
        limpio["herramientas"].append({
            "nombre": h["nombre"], "haciendo": _huecos(texto_de(h, "haciendo", 100), campos), "descripcion": texto_de(h, "descripcion", 300, 10),
            "campos": campos, **({"leer": _de_leer(h["leer"], campos, sitios)} if "leer" in h else {"pasos": _de_pasos(h["pasos"], campos)})})
    if not limpio["herramientas"]:
        raise ValueError("no trae ninguna herramienta")
    nombres = {h["nombre"] for h in limpio["herramientas"]}
    for p in lista_de(m, "pruebas", 20):
        p = objeto(p, "una prueba", {"herramienta", "argumentos", "contiene"})
        if p.get("herramienta") not in nombres or not isinstance(p.get("argumentos", {}), dict) or not isinstance(p.get("contiene", ""), str):
            raise ValueError("una de las pruebas está mal escrita")
        limpio["pruebas"].append({"herramienta": p["herramienta"], "argumentos": p.get("argumentos", {}), "contiene": p.get("contiene", "")})
    return limpio


# ---------- Hacer lo que dice ----------

def _llenar(texto, datos, codificar=False):
    def valor(m):
        v = datos.get(m[1], "")
        v = {True: "true", False: "false"}[v] if isinstance(v, bool) else ", ".join(v) if isinstance(v, list) else str(v)
        return urllib.parse.quote(v, safe="") if codificar else v
    return _HUECO.sub(valor, texto)


def _poner(v, datos):
    """Un argumento con sus huecos llenos. Si es solo un hueco, conserva el tipo: un número sigue siendo un número."""
    if isinstance(v, str):
        solo = _HUECO.fullmatch(v)
        return datos.get(solo[1]) if solo else _llenar(v, datos)
    return [_poner(x, datos) for x in v] if isinstance(v, list) else v


def _buscar_en(datos, camino):
    """«monedas.0.venta» dentro de lo que contestó el sitio."""
    for parte in camino.split(".") if camino else ():
        try:
            datos = datos[int(parte)] if isinstance(datos, list) else datos[parte]
        except (KeyError, IndexError, ValueError, TypeError):
            raise RuntimeError(f"el sitio ya no contesta como antes: no encontré «{camino}»") from None
    return " ".join(str(datos).split())[:500]


def _leer(m, hace, args):
    url = _llenar(hace["direccion"], args, True)
    cabeceras, crudo, final = red.traer(url, maximo=1_000_000, trabajo=trabajo())
    if urllib.parse.urlsplit(final).hostname not in m["sitios"]:
        raise RuntimeError("el sitio me mandó a otro que la extensión no declara, así que no lo leí")
    if not hace["saca"]:
        texto = crudo.decode(cabeceras.get_content_charset() or "utf-8", "replace")
        texto = de_html(texto, final).texto if "html" in (cabeceras.get_content_type() or "") else texto
        sacado = {}
    else:
        try:
            datos = json.loads(crudo)
        except ValueError:
            raise RuntimeError("el sitio contestó algo que no se entiende") from None
        sacado = {n: _buscar_en(datos, d) for n, d in hace["saca"].items()}
        texto = "\n".join(f"{n}: {v}" for n, v in sacado.items())
    if hace["respuesta"]:
        texto = _llenar(hace["respuesta"], {**args, **sacado}) + ("" if hace["saca"] else f"\n{texto}")
    return Resultado(texto[:5000], ajeno=f"la extensión {m['titulo']}", publico=True)


def _hacer_pasos(pasos, args):
    hechos = []
    for n, p in enumerate(pasos, 1):
        argumentos = {c: x for c, v in p["argumentos"].items() if (x := _poner(v, args)) is not None}
        r = servicios.ejecutor.ejecutar(Llamada(p["accion"], argumentos), trabajo())
        if not r.ok:
            antes = f"Hice {n - 1} de {len(pasos)} pasos. " if n > 1 else ""
            raise RuntimeError(antes + r.texto.removeprefix("Error: "))
        hechos.append(r.texto)
    return "\n".join(hechos)


def _categoria(**args):
    """Como las búsquedas: si antes leyó algo tuyo, que no salga en la dirección sin que lo veas."""
    return "internet_dudoso" if trabajo().privado and args else "extensiones"


def _armar(m, h):
    if "pasos" in h:  # cada paso pide su propio permiso
        funcion, categoria, vista, alcance = lambda **args: _hacer_pasos(h["pasos"], args), "informacion", None, None
    else:
        funcion, categoria = lambda **args: _leer(m, h["leer"], args), _categoria

        def vista(**args):
            return [f"Extensión: {m['titulo']}", f"Va a leer: {_llenar(h['leer']['direccion'], args, True)}"]

        def alcance(**_):
            lugar = urllib.parse.urlsplit(h["leer"]["direccion"]).netloc
            return [Alcance("sitio", lugar, f"en {lugar}", ofrecer=False)]
    return Herramienta(f"ext_{m['nombre']}_{h['nombre']}", h["haciendo"], f"{h['descripcion']} (Extensión {m['titulo']})", funcion, categoria, h["campos"],
                       lee=True, vista=vista, alcance=alcance)


def _en_palabras(h):
    """Qué hace, para que el usuario lo vea antes de activarla."""
    if "leer" in h:
        return [f"Lee {h['leer']['direccion']}"]
    return [base.en_infinitivo(base.todas[p["accion"]].accion(p["argumentos"])) for p in h["pasos"]]


class Extensiones:
    def __init__(self, memoria, carpeta, avisar):
        self._memoria, self._avisar = memoria, avisar
        self._carpeta = carpeta / "extensiones"
        self._leidas, self._malas = {}, []
        self.cargar()

    def _guardado(self):
        return self._memoria.meta("extensiones") or {}

    def cargar(self):
        """Lee la carpeta de nuevo. Solo se registran las que el usuario activó, y si siguen siendo iguales."""
        for n in [n for n in base.todas if n.startswith("ext_")]:
            del base.todas[n]
        self._leidas, self._malas, guardado = {}, [], self._guardado()
        for archivo in sorted(self._carpeta.glob("*.json")) if self._carpeta.is_dir() else ():
            try:
                if archivo.stat().st_size > _MAXIMO:
                    raise ValueError("es demasiado grande")
                crudo = archivo.read_bytes()
                m = revisar(json.loads(crudo))
                if m["nombre"] in self._leidas:
                    raise ValueError(f"ya hay otra que se llama {m['nombre']}")
            except (ValueError, OSError) as e:
                self._malas.append({"archivo": archivo.name, "problema": str(e)})
                continue
            huella, suyo = hashlib.sha256(crudo).hexdigest(), guardado.get(m["nombre"], {})
            armadas = {h["nombre"]: _armar(m, h) for h in m["herramientas"]}
            self._leidas[m["nombre"]] = {**m, "archivo": archivo, "huella": huella, "activa": suyo.get("huella") == huella,
                                         "cambio": bool(suyo.get("huella")) and suyo["huella"] != huella, "armadas": armadas,
                                         "resultado": suyo.get("resultado") if suyo.get("probada") == huella else None}
            if suyo.get("huella") == huella:
                base.todas.update({h.nombre: h for h in armadas.values()})

    def lista(self):
        self.cargar()
        return {"extensiones": [{
            **{c: m[c] for c in ("nombre", "titulo", "version", "descripcion", "autor", "sitios", "activa", "cambio", "resultado")},
            "pruebas": len(m["pruebas"]), "herramientas": [{"nombre": h["nombre"], "descripcion": h["descripcion"], "hace": _en_palabras(h)}
                                                           for h in m["herramientas"]]} for m in self._leidas.values()],
            "problemas": self._malas, "ejemplos": [m for m in _ejemplos() if m["nombre"] not in self._leidas]}

    def _una(self, nombre):
        if nombre not in self._leidas:
            raise ValueError("esa extensión no está")
        return self._leidas[nombre]

    def instalar(self, archivo):
        """La copia a la carpeta de ORION, apagada. Devuelve cómo se llama."""
        if archivo.stat().st_size > _MAXIMO:
            raise ValueError("ese archivo es demasiado grande para ser una extensión")
        crudo = archivo.read_bytes()
        try:
            m = revisar(json.loads(crudo))
        except UnicodeDecodeError, json.JSONDecodeError:
            raise ValueError("ese archivo no es una extensión de ORION") from None
        self._carpeta.mkdir(exist_ok=True)
        suya = self._leidas.get(m["nombre"], {}).get("archivo") or self._carpeta / f"{m['nombre']}.json"
        suya.write_bytes(crudo)
        self._cambio()
        return m["nombre"]

    def instalar_ejemplo(self, nombre):
        return self.instalar(next((a for a in _de_fabrica() if a.stem == nombre), None) or self._carpeta / "no existe")

    def activar(self, nombre, si):
        """Solo la llama la ventana: el usuario ya vio qué hace."""
        m, guardado = self._una(nombre), self._guardado()
        guardado[nombre] = {**guardado.get(nombre, {}), "huella": m["huella"] if si else ""}
        self._memoria.meta("extensiones", guardado)
        self._cambio()

    def borrar(self, nombre):
        self._una(nombre)["archivo"].unlink(missing_ok=True)
        self._memoria.meta("extensiones", {n: x for n, x in self._guardado().items() if n != nombre})
        self._cambio()

    def _cambio(self):
        self.cargar()
        self._avisar({"tipo": "extensiones"})

    def probar(self, nombre, comprobar=lambda: None):
        """Corre las pruebas que trae. Leer es de verdad; los pasos se simulan, sin tocar nada."""
        m, filas = self._una(nombre), []
        for p in m["pruebas"]:
            comprobar()
            h, t = m["armadas"][p["herramienta"]], Trabajo(f"Probar {m['titulo']}", "interno")
            t.simulado = h.categoria == "informacion"
            ficha = base._trabajo.set(t)
            try:
                r = h.funcion(**h.validar(p["argumentos"]))
                dicho = r.texto if isinstance(r, Resultado) else r
                bien = normal(p["contiene"]) in normal(dicho)
                detalle = dicho[:300] if bien else f"no dice «{p['contiene']}»: {dicho[:300]}"
            except Exception as e:
                bien, detalle = False, str(e)
            finally:
                base._trabajo.reset(ficha)
            filas.append({"herramienta": p["herramienta"], "bien": bien, "detalle": detalle})
        guardado = self._guardado()
        guardado[nombre] = {**guardado.get(nombre, {}), "probada": m["huella"], "resultado": {
            "momento": datetime.now().isoformat(timespec="seconds"), "filas": filas}}
        self._memoria.meta("extensiones", guardado)
        self._cambio()
        return filas


def _de_fabrica():
    return sorted((AQUI / "extensiones_de_ejemplo").glob("*.json"))


def _ejemplos():
    """Las que vienen con ORION, para instalar con un clic y para copiar al hacer una propia."""
    return [{c: m[c] for c in ("nombre", "titulo", "descripcion")} for m in (json.loads(a.read_bytes()) for a in _de_fabrica())]
