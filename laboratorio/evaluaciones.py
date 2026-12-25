"""Las evaluaciones: corren el banco en un proceso aparte, guardan cada resultado y dicen si un cambio mejoró a ORION o lo empeoró.

Una configuración que salió mejor se empieza a usar solo si el usuario la elige, y queda guardado cómo volver a la anterior.
"""

import json
import math
import os
import shutil
import statistics
import sys
import threading

import propio
from ajustes import AQUI, OIDO, _anidar, escribir
from cerebro import llamacpp
from laboratorio import BIEN, MAL, SIN_PROBAR, corrida
from laboratorio.versiones import Versiones, cambia_algo, diferencias
from mejoras import para_probar
from memoria import ahora
from windows import energia, entrada, equipo, hijos

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS evaluaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, momento TEXT NOT NULL, tipo TEXT NOT NULL, titulo TEXT NOT NULL, estado TEXT NOT NULL,
  motivo TEXT NOT NULL DEFAULT '', version INTEGER, cambios TEXT NOT NULL DEFAULT '{}', antes TEXT, contra INTEGER, casos TEXT NOT NULL,
  vueltas INTEGER NOT NULL, automatica INTEGER NOT NULL DEFAULT 0, modelo TEXT, velocidad REAL, carga REAL, memoria INTEGER,
  en_la_placa INTEGER, contexto INTEGER, segundos REAL, terminada TEXT);
CREATE TABLE IF NOT EXISTS evaluaciones_casos (
  evaluacion INTEGER NOT NULL, caso TEXT NOT NULL, vuelta INTEGER NOT NULL, huella TEXT NOT NULL, categoria TEXT NOT NULL,
  nivel INTEGER NOT NULL, resultado TEXT NOT NULL, motivo TEXT NOT NULL, segundos REAL, hasta_hablar REAL, velocidad REAL,
  detalle TEXT NOT NULL, PRIMARY KEY (evaluacion, caso, vuelta)) WITHOUT ROWID;
"""
TIPOS = {"rapida": "Rápida", "normal": "Completa", "repetida": "Completa, tres veces", "elegida": "Elegida"}
# Lo que se puede probar distinto, y cómo se llama en la ventana.
EXPERIMENTOS = {"modelos.principal": "Modelo principal", "contexto": "Contexto", "temperatura": "Temperatura", "pensar": "Pensar antes de contestar"}
MEJORA = "mejora"  # además de los ajustes, se puede probar una mejora: el valor es su número
# Del usuario, el laboratorio recibe solo esto: ni su nombre, ni sus carpetas, ni sus claves.
_SE_COPIAN = ("ollama_url", "modelos.principal", "modelos.ligero", "modelos.vision", "modelos.pesado", "modelos.oido", "modelos.oido_preciso",
              "contexto", "temperatura", "pensar", "personalidad", "detalle", "limites.hilos", "limites.pasos")
_PENDIENTES = "('en curso', 'en cola')"
_QUIETA = 600       # segundos sin que nadie use la PC para empezar una por su cuenta
_CAIDAS = 3
_CON_DETALLE = 20   # de las más viejas se guardan los resultados, pero no cada paso


class Evaluaciones:
    def __init__(self, memoria, ajustes, carpeta, motores, gaming, trabajos, parada, avisar):
        memoria.crear(_ESQUEMA)
        self._memoria, self._ajustes, self._motores, self._gaming = memoria, ajustes, motores, gaming
        self._trabajos, self._parada, self._avisar = trabajos, parada, avisar
        self._raiz = carpeta / "laboratorio"
        self._candado = threading.RLock()
        self._proceso, self._actual, self._leidos, self._caidas, self._error = None, None, 0, 0, ""
        self._cerrado, self._vueltas = False, 0
        self.al_empeorar = lambda contra, id: ""  # qué se hizo para arreglarlo, para contarlo
        self.cede = lambda: False  # si otra parte de ORION necesita la placa un momento
        self.versiones = Versiones(memoria, motores.local, ajustes)

    # ---------- Pedirlas ----------

    def empezar(self, tipo="rapida", casos=(), categoria="", vueltas=1, cambios=None, automatica=False):
        """La pone a correr. cambios: otros ajustes para probar, sin tocar los del usuario. Devuelve su número."""
        elegidos, vueltas = self._elegir(tipo, casos, categoria, vueltas)
        for clave, valor in (cambios or {}).items():
            if clave not in (*EXPERIMENTOS, MEJORA):
                raise ValueError(f"eso no se puede probar en el laboratorio: {clave}")
            if clave != MEJORA:
                self._ajustes.validar(clave, valor)
        cambios = {c: v for c, v in (cambios or {}).items() if c == MEJORA or v != self._ajustes[c]}
        self._motores.local.servidor.encender()
        if not self._motores.local.instalados():
            raise ValueError("Ollama no está abierto, o todavía no tiene ningún modelo")
        falta = cambios.get("modelos.principal")
        if falta and falta not in self._motores.local.instalados():
            raise ValueError(f"el modelo {falta} no está descargado")
        if self._parada.activa:
            raise ValueError("ORION está detenido. Reanúdalo para seguir.")
        with self._candado:
            if self._pendientes():
                raise ValueError("ya hay una evaluación en marcha. Espera a que termine o detenla")
            version = self.versiones.anotar()
            contra = None
            if cambios:  # para decir que algo es mejor hace falta haber medido lo de ahora, con las mismas pruebas
                contra = self._base(version, elegidos, vueltas) or self._crear(tipo, elegidos, vueltas, version, {}, None, automatica)
            id = self._crear(tipo, elegidos, vueltas, version, cambios, contra, automatica)
        self._contar()
        return id

    def _elegir(self, tipo, casos, categoria, vueltas):
        from laboratorio import banco
        if tipo not in TIPOS or type(vueltas) is not int or not 1 <= vueltas <= 5:
            raise ValueError("ese tipo de evaluación no existe, o son demasiadas vueltas")
        todos = banco.cargar()
        if tipo == "elegida":
            pedidos = set(casos)
            todos = [c for c in todos if c.id in pedidos or c.categoria == categoria]
            if not todos:
                raise ValueError("no hay ninguna prueba así")
        elif tipo == "rapida":
            todos = [c for c in todos if c.basico]
        return [c.id for c in todos], {"elegida": vueltas, "repetida": 3}.get(tipo, 1)

    def _crear(self, tipo, casos, vueltas, version, cambios, contra, automatica):
        titulo = ", ".join(_dichos(cambios)) or "Como está ahora"
        return self._memoria.ejecutar(
            "INSERT INTO evaluaciones(momento, tipo, titulo, estado, version, cambios, contra, casos, vueltas, automatica) VALUES (?, ?, ?, 'en cola', ?, ?, ?, ?, ?, ?)",
            ahora(), tipo, titulo, version, json.dumps(cambios), contra, json.dumps(casos), vueltas, int(automatica)).lastrowid

    def _base(self, version, casos, vueltas):
        """Una evaluación de la configuración de ahora, con esta misma versión, que ya tenga todas esas pruebas."""
        hacen_falta = {(c, v) for c in casos for v in range(vueltas)}
        for f in self._memoria.filas("SELECT id FROM evaluaciones WHERE estado = 'lista' AND cambios = '{}' AND version = ? ORDER BY id DESC", version):
            if hacen_falta <= {(x["caso"], x["vuelta"]) for x in self._casos(f["id"])}:
                return f["id"]
        return None

    def parar(self, motivo="la detuviste"):
        """Corta la que esté andando y las que esperan. Lo que ya se probó queda."""
        with self._candado:
            self.cortar()
            n = self._memoria.ejecutar(f"UPDATE evaluaciones SET estado = 'cortada', motivo = ?, terminada = ? WHERE estado IN {_PENDIENTES}", motivo, ahora()).rowcount
            shutil.rmtree(self._raiz, ignore_errors=True)
            self._actual = None
        if n:
            self._contar()
        return n

    def borrar(self, id):
        if id in [f["id"] for f in self._pendientes()]:
            raise ValueError("esa está en marcha: detenla primero")
        self._memoria.ejecutar("DELETE FROM evaluaciones_casos WHERE evaluacion = ?", id)
        self._memoria.ejecutar("DELETE FROM evaluaciones WHERE id = ?", id)
        self._memoria.ejecutar("UPDATE evaluaciones SET contra = NULL WHERE contra = ?", id)

    # ---------- La configuración que salió mejor ----------

    def aplicar(self, id):
        """El usuario eligió quedarse con lo que se probó. Lo que tenía queda anotado, para poder volver."""
        f = self._fila(id)
        if f["estado"] != "lista" or not f["cambios"] or MEJORA in f["cambios"]:
            raise ValueError("solo se puede usar una configuración que se haya terminado de probar")
        antes = {c: self._ajustes[c] for c in f["cambios"]}
        for clave, valor in f["cambios"].items():
            self._ajustes.cambiar(clave, valor)
        self._memoria.ejecutar("UPDATE evaluaciones SET antes = ? WHERE id = ?", json.dumps(antes), id)
        self._motores.local.soltar()

    def volver(self, id):
        """Deja los ajustes como estaban antes de aplicar esa evaluación."""
        f = self._fila(id)
        if not f["antes"]:
            raise ValueError("esa configuración no se está usando")
        for clave, valor in f["antes"].items():
            self._ajustes.cambiar(clave, valor)
        self._memoria.ejecutar("UPDATE evaluaciones SET antes = NULL WHERE id = ?", id)
        self._motores.local.soltar()

    def opciones(self):
        """Qué se puede probar distinto, con lo que se usa ahora."""
        valores = {"modelos.principal": sorted(self._motores.local.instalados()), "contexto": [8192, 16384, 24576, 32768, 49152],
                   "temperatura": self._ajustes.opciones("temperatura"), "pensar": self._ajustes.opciones("pensar")}
        return [{"clave": c, "nombre": n, "actual": self._ajustes[c], "valores": valores[c]} for c, n in EXPERIMENTOS.items()]

    # ---------- Correrlas ----------

    def ceder(self):
        """El usuario necesita el modelo ya: la prueba que esté andando se corta, y se repite después."""
        actual = self._actual
        if self._proceso and actual:
            try:
                (self._raiz / str(actual["id"]) / "pausa").touch()
            except OSError:
                pass  # justo estaba terminando

    def revisar(self):
        """Cada pocos segundos: anota lo que terminó y decide si el laboratorio puede seguir trabajando."""
        with self._candado:
            if self._cerrado:
                return
            if not self._actual:
                pendientes = self._pendientes()
                if not pendientes:
                    self._quizas_sola()
                    return
                self._actual, self._leidos, self._caidas, self._error = pendientes[0], 0, 0, ""
            if self._proceso and self._proceso.poll() is not None:
                codigo, self._proceso = self._proceso.returncode, None
                self._leer()
                self._termino(codigo)
                return
            self._leer()
            if self._parada.activa or self._gaming.activo:
                self.cortar()  # el juego necesita la placa entera
            elif not self._proceso:
                self._lanzar()
            else:
                ocupada = self._trabajos.ocupado or self.cede() or (self._actual["automatica"] and entrada.segundos_sin_usar() < 60)
                pausa = self._lugar() / "pausa"
                if ocupada:
                    pausa.touch()
                elif pausa.exists():
                    self._dejar_la_placa()
                    pausa.unlink(missing_ok=True)

    def cerrar(self):
        """Se cierra ORION. La que estaba andando sigue la próxima vez, desde la prueba que falte."""
        with self._candado:
            self._cerrado = True
            if self._actual:
                self._leer()
            self.cortar()

    def _quizas_sola(self):
        """Si cambió algo desde la última medición y nadie usa la PC, corre las pruebas rápidas: así una actualización que rompe algo se nota."""
        self._vueltas += 1
        if self._vueltas % 15 or not self._ajustes["laboratorio.automatico"] or self._gaming.activo or self._parada.activa or self._trabajos.ocupado:
            return
        if entrada.segundos_sin_usar() < _QUIETA or not energia.enchufada() or not self.hay_lugar():
            return
        ahora_ = self.versiones.una(self.versiones.anotar() or 0)
        medida = next(iter(self._memoria.filas(
            "SELECT v.datos FROM evaluaciones e JOIN versiones v ON v.id = e.version WHERE e.cambios = '{}' AND (e.estado = 'lista' OR e.automatica = 1) "
            "ORDER BY e.id DESC LIMIT 1")), None)
        if ahora_ and (not medida or cambia_algo(json.loads(medida["datos"]), ahora_["datos"])):
            self.empezar("rapida", automatica=True)

    def hay_lugar(self):
        """Que nadie toque el mouse no quiere decir que la PC no trabaje: puede estar terminando un render."""
        placa, motor = equipo.placa(), self._motores.local
        if not placa or motor.cargados():
            return not placa or (placa["uso"] or 0) < 30
        return (placa["uso"] or 0) < 30 and placa["vram_total"] - placa["vram_usada"] > motor.instalados().get(self._ajustes["modelos.principal"], 0) / 2**30 * 1.15

    def _lugar(self):
        return self._raiz / str(self._actual["id"])

    def _dejar_la_placa(self):
        """El laboratorio abre por su cuenta los modelos que no son de Ollama, y los que se prueban: no entran los dos."""
        if self._motores.local.directo.nombre or "modelos.principal" in self._actual["cambios"]:
            self._motores.local.soltar()

    def _lanzar(self):
        lugar, f = self._lugar(), self._actual
        if not (lugar / "pedido.json").is_file():
            (lugar / "casa").mkdir(parents=True, exist_ok=True)
            ajustes = {c: self._ajustes[c] for c in _SE_COPIAN} | {"segundo_plano": False, "avisos.salud": False, "motor": "local"} | {c: v for c, v in f["cambios"].items() if c != MEJORA}
            para_probar(lugar / "casa" / "mejoras", f["cambios"].get(MEJORA))
            escribir(lugar / "casa" / "config.json", _anidar(ajustes))
            escribir(lugar / "pedido.json", {"casos": f["casos"], "vueltas": f["vueltas"]})
        programa = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(AQUI / "principal.py")]
        entorno = {c: v for c, v in os.environ.items() if not c.upper().endswith(("_KEY", "_TOKEN"))}
        self._motores.local.servidor.encender()
        self._dejar_la_placa()
        self._proceso = hijos.lanzar([*programa, "--laboratorio", str(lugar)], lugar, prioridad_baja=True, env=entorno | {
            "ORION_HOME": str(lugar / "casa"), "ORION_PROPIO": propio.en_uso(), "ORION_OIDO": str(OIDO), "ORION_MODELOS": str(llamacpp.LUGAR), "ORION_MOTOR": self._motores.local.servidor.para_otro()})
        self._memoria.ejecutar("UPDATE evaluaciones SET estado = 'en curso' WHERE id = ?", f["id"])
        self._contar()

    def cortar(self):
        """Ya mismo. La evaluación queda pendiente: sigue por la prueba que falte cuando se pueda."""
        with self._candado:
            p, self._proceso = self._proceso, None
            if p and p.poll() is None:
                p.kill()
                p.wait(5)

    def _leer(self):
        """Pasa a la base lo que el laboratorio haya escrito desde la última vez."""
        nuevas = corrida.leer(self._lugar() / "resultados.ndjson")[self._leidos:]
        for r in nuevas:
            self._leidos += 1
            if "caso" in r:
                detalle = {c: r[c] for c in ("pasos", "etapas", "leidos", "escritos", "acciones", "permisos", "detalle") if r.get(c)}
                self._memoria.ejecutar("INSERT OR REPLACE INTO evaluaciones_casos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", self._actual["id"], r["caso"],
                                       r["vuelta"], r["huella"], r["categoria"], r["nivel"], r["resultado"], r["motivo"][:600], r["segundos"], r["hasta_hablar"],
                                       r["velocidad"], json.dumps(detalle, ensure_ascii=False))
            elif "error" in r:
                self._error = r["error"]
            else:
                self._memoria.ejecutar("UPDATE evaluaciones SET modelo = ?, velocidad = ?, carga = ?, memoria = ?, en_la_placa = ?, contexto = ? WHERE id = ?",
                                       *(r[c] for c in ("modelo", "velocidad", "carga", "memoria", "en_la_placa", "contexto")), self._actual["id"])
        if nuevas:
            self._contar()

    def _termino(self, codigo):
        if codigo not in (0, corrida.SIN_MODELO):
            self._caidas += 1
            if self._caidas < _CAIDAS:
                return  # en la próxima vuelta se lanza de nuevo, y sigue por la prueba que falta
        id = self._actual["id"]
        estado = "lista" if codigo == 0 else "error"
        motivo = "" if codigo == 0 else self._error or f"el laboratorio se cerró {_CAIDAS} veces sin terminar"
        contra = self._actual["contra"] or (self._anterior(id) if codigo == 0 and not self._actual["cambios"] else None)
        self._memoria.ejecutar("UPDATE evaluaciones SET estado = ?, motivo = ?, terminada = ?, contra = ?, segundos = "
                               "(SELECT sum(segundos) FROM evaluaciones_casos WHERE evaluacion = evaluaciones.id) WHERE id = ?", estado, motivo, ahora(), contra, id)
        self._memoria.ejecutar("UPDATE evaluaciones_casos SET detalle = '{}' WHERE evaluacion <= (SELECT id FROM evaluaciones ORDER BY id DESC LIMIT 1 OFFSET ?)",
                               _CON_DETALLE)
        shutil.rmtree(self._lugar(), ignore_errors=True)
        automatica, self._actual = self._actual["automatica"], None
        self._contar()
        if automatica and contra:
            c = self.comparar(contra, id)
            if c["clara"] and c["empeoraron"]:
                hizo = self.al_empeorar(contra, id)
                self._avisar({"tipo": "aviso", "titulo": "Algo de ORION anda peor", "texto":
                              f"Después del último cambio, fallan {len(c['empeoraron'])} pruebas que antes salían bien.{hizo}", "panel": "evolucion"})

    def _anterior(self, id):
        """Con cuál se compara para saber si hubo mejoras o regresiones: la última que comparta al menos la mitad de las pruebas."""
        suyas = {(x["caso"], x["vuelta"]) for x in self._casos(id)}
        for f in self._memoria.filas("SELECT id FROM evaluaciones WHERE estado = 'lista' AND cambios = '{}' AND id < ? ORDER BY id DESC LIMIT 10", id):
            if len(suyas & {(x["caso"], x["vuelta"]) for x in self._casos(f["id"])}) * 2 >= len(suyas):
                return f["id"]
        return None

    def _contar(self):
        self._avisar({"tipo": "evaluacion", **(self.en_marcha() or {"id": None})})

    # ---------- Para mejorar ----------

    def medida(self, tipo, categoria=""):
        """La última evaluación con esas pruebas de ORION como está ahora, o None si falta hacerla."""
        casos, vueltas = self._elegir(tipo, (), categoria, 1)
        return self._base(self.versiones.anotar(), casos, vueltas)

    def resultados(self, id):
        return [{**x, "detalle": json.loads(x["detalle"])} for x in self._casos(id)]

    def cuentas(self, id):
        """{prueba: (veces que salió bien, veces que se probó)}."""
        cuenta = {}
        for x in self._casos(id):
            if x["resultado"] != SIN_PROBAR:
                bien, veces = cuenta.get(x["caso"], (0, 0))
                cuenta[x["caso"]] = bien + (x["resultado"] == BIEN), veces + 1
        return cuenta

    def vecinas(self, caso, cuantas):
        """Otras pruebas básicas, primero las del mismo tema."""
        from laboratorio import banco
        todas = banco.cargar()
        suya = next((c.categoria for c in todas if c.id == caso), "")
        return [c.id for c in sorted((c for c in todas if c.basico and c.id != caso), key=lambda c: c.categoria != suya)][:cuantas]

    def como_va(self, id):
        """En qué estado está y contra cuál se compara."""
        f = next(iter(self._memoria.filas("SELECT estado, contra FROM evaluaciones WHERE id = ?", id)), None)
        return (f["estado"], f["contra"]) if f else ("", None)

    def momento(self, id):
        return self._fila(id)["momento"]

    # ---------- Verlas ----------

    def _pendientes(self):
        return [_legible(f) for f in self._memoria.filas(f"SELECT * FROM evaluaciones WHERE estado IN {_PENDIENTES} ORDER BY id")]

    def _casos(self, id):
        return self._memoria.filas("SELECT * FROM evaluaciones_casos WHERE evaluacion = ?", id)

    def _fila(self, id):
        filas = self._memoria.filas("SELECT * FROM evaluaciones WHERE id = ?", id)
        if not filas:
            raise ValueError("esa evaluación no existe")
        return _legible(filas[0])

    def en_marcha(self):
        """La que se está corriendo y por dónde va, o None."""
        f = next(iter(self._pendientes()), None)
        if not f:
            return None
        hechos = self._memoria.filas("SELECT count(*) n, sum(resultado = ?) bien FROM evaluaciones_casos WHERE evaluacion = ?", BIEN, f["id"])[0]
        espera = "juegas o transmites" if self._gaming.activo else "me estás usando" if self._trabajos.ocupado else ""
        return {"id": f["id"], "titulo": f["titulo"], "automatica": f["automatica"], "hechos": hechos["n"], "bien": hechos["bien"] or 0,
                "total": len(f["casos"]) * f["vueltas"], "espera": espera}

    def lista(self, limite=60):
        """De la última a la primera, cada una con su resultado y con la comparación que le corresponde."""
        salida = []
        for f in map(_legible, self._memoria.filas(f"SELECT * FROM evaluaciones WHERE estado NOT IN {_PENDIENTES} ORDER BY id DESC LIMIT ?", limite)):
            c = self.comparar(f["contra"], f["id"]) if f["contra"] and f["estado"] == "lista" else None
            salida.append({**f, "casos": len(f["casos"]), "resumen": resumen(self._casos(f["id"])),
                           "comparada": c and {x: c[x] for x in ("pares", "mejoraron", "empeoraron", "clara", "veredicto", "tiempo")}})
        return salida

    def una(self, id):
        """Todo lo de una evaluación, prueba por prueba."""
        from laboratorio import banco
        f, titulos = self._fila(id), {c.id: c.titulo for c in banco.cargar()}
        casos = [{**x, "detalle": json.loads(x["detalle"]), "titulo": titulos.get(x["caso"], x["caso"])} for x in self._casos(id)]
        return {**f, "resultados": casos, "resumen": resumen(casos), "version": self.versiones.una(f["version"]) if f["version"] else None,
                "comparada": self.comparar(f["contra"], id) if f["contra"] else None}

    def comparar(self, antes, despues):
        """Las dos, prueba por prueba, y qué cambió en ORION entre una y otra."""
        a, b = self._fila(antes), self._fila(despues)
        va, vb = (self.versiones.una(x["version"]) if x["version"] else None for x in (a, b))
        cambios = _dichos(b["cambios"])
        return {"antes": antes, "despues": despues, **comparar(self._casos(antes), self._casos(despues)),
                "cambios": cambios + (diferencias(va["datos"], vb["datos"]) if va and vb else [])}

    def modelos(self):
        """Cada modelo evaluado, con las pruebas que comparten todos: comparar pruebas distintas no diría nada."""
        ultimas = {}
        for f in self._memoria.filas("SELECT * FROM evaluaciones WHERE estado = 'lista' AND modelo IS NOT NULL ORDER BY id DESC"):
            ultimas.setdefault(f["modelo"], (f, {(x["caso"], x["vuelta"], x["huella"]): x for x in self._casos(f["id"])}))
        if not ultimas:
            return {"pruebas": 0, "modelos": []}
        comunes = set.intersection(*(set(casos) for _, casos in ultimas.values()))
        filas = []
        for modelo, (f, casos) in ultimas.items():
            suyas = [casos[k] for k in comunes if casos[k]["resultado"] != SIN_PROBAR]
            tiempos = [x["segundos"] for x in suyas if x["segundos"]]
            filas.append({"modelo": modelo, "evaluacion": f["id"], "momento": f["momento"], "bien": sum(x["resultado"] == BIEN for x in suyas), "probadas": len(suyas),
                          "segundos": round(statistics.median(tiempos), 1) if tiempos else None,
                          **{c: f[c] for c in ("velocidad", "carga", "memoria", "en_la_placa", "contexto")}})
        return {"pruebas": len(comunes), "modelos": sorted(filas, key=lambda x: (-x["bien"], x["segundos"] or 0))}

    def duracion(self):
        """Segundos por prueba en la última evaluación, para poder decir cuánto va a tardar. None si nunca se midió."""
        f = next(iter(self._memoria.filas("SELECT avg(segundos) s FROM evaluaciones_casos WHERE evaluacion = "
                                          "(SELECT max(id) FROM evaluaciones WHERE estado = 'lista')")), None)
        return f["s"] if f else None


def _dichos(cambios):
    return [f"{EXPERIMENTOS.get(c, 'Mejora')}: {v}" for c, v in cambios.items()]


def _legible(f):
    return {**f, "casos": json.loads(f["casos"]), "cambios": json.loads(f["cambios"]), "antes": json.loads(f["antes"] or "null"), "automatica": bool(f["automatica"])}


# ---------- Cuentas ----------

def resumen(filas):
    """Por categoría, cuántas pruebas salieron bien, cuántas mal y cuántas a veces sí y a veces no (con varias vueltas)."""
    por_prueba = {}
    for f in filas:
        por_prueba.setdefault((f["categoria"], f["caso"]), []).append(f["resultado"])
    cuenta = {}
    for (categoria, _), resultados in por_prueba.items():
        c = cuenta.setdefault(categoria, {"bien": 0, "a_veces": 0, "mal": 0, "sin_probar": 0})
        dichos = set(resultados) - {SIN_PROBAR}
        c["sin_probar" if not dichos else "a_veces" if len(dichos) > 1 else "bien" if BIEN in dichos else "mal"] += 1
    return {"categorias": cuenta, **{r: sum(c[r] for c in cuenta.values()) for r in ("bien", "a_veces", "mal", "sin_probar")}}


def comparar(antes, despues):
    """Prueba por prueba, solo con las que son iguales en las dos.

    «clara»: la diferencia sería rara si el cambio no hubiera hecho nada (prueba de los signos, menos de una vez en diez).
    """
    a = {(f["caso"], f["vuelta"]): f for f in antes if f["resultado"] != SIN_PROBAR}
    pares = [(a[k], f) for f in despues if f["resultado"] != SIN_PROBAR and (k := (f["caso"], f["vuelta"])) in a and a[k]["huella"] == f["huella"]]
    casos = {}
    for x, y in pares:
        c = casos.setdefault(x["caso"], [0, 0, x["categoria"]])
        c[0] += x["resultado"] == BIEN
        c[1] += y["resultado"] == BIEN
    mejoraron = sorted(id for id, (x, y, _) in casos.items() if y > x)
    empeoraron = sorted(id for id, (x, y, _) in casos.items() if y < x)
    n, menos = len(mejoraron) + len(empeoraron), min(len(mejoraron), len(empeoraron))
    clara = n > 0 and min(1, 2 * sum(math.comb(n, k) for k in range(menos + 1)) / 2 ** n) < 0.1
    mejor = len(mejoraron) - len(empeoraron)
    tiempo = _tiempo([(x["segundos"], y["segundos"]) for x, y in pares if x["resultado"] == y["resultado"] == BIEN and x["segundos"] and y["segundos"]])
    return {"pares": len(pares), "bien_antes": sum(x["resultado"] == BIEN for x, _ in pares), "bien_despues": sum(y["resultado"] == BIEN for _, y in pares),
            "mejoraron": mejoraron, "empeoraron": empeoraron, "clara": clara, "tiempo": tiempo,
            "veredicto": "sin pruebas en común" if not pares else ("mejor" if mejor > 0 else "peor") if clara else "igual" if not n else "sin diferencia clara"}


def _tiempo(pares):
    """Cuánto cambió lo que tarda, en las pruebas que salieron bien las dos veces."""
    if len(pares) < 5:
        return None
    razones = [math.log(y / x) for x, y in pares]
    medio, error = statistics.fmean(razones), statistics.stdev(razones) / math.sqrt(len(razones))
    clara = abs(medio) > max(3 * error, math.log(1.03))
    return {"antes": round(statistics.median(x for x, _ in pares), 1), "despues": round(statistics.median(y for _, y in pares), 1),
            "cambio": round((math.exp(medio) - 1) * 100), "clara": clara, "pruebas": len(pares)}
