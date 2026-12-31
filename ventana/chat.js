// El chat a ventana completa: a la izquierda las conversaciones, en el medio la de ahora y a la derecha el archivo que estés mirando.
// La conversación la arma la escena. Acá se la acomoda, y al salir todo vuelve a su lugar.

import {idioma, t as traducir} from "./idioma.js";
import {$, al, api, avisar, boton, cuando, el, emitir, gustos, icono, intentar, mayuscula} from "./nucleo.js";
import {pedirArchivos, ponerEnCampo} from "./adjuntos.js";
import {Lateral} from "./chatlateral.js";
import {deAntes} from "./chatmensajes.js";

let abierto = null;  // el chat que se ve, si se ve

// Un archivo o un código que se quiere ver al costado: si el chat está cerrado, primero se abre.
al("ver_al_lado", ({que}) => abierto ? abierto.verAlLado(que) : emitir({tipo: "abrir", panel: "charla", vista: que}));

const ACCESOS = [
  ["clip", "Pasarme un archivo", "Y me preguntas lo que quieras", () => pedirArchivos()],
  ["proyectos", "Escribir código", "Un programa, una página, un arreglo", () => ponerEnCampo(traducir("Escribe un programa que "))],
  ["imagen", "Crear una imagen", "Cuéntame qué tiene que verse", () => ponerEnCampo(traducir("Crea una imagen de "))],
  ["video", "Crear un video", "Cuéntame qué tiene que pasar", () => ponerEnCampo(traducir("Crea un video de "))],
  ["archivo", "Revisar un archivo", "Te digo qué se puede mejorar", async () => { if (await pedirArchivos()) ponerEnCampo(traducir("Revisa este archivo y dime qué mejorarías.")); }]];

/** En qué grupo de la lista va una fecha. */
function grupo(iso) {
  const d = new Date(iso), hoy = new Date(), dias = Math.round((new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()) - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 864e5);
  if (dias < 2) return dias < 1 ? "Hoy" : "Ayer";
  if (dias < 7) return "Esta semana";
  if (dias < 30) return "Este mes";
  return mayuscula(d.toLocaleDateString(idioma, {month: "long", ...(d.getFullYear() !== hoy.getFullYear() && {year: "numeric"})}));
}
/** De cuándo es, en lo justo: la hora, el día de la semana o la fecha. */
const corto = (iso, g) => {
  const d = new Date(iso);
  if (["Hoy", "Ayer"].includes(g)) return d.toLocaleTimeString(idioma, {hour: "2-digit", minute: "2-digit", hourCycle: "h23"});
  return d.toLocaleDateString(idioma, g === "Esta semana" ? {weekday: "short"} : {day: "numeric", month: "short"});
};

export class Chat {
  /** vista: {ruta} o {codigo, nombre} para verlo al costado, o {charla: id} para abrir una de antes. */
  constructor(p, vista) {
    Object.assign(this, {p, escena: p.escena, leyendo: null, actual: null, cajon: false, pegado: true, charlas: [], vuelta: 0});
    abierto = this;
    document.body.classList.add("en-chat");
    p.orbe.tapar(true);
    this.armar();
    this.lateral = new Lateral(() => { document.body.classList.remove("con-lateral"); this.verLista(); $("texto").focus(); });
    $("panel").after(this.lateral.nodo);
    this.alMedir = () => this.verLista();
    addEventListener("resize", this.alMedir);
    // Si estabas en una charla de antes y escribes, sigue ahí: primero se la retoma y después va el pedido.
    this.alEnviar = e => {
      if (!this.leyendo || e.target.id !== "entrada") return;
      e.preventDefault();
      e.stopPropagation();
      if ($("texto").value.trim() || $("adjuntos").childElementCount) this.seguir().then(si => si && $("entrada").requestSubmit());
    };
    $("escena").addEventListener("submit", this.alEnviar, true);
    this.verLista();
    this.pintar();
    this.traerLista();
    if (vista?.charla) this.leer({id: vista.charla});
    else if (vista?.ruta || vista?.codigo !== undefined) this.verAlLado(vista);
    if (!vista) $("texto").focus();
  }

  armar() {
    this.botonLista = boton("", () => this.moverLista(), {icono: "lista-chat", "aria-label": "Conversaciones", title: "Conversaciones", "aria-controls": "chat-lista"}, "redondo");
    this.titulo = el("h1");
    this.barra = el("div", {id: "chat-barra"}, this.botonLista, this.titulo, boton("Nueva charla", () => this.nueva(), {icono: "mas", title: "Empezar de cero"}));
    $("cabeza").prepend(this.barra);

    this.busca = el("input", {type: "search", placeholder: "Buscar en tus charlas", "aria-label": "Buscar en tus charlas"});
    this.busca.addEventListener("input", () => { clearTimeout(this.tecleo); this.tecleo = setTimeout(() => this.traerLista(), 220); });
    this.filas = el("div.chat-filas");
    this.lista = el("aside", {id: "chat-lista", "aria-label": "Conversaciones"}, this.busca, this.filas);
    this.lista.addEventListener("keydown", e => {
      if (e.key !== "Escape" || !this.enCajon) return;
      e.stopPropagation();
      this.cajon = false;
      this.verLista();
      this.botonLista.focus();
    });

    this.vacio = el("section.chat-vacio", {}, icono("orion"), el("h2", {}, "¿En qué te ayudo?"), this.reservado = el("p", {}, "En modo privado: esta charla no se guarda."),
      el("ul", {}, ACCESOS.map(([dibujo, titulo, detalle, hacer]) => el("li", {}, el("button.acceso", {type: "button", onclick: hacer}, icono(dibujo), el("span", {}, el("b", {}, titulo), el("small", {}, detalle)))))));
    this.columna = el("div.chat-columna");
    this.rollo = el("div", {id: "chat-rollo"}, this.columna);
    this.alPie = boton("", () => this.alFinal(), {icono: "bajar", "aria-label": "Ir al final", title: "Ir al final", hidden: true}, "redondo al-pie-chat");
    this.aviso = el("div.chat-leyendo", {hidden: true});
    this.caja = el("section", {id: "chat", "aria-label": "Conversación"}, this.aviso, this.rollo, this.alPie);
    this.rollo.addEventListener("scroll", () => this.mirarPie(), {passive: true});
    this.caja.addEventListener("pointerdown", () => { if (this.enCajon && this.cajon) { this.cajon = false; this.verLista(); } });
    this.crece = new ResizeObserver(() => { if (this.pegado) this.alFinal(); else this.mirarPie(); });  // también cuando termina de llegar una imagen
    this.crece.observe(this.columna);
    this.crece.observe(this.rollo);
    $("cabeza").after(this.lista, this.caja);
  }

  cerrar() {
    abierto = null;
    this.lateral.apartar();
    this.crece.disconnect();
    clearTimeout(this.tecleo);
    clearTimeout(this.espera);
    removeEventListener("resize", this.alMedir);
    $("escena").removeEventListener("submit", this.alEnviar, true);
    for (const x of [this.barra, this.lista, this.caja, this.lateral.nodo]) x.remove();
    document.body.classList.remove("en-chat", "con-lateral");
    this.p.orbe.tapar(false);
  }

  /** Lo que le interesa de lo que va pasando. */
  get al() {
    return {
      charla_crecio: () => this.pintar(),
      trabajo: e => {
        if (e.origen !== "charla") return;
        if (this.leyendo) this.volver();
        this.alFinal();
      },
      fin: e => { if (["charla", "mision"].includes(e.origen)) this.traerPronto(); },
      cambio: e => this.lateral.alCambiar(e.ruta),
      ajustes: e => { this.pintar(); if (e.charla_nueva) { this.leyendo = null; this.pintar(); this.traerPronto(); } }};
  }

  // ---------- La conversación ----------

  get privado() { return Boolean(this.p.datos.ajustes["privado.activo"]); }

  pintar() {
    const {charla} = this.escena, l = this.leyendo, vacia = !l && !charla.childElementCount, que = l ? l.caja : vacia ? this.vacio : charla;
    if (this.columna.firstElementChild !== que) this.columna.replaceChildren(que);
    this.reservado.hidden = !this.privado;
    this.caja.classList.toggle("vacia", vacia);
    const titulo = l ? l.titulo : charla.querySelector(".yo")?.textContent || "Charla nueva";
    if (this.titulo.textContent !== titulo) {
      this.titulo.textContent = titulo;
      this.titulo.title = titulo;
    }
    this.aviso.hidden = !l;
  }

  mirarPie() {
    const r = this.rollo, falta = r.scrollHeight - r.scrollTop - r.clientHeight;
    if (falta < 90) this.pegado = true;
    else if (r.scrollTop < this.altura - 2) this.pegado = false;  // subió a leer: no se lo lleva para abajo. Si solo creció lo escrito, sigue pegado
    this.altura = r.scrollTop;
    this.alPie.hidden = falta < 240;
  }

  alFinal() {
    this.pegado = true;
    this.rollo.scrollTop = this.rollo.scrollHeight;
    this.alPie.hidden = true;
  }

  async nueva() {
    if (!await intentar("charla_nueva")) return;
    this.leyendo = null;
    this.escena.charlaNueva();
    this.pintar();
    this.traerLista();
    this.guardarCajon();
    $("texto").focus();
  }

  // ---------- Las de antes ----------

  /** Abre una charla guardada. Se puede leer, seguir o borrar. */
  async leer({id, primero = "", desde}) {
    this.guardarCajon();
    if (id === this.actual) return this.volver();
    const vuelta = ++this.vuelta, r = await intentar("charla", {id});
    if (!r || vuelta !== this.vuelta || abierto !== this) return;
    if (!r.mensajes.length) return avisar("Esa charla ya no está.");
    const caja = el("div.charla"), titulo = primero || r.mensajes.find(m => m.rol === "usuario")?.texto || "Charla";
    this.leyendo = {id, caja, titulo, mensajes: r.mensajes};
    const alla = {pedir: async (...a) => { if (await this.seguir()) this.escena.pedir(...a); }};  // «pedirlo otra vez», desde una de antes, la retoma
    for (const m of r.mensajes) deAntes(alla, caja, m);
    this.aviso.replaceChildren(icono("registro"), el("span", {}, `Una charla de antes · ${cuando(desde || r.mensajes[0].momento)}`),
      boton("Seguir esta charla", async () => { if (await this.seguir()) $("texto").focus(); }), boton("Volver a la de ahora", () => this.volver()));
    this.pintar();
    this.pintarLista();
    this.alFinal();
  }

  volver() {
    this.vuelta++;
    this.leyendo = null;
    this.pintar();
    this.pintarLista();
    this.alFinal();
  }

  /** Retoma la que se está leyendo: lo que se pida ahora sigue desde ahí. Devuelve si se pudo. */
  async seguir() {
    const l = this.leyendo;
    if (!l) return true;
    if ([...this.escena.trabajos.values()].some(t => !t.fondo)) {
      avisar("Estoy con un pedido de la otra charla. Espera a que termine, o detenlo, y seguimos con esta.");
      return false;
    }
    if (!await intentar("charla_seguir", {id: l.id})) return false;
    this.leyendo = null;
    this.actual = l.id;
    this.escena.charlaNueva();
    for (const m of l.mensajes) this.escena.recordarMensaje(m);
    this.pintar();
    this.pintarLista();
    this.alFinal();
    return true;
  }

  async borrar(id) {
    if (!await intentar("charla_borrar", {id})) return;
    if (id === this.actual) this.escena.charlaNueva();
    if (this.leyendo?.id === id) this.leyendo = null;
    this.pintar();
    await this.traerLista();
  }

  // ---------- La lista ----------

  traerPronto() {
    clearTimeout(this.espera);
    this.espera = setTimeout(() => this.traerLista(), 700);
  }

  async traerLista() {
    const texto = this.busca.value.trim();
    let r;
    try {
      r = await api("charlas", {texto});
    } catch (e) {
      return this.filas.replaceChildren(el("p.vacio", {role: "alert"}, e.message));
    }
    if (texto !== this.busca.value.trim() || abierto !== this) return;
    this.charlas = r.charlas;
    this.actual = r.actual ?? null;
    this.pintarLista();
  }

  pintarLista() {
    const texto = this.busca.value.trim(), elegida = this.leyendo ? this.leyendo.id : this.actual, foco = this.filas.contains(document.activeElement) && document.activeElement.closest("li")?.dataset.id;
    if (!this.charlas.length) return this.filas.replaceChildren(el("p.vacio", {role: "status"}, texto ? "Nada con esas palabras." : "Aquí van a quedar tus charlas."));
    const grupos = new Map();
    for (const c of this.charlas) {
      const g = grupo(c.hasta || c.desde);
      grupos.set(g, [...(grupos.get(g) || []), c]);
    }
    this.filas.replaceChildren(...[...grupos].map(([nombre, cuales]) => el("section", {}, el("h2", {}, nombre), el("ul", {}, cuales.map(c => this.fila(c, nombre, c.id === elegida))))));
    if (foco) this.filas.querySelector(`li[data-id="${foco}"] button`)?.focus({preventScroll: true});
  }

  fila(c, g, elegida) {
    const li = el("li" + (elegida ? ".elegida" : ""), {"data-id": c.id});
    const normal = () => li.replaceChildren(el("button.una-charla", {type: "button", title: c.primero, "aria-current": elegida && "true", onclick: () => this.leer(c)},
      el("span", {}, c.primero), el("small", {}, corto(c.hasta || c.desde, g))),
      boton("", preguntar, {icono: "basura", "aria-label": `Borrar: ${c.primero}`, title: "Borrar"}, "redondo"));
    const preguntar = () => {
      const si = boton("Borrar", () => this.borrar(c.id), {}, "boton peligro");
      li.replaceChildren(el("span.seguro", {}, "¿La borro?"), si, boton("No", () => { normal(); li.lastElementChild.focus(); }));
      si.focus();
    };
    normal();
    return li;
  }

  // Con lugar, la lista está siempre a la vista. Sin lugar, se abre por encima y se guarda sola al elegir.
  get enCajon() { return innerWidth <= 960 || this.lateral?.abierto && innerWidth < 1560; }

  moverLista() {
    if (this.enCajon) this.cajon = !this.cajon; else gustos.lista = !gustos.lista;
    this.verLista();
    if (this.enCajon && this.cajon) this.busca.focus();
  }

  guardarCajon() {
    this.cajon = false;
    this.verLista();
  }

  verLista() {
    const cajon = this.enCajon, seVe = cajon ? this.cajon : gustos.lista;
    if (!cajon) this.cajon = false;
    this.lista.hidden = !seVe;
    this.lista.classList.toggle("cajon", Boolean(cajon));
    document.body.classList.toggle("con-lista", seVe && !cajon);
    this.botonLista.setAttribute("aria-expanded", Boolean(seVe));
  }

  // ---------- Al costado ----------

  verAlLado(que) {
    document.body.classList.add("con-lateral");
    this.lateral.abrir(que);
    this.verLista();
  }
}
