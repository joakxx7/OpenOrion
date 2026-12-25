"""Gestor de permisos. No depende del modelo: decide mirando la acción y sus argumentos.

Cada tipo de acción tiene su nivel, y encima van las reglas del usuario: para un programa, una carpeta, un proyecto, un
comando o un sitio, por un rato o para siempre. Una regla que bloquea gana siempre; una que permite nunca alcanza para lo
que se confirma cada vez. Nada de esto cambia sin un clic del usuario: ORION puede proponer un cambio, y él lo confirma en su tarjeta.
"""

import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from ajustes import escribir, leer
from memoria import normal

PERMITIDA, PREGUNTAR, BLOQUEADA = "permitida", "preguntar", "bloqueada"
_ORDEN = [PERMITIDA, PREGUNTAR, BLOQUEADA]


@dataclass(frozen=True)
class Categoria:
    titulo: str
    detalle: str
    nivel: str = PERMITIDA
    siempre_pregunta: bool = False  # el usuario no puede pasarla a «permitida»
    ojo_si_es_ajeno: bool = False   # pregunta si antes leyó contenido de afuera
    de_a_una: bool = False          # no se puede permitir de una vez para toda la tarea
    ojo_si_es_web: bool = False     # después de leer páginas pregunta siempre, aunque haya una regla que lo permita
    oculta: bool = False            # no es un permiso que se configure
    riesgo: str = "bajo"            # lo que se lee en la tarjeta: bajo, medio o alto
    vuelta: str = ""                # si después se puede deshacer


CATEGORIAS = {
    "informacion": Categoria("Consultar información", "Clima, cuentas y estado de la PC"),
    "internet": Categoria("Investigar en internet", "Buscar, leer páginas y ver videos. Al buscador le llega solo la consulta"),
    "internet_dudoso": Categoria("Salir a internet con datos tuyos", "Una búsqueda o una dirección que podría llevar algo que leí en "
                                 "tus archivos o ventanas", PREGUNTAR, riesgo="medio", vuelta="Lo que se manda no se puede traer de vuelta"),
    "agenda": Categoria("Agenda", "Tareas, notas y recordatorios"),
    "memoria": Categoria("Memoria", "Guardar y corregir recuerdos", ojo_si_es_ajeno=True, vuelta="Se corrige en Memoria"),
    "sonido": Categoria("Sonido", "Volumen y música"),
    "abrir": Categoria("Abrir", "Programas, páginas y archivos", ojo_si_es_ajeno=True, vuelta="Se cierra y queda como estaba"),
    "ventanas": Categoria("Ventanas", "Mover, achicar y agrandar ventanas"),
    "pantalla": Categoria("Mirar la pantalla", "Capturas que analiza el modelo; no se guardan"),
    "controles": Categoria("Usar programas", "Botones, campos, teclado y mouse", ojo_si_es_ajeno=True, riesgo="medio", vuelta="Depende de lo que haga ese programa"),
    "ajustes": Categoria("Ajustes de Windows", "Tema, fondo, brillo, pantallas, sonido, energía y qué se abre al iniciar", ojo_si_es_ajeno=True, vuelta="Se deshace con un clic en Registro"),
    "leer": Categoria("Leer archivos", "Solo dentro de las carpetas autorizadas"),
    "ordenar": Categoria("Crear y ordenar archivos", "Crear, copiar, mover y renombrar. Se puede deshacer", vuelta="Se deshace con un clic en Registro"),
    "ordenar_muchos": Categoria("Mover archivos sin que los nombres", "O más de cinco a la vez. Se puede deshacer",
                                PREGUNTAR, vuelta="Se deshace con un clic en Registro"),
    "codigo": Categoria("Cambiar código", "Editar y crear archivos en tus proyectos. Muestra qué cambia y se puede deshacer", PREGUNTAR,
                        ojo_si_es_web=True, riesgo="medio", vuelta="Se deshace con un clic en Registro"),
    "comandos": Categoria("Ejecutar comandos", "Compilar, probar y usar git en tus proyectos. Pregunta mostrando el comando exacto",
                          PREGUNTAR, ojo_si_es_ajeno=True, de_a_una=True, ojo_si_es_web=True, riesgo="medio", vuelta="Depende de lo que haga el comando"),
    "extensiones": Categoria("Usar extensiones", "Lo que hacen las extensiones que activaste, dentro de lo que declaran", PREGUNTAR,
                             ojo_si_es_ajeno=True, riesgo="medio"),
    "encerrado": Categoria("Crear con programas", "Programas que escribo o que trae una skill, encerrados: ven solo lo que les paso, y lo que hacen queda en tus carpetas sin pisar nada",
                           vuelta="Se deshace con un clic en Registro"),
    "conectores": Categoria("Mirar en tus conectores", "Buscar y leer en los servicios que conectaste"),
    "conectores_cambiar": Categoria("Cambiar algo en tus conectores", "Crear y modificar en los servicios que conectaste. Mandar, publicar y borrar se pregunta siempre", PREGUNTAR,
                                    ojo_si_es_ajeno=True, ojo_si_es_web=True, riesgo="medio", vuelta="Depende de ese servicio"),
    "casa": Categoria("Casa inteligente", "Luces, enchufes, clima, persianas y cerrar con llave", ojo_si_es_ajeno=True, vuelta="Se vuelve a poner como estaba"),
    "programar": Categoria("Programar tareas", "Pedidos que ORION hará solo a cierta hora",
                           ojo_si_es_ajeno=True, vuelta="Se cancela en Tareas"),
    "cerrar": Categoria("Cerrar programas", "Puede haber cambios sin guardar", PREGUNTAR, riesgo="medio", vuelta="Lo que no esté guardado se pierde"),
    "borrar": Categoria("Borrar", "Archivos a la Papelera y botones que eliminan", PREGUNTAR, True, riesgo="medio",
                        vuelta="Los archivos quedan en la Papelera"),
    "olvidar": Categoria("Olvidar lo que guardaste", "Recuerdos tuyos, y tareas, notas o avisos que no me pediste quitar", PREGUNTAR, True,
                         vuelta="Se deshace con un clic en Registro"),
    "instalar": Categoria("Instalar y desinstalar programas", "Con winget o con el instalador de su página oficial",
                          PREGUNTAR, True, riesgo="medio", vuelta="Se puede desinstalar o volver a instalar después"),
    "sistema": Categoria("Cambiar el sistema", "Apagar, reiniciar y configuración de Windows",
                         PREGUNTAR, True, riesgo="alto", vuelta="Guarda antes lo que tengas abierto"),
    "consola": Categoria("Comandos y ajustes de Windows", "La consola y el Registro. Te muestra exactamente qué va a hacer", PREGUNTAR, True, riesgo="alto",
                         vuelta="Depende de lo que haga: léelo antes de permitirlo"),
    "descargar": Categoria("Descargar archivos", "De internet a tu carpeta Descargas. Muestra de qué sitio vienen", PREGUNTAR, ojo_si_es_ajeno=True,
                           vuelta="Se borra de Descargas"),
    "acceso": Categoria("Cerraduras, portones y alarmas", "Abrir, cerrar, activar y desactivar", PREGUNTAR, True, riesgo="alto",
                        vuelta="Se puede volver a cerrar o a activar"),
    "claves": Categoria("Usar tus contraseñas", "Escribir una de las que guardaste, solo en su sitio o su programa", PREGUNTAR, True, riesgo="alto",
                        vuelta="El modelo no la ve"),
    "juegos": Categoria("Jugar", "Usar el mouse y el teclado en un juego. Nunca en los que se juegan contra otras personas", PREGUNTAR, riesgo="medio",
                        vuelta="Depende del juego"),
    "permisos": Categoria("Cambiar estos permisos", "Cuando se lo pides por el chat", PREGUNTAR, True, riesgo="alto", vuelta="Se cambia en Permisos"),
    "crear": Categoria("Programarse herramientas", "Sumar una herramienta con código escrito por ORION, ya probada aparte. Te la muestra entera", PREGUNTAR, True, riesgo="medio",
                       vuelta="Se apaga, se borra o vuelve a la versión anterior cuando quieras"),
    "sumar": Categoria("Sumar skills y conectores", "Guías para hacer mejor algo, y conexiones con otros servicios. Te muestra de dónde salen y qué traen", PREGUNTAR, True, riesgo="medio",
                       vuelta="Se apagan o se quitan en Habilidades"),
    "propio": Categoria("Cambiar mi código", "Usar un cambio en el programa de ORION, ya probado aparte. Te muestra qué líneas cambian", PREGUNTAR, True, riesgo="alto",
                        vuelta="Vuelve solo si algo falla, o cuando se lo pidas. Tus datos no se tocan"),
    "comunicacion": Categoria("Comunicarse por ti", "Enviar, publicar, comprar o aceptar",
                              PREGUNTAR, True, riesgo="alto", vuelta="Una vez hecho, no tiene vuelta"),
    "sensible": Categoria("Información sensible", "Archivos con claves, documentos o datos bancarios",
                          PREGUNTAR, True, riesgo="alto", vuelta="No sale de esta PC"),
    "pregunta": Categoria("Necesito saber cómo sigo", "", PREGUNTAR, oculta=True),
}


# Cuánto hace solo, de un clic. Lo que se confirma siempre queda igual en las tres, y lo que el usuario puso en «nunca», también.
AUTONOMIA = ("cuidadosa", "normal", "total", "sin limites")
# Lo delicado que con «sin límites» se hace sin preguntar: todo esto se puede deshacer, desinstalar o volver atrás. Contraseñas, compras, mensajes, cerraduras
# y estos permisos siguen esperando un clic: ahí un malentendido no tiene arreglo.
_SE_SUELTA = ("borrar", "instalar", "sistema", "consola", "crear", "sumar", "propio")
_SIN_LIMITES = "elegiste «Sin límites»"
_SOLO_MIRAN = ("informacion", "internet", "agenda", "memoria", "sonido", "leer", "conectores")
_NI_EN_TOTAL = ("internet_dudoso",)  # que salga de la PC algo de sus archivos: eso lo decide él, o lo permite a mano

# Cómo se muestran juntas. Las que se confirman siempre van aparte, al final.
_JUNTAS = {"Consultar y organizar": ("informacion", "internet", "internet_dudoso", "leer", "agenda", "memoria", "programar"),
           "Usar la PC": ("abrir", "cerrar", "ventanas", "controles", "pantalla", "sonido", "ajustes", "juegos", "casa"),
           "Archivos y código": ("ordenar", "ordenar_muchos", "descargar", "encerrado", "codigo", "comandos", "extensiones"),
           "Tus conectores": ("conectores", "conectores_cambiar")}
_SIEMPRE = "Lo delicado: siempre espera tu clic"


class Bloqueo(Exception):
    """Algo que ORION no hace nunca, aunque se lo pidan."""


@dataclass(frozen=True)
class Alcance:
    """Sobre qué actúa algo: un programa, una carpeta, un proyecto... Cada herramienta dice el suyo."""
    tipo: str
    valor: str
    texto: str   # cómo se dice: «en Bloc de notas»
    entera: bool = False  # una carpeta que se mueve o se borra con todo lo de adentro
    ofrecer: bool = True  # si se ofrece dejarlo permitido; si no, sirve solo para las reglas que ponga el usuario


@dataclass
class Decision:
    nivel: str
    motivo: str
    categoria: str
    vista: list = field(default_factory=list)
    alcances: list = field(default_factory=list)  # para qué se podría dejar permitido
    regla: str = ""                               # la del usuario que lo permitió


# tipo: (cómo se llama, qué se escribe)
TIPOS = {"programa": ("Un programa", "Por ejemplo whatsapp.exe"), "carpeta": ("Una carpeta", "Con su ruta completa"),
         "sitio": ("Un sitio web", "Por ejemplo youtube.com"), "herramienta": ("Una sola acción", ""),
         "proyecto": ("Un proyecto", ""), "comando": ("Un comando", ""), "dispositivo": ("Un aparato de la casa", ""), "conector": ("Un conector", "")}
DURACIONES = {"hora": "una hora", "hoy": "por hoy", "siempre": "siempre"}


def _vence(duracion):
    if duracion not in DURACIONES:
        raise ValueError("esa duración no existe")
    hasta = {"hora": datetime.now() + timedelta(hours=1), "hoy": datetime.now().replace(hour=23, minute=59, second=59)}.get(duracion)
    return hasta.isoformat(timespec="seconds") if hasta else ""


def _toca(regla, alcance):
    if regla["tipo"] != alcance.tipo:
        return False
    if alcance.tipo == "carpeta":
        suya, esa = Path(regla["valor"]), Path(alcance.valor)
        return esa == suya or suya in esa.parents or (regla["nivel"] == BLOQUEADA and alcance.entera and esa in suya.parents)
    if alcance.tipo == "sitio":
        return alcance.valor == regla["valor"] or alcance.valor.endswith("." + regla["valor"])
    return normal(regla["valor"]) == normal(alcance.valor)


class Permisos:
    def __init__(self, archivo, avisar):
        self._archivo = archivo
        self._avisar = avisar  # manda un evento a la ventana
        self.prohibido = lambda herramienta: ""  # lo pone el modo privado: por qué esa no se puede usar ahora
        self._candado = threading.Lock()
        self._pendientes = {}
        self._ultimo = 0
        guardado = leer(archivo)
        self._propios = {c: n for c, n in guardado.items() if self._valido(c, n)}
        self._libre = guardado.get("libre") if isinstance(guardado.get("libre"), str) else ""  # hasta cuándo, o «siempre»
        reglas = guardado.get("reglas") if isinstance(guardado.get("reglas"), list) else []
        self._reglas = [r for r in reglas if self._regla_valida(r)]

    @staticmethod
    def _valido(categoria, nivel):
        c = CATEGORIAS.get(categoria)
        return c is not None and not c.oculta and nivel in _ORDEN and not (c.siempre_pregunta and nivel == PERMITIDA)

    def nivel(self, categoria):
        return self._propios.get(categoria, CATEGORIAS[categoria].nivel)

    def lista(self):
        orden = [(g, n) for g, juntas in _JUNTAS.items() for n in juntas] + [(_SIEMPRE, n) for n, c in CATEGORIAS.items() if c.siempre_pregunta]
        return [{"categoria": n, "titulo": CATEGORIAS[n].titulo, "detalle": CATEGORIAS[n].detalle, "nivel": self.nivel(n), "grupo": g,
                 "siempre_pregunta": CATEGORIAS[n].siempre_pregunta} for g, n in orden]

    @staticmethod
    def _de_autonomia(cual):
        """{categoría: nivel}, de las que no se confirman siempre."""
        libres = {n: c for n, c in CATEGORIAS.items() if not c.oculta and not c.siempre_pregunta}
        if cual in ("total", "sin limites"):
            return {n: c.nivel if n in _NI_EN_TOTAL else PERMITIDA for n, c in libres.items()}
        return {n: c.nivel if cual == "normal" else PERMITIDA if n in _SOLO_MIRAN else PREGUNTAR for n, c in libres.items()}

    def autonomia(self):
        """Cuál es la de ahora, o nada si el usuario las eligió de a una."""
        if self.libre():
            return "sin limites"
        return next((x for x in ("normal", "total", "cuidadosa") if all(self.nivel(n) in (nivel, BLOQUEADA) for n, nivel in self._de_autonomia(x).items())), "")

    def libre(self):
        """Hasta cuándo hace también lo delicado sin preguntar: una hora, «siempre», o «» si no."""
        return self._libre if self._libre == "siempre" or self._libre > datetime.now().isoformat(timespec="seconds") else ""

    def _suelta(self, categoria, herramienta, args, trabajo):
        """Si esto delicado se hace sin preguntar. Tiene que haberlo pedido el usuario en esta PC, y tener vuelta atrás."""
        if categoria not in _SE_SUELTA or not self.libre() or trabajo.ajeno or trabajo.web or trabajo.datos.get("celular"):
            return False
        if categoria == "borrar":
            return herramienta.nombre == "borrar_archivos"  # va a la Papelera. El botón «Eliminar» de un programa, no
        if categoria == "consola" and herramienta.nombre == "consola":
            from seguridad.consola import sin_vuelta
            return not sin_vuelta(args.get("comando", ""))
        return True

    def poner_autonomia(self, cual, duracion="siempre"):
        """Solo con un clic del usuario, como cambiar()."""
        if cual not in AUTONOMIA:
            raise ValueError("esa autonomía no existe")
        self._libre = (_vence(duracion) or "siempre") if cual == "sin limites" else ""
        self._propios |= {n: nivel for n, nivel in self._de_autonomia(cual).items() if self.nivel(n) != BLOQUEADA}
        self._guardar()

    def cambiar(self, categoria, nivel):
        """Solo con un clic del usuario: el de la ventana, o el de la tarjeta donde confirma lo que pidió por el chat."""
        if not self._valido(categoria, nivel):
            raise ValueError("esa categoría siempre pide confirmación")
        self._propios[categoria] = nivel
        self._guardar()

    def _guardar(self):
        escribir(self._archivo, {**self._propios, "reglas": self._reglas, **({"libre": self._libre} if self._libre else {})})

    # ---------- Reglas del usuario ----------

    @staticmethod
    def _regla_valida(r):
        return (isinstance(r, dict) and r.get("nivel") in (PERMITIDA, BLOQUEADA) and r.get("tipo") in TIPOS
                and all(isinstance(r.get(c), str) for c in ("valor", "texto", "hasta", "creada")) and r["valor"].strip() != ""
                and (r.get("categoria") is None and r["nivel"] == BLOQUEADA or r.get("categoria") in CATEGORIAS)
                # Ni escribiéndola a mano en el archivo se deja permitido lo que se confirma cada vez.
                and not (r["nivel"] == PERMITIDA and (CATEGORIAS[r["categoria"]].siempre_pregunta or CATEGORIAS[r["categoria"]].oculta)))

    def reglas(self):
        """Las que siguen valiendo, la más nueva primero."""
        with self._candado:
            ahora = datetime.now().isoformat(timespec="seconds")
            vigentes = [r for r in self._reglas if not r["hasta"] or r["hasta"] > ahora]
            if len(vigentes) != len(self._reglas):
                self._reglas = vigentes
                self._guardar()
            return [dict(r) for r in reversed(vigentes)]

    def vedadas(self):
        """Carpetas que el usuario no quiere que se miren: tampoco aparecen al buscar."""
        return [Path(r["valor"]) for r in self.reglas()
                if r["tipo"] == "carpeta" and r["nivel"] == BLOQUEADA and r["categoria"] in (None, "leer")]

    def agregar_regla(self, nivel, categoria, tipo, valor, texto="", duracion="siempre"):
        """Solo con un clic del usuario: en una tarjeta de permiso o en la lista de reglas."""
        valor = str(valor).strip()
        if not valor:
            raise ValueError("falta decir para qué es la regla")
        if tipo == "sitio":
            valor = valor.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        if tipo == "programa":
            valor = valor.lower() if valor.lower().endswith(".exe") else valor.lower() + ".exe"
        if tipo == "carpeta" and not Path(valor).is_dir():
            raise ValueError("esa carpeta no existe")
        nueva = {"nivel": nivel, "categoria": categoria, "tipo": tipo, "valor": valor, "texto": str(texto).strip()[:200] or valor,
                 "hasta": _vence(duracion), "creada": datetime.now().isoformat(timespec="seconds")}
        if not self._regla_valida(nueva):
            raise ValueError("esa regla no se puede poner")
        with self._candado:
            iguales = ("nivel", "categoria", "tipo", "valor")
            self._reglas = [r for r in self._reglas if any(r[c] != nueva[c] for c in iguales)]
            nueva["id"] = max([r.get("id", 0) for r in self._reglas], default=0) + 1
            self._reglas = [*self._reglas, nueva][-300:]
            self._guardar()
        return nueva["id"]

    def quitar_regla(self, id):
        with self._candado:
            self._reglas = [r for r in self._reglas if r.get("id") != id]
            self._guardar()

    # ---------- Decidir ----------

    def evaluar(self, herramienta, args, trabajo):
        privado = self.prohibido(herramienta.nombre)
        if privado:
            return Decision(BLOQUEADA, privado, "bloqueo")
        try:
            categoria = herramienta.categoria
            if callable(categoria):
                categoria = categoria(**args)
            c, nivel = CATEGORIAS[categoria], self.nivel(categoria)
            reglas = [r for r in self.reglas() if r["categoria"] in (None, categoria)]
            alcances = [Alcance("herramienta", herramienta.nombre, "esta misma acción")]
            if herramienta.alcance and (reglas or nivel != PERMITIDA or trabajo.ajeno):
                alcances = [*herramienta.alcance(**args), *alcances]
        except Bloqueo as e:
            return Decision(BLOQUEADA, str(e), "bloqueo")
        motivo = c.titulo
        prohibe = next((r for r in reglas if r["nivel"] == BLOQUEADA and any(_toca(r, a) for a in alcances)), None)
        if prohibe:
            return Decision(BLOQUEADA, f"Una regla tuya lo bloquea: {prohibe['texto']}", categoria)
        if nivel == BLOQUEADA:
            return Decision(BLOQUEADA, f"«{c.titulo}» está bloqueado en tus permisos", categoria)
        if nivel == PREGUNTAR and self._suelta(categoria, herramienta, args, trabajo):
            return Decision(PERMITIDA, motivo, categoria, regla=_SIN_LIMITES)
        # «Abrí el informe» sigue siendo un pedido del usuario aunque antes se haya leído el informe.
        ajeno = bool(c.ojo_si_es_ajeno and trabajo.ajeno and not (herramienta.nombrado and herramienta.nombrado(**args)))
        if nivel == PERMITIDA and (ajeno or c.ojo_si_es_web and trabajo.web):
            nivel = PREGUNTAR
            motivo = f"Antes leí contenido de afuera ({trabajo.ajeno or trabajo.web}), así que confirmo contigo"
        if nivel == PREGUNTAR and not c.siempre_pregunta:
            if categoria in trabajo.autorizadas or (
                    # Lo que venía dado con la rutina no le sirve al modelo después de leer algo de afuera.
                    categoria in trabajo.previas and (trabajo.paso_fijo or not trabajo.ajeno)):
                return Decision(PERMITIDA, motivo, categoria)
            permite = self._la_que_permite(reglas, alcances, ajeno)
            if permite and not (c.ojo_si_es_web and trabajo.web):
                return Decision(PERMITIDA, motivo, categoria, regla=permite["texto"])
            if permite:
                motivo = f"Antes leí páginas de internet ({trabajo.web}), así que confirmo contigo"
        # Con contenido de afuera de por medio, solo se ofrece dejar permitido algo exacto.
        ofrecer = [] if nivel != PREGUNTAR or c.siempre_pregunta or c.oculta or (c.ojo_si_es_web and trabajo.web) else [
            a for a in alcances if a.ofrecer and (not ajeno or a.tipo == "comando") and (a.tipo != "herramienta" or not c.de_a_una)
            and sum(b.tipo == a.tipo for b in alcances) == 1]
        return Decision(nivel, motivo, categoria, alcances=ofrecer)

    @staticmethod
    def _la_que_permite(reglas, alcances, ajeno):
        """Tiene que cubrir todo lo que se va a tocar. Si hay contenido de afuera, solo vale una por un comando exacto."""
        for r in reglas:
            suyos = [a for a in alcances if a.tipo == r["tipo"]]
            if r["nivel"] == PERMITIDA and suyos and all(_toca(r, a) for a in suyos) and (not ajeno or r["tipo"] == "comando"):
                return r
        return None

    # ---------- Confirmaciones ----------

    def confirmar(self, decision, accion, trabajo, espera=180):
        """Muestra la tarjeta de permiso y espera la respuesta: True, False, o None si nadie contestó."""
        c = CATEGORIAS[decision.categoria]
        with self._candado:
            self._ultimo += 1
            id = self._ultimo
            pregunta = {"id": id, "trabajo": trabajo.id, "accion": accion, "motivo": decision.motivo,
                        "vista": decision.vista, "categoria": decision.categoria, "tipo_de_accion": c.titulo, "riesgo": c.riesgo, "vuelta": c.vuelta,
                        "para_todo": not c.siempre_pregunta and not c.oculta and not c.de_a_una,
                        "reglas": [a.texto for a in decision.alcances], "espera": espera}
            evento, limite = threading.Event(), time.monotonic() + espera
            self._pendientes[id] = {"pregunta": pregunta, "evento": evento, "respuesta": None, "alcances": decision.alcances, "limite": limite}
        try:
            with trabajo.esperando_permiso():
                self._avisar({"tipo": "permiso", **pregunta})
                while not evento.wait(0.2):
                    trabajo.comprobar()
                    if time.monotonic() > limite:
                        return None
        finally:
            with self._candado:
                respuesta = self._pendientes.pop(id)["respuesta"]
            self._avisar({"tipo": "permiso_cerrado", "id": id, "trabajo": trabajo.id,
                          "respuesta": respuesta or "sin respuesta"})
        if respuesta == "todo" and pregunta["para_todo"]:
            trabajo.autorizadas.add(decision.categoria)
        return respuesta in ("si", "todo")

    def preguntar(self, texto, vista, trabajo, espera=600):
        """Una pregunta de sí o no que no es un permiso: True, False, o None si nadie contestó."""
        return self.confirmar(Decision(PREGUNTAR, CATEGORIAS["pregunta"].titulo, "pregunta", vista), texto, trabajo, espera)

    def responder(self, id, respuesta, regla=None, duracion="siempre"):
        """Solo lo llama la ventana, con el clic del usuario. regla: cuál de las ofrecidas dejar permitida, además de decir que sí."""
        if respuesta not in ("si", "no", "todo"):
            raise ValueError("respuesta desconocida")
        with self._candado:
            p = self._pendientes.get(id)
        if not p:
            raise ValueError("ese permiso ya venció")
        if respuesta == "si" and regla is not None:
            if type(regla) is not int or not 0 <= regla < len(p["alcances"]):
                raise ValueError("eso no se puede dejar permitido")
            a, categoria = p["alcances"][regla], p["pregunta"]["categoria"]
            que = p["pregunta"]["vista"][0] if a.tipo == "comando" and p["pregunta"]["vista"] else CATEGORIAS[categoria].titulo
            self.agregar_regla(PERMITIDA, categoria, a.tipo, a.valor, f"{que}: {a.texto}", duracion)
        with self._candado:
            p["respuesta"] = respuesta
            p["evento"].set()

    def pendientes(self):
        with self._candado:
            return [{**p["pregunta"], "espera": max(0, round(p["limite"] - time.monotonic()))} for p in self._pendientes.values() if p["respuesta"] is None]
