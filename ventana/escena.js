// El centro de la ventana: qué está haciendo ORION ahora, qué dice, el plan, las acciones, las fuentes y los permisos.
// Todo sale de lo que avisa el programa: acá no se muestra ninguna actividad que no esté pasando.

import {$, al, api, avisar, boton, el, emitir, frase, gustos, icono, intentar, numero, quitar} from "./nucleo.js";
import {cuadrosCambios, fichasCambios, lineaDeVista} from "./cambios.js";
import {ponerFormato} from "./chatformato.js";
import {ordenDeVoz} from "./voz.js";
import {deAntes, deRespuesta, mio, pedirOtraVez} from "./chatmensajes.js";
import {cuadro, cuadroVideo} from "./imagenes.js";
import {elegir, enlace, estado, fila, grupo, lista} from "./piezas.js";

export const ICONO_PASO = {"pendiente": "punto", "en curso": "girar", "hecho": "bien", "falló": "cerrar", "omitido": "menos", "reemplazado": "menos"};
// En qué anda un trabajo: cómo se pone el orbe y qué se lee si no hay más detalle.
const ANDA = {
  "en cola": ["piensa", "Un momento"], "pensando": ["piensa", "Pensando"], "planificando": ["piensa", "Armando un plan"],
  "investigando": ["investiga", "Investigando"], "ejecutando": ["ejecuta", "Trabajando"], "esperando": ["espera", "Esperando"],
  "esperando permiso": ["permiso", "Espera tu permiso"], "hablando": ["contesta", "Contestando"]};
const DE_FONDO = {mision: "Misión", estudio: "Estudio"};
const DURACIONES = [["hora", "Durante una hora"], ["hoy", "Por hoy"], ["siempre", "Siempre"]];
// Las etapas que mide el programa, con el nombre que se lee. Se muestran las que pasaron de verdad, nunca una supuesta.
const ETAPAS = {"escuchar": "Escuchar", "comprender": "Entender", "planificar": "Planificar", "investigar": "Investigar", "razonar": "Pensar", "actuar": "Actuar",
  "verificar": "Comprobar", "responder": "Contestar", "esperar": "Esperar", "esperar permiso": "Tu permiso"};
const RIESGOS = {bajo: ["permisos", "Riesgo bajo"], medio: ["ojo", "Riesgo medio"], alto: ["ojo", "Riesgo alto"]};
const LUCE = [["piensa", "Así pienso"], ["investiga", "Así investigo"], ["planifica", "Así armo un plan"], ["aprende", "Así aprendo"], ["comprueba", "Así compruebo"], ["ejecuta", "Así trabajo"],
  ["entiende", "Así entiendo"], ["logro", "Así festejo"], ["respira", "Así respiro"], ["listo", "Y así termino"]];
const enSegundos = s => `${numero(s, s < 10 ? 1 : 0)} s`;
const cuantoVa = a => a.total === 100 ? `${a.hecho} %` : `${a.hecho} de ${a.total}`;
const minuscula = t => t.charAt(0).toLowerCase() + t.slice(1);
function atributo(nodo, nombre, valor) {
  if (nodo.getAttribute(nombre) !== String(valor)) nodo.setAttribute(nombre, valor);
}
/** El círculo cuenta lo que hace de verdad: qué clase de acción es, o en qué etapa va. */
function andando(t) {
  const [modo, texto] = ANDA[t.estado] || ANDA.pensando;
  if (modo === "ejecuta" && t.clase) return [t.clase, texto];
  if (t.origen === "estudio" && ["piensa", "investiga"].includes(modo)) return ["aprende", modo === "piensa" ? "Aprendiendo" : texto];
  if (t.estado === "pensando" && t.etapa === "comprender") return ["entiende", "Entendiendo"];
  if (t.estado === "pensando" && t.etapa === "verificar") return ["comprueba", "Comprobando"];
  if (t.estado === "planificando") return ["planifica", texto];
  if (t.origen === "rutina" && modo === "piensa") return ["rutina", texto];
  return [modo, texto];
}

export class Escena {
  constructor(datos, orbe, voz) {
    Object.assign(this, {datos, orbe, voz});
    this.trabajos = new Map();   // los que están en marcha
    this.envios = new Map();     // los archivos se asignan al pedido que los envió
    this.ultimoEnvio = Date.now();
    this.envioConVoz = 0;
    this.ultimaLectura = "";
    this.inicioCharla = 0;
    this.actual = null;          // el que se ve en el centro
    this.permisos = new Map();
    this.oyendo = this.entendiendo = false;
    this.nacio = performance.now();
    this.recien = null;          // lo que el círculo muestra un momento: terminó, no le salió, lo cancelaron
    this.privado = Boolean(datos.ajustes["privado.activo"]);
    this.golpe = {t: 0, fuerza: 0};
    this.dicha = "";             // la oración que está diciendo
    this.ejercicio = "";         // qué toca hacer en la pausa guiada
    this.charla = el("div.charla");
    orbe.fuente = () => this.sonido();

    for (const m of datos.charla) this.recordarMensaje(m);
    for (const t of datos.trabajos) this.empezar({...t, trabajo: t.id});
    for (const p of datos.permisos) this.pedirPermiso(p);
    this.conectar();
    setInterval(() => this.pintar(), 500);
    this.pintar();
  }

  conectar() {
    const de = f => e => { const t = this.trabajos.get(e.trabajo); if (t) { f(t, e); this.pintar(); } };
    al("trabajo", e => { this.empezar(e); this.pintar(); });
    al("estado", de((t, e) => { t.estado = e.estado; t.detalle = e.detalle; }));
    al("etapa", de((t, e) => { Object.assign(t, {etapa: e.etapa, tiempos: e.tiempos, etapaDesde: performance.now()}); if (!t.orden.includes(e.etapa)) t.orden.push(e.etapa); }));
    al("texto", de((t, e) => this.texto(t, e.texto, e.codigo)));
    al("plan", de((t, e) => { t.plan = e; this.pintarPasos(t); }));
    al("accion", de((t, e) => { t.clase = e.clase || ""; this.accion(t, {texto: e.texto, estado: "en curso"}); }));
    al("hecho", de((t, e) => this.accion(t, {texto: e.texto, estado: "hecho", sinComprobar: e.comprobado === false, simulado: e.simulado})));
    al("fallo", de((t, e) => this.accion(t, {texto: e.texto, estado: "falló", nota: e.motivo})));
    al("fuente", de((t, e) => { t.fuentes.push(e); this.pintarPasos(t); }));
    al("imagen", de((t, e) => { t.nodos.imagenes.append(cuadro(e, true)); t.vistas.append(cuadro(e)); this.pintarPasos(t); emitir({tipo: "charla_crecio"}); }));
    al("video", de((t, e) => { t.nodos.imagenes.append(cuadroVideo(e, true)); t.vistas.append(cuadroVideo(e)); this.pintarPasos(t); emitir({tipo: "charla_crecio"}); }));
    al("cambio", de((t, e) => { t.cambios.set(e.ruta, e); this.pintarCambios(t); }));
    al("avance", de((t, e) => { t.avance = e; this.pintarPasos(t); }));
    al("salida", de((t, e) => { t.salida = [...(t.salida || []), e.texto].slice(-5); this.pintarPasos(t); }));
    al("error", de((t, e) => { t.fallo = true; this.texto(t, frase(e.texto)); }));
    al("fin", de((t, e) => this.terminar(t, e)));
    al("permiso", e => { this.pedirPermiso(e); this.pintar(); });
    al("permiso_cerrado", e => { quitar(this.permisos.get(e.id)); this.permisos.delete(e.id); this.pintar(); });
    al("parada", e => { if (e.activa) this.callarse(); this.pintar(); });
    al("frase", e => this.frase(e));
    al("dice", e => this.dice(e));
    al("callo", () => { this.alCallar(); this.pintar(); });
    al("oyendo", e => { this.oyendo = e.si; this.pintar(); });
    al("entendiendo", e => { this.entendiendo = e.si; this.pintar(); });
    al("ajustes", () => {
      const si = Boolean(this.datos.ajustes["privado.activo"]);
      if (si !== this.privado) this.ultimaLectura = "";
      if (si && !this.privado) this.unMomento(...(this.voz.apagado ? ["silencio", "Micrófono apagado"] : ["privado", "Modo privado"]), 2400);
      this.privado = si;
    });
    al("microfono gaming gusto ajustes", () => this.pintar());
    al("lucirse", () => this.lucirse());
  }

  /** «Mostrame tus formas»: las recorre una por una, con su nombre. Cualquier otra cosa que pase las corta. */
  lucirse() {
    clearInterval(this.luciendo);
    const formas = [...LUCE];
    const una = () => {
      if (this.voz.boca.hablando) return;  // primero termina de decirlo
      const f = formas.shift();
      if (!f || this.trabajos.size || this.permisos.size) return clearInterval(this.luciendo);
      this.unMomento(...f, 1900);
      this.pintar();
    };
    this.luciendo = setInterval(una, 1700);
    una();
  }

  /** Algo que el círculo muestra un ratito, si no hay otra cosa en marcha. */
  unMomento(modo, texto, ms) { this.recien = {modo, texto, hasta: performance.now() + ms}; }

  // ---------- Pedidos ----------

  controlarLectura(orden, voz) {
    const {boca} = this.voz;
    if (orden === "repetir") {
      if (this.datos.parada || this.permisos.size || this.trabajos.has(this.actual?.id)) return avisar("Espera a que termine el pedido.");
      if (!this.ultimaLectura) return avisar("Todavía no tengo una respuesta para leer en esta charla.");
      if (this.muda || boca.callada) return avisar("La lectura en voz alta está desactivada.");
      this.voz.conversa = false;
      boca.callar();
      this.voz.conversa = voz;
      boca.decir(this.ultimaLectura, {oculta: true});
      return;
    }
    boca.cambiarVelocidad(orden);
    avisar(`Velocidad de la voz: ${numero(gustos.velocidad, 2)}×`);
    if (voz && !boca.hablando && !this.muda && !this.datos.parada && !this.permisos.size && !this.trabajos.has(this.actual?.id)) {
      boca.decir("Así hablo ahora.", {oculta: true});
    }
  }

  /** voz: si lo dijo hablando. oido: los segundos que llevó entenderlo. soloCallar: dijo «callate» mientras le hablaba. suelto: lo oyó sin que lo nombraran. */
  async pedir(texto, {voz = false, soloCallar = false, oido = 0, suelto = false, pasados = []} = {}) {
    const orden = !pasados.length && !soloCallar && ordenDeVoz(texto);
    if (orden) return this.controlarLectura(orden, voz);
    const envio = ++this.ultimoEnvio;
    const previo = this.actual;
    // Si se oyó algo de fondo, no perder el resto del audio mientras se decide si era para ORION.
    const porConfirmar = suelto && !soloCallar;
    const tomarVoz = () => {
      this.envioConVoz = envio;
      if (previo && !previo.listo) previo.sinVoz = true;
      this.voz.conversa = false;
      this.voz.boca.callar();
    };
    if (!porConfirmar) tomarVoz();
    this.voz.conversa = voz;
    try {
      if (texto && !soloCallar) this.orbe.recibir();
      if (pasados.length) this.envios.set(envio, pasados);
      const r = await api("pedir", {texto, voz, oido, suelto, envio, ...(pasados.length && {adjuntos: pasados.map(x => x.id)})});
      if (!r.trabajo) this.envios.delete(envio);
      if (envio < this.inicioCharla) return;
      if (envio < this.envioConVoz) {
        if (r.respuesta) this.enLaCharla(r.respuesta, texto);
        return;
      }
      if (porConfirmar) {
        if (r.ajeno || (!r.trabajo && !r.respuesta)) return;
        if (this.actual === previo) {
          tomarVoz();
          this.voz.conversa = voz;
        }
      }
      if (!r.respuesta) {
        if (!r.trabajo && previo && !previo.otraCharla && !soloCallar) previo.sinVoz = false;
        if (!r.trabajo) this.voz.conversa = this.trabajos.size > 0 && voz;  // no era para él: deja de escuchar
        return;
      }
      if (soloCallar && !this.trabajos.size) return this.callarse();  // no había nada más que parar
      if (r.parar) this.decir(r.respuesta, texto);
      else this.contestar(r.respuesta, texto);
    } catch (e) {
      this.envios.delete(envio);
      if (envio < this.inicioCharla) return;
      if (porConfirmar) return avisar(e.message, "error");
      if (envio < this.envioConVoz) return this.enLaCharla(e.message, texto, "error");
      this.contestar(e.message, texto, "error");
    }
    this.voz.conversa = this.trabajos.size > 0 && voz;
  }

  get muda() { return gustos.hablar === "nunca"; }

  /** Una respuesta corta. Si hay un trabajo en el centro, no lo tapa. */
  contestar(texto, pedido, clase) {
    if (!this.trabajos.has(this.actual?.id)) return this.decir(texto, pedido, clase);
    this.enLaCharla(texto, pedido, clase);
    avisar(texto, clase);
    this.voz.boca.decir(texto, {muda: this.muda, oculta: true});
  }

  /** Algo que contesta la ventana sin que haya un trabajo. */
  decir(texto, pedido = "", clase = "") {
    this.actual = null;
    if (pedido) this.ultimaLectura = clase === "error" ? "" : texto;
    this.enLaCharla(texto, pedido, clase);
    this.limpiar(pedido);
    $("dicho").classList.toggle("error", clase === "error");
    this.voz.boca.decir(texto, {muda: this.muda});
  }

  /** Lo que se contestó sin un trabajo también queda en el chat: si no, ahí parece que no hubo respuesta. */
  enLaCharla(texto, pedido, clase) {
    if (!pedido) return;
    const caja = el("div.orion" + (clase === "error" ? ".error" : ""));
    ponerFormato(caja, texto);
    this.charla.append(el("article.turno", {}, mio(this, pedido), caja, el("div.cierre", {}, deRespuesta(() => texto, () => pedirOtraVez(this, pedido)))));
    emitir({tipo: "charla_crecio"});
  }

  /** Corta lo que dice y lo que está esperando el usuario. Lo que va por su cuenta sigue. Devuelve si había algo que cortar. */
  interrumpir() {
    const hablaba = this.callarse(), vivos = [...this.trabajos.values()].filter(t => !t.fondo);
    for (const t of vivos) intentar("cancelar", {id: t.id});
    return hablaba || vivos.length > 0;
  }

  callarse() {
    this.voz.conversa = false;
    const hablaba = this.voz.boca.callar();
    this.voz.dejar();
    return hablaba;
  }

  // ---------- Un trabajo, de principio a fin ----------

  empezar(e) {
    const t = {id: e.trabajo, pedido: e.pedido, origen: e.origen, voz: Boolean(e.voz), solo: Boolean(e.solo), callado: Boolean(e.callado), fondo: e.origen in DE_FONDO, simulado: Boolean(e.simulado),
      estado: e.estado in ANDA ? e.estado : "en cola", detalle: "", acciones: [], fuentes: [], texto: "", plan: e.plan || null, valor: 0,
      desde: performance.now(), etapa: "", tiempos: {}, orden: ["escuchar"]};
    t.vistas = el("div.imagenes");  // las mismas que en la charla, para el centro
    t.cambios = new Map();          // de cada archivo que cambió, qué
    const pasados = this.envios.get(e.envio) || [];
    this.envios.delete(e.envio);
    t.sinVoz = Boolean(e.envio && e.envio < this.envioConVoz);
    t.otraCharla = Boolean(e.envio && e.envio < this.inicioCharla);
    t.pasados = pasados;
    t.anda = el("span", {role: "status"});
    t.lleva = el("small", {"aria-hidden": "true"});
    t.barra = el("div.barra", {role: "progressbar", "aria-label": "Cuánto va", "aria-valuemin": "0", hidden: true}, el("i"));
    t.nodos = {hizo: el("div.hizo"), imagenes: el("div.imagenes"), texto: el("div.orion"), cambios: el("div.cambios"), fuentes: el("div"),
      vivo: el("div.en-vivo", {}, el("i.latido", {"aria-hidden": "true"}, el("i"), el("i"), el("i")), t.anda, t.lleva, boton("Detener", () => intentar("cancelar", {id: t.id}), {icono: "alto"}, "chico"), t.barra), cierre: el("div.cierre")};
    const de = DE_FONDO[e.origen] ? ["tareas", DE_FONDO[e.origen]] : e.origen === "programada" ? ["reloj", "Tarea programada"] :
      e.origen === "rutina" ? ["rutinas", t.solo ? `Rutina, ${e.por}` : "Rutina"] : null;
    t.turno = el("article.turno", {}, de && el("p.origen", {}, icono(de[0]), de[1]), mio(this, t.pedido, pasados), Object.values(t.nodos));
    this.trabajos.set(t.id, t);
    if (!t.fondo && !t.otraCharla) this.charla.append(t.turno);  // una misión entra en la charla recién cuando termina
    if (!t.fondo && !t.otraCharla && !t.sinVoz && !(t.solo && this.trabajos.has(this.actual?.id))) {
      if (e.envio) this.envioConVoz = e.envio;
      if (!t.solo && this.voz.boca.hablando) {
        this.voz.conversa = false;
        this.voz.boca.callar();
        this.voz.conversa = t.voz;
      }
      this.actual = t;
      if (t.origen === "charla") this.ultimaLectura = "";
      this.limpiar(t.pedido);
      this.pintarPasos(t);
    }
    this.pintarCierre(t);
    this.pintarHizo(t);
    this.pintarVivo(t);
    emitir({tipo: "charla_crecio"});
  }

  enVozAlta(t) {
    return gustos.hablar === "siempre" || (gustos.hablar === "voz" && (t.voz || t.solo));
  }

  /** codigo: renglones de un programa. Van al chat, y no se leen en voz alta ni pasan por el centro. */
  texto(t, texto, codigo = false) {
    t.texto += texto;
    if (codigo || texto.includes("```")) t.conCodigo = true;
    t.porEscribir ??= setTimeout(() => this.escribirTexto(t), 50);  // llega de a palabras: dibujar cada una de una respuesta larga no aporta nada
    if (t !== this.actual) return;
    $("dicho").classList.toggle("error", Boolean(t.fallo));
    if (codigo) this.pintarPasos(t);
    else this.voz.boca.decir(texto, {muda: t.sinVoz || !this.enVozAlta(t)});
  }

  escribirTexto(t) {
    clearTimeout(t.porEscribir);
    t.porEscribir = null;
    ponerFormato(t.nodos.texto, t.texto);
    t.nodos.texto.classList.toggle("error", Boolean(t.fallo));
    emitir({tipo: "charla_crecio"});
  }

  accion(t, a) {
    const previa = t.acciones.findLast(x => x.texto === a.texto && x.estado === "en curso");
    if (previa) Object.assign(previa, a);
    else t.acciones.push(a);
    if (a.estado !== "en curso") t.salida = null;  // terminó el comando que iba contando
    this.pintarPasos(t);
    emitir({tipo: "charla_crecio"});
  }

  /** En el chat: el plan y lo que va haciendo, a la vista mientras trabaja. Al terminar queda en un renglón que se despliega. */
  pintarHizo(t) {
    const p = t.plan, filas = t.acciones.map(filaAccion), partes = [p && planDe(p), filas.length > 0 && el("ul.hechos", {}, filas),
      t.salida?.length > 0 && el("pre.salida", {"aria-label": "Lo último que dijo el comando"}, t.salida.join("\n"))].filter(Boolean);
    if (!t.listo || !p && filas.length < 3) return t.nodos.hizo.replaceChildren(...partes);
    const mal = t.acciones.filter(a => a.estado === "falló").length, cuantas = filas.length || p.pasos.length;
    t.nodos.hizo.replaceChildren(el("details", {}, el("summary", {}, icono(mal ? "ojo" : "bien"), [`${numero(cuantas)} ${cuantas === 1 ? "paso" : "pasos"}`, t.duro >= 1.5 && enSegundos(t.duro), mal > 0 && `${mal} ${mal === 1 ? "falló" : "fallaron"}`].filter(Boolean).join(" · ")), partes));
  }

  /** En el chat: qué está haciendo ahora, hace cuánto, y el botón para pararlo. */
  pintarVivo(t) {
    t.nodos.vivo.hidden = Boolean(t.listo);
    if (t.listo) return;
    const a = t.avance?.total > 1 && t.avance, texto = (t.simulado ? "Simulando: " : "") + (a.texto || t.detalle || andando(t)[1]), lleva = Math.floor((performance.now() - t.desde) / 1000);
    if (t.anda.textContent !== texto) t.anda.textContent = texto;
    t.barra.toggleAttribute("hidden", !a);
    if (a) {
      t.barra.style.setProperty("--cuanto", a.hecho / a.total);
      atributo(t.barra, "aria-valuemax", a.total);
      atributo(t.barra, "aria-valuenow", a.hecho);
    }
    t.lleva.textContent = [a && cuantoVa(a), lleva >= 3 && `${lleva} s`].filter(Boolean).join(" · ");
  }

  pintarCambios(t) {
    t.nodos.cambios.replaceChildren(...fichasCambios([...t.cambios.values()], t.listo));
    this.pintarPasos(t);
    const ultimo = $("pasos").querySelector(".cambio[open] ol :is(.puso, .saco)");
    if (ultimo && !t.listo) ultimo.closest("ol").scrollTop = Math.max(0, ultimo.offsetTop - 40);
    emitir({tipo: "charla_crecio"});
  }

  terminar(t, e) {
    this.trabajos.delete(t.id);
    for (const a of t.acciones) if (a.estado === "en curso") Object.assign(a, {estado: "falló", nota: "Quedó a la mitad"});
    Object.assign(t, {estado: e.estado, motivo: e.motivo || "", salida: null, listo: true, avance: null, duro: (performance.now() - t.desde) / 1000});
    if (t.cambios.size) this.pintarCambios(t);
    if (!t.texto && e.respuesta) this.texto(t, e.respuesta);
    this.escribirTexto(t);
    this.pintarHizo(t);
    this.pintarVivo(t);
    if (t.fuentes.length) t.nodos.fuentes.replaceChildren(grupo(t.fuentes.length === 1 ? "Una fuente revisada" : `${t.fuentes.length} fuentes revisadas`, lista(t.fuentes.map(filaFuente))));
    this.pintarCierre(t);
    if (e.estado === "cancelado" && t === this.actual) this.voz.boca.callar();
    if (e.estado === "cancelado") this.unMomento("cancela", "Cancelado", 1500);
    else if (e.estado === "en pausa") this.unMomento(...(/internet/.test(e.motivo || "") ? ["sin_red", "Sin internet"] : ["pausado", "En pausa"]), 3500);
    else if (e.estado !== "hecho" && /internet/.test(e.motivo || "")) this.unMomento("sin_red", "Sin internet", 3500);
    else if (e.estado === "hecho" && e.origen === "mision") { this.unMomento("logro", "Misión terminada", 3000); this.orbe.latir(); }
    else if (t === this.actual && t.acciones.length && !t.simulado && e.estado === "hecho") { this.unMomento("listo", "Listo", 1600); this.orbe.latir(); }
    else if (t === this.actual && t.acciones.length && !t.simulado && e.estado === "falló") this.unMomento("falla", "No me salió", 2600);
    if (t.fondo && e.estado !== "cancelado") {
      if (e.estado !== "en pausa") this.charla.append(t.turno);
      emitir({tipo: "mision_lista", id: t.id, pedido: t.pedido, estado: e.estado, motivo: t.motivo, respuesta: t.texto, simulado: t.simulado, callado: t.callado,
        ocupado: this.trabajos.has(this.actual?.id) || this.voz.boca.hablando});
    } else if (t !== this.actual && t.texto && e.estado !== "cancelado" && !t.otraCharla) {
      avisar("Terminó otro pedido. Puedes ver su respuesta en el chat.");
    }
    if (t === this.actual) {
      if (t.origen === "charla" && e.estado === "hecho" && !t.conCodigo && !t.otraCharla) this.ultimaLectura = t.texto;
      this.pintarPasos(t);
      if (!this.voz.boca.hablando) this.alCallar();
    }
    emitir({tipo: "charla_crecio"});
  }

  alCallar() {
    this.dicha = "";
    if (!this.trabajos.has(this.actual?.id)) this.voz.seguir();
  }

  recordarMensaje(m) { deAntes(this, this.charla, m); }

  charlaNueva() {
    this.callarse();
    this.vaciarCharla();
    this.actual = null;
    this.limpiar();
    this.pintar();
  }

  /** La conversación empieza de cero, sin tocar lo que se ve en el centro. */
  vaciarCharla() {
    this.ultimaLectura = "";
    if (this.voz.boca.hablando) {
      this.voz.conversa = false;
      this.voz.boca.callar();
    }
    this.envios.clear();
    this.inicioCharla = ++this.ultimoEnvio;
    for (const t of this.trabajos.values()) {
      if (!t.fondo) t.otraCharla = t.sinVoz = true;
    }
    if (this.actual?.otraCharla) {
      this.actual = null;
      this.limpiar();
    }
    this.charla.replaceChildren();
  }

  // ---------- Lo que se ve ----------

  limpiar(pedido = "") {
    $("pedido").textContent = pedido;
    $("dicho").replaceChildren();
    $("dicho").className = "";
    $("cierre").replaceChildren();
    $("pasos").replaceChildren();
    $("fases").replaceChildren();
    this.dicha = this.fasesVistas = "";
  }

  /** Una oración que está por decir. Cada palabra se ilumina cuando la dice. */
  frase({n, texto, muda}) {
    let lugar = 0;
    const palabras = texto.split(" ").flatMap((p, i) => {
      const s = el("span" + (muda ? ".ya" : ""), {}, p);
      s.desde = lugar;
      lugar += p.length + 1;
      s.style.setProperty("--i", Math.min(i, 24));
      return [s, " "];  // el espacio va afuera: adentro de una palabra animada no se ve, y salían todas pegadas
    });
    const f = el("span.frase", {}, palabras);
    f.n = n;
    $("dicho").append(f);
    $("dicho").classList.toggle("largo", $("dicho").textContent.length > 230);
    if (muda) this.dicha = texto;
  }

  dice({n, desde}) {
    const caja = $("dicho"), f = [...caja.children].find(x => x.n === n);
    if (!f) return;
    let ultima;
    for (const s of f.children) {
      if (s.desde > desde) break;
      s.className = "ya";
      ultima = s;
    }
    if (!ultima) return;
    this.dicha = f.textContent;
    if (desde !== Infinity) this.golpe = {t: performance.now(), fuerza: Math.min(1, .5 + ultima.textContent.length / 16)};
    if (caja.scrollHeight > caja.clientHeight) caja.scrollTop = ultima.offsetTop - caja.clientHeight / 2;
  }

  /** Qué tan fuerte suena, de 0 a 1. Con las voces de Windows, cada palabra es un golpe que se apaga; al escuchar, es el micrófono. */
  sonido() {
    return this.modoVisto === "habla" ? this.voz.boca.nivel ?? this.golpe.fuerza * Math.exp((this.golpe.t - performance.now()) / 190) : this.voz.nivel;
  }

  pintarPasos(t = this.actual) {
    if (t) this.pintarHizo(t);
    if (!t || t !== this.actual) return;
    const p = t.plan, a = t.avance?.total > 1 && t.avance, tira = a && el("div.barra", {}, el("i"));
    if (tira) tira.style.setProperty("--cuanto", a.hecho / a.total);
    $("pasos").replaceChildren(...[
      a && el("div.progreso", {role: "progressbar", "aria-valuemin": "0", "aria-valuemax": a.total, "aria-valuenow": a.hecho}, el("span", {}, a.texto || "Avance"), el("b", {}, cuantoVa(a)), tira),
      t.conCodigo && el("div.en-el-chat", {}, boton("El código está en el chat", () => emitir({tipo: "abrir", panel: "charla"}), {icono: "proyectos"})),
      p && planDe(p),
      t.vistas.children.length > 0 && t.vistas,
      t.cambios.size > 0 && el("div.cambios", {}, cuadrosCambios([...t.cambios.values()], t.listo)),
      t.acciones.length > 0 && el("ul.hechos", {}, t.acciones.slice(p ? -2 : -4).map(filaAccion)),
      t.salida?.length > 0 && el("pre.salida", {"aria-label": "Lo último que dijo el comando"}, t.salida.join("\n")),
      t.fuentes.length > 0 && el("ul.fuentes-vistas", {"aria-label": "Fuentes que revisé"}, t.fuentes.slice(-8).map(f => el("li", {}, fichaFuente(f))))].filter(Boolean));
  }

  /** Por qué etapas pasó y cuánto llevó cada una. Si contesta al instante no hace falta contarlo. */
  pintarFases(t = this.actual) {
    if (!t || t !== this.actual || t.fasesTerminadas) return;
    if (t.listo) t.fasesTerminadas = true;
    const ahora = performance.now(), total = t.duro ?? (ahora - t.desde) / 1000;
    const filas = total < 1.5 ? [] : t.orden.filter(x => ETAPAS[x]).map(x => {
      const viva = !t.listo && x === t.etapa;
      return {x, viva, s: (t.tiempos[x] || 0) + (viva ? (ahora - t.etapaDesde) / 1000 : 0)};
    }).filter(f => f.viva || f.s >= .1);
    const firma = filas.map(f => f.x + f.viva + f.s.toFixed(1)).join() + t.listo;
    if (firma === this.fasesVistas) return;
    this.fasesVistas = firma;
    $("fases").replaceChildren(...filas.map(f => el(f.viva ? "li.en-curso" : "li.hecho", {}, icono(f.viva ? "girar" : "bien"), ETAPAS[f.x], el("b", {}, enSegundos(f.s)))),
      ...(t.listo && filas.length ? [el("li.total", {}, "En total", el("b", {}, enSegundos(total)))] : []));
  }

  /** Cómo terminó y si sirvió: va debajo de la respuesta, en el centro y en la charla. */
  pintarCierre(t) {
    for (const caja of [t.nodos.cierre, t === this.actual && $("cierre")]) {
      if (!caja) continue;
      const repetido = !t.motivo || t.texto.toLowerCase().includes(t.motivo.toLowerCase().replace(/\.$/, ""));
      caja.replaceChildren(...[
        caja === t.nodos.cierre && t.listo && t.texto && deRespuesta(() => t.texto, t.origen === "charla" && (() => pedirOtraVez(this, t.pedido, t.pasados))),
        t.simulado && estado("simulación", t.listo ? "Simulación: no toqué nada" : "Simulación: no toco nada"),
        t.listo && (t.estado !== "hecho" || (t.fondo && !t.simulado)) && estado(t.estado),
        t.listo && !repetido && el("small", {}, frase(t.motivo)),
        t.listo && t.texto && !t.simulado && !["cancelado", "en pausa"].includes(t.estado) && !this.datos.ajustes["privado.activo"] && this.opinion(t)].flat().filter(Boolean));
    }
  }

  opinion(t) {
    const opinar = async (valor, nota = "") => {
      if (!await intentar("valorar", {id: t.id, valor, nota})) return;
      Object.assign(t, {valor, contado: Boolean(nota)});
      this.pintarCierre(t);
    };
    const pulgar = (valor, dibujo, titulo) => boton("", () => opinar(t.valor === valor ? 0 : valor),
      {icono: dibujo, title: titulo, "aria-label": titulo, "aria-pressed": t.valor === valor}, "redondo");
    const que = el("input", {placeholder: "¿Qué estuvo mal? Así no lo repito", "aria-label": "Qué estuvo mal", maxlength: "300"});
    return el("span.opinion", {role: "group", "aria-label": "Tu opinión"}, pulgar(1, "gusta", "Me sirvió"), pulgar(-1, "disgusta", "No me sirvió"),
      t.valor < 0 && (t.contado ? el("small", {}, "Gracias, lo tengo en cuenta.") :
        el("form", {onsubmit: e => { e.preventDefault(); if (que.value.trim()) opinar(-1, que.value.trim()); }}, que)));
  }

  /** Qué está pasando, de lo más urgente a lo menos. */
  modo() {
    const todos = [...this.trabajos.values()], vivos = todos.filter(t => !t.fondo && !t.otraCharla), {voz} = this;
    const en = (cuales, donde = vivos) => { const t = donde.find(x => cuales.includes(x.estado)); return t && [andando(t)[0], (t.simulado ? "Simulando: " : "") + (t.detalle || andando(t)[1])]; };
    if (this.datos.parada) return ["detenido", "Detenido"];
    if (this.permisos.size) return [...this.permisos.values()].every(x => x.pregunta) ? ["pregunta", "Necesito que me contestes"] : ["permiso", "Necesito tu permiso"];
    if (this.ejercicio) return ["respira", this.ejercicio];
    if (vivos.includes(this.actual)) {
      if (voz.boca.hablando) return ["habla", "Hablando"];
      return [andando(this.actual)[0], this.actual.detalle || andando(this.actual)[1]];
    }
    const ocupado = en(["ejecutando"]) || en(["investigando"]);
    if (ocupado) return ocupado;
    if (voz.boca.hablando) return ["habla", "Hablando"];
    const pensando = en(["pensando", "planificando", "en cola"]) || en(["hablando"]);
    if (pensando) return pensando;
    if (this.entendiendo) return ["entiende", "Entendiendo lo que dijiste"];
    if (this.recien && performance.now() < this.recien.hasta) return [this.recien.modo, this.recien.texto];
    if (voz.atento) return [this.oyendo ? "escucha" : "atento", voz.sostenido ? "Te escucho hasta que sueltes" : "Te escucho"];
    const espera = en(["esperando"]);
    if (espera) return espera;
    const fondo = en(["ejecutando", "investigando", "pensando", "planificando"], todos.filter(t => t.fondo));
    if (fondo) return ["fondo", `Por mi cuenta: ${minuscula(fondo[1])}`];
    if (performance.now() - this.nacio < 2400) return ["despierta", ""];
    return [this.datos.gaming?.activo ? "juega" : "reposo", voz.abierto && voz.siempre ? "Di «ORION» y tu pedido" : ""];
  }

  pintar() {
    const [modo, texto] = this.modo(), {voz} = this;
    if (modo !== this.modoVisto || texto !== this.textoVisto || this.dicha !== this.dichaVista) {
      Object.assign(this, {modoVisto: modo, textoVisto: texto, dichaVista: this.dicha});
      document.body.dataset.modo = modo;
      this.orbe.poner(modo);
      if ($("estado").textContent !== texto) $("estado").textContent = texto;
      emitir({tipo: "modo", modo, texto, dicha: this.dicha});
    }
    const vivos = [...this.trabajos.values()], t = vivos.includes(this.actual) && this.actual, lleva = t ? Math.floor((performance.now() - t.desde) / 1000) : 0;
    document.body.classList.toggle("ocupado", vivos.length > 0 || voz.boca.hablando);
    const cuanto = lleva >= 3 && !["habla", "permiso", "pregunta"].includes(modo) ? `${lleva} s` : "";
    if ($("cuanto").textContent !== cuanto) $("cuanto").textContent = cuanto;
    $("sugerencias").toggleAttribute("hidden", this.actual !== null || !["reposo", "juega", "habla", "despierta", "privado", "silencio"].includes(modo));
    this.pintarFases();
    for (const x of vivos) this.pintarVivo(x);
    $("detenido").toggleAttribute("hidden", !this.datos.parada);
    $("detener").toggleAttribute("hidden", Boolean(this.datos.parada));
    atributo($("micro"), "aria-pressed", voz.atento);
    $("micro").classList.toggle("abierto", voz.abierto);
    $("micro").classList.toggle("apagado", voz.apagado);
    atributo($("siempre"), "aria-pressed", voz.siempre);
    atributo($("lugar"), "aria-label", modo === "reposo" ? "Hablarle a ORION" : "Interrumpir a ORION");
    this.pintarMarcha();
  }

  pintarMarcha() {
    if (!this.trabajos.size && this.firma === "") return;
    const vivos = [...this.trabajos.values()].map(t => {
      const hechos = t.plan?.pasos.filter(x => x.estado === "hecho").length, [cuanto, total] = t.avance ? [t.avance.hecho, t.avance.total] : [hechos, t.plan?.pasos.length];
      return {t, cuanto, total, texto: [total > 1 && cuantoVa({hecho: cuanto, total}), t.detalle || t.avance?.texto || andando(t)[1]].filter(Boolean).join(" · ")};
    });
    const firma = vivos.map(v => v.t.id + v.texto).join();
    if (firma === this.firma) return;
    this.firma = firma;
    $("marcha").replaceChildren(...(vivos.length ? [el("h2", {}, "En marcha"), el("ul", {}, vivos.map(({t, cuanto, total, texto}) => {
      const barra = total > 1 && el("div.barra", {}, el("i"));
      if (barra) barra.style.setProperty("--cuanto", cuanto / total);
      return el("li", {}, el("div", {}, t.fondo ? boton(t.pedido, () => emitir({tipo: "abrir", panel: "tareas", vista: "misiones"}), {title: "Ver las misiones"}, "nombre") : el("span", {}, t.pedido), el("small", {}, texto), barra),
        boton("", () => intentar("cancelar", {id: t.id}), {icono: "cerrar", "aria-label": `Cancelar: ${t.pedido}`, title: "Cancelar"}, "redondo"));
    }))] : []));
  }

  // ---------- Permisos ----------

  pedirPermiso(p) {
    const desde = performance.now() + 700;  // que un clic que ya venía en camino no autorice nada
    const responder = (respuesta, mas) => () => { if (performance.now() > desde) intentar("confirmar", {id: p.id, respuesta, ...mas?.()}); };
    const vista = p.vista.filter(v => v !== p.accion), regla = elegir(p.reglas.map((r, i) => [String(i), r]), "0", () => {}, {"aria-label": "Qué dejar permitido"});
    const duracion = elegir(DURACIONES, "hora", () => {}, {"aria-label": "Por cuánto tiempo"}), pregunta = p.categoria === "pregunta", plazo = el("div.plazo");
    plazo.style.setProperty("--espera", `${p.espera}s`);
    const t = this.trabajos.get(p.trabajo), [dibujo, riesgo] = RIESGOS[p.riesgo] || RIESGOS.bajo;
    const dato = (titulo, ...que) => el("div.dato", {}, el("dt", {}, titulo), el("dd", {}, que));
    const tarjeta = el("section.permiso", {role: "alertdialog", "aria-label": `${pregunta ? "Pregunta" : "Permiso"}: ${p.accion}`, tabindex: "-1", "data-riesgo": pregunta ? "" : p.riesgo},
      el("header", {}, icono(pregunta ? "info" : "permisos"), el("h2", {}, p.accion), !pregunta && el("span.riesgo", {}, icono(dibujo), riesgo)),
      el("dl.datos", {},
        vista.length > 0 && dato(pregunta ? "De qué se trata" : "Qué voy a hacer", el("ul.vista", {}, vista.slice(0, 400).map(lineaDeVista(vista)), vista.length > 400 && el("li", {}, `y ${vista.length - 400} más`))),
        p.motivo !== p.tipo_de_accion && !pregunta && dato("Por qué pregunto", frase(p.motivo)),
        t && dato("Para qué", `«${t.pedido.length > 160 ? t.pedido.slice(0, 160) + "…" : t.pedido}»`),
        p.vuelta && !pregunta && dato("Si te arrepientes", frase(p.vuelta))),
      el("div.botones", {}, boton(pregunta ? "Sí" : "Permitir", responder("si"), {}, "boton fuerte"),
        p.para_todo && boton("Permitir en todo este pedido", responder("todo")), el("button.boton", {type: "button", onclick: responder("no")}, "No", el("kbd", {}, "Esc"))),
      p.reglas.length > 0 && el("details", {}, el("summary", {}, "No volver a preguntar"), el("div.dos", {}, regla, duracion),
        boton("Permitir y recordarlo", responder("si", () => ({regla: Number(regla.value), duracion: duracion.value}))), el("small", {}, "Lo puedes quitar cuando quieras en Permisos.")),
      plazo);
    Object.assign(tarjeta, {rechazar: responder("no"), pregunta});
    this.permisos.set(p.id, tarjeta);
    $("permisos").append(tarjeta);
    tarjeta.focus({preventScroll: true});
    $("permisos").scrollTop += tarjeta.getBoundingClientRect().top - $("permisos").getBoundingClientRect().top - 8;  // si no entra entera, que se vea qué pide y no solo los botones
    emitir({tipo: "urgente"});
    if (t?.otraCharla || (t !== this.actual && (this.trabajos.has(this.actual?.id) || this.voz.boca.hablando))) return;
    if (!t || !(this.enVozAlta(t) || t.fondo && !this.muda)) return this.voz.campana(520, 520);
    this.voz.boca.decir(pregunta ? `Necesito que me contestes. ${frase(p.accion)}` : `Necesito tu permiso para ${minuscula(p.accion)}.`, {oculta: true});
    if (t.voz) this.voz.frase(20, false, true);  // se puede contestar «sí» o «no»
  }

  rechazarPermiso() {
    const ultima = [...this.permisos.values()].pop();
    ultima?.rechazar();
    return Boolean(ultima);
  }
}

// ---------- Filas ----------

const planDe = p => el("div.plan", {}, el("h2", {}, `Plan: ${p.pasos.filter(x => x.estado === "hecho").length} de ${p.pasos.length}`, p.cambios > 0 && el("small", {}, "corregido sobre la marcha")),
  el("ol", {}, p.pasos.map(x => el("li." + x.estado.replace(" ", "-"), {title: x.nota}, icono(ICONO_PASO[x.estado] || "punto"), el("span", {}, x.que)))));

function filaAccion(a) {
  const nota = a.nota ? frase(a.nota) : a.simulado ? "Simulado" : a.sinComprobar ? "No pude comprobarlo." : "";
  return el("li." + a.estado.replace(" ", "-"), {}, icono(ICONO_PASO[a.estado]), el("span", {}, a.texto, nota && el("small", {}, nota)));
}

const aporto = f => f.notas ? f.notas === 1 ? "Aportó un dato" : `Aportó ${f.notas} datos` : "No aportó nada";

/** Una fuente en el centro: si aportó algo, y qué se llegó a ver de ella. */
const fichaFuente = f => boton(f.sitio, () => intentar("enlace", {url: f.url}), {icono: f.notas ? "bien" : "menos", title: `${f.titulo}\n${aporto(f)}. ${frase(f.visto)}`}, f.notas ? "ficha util" : "ficha");
const filaFuente = f => fila(enlace(f.titulo || f.sitio, f.url), [f.sitio, f.oficial && "oficial", f.visto, minuscula(aporto(f))].filter(Boolean).join(" · "));
