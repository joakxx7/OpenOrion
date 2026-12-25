// Ctrl + K: un solo lugar para llegar a todo sin usar el mouse. Y F1: qué teclas sirven.

import {$, api, boton, el, gustos, icono, intentar, llano} from "./nucleo.js";
import {LISTA, teclas, titulo} from "./paneles.js";
import {losAjustes} from "./paneles/ajustes.js";
import {flotante, sePuede} from "./flotante.js";

/** Abre un cuadro que se cierra con Escape o con un clic afuera. */
function cuadro(clase, etiqueta, ...hijos) {
  const d = el("dialog." + clase, {"aria-label": etiqueta}, hijos);
  d.addEventListener("click", e => { if (e.target === d) d.close(); });
  d.addEventListener("close", () => setTimeout(() => d.remove(), 200));   // mientras tanto se ve cómo se va
  document.body.append(d);
  d.showModal();
  return d;
}

/** Lo que se puede hacer desde acá. Cada uno: [dibujo, texto, detalle, función]. */
function acciones({datos, escena, voz, paneles}) {
  const a = datos.ajustes, poner = (clave, valor) => () => intentar("ajuste", {clave, valor});
  return [
    ...LISTA.map(id => [id, titulo(id), ["Sección", teclas(id)].filter(Boolean).join(" · "), () => paneles.abrir(id)]),
    ["mas", "Nueva charla", "Empieza un chat de cero", async () => { if (await intentar("charla_nueva")) escena.charlaNueva(); }],
    ["micro", "Hablarle", "Ctrl M", () => { escena.callarse(); voz.frase(); }],
    ["ondas", gustos.siempre ? "Dejar de oír «ORION»" : "Atender cuando digo «ORION»", "Micrófono", () => { gustos.siempre = !gustos.siempre; voz.revisar(); }],
    ["privado", a["privado.activo"] ? "Salir del modo privado" : "Modo privado", "Lo que pidas no queda escrito", poner("privado.activo", !a["privado.activo"])],
    ["silencio", a.silencio ? "Volver a hablar" : "Contestar solo por escrito", "Voz", poner("silencio", !a.silencio)],
    ["mando", datos.gaming.activo ? "Salir del modo gaming" : "Modo gaming", "Deja libre la placa de video", () => intentar("gaming", {activo: !datos.gaming.activo})],
    ["chip", "Liberar la memoria de video", "Descarga el modelo ya mismo", () => intentar("soltar_modelo")],
    sePuede && ["flotante", "Ventana chica", "Queda siempre adelante", () => flotante(escena, voz).catch(() => {})],
    ["permisos", "Qué puede hacer sin preguntar", "Permisos", () => paneles.abrir("permisos")],
    ["equipo", "Revisar la salud de la PC", "Equipo", () => paneles.abrir("equipo", "salud")],
    ["evolucion", "Probar a ORION", "Evolución", () => paneles.abrir("evolucion", "pruebas")],
    ["evolucion", "Buscar qué mejorar de ORION", "Evolución", () => paneles.abrir("evolucion", "mejoras")],
    ["habilidades", "Skills", "Habilidades", () => paneles.abrir("habilidades", "skills")],
    ["enlace", "Conectores", "Habilidades: Notion, GitHub, Canva y más", () => paneles.abrir("habilidades", "conectores")],
    ["habilidades", "Herramientas que programó ORION", "Habilidades", () => paneles.abrir("habilidades", "herramientas")],
    ["memoria", "Charlas anteriores", "Memoria", () => paneles.abrir("memoria", "charlas")],
    ["teclado", "Atajos de teclado", "F1", () => ayuda(a)],
    ["alto", "Detener todo", a.atajo_parada.toUpperCase().replaceAll("+", " "), () => intentar("detener")]].filter(Boolean);
}

export async function buscarTodo(p) {
  let todo = acciones(p), vistos = [], cual = 0;
  const deAjustes = losAjustes(p).map(([dibujo, que, lugar, donde, otras]) => [dibujo, que, lugar, () => p.paneles.abrir("ajustes", donde), otras]);  // solo al buscar: son muchos
  const lista = el("ul", {role: "listbox", id: "hallados"}), texto = el("input", {placeholder: "Busca un panel, una rutina, un ajuste… o pídeme algo", "aria-label": "Buscar o pedir",
    role: "combobox", "aria-expanded": "true", "aria-controls": "hallados", autocomplete: "off", maxlength: "2000"});
  const d = cuadro("paleta", "Buscar", el("div.busqueda", {}, icono("buscar"), texto, el("kbd", {}, "Esc")), lista);
  const usar = x => { d.close(); x[3](); };

  function dibujar() {
    const buscado = llano(texto.value.trim()), palabras = buscado.split(/\s+/).filter(Boolean);
    const puntos = x => { const t = llano(x[1]); return t.startsWith(buscado) ? 3 : t.includes(buscado) ? 2 : palabras.every(w => llano(`${x[1]} ${x[2]} ${x[4] || ""}`).includes(w)) ? 1 : 0; };
    vistos = (buscado ? [...todo, ...deAjustes] : todo).map(x => [puntos(x), x]).filter(([n]) => n).sort((a, b) => b[0] - a[0]).map(([, x]) => x).slice(0, 40);
    if (buscado) vistos.push(["enviar", `Pedirle a ORION: «${texto.value.trim()}»`, "", () => p.pedir(texto.value.trim())]);
    cual = Math.min(cual, vistos.length - 1);
    lista.replaceChildren(...vistos.map((x, i) => el("li", {role: "option", id: `hallado-${i}`, "aria-selected": String(i === cual), onclick: () => usar(x), onpointermove: () => { if (cual !== i) { cual = i; marcar(); } }},
      icono(x[0]), el("span", {}, x[1]), x[2] && el("small", {}, x[2]))));
    marcar();
  }
  function marcar() {
    [...lista.children].forEach((x, i) => x.setAttribute("aria-selected", String(i === cual)));
    lista.children[cual]?.scrollIntoView({block: "nearest"});
    texto.setAttribute("aria-activedescendant", `hallado-${cual}`);
  }
  texto.addEventListener("input", () => { cual = 0; dibujar(); });
  texto.addEventListener("keydown", e => {
    const paso = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (paso) { e.preventDefault(); cual = (cual + paso + vistos.length) % vistos.length; marcar(); }
    if (e.key === "Enter" && vistos[cual]) { e.preventDefault(); usar(vistos[cual]); }
  });
  dibujar();
  texto.focus();

  // Lo del usuario llega un momento después, y se suma sin mover lo que está eligiendo.
  const [rutinas, habilidades] = await Promise.all([api("rutinas").catch(() => ({rutinas: []})), api("habilidades").catch(() => ({habilidades: []}))]);
  if (!d.isConnected) return;
  todo = [...todo,
    ...rutinas.rutinas.map(r => ["rutinas", r.nombre, "Hacer esta rutina", () => intentar("rutina_lanzar", {id: r.id})]),
    ...habilidades.habilidades.filter(h => h.activa !== false).slice(0, 60).map(h => ["habilidades", h.nombre, "Habilidad", () => p.paneles.abrir("habilidades")])];
  dibujar();
}

const enTeclas = atajo => atajo.split("+").map(x => x.charAt(0).toUpperCase() + x.slice(1));

export function ayuda(ajustes) {
  const filas = [
    ["En cualquier programa", [[enTeclas(ajustes.atajo_hablar), "Hablarle. Mantenido, te escucha hasta que lo sueltes"], [enTeclas(ajustes.atajo_parada), "Detener todo al instante"]]],
    ["En esta ventana", [[["Ctrl", "K"], "Buscar cualquier cosa, o pedirla"], [["Ctrl", "M"], "Abrir o cerrar el micrófono"], [["Ctrl", "1"], `a 9: abrir o cerrar ${titulo(LISTA[0])}, ${titulo(LISTA[1])}, ${titulo(LISTA[2])}… en el orden de la barra`], [["Ctrl", ","], "Abrir o cerrar Ajustes"], [["/"], "Ir a escribir"],
      [["↑"], "Repetir un pedido anterior"], [["Mayús", "Enter"], "Otra línea en el mismo pedido"], [["Esc"], "No, interrumpir, o cerrar la sección"], [["Esc", "Esc"], "Cortar también lo que va por su cuenta"], [["F1"], "Esta ayuda"]]]];
  const d = cuadro("ayuda", "Atajos de teclado", el("header", {}, el("h2", {}, "Atajos de teclado"), boton("", () => d.close(), {icono: "cerrar", "aria-label": "Cerrar"}, "redondo")),
    filas.map(([t, f]) => el("section", {}, el("h3", {}, t), el("dl", {}, f.map(([teclas, que]) => el("div", {}, el("dt", {}, teclas.map(k => el("kbd", {}, k))), el("dd", {}, que)))))),
    el("small", {}, "Los dos primeros se cambian en Ajustes, en Atajos de teclado."));
  d.tabIndex = -1;
  d.focus();
}
