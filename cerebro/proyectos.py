"""Proyectos: cada uno con su carpeta, su memoria, su estado y las partes que ORION nunca modifica.

Lo protegido lo marca el usuario desde la ventana. Vale para todas las herramientas: ninguna puede cambiarlo, moverlo ni
borrarlo, y si un comando lo cambia por su cuenta, vuelve a como estaba.
"""

import fnmatch
import json
import os
import re
import shutil
import threading
import time
import tomllib
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from memoria import ahora, dato_sensible, normal
from seguridad.permisos import Bloqueo
from windows import carpetas

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS proyectos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, carpeta TEXT NOT NULL, descripcion TEXT NOT NULL DEFAULT '',
  estado TEXT NOT NULL DEFAULT '', protegidos TEXT NOT NULL DEFAULT '[]', creado TEXT NOT NULL, usado TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proyectos_notas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, proyecto INTEGER NOT NULL, momento TEXT NOT NULL, tipo TEXT NOT NULL, texto TEXT NOT NULL);
"""
# En cualquier proyecto: la historia de git se cambia con git, y las claves las escribe el usuario.
_SIEMPRE = (".git", ".env", ".env.*", "*.pem", "*.key", "*.pfx", "id_rsa*")
# Se vuelven a generar solas: no son el proyecto.
GENERADAS = {"node_modules", ".git", ".venv", "venv", "env", "__pycache__", ".next", ".nuxt", ".gradle", ".idea", ".vs", ".tox",
             ".mypy_cache", ".pytest_cache", ".ruff_cache", ".turbo", ".cache", "coverage", "obj"}
_PALABRAS_COMUNES = {"web", "bot", "juego", "tienda", "pagina", "curso", "notas", "prueba", "pruebas", "casa", "trabajo", "escuela"}
_MAXIMO = 200 * 2**20    # de lo protegido, lo que se copia antes de un comando
_RESPALDO = 4 * 2**30


class Proyectos:
    def __init__(self, memoria, carpeta, avisar):
        self._m, self._respaldos, self._avisar = memoria, carpeta / "proyectos", avisar
        self._candado = threading.RLock()
        self._leidos = None
        memoria.crear(_ESQUEMA)

    # ---------- Cuáles hay ----------

    def lista(self):
        """El último que se usó, primero."""
        with self._candado:
            if self._leidos is None:
                self._leidos = [{**f, "protegidos": json.loads(f["protegidos"])}
                                for f in self._m.filas("SELECT * FROM proyectos ORDER BY usado DESC, id DESC")]
            return self._leidos

    def uno(self, id):
        hallado = next((p for p in self.lista() if p["id"] == id), None)
        if not hallado:
            raise ValueError("ese proyecto no existe")
        return hallado

    def por_nombre(self, nombre):
        buscado = normal(nombre)
        for igual in (lambda n: n == buscado, lambda n: buscado in n or n in buscado):
            hallados = [p for p in self.lista() if igual(normal(p["nombre"]))]
            if len(hallados) == 1:
                return hallados[0]
        raise ValueError(f"no conozco el proyecto {nombre}. Hay: {', '.join(p['nombre'] for p in self.lista()) or 'ninguno'}")

    def _cambio(self):
        self._leidos = None
        self._avisar({"tipo": "proyectos"})

    def agregar(self, nombre, carpeta, descripcion=""):
        """carpeta: ya autorizada por el usuario. Devuelve su número."""
        nombre, base = " ".join(nombre.split())[:80], carpetas.autorizable(str(carpeta))
        self._nombre_libre(nombre)
        if base in {p.resolve() for p in carpetas.personales().values()} or base == Path.home().resolve():
            raise ValueError("elige la carpeta del proyecto, no una de tus carpetas principales")
        repetido = next((p for p in self.lista() if Path(p["carpeta"]) == base), None)
        if repetido:
            raise ValueError(f"esa carpeta ya es del proyecto {repetido['nombre']}")
        id = self._m.ejecutar("INSERT INTO proyectos(nombre, carpeta, descripcion, creado, usado) VALUES (?, ?, ?, ?, ?)",
                              nombre, str(base), " ".join(descripcion.split())[:600], ahora(), ahora()).lastrowid
        self._cambio()
        return id

    def _nombre_libre(self, nombre, id=None):
        if not nombre or not re.search(r"\w", nombre) or re.search(r'[<>:"/\\|?*]', nombre):
            raise ValueError("ese nombre no sirve para un proyecto")
        if normal(nombre) in map(normal, carpetas.personales()):
            raise ValueError("ese nombre es el de una de tus carpetas")
        if any(normal(p["nombre"]) == normal(nombre) and p["id"] != id for p in self.lista()):
            raise ValueError(f"ya hay un proyecto {nombre}")

    def guardar(self, id, datos):
        """Lo que el usuario edita desde la ventana. La carpeta no se cambia: se agrega otro proyecto."""
        antes = self.uno(id)
        d = {c: datos.get(c, antes[c]) for c in ("nombre", "descripcion", "estado", "protegidos")}
        d["nombre"] = " ".join(str(d["nombre"]).split())[:80]
        self._nombre_libre(d["nombre"], id)
        d["descripcion"], d["estado"] = (" ".join(str(d[c]).split())[:600] for c in ("descripcion", "estado"))
        if not isinstance(d["protegidos"], list) or not all(isinstance(x, str) for x in d["protegidos"]):
            raise ValueError("lo protegido es una lista de carpetas y archivos")
        d["protegidos"] = list(dict.fromkeys(p for x in d["protegidos"] if (p := _patron(x))))[:60]
        motivo = dato_sensible(f"{d['descripcion']} {d['estado']}")
        if motivo:
            raise ValueError(f"no lo guardo porque {motivo}")
        self._m.ejecutar("UPDATE proyectos SET nombre = ?, descripcion = ?, estado = ?, protegidos = ? WHERE id = ?",
                         d["nombre"], d["descripcion"], d["estado"], json.dumps(d["protegidos"], ensure_ascii=False), id)
        self._cambio()

    def borrar(self, id):
        """Deja de conocerlo, con sus notas y sus recuerdos. Su carpeta no se toca."""
        self.uno(id)
        if self._m.meta("proyecto") == id:
            self._m.meta("proyecto", 0)
        for sql in ("DELETE FROM proyectos WHERE id = ?", "DELETE FROM proyectos_notas WHERE proyecto = ?",
                    "DELETE FROM recuerdos WHERE proyecto = ?"):
            self._m.ejecutar(sql, id)
        self._m.respaldar(ya=True)
        self._cambio()

    # ---------- En cuál se está trabajando ----------

    @property
    def activo(self):
        id = self._m.meta("proyecto")
        return next((p for p in self.lista() if p["id"] == id), None)

    def activar(self, id):
        """None: ninguno."""
        if id:
            self.uno(id)
            self._m.ejecutar("UPDATE proyectos SET usado = ? WHERE id = ?", ahora(), id)
        self._m.meta("proyecto", id or 0)
        self._cambio()

    def de(self, trabajo):
        """El de ese pedido: el que nombra, o el que está activo. None si no es sobre ninguno."""
        if "proyecto" not in trabajo.datos:
            p = self._nombrado(trabajo.pedido) or self.activo
            trabajo.datos["proyecto"] = p["id"] if p else 0
        return next((p for p in self.lista() if p["id"] == trabajo.datos["proyecto"]), None)

    def aparece(self, pedido):
        """Si dice el nombre de alguno, aunque sea una palabra común: alcanza para tener a mano las herramientas de programar."""
        return any(self._dice(p, pedido) for p in self.lista())

    @staticmethod
    def _dice(p, pedido):
        return re.search(rf"(?<!\w){re.escape(normal(p['nombre']))}(?!\w)", normal(pedido))

    def nombrado(self, pedido):
        """El proyecto que nombra, aunque sea con una palabra común, o None. Es para buscar, no para trabajar en él."""
        return self._nombrado(pedido) or next((p for p in self.lista() if self._dice(p, pedido)), None)

    def nombra(self, pedido):
        return bool(self._nombrado(pedido))

    def _nombrado(self, pedido):
        dicho = normal(pedido)
        for p in self.lista():
            nombre = normal(p["nombre"])
            # «web» o «bot» pueden ser cualquier cosa: ahí tiene que decir que habla del proyecto.
            antes = r"\bproyecto (?:de |del |llamado )?" if len(nombre) < 5 or nombre in _PALABRAS_COMUNES else r"(?<!\w)"
            if re.search(f"{antes}{re.escape(nombre)}(?!\\w)", dicho):
                return p
        return None

    def en_contexto(self, trabajo):
        """Lo que hay que tener presente si el pedido es sobre un proyecto."""
        p = self.de(trabajo)
        if not p:
            return []
        base = Path(p["carpeta"])
        if not base.is_dir():
            return [f"Proyecto «{p['nombre']}»: su carpeta {base} ya no está o el disco no está conectado"]
        visto = mirar(base)
        filas = [f"Proyecto «{p['nombre']}» en {base}. {p['descripcion']}".strip()]
        filas += [f"- {t}" for t in (
            "Usa: " + ", ".join(visto["tecnologias"][:10]) if visto["tecnologias"] else "",
            f"Estado: {p['estado']}" if p["estado"] else "",
            f"Protegido, no se modifica: {', '.join(p['protegidos'][:12])}" if p["protegidos"] else "",
            *(f"{n['momento'][:10]}: {n['texto'][:200]}" for n in self.notas(p["id"], 3))) if t]
        return filas

    # ---------- Notas: qué se fue haciendo ----------

    def notas(self, id, limite=50):
        return self._m.filas("SELECT * FROM proyectos_notas WHERE proyecto = ? ORDER BY id DESC LIMIT ?", id, limite)

    def anotar(self, id, texto, tipo="nota"):
        texto = " ".join(texto.split())[:600]
        motivo = dato_sensible(texto)
        if not texto or motivo:
            raise ValueError(f"no lo guardo porque {motivo or 'está vacío'}")
        self._m.ejecutar("INSERT INTO proyectos_notas(proyecto, momento, tipo, texto) VALUES (?, ?, ?, ?)", id, ahora(), tipo, texto)

    def despues(self, trabajo):
        """Al terminar un trabajo que cambió algo del proyecto, queda anotado qué se hizo y cómo salió."""
        id, hechas = trabajo.datos.get("proyecto"), [h for h in trabajo.acciones if h.ok and h.cambia]
        if (trabajo.simulado or not id or not any(h.nombre in ("editar_codigo", "ejecutar_comando") for h in hechas)
                or id not in [p["id"] for p in self.lista()]):
            return
        try:
            como = "" if trabajo.estado == "hecho" else f" ({trabajo.estado})"
            self.anotar(id, f"{trabajo.pedido[:200]}{como}: {'; '.join(h.accion for h in hechas[:6])}", "trabajo")
        except ValueError:
            pass  # tenía algo que no se guarda

    # ---------- Lo que no se toca ----------

    def carpetas(self):
        return {p["nombre"]: Path(p["carpeta"]) for p in self.lista() if Path(p["carpeta"]).is_dir()}

    def de_ruta(self, ruta):
        return next((p for p in self.lista() if _dentro(ruta, Path(p["carpeta"]))), None)

    def cuidar(self, *rutas):
        """Bloqueo si alguna es, está dentro de, o contiene algo protegido."""
        for ruta in rutas:
            for p in self.lista():
                base = Path(p["carpeta"])
                if _dentro(ruta, base):
                    patron = _coincide(ruta.relative_to(base), [*p["protegidos"], *_SIEMPRE])
                    if patron:
                        raise Bloqueo(f"«{ruta.name}» está protegido en el proyecto {p['nombre']}")
                if p["protegidos"] and ruta.is_dir() and (_dentro(ruta, base) or _dentro(base, ruta)):
                    adentro = next(_protegidos(base, p["protegidos"], ruta if _dentro(ruta, base) else base), None)
                    if adentro:
                        raise Bloqueo(f"«{ruta.name}» tiene adentro algo protegido del proyecto {p['nombre']}: {adentro.name}")

    def resguardar(self, p):
        """Antes de un comando: una copia de lo protegido, para poder devolverlo."""
        return Resguardo(Path(p["carpeta"]), p["protegidos"], self._respaldos / "resguardo" / f"{time.time_ns():x}")

    # ---------- Copias de seguridad ----------

    def respaldar(self, id, comprobar=lambda: None, conservar=None):
        """Un zip con todo lo que no se vuelve a generar solo. Devuelve (archivo, cuántos archivos). Se guardan las últimas ocho."""
        p = self.uno(id)
        base, carpeta = Path(p["carpeta"]), self._respaldos / str(id)
        elegidos, total = [], 0
        for ruta in archivos(base):
            total += ruta.stat().st_size
            elegidos.append(ruta)
            if total > _RESPALDO or len(elegidos) > 200_000:
                raise ValueError("ese proyecto es demasiado grande para copiarlo entero")
        if shutil.disk_usage(self._respaldos.parent).free < total + 2**30:
            raise ValueError("no hay lugar en el disco para la copia")
        carpeta.mkdir(parents=True, exist_ok=True)
        while (final := carpeta / f"{datetime.now():%Y-%m-%d %H.%M.%S}.zip").exists():
            time.sleep(0.2)  # dos en el mismo segundo, por ejemplo al restaurar una recién hecha
        parcial = final.with_suffix(".parcial")
        try:
            with zipfile.ZipFile(parcial, "w", zipfile.ZIP_DEFLATED, compresslevel=3, strict_timestamps=False) as z:
                for n, ruta in enumerate(elegidos):
                    if n % 50 == 0:
                        comprobar()
                    z.write(ruta, ruta.relative_to(base))
            with zipfile.ZipFile(parcial) as z:
                if len(z.namelist()) != len(elegidos) or z.testzip():
                    raise OSError("la copia no quedó bien")
            parcial.replace(final)
        finally:
            parcial.unlink(missing_ok=True)
        for vieja in sorted(carpeta.glob("*.zip"))[:-8]:
            if vieja != conservar:
                vieja.unlink()
        return final, len(elegidos)

    def respaldos(self, id):
        return [{"archivo": z.name, "mb": round(z.stat().st_size / 2**20, 1)}
                for z in sorted((self._respaldos / str(id)).glob("*.zip"), reverse=True)]

    def restaurar(self, id, archivo):
        """Pone los archivos como estaban en esa copia. Antes copia cómo están ahora; lo que sobre no se borra."""
        base, copia = Path(self.uno(id)["carpeta"]), self._respaldos / str(id) / Path(archivo).name
        if not copia.is_file():
            raise ValueError("esa copia ya no está")
        with zipfile.ZipFile(copia) as z:
            if any(not _dentro((base / n).resolve(), base) for n in z.namelist()):
                raise ValueError("esa copia no es de este proyecto")
            if z.testzip():
                raise ValueError("esa copia está dañada")
            ahora_asi, _ = self.respaldar(id, conservar=copia)
            z.extractall(base)
            return len(z.namelist()), ahora_asi.name


class Resguardo:
    """Lo protegido de un proyecto antes de un comando que podría cambiarlo sin querer."""

    def __init__(self, base, patrones, carpeta):
        self._base, self._patrones, self._carpeta = base, patrones, carpeta
        self._antes, lugar = {}, _MAXIMO
        for ruta in _protegidos(base, patrones) if patrones else ():
            if not ruta.is_file():
                continue
            s, copia = ruta.stat(), None
            if s.st_size <= lugar:
                lugar -= s.st_size
                copia = carpeta / str(len(self._antes))
                carpeta.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ruta, copia)
            self._antes[ruta] = (s.st_size, s.st_mtime_ns, copia)

    def revisar(self):
        """Devuelve lo que el comando haya cambiado a como estaba. (repuestos, los que no se pudo)."""
        repuestos, perdidos = [], []
        for ruta, (largo, momento, copia) in self._antes.items():
            s = ruta.stat() if ruta.is_file() else None
            if s and (s.st_size, s.st_mtime_ns) == (largo, momento):
                continue
            if s and copia and ruta.read_bytes() == copia.read_bytes():
                continue
            if copia:
                ruta.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(copia, ruta)
            (repuestos if copia else perdidos).append(str(ruta.relative_to(self._base)))
        shutil.rmtree(self._carpeta, ignore_errors=True)
        return repuestos, perdidos


# ---------- Rutas protegidas ----------

def _dentro(ruta, base):
    return ruta == base or base in ruta.parents


def _patron(texto):
    """«src\\nucleo\\» y «src/nucleo/**» son lo mismo: la carpeta con todo lo de adentro."""
    limpio = re.sub(r"(/\*\*?)+$", "", texto.strip().replace("\\", "/").strip("/ "))
    if ":" in limpio or ".." in limpio.split("/"):
        raise ValueError("escribe lo protegido como se ve dentro del proyecto, por ejemplo src/nucleo o config.json")
    return limpio[:200] if limpio not in ("", ".") else "*" if texto.strip() in ("*", "**", ".") else ""


def _coincide(relativa, patrones):
    """El patrón que protege esa ruta, o None. Lo que está dentro de algo protegido también lo está."""
    partes = [x.lower() for x in relativa.parts]
    for patron in patrones:
        bajo = patron.lower()
        for n, nombre in enumerate(partes, 1):
            if fnmatch.fnmatchcase("/".join(partes[:n]) if "/" in bajo else nombre, bajo):
                return patron
    return None


def _protegidos(base, patrones, desde=None):
    """Lo que hay protegido, archivos y carpetas, a partir de esa carpeta."""
    for raiz, dirs, nombres in os.walk(desde or base):
        dirs[:] = [d for d in dirs if d.lower() not in GENERADAS]
        for n in dirs + nombres:
            ruta = Path(raiz, n)
            if _coincide(ruta.relative_to(base), patrones):
                yield ruta


# ---------- Qué es cada proyecto ----------

def archivos(base):
    """Los archivos propios del proyecto, sin lo que se genera solo."""
    for raiz, dirs, nombres in os.walk(base):
        dirs[:] = sorted(d for d in dirs if d.lower() not in GENERADAS and not Path(raiz, d).is_junction())
        for n in sorted(nombres):
            yield Path(raiz, n)


def estructura(base, maximo=60):
    """Dos niveles de carpetas, con cuántos archivos tiene cada una."""
    cuenta, sueltos, limite = {}, [], time.monotonic() + 3
    for ruta in archivos(base):
        partes = ruta.relative_to(base).parts
        if len(partes) == 1:
            sueltos.append(partes[0])
        for n in range(1, min(3, len(partes))):
            tipos = cuenta.setdefault(partes[:n], {})
            tipos[ruta.suffix.lower() or "sin extensión"] = tipos.get(ruta.suffix.lower() or "sin extensión", 0) + 1
        if time.monotonic() > limite:
            break
    filas = []
    for partes in sorted(cuenta):
        tipos = sorted(cuenta[partes].items(), key=lambda x: -x[1])
        filas.append(f"{'  ' * (len(partes) - 1)}{partes[-1]}/ ({sum(n for _, n in tipos)}: {', '.join(f'{n} {t}' for t, n in tipos[:3])})")
    return "\n".join(filas[:maximo] + ["…"] * (len(filas) > maximo) + [", ".join(sueltos[:30])])


def mirar(base):
    """Qué usa, qué versión es y con qué comandos se maneja, según sus propios archivos. No ejecuta nada."""
    visto = {"version": "", "tecnologias": [], "comandos": [], "rama": ""}
    for revisar in (_de_node, _de_python, _de_dotnet, _de_otros, _de_git):
        try:
            revisar(base, visto)
        except (OSError, ValueError, KeyError, AttributeError, TypeError, ElementTree.ParseError):
            continue  # ese archivo está a medio escribir: lo demás sirve igual
    return visto


def _texto(p):
    return p.read_text("utf-8-sig", "replace") if p.is_file() and p.stat().st_size < 2**20 else ""


def _de_node(base, v):
    crudo = _texto(base / "package.json")
    if not crudo:
        return
    d = json.loads(crudo)
    v["version"] = v["version"] or str(d.get("version") or "")
    v["tecnologias"].append("Node.js")
    usa = {**(d.get("dependencies") or {}), **(d.get("devDependencies") or {})}
    v["tecnologias"] += [f"{n} {str(ver).lstrip('^~')}" for n, ver in list(usa.items())[:12]]
    gestor = next((g for g, a in (("pnpm", "pnpm-lock.yaml"), ("yarn", "yarn.lock"), ("bun", "bun.lock")) if (base / a).exists()), "npm")
    for n in list(d.get("scripts") or {})[:12]:
        v["comandos"].append(f"{gestor} {n}" if n in ("test", "start") else f"{gestor} run {n}")


def _de_python(base, v):
    pyproject = _texto(base / "pyproject.toml")
    d = (tomllib.loads(pyproject).get("project") or {}) if pyproject else {}
    usa = list(d.get("dependencies") or []) or [l.split("#")[0].strip() for l in _texto(base / "requirements.txt").splitlines()]
    carpeta = next((n for n in ("tests", "test") if (base / n).is_dir()), "")
    if not pyproject and not any(usa) and not next(base.glob("*.py"), None):
        return
    v["version"] = v["version"] or str(d.get("version") or "")
    v["tecnologias"] += ["Python " + d["requires-python"] if d.get("requires-python") else "Python", *[x for x in usa if x][:12]]
    if carpeta or next(base.glob("test_*.py"), None):
        suelta = carpeta and not (base / carpeta / "__init__.py").exists()  # si no, unittest no entra solo en esa carpeta
        v["comandos"].append("python -m pytest" if "pytest" in " ".join(usa) + pyproject else
                             f"python -m unittest discover -s {carpeta}" if suelta else "python -m unittest")


def _de_dotnet(base, v):
    proyecto = next((p for patron in ("*.csproj", "*/*.csproj", "src/*/*.csproj") for p in base.glob(patron)), None)
    if not proyecto:
        return
    arbol = ElementTree.fromstring(_texto(proyecto))
    marco = arbol.findtext(".//TargetFramework") or arbol.findtext(".//TargetFrameworks") or ""
    v["version"] = v["version"] or arbol.findtext(".//Version") or ""
    v["tecnologias"] += [f".NET {marco}".strip()] + [f"{x.get('Include')} {x.get('Version') or ''}".strip()
                                                    for x in arbol.iter("PackageReference")][:12]
    v["comandos"] += ["dotnet build", "dotnet test", "dotnet run"]


def _de_otros(base, v):
    cargo = _texto(base / "Cargo.toml")
    if cargo:
        d = tomllib.loads(cargo).get("package") or {}
        v["version"] = v["version"] or str(d.get("version") or "")
        v["tecnologias"].append("Rust")
        v["comandos"] += ["cargo build", "cargo test"]
    if (base / "go.mod").is_file():
        m = re.search(r"(?m)^go (\S+)", _texto(base / "go.mod"))
        v["tecnologias"].append(f"Go {m[1]}" if m else "Go")
        v["comandos"] += ["go build ./...", "go test ./..."]
    if (base / "gradlew.bat").is_file():
        v["tecnologias"].append("Gradle")
        v["comandos"].append("gradlew build")
    if (base / "pom.xml").is_file():
        v["tecnologias"].append("Maven")
        v["comandos"].append("mvn package")
    if (base / "Dockerfile").is_file():
        v["tecnologias"].append("Docker")


def _de_git(base, v):
    m = re.match(r"ref: refs/heads/(\S+)", _texto(base / ".git/HEAD"))
    v["rama"] = m[1] if m else ""
