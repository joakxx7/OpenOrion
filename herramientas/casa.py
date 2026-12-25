"""Casa inteligente, por medio de Home Assistant."""

import json
import re

import red
from ajustes import clave
from herramientas.base import MalPedido, Resultado, herramienta, numero, servicios, texto, trabajo
from seguridad.permisos import Alcance
from seguridad.registro import reversion
from windows import credenciales

_ACCESOS = {  # aparato: {acción: (servicio, cómo queda, cómo está mientras tanto)}. Abrirlos o apagarlos siempre espera un clic del usuario
    "lock": {"abrir": ("unlock", "unlocked", "unlocking"), "cerrar": ("lock", "locked", "locking")},
    "cover": {"abrir": ("open_cover", "open", "opening"), "cerrar": ("close_cover", "closed", "closing"), "detener": ("stop_cover", "", "")},
    "alarm_control_panel": {"activar": ("alarm_arm_away", "armed_away", "arming"), "desactivar": ("alarm_disarm", "disarmed", "disarming")}}
_DOMINIOS = {"light", "switch", "fan", "scene", "climate", "media_player", *_ACCESOS}
_CORTINAS = {"blind", "curtain", "shade", "shutter", "awning"}  # se abren y se cierran como una luz: no dejan entrar a nadie
_EN_PALABRAS = {"locked": "con llave", "unlocked": "sin llave", "open": "abierto", "closed": "cerrado", "opening": "abriéndose", "closing": "cerrándose",
                "armed_away": "activada", "disarmed": "desactivada", "arming": "activándose", "jammed": "trabada", "triggered": "sonando"}
_ID = re.compile(r"[a-z_]+\.[a-z0-9_]+")
_nombres = {}  # cómo se llama cada uno, según la última vez que se miró


def _hay_casa():
    return bool(servicios.ajustes["home_assistant_url"] and clave("HOME_ASSISTANT_TOKEN"))


def _pedir(ruta, cuerpo=None):
    # Una orden se manda una sola vez: si la respuesta se pierde, repetirla podría apagar lo que se acaba de prender.
    lugar = servicios.ajustes["home_assistant_url"].strip().rstrip("/")
    return red.traer_json(f"{lugar if '://' in lugar else 'http://' + lugar}/api/{ruta}", {"Authorization": "Bearer " + clave("HOME_ASSISTANT_TOKEN")},
                          cuerpo, espera=10, intentos=1 if cuerpo else 2, publica=False)


def _casa(ruta, cuerpo=None):
    try:
        return _pedir(ruta, cuerpo)
    except red.SinRed as e:
        if e.codigo == 404:
            raise MalPedido("ese dispositivo no existe. Mira cuáles hay con ver_dispositivos") from None
        raise ValueError("Home Assistant no aceptó la clave: revisa HOME_ASSISTANT_TOKEN en claves.env" if e.codigo in (401, 403) else
                         f"Home Assistant no contesta ({e}). Revisa que esté encendido y que su dirección en Ajustes sea la correcta") from None


@herramienta("Revisando la casa", "Lista los dispositivos de la casa con su id y estado.", "informacion",
             lee=True, requiere=_hay_casa)
def ver_dispositivos():
    hay = [{"id": e["entity_id"], "nombre": e["attributes"].get("friendly_name", ""), "estado": e["state"]}
           for e in _casa("states") if e["entity_id"].split(".")[0] in _DOMINIOS]
    _nombres.update({e["id"]: e["nombre"] for e in hay if e["nombre"]})
    return json.dumps(hay, ensure_ascii=False)


@reversion("casa")
def _volver_casa(id, estado):
    _casa(f"services/{id.split('.')[0]}/turn_{estado}", {"entity_id": id})
    return f"{id} como estaba"


def _haciendo(id, accion, valor):
    que = _nombres.get(id, id)
    return {"encender": f"Encendiendo {que}", "apagar": f"Apagando {que}", "brillo": f"Poniendo el brillo de {que} al {valor} %",
            "temperatura": f"Poniendo {que} a {valor} grados", "abrir": f"Abriendo {que}", "cerrar": f"Cerrando {que}", "detener": f"Deteniendo {que}",
            "activar": f"Activando {que}", "desactivar": f"Desactivando {que}"}.get(accion, f"Controlando {que}")


def _revisar(id, accion):
    """El tipo de aparato. Explica si ese id o esa acción no van."""
    dominio = id.split(".")[0]
    if not _ID.fullmatch(id) or dominio not in _DOMINIOS:
        hay = [f"{e['entity_id']} ({e['attributes'].get('friendly_name') or 'sin nombre'})" for e in _casa("states") if e["entity_id"].split(".")[0] in _DOMINIOS]
        raise MalPedido(f"ese id no existe. Vuelve a llamar con uno de estos: {', '.join(hay[:40]) or 'no hay ninguno'}")
    suyas = _ACCESOS.get(dominio, ("encender", "apagar", "brillo", "temperatura"))
    if accion not in suyas:
        raise MalPedido(f"con ese aparato se puede: {', '.join(suyas)}")
    return dominio


def _categoria(id, accion, valor=None):
    dominio = _revisar(id, accion)
    if dominio not in _ACCESOS or (dominio, accion) == ("lock", "cerrar") or accion == "detener":
        return "casa"
    if dominio == "cover" and _casa(f"states/{id}")["attributes"].get("device_class") in _CORTINAS:
        return "casa"
    return "acceso"


def _vista(id, accion, valor=None):
    e = _casa(f"states/{id}")
    return [f"{accion.capitalize()}: {e['attributes'].get('friendly_name') or id}", f"Ahora está {_EN_PALABRAS.get(e['state'], e['state'])}"]


def _acceso(id, dominio, accion):
    servicio, final, mientras = _ACCESOS[dominio][accion]
    codigo = next((x["nombre"] for x in credenciales.lista() if x["donde"] == id), None) if dominio != "cover" else None
    _casa(f"services/{dominio}/{servicio}", {"entity_id": id, **({"code": credenciales.valor(codigo)} if codigo else {})})
    if not final:
        return Resultado("Le mandé que se detenga", None)
    for _ in range(20):
        ahora = _casa(f"states/{id}")["state"]
        if ahora in (final, mientras) or dominio == "alarm_control_panel" and accion == "activar" and ahora.startswith("armed"):
            return Resultado(f"{_nombres.get(id, id)} está {_EN_PALABRAS.get(ahora, ahora)}", True)
        trabajo().dormir(0.3)
    falta = " Puede que pida un código: el usuario lo guarda en Permisos, en Contraseñas, con ese id como lugar." if dominio != "cover" and not codigo else ""
    return Resultado(f"Mandé la orden, pero {_nombres.get(id, id)} sigue {_EN_PALABRAS.get(ahora, ahora)}.{falta}", False)


@herramienta(_haciendo,
             "Enciende, apaga o ajusta un dispositivo de la casa, y abre o cierra cerraduras, portones y persianas, o activa la alarma. Mira antes el id con ver_dispositivos.",
             _categoria, repetible=True, requiere=_hay_casa, vista=_vista, alcance=lambda id, **_: [Alcance("dispositivo", id, f"para {id}")],
             id=texto("El id, por ejemplo light.living", largo=200),
             accion=texto("Qué hacer. Las escenas solo se encienden", ["encender", "apagar", "brillo", "temperatura", "abrir", "cerrar", "detener", "activar", "desactivar"]),
             valor=numero("Brillo de 0 a 100, o temperatura en grados", 0, 100, opcional=True))
def controlar_dispositivo(id, accion, valor=None):
    dominio = _revisar(id, accion)
    if dominio in _ACCESOS:
        return _acceso(id, dominio, accion)
    cuerpo = {"entity_id": id}
    if accion in ("brillo", "temperatura"):
        if valor is None:
            raise ValueError("falta el valor")
        if dominio != {"brillo": "light", "temperatura": "climate"}[accion]:
            raise ValueError(f"ese dispositivo no permite ajustar {accion}")
        servicio = "turn_on" if accion == "brillo" else "set_temperature"
        cuerpo["brightness_pct" if accion == "brillo" else "temperature"] = valor
    else:
        servicio = "turn_on" if accion == "encender" else "turn_off"
    antes = "" if dominio == "scene" else _casa(f"states/{id}")["state"]
    _casa(f"services/{dominio}/{servicio}", cuerpo)
    deshacer = {"con": "casa", "id": id, "estado": antes} if antes in ("on", "off") else None
    if accion not in ("encender", "apagar") or dominio == "scene":
        return Resultado("Orden enviada", None, deshacer)
    for _ in range(10):  # la lámpara tarda un instante en avisar que cambió
        ahora = _casa(f"states/{id}")["state"]
        if (ahora == "off") == (accion == "apagar"):
            return Resultado(f"{id} está {'apagado' if ahora == 'off' else 'encendido'}", True, deshacer)
        trabajo().dormir(0.3)
    return Resultado(f"Mandé la orden, pero {id} sigue en {ahora}", False, deshacer)
