"""Revisa que todo esté en orden y lo explica en palabras."""

import ctypes
import shutil
import winreg
from urllib.parse import urlsplit

from ajustes import CARPETA, clave
from windows import equipo


def _uac():
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System") as k:
        return winreg.QueryValueEx(k, "EnableLUA")[0] == 1


def revisar(j):
    """[{titulo, bien, detalle}]. bien: True, False, o None si es opcional y no está."""
    filas = []

    def fila(titulo, bien, detalle):
        filas.append({"titulo": titulo, "bien": bien, "detalle": detalle})
    local, puerto = j.motores.local, urlsplit(j.ajustes["ollama_url"]).port or 11434
    local.servidor.encender()
    hay = local.instalados()
    fila("Ollama", bool(hay), f"Contesta, con {len(hay)} modelos" if hay else "No contesta o no tiene modelos. Usa «Reparar»")
    for rol, titulo in (("principal", "Modelo principal"), ("ligero", "Modelo para el modo gaming")):
        nombre = j.ajustes[f"modelos.{rol}"]
        fila(titulo, nombre in hay, nombre if nombre in hay else f"Falta descargar {nombre}")
    abierto = equipo.expuesto(puerto)
    fila("Ollama protegido", not abierto, "Atiende a otras PC de la red: revisa la variable OLLAMA_HOST de Windows" if abierto
         else "Solo atiende en esta PC")
    fila("Oído local", j.oido.disponible, "Listo; el audio no sale de la PC" if j.oido.disponible else "Falta instalarlo. Usa «Reparar»")
    fila("Voz propia", j.boca.disponible, "Lista; habla sin internet y sin usar la placa de video" if j.boca.disponible else "Falta instalarla. Usa «Reparar»; mientras tanto hablo con la de Windows")
    normal = not ctypes.windll.shell32.IsUserAnAdmin()
    fila("Permisos de Windows", normal, "ORION corre como usuario normal" if normal else "ORION se abrió como administrador y no lo necesita")
    try:
        uac = _uac()
        fila("Control de cuentas (UAC)", uac, "Activado" if uac else "Está desactivado en Windows: conviene activarlo")
    except OSError:
        pass
    libre = shutil.disk_usage(CARPETA).free / 2**30
    fila("Espacio en disco", libre > 5, f"Quedan {libre:.0f} GB")
    if equipo.temperatura_cpu() is None:
        fila("Temperatura del procesador", None, "Windows no la informa. Aparece si tienes abierto LibreHardwareMonitor con su servidor web")
    hay = clave("ANTHROPIC_API_KEY") or clave("ANTHROPIC_AUTH_TOKEN")
    fila("Claude", True if hay else None, "Clave cargada" if hay else "Opcional: sin clave, uso el modelo local")
    return filas