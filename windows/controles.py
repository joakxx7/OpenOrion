"""Botones, campos y listas de cualquier programa, con Windows UI Automation.

Es la forma preferida de usar un programa: le habla al control directamente, sin mover el mouse
y sin depender de dónde esté dibujado.
"""

import re
import sys
import threading
import time
import urllib.parse

sys.coinit_flags = 0  # todos los hilos comparten el mismo espacio COM

import comtypes
import comtypes.client

from memoria import normal
from windows import entrada, ventanas

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U

Error = comtypes.COMError
_SIN_ACCESO = -2147024891  # E_ACCESSDENIED
_uia = comtypes.client.CreateObject(U.CUIAutomation8, interface=U.IUIAutomation2)
_uia.ConnectionTimeout = 3000   # un programa colgado no cuelga a ORION
_uia.TransactionTimeout = 6000

_TIPOS = {
    U.UIA_ButtonControlTypeId: "botón", U.UIA_EditControlTypeId: "campo",
    U.UIA_CheckBoxControlTypeId: "casilla", U.UIA_ComboBoxControlTypeId: "lista desplegable",
    U.UIA_RadioButtonControlTypeId: "opción", U.UIA_HyperlinkControlTypeId: "enlace",
    U.UIA_ListItemControlTypeId: "elemento", U.UIA_MenuItemControlTypeId: "menú",
    U.UIA_TabItemControlTypeId: "pestaña", U.UIA_TreeItemControlTypeId: "rama",
    U.UIA_DocumentControlTypeId: "documento", U.UIA_SplitButtonControlTypeId: "botón",
    U.UIA_SliderControlTypeId: "deslizador", U.UIA_DataItemControlTypeId: "fila",
    U.UIA_TextControlTypeId: "texto",
}
# Lo que solo contiene a otras cosas: un clic ahí no es sobre nada en particular.
_FONDOS = {U.UIA_WindowControlTypeId, U.UIA_PaneControlTypeId, U.UIA_TitleBarControlTypeId, U.UIA_ToolBarControlTypeId,
           U.UIA_ListControlTypeId, U.UIA_TableControlTypeId, U.UIA_DataGridControlTypeId, U.UIA_TreeControlTypeId, U.UIA_GroupControlTypeId,
           U.UIA_TabControlTypeId, U.UIA_MenuBarControlTypeId, U.UIA_StatusBarControlTypeId, U.UIA_ScrollBarControlTypeId,
           U.UIA_ThumbControlTypeId, U.UIA_SeparatorControlTypeId}
_LEIDOS = [U.UIA_NamePropertyId, U.UIA_ControlTypePropertyId, U.UIA_AutomationIdPropertyId,
           U.UIA_BoundingRectanglePropertyId, U.UIA_IsEnabledPropertyId, U.UIA_IsOffscreenPropertyId,
           U.UIA_IsPasswordPropertyId, U.UIA_IsValuePatternAvailablePropertyId,
           U.UIA_ValueValuePropertyId, U.UIA_ValueIsReadOnlyPropertyId,
           U.UIA_IsTogglePatternAvailablePropertyId, U.UIA_ToggleToggleStatePropertyId,
           U.UIA_IsSelectionItemPatternAvailablePropertyId,
           U.UIA_SelectionItemIsSelectedPropertyId]


class Control:
    def __init__(self, elemento):
        def leer(propiedad):
            return elemento.GetCachedPropertyValue(propiedad)
        self.elemento = elemento
        self.nombre = " ".join((elemento.CachedName or "").split())
        self.tipo = _TIPOS.get(elemento.CachedControlType, "")
        self.id = elemento.CachedAutomationId or ""
        r = elemento.CachedBoundingRectangle
        self.area = (r.left, r.top, r.right, r.bottom)
        self.habilitado = bool(elemento.CachedIsEnabled)
        self.clave = bool(elemento.CachedIsPassword)
        self.valor = ""
        if leer(U.UIA_IsValuePatternAvailablePropertyId) and not self.clave:
            self.valor = str(leer(U.UIA_ValueValuePropertyId) or "")
        self.marcado = None
        if leer(U.UIA_IsTogglePatternAvailablePropertyId):
            self.marcado = leer(U.UIA_ToggleToggleStatePropertyId) == 1
        elif leer(U.UIA_IsSelectionItemPatternAvailablePropertyId):
            self.marcado = bool(leer(U.UIA_SelectionItemIsSelectedPropertyId)) or None

    def __str__(self):
        partes = [f"{self.tipo} «{self.nombre[:80]}»" if self.nombre else
                  f"{self.tipo} sin nombre" + (f" ({self.id})" if self.id else "")]
        if self.valor and self.valor != self.nombre:
            partes.append(f"dice «{self.valor[:120]}»")
        if self.marcado is not None:
            partes.append("marcado" if self.marcado else "sin marcar")
        if self.clave:
            partes.append("es una contraseña")
        if not self.habilitado:
            partes.append("deshabilitado")
        return ", ".join(partes)


def _pedido_de_lectura():
    pedido = _uia.CreateCacheRequest()
    for p in _LEIDOS:
        pedido.AddProperty(p)
    return pedido


def leer(hwnd, buscar="", limite=60):
    """Los controles visibles de una ventana y de los menús que tenga abiertos. buscar filtra por nombre."""
    # Solo lo que se puede usar o leer; pedir todo de una vez evita miles de idas y vueltas.
    condiciones = [_uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, t) for t in _TIPOS]
    condicion = _uia.CreateOrConditionFromArray(condiciones)
    condicion = _uia.CreateAndCondition(
        condicion, _uia.CreatePropertyCondition(U.UIA_IsOffscreenPropertyId, False))
    pedido, elementos = _pedido_de_lectura(), []
    for h in (*ventanas.emergentes(hwnd), hwnd):
        try:
            hallados = _uia.ElementFromHandle(h).FindAllBuildCache(U.TreeScope_Descendants, condicion, pedido)
        except Error:
            if h == hwnd:
                raise
            continue  # un menú que se cerró justo ahora
        elementos += [hallados.GetElement(i) for i in range(min(hallados.Length, 3000))]
    palabras = normal(buscar).split()
    lista, vistos = [], set()
    for e in elementos:
        c = Control(e)
        if c.tipo == "texto" and not c.nombre:
            continue
        datos = normal(f"{c.nombre} {c.id} {c.valor[:200]} {c.tipo}")
        if palabras and not all(p in datos for p in palabras):
            continue
        clave = (c.tipo, c.nombre, c.area)
        if clave not in vistos:
            vistos.add(clave)
            lista.append(c)
    # Primero lo que se puede tocar; los textos sueltos, al final.
    lista.sort(key=lambda c: c.tipo == "texto")
    return lista[:limite], len(lista)


def encontrar(hwnd, nombre, tipo=None):
    """El control que mejor coincide con ese nombre."""
    controles, _ = leer(hwnd, limite=3000)
    buscado = normal(nombre)

    def puntos(c):
        if tipo and c.tipo != tipo:
            return 0
        propio = normal(c.nombre)
        base = (5 if propio == buscado else 4 if c.id and normal(c.id) == buscado else
                3 if propio.startswith(buscado) else 2 if buscado in propio else
                1 if propio and len(propio) > 3 and propio in buscado else 0)
        return base * 2 + (c.tipo != "texto") if base else 0
    mejor = max(controles, key=puntos, default=None)
    if mejor is None or not puntos(mejor):
        cerca = ", ".join(c.nombre for c in controles if c.nombre and c.tipo != "texto")[:400]
        raise ValueError(f"no encontré «{nombre}» en esa ventana. Hay: {cerca or 'nada con nombre'}")
    return mejor


def _patron(elemento, id, interfaz):
    p = elemento.GetCurrentPattern(id)
    return p.QueryInterface(interfaz) if p else None


def _con_limite(funcion, segundos=4):
    """Algunos programas no contestan hasta que se cierra el cuadro que abrieron: no se espera."""
    fallas = []

    def correr():
        try:
            funcion()
        except Exception as e:
            fallas.append(e)
    hilo = threading.Thread(target=correr, daemon=True)
    hilo.start()
    hilo.join(segundos)
    if fallas:
        raise RuntimeError(f"el control no respondió ({fallas[0]})")


def pulsar(hwnd, control):
    """Pulsa un control. Prefiere pedírselo al programa; el mouse es el último recurso."""
    e = control.elemento
    p = _patron(e, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
    if p:
        _con_limite(p.Invoke)
        return "control"
    p = _patron(e, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
    if p and control.tipo != "elemento":
        _con_limite(p.Select)
        return "control"
    p = _patron(e, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    if p:
        _con_limite(p.Toggle)
        return "control"
    p = _patron(e, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    if p:
        _con_limite(p.Collapse if p.CurrentExpandCollapseState == 1 else p.Expand)
        return "control"
    p = _patron(e, U.UIA_LegacyIAccessiblePatternId, U.IUIAutomationLegacyIAccessiblePattern)
    if p and p.CurrentDefaultAction:
        _con_limite(p.DoDefaultAction)
        return "control"
    clic_en(hwnd, control)
    return "mouse"


def clic_en(hwnd, control, doble=False, derecho=False):
    ventanas.al_frente(hwnd)
    i, a, d, b = control.area
    if d <= i or b <= a:
        raise RuntimeError("ese control no está a la vista")
    entrada.clic(hwnd, (i + d) // 2, (a + b) // 2, doble, derecho)


def valor(control):
    """Lo que dice el control ahora, leído de nuevo."""
    e = control.elemento
    p = _patron(e, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    if p:
        return p.CurrentValue or ""
    p = _patron(e, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
    if p:
        return p.DocumentRange.GetText(20000)
    return e.CurrentName or ""


def _mismo_texto(a, b):
    return " ".join(a.split()) == " ".join(b.split())


def sitio(hwnd):
    """El sitio que dice la barra de direcciones de un navegador, o ''. Lo que diga la página no cuenta: podría imitar esa barra."""
    raiz, caminar = _uia.ElementFromHandle(hwnd), _uia.ControlViewWalker
    campos = raiz.FindAll(U.TreeScope_Descendants, _uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_EditControlTypeId))
    for i in range(min(campos.Length, 60)):
        e = campos.GetElement(i)
        if not any(x in normal(f"{e.CurrentName} {e.CurrentAutomationId}") for x in ("direccion", "address", "urlbar")):
            continue
        arriba = caminar.GetParentElement(e)
        while arriba and arriba.CurrentControlType != U.UIA_DocumentControlTypeId and not _uia.CompareElements(arriba, raiz):
            arriba = caminar.GetParentElement(arriba)
        if not arriba or arriba.CurrentControlType == U.UIA_DocumentControlTypeId:
            continue
        p = _patron(e, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
        dicho = (p.CurrentValue or "").strip() if p else ""
        lugar = urllib.parse.urlsplit(dicho if "://" in dicho else "https://" + dicho)
        if lugar.scheme == "https" and lugar.hostname and re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", lugar.hostname):
            return lugar.hostname.lower().removeprefix("www.")
    return ""


class Pestana:
    """Una pestaña de un navegador."""

    def __init__(self, nombre, activa=False, elemento=None):
        self.nombre, self.activa, self.elemento = nombre, activa, elemento


def _hijos(elemento, tipo):
    hallados = elemento.FindAll(U.TreeScope_Descendants, _uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, tipo))
    return [hallados.GetElement(i) for i in range(min(hallados.Length, 300))]


def pestanas(hwnd):
    """Las de un navegador. Las que dibuje una página no cuentan."""
    raiz, caminar, lista = _uia.ElementFromHandle(hwnd), _uia.ControlViewWalker, []
    for e in _hijos(raiz, U.UIA_TabItemControlTypeId):
        arriba = caminar.GetParentElement(e)
        while arriba and arriba.CurrentControlType != U.UIA_DocumentControlTypeId and not _uia.CompareElements(arriba, raiz):
            arriba = caminar.GetParentElement(arriba)
        if arriba and arriba.CurrentControlType != U.UIA_DocumentControlTypeId and (e.CurrentName or "").strip():
            s = _patron(e, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
            nombre = re.sub(r" - (?:uso de memoria|memory usage)\b.*", "", " ".join(e.CurrentName.split()), flags=re.IGNORECASE)  # lo agregan Edge, Chrome y Brave
            lista.append(Pestana(nombre, bool(s and s.CurrentIsSelected), e))
    return lista


def cerrar_pestana(hwnd, pestana, segundos=4):
    """La cierra con su propia X. Devuelve si se cerró."""
    antes = len(pestanas(hwnd))

    def equis():
        return next((b for b in _hijos(pestana.elemento, U.UIA_ButtonControlTypeId) if re.search(r"\b(?:cerrar|close)\b", normal(b.CurrentName or ""))), None)
    boton = equis()
    if not boton:  # si hay muchas, solo la que se está viendo muestra su X
        s = _patron(pestana.elemento, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
        if s:
            _con_limite(s.Select)
            time.sleep(0.3)
            boton = equis()
    p = boton and _patron(boton, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern)
    if not p:
        raise RuntimeError("ese navegador no deja cerrar una sola pestaña desde afuera")
    _con_limite(p.Invoke)

    def cerrada():
        try:
            return not ventanas.ventana(hwnd) or len(pestanas(hwnd)) < antes
        except (Error, ValueError):
            return True  # era la única, y se cerró la ventana
    return ventanas._hasta(cerrada, segundos)


def escribir(hwnd, control, texto, agregar=False, comprobar=lambda: None, clave=False):
    """Escribe en un campo y lee de nuevo para saber si quedó. Devuelve (quedó, cómo). clave: es una que guardó el usuario, para un campo que no se puede leer."""
    if control.clave or control.elemento.CurrentIsPassword:
        if not clave:
            raise ValueError("ese campo es de contraseña: si el usuario la guardó, se escribe con usar_clave. Si no, la escribe él")
        p = _patron(control.elemento, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
        if p and not p.CurrentIsReadOnly:
            _con_limite(lambda: p.SetValue(texto))
            return None, "control"
        ventanas.al_frente(hwnd)
        control.elemento.SetFocus()
        time.sleep(0.1)
        if not control.elemento.CurrentHasKeyboardFocus:  # si el cursor no quedó ahí, quedaría escrita a la vista
            raise RuntimeError("ese campo no se dejó usar")
        entrada.teclas(hwnd, "ctrl+a")
        entrada.escribir(hwnd, texto, comprobar)
        return None, "teclado"
    antes = valor(control)
    final = antes + texto if agregar else texto
    p = _patron(control.elemento, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
    if p and not p.CurrentIsReadOnly:
        try:
            _con_limite(lambda: p.SetValue(final))
            if _mismo_texto(valor(control), final):
                return True, "control"
        except RuntimeError:
            pass  # algunos campos dicen que aceptan texto y no lo hacen: se usa el teclado
    ventanas.al_frente(hwnd)
    control.elemento.SetFocus()
    time.sleep(0.1)
    entrada.teclas(hwnd, "ctrl+fin" if agregar else "ctrl+a")
    if agregar and antes:
        entrada.teclas(hwnd, "fin")
    entrada.escribir(hwnd, texto, comprobar)
    time.sleep(0.2)
    quedo = valor(control)
    return _mismo_texto(quedo, final) or (agregar and _mismo_texto(quedo[-len(texto):], texto)), "teclado"


def esta_marcado(control):
    """Cómo está la casilla ahora, leída de nuevo."""
    p = _patron(control.elemento, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    return p is not None and p.CurrentToggleState == 1


def marcar(control, si):
    p = _patron(control.elemento, U.UIA_TogglePatternId, U.IUIAutomationTogglePattern)
    if not p:
        raise ValueError("ese control no se marca ni se desmarca")
    for _ in range(3):
        if (p.CurrentToggleState == 1) == si:
            return True
        _con_limite(p.Toggle)
        time.sleep(0.1)
    return (p.CurrentToggleState == 1) == si


def elegir(hwnd, control, opcion):
    """Elige una opción de una lista. Devuelve si quedó elegida."""
    p = _patron(control.elemento, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    if p and p.CurrentExpandCollapseState == 0:
        _con_limite(p.Expand)
        time.sleep(0.3)
    condicion = _uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_ListItemControlTypeId)
    hallados = control.elemento.FindAll(U.TreeScope_Descendants, condicion)
    nombres = {}
    for i in range(hallados.Length):
        e = hallados.GetElement(i)
        nombres[normal(e.CurrentName or "")] = e
    buscado = normal(opcion)
    elegido = nombres.get(buscado) or next((e for n, e in nombres.items() if buscado in n), None)
    if elegido is None:
        if p:
            _con_limite(p.Collapse)
        if not nombres:
            return _elegir_escribiendo(hwnd, control, opcion)
        raise ValueError(f"no está la opción «{opcion}». Hay: {', '.join(n for n in nombres if n)[:300]}")
    s = _patron(elegido, U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
    if s is None:
        raise ValueError("esa opción no se puede elegir")
    _con_limite(s.Select)
    if p:
        _con_limite(p.Collapse)
    time.sleep(0.1)
    return bool(s.CurrentIsSelected)


def _elegir_escribiendo(hwnd, control, opcion):
    """Los programas viejos no muestran las opciones: se elige escribiendo el nombre en la lista."""
    ventanas.al_frente(hwnd)
    antes = valor(control)
    control.elemento.SetFocus()
    time.sleep(0.1)
    entrada.escribir(hwnd, opcion)
    time.sleep(0.2)
    quedo = valor(control)
    if normal(opcion) not in normal(quedo):
        raise ValueError(f"no pude elegir «{opcion}»: la lista quedó en «{quedo or antes}»")
    return True


def en_punto(x, y, subir=False):
    """El control que hay en ese punto de la pantalla, o None. subir: si es un dibujo o un texto, el botón que lo contiene."""
    from ctypes import wintypes as w
    pedido = _pedido_de_lectura()
    try:
        e = _uia.ElementFromPointBuildCache(w.POINT(x, y), pedido)
    except Error as x:
        if x.hresult == _SIN_ACCESO:  # ahí hay un programa que corre como administrador, y Windows no deja leerlo
            return None
        raise
    if not subir:
        return Control(e) if e and e.CachedControlType in _TIPOS else None
    suelto = None  # algo que se ve pero no se sabe qué es: tipo ''
    for _ in range(6):
        if not e:
            break
        c = Control(e)
        if c.tipo and c.tipo != "texto":
            return c
        if e.CachedControlType not in _FONDOS and (suelto is None or c.nombre and not suelto.nombre):
            suelto = c
        e = _uia.ControlViewWalker.GetParentElementBuildCache(e, pedido)
    return suelto


def con_foco():
    """El control donde está el teclado, o None."""
    try:
        e = _uia.GetFocusedElementBuildCache(_pedido_de_lectura())
    except Error as x:
        if x.hresult == _SIN_ACCESO:
            return None
        raise
    return Control(e) if e and e.CachedControlType in _TIPOS else None


def mismo(a, b):
    return bool(_uia.CompareElements(a.elemento, b.elemento))


def documento(hwnd, maximo=12000):
    """El texto principal de una ventana: una página, un documento o una charla."""
    raiz = _uia.ElementFromHandle(hwnd)
    for tipo in (U.UIA_DocumentControlTypeId, U.UIA_EditControlTypeId):
        condicion = _uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, tipo)
        hallados = raiz.FindAll(U.TreeScope_Descendants, condicion)
        textos = []
        for i in range(min(hallados.Length, 12)):
            e = hallados.GetElement(i)
            if e.CurrentIsPassword or e.CurrentIsOffscreen:
                continue
            p = _patron(e, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
            if p:
                textos.append(p.DocumentRange.GetText(maximo))
        mejor = max(textos, key=len, default="").strip()
        if len(mejor) > 20:
            return mejor
    controles, _ = leer(hwnd, limite=400)
    return "\n".join(c.nombre for c in controles if c.nombre)[:maximo]
