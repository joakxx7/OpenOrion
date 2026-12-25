// Los mensajes del chat y lo que se puede hacer con cada uno: copiar, corregir y volver a pedir.

import {boton, cuando, el, icono, intentar} from "./nucleo.js";
import {ponerEnCampo, reponer, rutaDe, volverAPasar} from "./adjuntos.js";
import {conFormato, copiar, verAlLado} from "./chatformato.js";

const accion = (titulo, dibujo, hacer) => boton("", hacer, {icono: dibujo, title: titulo, "aria-label": titulo}, "redondo");

/** Lo mismo otra vez, con los archivos que llevaba. */
export const pedirOtraVez = async (escena, texto, pasados = []) => escena.pedir(texto, {pasados: await reponer(pasados)});

/** Lo que dijo el usuario. */
export function mio(escena, texto, pasados = [], datos = {}) {
  return el("div.mio", {}, pasados.length > 0 && el("ul.pasados", {"aria-label": "Lo que le pasaste"}, pasados.map(x => el("li", {}, el("button", {type: "button", title: x.carpeta ? "Mostrar la carpeta" : "Abrir al costado",
    onclick: () => x.carpeta ? intentar("mostrar_archivo", {ruta: rutaDe(x)}) : verAlLado({ruta: rutaDe(x)})}, icono(x.carpeta ? "carpeta" : "archivo"), el("span", {}, x.nombre))))),
    el("div.menu-mensaje", {role: "group", "aria-label": "Tu mensaje"}, accion("Copiar", "copiar", e => copiar(texto, e.currentTarget)),
      accion("Corregirlo y mandarlo de nuevo", "lapiz", async () => { ponerEnCampo(texto); await volverAPasar(pasados); }), accion("Pedirlo otra vez", "reintentar", () => pedirOtraVez(escena, texto, pasados))),
    el("p.yo", datos, texto));
}

/** Los botones de una respuesta. texto: una función, porque la respuesta va creciendo. */
export const deRespuesta = (texto, otraVez) => [accion("Copiar la respuesta", "copiar", e => copiar(texto(), e.currentTarget)), otraVez && accion("Contestar otra vez", "reintentar", otraVez)];

/** Mensajes guardados, en turnos: lo que pidió y lo que se le contestó. ultimo: el turno en el que sigue. */
export function deAntes(escena, caja, m) {
  const suyo = m.rol === "usuario", datos = {title: cuando(m.momento)};
  if (suyo || !caja.lastElementChild) {
    caja.append(el("article.turno", {}, suyo && mio(escena, m.texto, [], datos)));
    caja.lastElementChild.pedido = suyo ? m.texto : "";
  }
  if (suyo) return;
  const turno = caja.lastElementChild, {pedido} = turno;
  turno.append(el("div.orion", datos, conFormato(m.texto)), el("div.cierre", {}, deRespuesta(() => m.texto, pedido && (() => pedirOtraVez(escena, pedido)))));
}
