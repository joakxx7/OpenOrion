// Arriba, siempre a la vista: cuánto se usa de la PC. Si la ventana está tapada no pregunta nada ni se dibuja el orbe.

import {$, al, api, el, icono, numero} from "./nucleo.js";

const CADA = 4000;
const PARTES = [["cpu", "CPU", "Procesador"], ["gpu", "GPU", "Placa de video"], ["vram", "VRAM", "Memoria de video"], ["ram", "RAM", "Memoria RAM"]];

export function conectarConsumo(orbe, paneles) {
  const caja = $("consumo"), mini = {};
  for (const [id, corto, largo] of PARTES) {
    const valor = el("b", {}, "—"), nodo = el("span.mini", {}, el("abbr", {title: largo}, corto), valor, el("i"));
    mini[id] = {nodo, poner(parte, texto) {
      valor.textContent = parte == null ? "—" : texto;
      nodo.style.setProperty("--cuanto", Math.min(1, parte ?? 0));
      nodo.dataset.nivel = parte >= .95 ? "mal" : parte >= .85 ? "ojo" : "";
    }};
  }
  const modelo = el("span.modelo-listo", {}, icono("chip"), el("span"));
  caja.append(...PARTES.map(([id]) => mini[id].nodo), modelo);
  caja.onclick = () => paneles.id === "equipo" ? paneles.cerrar() : paneles.abrir("equipo");

  let tapada = false, reloj = 0;
  const giga = ([usada, total]) => [usada / total, `${numero(usada, 1)} GB`];
  async function mirar() {
    clearTimeout(reloj);
    if (tapada || document.hidden) return;
    if (caja.offsetWidth) {
      const e = await api("pulso").catch(() => null);
      if (e) {
        mini.cpu.poner(e.cpu == null ? null : e.cpu / 100, `${e.cpu} %`);
        mini.gpu.poner(e.gpu == null ? null : e.gpu / 100, `${e.gpu} %`);
        mini.vram.poner(...(e.vram ? giga(e.vram) : [null]));
        mini.ram.poner(...giga(e.ram));
        modelo.lastChild.textContent = e.modelo ? "Listo" : "Descansa";
        modelo.classList.toggle("listo", Boolean(e.modelo));
        modelo.title = e.modelo ? `El modelo ${e.modelo.nombre} está en memoria y contesta enseguida. Si no lo usas, la libera solo.` :
          "El modelo no ocupa memoria de video. Se carga solo cuando le pides algo.";
      }
    }
    clearTimeout(reloj);
    reloj = setTimeout(mirar, CADA);
  }
  let vence = 0;
  const tapar = si => {
    clearTimeout(vence);
    if (si) vence = setTimeout(tapar, 15000, false);  // ORION lo repite mientras siga tapada: si no llega más, se ve
    if (si === tapada) return;
    tapada = si;
    orbe.tapar(si);
    mirar();
  };
  al("tapada", e => tapar(e.si));
  for (const que of ["pointermove", "keydown", "focus"]) addEventListener(que, () => tapada && tapar(false), {passive: true});  // si la está usando, la está viendo
  al("fin trabajo gaming", () => setTimeout(mirar, 300));
  document.addEventListener("visibilitychange", mirar);
  mirar();
}
