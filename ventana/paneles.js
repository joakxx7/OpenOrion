// La parte derecha de la ventana: qué panel se ve y lo que comparten todos. Cada panel es una función que dibuja en la
// caja que recibe y, si hace falta, devuelve {al: {evento: función}, cerrar: función} para estar al día mientras se lo ve.

import {$, al, boton, el, emitir, icono, intentar} from "./nucleo.js";
import {ajustes} from "./paneles/ajustes.js";
import {charla} from "./paneles/charla.js";
import {equipo} from "./paneles/equipo.js";
import {evolucion} from "./paneles/evolucion.js";
import {habilidades} from "./paneles/habilidades.js";
import {memoria} from "./paneles/memoria.js";
import {permisos} from "./paneles/permisos.js";
import {proyectos} from "./paneles/proyectos.js";
import {registro} from "./paneles/registro.js";
import {rutinas} from "./paneles/rutinas.js";
import {tareas} from "./paneles/tareas.js";

// La barra, de arriba a abajo. Este orden es el de los atajos Ctrl + número, el de la búsqueda y el de la ayuda.
const TRAMOS = [
  ["", {charla: ["Chat", charla]}],
  ["Hacer", {tareas: ["Tareas", tareas], rutinas: ["Rutinas", rutinas], proyectos: ["Proyectos", proyectos]}],
  ["Saber", {memoria: ["Memoria", memoria], habilidades: ["Habilidades", habilidades], evolucion: ["Evolución", evolucion]}],
  ["Sistema", {equipo: ["Equipo", equipo], permisos: ["Permisos", permisos], registro: ["Registro", registro], ajustes: ["Ajustes", ajustes]}]];
const PANELES = Object.assign({}, ...TRAMOS.map(([, t]) => t));
export const LISTA = Object.keys(PANELES), titulo = id => PANELES[id][0];
/** Con qué teclas se abre: Ctrl y su número en la barra. Ajustes, con la coma, como en casi todos los programas. */
export const teclas = id => id === "ajustes" ? "Ctrl ," : LISTA.indexOf(id) < 9 ? `Ctrl ${LISTA.indexOf(id) + 1}` : "";
// Cuánto lugar pide cada uno. El resto va con lo normal.
const ANCHOS = ["evolucion", "habilidades", "equipo"], AMPLIOS = ["ajustes"];

export class Paneles {
  constructor(datos, escena, voz, orbe) {
    Object.assign(this, {datos, escena, voz, orbe, id: ""});
    const riel = $("riel");
    riel.append(boton("ORION", () => this.cerrar(), {icono: "orion", id: "marca", title: "Volver al centro"}, "pestana"), ...TRAMOS.map(([nombre, t]) =>
      el(nombre === "Sistema" ? "div.tramo.al-pie" : "div.tramo", nombre ? {role: "group", "aria-label": nombre} : {}, nombre && el("span.tramo-nombre", {"aria-hidden": "true"}, nombre), Object.entries(t).map(([id, [titulo]]) =>
        boton(titulo, () => this.id === id ? this.cerrar() : this.abrir(id), {icono: id, "data-panel": id, "aria-pressed": "false", title: [titulo, teclas(id)].filter(Boolean).join(" · ")}, "pestana")))),
      el("div", {id: "indicador", "aria-hidden": "true"}));
    new ResizeObserver(() => this.marcar()).observe(riel);  // si la ventana cambia de alto, el indicador va con su pestaña
    $("cerrar").onclick = () => this.cerrar();
    $("contenido").addEventListener("scroll", () => $("panel").classList.toggle("bajado", $("contenido").scrollTop > 4), {passive: true});
    al("*", e => this.vivo?.al?.[e.tipo]?.(e));
    al("urgente", () => { if (innerWidth < 1000 && this.id !== "charla") this.cerrar(); });  // que el panel no tape un permiso; en el chat se ve al pie de la conversación
  }

  /** vista: en qué parte del panel empezar, si tiene varias. */
  abrir(id, vista) {
    const [titulo, dibujar] = PANELES[id], caja = el("div.cuerpo-panel"), contenido = $("contenido");
    this.vivo?.cerrar?.();
    this.id = id;
    $("titulo").replaceChildren(icono(id), titulo);
    contenido.replaceChildren(caja);  // una caja nueva cada vez: lo que un panel anterior todavía espere no cae en este
    contenido.scrollTop = 0;
    $("panel").hidden = false;
    $("panel").classList.remove("bajado");
    $("panel").classList.toggle("amplio", AMPLIOS.includes(id));
    this.ancho(ANCHOS.includes(id));
    contenido.classList.add("recien");  // solo al abrir las filas entran con movimiento, no al actualizarse
    clearTimeout(this.reciente);
    this.reciente = setTimeout(() => contenido.classList.remove("recien"), 900);
    this.vivo = dibujar(caja, this, vista) || {};
    this.marcar();
  }

  cerrar() {
    if ($("panel").contains(document.activeElement)) $("riel").querySelector(`[data-panel="${this.id}"]`)?.focus({preventScroll: true});  // con el teclado, se vuelve a la barra
    this.vivo?.cerrar?.();
    this.vivo = null;
    this.id = "";
    $("panel").hidden = true;
    $("contenido").replaceChildren();
    this.marcar();
  }

  /** Los editores y los gráficos piden más lugar. Al salir del editor queda lo que pide la sección. */
  ancho(si) {
    $("panel").classList.toggle("ancho", si || ANCHOS.includes(this.id));
    this.orbe.despertar();
  }

  marcar() {
    let activo;
    for (const b of $("riel").querySelectorAll("[data-panel]")) {
      const on = b.dataset.panel === this.id;
      b.setAttribute("aria-pressed", on);
      if (on) activo = b;
    }
    const ind = $("indicador");
    if (ind && activo) {  // el indicador se desliza hasta el panel activo
      ind.style.setProperty("--iy", activo.offsetTop + "px");
      ind.style.setProperty("--ih", activo.offsetHeight + "px");
      ind.classList.add("visible");
    } else ind?.classList.remove("visible");
    this.orbe.despertar();
  }

  /** Guarda un ajuste. Devuelve false si no se pudo. */
  async ajustar(clave, valor) {
    const r = await intentar("ajuste", {clave, valor});
    if (!r) return false;
    Object.assign(this.datos.ajustes, r.ajustes);
    emitir({tipo: "ajustes", clave});
  }
}
