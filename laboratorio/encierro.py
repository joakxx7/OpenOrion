"""El encierro del laboratorio: lo que se ensaya no puede tocar nada de afuera de su carpeta.

Es una segunda barrera, por si alguna herramienta se saltea al Windows simulado. Usa el gancho de auditoría de Python, que
avisa antes de cada escritura, programa que se abre o conexión, y que no se puede sacar una vez puesto: por eso el
laboratorio corre siempre en un proceso aparte.
"""

import os
import sys
import tempfile

from windows import carpetas

NOMBRES = ("Escritorio", "Documentos", "Descargas", "Imágenes", "Música", "Videos")
_ESTA_PC = {None, "", "localhost", "127.0.0.1", "::1"}
_ESCRIBEN = {  # suceso: cuáles de sus datos son rutas que cambiarían
    "os.remove": (0,), "os.rmdir": (0,), "os.mkdir": (0,), "os.truncate": (0,), "os.utime": (0,), "os.chmod": (0,), "os.rename": (0, 1),
    "os.link": (0, 1), "os.symlink": (1,), "shutil.rmtree": (0,), "shutil.move": (0, 1), "shutil.copyfile": (1,), "shutil.copymode": (1,),
    "shutil.copystat": (1,), "shutil.copytree": (1,), "shutil.make_archive": (0,), "shutil.unpack_archive": (1,), "sqlite3.connect": (0,)}
_NUNCA = {"os.system", "os.startfile", "os.startfile/2", "os.exec", "os.spawn", "webbrowser.open", "winreg.CreateKey", "winreg.SetValue",
          "winreg.DeleteKey", "winreg.DeleteValue", "winreg.LoadKey", "socket.sendto"}
_reservada = carpetas.reservada


class Encerrado(PermissionError):
    """Algo del laboratorio quiso salir de su carpeta."""


def poner(cambios):
    """Reemplaza funciones: [(dónde, {nombre: nueva})]. Devuelve cómo dejar todo igual que antes."""
    antes = [(lugar, {n: getattr(lugar, n) for n in nuevas}) for lugar, nuevas in cambios]
    for lugar, nuevas in cambios:
        for nombre, valor in nuevas.items():
            setattr(lugar, nombre, valor)
    return antes


def carpetas_propias(raiz):
    """Un Escritorio, unos Documentos y demás, nuevos y vacíos dentro de raiz. Devuelve {nombre: ruta} y qué reemplazar para usarlos."""
    raiz = raiz.resolve()
    propias = {n: raiz / n for n in NOMBRES}
    for p in propias.values():
        p.mkdir(parents=True, exist_ok=True)
    return propias, [(carpetas, {
        "personales": lambda: dict(propias),
        # Dónde esté el laboratorio no importa: cuenta lo que hay adentro.
        "reservada": lambda ruta: _reservada(ruta.relative_to(raiz) if ruta.is_relative_to(raiz) else ruta)})]


def encerrar(raiz, programas=()):
    """Desde acá y hasta que termine el proceso, solo se escribe dentro de raiz, no se sale de esta PC y no se abre nada más que esos programas."""
    raiz = raiz.resolve()
    adentro = os.path.normcase(str(raiz)) + os.sep
    permitidos = tuple(os.path.normcase(str(p)) for p in programas)
    tempfile.tempdir = str(raiz / "temporal")
    os.makedirs(tempfile.tempdir, exist_ok=True)
    sys.dont_write_bytecode = True

    def afuera(ruta):
        if isinstance(ruta, int) or ruta in ("", ":memory:") or os.fsdecode(ruta).lower() == os.devnull:
            return False
        return not (os.path.normcase(os.path.realpath(os.fsdecode(ruta))) + os.sep).startswith(adentro)

    def vigilar(suceso, datos):
        if suceso == "open":
            ruta, modo, marcas = datos
            escribe = set(modo) & set("wax+") if modo else marcas & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            if escribe and afuera(ruta):
                raise Encerrado(f"en el laboratorio no se escribe afuera: {ruta}")
        elif suceso in _ESCRIBEN:
            for n in _ESCRIBEN[suceso]:
                if afuera(datos[n]):
                    raise Encerrado(f"en el laboratorio no se cambia nada de afuera: {datos[n]}")
        elif suceso == "subprocess.Popen":
            orden = os.path.normcase(str(datos[0] or (datos[1] if isinstance(datos[1], str) else datos[1][0]))).lstrip('"')
            if not permitidos or not orden.startswith(permitidos):
                raise Encerrado(f"en el laboratorio no se abren programas: {orden[:120]}")
        elif suceso == "socket.connect":
            if not isinstance(datos[1], tuple) or datos[1][0] not in _ESTA_PC:
                raise Encerrado(f"en el laboratorio no hay internet: {datos[1]}")
        elif suceso in ("socket.getaddrinfo", "socket.gethostbyname"):
            if (datos[0].decode() if isinstance(datos[0], bytes) else datos[0]) not in _ESTA_PC:
                raise Encerrado(f"en el laboratorio no hay internet: {datos[0]}")
        elif suceso in _NUNCA:
            raise Encerrado(f"en el laboratorio no se permite {suceso}")
    sys.addaudithook(vigilar)
