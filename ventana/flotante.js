// La ventana chica que queda arriba de todo: en qué anda ORION, lo último que dijo y un lugar para hablarle.

import {traducirTodo} from "./idioma.js";
import {$, al, boton, el, icono, intentar} from "./nucleo.js";
import {botonDeHablar} from "./voz.js";

export const sePuede = "documentPictureInPicture" in window;
let viva = null;

function pintar(modo, texto, dicha) {
  if (!viva) return;
  viva.documento.body.dataset.modo = modo;
  viva.estado.textContent = texto || "Listo";
  viva.dicha.textContent = ["permiso", "pregunta"].includes(modo) ? "Ábreme para ver qué es y contestar." : dicha || $("dicho").textContent.slice(0, 200);
}
al("modo", e => pintar(e.modo, e.texto, e.dicha));

/** La abre o, si ya estaba, la cierra. Windows la mantiene adelante de las demás. */
export async function flotante(escena, voz) {
  if (documentPictureInPicture.window) return documentPictureInPicture.window.close();
  const v = await documentPictureInPicture.requestWindow({width: 380, height: 172}), d = v.document;
  setTimeout(() => traducirTodo(d));
  d.documentElement.lang = document.documentElement.lang;
  d.head.append(el("link", {rel: "stylesheet", href: new URL("/estilo.css", location).href}));
  const texto = el("input", {placeholder: "Pídele algo a ORION", "aria-label": "Pedido", autocomplete: "off", maxlength: "20000"});
  const micro = boton("", null, {icono: "micro", title: "Hablar", "aria-label": "Hablar"}, "redondo"), orbe = el("i.orbito", {"aria-hidden": "true"});
  viva = {documento: d, estado: el("p.anda", {role: "status"}), dicha: el("p.dicha", {"aria-live": "polite"})};
  botonDeHablar(micro, voz, () => escena.callarse());
  d.body.className = "flotante";
  d.body.append(document.querySelector("svg[hidden]").cloneNode(true),
    el("header", {}, orbe, el("div", {}, viva.estado, viva.dicha), boton("", () => { intentar("mostrar"); v.close(); }, {icono: "flotante", title: "Volver a la ventana grande", "aria-label": "Volver a la ventana grande"}, "redondo")),
    el("form", {onsubmit: e => {
      e.preventDefault();
      if (texto.value.trim()) escena.pedir(texto.value.trim());
      texto.value = "";
    }}, micro, texto, boton("", () => { if (!escena.interrumpir()) voz.dejar(); }, {icono: "alto", title: "Interrumpir", "aria-label": "Interrumpir"}, "redondo")));
  pintar(escena.modoVisto, escena.textoVisto, escena.dicha);
  const latir = () => {
    if (!viva) return;
    orbe.style.setProperty("--nivel", escena.sonido().toFixed(2));
    v.requestAnimationFrame(latir);
  };
  latir();
  v.addEventListener("pagehide", () => { viva = null; });
}
