// El panel de al lado del chat: ver un archivo, editarlo y guardarlo. Nada se guarda sin que el usuario apriete «Guardar».

import {api, avisar, boton, el, icono, intentar, numero} from "./nucleo.js";
import {pedirCambio, ponerEnCampo, tamano} from "./adjuntos.js";
import {colorear, lenguaje} from "./chatcolor.js";
import {copiar} from "./chatformato.js";
import {noSeVe} from "./imagenes.js";
import {cuadroCambio} from "./cambios.js";

const DIBUJO = {imagen: "imagen", video: "video", audio: "sonido"};
const PINTA_HASTA = 60_000;       // con más letras, el editor va sin colores: así escribir sigue siendo inmediato
const sinGuardar = new Map();     // archivo, o código de la charla → {texto, huella}: lo que se dejó a medias al cambiar de archivo o cerrar el chat

// ---------- El editor ----------

/** Un campo con números de línea y colores. Devuelve la caja; .valor es lo que tiene escrito. */
function editor(texto, familia, {editable, etiqueta, alCambiar, alGuardar, alSalir}) {
  const numeros = el("div.ed-numeros", {"aria-hidden": "true"}), pintado = el("pre.ed-pintado", {"aria-hidden": "true"});
  const campo = el("textarea.ed-campo", {value: texto, spellcheck: "false", wrap: "off", autocomplete: "off", autocapitalize: "off", "aria-label": etiqueta, readonly: !editable});
  const caja = el("div.editor-chat", {}, el("div.ed-orilla", {"aria-hidden": "true"}, numeros), el("div.ed-hoja", {}, pintado, campo));
  let lineas = 0;
  const pintar = () => {
    const v = campo.value, n = v.split("\n").length, simple = v.length > PINTA_HASTA || !familia;
    if (n !== lineas) {
      lineas = n;
      numeros.textContent = Array.from({length: n}, (_, i) => i + 1).join("\n");
      caja.style.setProperty("--digitos", Math.max(2, String(n).length));
    }
    caja.classList.toggle("simple", simple);
    pintado.replaceChildren(...(simple ? [] : colorear(v, familia)));
  };
  const correr = () => {
    numeros.style.setProperty("translate", `0 ${-campo.scrollTop}px`);
    pintado.style.setProperty("translate", `${-campo.scrollLeft}px ${-campo.scrollTop}px`);
  };
  const escribir = t => document.execCommand("insertText", false, t);  // así Ctrl Z lo deshace
  campo.addEventListener("scroll", correr, {passive: true});
  campo.addEventListener("input", () => { pintar(); correr(); alCambiar(); });
  campo.addEventListener("keydown", e => {
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); return alSalir(); }
    if (e.ctrlKey && !e.altKey && e.code === "KeyS") { e.preventDefault(); return alGuardar(); }
    if (!editable || e.ctrlKey || e.altKey || e.metaKey || e.isComposing) return;
    const antes = campo.value.slice(0, campo.selectionStart), renglon = antes.slice(antes.lastIndexOf("\n") + 1);
    if (e.key === "Tab" && !e.shiftKey) {
      e.preventDefault();
      escribir(/^\t/m.test(campo.value) ? "\t" : "    ");
    } else if (e.key === "Enter" && /^[ \t]+/.test(renglon)) {  // sigue a la misma altura
      e.preventDefault();
      escribir("\n" + renglon.match(/^[ \t]+/)[0]);
    }
  });
  Object.defineProperty(caja, "valor", {get: () => campo.value});
  caja.campo = campo;
  pintar();
  campo.setSelectionRange(0, 0);
  return caja;
}

// ---------- El panel ----------

export class Lateral {
  /** alCerrar: para que el chat recupere su lugar. */
  constructor(alCerrar) {
    this.alCerrar = alCerrar;
    this.nodo = el("aside", {id: "lateral", "aria-label": "Archivo", hidden: true});
    this.vuelta = 0;  // cada vez que se abre algo: lo que tarda en llegar de lo anterior no pisa lo nuevo
    this.nodo.addEventListener("keydown", e => {
      if (e.key !== "Escape") return;
      e.preventDefault();
      e.stopPropagation();
      this.cerrar();
    });
  }

  get abierto() { return !this.nodo.hidden; }
  get cambiado() { return Boolean(this.editor && this.editor.valor !== this.original); }

  /** que: {ruta} de un archivo, o {codigo, nombre, lenguaje} de algo que todavía no está guardado. */
  async abrir(que) {
    this.apartar();
    this.archivo = this.editor = null;
    this.que = que;
    const vuelta = ++this.vuelta;
    this.nodo.hidden = false;
    if (que.codigo !== undefined) return this.mostrar({tipo: "texto", texto: que.codigo, nombre: que.nombre, editable: true, nuevo: true, familia: lenguaje(que.lenguaje).familia});
    this.armar({nombre: que.ruta.split("\\").pop(), donde: "", ruta: que.ruta}, el("div.no-se-ve", {role: "status"}, icono("girar"), "Abriendo"), []);
    let f;
    try {
      f = await api("visor_abrir", {ruta: que.ruta, ...(que.como_texto && {como_texto: true})});
    } catch (e) {
      if (vuelta === this.vuelta) this.armar({nombre: que.ruta.split("\\").pop(), donde: "", ruta: ""}, el("div.no-se-ve", {role: "alert"}, icono("ojo"), el("p", {}, e.message)), []);
      return;
    }
    if (vuelta === this.vuelta) this.mostrar(f);
  }

  mostrar(f) {
    this.archivo = f;
    this.editor = null;
    this.conflicto = false;
    const acciones = [];
    let cuerpo;
    if (f.tipo === "texto" || f.tipo === "documento") {
      f.clave = f.ruta || `codigo:${f.texto}`;
      const guardado = f.editable && sinGuardar.get(f.clave);
      this.original = f.texto;
      this.editor = editor(guardado ? guardado.texto : f.texto, f.familia ?? lenguaje(f.nombre).familia, {editable: Boolean(f.editable), etiqueta: `Contenido de ${f.nombre}`,
        alCambiar: () => this.pintarEstado(), alGuardar: () => this.guardar(), alSalir: () => this.nodo.querySelector(".cerrar-lateral").focus()});
      cuerpo = this.editor;
      if (guardado) {
        f.huella = guardado.huella;
        sinGuardar.delete(f.clave);
      }
      acciones.push(boton("Copiar", e => copiar(this.editor.valor, e.currentTarget), {icono: "copiar"}, "chico"));
      if (f.editable) acciones.push(boton("Comparar", () => this.comparar(), {icono: "ojo", title: "Revisar cambios antes de guardar"}, "chico"));
      this.armar(f, cuerpo, acciones);
      if (guardado) this.decir("Aquí está lo que habías escrito y no guardaste.", [boton("Descartarlo", () => { this.original = this.editor.valor; this.abrir(this.que); })]);
      else if (f.nota) this.decir(f.nota);
      return;
    }
    if (f.tipo === "imagen") {
      cuerpo = el("div.medio", {}, el("img", {src: f.url, alt: f.nombre, onerror: e => e.target.replaceWith(noSeVe(f.ruta, f.se_abre))}));
      if (f.tiene_texto) acciones.push(boton("Ver su código", () => this.abrir({ruta: f.ruta, como_texto: true}), {icono: "proyectos"}, "chico"));
    } else if (f.tipo === "video" || f.tipo === "audio") {
      cuerpo = el("div.medio", {}, el(f.tipo, {src: f.url, controls: true, preload: "metadata", "aria-label": f.nombre, onerror: e => e.target.replaceWith(noSeVe(f.ruta, f.se_abre))}));
    } else cuerpo = el("div.no-se-ve", {}, icono("archivo"), el("p", {}, f.nota));
    this.armar(f, cuerpo, acciones);
  }

  async comparar() {
    if (!this.cambiado) return avisar("No hay cambios para comparar.");
    const editor = this.editor, antes = this.original || "", despues = editor.valor;
    const r = await intentar("visor_comparar", {antes, despues});
    if (!r || editor !== this.editor || despues !== editor.valor || antes !== (this.original || "")) return;
    const dialogo = el("dialog.comparacion", {"aria-label": "Cambios sin guardar", onclose: () => {
      dialogo.remove();
      editor.campo.focus();
    }}, el("h2", {}, "Cambios sin guardar"), cuadroCambio({...r, nombre: this.archivo.nombre}, true, true),
      boton("Volver al editor", () => dialogo.close(), {icono: "volver"}));
    document.body.append(dialogo);
    dialogo.showModal();
  }

  armar(f, cuerpo, acciones) {
    const deTexto = ["texto", "documento"].includes(f.tipo);
    this.aviso = el("div.aviso-lateral", {role: "status", hidden: true});
    this.pie = el("small.estado-lateral");
    this.boton = f.editable && boton("Guardar", () => this.guardar(), {icono: "guardar", title: "Ctrl S"}, "boton fuerte guardar-lateral");
    this.nodo.replaceChildren(el("header", {}, icono(DIBUJO[f.tipo] || "archivo"), el("div", {}, el("h2", {title: f.ruta || ""}, f.nombre), el("small", {title: f.donde || ""}, f.nuevo ? "Todavía no está guardado" : f.donde || "")),
      this.boton || "", boton("", () => this.cerrar(), {icono: "cerrar", "aria-label": "Cerrar el archivo", title: "Cerrar"}, "redondo cerrar-lateral")),
      el("div.acciones-lateral", {}, acciones, f.ruta && f.tipo && boton("Mostrar en su carpeta", () => intentar("mostrar_archivo", {ruta: f.ruta}), {icono: "carpeta"}, "chico"),
        f.se_abre && boton("Abrir con su programa", () => intentar("visor_programa", {ruta: f.ruta}), {icono: "enlace"}, "chico"),
        f.tipo && boton("Pedirle un cambio a ORION", () => this.pedir(), {icono: "charla"}, "chico")),
      this.aviso, el("div.cuerpo-lateral" + (deTexto ? ".con-editor" : ""), {}, cuerpo), this.pie);
    this.pintarEstado();
  }

  pintarEstado(dicho = "") {
    const f = this.archivo || {}, cambiado = this.cambiado;
    this.nodo.classList.toggle("cambiado", cambiado);
    if (this.boton) this.boton.disabled = !cambiado && !f.nuevo;
    this.pie.replaceChildren(...[dicho || (cambiado ? "Sin guardar" : ""), this.editor && `${numero(this.editor.valor.split("\n").length)} líneas`, f.codificacion, f.tamano != null && tamano(f.tamano)]
      .filter(Boolean).flatMap((x, i) => [i ? " · " : "", x]));
  }

  /** Un renglón arriba del archivo, con lo que haya que decidir. */
  decir(texto, botones = [], ojo = false) {
    this.aviso.hidden = !texto;
    this.aviso.classList.toggle("ojo", ojo);
    this.aviso.replaceChildren(...(texto ? [icono(ojo ? "ojo" : "info"), el("p", {}, texto), el("div.botones", {}, botones)] : []));
  }

  // ---------- Guardar ----------

  /** Devuelve si quedó guardado. pisar: ya sabe que en el disco hay otra cosa, y quiere quedarse con lo suyo. */
  async guardar(pisar = false) {
    const f = this.archivo;
    if (!this.editor || !f?.editable || this.guardando) return false;
    if (f.nuevo) return this.ponerNombre();
    if (!this.cambiado && !pisar) return true;
    const texto = this.editor.valor;
    this.guardando = true;
    const r = await intentar("visor_guardar", {ruta: f.ruta, texto, huella: f.huella, ...(pisar && {pisar: true})});
    this.guardando = false;
    if (!r || this.archivo !== f) return Boolean(r && !r.cambio);
    if (r.cambio) {
      this.decir("El archivo cambió en el disco desde que lo abriste.", [boton("Guardar lo mío igual", () => this.guardar(true)),
        boton("Ver el del disco", () => { this.original = this.editor.valor; this.abrir({ruta: f.ruta}); }), boton("Seguir editando", () => this.decir(""))], true);
      return false;
    }
    Object.assign(f, {huella: r.huella, tamano: r.tamano ?? f.tamano});
    this.original = texto;
    this.decir(r.igual ? "" : ["Guardado.", r.nota].filter(Boolean).join(" "), r.deshacer ? [boton("Volver a como estaba", async () => {
      if (!await intentar("deshacer", {id: r.deshacer})) return;
      this.original = this.editor.valor;
      await this.abrir({ruta: f.ruta});
      this.decir("Quedó como estaba.");
    })] : []);
    this.pintarEstado();
    return true;
  }

  ponerNombre() {
    const nombre = el("input", {value: this.archivo.nombre, "aria-label": "Nombre del archivo", maxlength: "100", spellcheck: "false"});
    this.decir("¿Con qué nombre? Va a Documentos, en la carpeta ORION.", [el("form", {onsubmit: async e => {
      e.preventDefault();
      if (!nombre.value.trim()) return nombre.focus();
      const r = await intentar("visor_nuevo", {nombre: nombre.value.trim(), texto: this.editor.valor});
      if (!r) return;
      this.original = this.editor.valor;
      await this.abrir({ruta: r.ruta});
      this.decir(`Guardado como ${r.nombre}.`);
    }}, nombre, el("button.boton.fuerte", {}, "Guardar"))]);
    nombre.focus();
    nombre.setSelectionRange(0, Math.max(0, nombre.value.lastIndexOf(".")));
    return false;
  }

  // ---------- Lo demás ----------

  pedir() {
    const f = this.archivo;
    if (f.ruta) {
      if (this.cambiado) return this.decir("Guarda primero lo que escribiste, así ORION lo ve.", [boton("Guardar", async () => { if (await this.guardar()) this.pedir(); }, {}, "boton fuerte")]);
      return pedirCambio(f.ruta);
    }
    if (this.editor.valor.length > 15_000) return avisar("Es largo para mandarlo en un mensaje. Guárdalo como archivo y se lo pasas.");
    ponerEnCampo(`Con este código:\n\`\`\`\n${this.editor.valor}\n\`\`\`\n`);
  }

  /** ORION cambió un archivo: si es el que está abierto, se ve lo nuevo. Si el usuario estaba escribiendo, se le avisa y no se toca lo suyo. */
  alCambiar(ruta) {
    if (!this.abierto || this.archivo?.ruta?.toLowerCase() !== ruta.toLowerCase()) return;
    clearTimeout(this.espera);
    this.espera = setTimeout(() => {
      if (this.archivo?.ruta?.toLowerCase() !== ruta.toLowerCase()) return;
      if (!this.cambiado) return this.abrir({ruta: this.archivo.ruta});
      this.decir("ORION acaba de cambiar este archivo, y tú tienes cambios sin guardar.", [boton("Ver el suyo", () => { this.original = this.editor.valor; this.abrir({ruta: this.archivo.ruta}); }), boton("Seguir con lo mío", () => this.decir(""))], true);
    }, 400);
  }

  /** Lo que quedó escrito sin guardar no se pierde: vuelve al abrir ese archivo. */
  apartar() {
    if (!this.cambiado || !this.archivo?.editable) return;
    sinGuardar.set(this.archivo.clave, {texto: this.editor.valor, huella: this.archivo.huella});
    avisar(`${this.archivo.nombre} quedó sin guardar. Si lo vuelves a abrir, están tus cambios.`);
  }

  cerrar(ya = false) {
    if (!ya && this.cambiado) {
      this.decir("Tienes cambios sin guardar.", [boton("Guardar", async () => { if (await this.guardar()) this.cerrar(true); }, {}, "boton fuerte"),
        boton("Cerrar sin guardar", () => { this.original = this.editor.valor; this.cerrar(true); }), boton("Seguir editando", () => { this.decir(""); this.editor.campo.focus(); })], true);
      return this.aviso.querySelector("button").focus();
    }
    this.vuelta++;
    this.nodo.hidden = true;
    this.nodo.replaceChildren();
    this.archivo = this.editor = null;
    this.alCerrar();
  }
}
