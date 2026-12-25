// Pasarle archivos y carpetas: con el botón, arrastrándolos a la ventana o pegándolos.

import {$, api, avisar, boton, el, icono, intentar, mandarArchivo, peso} from "./nucleo.js";

const TOPE = 100e6;  // lo que se copia si no se encuentra el original
export const tamano = n => n < 1024 ? `${n} B` : n < 1024 ** 2 ? `${Math.round(n / 1024)} KB` : peso(n / 1024 ** 2);

let mesa;  // la que está armada: hay una sola

/** Escribe en el campo, sin mandarlo: el usuario lo termina o lo corrige. */
export function ponerEnCampo(texto) {
  const t = $("texto");
  t.value = texto;
  t.dispatchEvent(new Event("input"));  // crece con lo que tiene
  t.focus();
  t.setSelectionRange(texto.length, texto.length);
}

/** Abre el cuadro para elegir archivos. Devuelve si eligió alguno. */
export async function pedirArchivos() {
  const antes = mesa.lista.length;
  await mesa.elegir("archivos");
  return mesa.lista.length > antes;
}

export const rutaDe = x => x.ruta || `${x.donde.replace(/\\$/, "")}\\${x.nombre}`;

/** Lo que ya le había pasado, de nuevo sobre la mesa. Lo que ya no está, no va. */
export const reponer = async pasados => (await Promise.all(pasados.map(x => api("visor_adjuntar", {ruta: rutaDe(x)}).then(r => r.adjunto, () => null)))).filter(Boolean);
export const volverAPasar = async pasados => { for (const a of await reponer(pasados)) mesa.sumar(a); };

/** «Pedirle un cambio»: el archivo va con lo próximo que se escriba. */
export async function pedirCambio(ruta) {
  const r = await intentar("visor_adjuntar", {ruta});
  if (!r) return;
  mesa.sumar(r.adjunto);
  $("texto").focus();
}

export class Adjuntos {
  constructor() {
    mesa = this;
    this.lista = [];
    this.menu = el("div", {id: "que-pasar", hidden: true, role: "menu"},
      boton("Archivos", () => this.elegir("archivos"), {icono: "archivo", role: "menuitem"}), boton("Una carpeta o un proyecto", () => this.elegir("carpeta"), {icono: "proyectos", role: "menuitem"}),
      el("small", {}, "También puedes arrastrarlos hasta acá o pegarlos."));
    $("entrada").append(this.menu);
    $("adjuntar").onclick = () => this.ver(this.menu.hidden);
    addEventListener("pointerdown", e => { if (!this.menu.hidden && !e.target.closest("#que-pasar, #adjuntar")) this.ver(false); });
    addEventListener("keydown", e => { if (e.key === "Escape" && !this.menu.hidden) { e.stopImmediatePropagation(); this.ver(false); $("adjuntar").focus(); } }, true);
    this.conectarArrastre();
    $("texto").addEventListener("paste", e => {
      const archivos = [...e.clipboardData?.files || []];
      if (!archivos.length) return;
      e.preventDefault();
      this.recibir(archivos.map(a => ({archivo: a})));
    });
  }

  ver(si) {
    this.menu.hidden = !si;
    $("adjuntar").setAttribute("aria-expanded", String(si));
    if (si) this.menu.querySelector("button").focus();
  }

  async elegir(que) {
    this.ver(false);
    const r = await intentar("adjuntar", {que});
    for (const a of r?.adjuntos || []) this.sumar(a);
    for (const x of r?.fallas || []) avisar(x, "error");
    $("texto").focus();
  }

  sumar(a) {
    if (!this.lista.some(x => x.id === a.id)) this.lista.push(a);
    this.pintar();
  }

  pintar() {
    $("adjuntos").replaceChildren(...this.lista.map(a => el("li", {title: a.copia ? "No encontré el original, así que trabajo sobre una copia en Documentos, «Recibidos por ORION»" : a.donde},
      icono(a.carpeta ? "carpeta" : "archivo"), el("span", {}, a.nombre, el("small", {}, a.carpeta ? "carpeta" : tamano(a.tamano) + (a.copia ? " · copia" : ""))),
      boton("", () => { this.lista = this.lista.filter(x => x !== a); intentar("adjunto_quitar", {id: a.id}); this.pintar(); }, {icono: "cerrar", "aria-label": `Quitar ${a.nombre}`}, "redondo"))));
  }

  /** Los que van con el pedido que se está mandando. Quedan fuera de la vista. */
  tomar() {
    const van = this.lista;
    this.lista = [];
    this.pintar();
    return van;
  }

  conectarArrastre() {
    let adentro = 0;
    const trae = e => e.dataTransfer?.types.includes("Files"), marcar = si => document.body.classList.toggle("soltando", si);
    addEventListener("dragenter", e => { if (trae(e)) { e.preventDefault(); adentro++; marcar(true); } });
    addEventListener("dragleave", e => { if (trae(e) && --adentro <= 0) { adentro = 0; marcar(false); } });
    addEventListener("dragover", e => { if (trae(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; } });
    addEventListener("drop", e => {
      if (!trae(e)) return;
      e.preventDefault();
      adentro = 0;
      marcar(false);
      this.recibir([...e.dataTransfer.items].filter(x => x.kind === "file").map(x => ({archivo: x.getAsFile(), entrada: x.webkitGetAsEntry?.()})));
    });
  }

  /** El navegador no dice de dónde salió lo que se arrastra: ORION busca el original y, si no lo encuentra, recibe una copia. */
  async recibir(cosas) {
    $("adjuntos").classList.add("buscando");
    try {
      for (const {archivo, entrada} of cosas) {
        if (entrada?.isDirectory) await this.recibirCarpeta(entrada);
        else if (archivo) await this.recibirArchivo(archivo);
      }
    } catch (e) {
      avisar(e.message, "error");
    } finally {
      $("adjuntos").classList.remove("buscando");
      $("texto").focus();
    }
  }

  async recibirArchivo(archivo) {
    const r = await intentar("adjunto_ubicar", {nombre: archivo.name, tamano: archivo.size, fecha: archivo.lastModified});
    if (!r) return;
    if (r.adjunto) return this.sumar(r.adjunto);
    if (archivo.size > TOPE) return avisar(`${archivo.name} es muy grande para copiarlo. Pásamelo con el botón del clip.`, "error");
    this.sumar(await mandarArchivo(await archivo.arrayBuffer(), {nombre: archivo.name}));
  }

  async recibirCarpeta(entrada) {
    const nombres = await new Promise((bien, mal) => entrada.createReader().readEntries(x => bien(x.map(y => y.name)), mal)).catch(() => []);
    const r = await intentar("adjunto_ubicar", {nombre: entrada.name, adentro: nombres});
    if (r?.adjunto) return this.sumar(r.adjunto);
    if (!r) return;
    avisar(`No encontré dónde está la carpeta ${entrada.name}. Elígela en el cuadro que se abre.`);
    await this.elegir("carpeta");
  }
}
