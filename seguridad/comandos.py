"""Qué comandos se pueden ejecutar en la carpeta de un proyecto. Lo que no está acá, no corre.

No hay una consola de por medio: se abre el programa directamente, con sus argumentos ya separados. Por eso un «&&» o
un «>» no harían nada, y se rechazan para que quede claro. Esto revisa el comando; pedir permiso es aparte.
"""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from seguridad.permisos import Bloqueo


@dataclass(frozen=True)
class Orden:
    texto: str        # como se muestra y como se recuerda
    completa: tuple   # el programa y sus argumentos
    categoria: str    # de permiso


def _p(nunca="", **grupos):
    """Los subcomandos de un programa según lo que hacen, y las opciones que no se aceptan."""
    return {"nunca": nunca.split(), **{s: g for g, suyos in grupos.items() for s in suyos.split()}}


_PAQUETES = dict(
    leer="ls list outdated view why --version -v",
    comandos="run run-script test t start stop restart build dev lint pack preview",
    instalar="install i ci add update upgrade uninstall remove rm link dedupe prune exec x dlx create init audit",
    comunicacion="publish unpublish deprecate login logout adduser token owner access star",
    nunca="--script-shell --shell --node-options --prefix -C --dir --cwd --userconfig --globalconfig")
_PROGRAMAS = {
    "git": _p(leer="status log diff show blame shortlog describe rev-parse ls-files --version",
              comandos="add commit branch switch merge stash tag fetch pull clone init remote mv cherry-pick revert checkout",
              borrar="reset clean restore rm rebase", comunicacion="push",
              nunca="-c --config-env --exec-path -C --git-dir --work-tree --namespace --upload-pack --receive-pack --exec "
                    "--ext-diff -O --open-files-in-pager --output"),
    "npm": _p(**_PAQUETES), "pnpm": _p(**_PAQUETES), "yarn": _p(**_PAQUETES), "bun": _p(**_PAQUETES),
    "pip": _p(leer="list show freeze check --version", instalar="install uninstall download wheel"),
    "dotnet": _p(leer="--version --info --list-sdks --list-runtimes", comandos="build run test clean format restore publish new sln",
                 instalar="add remove tool workload", comunicacion="nuget"),
    "cargo": _p(leer="--version tree metadata", comandos="build run test check clippy fmt clean bench doc",
                instalar="install add update remove uninstall", comunicacion="publish login owner yank", nunca="--config"),
    "go": _p(leer="version list", comandos="build run test fmt vet mod generate clean", instalar="get install",
             nunca="-exec -toolexec -vettool -ldflags -overlay -C"),
    "composer": _p(leer="show --version", comandos="run-script dump-autoload validate", instalar="install update require remove",
                   nunca="-d --working-dir"),
    "flutter": _p(leer="--version doctor devices", comandos="build run test analyze clean create", instalar="pub upgrade"),
}
# Los que hacen una sola cosa: compilar, probar o revisar el proyecto.
_SUELTOS = {
    "gradlew": [], "gradle": [], "mvnw": [], "mvn": [], "make": ["--eval", "-E", "-C"], "cmake": ["-E", "-P"], "ninja": ["-C"],
    "msbuild": [], "tsc": [], "vite": [], "eslint": [], "prettier": [], "jest": [], "vitest": [], "pytest": [], "ruff": [],
    "black": [], "mypy": [], "flake8": [], "javac": [], "rustc": []}
_MODULOS = set("pytest unittest compileall venv build black ruff mypy flake8 pylint isort coverage tox nox http.server json.tool "
               "django flask uvicorn streamlit PyInstaller".split())
_PUBLICAR = re.compile(r"\b(deploy|publish|release|upload|publicar|subir)")
_CON_TAREAS = {"npm", "pnpm", "yarn", "bun", "composer", "gradle", "gradlew", "mvn", "mvnw", "make"}  # corren lo que diga el proyecto
_SEGURO = re.compile(r"[\w\-./\\:=@,+~ ]*")   # lo único que se le pasa a un .cmd: el resto lo interpretaría la consola
_CON_BARRAS = {"msbuild", "dotnet"}           # aceptan opciones como /p:Configuration=Release


def _partir(texto):
    """Separa el comando como una consola, pero sin sus operadores."""
    piezas, actual, comilla, algo = [], "", "", False
    for c in texto.strip():
        if comilla:
            if c == comilla:
                comilla = ""
            else:
                actual += c
        elif c in "\"'":
            comilla, algo = c, True
        elif c in "\r\n|&;<>`^":
            raise ValueError("de a un comando, sin unirlo a otro ni guardar su salida: aquí no hay una consola")
        elif c == " " or c == "\t":
            if actual or algo:
                piezas.append(actual)
            actual, algo = "", False
        else:
            actual += c
    if comilla:
        raise ValueError("falta cerrar una comilla")
    if actual or algo:
        piezas.append(actual)
    if not piezas:
        raise ValueError("falta el comando")
    if any(re.search(r"\$[({\w]|%\w+%", x) for x in piezas):
        raise ValueError("no uso variables de la consola: escribe el valor")
    return piezas


def _con_comillas(x):
    return f'"{x}"' if not x or " " in x else x


def _prohibida(arg, malas):
    """La opción que no se acepta, también si viene abreviada o con su valor pegado."""
    nombre = arg.split("=")[0]
    for mala in malas:
        if nombre == mala or (mala.startswith("--") and len(nombre) > 4 and mala.startswith(nombre)):
            return mala
        if re.fullmatch(r"-[A-Z]", mala) and arg.startswith(mala):  # -C..\otra
            return mala
    return None


_POR_LA_CONSOLA = ". Si hace falta, córrelo con consola: ahí se le muestra entero al usuario y él decide"


def _no_sale(args, donde, base, con_barras):
    """Ningún argumento puede señalar algo de afuera de la carpeta del proyecto."""
    for arg in args:
        for x in {arg, arg.partition("=")[2], arg.partition(":")[2] if arg.startswith("/") else ""}:
            suelta = x.startswith("/") and not (con_barras and re.fullmatch(r"/[A-Za-z]+(:.*)?", x))
            if x.startswith(("\\\\", "//")):
                raise Bloqueo("Un comando de un proyecto no usa carpetas de red" + _POR_LA_CONSOLA)
            if re.match(r"[A-Za-z]:|~", x) or suelta or ".." in re.split(r"[\\/]", x):
                ruta = (donde / x).resolve()
                if ruta != base and base not in ruta.parents:
                    raise Bloqueo(f"«{x[:80]}» está fuera de la carpeta del proyecto" + _POR_LA_CONSOLA)


# ---------- Los que tienen sus vueltas ----------

def _git(args, donde):
    orden, resto = args[0], args[1:]
    opciones = {x for x in resto if x.startswith("-")}
    if orden == "branch" and opciones & {"-d", "-D", "--delete"} or orden == "stash" and set(resto) & {"drop", "clear"}:
        return "borrar"
    if orden == "tag" and opciones & {"-d", "--delete"} or orden in ("remote",) and set(resto) & {"remove", "rm"}:
        return "borrar"
    if orden == "switch" and opciones & {"-f", "--force", "--discard-changes"}:
        return "borrar"
    # «git checkout archivo» descarta lo que se le había cambiado.
    if orden == "checkout" and (opciones & {"-f", "--force", "--"} or any((donde / x).exists() for x in resto)):
        return "borrar"
    if orden in ("branch", "tag", "remote", "stash") and set(resto) <= {"-v", "-vv", "-a", "-r", "-l", "--list", "list"} and (
            resto or orden != "stash"):
        return "leer"
    return None


def _python(args, donde):
    """Un archivo del proyecto o un módulo conocido. Nunca código suelto: ese no lo pudo revisar nadie."""
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--version", "-V"):
            return "leer"
        if a in ("-W", "-X"):
            i += 2
            continue
        if not a.startswith("-"):
            if not (donde / a).is_file():
                raise ValueError(f"no existe {a} en el proyecto")
            return "comandos"
        letras = "" if a.startswith("--") else a[1:]
        if a == "-" or "c" in letras.split("m")[0] or "i" in letras.split("m")[0]:
            raise Bloqueo("No ejecuto código suelto: escríbelo en un archivo del proyecto, así se puede revisar")
        if "m" in letras:
            modulo = letras.partition("m")[2] or (args[i + 1] if i + 1 < len(args) else "")
            resto = args[i + (1 if letras.partition("m")[2] else 2):]
            if modulo == "pip":
                return _categoria("pip", resto, donde)
            raiz = donde / modulo.split(".")[0]
            if modulo not in _MODULOS and not raiz.is_dir() and not raiz.with_suffix(".py").is_file():
                raise ValueError(f"no conozco el módulo {modulo or 'que falta'}, ni está en el proyecto")
            return "comandos"
        i += 1
    raise ValueError("falta qué archivo de Python correr")


def _node(args, donde):
    for a in args:
        if a in ("--version", "-v"):
            return "leer"
        if not a.startswith("-"):
            if not (donde / a).is_file():
                raise ValueError(f"no existe {a} en el proyecto")
            return "comandos"
        if a not in ("--check", "-c", "--test", "--watch", "--enable-source-maps", "--no-warnings"):
            raise Bloqueo(f"No uso node con {a.split('=')[0]}: podría correr código que nadie revisó")
        if a == "--test":
            return "comandos"
    raise ValueError("falta qué archivo de node correr")


def _categoria(programa, args, donde):
    if programa in ("python", "py"):
        return _python(args, donde)
    if programa == "node":
        return _node(args, donde)
    if programa == "npx":
        return "instalar"  # puede bajar un paquete y ejecutarlo
    if programa in _SUELTOS:
        malas = _SUELTOS[programa]
    elif programa in _PROGRAMAS:
        malas = _PROGRAMAS[programa]["nunca"]
    else:
        conocidos = ", ".join(sorted([*_PROGRAMAS, "node", "python"]))
        raise Bloqueo(f"No ejecuto «{programa[:40]}». En un proyecto puedo usar {conocidos} y herramientas para compilar y probar" + _POR_LA_CONSOLA)
    for a in args:
        mala = _prohibida(a, malas)
        if mala:
            raise Bloqueo(f"No uso {programa} con {mala}: podría ejecutar otra cosa o salir del proyecto" + _POR_LA_CONSOLA)
    if programa in _CON_TAREAS and _PUBLICAR.search(" ".join(args).lower()):
        return "comunicacion"
    if programa in _SUELTOS:
        return "comandos"
    if not args:
        if programa == "yarn":
            return "instalar"
        raise ValueError(f"falta qué hacer con {programa}")
    categoria = _PROGRAMAS[programa].get(args[0])
    if categoria is None or args[0] == "nunca":
        raise ValueError(f"no conozco «{programa} {args[0][:40]}»")
    return (programa == "git" and _git(args, donde)) or categoria


# ---------- Dónde está cada programa ----------

def _donde(programa, base):
    """El programa del proyecto si trae el suyo; si no, el instalado en la PC. None si no está. base puede ser None."""
    propios = {"gradlew": ["gradlew.bat"], "mvnw": ["mvnw.cmd"]}.get(programa, [f"node_modules/.bin/{programa}.cmd"])
    if programa in ("python", "py", "pytest", "pip", "ruff", "black", "mypy", "flake8"):
        exe = "python" if programa == "py" else programa
        propios += [f"{v}/Scripts/{exe}.exe" for v in (".venv", "venv", "env")]
    for x in propios if base else ():
        if (base / x).is_file():
            return base / x
    for carpeta in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(carpeta.strip('"'))
        # Lo que esté en la carpeta del proyecto no puede hacerse pasar por un programa de la PC.
        if not p.is_absolute() or base and (p == base or base in p.parents):
            continue
        for extension in (".exe", ".cmd", ".bat"):
            if (p / (programa + extension)).is_file():
                return p / (programa + extension)
    return None


def esta(programa, base=None):
    return _donde(programa, base)


def revisar(texto, donde, base):
    """La Orden lista para ejecutar. Bloqueo: nunca se hace. ValueError: está mal escrito o falta algo."""
    programa, *args = _partir(texto)
    nombre = re.sub(r"\.(exe|cmd|bat)$", "", programa.lower().replace("./", "").replace(".\\", ""))
    if re.search(r"[\\/:]", nombre):
        raise Bloqueo("Di el programa por su nombre, no por su ruta")
    if nombre == "pip3":
        nombre = "pip"
    if nombre == "python3":
        nombre = "python"
    categoria = _categoria(nombre, args, donde)
    _no_sale(args, donde, base, nombre in _CON_BARRAS)
    exe = _donde(nombre, base)
    if exe is None:
        raise FileNotFoundError(f"{nombre} no está instalado en esta PC")
    completa = [str(exe), *args]
    if exe.suffix.lower() != ".exe":
        malo = next((a for a in args if not _SEGURO.fullmatch(a)), None)
        if malo is not None:
            raise Bloqueo(f"«{malo[:60]}» tiene signos que la consola de Windows interpretaría por su cuenta")
        cli = exe.parent / "node_modules/npm/bin" / f"{nombre}-cli.js"
        if nombre in ("npm", "npx") and cli.is_file() and (exe.parent / "node.exe").is_file():
            completa = [str(exe.parent / "node.exe"), str(cli), *args]  # sin pasar por la consola
    if nombre == "git":
        # La configuración que traiga el proyecto no puede hacer que «mirar» ejecute otro programa.
        completa[1:1] = ["--no-pager", "-c", "core.fsmonitor=false"]
        if args[0] in ("diff", "log", "show"):
            completa += ["--no-ext-diff", "--no-textconv"] if "--" not in args else []
    return Orden(" ".join([nombre, *map(_con_comillas, args)]), tuple(completa), categoria)
