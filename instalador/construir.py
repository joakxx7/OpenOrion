"""Arma ORION.exe y su instalador, ORION-Setup.exe. Solo hace falta para cambiar ORION: quien lo instala no necesita nada de esto.

    python instalador/construir.py --salida CARPETA --inno CARPETA_DE_INNO_SETUP

Pide Python 3.14 de 64 bits con lo de requisitos.txt, e Inno Setup 7. En GitHub lo corre .github/workflows/armar.yml. Trabaja en una carpeta temporal: del
proyecto solo lee. Antes de armar el instalador comprueba el programa ya empaquetado, sin nada de Python a mano.
"""

import argparse
import configparser
import getpass
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ORION = AQUI.parent
sys.path.insert(0, str(ORION))
from taller_hijo import MODULOS  # noqa: E402

SISTEMA = Path(os.environ["SystemRoot"]) / "System32"
# De Microsoft: las necesita el oído local, y una PC recién instalada no las trae.
BIBLIOTECAS = ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "vcomp140.dll")
_NO_VIENEN_CON_WINDOWS = re.compile(r"(msvcp|msvcr|vcruntime|vcomp|concrt|mfc|vccorlib|d3dx)\d+", re.IGNORECASE)


def correr(orden, **datos):
    """Con prioridad baja: que se pueda seguir usando la PC mientras tanto."""
    r = subprocess.run([str(x) for x in orden], capture_output=True, encoding="utf-8", errors="replace",
                       creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW, **datos)
    if r.returncode:
        raise SystemExit(f"Falló {Path(orden[0]).name} (código {r.returncode}):\n{(r.stdout + r.stderr)[-4000:]}")
    return r.stdout + r.stderr


def notas(version):
    """Lo que dice NOVEDADES.md de esa versión."""
    partes = re.split(r"^## +", (ORION / "NOVEDADES.md").read_text(encoding="utf-8"), flags=re.MULTILINE)
    suya = next((p for p in partes if p.startswith(version)), None)
    if not suya:
        raise SystemExit(f"Falta contar en NOVEDADES.md qué trae la versión {version}")
    return suya.partition("\n")[2].strip()


def empaquetar(trabajo, version):
    import comtypes.client
    comtypes.client.GetModule("UIAutomationCore.dll")  # que comtypes las escriba: así viajan adentro
    comtypes.client.CreateObject("SAPI.SpVoice")
    import comtypes.gen
    generados = [f"comtypes.gen.{p.stem}" for p in Path(comtypes.gen.__path__[0]).glob("*.py") if p.stem != "__init__"]

    numeros = tuple(map(int, (version + ".0.0").split(".")[:4]))
    ficha = trabajo / "ficha.txt"
    ficha.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numeros}, prodvers={numeros}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('0C0A04B0', [StringStruct('FileDescription', 'ORION'), StringStruct('FileVersion', '{version}'),
    StringStruct('InternalName', 'ORION'), StringStruct('OriginalFilename', 'ORION.exe'), StringStruct('ProductName', 'ORION'),
    StringStruct('ProductVersion', '{version}')])]), VarFileInfo([VarStruct('Translation', [3082, 1200])])])
""", encoding="utf-8")

    # Su propio código, para que pueda mirarlo cuando busca cómo mejorar.
    codigo = trabajo / "codigo"
    shutil.rmtree(codigo, ignore_errors=True)
    shutil.copytree(ORION, codigo, ignore=lambda d, nombres: [n for n in nombres if n in ("pruebas", "instalador", "__pycache__") or
                                                              not (Path(d) / n).is_dir() and not n.endswith(".py")])

    def datos(de, a="."):
        return ["--add-data", f"{de}{os.pathsep}{a}"]
    correr([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--noupx", "--log-level", "ERROR", "--name", "ORION",
            "--icon", ORION / "icono.ico", "--version-file", ficha,
            *datos(ORION / "ventana", "ventana"), *datos(ORION / "textos", "textos"), *datos(ORION / "extensiones_de_ejemplo", "extensiones_de_ejemplo"),
            *datos(codigo, "codigo"), *datos(ORION / "laboratorio" / "imagenes", "laboratorio/imagenes"), *datos(ORION / "config.json"), *datos(ORION / "entrenador.json"), *datos(ORION / "conectores.json"), *datos(ORION / "biblioteca.db"), *datos(ORION / "icono.ico"),
            *(x for b in BIBLIOTECAS for x in datos(SISTEMA / b, "bibliotecas")),
            *(x for m in (*generados, *MODULOS, "_strptime") for x in ("--hidden-import", m)), "--copy-metadata", "anthropic", "--copy-metadata", "comtypes",
            "--exclude-module", "tkinter", "--exclude-module", "PyInstaller", "--exclude-module", "setuptools", "--exclude-module", "pip",
            "--distpath", trabajo / "programa", "--workpath", trabajo / "armado", "--specpath", trabajo, ORION / "principal.py"], cwd=trabajo)
    return trabajo / "programa" / "ORION"


def revisar(programa):
    """Que no dependa de nada que le falte a una PC recién formateada, y que no lleve nada de quien lo armó."""
    import pefile
    archivos = [p for p in programa.rglob("*") if p.is_file()]
    propios = {p.name.lower() for p in archivos}
    for p in archivos:
        if p.suffix.lower() not in (".exe", ".dll", ".pyd"):
            continue
        pe = pefile.PE(p, fast_load=True)
        pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"], pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
        usa = {e.dll.decode().lower() for x in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT") for e in getattr(pe, x, [])}
        pe.close()
        faltan = {d for d in usa - propios if not d.startswith(("api-ms-", "ext-ms-")) and (_NO_VIENEN_CON_WINDOWS.match(d) or not (SISTEMA / d).is_file())}
        if faltan:
            raise SystemExit(f"{p.name} necesita algo que no va incluido: {', '.join(sorted(faltan))}")
    # «runneradmin» es el usuario de las máquinas de GitHub: lo nombran también las bibliotecas que otros arman ahí.
    privados = {x for x in (getpass.getuser(), Path.home().name) if len(x) > 3 and x.lower() != "runneradmin"}
    for p in archivos:
        crudo = p.read_bytes().lower()
        for x in privados:
            if x.lower().encode() in crudo or x.lower().encode("utf-16-le") in crudo:
                raise SystemExit(f"{p.relative_to(programa)} nombra a quien lo armó ({x}): no puede ir en un instalador")
    return len(archivos), sum(p.stat().st_size for p in archivos)


def probar(programa, trabajo):
    """El programa ya empaquetado, sin Python a mano y con una carpeta de datos vacía."""
    casa = trabajo / "casa"
    shutil.rmtree(casa, ignore_errors=True)
    casa.mkdir()
    entorno = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "ORION", "VIRTUAL"))}
    entorno |= {"PATH": f"{SISTEMA};{SISTEMA.parent}", "ORION_HOME": str(casa)}

    def lanzar(*que):
        r = subprocess.run([programa / "ORION.exe", *que], env=entorno, cwd=casa, timeout=120)
        if r.returncode:
            log = casa / "errores.log"
            raise SystemExit(f"ORION.exe {que[0]} terminó con {r.returncode}:\n{log.read_text(encoding='utf-8')[-3000:] if log.exists() else ''}")
    lanzar("--comprobar")
    lanzar("--mirar", str(casa / "pc.ini"))
    pc = configparser.ConfigParser(interpolation=None)
    pc.read(casa / "pc.ini", encoding="utf-16")
    if pc["pc"]["problema"]:
        raise SystemExit(f"ORION.exe --mirar: {pc['pc']['problema']}")
    return pc


def buscar_inno(carpeta):
    lugares = [carpeta] if carpeta else [Path(os.environ.get(b, "")) / r for b in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)")
                                         for r in ("Programs/Inno Setup 7", "Inno Setup 7")]
    for lugar in lugares:
        if (Path(lugar) / "ISCC.exe").is_file():
            return Path(lugar) / "ISCC.exe"
    raise SystemExit("No encuentro Inno Setup 7. Se descarga gratis de jrsoftware.org; si ya lo tienes, indica su carpeta con --inno")


def main():
    from ajustes import VERSION
    p = argparse.ArgumentParser()
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--trabajo", type=Path, default=Path(tempfile.gettempdir()) / "orion-armado")
    p.add_argument("--inno", type=Path)
    p.add_argument("--prueba", action="store_true", help="se instala como «ORION de prueba», aparte del verdadero")
    p.add_argument("--reusar", action="store_true", help="no vuelve a empaquetar el programa: solo arma el instalador")
    a = p.parse_args()
    if sys.version_info[:2] != (3, 14) or sys.maxsize < 2**32:
        raise SystemExit("Hace falta Python 3.14 de 64 bits")
    iscc, que_trae = buscar_inno(a.inno), notas(VERSION)
    a.trabajo.mkdir(parents=True, exist_ok=True)
    programa = a.trabajo / "programa" / "ORION"
    if not a.reusar:
        programa = empaquetar(a.trabajo, VERSION)
    cuantos, bytes = revisar(programa)
    print(f"Programa: {cuantos} archivos, {bytes / 2**20:.0f} MB", flush=True)
    pc = probar(programa, a.trabajo)
    print("Empaquetado y probado:", *(pc["pc"][f"linea{n}"] for n in range(1, 5)), sep="\n  ", flush=True)

    (a.trabajo / "novedades.txt").write_text(que_trae, encoding="utf-8-sig")
    a.salida.mkdir(parents=True, exist_ok=True)
    correr([iscc, "/Qp", f"/O{a.salida}", f"/DVersion={VERSION}", f"/DPrograma={programa}", f"/DNovedades={a.trabajo / 'novedades.txt'}",
            *(["/DPrueba"] if a.prueba else []), AQUI / "orion.iss"])
    instalador = a.salida / "ORION-Setup.exe"
    with open(instalador, "rb") as f:
        huella = hashlib.file_digest(f, "sha256").hexdigest()
    # Para publicar una versión: subir los dos archivos y completar la dirección. ORION la busca en Ajustes → Versión y actualizaciones.
    (a.salida / "version.json").write_text(json.dumps({"version": VERSION, "url": "https://", "sha256": huella, "notas": que_trae},
                                                      ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Instalador: {instalador} ({instalador.stat().st_size / 2**20:.0f} MB)\nsha256 {huella}")


if __name__ == "__main__":
    main()
