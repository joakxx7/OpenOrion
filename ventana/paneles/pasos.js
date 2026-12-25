// Lo que se repite adentro de las secciones, y el editor de pasos de las rutinas y las habilidades.

import {boton, el, icono, mayuscula} from "../nucleo.js";
import {bloque, elegir, fichas, grupo, hilera, hileras, interruptor, opcion, rotulado} from "../piezas.js";

// ---------- Partes de las secciones ----------

/** Una hilera con más de una línea de detalle. accion: qué pasa al tocarla entera, para quien la escucha en vez de verla. */
export function renglon({accion, lineas = [], ...datos}, ...controles) {
  const f = hilera(datos, ...controles), toca = f.querySelector("button.hilera-toca");
  f.querySelector(".hilera-texto").append(...lineas.filter(Boolean).map(x => typeof x === "string" ? el("small", {}, x) : x));
  if (accion && toca) {
    toca.setAttribute("aria-label", `${accion}: ${datos.titulo}`);
    toca.setAttribute("aria-description", [...toca.querySelectorAll("small, .estado")].map(x => x.textContent).join(". "));
  }
  return f;
}

/** Lo que se usa poco: una tarjeta cerrada, que dice qué tiene adentro. */
export function plegado(titulo, hijos, {detalle, abierto = false, alCambiar} = {}) {
  const g = grupo(el("span", {}, titulo, detalle && el("small", {}, detalle)), hijos);
  g.classList.add("plegado");
  g.open = abierto;
  if (alCambiar) g.addEventListener("toggle", () => alCambiar(g.open));
  return g;
}

/** Un botón y el formulario que abre: agregar algo no ocupa lugar hasta que hace falta. alEnviar devuelve true si ya se puede cerrar. */
export function formularioDe(texto, titulo, alEnviar, hijos, {enviar = "Guardar", volver = "Cancelar", dibujo = "mas", clase = "boton fuerte"} = {}) {
  const abrir = boton(texto, () => poner(forma.hidden), {icono: dibujo, "aria-expanded": "false"}, clase);
  const forma = el("form.formulario.recuadro.nuevo", {hidden: true, "aria-label": titulo, onsubmit: async e => {
    e.preventDefault();
    if (await alEnviar() === true) cerrar();
  }}, el("h3", {}, titulo), hijos, el("div.barra-botones", {}, el("button.boton.fuerte", {}, enviar), boton(volver, () => cerrar())));
  const poner = si => {
    forma.hidden = !si;
    abrir.setAttribute("aria-expanded", si);
    if (si) { forma.scrollIntoView({block: "nearest"}); forma.querySelector("textarea, input:not([type=checkbox])")?.focus(); }
  };
  const cerrar = () => { poner(false); abrir.focus(); };
  forma.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); cerrar(); } });
  return {abrir, forma, poner};
}

const TRAMOS = ["Hoy", "Ayer", "Últimos siete días", "Antes"];
/** Lo que ya pasó, separado por cuándo. momento: de dónde sale la fecha de cada cosa; una: cómo se dibuja. */
export function porFecha(cosas, momento, una) {
  const hoy = new Date().setHours(0, 0, 0, 0), tramos = TRAMOS.map(() => []);
  for (const x of cosas) {
    const hace = Math.round((hoy - new Date(momento(x)).setHours(0, 0, 0, 0)) / 864e5);
    tramos[hace <= 0 ? 0 : hace === 1 ? 1 : hace < 7 ? 2 : 3].push(una(x));
  }
  return tramos.map((filas, i) => filas.length > 0 && bloque(TRAMOS[i], hileras(filas))).filter(Boolean);
}

// ---------- El editor: cada paso es una tarjeta con sus campos, sin programar ----------

const TIPOS = {accion: ["Hacer algo", "lanzar"], pedido: ["Pedirme algo", "charla"], decir: ["Decir algo", "ondas"],
  esperar: ["Esperar", "reloj"], confirmar: ["Preguntarte", "permisos"]};
const ETIQUETAS = {nombre: "Programa", programa: "Programa", menos: "Menos estos", ventana: "Ventana", accion: "Qué hacer", monitor: "Monitor", url: "Dirección",
  ruta: "Cuál", control: "Botón o campo", texto: "Texto", teclas: "Teclas", porcentaje: "Volumen, de 0 a 100", modo: "Qué hacer", cuando: "Cuándo", repetir: "Se repite",
  carpeta: "Carpeta", por: "Ordenar por", archivos: "Archivos", destino: "A dónde", tema: "Tema", minutos: "Minutos", profundidad: "Cuánto buscar", ciudad: "Ciudad"};
const EJEMPLOS = {nombre: "Por ejemplo, Spotify", programa: "Por ejemplo, Discord", menos: "Agregar uno y Enter", ventana: "Programa o título. «activa» es la de adelante",
  url: "https://…", ruta: "Nombre o ruta", control: "Cómo se llama, por ejemplo Guardar", texto: "", teclas: "Por ejemplo, ctrl+s", cuando: "Mañana a las 9, en 20 minutos…",
  carpeta: "Por ejemplo, Descargas", archivos: "Nombre o ruta, y Enter", destino: "Una carpeta, o el nombre nuevo", tema: "Sobre qué", ciudad: "Por ejemplo, Rosario"};
const PALABRAS = {subir_volumen: "subir el volumen", bajar_volumen: "bajar el volumen", activar_sonido: "activar el sonido", automatico: "automático", rapida: "poco, es más rápido",
  profunda: "a fondo", no: "no se repite", diario: "todos los días", laborables: "de lunes a viernes", semanal: "cada semana", mensual: "cada mes", mover: "pasar a otro monitor"};
const enPalabras = v => mayuscula(PALABRAS[v] || String(v).replaceAll("_", " "));

const nuevo = tipo => tipo === "accion" ? {tipo, herramienta: "", argumentos: {}, seguir: false} : tipo === "esperar" ? {tipo, argumentos: {segundos: 10}} : {tipo, que: ""};

/** Los pasos como los guarda el programa. Lo que se muestra de cada acción lo escribe él, para que siempre coincida con lo que hace. */
export const limpios = pasos => pasos.map(({tipo, que, herramienta, argumentos, seguir}) =>
  tipo === "accion" ? {tipo, herramienta, argumentos, seguir: Boolean(seguir)} : tipo === "esperar" ? {tipo, argumentos} : {tipo, que});

/** Un campo según lo que pide la herramienta: se escribe directo en los argumentos del paso. */
function entrada(argumentos, nombre, c) {
  const poner = v => { if (v == null || v === "" || (Array.isArray(v) && !v.length)) delete argumentos[nombre]; else argumentos[nombre] = v; };
  const titulo = (ETIQUETAS[nombre] || mayuscula(nombre.replaceAll("_", " "))) + (c.opcional ? " (opcional)" : ""), actual = argumentos[nombre];
  if (c.enum) return rotulado(titulo, elegir([...(actual == null || c.opcional ? [["", c.opcional ? "Lo de siempre" : "Elige"]] : []), ...c.enum.map(v => [v, enPalabras(v)])], actual ?? "", poner));
  if (c.type === "boolean") return opcion(titulo, "", interruptor(Boolean(actual), poner));
  if (c.type === "array") return el("div.rotulado", {}, el("span", {}, titulo), fichas(actual || [], poner, {etiqueta: titulo, ejemplo: EJEMPLOS[nombre] ?? c.description}));
  const numerico = c.type === "integer" || c.type === "number";
  const i = el("input", numerico ? {type: "number", value: actual ?? "", min: c.minimum, max: c.maximum, step: c.type === "number" ? "any" : "1"}
    : {value: actual ?? "", placeholder: EJEMPLOS[nombre] ?? c.description, maxlength: "1000"});
  i.addEventListener("input", () => poner(numerico && i.value !== "" ? Number(i.value) : i.value));
  return rotulado(titulo, i);
}

const dicho = (paso, titulo, ejemplo) => {
  const t = el("textarea", {rows: "2", value: paso.que || "", placeholder: ejemplo, maxlength: "500"});
  t.addEventListener("input", () => { paso.que = t.value; });
  return [rotulado(titulo, t)];
};

const CAMPOS = {
  accion(paso, {acciones}, rehacer) {
    const a = acciones.find(x => x.nombre === paso.herramienta);
    return [rotulado("Acción", elegir([...(a ? [] : [["", "Elige una"]]), ...acciones.map(x => [x.nombre, x.titulo])], a?.nombre ?? "", v => { Object.assign(paso, {herramienta: v, argumentos: {}}); rehacer(); })),
      a && Object.entries(a.campos).map(([n, c]) => entrada(paso.argumentos, n, c)),
      a && opcion("Si falla, seguir con lo demás", "", interruptor(paso.seguir, v => { paso.seguir = v; }))];
  },
  pedido: paso => dicho(paso, "Qué me pides", "Por ejemplo: dime el clima y mis tareas pendientes"),
  decir: paso => dicho(paso, "Qué digo", "Por ejemplo: todo listo"),
  confirmar: paso => dicho(paso, "Qué te pregunto", "Por ejemplo: ¿cierro los programas que no usas?"),
  esperar(paso, {condiciones}, rehacer) {
    const a = paso.argumentos, c = condiciones[a.condicion];
    const elegida = elegir([["", "Un rato"], ...Object.entries(condiciones).map(([n, x]) => [n, `Hasta que ${x.titulo}`])], a.condicion ?? "",
      v => { paso.argumentos = v ? {condicion: v, valor: "", minutos: 60} : {segundos: 10}; rehacer(); });
    return [rotulado("Qué espero", elegida), ...(c ? [entrada(a, "valor", {type: "string", description: c.falta}), rotulado("Como mucho, en minutos", numerico(a, "minutos", 1, 10080))]
      : [rotulado("Cuántos segundos", numerico(a, "segundos", 1, 3600))])];
  }};

function numerico(argumentos, nombre, minimo, maximo) {
  const i = el("input", {type: "number", value: argumentos[nombre], min: minimo, max: maximo});
  i.addEventListener("input", () => { argumentos[nombre] = Number(i.value); });
  return i;
}

/** pasos se cambia en el lugar. catalogo: las acciones y condiciones que hay. */
export function editorDePasos(pasos, catalogo, tipos = Object.keys(TIPOS)) {
  const caja = el("ol.pasos-editor");
  const dibujar = () => caja.replaceChildren(...pasos.map(tarjeta));
  const mover = (i, a) => { pasos.splice(a, 0, ...pasos.splice(i, 1)); dibujar(); caja.children[a].querySelector(".controles button:enabled")?.focus(); };

  function tarjeta(paso, i) {
    const campos = el("div.campos"), [titulo, dibujo] = TIPOS[paso.tipo];
    const rehacer = () => campos.replaceChildren(...CAMPOS[paso.tipo](paso, catalogo, rehacer).flat().filter(Boolean));
    rehacer();
    return el("li", {}, el("header", {}, el("b", {}, String(i + 1)), icono(dibujo), el("span", {}, titulo), el("div.controles", {},
      boton("", () => mover(i, i - 1), {icono: "subir", disabled: i === 0, "aria-label": `Subir el paso ${i + 1}`, title: "Subir"}, "redondo"),
      boton("", () => mover(i, i + 1), {icono: "bajar", disabled: i === pasos.length - 1, "aria-label": `Bajar el paso ${i + 1}`, title: "Bajar"}, "redondo"),
      boton("", () => { pasos.splice(i, 1); dibujar(); }, {icono: "basura", "aria-label": `Quitar el paso ${i + 1}`, title: "Quitar"}, "redondo"))), campos);
  }
  dibujar();
  return el("div", {}, caja, el("div.agregar-paso", {role: "group", "aria-label": "Agregar un paso"}, el("small", {}, "Agregar un paso"), el("div.barra-botones", {}, tipos.map(t => boton(TIPOS[t][0], () => {
    pasos.push(nuevo(t));
    dibujar();
    caja.lastChild.scrollIntoView({block: "nearest"});
    caja.lastChild.querySelector("select, textarea, input")?.focus();
  }, {icono: TIPOS[t][1]})))));
}
