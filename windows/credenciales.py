"""Las contraseñas y los datos que el usuario le confía a ORION, en el Administrador de credenciales de Windows.

Quedan cifrados con su cuenta de Windows y fuera de los archivos, la memoria y el registro de ORION. El modelo solo conoce sus nombres.
"""

import ctypes
import json
import os
import re
import threading
from ctypes import POINTER, byref
from ctypes import wintypes as w

from memoria import normal

_advapi = ctypes.WinDLL("advapi32", use_last_error=True)
# Con una carpeta de datos aparte, las claves también van aparte: probarlo no puede tocar las del usuario.
_PREFIJO, _GENERICA, _EN_ESTA_PC, _NO_ESTA = "ORION de prueba:" if os.environ.get("ORION_HOME") else "ORION:", 1, 2, 1168
CLASES = ("contraseña", "dato")  # un dato es lo que va en un campo que se ve: un número de tarjeta, un documento
_DEL_REVERSO = re.compile(r"\b(cvv|cvc|csc|codigo de seguridad|codigo del reverso|pin)\b")
_usados, _candado = set(), threading.Lock()


class _Credencial(ctypes.Structure):
    _fields_ = [("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR), ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
                ("CredentialBlobSize", w.DWORD), ("CredentialBlob", POINTER(ctypes.c_char)), ("Persist", w.DWORD), ("AttributeCount", w.DWORD),
                ("Attributes", ctypes.c_void_p), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)]


_P = POINTER(_Credencial)
_advapi.CredWriteW.argtypes = [_P, w.DWORD]
_advapi.CredReadW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, POINTER(_P)]
_advapi.CredEnumerateW.argtypes = [w.LPCWSTR, w.DWORD, POINTER(w.DWORD), POINTER(POINTER(_P))]
_advapi.CredDeleteW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD]
_advapi.CredFree.argtypes = [ctypes.c_void_p]
_advapi.CredFree.restype = None


def _falla():
    return RuntimeError(f"Windows no dejó usar las contraseñas guardadas: {ctypes.FormatError(ctypes.get_last_error()).strip()}")


def guardar(nombre, valor, usuario="", donde="", clase="contraseña"):
    """donde: el único sitio («mail.google.com») o programa («steam.exe») en el que se puede escribir."""
    nombre, donde = " ".join(nombre.split()), donde.strip().lower()
    donde = re.sub(r"^https?://", "", donde).removeprefix("www.").split("/")[0]
    if not nombre or not valor:
        raise ValueError("falta el nombre o el valor")
    if len(nombre) > 60 or len(valor) > 400 or len(usuario) > 200 or len(donde) > 100:
        raise ValueError("eso es demasiado largo")
    if clase not in CLASES:
        raise ValueError("esa clase no existe")
    if _DEL_REVERSO.search(normal(nombre)):
        raise ValueError("los códigos de seguridad y los PIN no se guardan: escríbelos tú cada vez")
    if not re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", donde):
        raise ValueError("falta en qué sitio o programa se puede usar, por ejemplo mail.google.com o steam.exe")
    crudo = valor.encode("utf-16-le")
    c = _Credencial(Type=_GENERICA, TargetName=_PREFIJO + nombre, Comment=json.dumps({"donde": donde, "clase": clase}), CredentialBlobSize=len(crudo),
                    CredentialBlob=ctypes.cast(ctypes.create_string_buffer(crudo, len(crudo)), POINTER(ctypes.c_char)), Persist=_EN_ESTA_PC, UserName=usuario.strip())
    if not _advapi.CredWriteW(byref(c), 0):
        raise _falla()


def lista():
    """Qué hay guardado, sin los valores."""
    cuantas, todas = w.DWORD(), POINTER(_P)()
    if not _advapi.CredEnumerateW(_PREFIJO + "*", 0, byref(cuantas), byref(todas)):
        if ctypes.get_last_error() == _NO_ESTA:
            return []
        raise _falla()
    try:
        fichas = []
        for i in range(cuantas.value):
            c = todas[i].contents
            fichas.append({"nombre": c.TargetName.removeprefix(_PREFIJO), "usuario": c.UserName or "", **json.loads(c.Comment or "{}")})
        return sorted(fichas, key=lambda x: normal(x["nombre"]))
    finally:
        _advapi.CredFree(todas)


def valor(nombre):
    """El secreto. Solo lo pide quien lo va a escribir en su campo, y desde ese momento se tapa en todo lo que lea el modelo."""
    p = _P()
    if not _advapi.CredReadW(_PREFIJO + nombre, _GENERICA, 0, byref(p)):
        raise ValueError("eso no está guardado")
    try:
        secreto = ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode("utf-16-le")
    finally:
        _advapi.CredFree(p)
    recordar_para_tapar(secreto)
    return secreto


def borrar(nombre):
    if not _advapi.CredDeleteW(_PREFIJO + nombre, _GENERICA, 0):
        raise ValueError("eso no está guardado")


# ---------- Llaves de los conectores ----------
# Van aparte de las contraseñas del usuario: no se listan con ellas ni se pueden escribir en ningún campo. Una llave puede ser
# más larga que lo que entra en una credencial de Windows, así que se guarda en trozos.

_DE_LLAVES, _TROZO = "ORION llaves de prueba:" if os.environ.get("ORION_HOME") else "ORION llaves:", 1200


def guardar_llave(nombre, valor):
    trozos = [valor[i:i + _TROZO] for i in range(0, len(valor), _TROZO)] or [""]
    borrar_llave(nombre)
    for n, x in enumerate(trozos):
        crudo = x.encode("utf-16-le")
        c = _Credencial(Type=_GENERICA, TargetName=f"{_DE_LLAVES}{nombre} {n}", Comment=str(len(trozos)), CredentialBlobSize=len(crudo),
                        CredentialBlob=ctypes.cast(ctypes.create_string_buffer(crudo, len(crudo) or 1), POINTER(ctypes.c_char)), Persist=_EN_ESTA_PC, UserName="ORION")
        if not _advapi.CredWriteW(byref(c), 0):
            raise _falla()


def llave(nombre):
    """Lo guardado, o nada."""
    trozos, cuantos = [], 1
    while len(trozos) < cuantos:
        p = _P()
        if not _advapi.CredReadW(f"{_DE_LLAVES}{nombre} {len(trozos)}", _GENERICA, 0, byref(p)):
            return ""
        try:
            cuantos = int(p.contents.Comment or 1)
            trozos.append(ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize).decode("utf-16-le"))
        finally:
            _advapi.CredFree(p)
    return "".join(trozos)


def borrar_llave(nombre):
    n = 0
    while _advapi.CredDeleteW(f"{_DE_LLAVES}{nombre} {n}", _GENERICA, 0):
        n += 1


def borrar_llaves():
    """Todas, al desinstalar."""
    cuantas, todas = w.DWORD(), POINTER(_P)()
    if _advapi.CredEnumerateW(_DE_LLAVES + "*", 0, byref(cuantas), byref(todas)):
        nombres = [todas[i].contents.TargetName for i in range(cuantas.value)]
        _advapi.CredFree(todas)
        for n in nombres:
            _advapi.CredDeleteW(n, _GENERICA, 0)


def recordar_para_tapar(secreto):
    with _candado:
        _usados.add(secreto)
        solo_numeros = re.sub(r"[\s.-]", "", secreto)
        if solo_numeros.isdigit() and len(solo_numeros) > 6:  # un número de tarjeta que la página muestra de a cuatro
            _usados.update((solo_numeros, " ".join(re.findall(r".{1,4}", solo_numeros)), "-".join(re.findall(r".{1,4}", solo_numeros))))


def tapar(texto):
    """El mismo texto, sin ninguno de los secretos que ya se usaron."""
    with _candado:
        usados = sorted((s for s in _usados if len(s) > 3), key=len, reverse=True)
    for s in usados:
        texto = texto.replace(s, "•••")
    return texto
