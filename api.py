"""Lo que la ventana le puede pedir a ORION. Cada función con @ruta es una dirección del servidor."""

import inspect
import json
import logging
import os
import re
import secrets
import subprocess
import threading
import time
from datetime import date, timedelta
from dataclasses import asdict
from pathlib import Path

import actualizar
import autocodigo
import conectores
import diagnostico
import idiomas
import impacto
import lugares
import propio
import red
import skills
import visor
from ajustes import CARPETA, VERSION, cargar_claves, clave, guardar_clave
from cerebro import nubes, proyectos, rutinas
from cerebro import inicio as mesa
from cerebro.habilidades import ESPECIALIDADES
from cerebro.percepcion import saludo
from cerebro.trabajos import DE_FONDO, URGENCIA, Cancelado, Trabajo
from componentes import Cancelada, Preparador
from fechas import REPETIR, UNA_SEMANA, interpretar
from herramientas import ESPECIALISTAS, base, de_quien, titulo
from herramientas import autocodigo as mi_codigo, programas, proyectos as comandos
from laboratorio import CATEGORIAS as PRUEBAS, NIVELES, banco, evolucion
from laboratorio.evaluaciones import TIPOS as EVALUACIONES
from memoria import LETRAS, ahora, normal
from modelos import como_entra, uso_por_dia
from seguridad.permisos import CATEGORIAS, DURACIONES, TIPOS
from seguridad.registro import en_palabras
from web import catalogos, paginas
from windows import abrir, carpetas, credenciales, dialogos, equipo, inicio, medicion, salud, ventanas

_rutas = {}
_ATAJOS = {"atajo_parada", "atajo_hablar"}


def ruta(f):
    _rutas[f.__name__] = f
    return f


def _o_nada(pedir):
    """Lo que es un detalle de la ventana. Si falla se anota y va vacío: por un adorno no puede quedar sin abrir."""
    try:
        return pedir()
    except Exception:
        logging.exception("Al abrir la ventana")
        return []


class Api:
    def __init__(self, orion, canal, programa):
        """programa: lo que solo puede hacer el programa entero (mostrar(), salir(), poner_atajo())."""
        self.j, self.canal, self.programa = orion, canal, programa
        self._tarea = None      # descarga, reparación o medición en curso: de a una
        self._candado = threading.Lock()
        self._miradas = {}      # lo que se está mostrando antes de sumarlo
        self._hallados = []     # los programas de la carpeta que eligió, para que marque cuáles suma
        self.visor = visor.Visor(orion)  # el panel de archivos del chat
        self._calento = -1e9    # cuándo se empezó a preparar todo porque lo llamaron
        orion.parada.al_parar(self.cancelar_tarea)

    def atender(self, nombre, datos):
        f = _rutas.get(nombre)
        if not f or not isinstance(datos, dict):
            raise ValueError("ese pedido no existe")
        try:
            inspect.signature(f).bind(self, **datos)
        except TypeError:
            raise ValueError("al pedido le falta o le sobra algo") from None
        return f(self, **datos)

    # ---------- Estado ----------

    @ruta
    def estado(self):
        """Todo lo que la ventana necesita para dibujarse. Después se entera de los cambios por el canal."""
        n = self.canal.numero  # primero: lo que pase mientras tanto llega igual como evento
        j = self.j
        return {
            "n": n, "version": VERSION, "idioma": j.idioma, "saludo": saludo(),
            "perfil_voz": j.ajustes.perfil_voz.is_file(),
            "nombre": j.ajustes["nombre"] or os.environ.get("USERNAME", "").split(" ")[0].capitalize(),
            "trabajos": [{"id": t.id, "pedido": t.pedido, "origen": t.origen, "estado": t.estado, "simulado": t.simulado, "solo": t.solo,
                          "por": t.datos.get("por", ""), "plan": asdict(t.plan) if t.plan else None} for t in j.trabajos.activos()],
            "permisos": j.permisos.pendientes(), "agenda": self.agenda(), "gaming": j.gaming.estado(),
            "parada": j.parada.activa, "ajustes": j.ajustes.editables(), "charla": j.memoria.esta_charla(),
            "arranque": inicio.leer(), "oido": j.oido.disponible, "boca": j.boca.disponible, "ficha": equipo.ficha(),
            "bolita": self.programa.bolita.contar(), "sin_ver": _o_nada(j.trabajos.sin_ver), "ensenanza": j.ensenanza.estado(), "frecuentes": _o_nada(j.habitos.frecuentes)}

    @ruta
    def textos(self):
        """El idioma de la ventana, y su catálogo si no es español. Se pide antes que nada."""
        return idiomas.catalogo()

    @ruta
    def equipo(self):
        return equipo.estado()

    @ruta
    def pulso(self):
        """Lo que se usa ahora, y si el modelo está ocupando la placa."""
        return {**equipo.pulso(), "modelo": self.j.motores.local.en_memoria()}

    @ruta
    def soltar_modelo(self):
        """Deja libre la memoria de video ya, sin esperar a que se cumpla el tiempo."""
        if any(t.estado != "esperando" for t in self.j.trabajos.activos()):
            raise ValueError("lo estoy usando: espera a que termine")
        self.j.motores.local.soltar()

    @ruta
    def procesos(self):
        return equipo.los_que_mas_usan(6)

    @ruta
    def diagnostico(self):
        """Si a ORION le falta algo para andar."""
        return {"filas": diagnostico.revisar(self.j)}

    @ruta
    def salud(self):
        """Los problemas de la PC, por área. Tarda unos segundos: mide de verdad."""
        return {"areas": {a: [asdict(h) for h in hallados] for a, hallados in salud.revisar().items()}}

    @ruta
    def mediciones(self):
        return {"mediciones": self.j.mediciones.lista(), "medidas": medicion.MEDIDAS}

    @ruta
    def medir(self, nombre, tipo, segundos=60):
        if type(segundos) is not int:
            raise ValueError("los segundos van en números enteros")
        titulo = f"Medir «{nombre}»"
        self._en_segundo_plano(titulo, lambda cancelado: self.j.mediciones.medir(nombre, tipo, segundos, self._seguir(cancelado)))

    @ruta
    def medicion_borrar(self, id):
        self.j.mediciones.borrar(id)

    @ruta
    def mediciones_comparar(self, antes, despues):
        return self.j.mediciones.comparar(antes, despues)

    # ---------- Pedidos ----------

    @ruta
    def pedir(self, texto, voz=False, motor=None, simular=False, oido=0, suelto=False, adjuntos=(), envio=None):
        """oido: los segundos que tardó en entender el audio, para medir la espera completa. suelto: seguía escuchando después de contestar, y nadie lo nombró."""
        if len(texto) > 20000:
            raise ValueError("ese mensaje es demasiado largo")
        if motor not in (None, *self.j.motores.nombres()):
            raise ValueError("ese motor no existe")
        escuchar = {"oido": min(float(oido), 60.0)} if isinstance(oido, (int, float)) and oido > 0 else {}
        if type(envio) is int and 0 < envio < 2**53:
            escuchar["envio"] = envio
        return self.j.pedir(texto, simular is True, voz=bool(voz), **({"motor": motor} if motor else {}), **escuchar, **({"suelto": True} if suelto is True else {}),
                            **(self.j.adjuntos.dar([x for x in adjuntos if isinstance(x, int)]) if isinstance(adjuntos, list) and adjuntos else {}))

    # ---------- Lo que le pasan a la charla ----------

    @ruta
    def adjuntar(self, que="archivos"):
        """Lo elige el usuario en un cuadro de Windows: con eso queda autorizado para esta charla."""
        rutas = [dialogos.elegir_carpeta("Elige la carpeta o el proyecto que me quieres pasar", self._dueno())] if que == "carpeta" else \
            dialogos.elegir_archivos("Elige los archivos que me quieres pasar", self._dueno())
        listos, fallas = [], []
        for x in filter(None, rutas):
            try:
                listos.append(self.j.adjuntos.sumar(x))
            except ValueError as e:
                fallas.append(f"{str(e)[:1].upper()}{str(e)[1:]}.")
        return {"adjuntos": listos, "fallas": fallas}

    @ruta
    def adjunto_ubicar(self, nombre, tamano=0, fecha=0, adentro=None):
        """Lo que se arrastró a la ventana: si se encuentra el original, se usa ese."""
        if adentro is not None and not (isinstance(adentro, list) and all(isinstance(x, str) for x in adentro)):
            raise ValueError("eso no es una carpeta")
        return {"adjunto": self.j.adjuntos.ubicar(str(nombre), float(tamano), float(fecha), adentro)}

    @ruta
    def adjunto_quitar(self, id):
        self.j.adjuntos.quitar(id)

    def recibir(self, contenido, nombre):
        """No es una ruta común: el archivo llega sin pasar por JSON."""
        return self.j.adjuntos.recibir(nombre, contenido)

    @ruta
    def cancelar(self, id=None):
        return {"cancelados": self.j.trabajos.cancelar(id)}

    @ruta
    def detener(self):
        self.j.parada.detener("el botón de emergencia")

    @ruta
    def reanudar(self):
        self.j.parada.reanudar()

    @ruta
    def confirmar(self, id, respuesta, regla=None, duracion="siempre"):
        self.j.permisos.responder(id, respuesta, regla, duracion)

    @ruta
    def charla_nueva(self):
        self.j.trabajos.cancelar_charla()
        self.j.cerebro.charla_nueva()
        self.j.adjuntos.olvidar()

    @ruta
    def valorar(self, id, valor, nota=""):
        """Si lo que hizo estuvo bien (1) o mal (-1)."""
        self.j.opinar(id, valor, str(nota))

    @ruta
    def celular(self):
        """Si está encendido lo de hablarle desde el celular, por qué no, y cuáles están sumados."""
        return self.j.celular.estado()

    @ruta
    def celular_sumar(self):
        return self.j.celular.sumar()

    @ruta
    def celular_quitar(self, id):
        self.j.celular.quitar(str(id))

    @ruta
    def correcciones(self):
        """Lo que le dijeron que hizo mal, y qué sirvió después."""
        return {"correcciones": self.j.habilidades.correcciones.lista()}

    @ruta
    def correccion_olvidar(self, id):
        self.j.habilidades.correcciones.olvidar(id)
        self.j.memoria.respaldar(ya=True)

    @ruta
    def calentar(self, voz=False):
        """El usuario empezó a escribir o a hablar: mientras termina, se cargan el modelo y, si va a contestar en voz alta, la voz."""
        if voz is True:
            threading.Thread(target=self.j.boca.preparar, daemon=True).start()
        if not self.j.gaming.activo and self.j.ajustes["motor"] == "local":
            threading.Thread(target=self.j.cerebro.calentar, daemon=True).start()

    # ---------- Misiones ----------

    @ruta
    def misiones(self):
        """Lo que va por su cuenta: en marcha, en cola, en pausa y lo último que terminó."""
        return {"misiones": self.j.trabajos.historial(40, *DE_FONDO)}

    @ruta
    def mision_crear(self, objetivo, minutos=0, prioridad="normal"):
        objetivo = " ".join(str(objetivo).split())
        if not objetivo or len(objetivo) > 4000:
            raise ValueError("escribe qué tengo que lograr, en menos de 4000 letras")
        if type(minutos) is not int or not 0 <= minutos <= UNA_SEMANA or prioridad not in URGENCIA:
            raise ValueError("el tiempo va de 0 minutos a una semana, y la prioridad es alta, normal o baja")
        return {"id": self.j.trabajos.encolar(objetivo, minutos=minutos, prioridad=URGENCIA[prioridad])}

    @ruta
    def mision(self, id, accion):
        if accion not in ("pausar", "seguir", "cancelar"):
            raise ValueError("eso no se puede hacer con una misión")
        if not getattr(self.j.trabajos, accion)(int(id)):
            raise ValueError(f"esa misión ya no se puede {accion}")

    @ruta
    def vistos(self):
        self.j.trabajos.marcar_vistos()

    # ---------- Rutinas y modo enseñanza ----------

    @ruta
    def inicio_panel(self):
        p = self.j.proyectos.activo
        return {"espacios": [e for r in self.j.rutinas.lista() if (e := mesa.espacio(r))],
                "proyecto": {"nombre": p["nombre"], "id": p["id"], "notas": self.j.proyectos.notas(p["id"], 2)} if p else None}

    @ruta
    def inicio_ventanas(self):
        return mesa.escritorio()

    @ruta
    def espacio_guardar(self, nombre, frase, filas, id=None):
        return {"id": mesa.guardar(self.j.rutinas, nombre, frase, filas, id)}

    @ruta
    def espacio_preparar(self, id):
        e = mesa.espacio(self.j.rutinas.una(id))
        if not e or not e["activa"]:
            raise ValueError("revisa el espacio en Rutinas")
        mesa.validar(e["ventanas"])
        return {"trabajo": self.j.rutinas.lanzar(id).id}

    @ruta
    def inicio_descargas(self):
        return {"archivos": mesa.archivos.vista_descargas()}

    @ruta
    def inicio_ordenar(self, seleccion):
        return {"trabajo": mesa.ordenar(self.j.trabajos, seleccion).id}

    @ruta
    def inicio_nota(self, id, texto):
        if not self.j.memoria.guarda():
            raise ValueError("en modo privado no guardo notas")
        if (self.j.proyectos.activo or {}).get("id") != id:
            raise ValueError("el proyecto activo cambió")
        self.j.proyectos.anotar(id, texto)
        self.canal.avisar({"tipo": "proyectos"})

    @ruta
    def rutinas(self):
        """Las del usuario, y todo lo que el editor ofrece para armarlas."""
        return {"rutinas": [{**r, "por_que": rutinas.por_que(r)} for r in self.j.rutinas.lista()], **rutinas.catalogo()}

    @ruta
    def rutina_guardar(self, datos, id=None):
        return {"id": self.j.rutinas.guardar(datos, id)}

    @ruta
    def rutina_borrar(self, id):
        self.j.rutinas.borrar(id)

    @ruta
    def rutina_activar(self, id, activa):
        self.j.rutinas.activar(id, activa is True)

    @ruta
    def rutina_lanzar(self, id, simulado=False):
        return {"trabajo": self.j.rutinas.lanzar(id, simulado=simulado is True).id}

    @ruta
    def rutina_probar(self, datos, id=None):
        """Lo que haría la que está en el editor, sin guardarla ni tocar nada."""
        return {"trabajo": self.j.rutinas.probar(datos, id).id}

    @ruta
    def ensenanza(self, activa, nombre=""):
        if activa is True:
            self.j.ensenar(str(nombre)[:80])
        else:
            self.j.ensenanza.terminar()
        return self.j.ensenanza.estado()

    # ---------- Habilidades ----------

    @ruta
    def habilidades(self, texto=""):
        h = self.j.habilidades
        return {"habilidades": h.lista(texto), "revisar": h.para_revisar(), "especialidades": ESPECIALIDADES}

    @ruta
    def habilidad_guardar(self, datos, id=None):
        return {"id": self.j.habilidades.guardar(datos, id)}

    @ruta
    def habilidad_activar(self, id, activa):
        self.j.habilidades.activar(id, activa is True)

    @ruta
    def habilidad_autorizar(self, id, si):
        self.j.habilidades.autorizar(id, si is True)

    @ruta
    def habilidad_borrar(self, id):
        self.j.habilidades.borrar(id)

    @ruta
    def habilidad_usar(self, id, simulado=False):
        return {"trabajo": self.j.usar_habilidad(id, simulado is True).id}

    @ruta
    def habilidad_versiones(self, id):
        return {"versiones": self.j.habilidades.versiones(id)}

    @ruta
    def habilidad_restaurar(self, id, version):
        self.j.habilidades.restaurar(id, version)

    @ruta
    def habilidades_exportar(self, ids=None):
        datos = self.j.habilidades.exportar(ids)
        if not datos["habilidades"]:
            raise ValueError("todavía no hay habilidades para guardar")
        donde = dialogos.elegir_archivo("Guardar las habilidades", "habilidades de ORION.json", self._dueno())
        if donde:
            Path(donde).write_text(json.dumps(datos, ensure_ascii=False, indent=1), "utf-8")
        return {"archivo": donde, "cuantas": len(datos["habilidades"])}

    @ruta
    def habilidades_importar(self):
        de = dialogos.elegir_archivo("Elegir un archivo de habilidades de ORION", dueno=self._dueno())
        if not de:
            return {"nuevas": 0, "descartadas": 0}
        if Path(de).stat().st_size > 5_000_000:
            raise ValueError("ese archivo es demasiado grande para ser de habilidades")
        try:
            datos = json.loads(Path(de).read_text("utf-8-sig"))
        except ValueError:
            raise ValueError("ese archivo no es de habilidades de ORION") from None
        return self.j.habilidades.importar(datos)

    # ---------- Investigaciones ----------

    @ruta
    def investigaciones(self, texto=""):
        return {"investigaciones": self.j.investigador.lista(texto)}

    @ruta
    def investigacion(self, id):
        return self.j.investigador.una(id)

    @ruta
    def investigacion_borrar(self, id):
        self.j.investigador.borrar(id)

    @ruta
    def enlace(self, url):
        """Una fuente que el usuario quiere mirar: se abre en su navegador, no en esta ventana."""
        abrir.pagina(paginas.direccion(str(url)))

    @ruta
    def mostrar_archivo(self, ruta):
        """Algo que hizo ORION, marcado en su carpeta."""
        abrir.en_su_carpeta(self.j.adjuntos.archivo(str(ruta)) or carpetas.ubicar(str(ruta), {
            **carpetas.autorizadas(self.j.ajustes["carpetas"]), **self.j.proyectos.carpetas(), **self.j.adjuntos.carpetas()}))

    # ---------- El panel de archivos del chat ----------

    @ruta
    def visor_abrir(self, ruta, como_texto=False):
        return self.visor.abrir(ruta, como_texto is True)

    @ruta
    def visor_comparar(self, antes, despues):
        """Compara el borrador en memoria. No abre ni guarda archivos."""
        import cambios
        if not isinstance(antes, str) or not isinstance(despues, str) or len(antes) + len(despues) > 1_000_000:
            raise ValueError("el texto es demasiado grande para compararlo")
        puso, saco, filas = cambios.comparar(antes, despues)
        return {"puso": puso, "saco": saco, "filas": [[s, n, t[:500] + ("…" if len(t) > 500 else "")]
                                                    for s, n, t in filas[:200]], "mas": max(0, len(filas) - 200)}

    @ruta
    def visor_guardar(self, ruta, texto, huella, pisar=False):
        """Lo que el usuario editó y mandó a guardar con el botón."""
        return self.visor.guardar(ruta, texto, huella, pisar is True)

    @ruta
    def visor_nuevo(self, nombre, texto):
        return self.visor.nuevo(nombre, texto)

    @ruta
    def visor_imagen(self, titulo, datos):
        return self.visor.imagen(titulo, datos)

    @ruta
    def visor_adjuntar(self, ruta):
        return self.visor.adjuntar(ruta)

    @ruta
    def visor_programa(self, ruta):
        self.visor.con_su_programa(ruta)

    # ---------- Proyectos ----------

    @ruta
    def proyectos(self):
        activo = self.j.proyectos.activo
        return {"activo": activo["id"] if activo else None, "proyectos": [
            {**p, "existe": Path(p["carpeta"]).is_dir(), "andando": len(comandos.andando(p["id"]))} for p in self.j.proyectos.lista()]}

    @ruta
    def proyecto(self, id):
        """Todo lo de uno: qué usa, su memoria, lo que se fue haciendo, sus copias y lo que está andando."""
        p, base = self.j.proyectos.uno(id), Path(self.j.proyectos.uno(id)["carpeta"])
        existe = base.is_dir()
        return {**p, "existe": existe, **(proyectos.mirar(base) if existe else {}), "estructura": proyectos.estructura(base) if existe else "",
                "notas": self.j.proyectos.notas(id), "respaldos": self.j.proyectos.respaldos(id), "andando": comandos.andando(id),
                "recuerdos": self.j.memoria.filas("SELECT * FROM recuerdos WHERE proyecto = ? ORDER BY cambiado DESC", id)}

    @ruta
    def proyecto_crear(self, nombre="", descripcion=""):
        """La carpeta la elige el usuario en un cuadro de Windows: con eso queda autorizada."""
        elegida = dialogos.elegir_carpeta("Elige la carpeta del proyecto", self._dueno())
        if not elegida:
            return {"id": None}
        id = self.j.proyectos.agregar(str(nombre).strip() or Path(elegida).name, elegida, str(descripcion))
        self.j.proyectos.activar(id)
        return {"id": id}

    @ruta
    def proyecto_guardar(self, id, datos):
        self.j.proyectos.guardar(id, datos)

    @ruta
    def proyecto_borrar(self, id):
        for c in comandos.andando(id):
            comandos.parar(id, c["texto"])
        self.j.proyectos.borrar(id)

    @ruta
    def proyecto_activar(self, id=None):
        self.j.proyectos.activar(id)

    @ruta
    def proyecto_proteger(self, id, carpeta=True):
        """Marca una carpeta o un archivo del proyecto para que ORION no lo modifique nunca."""
        p = self.j.proyectos.uno(id)
        elegido = dialogos.elegir_carpeta(f"Elige qué carpeta de {p['nombre']} no se toca", self._dueno()) if carpeta is True else \
            dialogos.elegir_archivo(f"Elige qué archivo de {p['nombre']} no se toca", dueno=self._dueno(), extension="*")
        if elegido:
            elegido, base = Path(elegido).resolve(), Path(p["carpeta"])
            if base not in elegido.parents:
                raise ValueError(f"eso no está dentro de {p['nombre']}")
            self.j.proyectos.guardar(id, {"protegidos": [*p["protegidos"], elegido.relative_to(base).as_posix()]})
        return {"protegidos": self.j.proyectos.uno(id)["protegidos"]}

    @ruta
    def proyecto_abrir(self, id):
        abrir.archivo(self.j.proyectos.uno(id)["carpeta"])

    @ruta
    def proyecto_detener(self, id, comando):
        comandos.parar(id, comando)

    @ruta
    def proyecto_respaldar(self, id):
        self._en_segundo_plano(f"Copia de {self.j.proyectos.uno(id)['nombre']}",
                               lambda cancelado: self.j.proyectos.respaldar(id, self._seguir(cancelado)))

    @ruta
    def proyecto_restaurar(self, id, archivo):
        """Pone los archivos como estaban en esa copia. Antes guarda otra de cómo están ahora."""
        if comandos.andando(id):
            raise ValueError("primero detén lo que está andando en ese proyecto")
        self._en_segundo_plano(f"Restaurar {self.j.proyectos.uno(id)['nombre']}", lambda _: self.j.proyectos.restaurar(id, str(archivo)))

    # ---------- Especialistas y extensiones ----------

    @ruta
    def especialistas(self):
        apagados, suyas = self.j.ajustes["especialistas_apagados"], {}
        for h in base.todas.values():
            suyas.setdefault(de_quien(h), []).append({"nombre": h.nombre, "titulo": titulo(h), "detalle": h.descripcion})
        return {"especialistas": [{"id": id, "titulo": t, "detalle": d, "activo": id not in apagados, "herramientas": suyas.get(id, [])}
                                  for id, (t, d, _) in ESPECIALISTAS.items()]}

    @ruta
    def especialista_activar(self, id, activo):
        if id not in ESPECIALISTAS:
            raise ValueError("ese especialista no existe")
        quedan = [x for x in self.j.ajustes["especialistas_apagados"] if x != id and x in ESPECIALISTAS]
        self.j.ajustes.cambiar("especialistas_apagados", quedan if activo is True else [*quedan, id])

    @ruta
    def extensiones(self):
        return self.j.extensiones.lista()

    @ruta
    def extension_instalar(self, ejemplo=None):
        """De un archivo que elige el usuario, o una de las que vienen con ORION. Queda apagada hasta que la active."""
        if ejemplo:
            return {"nombre": self.j.extensiones.instalar_ejemplo(ejemplo)}
        elegido = dialogos.elegir_archivo("Elegir una extensión de ORION", dueno=self._dueno())
        return {"nombre": self.j.extensiones.instalar(Path(elegido)) if elegido else None}

    @ruta
    def extension_activar(self, nombre, activa):
        self.j.extensiones.activar(nombre, activa is True)

    @ruta
    def extension_borrar(self, nombre):
        self.j.extensiones.borrar(nombre)

    @ruta
    def extension_probar(self, nombre):
        self._en_segundo_plano(f"Probar la extensión {nombre}", lambda cancelado: self.j.extensiones.probar(nombre, self._seguir(cancelado)))

    # ---------- Skills y conectores ----------

    def _mostrar(self, que, **datos):
        """Se suma exactamente lo que se mostró: queda acá hasta que el usuario decida."""
        clave = secrets.token_hex(8)
        self._miradas = {clave: que}
        return {"clave": clave, **datos}

    def _lo_mostrado(self, clave):
        if clave not in self._miradas:
            raise ValueError("míralo de nuevo antes de sumarlo")
        return self._miradas[clave]

    @staticmethod
    def _de_afuera(hacer):
        """Lo que sale a internet: si no se puede, es un aviso y no un problema de ORION."""
        try:
            return hacer()
        except (RuntimeError, OSError) as e:
            raise ValueError(str(e) or "no pude conectarme") from None

    def _sumar(self, titulo, hacer):
        """hacer(trabajo) corre aparte, con su tarjeta para ver cómo va y cancelarlo."""
        def correr(cancelado):
            contar = self._contar(titulo)
            t = Trabajo(titulo, "interno", avisar=lambda e: contar({"paso": "", "detalle": e["texto"], "total": None}) if e["tipo"] == "salida" else None)
            threading.Thread(target=lambda: cancelado.wait() and t.cancelar(), daemon=True).start()
            hacer(t)
        self._en_segundo_plano(titulo, correr)

    @ruta
    def skills(self):
        return self.j.skills.lista()

    @ruta
    def skills_buscar(self, que):
        return {"halladas": self._de_afuera(lambda: skills.buscar(str(que).strip()[:200]))}

    @ruta
    def skill_mirar(self, de, cual=""):
        """Qué trae, sin sumarla. de: una dirección, o la ruta que eligió el usuario."""
        try:
            x = self._de_afuera(lambda: skills.traer(str(de), str(cual)))
        except skills.Varias as e:
            return {"varias": e.hay}
        return self._mostrar(x, nombre=x.nombre, vista=self.j.skills.vista(x), texto=x.archivos["SKILL.md"].decode("utf-8", "replace")[:30_000], enlace=x.enlace, esta=self.j.skills.esta(x.nombre))

    @ruta
    def skill_sumar(self, clave):
        x = self._lo_mostrado(clave)
        self._sumar(f"Sumar {x.nombre}", lambda t: self.j.skills.sumar(x, t))

    @ruta
    def skill_leer(self, nombre):
        return {"texto": self.j.skills.texto(nombre)}

    @ruta
    def skill_activar(self, nombre, activa):
        self.j.skills.activar(nombre, activa is True)

    @ruta
    def skill_borrar(self, nombre):
        self.j.skills.borrar(nombre)

    @ruta
    def conectores(self):
        return self.j.conectores.lista()

    @ruta
    def conectores_buscar(self, que):
        return {"hallados": self._de_afuera(lambda: conectores.buscar(str(que).strip()[:200]))}

    @ruta
    def conector_mirar(self, ficha=None, texto="", id="", cual=0):
        """A dónde se conecta o qué corre, y qué pide, sin conectarlo: uno de la lista, lo que pegó el usuario, o uno que ya está."""
        if id:
            ficha = self.j.conectores.ficha(id)
        elif not ficha:
            hay = conectores.leer_configuracion(str(texto))
            if len(hay) > 1 and not cual:
                return {"varios": [x["titulo"] for x in hay]}
            ficha = hay[int(cual)]
        f = conectores.revisar(ficha)
        conocido = next((x for x in conectores.conocidos() if x["url"] == f.get("url")), {})
        ya = self.j.conectores.ya_esta(f)
        return self._mostrar({**f, "palabras": ficha.get("palabras") or conocido.get("palabras", "")}, titulo=f["titulo"], vista=conectores.vista(f), pide=[{**p, "hay": p["nombre"] in (ya or {}).get("secretos", [])} for p in f["pide"]],
                             url=f.get("url", ""), entra=conocido.get("entra", ""), donde=conocido.get("donde", ""), esta=bool(ya))

    @ruta
    def conector_sumar(self, clave, secretos=None, llave=""):
        f = self._lo_mostrado(clave)
        limpios = {str(n): str(v) for n, v in (secretos or {}).items() if v}
        self._sumar(f"Conectar con {f['titulo']}", lambda t: self.j.conectores.sumar(f, t, limpios, str(llave)))

    @ruta
    def conector_activar(self, id, activo, herramienta=None):
        self.j.conectores.activar(id, activo is True, herramienta)

    @ruta
    def conector_aprobar(self, id):
        self.j.conectores.aprobar(id)

    @ruta
    def conector_revisar(self, id):
        self._sumar(f"Revisar {self.j.conectores.ficha(id)['titulo']}", lambda t: self.j.conectores.mirar_de_nuevo(id, t))

    @ruta
    def conector_borrar(self, id):
        self.j.conectores.borrar(id)

    # ---------- Las que programó ORION ----------

    @ruta
    def taller(self):
        return self.j.taller.lista()

    @ruta
    def taller_aprobar(self, nombre):
        self.j.taller.aprobar(nombre)

    @ruta
    def taller_activar(self, nombre, activa):
        self.j.taller.activar(nombre, activa is True)

    @ruta
    def taller_borrar(self, nombre):
        self.j.taller.borrar(nombre)

    @ruta
    def taller_volver(self, nombre, version):
        self.j.taller.volver(nombre, version)

    @ruta
    def taller_probar(self, nombre):
        self._en_segundo_plano(f"Probar {self.j.taller.titulo(nombre)}", lambda cancelado: self.j.taller.probar(nombre, self._seguir(cancelado)))

    # ---------- Las mejoras que se hace ----------

    @ruta
    def mejoras(self):
        return self.j.mejoras.lista()

    @ruta
    def mejora_buscar(self, tema=""):
        self.j.mejoras.buscar(tema)

    @ruta
    def mejora_parar(self):
        self.j.mejoras.parar()

    @ruta
    def mejora_aprobar(self, id):
        self.j.mejoras.aprobar(id)

    @ruta
    def mejora_volver(self, id):
        self.j.mejoras.volver(id)

    @ruta
    def mejora_borrar(self, id):
        self.j.mejoras.borrar(id)

    # ---------- El código que se cambia ----------

    @ruta
    def codigo(self):
        """Qué cambió de su propio código: lo que ya usa, lo que está en la copia sin usar, y cada vez que se cambió."""
        e, copia = propio.estado(), {"existe": autocodigo.hay_copia(), "carpeta": str(autocodigo.lugar())}
        if copia["existe"]:
            try:
                nuevos = autocodigo.pendientes()
                malo, ojo = autocodigo.revisar(nuevos)
                partes = autocodigo.en_lineas(autocodigo.diferencias(nuevos))
                copia |= {"cambios": partes, "problemas": malo if partes else [], "avisos": ojo if partes else [], "huella": autocodigo.firma(nuevos)}
            except (ValueError, OSError) as x:
                copia |= {"cambios": [], "problemas": [str(x)], "avisos": [], "huella": ""}
        editor = autocodigo.editor()
        return {"uso": autocodigo.de_lo_que_uso(), "desde": e["desde"], "a_prueba": e["a_prueba"], "hay_anterior": any(e["anteriores"][-1:]), "historia": e["historia"][::-1][:20],
                "copia": copia, "editor": editor[0] if editor else ""}

    @ruta
    def codigo_preparar(self):
        """Arma la copia, o la pone al día, y la abre."""
        choques = mi_codigo._asegurar()[1]
        mi_codigo.mostrar()
        return {"choques": choques}

    @ruta
    def codigo_usar(self, huella):
        """El usuario vio la diferencia y tocó el botón: se prueba aparte y, si anda, ORION se reinicia con eso. huella: la de lo que vio."""
        if self.j.trabajos.ocupado:
            raise ValueError("espera a que termine lo que estoy haciendo, porque me tengo que reiniciar")

        def hacer(cancelado):
            self._contar("Probar mi código")({"paso": "Lo pruebo aparte, sin tocar nada", "detalle": "", "total": 0})
            if autocodigo.probar(self._seguir(cancelado)) != huella:
                raise ValueError("cambió mientras lo mirabas: revísalo de nuevo")
            autocodigo.usar("Lo aprobaste en la ventana")
            self.j.salir(True)
        self._en_segundo_plano("Probar mi código", hacer)

    @ruta
    def codigo_volver(self, a_fabrica=False):
        propio.volver("lo sacaste", a_fabrica is True)
        self.j.salir(True)

    @ruta
    def codigo_descartar(self):
        return {"archivos": autocodigo.descartar()}

    # ---------- Laboratorio y evolución ----------

    @ruta
    def evolucion(self, dias=30):
        """Cómo viene andando: lo que salió bien, lo que falló y por qué, y qué dicen las pruebas."""
        return evolucion.panorama(self.j, dias)

    @ruta
    def evolucion_exportar(self):
        """El informe técnico, donde elija el usuario. No lleva nada personal."""
        donde = dialogos.elegir_archivo("Guardar el informe técnico", "informe de ORION.md", self._dueno(), "md")
        if donde:
            Path(donde).write_text(evolucion.informe(self.j), "utf-8")
        return {"archivo": donde}

    @ruta
    def laboratorio(self):
        """Lo que se puede evaluar, y con qué."""
        e = self.j.evaluaciones
        return {"pruebas": [{**{c: getattr(p, c) for c in ("id", "titulo", "categoria", "nivel", "basico")}, "formas": len(p.frases)} for p in banco.cargar()],
                "categorias": PRUEBAS, "niveles": NIVELES, "tipos": EVALUACIONES, "opciones": e.opciones(), "duracion": e.duracion(), "en_marcha": e.en_marcha()}

    @ruta
    def evaluacion(self, id):
        return self.j.evaluaciones.una(id)

    @ruta
    def evaluacion_empezar(self, tipo="rapida", casos=(), categoria="", vueltas=1, cambios=None):
        """cambios: otros ajustes para comparar, sin tocar los que se usan."""
        return {"id": self.j.evaluaciones.empezar(tipo, casos, categoria, vueltas, cambios)}

    @ruta
    def evaluacion_parar(self):
        self.j.evaluaciones.parar()

    @ruta
    def evaluacion_borrar(self, id):
        self.j.evaluaciones.borrar(id)

    @ruta
    def evaluacion_aplicar(self, id):
        """Empezar a usar la configuración que se probó."""
        self.j.evaluaciones.aplicar(id)
        return {"ajustes": self.j.ajustes.editables()}

    @ruta
    def evaluacion_volver(self, id):
        self.j.evaluaciones.volver(id)
        return {"ajustes": self.j.ajustes.editables()}

    @ruta
    def evaluaciones_comparar(self, antes, despues):
        return self.j.evaluaciones.comparar(antes, despues)

    # ---------- Oído y voz ----------

    def decir(self, texto, velocidad=1.0, tono=0):
        """No es una ruta común: devuelve el sonido, sin pasar por JSON."""
        if not isinstance(texto, str) or not texto.strip() or len(texto) > 2000:
            raise ValueError("eso no se puede decir en voz alta")
        return self.j.boca.decir(texto, float(velocidad) if isinstance(velocidad, (int, float)) else 1.0,
                                 tono=int(tono) if isinstance(tono, (int, float)) else 0)

    def oir(self, pcm, llamar=False, diciendo="", adelanto=False):
        """No es una ruta común: el audio llega sin pasar por JSON."""
        self._con_microfono()
        r = self.j.oido.oir(pcm, llamar is True, str(diciendo)[:4000], adelanto is True)
        if adelanto is True and r.get("nombrado") and not r.get("eco") and time.monotonic() - self._calento > 20:  # lo llamaron: mientras termina la frase, se va cargando el modelo
            self._calento = time.monotonic()
            self.calentar(voz=True)
        return r

    def _con_microfono(self):
        if self.j.privacidad.sin_microfono:
            raise ValueError("el micrófono está apagado por el modo privado")

    @ruta
    def preparar_oido(self):
        self._con_microfono()
        self.j.oido.preparar()
        return {"disponible": self.j.oido.disponible}

    # ---------- Agenda ----------

    @ruta
    def agenda(self):
        m = self.j.memoria
        return {"tareas": [x for x in m.agenda("tarea") if not x["lista"]], "proximos": m.agenda("recordatorio", "programada"), "notas": m.agenda("nota"),
                "fechas": m.agenda("fecha"), "proyectos": self.j.planes.lista()}

    @ruta
    def agenda_agregar(self, tipo, texto, cuando="", repetir="no"):
        if tipo not in LETRAS or repetir not in REPETIR:
            raise ValueError("no conozco ese tipo de tarea")
        if tipo == "fecha" or (tipo, repetir) == ("recordatorio", "anual"):
            tipo, repetir = "fecha", "anual"
        con_hora = tipo in ("recordatorio", "programada", "fecha")
        if con_hora and not cuando.strip():
            raise ValueError("falta qué día. Por ejemplo: «14 de marzo»" if tipo == "fecha" else "falta cuándo. Por ejemplo: «mañana a las 9» o «en 20 minutos»")
        repetir = repetir if con_hora else "no"
        temprano = (20, 0) if tipo == "tarea" else self.j.habitos.temprano()  # una tarea se puede hacer hasta la noche del día en que vence
        momento = interpretar(cuando, repetir=repetir, temprano=temprano).isoformat() if con_hora or tipo == "tarea" and cuando.strip() else None
        self.j.memoria.agendar(tipo, texto, momento, repetir)
        self.canal.avisar({"tipo": "agenda"})

    @ruta
    def habito(self, clave, acepta):
        """Lo que contestó cuando ORION le ofreció hacer solo algo que pide siempre a la misma hora."""
        self.j.habitos.contestar(clave, acepta)
        self.canal.avisar({"tipo": "agenda"})

    @ruta
    def agenda_estado(self, id, estado):
        if estado not in ("hecha", "cancelada", "pendiente"):
            raise ValueError("ese estado no existe")
        self.j.memoria.poner_estado(id, estado)
        self.canal.avisar({"tipo": "agenda"})

    @ruta
    def tiempo(self):
        """Cuánto usó la PC y con qué programas."""
        b = self.j.bienestar
        dias, hoy = b.dias(14), date.today()
        return {"dias": [{"dia": d.isoformat(), "segundos": s} for d, s in dias], "seguido": b.seguido,
                **{cual: [{"programa": p, "segundos": s} for p, s in b.programas(hoy - timedelta(days=atras), hoy)] for cual, atras in (("hoy", 0), ("semana", 6))}}

    @ruta
    def tiempo_borrar(self):
        self.j.bienestar.olvidar()

    @ruta
    def pausa_no(self):
        self.j.bienestar.basta_por_hoy()

    @ruta
    def historial(self):
        m = self.j.memoria
        filas = [x for e in ("hecha", "cancelada", "vencida") for x in m.agenda(*LETRAS, estado=e, limite=40)]
        return {"agenda": sorted(filas, key=lambda x: x["terminado"] or "", reverse=True)[:60],
                "trabajos": self.j.trabajos.historial(60)}

    # ---------- Memoria ----------

    @ruta
    def memoria_buscar(self, texto="", proyecto=None):
        """proyecto: solo lo de ese y lo general. Sin él, todo."""
        return {"recuerdos": self.j.memoria.recuerdos(texto, de=proyecto)}

    @ruta
    def memoria_guardar(self, texto, tipo="dato", id=None, proyecto=None):
        """Lo que se escribe a mano es un hecho confirmado."""
        if id is None:
            self.j.memoria.recordar(texto, tipo, proyecto=self.j.proyectos.uno(proyecto)["id"] if proyecto else None)
        else:
            self.j.memoria.corregir(id, texto, True, tipo)

    @ruta
    def memoria_borrar(self, id):
        self.j.memoria.olvidar(id)
        self.j.memoria.respaldar(ya=True)

    @ruta
    def recuerdos_borrar(self):
        """Olvida todo lo que sabía del usuario y de sus proyectos."""
        self.j.memoria.ejecutar("DELETE FROM recuerdos")
        self.j.memoria.respaldar(ya=True)

    @ruta
    def memoria_exportar(self):
        """Todo lo que recuerda, en un archivo que se puede leer. No lleva las charlas."""
        donde = dialogos.elegir_archivo("Guardar una copia de la memoria", "memoria de ORION.json", self._dueno())
        if donde:
            m, nombres = self.j.memoria, {p["id"]: p["nombre"] for p in self.j.proyectos.lista()}
            campos = ("texto", "tipo", "confirmado", "origen", "creado", "cambiado", "proyecto")
            datos = {"que": "memoria de ORION", "fecha": ahora(),
                     "recuerdos": [{**{c: r[c] for c in campos}, "confirmado": bool(r["confirmado"]), "proyecto": nombres.get(r["proyecto"])}
                                   for r in m.recuerdos(limite=100_000)],
                     "agenda": [{c: x[c] for c in ("tipo", "texto", "cuando", "repetir", "creado")} for x in m.agenda(*LETRAS, limite=100_000)],
                     "proyectos": [{"nombre": p["nombre"], "descripcion": p["descripcion"], "estado": p["estado"], "protegidos": p["protegidos"],
                                    "notas": self.j.proyectos.notas(p["id"])} for p in self.j.proyectos.lista()]}
            Path(donde).write_text(json.dumps(datos, ensure_ascii=False, indent=1), "utf-8")
        return {"archivo": donde}

    @ruta
    def charlas(self, texto=""):
        return {"charlas": self.j.memoria.charlas(texto), "actual": self.j.memoria.charla}

    @ruta
    def charla(self, id):
        return {"mensajes": self.j.memoria.una_charla(id)}

    @ruta
    def charla_seguir(self, id):
        """Retoma una guardada, en vez de solo leerla."""
        if not self.j.memoria.guarda():
            raise ValueError("en modo privado no se sigue una charla guardada: sal de él primero")
        if not (mensajes := self.j.memoria.una_charla(id)):
            raise ValueError("esa charla ya no está")
        self.j.trabajos.cancelar_charla()
        self.j.cerebro.seguir_charla(id)
        self.j.adjuntos.olvidar()
        return {"mensajes": mensajes}

    @ruta
    def charla_borrar(self, id):
        if id == self.j.memoria.charla:
            self.j.cerebro.charla_nueva()
        self.j.memoria.borrar_charla(id)
        self.j.memoria.respaldar(ya=True)

    @ruta
    def charlas_borrar(self):
        """Borra todas las conversaciones guardadas. Quedan los recuerdos y las misiones que no terminaron."""
        self.j.trabajos.cancelar_charla()
        self.j.cerebro.borrar_charlas(todas=True)

    # ---------- Registro y permisos ----------

    @ruta
    def registro(self, texto="", cuales=""):
        estados = {"hechas": ("hecho",), "fallaron": ("falló", "cancelado", "interrumpido"), "frenadas": ("bloqueado", "rechazado")}
        return {"acciones": self.j.registro.lista(100, texto, estados.get(cuales, ()))}

    @ruta
    def deshacer(self, id):
        return {"texto": self.j.registro.deshacer(id)}

    @ruta
    def deshacibles(self, trabajo):
        """Qué se desharía de un encargo entero, para mostrarlo antes."""
        return {"acciones": [a["detalle"] for a in self.j.registro.deshacibles(int(trabajo))]}

    @ruta
    def deshacer_trabajo(self, trabajo):
        if self.j.trabajos.andando(int(trabajo)):
            raise ValueError("todavía lo estoy haciendo: cancélalo primero")
        texto = en_palabras(*self.j.registro.deshacer_trabajo(int(trabajo)))
        self.canal.avisar({"tipo": "misiones"})
        return {"texto": texto}

    @ruta
    def permisos(self):
        abiertos = {v.exe: v.programa for v in ventanas.ventanas()}
        return {"categorias": self.j.permisos.lista(), "autonomia": self.j.permisos.autonomia(), "libre": self.j.permisos.libre(), "reglas": self.j.permisos.reglas(), "tipos": TIPOS, "duraciones": DURACIONES,
                "programas": [{"exe": e, "nombre": n} for e, n in sorted(abiertos.items(), key=lambda x: x[1].lower())],
                "proyectos": [{"id": p["id"], "nombre": p["nombre"]} for p in self.j.proyectos.lista()]}

    @ruta
    def regla_agregar(self, nivel, tipo, valor="", categoria=None, duracion="siempre"):
        """Una regla escrita por el usuario. Sin valor, la carpeta se elige en un cuadro de Windows."""
        if tipo not in ("programa", "carpeta", "sitio", "proyecto") or categoria not in (None, *CATEGORIAS):
            raise ValueError("esa regla no se puede poner")
        valor = str(valor).strip()
        if tipo == "carpeta" and not valor:
            valor = dialogos.elegir_carpeta("Elige la carpeta de la regla", self._dueno())
            if not valor:
                return {"id": None}
        if tipo == "carpeta":
            valor = str(Path(valor).resolve())
        nombre = {"proyecto": lambda: f"el proyecto {self.j.proyectos.uno(int(valor))['nombre']}",
                  "carpeta": lambda: f"la carpeta {Path(valor).name}"}.get(tipo, lambda: valor)()
        que = CATEGORIAS[categoria].titulo if categoria else "Todo"
        return {"id": self.j.permisos.agregar_regla(nivel, categoria, tipo, valor, f"{que}: {nombre}", duracion)}

    @ruta
    def regla_borrar(self, id):
        self.j.permisos.quitar_regla(id)

    @ruta
    def permiso_cambiar(self, categoria, nivel):
        self.j.permisos.cambiar(categoria, nivel)

    @ruta
    def autonomia(self, cual, duracion="siempre"):
        """Cuánto hace solo: cambia de una vez todos los permisos que no son de los que se confirman siempre."""
        self.j.permisos.poner_autonomia(cual, duracion)

    @ruta
    def claves(self):
        """Las contraseñas guardadas, sin su valor: eso no vuelve a salir de Windows más que para escribirse en su campo."""
        abiertos = {v.exe: v.programa for v in ventanas.ventanas()}
        return {"claves": credenciales.lista(), "programas": [{"exe": e, "nombre": n} for e, n in sorted(abiertos.items(), key=lambda x: x[1].lower())]}

    @ruta
    def clave_guardar(self, nombre, valor, donde, usuario="", clase="contraseña"):
        credenciales.guardar(nombre, valor, usuario, donde, clase)

    @ruta
    def clave_borrar(self, nombre):
        credenciales.borrar(nombre)

    # ---------- Ajustes ----------

    @ruta
    def voz_importar(self):
        """Solo desde el botón de Ajustes y el selector de Windows."""
        import perfiles_voz
        ruta = dialogos.elegir_archivo("Elige un perfil autorizado de Supertonic 3", dueno=self._dueno())
        if not ruta:
            return {"importada": False}
        perfiles_voz.importar(ruta, self.j.ajustes.perfil_voz)
        self.j.boca.cerrar()
        self.j.poner("voz", "importada")
        return {"importada": True}

    @ruta
    def ajuste(self, clave, valor):
        a = self.j.ajustes
        if clave == "voz" and valor == "importada" and not a.perfil_voz.is_file():
            raise ValueError("primero importa un perfil de voz en Ajustes")
        if clave == "carpetas":
            raise ValueError("las carpetas se agregan con su botón")
        a.validar(clave, valor)
        antes = a[clave]
        if clave in _ATAJOS:
            a.cambiar(clave, valor)
            try:
                self.programa.poner_atajo(clave)
            except ValueError:
                a.cambiar(clave, antes)
                raise
        if clave == "motor" and valor == "claude":
            cargar_claves()  # por si recién agregó la suya
        self.j.poner(clave, valor)
        return {"ajustes": a.editables()}

    @ruta
    def gaming(self, activo):
        self.j.gaming.pedir(activo if activo is None else bool(activo))

    @staticmethod
    def _dueno():
        """La ventana de ORION: los cuadros de Windows se abren delante de ella."""
        return next(iter(ventanas.propias), None)

    @ruta
    def carpeta_agregar(self):
        elegida = dialogos.elegir_carpeta("Elige una carpeta en la que ORION pueda leer y ordenar archivos", self._dueno())
        actuales = self.j.ajustes["carpetas"]
        if elegida:
            nueva = str(carpetas.autorizable(elegida))
            if nueva not in actuales:
                self.j.ajustes.cambiar("carpetas", [*actuales, nueva])
        return {"ajustes": self.j.ajustes.editables()}

    @ruta
    def programas_buscar(self):
        """Los que hay en una carpeta que elige el usuario. Todavía no suma ninguno."""
        elegida = dialogos.elegir_carpeta("Elige la carpeta donde están tus programas", self._dueno())
        puestos = {x["ruta"].lower() for x in self.j.ajustes["programas.propios"]}
        self._hallados = [x for x in abrir.buscar_sueltos(elegida) if x["ruta"].lower() not in puestos] if elegida else []
        return {"carpeta": elegida, "programas": self._hallados}

    @ruta
    def programas_sumar(self, rutas):
        """De los que se acaban de encontrar, los que marcó."""
        elegidos = [x for x in self._hallados if isinstance(rutas, list) and x["ruta"] in rutas]
        if not elegidos:
            raise ValueError("no elegiste ninguno")
        return self._mis_programas([*self.j.ajustes["programas.propios"], *elegidos])

    @ruta
    def programa_nombrar(self, ruta, nombre):
        """Cómo lo llama él: «el generador de bots»."""
        nombre = " ".join(str(nombre).split())[:60]
        if len(nombre) < 2:
            raise ValueError("ese nombre es muy corto")
        return self._mis_programas([{**x, "nombre": nombre} if x["ruta"] == ruta else x for x in self.j.ajustes["programas.propios"]])

    @ruta
    def programa_quitar(self, ruta):
        """Lo saca de la lista. El programa queda donde está."""
        return self._mis_programas([x for x in self.j.ajustes["programas.propios"] if x["ruta"] != ruta])

    def _mis_programas(self, lista):
        self.j.ajustes.cambiar("programas.propios", lista)
        programas.olvidar()
        return {"ajustes": self.j.ajustes.editables()}

    @ruta
    def carpeta_quitar(self, ruta):
        self.j.ajustes.cambiar("carpetas", [c for c in self.j.ajustes["carpetas"] if c != ruta])
        return {"ajustes": self.j.ajustes.editables()}

    @ruta
    def carpetas(self):
        return {"personales": {n: str(p) for n, p in carpetas.personales().items()}, "propias": self.j.ajustes["carpetas"]}

    @ruta
    def abrir_claves(self):
        cargar_claves()  # la crea si falta
        subprocess.Popen(["notepad.exe", str(CARPETA / "claves.env")])

    @ruta
    def nubes(self):
        """Las otras IA por internet: las conocidas, cuál está puesta y cuál tiene su clave. Nunca devuelve la clave."""
        puestas = {f["id"]: f for f in nubes.validar(self.j.ajustes["nubes"])}
        def ver(id, base, f):
            return {"id": id, "nombre": (f or base)["nombre"], "modelo": (f or base).get("modelo", ""), "aca": nubes.en_esta_pc((f or base)["url"]),
                    "sacar": base.get("sacar", ""), "clave": (f or base)["clave"],
                    "puesta": id in puestas, "con_clave": nubes.en_esta_pc((f or base)["url"]) or bool(clave((f or base)["clave"]))}
        conocidas = [ver(id, base, puestas.get(id)) for id, base in nubes.CONOCIDAS.items()]
        aparte = [ver(id, {}, f) for id, f in puestas.items() if id not in nubes.CONOCIDAS]
        return {"conocidas": conocidas, "aparte": aparte, "motor": self.j.ajustes["motor"]}

    @ruta
    def nube_guardar(self, id, modelo="", clave_valor=None, nombre="", url=""):
        """Pone o cambia una nube. Si viene clave_valor, la escribe en claves.env (no se guarda en otro lado)."""
        puestas = [x for x in self.j.ajustes["nubes"] if isinstance(x, dict)]
        if not id:  # una que no está en la lista: su nombre dice cómo se llama por dentro
            id = "-".join(re.findall(r"[a-z0-9]+", normal(nombre)))[:40]
            if not id or id in ("local", "claude", "nube", *nubes.CONOCIDAS) or any(x.get("id") == id for x in puestas):
                raise ValueError("ponle otro nombre: ese falta o ya está usado")
        antes = next((x for x in puestas if x.get("id") == id), {})
        nombre, url = nombre or antes.get("nombre", ""), nubes.direccion(url) or antes.get("url", "")
        entrada = {"id": id, "nombre": nombre, "url": url, "clave": antes.get("clave") or nubes.clave_de(id)}
        ficha = nubes.ficha({**entrada, "modelo": modelo or "?"})  # primero que la dirección valga: recién ahí se guarda la clave
        if clave_valor is not None:
            guardar_clave(ficha["clave"], clave_valor)
        hay = self._modelos_de(ficha)
        if hay and modelo not in hay and (not modelo or modelo == nubes.CONOCIDAS.get(id, {}).get("modelo")):
            modelo = nubes.sugerido(hay)  # el de fábrica ya no existe, o no eligió ninguno
        if not modelo:
            raise ValueError("ábrelo, enciende su servidor y carga un modelo. Después toca Conectar" if nubes.en_esta_pc(ficha["url"]) else "no pude traer la lista de modelos: escribe el nombre del que quieres usar")
        guardar = {"id": id, "modelo": modelo} if id in nubes.CONOCIDAS else {**entrada, "modelo": modelo}
        self.j.ajustes.cambiar("nubes", [*(x for x in puestas if x.get("id") != id), guardar])
        self.j.motores.recargar()
        return {"ok": True, "id": id, "modelo": modelo}

    @staticmethod
    def _modelos_de(ficha):
        """Los modelos que ofrece hoy esa IA. [] si no contesta o si le falta la clave."""
        api, aca = clave(ficha["clave"]), nubes.en_esta_pc(ficha["url"])
        if not api and not aca:
            return []
        cabeceras = {"Authorization": f"Bearer {api}"} if api else {}
        try:
            return nubes.modelos_de(red.traer_json(ficha["url"] + "/models", cabeceras, espera=4 if aca else 12, intentos=1 if aca else 2, publica=not aca))
        except Exception:
            return []

    @ruta
    def nube_modelos(self, id):
        """Le pregunta a esa IA, con tu clave, qué modelos tiene disponibles. La clave solo viaja a esa IA; nunca vuelve a la ventana."""
        guardada = next((x for x in self.j.ajustes["nubes"] if isinstance(x, dict) and x.get("id") == id), {"id": id})
        ficha = nubes.ficha({**guardada, "modelo": guardada.get("modelo") or "?"})
        aca = nubes.en_esta_pc(ficha["url"])
        if not clave(ficha["clave"]) and not aca:
            return {"modelos": [], "con_clave": False}
        hay = self._modelos_de(ficha)
        if not hay:
            return {"modelos": [], "con_clave": True, "error": "No contesta: abre el programa, enciende su servidor y carga un modelo." if aca else "No pude traer la lista de modelos; escribe el nombre a mano."}
        return {"modelos": hay, "con_clave": True, "sugerido": nubes.sugerido(hay, guardada.get("modelo") or nubes.CONOCIDAS.get(id, {}).get("modelo", ""))}

    @ruta
    def nube_borrar(self, id):
        self.j.ajustes.cambiar("nubes", [x for x in self.j.ajustes["nubes"] if isinstance(x, dict) and x.get("id") != id])
        if self.j.ajustes["motor"] == id:
            self.j.ajustes.cambiar("motor", "local")
        self.j.motores.recargar()

    @ruta
    def abrir_datos(self):
        abrir.archivo(CARPETA)

    @ruta
    def cuaderno_abrir(self):
        """La carpeta con lo que aprendió, en archivos que se leen."""
        self.j.cuaderno.lugar.mkdir(parents=True, exist_ok=True)
        abrir.archivo(self.j.cuaderno.lugar)

    @ruta
    def arranque(self, activo):
        inicio.poner(activo is True)

    # ---------- Modelos y componentes ----------

    @ruta
    def modelos(self):
        self.j.motores.local.servidor.encender()
        return {**self.j.modelos.lista(), "uso": self.j.motores.local.ultimo_uso}

    @ruta
    def modelo_buscar(self, que=""):
        """En los dos catálogos. Sin decir qué: los que más se están usando y entran en esta PC."""
        ficha, que = equipo.ficha(), str(que).strip()[:400]
        if re.search(r"[/:\\]", que):  # un enlace, un nombre completo o un archivo
            hay, fallan = [catalogos.resolver(que, ficha)], []
        else:
            hay, fallan = catalogos.buscar(que, ficha) if que else (catalogos.sugeridos(ficha, uso_por_dia), [])
        tiene = self.j.motores.local.instalados()
        return {"fallan": fallan, "modelos": [{"nombre": m.nombre, "sitio": m.sitio, "url": m.url, "bytes": m.bytes, "descargas": m.descargas, "sabe": m.que_sabe, "licencia": m.licencia,
                                               "fecha": m.fecha, "detalle": m.detalle[:200], "entra": como_entra(m.bytes, ficha), "instalado": m.nombre in tiene} for m in hay]}

    @ruta
    def modelo_instalar(self, nombre, para="", preguntar=False):
        """nombre: el que muestra el buscador, un enlace, o un archivo .gguf. preguntar: la carpeta la elige el usuario en un cuadro de Windows."""
        m, carpeta = catalogos.resolver(str(nombre)[:400], equipo.ficha()), None
        if preguntar is True:
            elegida = dialogos.elegir_carpeta(f"¿Dónde guardo {m.nombre}?", self._dueno())
            if not elegida:
                return {}
            carpeta = lugares.elegir(elegida)
        self.j.modelos.instalar(m, para, carpeta=carpeta)
        return {"nombre": m.nombre}

    @ruta
    def modelos_carpeta(self, de_siempre=False):
        """Dónde se guardan todos. La nueva la elige el usuario en un cuadro de Windows."""
        elegida = "" if de_siempre is True else dialogos.elegir_carpeta("Elige dónde guardar los modelos de IA", self._dueno())
        if elegida or de_siempre is True:
            self.j.modelos.mudar(lugares.elegir(elegida) if elegida else None)
        return {}

    @ruta
    def modelo_archivo(self):
        """Uno que ya está en el disco: se usa desde donde está."""
        elegido = dialogos.elegir_archivo("Elegir un modelo en formato GGUF", dueno=self._dueno(), extension="gguf")
        return self.modelo_instalar(elegido) if elegido else {}

    @ruta
    def modelo_quitar(self, nombre):
        self.j.modelos.quitar(nombre)

    @ruta
    def modelo_descartar(self):
        self.j.memoria.meta("modelos_propuesto", {})

    # ---------- Las IA propias ----------

    @ruta
    def ias(self):
        return {**self.j.ias.lista(), "aprendido": self.j.aprendido.donde}

    @ruta
    def ia_elegir(self, que="carpeta"):
        """Lo que va a leer, o dónde guardarla: lo elige en el cuadro de Windows."""
        return {"ruta": dialogos.elegir_carpeta("Elige una carpeta", self._dueno()) if que == "carpeta" else dialogos.elegir_archivo("Elige un archivo", dueno=self._dueno(), extension="*")}

    @ruta
    def ia_crear(self, nombre, para, caracter="", saber=(), cerebro=False, carpeta="", placa=True, hilos=0):
        f = self.j.ias.crear(str(nombre), str(para), str(caracter), [str(x) for x in saber], cerebro is True, str(carpetas.autorizable(carpeta)) if carpeta else None)
        self.j.ias.recursos(f["clave"], placa=placa is True, hilos=int(hilos or 0))
        self.j.ias.mejorar(f["clave"])
        return {"clave": f["clave"], "leyo": f["leyo"]}

    @ruta
    def ia_preguntar(self, clave, pregunta):
        pregunta = str(pregunta).strip()[:4000]
        if not pregunta:
            raise ValueError("no escribiste nada")
        self.j.trabajos.al_empezar()  # lo que ORION esté haciendo por su cuenta le deja el lugar
        return {"respuesta": self.j.ias.preguntar(clave, pregunta, Trabajo(pregunta))}

    @ruta
    def ia_ensenar(self, clave, respuesta, pregunta=""):
        self.j.ias.ensenar(clave, str(respuesta)[:4000], str(pregunta)[:4000])

    @ruta
    def ia_saber(self, clave, que="carpeta"):
        ruta = self.ia_elegir(que)["ruta"]
        return self.j.ias.sumar_saber(clave, [ruta]) if ruta else {}

    @ruta
    def ia_mejorar(self, clave):
        self.j.ias.mejorar(clave)

    @ruta
    def ia_volver(self, clave):
        self.j.ias.volver(clave)

    @ruta
    def ia_recursos(self, clave, placa=None, hilos=None, sola=None):
        self.j.ias.recursos(clave, placa=placa, hilos=hilos, sola=sola)

    @ruta
    def ia_usar(self, clave, si=True):
        """Que sea la que piensa en modo gaming, o que vuelva a ser la de antes."""
        f = self.j.ias.cual(clave)
        self.j.modelos.usar(self.j.ias.modelo(f) if si is True else f["base"], "ligero")

    @ruta
    def ia_mudar(self, clave):
        elegida = dialogos.elegir_carpeta("Elige dónde guardar esta IA", self._dueno())
        return {"carpeta": str(self.j.ias.mudar(clave, carpetas.autorizable(elegida)))} if elegida else {}

    @ruta
    def ia_nube(self, clave):
        elegida = dialogos.elegir_carpeta("Elige dónde dejar lo necesario para enseñarle en internet", self._dueno())
        if elegida:
            self.j.ias.mejorar(clave, nube=carpetas.autorizable(elegida))

    @ruta
    def ia_traer(self, clave):
        elegido = dialogos.elegir_archivo("Elige el archivo aprendido.gguf", dueno=self._dueno(), extension="gguf")
        if elegido:
            self.j.ias.traer(clave, elegido)

    @ruta
    def ia_borrar(self, clave):
        self.j.ias.borrar(clave)

    @ruta
    def aprendido_carpeta(self, si=True):
        """Dónde dejar siempre, en archivos, lo que ORION aprende."""
        elegida = dialogos.elegir_carpeta("Elige dónde guardar lo que ORION aprende", self._dueno()) if si is True else ""
        if elegida:
            self.j.aprendido.guardar(carpetas.autorizable(elegida))
        if elegida or si is not True:
            self.j.aprendido.siempre(elegida)
        return {"donde": self.j.aprendido.donde}

    @ruta
    def componentes(self):
        return {"piezas": Preparador(self.j.ajustes, servidor=self.j.motores.local.servidor).revisar()}

    @ruta
    def creador_ver(self):
        """Qué hay instalado para crear imágenes y videos. gigas: lo que bajaría cada botón."""
        c = self.j.creador
        return {"piezas": c.revisar(), "listo": {x: c.listo(x) for x in ("imagen", "video")}, "gigas": {x: round(c.cuanto_falta(x) / 1e9, 1) for x in ("imagen", "video")}}

    @ruta
    def creador_instalar(self, para):
        """para: imagen o video. Solo con un clic: son varios gigas."""
        titulo = {"imagen": "Instalar el creador de imágenes", "video": "Instalar el creador de videos"}.get(para)
        if not titulo:
            raise ValueError("eso no se instala así")
        self._en_segundo_plano(titulo, lambda cancelado: self.j.creador.instalar(para, self._contar(titulo), cancelado))

    def _en_segundo_plano(self, titulo, hacer):
        """hacer(cancelado) corre aparte y va contando cómo sigue por el canal."""
        with self._candado:
            if self._tarea and not self._tarea[1].is_set():
                raise ValueError(f"espera a que termine: {self._tarea[0]}")
            cancelado, listo = threading.Event(), threading.Event()
            self._tarea = titulo, listo, cancelado

        def correr():
            fin = {"estado": "listo"}
            try:
                hacer(cancelado)
            except (Cancelada, Cancelado):
                fin = {"estado": "cancelado"}
            except Exception as e:
                fin = {"estado": "error", "error": str(e) or type(e).__name__}
            finally:
                listo.set()
                self.canal.avisar({"tipo": "tarea", "titulo": titulo, **fin})
        self._contar(titulo)({"paso": "", "detalle": "", "total": None})  # todavía no se sabe cuánto falta
        threading.Thread(target=correr, daemon=True, name="tarea").start()

    @staticmethod
    def _seguir(cancelado):
        """Para lo que se fija cada tanto si tiene que seguir."""
        def comprobar():
            if cancelado.is_set():
                raise Cancelada
        return comprobar

    def _contar(self, titulo):
        return lambda d: self.canal.avisar({"tipo": "tarea", "titulo": titulo, "estado": "en curso", **d})

    @ruta
    def cancelar_tarea(self, titulo=""):
        """titulo: el de su tarjeta. Sin eso, la que esté en curso."""
        if self._tarea and titulo in ("", self._tarea[0]):
            self._tarea[2].set()
        if titulo and not self.j.modelos.cancelar(titulo):
            self.j.ias.cancelar(titulo)

    @ruta
    def reparar(self, todo=True):
        """Instala lo que falte. todo: vuelve a comprobar también lo que ya está."""
        titulo = "Revisar y reparar" if todo is True else "Descargar lo que falta"

        def hacer(cancelado):
            self.j.oido.cerrar()  # para poder reemplazar sus archivos
            self.j.boca.cerrar()
            local = self.j.motores.local
            Preparador(self.j.ajustes, self._contar(titulo), cancelado, local.servidor).preparar(reparar=todo is True)
            local.olvidar()
        self._en_segundo_plano(titulo, hacer)

    @ruta
    def impacto(self):
        if self.j.trabajos.activos():
            raise ValueError("espera a que termine lo que estoy haciendo, para no arruinar la medición")

        def hacer(cancelado):
            t = Trabajo("Medir el impacto", "interno")
            threading.Thread(target=lambda: cancelado.wait() and t.cancelar(), daemon=True).start()
            impacto.medir(self.j.motores.local, t, self.canal.avisar)
        self._en_segundo_plano("Medir el impacto", hacer)

    # ---------- El programa ----------

    @ruta
    def actualizar_buscar(self):
        return {**actualizar.buscar(actualizar.direccion(self.j.ajustes)), "actual": VERSION}

    @ruta
    def actualizar_instalar(self):
        datos, titulo = actualizar.buscar(actualizar.direccion(self.j.ajustes)), "Actualizar ORION"
        if not datos["hay"]:
            raise ValueError("ya tienes la última versión")

        def avance(bytes, total):
            self._contar(titulo)({"paso": f"Descargando la versión {datos['version']}", "detalle": "",
                                  "total": bytes / total if total else 0})
        self._en_segundo_plano(titulo, lambda cancelado: actualizar.instalar(datos, avance, cancelado))

    @ruta
    def versiones_guardadas(self):
        return {"versiones": actualizar.anteriores()}

    @ruta
    def version_volver(self, version):
        """El instalador de esa versión cierra este ORION, se instala encima y lo vuelve a abrir. Los datos quedan."""
        actualizar.volver(version)

    @ruta
    def mostrar(self):
        self.programa.mostrar()

    @ruta
    def bolita_ver(self):
        """Se muestra un momento, aunque la ventana esté a la vista."""
        self.canal.avisar({"tipo": "bolita", "gesto": "probar"})

    @ruta
    def bolita_esquina(self):
        self.programa.bolita.a_su_esquina()

    def cuadro(self, puntos, que, ancho, alto, modo="", dormida=False):
        """No es una ruta común: un dibujo de la bolita, que llega sin pasar por JSON."""
        return self.programa.bolita.cuadro(puntos, que, ancho, alto, modo, dormida is True)

    @ruta
    def salir(self):
        self.programa.salir()
