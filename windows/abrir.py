"""Todo lo que ORION le pide a Windows que abra pasa por acá: programas, archivos, carpetas y páginas."""

import json
import os
import re
import subprocess
import webbrowser
import winreg
from ctypes import HRESULT, POINTER, byref, c_int, c_ulong, c_wchar_p, windll

from comtypes import COMMETHOD, GUID, IUnknown


def instalados():
    """[(nombre, id)] de lo que hay en el menú Inicio."""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "[Console]::OutputEncoding=[Text.Encoding]::UTF8; ConvertTo-Json -Compress @(Get-StartApps | Select-Object Name,AppID)"],
        capture_output=True, encoding="utf-8", timeout=30, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return [(a["Name"], a["AppID"]) for a in json.loads(r.stdout)]


_SUELTO = "suelto:"  # así empieza el id de uno que no está en el menú Inicio: después va su ruta
_SIN_MIRAR = {"node_modules", "_internal", ".git", "venv", ".venv", "build", "__pycache__", "resources", "locales", "site-packages", "$recycle.bin"}
_DE_APOYO = re.compile(r"(?i)unins|setup|install|update|helper|crash|elevate|service|^(?:python|pythonw|node|git|ffmpeg|ffprobe|7za?|rg|esbuild|pip\d*|wheel|t(?:32|64)|w(?:32|64)|gui(?:-\w+)?|cli(?:-\w+)?)(?:[-.\d]\w*)*$")


def programa(id):
    if id.startswith(_SUELTO):
        ruta = id.removeprefix(_SUELTO)
        os.startfile(ruta, cwd=os.path.dirname(ruta))  # si pide permisos de administrador, el sí se lo da el usuario en el cuadro de Windows
    else:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{id}"])


def sueltos(guardados):
    """[(nombre, id)] de los que sumó el usuario y siguen en su lugar."""
    return [(x["nombre"], _SUELTO + x["ruta"]) for x in guardados if os.path.isfile(x["ruta"])]


def buscar_sueltos(carpeta, cuantos=60, hondo=6):
    """Los programas que hay adentro de una carpeta, para que el usuario elija. De uno que está repetido, el más nuevo."""
    base, hallados = os.path.abspath(carpeta), {}
    for lugar, carpetas, archivos in os.walk(base):
        cerca = lugar[len(base):].count(os.sep) < hondo
        carpetas[:] = [c for c in carpetas if c.lower() not in _SIN_MIRAR] if cerca else []
        for a in archivos:
            nombre, extension = os.path.splitext(a)
            if extension.lower() != ".exe" or _DE_APOYO.search(nombre):
                continue
            ruta = os.path.join(lugar, a)
            try:
                hallados.setdefault(nombre.lower(), []).append((os.path.getmtime(ruta), nombre, ruta))
            except OSError:
                continue
    return [{"nombre": n, "ruta": r} for _, n, r in sorted((max(x) for x in hallados.values()), key=lambda x: x[1].lower())][:cuantos]


def archivo(ruta):
    os.startfile(ruta)


def con_programa(exe, ruta):
    """Un archivo o una carpeta, con ese programa."""
    subprocess.Popen([str(exe), str(ruta)], close_fds=True, creationflags=subprocess.DETACHED_PROCESS)


class _Abridor(IUnknown):  # IAssocHandler: cada uno de los que Windows ofrece en «Abrir con»
    _iid_ = GUID("{F04061AC-1659-4A3F-A954-775AA57FC083}")
    _methods_ = [COMMETHOD([], HRESULT, "GetName", (["out"], POINTER(c_wchar_p), "nombre")), COMMETHOD([], HRESULT, "GetUIName", (["out"], POINTER(c_wchar_p), "nombre")),
                 COMMETHOD([], HRESULT, "GetIconLocation", (["out"], POINTER(c_wchar_p), "ruta"), (["out"], POINTER(c_int), "cual")),
                 COMMETHOD([], HRESULT, "IsRecommended"), COMMETHOD([], HRESULT, "MakeDefault", (["in"], c_wchar_p, "tipo")),
                 COMMETHOD([], HRESULT, "Invoke", (["in"], POINTER(IUnknown), "que"))]


class _Abridores(IUnknown):  # IEnumAssocHandlers
    _iid_ = GUID("{973810AE-9599-4B88-9E4D-6EE98C9552DA}")
    _methods_ = [COMMETHOD([], HRESULT, "Next", (["in"], c_ulong, "cuantos"), (["out"], POINTER(POINTER(_Abridor)), "uno"), (["out"], POINTER(c_ulong), "van"))]


class _Item(IUnknown):  # IShellItem
    _iid_ = GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
    _methods_ = [COMMETHOD([], HRESULT, "BindToHandler", (["in"], POINTER(IUnknown), "contexto"), (["in"], POINTER(GUID), "para"), (["in"], POINTER(GUID), "interfaz"),
                           (["out"], POINTER(POINTER(IUnknown)), "que"))]


def con_que(extension):
    """[(nombre, cuál)] con lo que Windows ofrece para abrir esos archivos, los recomendados primero."""
    todos, hay = POINTER(_Abridores)(), []
    windll.shell32.SHAssocEnumHandlers(c_wchar_p(extension), 0, byref(todos))
    while todos and len(hay) < 60:
        uno, van = todos.Next(1)
        if not van:
            break
        hay.append((uno.IsRecommended() != 0, uno.GetUIName(), uno))
    return [(nombre, uno) for _, nombre, uno in sorted(hay, key=lambda x: x[0])]


def archivo_con(ruta, cual):
    item = POINTER(_Item)()
    fallo = windll.shell32.SHCreateItemFromParsingName(c_wchar_p(str(ruta)), None, byref(_Item._iid_), byref(item))
    if fallo:
        raise OSError(f"Windows no pudo abrir ese archivo ({fallo & 0xFFFFFFFF:08X})")
    cual.Invoke(item.BindToHandler(None, GUID("{B8C0BD9F-ED24-455C-83E6-D5390C4FE8C4}"), GUID("{0000010E-0000-0000-C000-000000000046}")))


def en_su_carpeta(ruta):
    """El Explorador, con ese archivo marcado."""
    subprocess.Popen(f'explorer.exe /select,"{ruta}"')


def navegadores():
    """{nombre: programa} de los que están instalados: Brave, Google Chrome, Microsoft Edge…"""
    hay = {}
    for raiz in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(raiz, r"SOFTWARE\Clients\StartMenuInternet") as todos:
                cuales = [winreg.EnumKey(todos, n) for n in range(winreg.QueryInfoKey(todos)[0])]
                for cual in cuales:
                    try:
                        exe = winreg.QueryValue(todos, cual + r"\shell\open\command").strip().strip('"')
                        if os.path.isfile(exe):
                            hay.setdefault(winreg.QueryValue(todos, cual) or cual, exe)
                    except OSError:  # quedó anotado a medias
                        continue
        except OSError:  # ahí no hay ninguno
            continue
    return hay


def configuracion(pagina):
    """Una página de la Configuración de Windows."""
    os.startfile(f"ms-settings:{pagina}")


def en_spotify(url):
    """Una dirección de open.spotify.com, en el programa: /search/queen es spotify:search:queen."""
    camino = url.split("?")[0].removeprefix("https://open.spotify.com/").strip("/")
    if not re.fullmatch(r"[\w%./~-]*", camino):
        raise ValueError("esa dirección de Spotify no es válida")
    os.startfile("spotify:" + camino.replace("/", ":"))


def pagina(url, navegador=None):
    """navegador: con qué programa; si no, el de siempre."""
    if navegador:
        subprocess.Popen([navegador, url])
    elif not webbrowser.open(url):
        raise RuntimeError("no se pudo abrir el navegador")
