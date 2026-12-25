// Las imágenes y los videos que aparecen en la charla: lo que dibuja o genera ORION, y lo que encuentra.

import {api, boton, el, icono, intentar} from "./nucleo.js";
import {ponerEnCampo} from "./adjuntos.js";
import {verAlLado} from "./chatformato.js";

const otraVersion = (que, titulo) => () => ponerEnCampo(`Haz otra versión de ${que} «${titulo}»: `);
const enCarpeta = ruta => boton("Mostrar en su carpeta", () => intentar("mostrar_archivo", {ruta}), {icono: "carpeta"}, "chico");

/** Lo que se puede hacer con una imagen, debajo de ella. */
function botones(e) {
  const caja = el("div.debajo");
  const pintar = ruta => caja.replaceChildren(boton("Ver grande", () => agrandar(e, ruta), {icono: "ojear"}, "chico"),
    ruta ? enCarpeta(ruta) : boton("Guardar una copia", async () => {
      const r = await intentar("visor_imagen", {titulo: e.titulo, datos: e.datos});
      if (r) pintar(r.ruta);
    }, {icono: "descargar"}, "chico"),
    e.url ? boton("Abrir su página", () => intentar("enlace", {url: e.url}), {icono: "enlace"}, "chico") : boton("Hacer otra versión", otraVersion("la imagen", e.titulo), {icono: "reintentar"}, "chico"));
  pintar(e.ruta);
  return caja;
}

/** Un cuadro. Lo que está guardado en la PC se agranda con un clic; de lo que está en internet se abre la página de donde salió. entero: con sus botones, como va en el chat. */
export function cuadro(e, entero = false) {
  const {titulo, datos, ruta, url, nota} = e, abrir = () => url ? intentar("enlace", {url}) : agrandar(e, ruta);
  return el("figure.imagen", {}, el("button", {type: "button", onclick: abrir, title: url ? "Abrir su página" : "Verla más grande"}, el("img", {src: datos, alt: titulo})),
    el("figcaption", {}, titulo, nota && el("small", {}, nota)), entero && botones(e));
}

function agrandar({titulo, datos}, ruta) {
  const img = el("img", {src: datos, alt: titulo}), v = el("dialog.visor", {"aria-label": titulo}, img, el("div.barra-botones", {},
    ruta && boton("Mostrar en la carpeta", () => { v.close(); intentar("mostrar_archivo", {ruta}); }, {icono: "carpeta"}), boton("Cerrar", () => v.close())));
  v.addEventListener("click", e => { if (e.target === v) v.close(); });  // afuera de la imagen
  v.addEventListener("close", () => setTimeout(() => v.remove(), 200));   // mientras tanto se ve cómo se va
  document.body.append(v);
  v.showModal();
  if (ruta) api("visor_abrir", {ruta}).then(r => {  // en la charla va una copia liviana: grande se ve la verdadera, apenas llega
    const entera = el("img", {src: r.url, alt: titulo});
    entera.decode().then(() => img.replaceWith(entera), () => {});
  }, () => {});
}

/** Cuando el navegador no puede con un archivo. */
export const noSeVe = (ruta, seAbre = true) => el("div.no-se-ve", {}, el("p", {}, "Este archivo no se puede ver aquí."), seAbre && boton("Abrirlo con su programa", () => intentar("visor_programa", {ruta})));

/** Un video, con su reproductor. No se baja entero: ORION lo va mandando por partes. */
export function cuadroVideo(e, entero = false) {
  const {titulo, ruta, nota} = e, hueco = el("div.hueco-video", {role: "status"}, icono("girar"), "Preparando el video");
  const figura = el("figure.imagen.de-video", {}, hueco, el("figcaption", {}, titulo, nota && el("small", {}, nota)),
    entero && el("div.debajo", {}, boton("Ver al costado", () => verAlLado({ruta}), {icono: "al-lado"}, "chico"), enCarpeta(ruta), boton("Hacer otra versión", otraVersion("el video", titulo), {icono: "reintentar"}, "chico")));
  api("visor_abrir", {ruta}).then(r => {
    const v = el("video", {src: r.url, controls: true, preload: "metadata", playsinline: true, "aria-label": titulo});
    v.addEventListener("error", () => v.replaceWith(noSeVe(ruta)));
    hueco.replaceWith(v);
  }).catch(x => hueco.replaceWith(el("div.no-se-ve", {}, el("p", {}, x.message))));
  return figura;
}
