// Lo que ORION le va cambiando a los archivos: en rojo lo que saca y en verde lo que pone, en el momento en que pasa.

import {boton, el, icono, intentar, numero} from "./nucleo.js";
import {verAlLado} from "./chatformato.js";

const cuantas = c => [c.puso > 0 && el("b.puso", {}, `+${numero(c.puso)}`), c.saco > 0 && el("b.saco", {}, `−${numero(c.saco)}`), !c.puso && !c.saco && el("small", {}, "quedó como estaba")];
const CLASE = {"+": "li.puso", "-": "li.saco", "…": "li.salto"};
const EN_VOZ = {"+": "Puso: ", "-": "Sacó: "};

function filaCambio([signo, n, texto], i) {
  const li = el(CLASE[signo] || "li", {}, el("i", {"aria-hidden": "true"}, n || ""), el("i", {"aria-hidden": "true"}, signo === "-" ? "−" : signo), el("code", {}, EN_VOZ[signo] && el("span.oculto", {}, EN_VOZ[signo]), texto || " "));
  li.style.setProperty("--i", Math.min(i, 40));
  return li;
}

const renglones = c => el("ol", {tabindex: "0", "aria-label": `Qué cambió en ${c.nombre}`}, c.filas.map(filaCambio), c.mas > 0 && el("li.salto", {}, el("i"), el("i"), el("code", {}, `y ${numero(c.mas)} líneas más`)));

/** Un archivo con sus líneas. abierto: a la vista, o solo el título. */
export function cuadroCambio(c, abierto, borrador = false) {
  return el("details.cambio", {open: abierto},
    el("summary", {}, icono("lapiz"), el("span", {}, c.nombre, c.nuevo && el("small", {}, "nuevo")), cuantas(c)),
    c.filas.length > 0 && renglones(c),
    !borrador && el("div.barra-botones", {}, boton("Abrir al costado", () => verAlLado({ruta: c.ruta}), {icono: "al-lado"}), boton("Ver en su carpeta", () => intentar("mostrar_archivo", {ruta: c.ruta}), {icono: "carpeta"})));
}

/** Todos los de un pedido. Mientras trabaja se ve abierto el último; al terminar, el resumen. */
export function cuadrosCambios(cambios, listo) {
  if (!cambios.length) return [];
  const total = {puso: cambios.reduce((n, c) => n + c.puso, 0), saco: cambios.reduce((n, c) => n + c.saco, 0)}, nuevos = cambios.filter(c => c.nuevo).length, viejos = cambios.length - nuevos;
  const titulo = [viejos && `${viejos} ${viejos === 1 ? "archivo cambiado" : "archivos cambiados"}`, nuevos && `${nuevos} ${nuevos === 1 ? "nuevo" : "nuevos"}`].filter(Boolean).join(" y ");
  return [cambios.length > 1 && el("p.total-cambios", {}, titulo, cuantas(total)), ...cambios.map((c, i) => cuadroCambio(c, i === cambios.length - 1 && (!listo || cambios.length === 1)))].filter(Boolean);
}

/** En el chat: cada archivo es una ficha que se abre con un clic, y aparte se despliega qué cambió. */
export function fichasCambios(cambios, listo) {
  return cambios.map((c, i) => el("div.archivo-chat", {}, el("button.abrir-archivo", {type: "button", title: `${c.ruta}\nAbrir al costado`, onclick: () => verAlLado({ruta: c.ruta})}, icono("archivo"),
    el("span", {}, el("b", {}, c.nombre), el("small", {}, c.nuevo ? "Archivo nuevo" : "Archivo cambiado")), el("span.cuantas", {}, cuantas(c)), icono("al-lado")),
    c.filas.length > 0 && el("details.cambio", {open: !listo && i === cambios.length - 1}, el("summary", {}, "Qué cambió"), renglones(c))));
}

/** Las líneas de un permiso, con color si son un cambio en un archivo. */
export const lineaDeVista = vista => {
  const cambia = vista.some(v => /^(?:Archivo(?: nuevo)?: |@@ )/.test(v));
  return v => el(cambia && v.startsWith("+") ? "li.puso" : cambia && v.startsWith("-") ? "li.saco" : "li", {}, v);
};
