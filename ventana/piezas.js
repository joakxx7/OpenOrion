// Los controles con los que se arman los paneles.

import {boton, el, icono, intentar, mayuscula} from "./nucleo.js";

export const seccion = (titulo, ...hijos) => el("section.seccion", {}, titulo && el("h2", {}, titulo), hijos);
export const vacio = texto => el("p.vacio", {}, texto);
export const nota = texto => el("p.nota", {}, texto);
export const barra = (...botones) => el("div.barra-botones", {}, botones);
export const grupo = (titulo, ...hijos) => el("details.grupo", {}, el("summary", {}, titulo), hijos);
export const lista = filas => el("ul.lista", {}, filas.map((f, i) => { f.style.setProperty("--i", Math.min(i, 12)); return f; }));
export const fila = (texto, detalle, ...controles) =>
  el("li", {}, el("div.cuerpo", {}, texto, detalle && el("small", {}, detalle)), controles.flat().some(Boolean) && el("div.controles", {}, controles));

// ---------- Las partes de una sección ----------
// Toda sección se arma igual: cabecera, pestañas si tiene varias vistas, y bloques con sus hileras. Así se aprende una sola vez.

/** Arriba de todo: en una frase, de qué se trata; y a la derecha, lo principal que se puede hacer. */
export const cabecera = (texto, ...acciones) =>
  el("div.cabecera", {}, el("p", {}, texto), acciones.flat().some(Boolean) && el("div.cabecera-acciones", {}, acciones));

/** Un título pequeño y su tarjeta. detalle: una línea debajo del título. accion: lo que va a la derecha del título. suelto: sin tarjeta, para lo que ya trae la suya. */
export const bloque = (titulo, hijos, {detalle, accion, suelto} = {}) =>
  el("section.bloque" + (suelto ? ".suelto" : ""), {},
    (titulo || accion) && el("header.bloque-titulo", {}, el("div", {}, titulo && el("h2", {}, titulo), detalle && el("small", {}, detalle)), accion),
    el("div.bloque-caja", {}, hijos));

/** La fila de siempre: dibujo, título, detalle y, a la derecha, cómo está o qué se puede hacer. Con alTocar, toda la fila es un botón con su flecha. */
export function hilera({icono: dibujo, titulo, detalle, alTocar, tono, ...datos}, ...controles) {
  const dentro = [dibujo && icono(dibujo), el("span.hilera-texto", {}, el("span.hilera-titulo", {}, titulo), detalle && el("small", {}, detalle))];
  return el("li.hilera" + (tono ? "." + tono : ""), datos,
    alTocar ? el("button.hilera-toca", {type: "button", onclick: alTocar}, dentro) : el("div.hilera-toca", {}, dentro),
    controles.flat().some(Boolean) && el("div.controles", {}, controles));
}
export const hileras = filas => el("ul.hileras", {}, filas.filter(Boolean).map((f, i) => { f.style.setProperty("--i", Math.min(i, 12)); return f; }));

/** Cuando todavía no hay nada: qué va a haber acá y cómo empezar. */
export const sinNada = (dibujo, titulo, detalle, ...botones) =>
  el("div.sin-nada", {}, icono(dibujo), el("p", {}, titulo), detalle && el("small", {}, detalle), botones.flat().some(Boolean) && el("div.barra-botones", {}, botones));

/** Un grupo que busca lo suyo recién al abrirlo, y cada vez que se abre. */
export function grupoVivo(titulo, alAbrir, ...hijos) {
  const g = grupo(titulo, hijos);
  g.addEventListener("toggle", () => { if (g.open) alAbrir(); });
  return g;
}

/** Los pasos o ideas que se leen en orden. */
export const numerada = textos => el("ol.numerada", {}, textos.map(t => el("li", {}, t)));
export const punteada = textos => el("ul.punteada", {}, textos.map(t => el("li", {}, t)));

/** Un enlace se abre en el navegador del usuario, no acá. */
export const enlace = (texto, url) => boton(texto, () => intentar("enlace", {url}), {title: url}, "enlace");
export const sitio = url => { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } };

// Cómo terminó algo: siempre con dibujo y palabra, nunca solo con color.
const ESTADOS = {
  "hecho": ["bien", "bien", "Terminado"], "parcial": ["menos", "ojo", "Quedó a medias"], "bloqueado": ["ojo", "ojo", "Trabado"], "falló": ["cerrar", "mal", "No salió"],
  "cancelado": ["menos", "", "Cancelado"], "interrumpido": ["ojo", "ojo", "Se cortó"], "en pausa": ["pausa", "", "En pausa"], "en cola": ["reloj", "", "Espera su turno"],
  "en curso": ["girar", "viva", "En marcha"], "probada": ["bien", "bien", "Probada"], "hipótesis": ["info", "", "Falta probarla más"], "en duda": ["ojo", "ojo", "En duda"],
  "desactivada": ["menos", "", "Desactivada"], "terminada": ["bien", "bien", "Terminada"], "sin resultado": ["menos", "ojo", "Sin resultado"],
  "cancelada": ["menos", "", "Cancelada"], "interrumpida": ["ojo", "ojo", "Se cortó"], "mejor": ["subir", "bien", "Mejor"], "peor": ["bajar", "mal", "Peor"],
  "en prueba": ["girar", "viva", "La estoy probando"], "propuesta": ["ojo", "ojo", "Espera que la apruebes"], "activa": ["bien", "bien", "En uso"], "descartada": ["menos", "", "No sirvió"],
  "revertida": ["menos", "", "Sacada"], "simulación": ["info", "", "Simulación"], "bien": ["bien", "bien", "Bien"], "atención": ["ojo", "ojo", "Atención"], "grave": ["cerrar", "mal", "Grave"], "mal": ["cerrar", "mal", "Mal"], "igual": ["menos", "", "Igual"]};

export function estado(cual, texto) {
  const [dibujo, tono, dicho] = ESTADOS[cual] || ["punto", "", mayuscula(cual)];
  return el("span.estado" + (tono && "." + tono), {}, icono(dibujo), texto ?? dicho);
}

// ---------- Controles ----------
// alCambiar puede devolver false si no se pudo: el control vuelve a como estaba.

export const opcion = (titulo, detalle, control) =>
  el("label.opcion", {}, el("span", {}, titulo, detalle && el("small", {}, detalle)), control);

/** Un campo con su nombre arriba, para los formularios largos. */
export const rotulado = (titulo, control, ayuda) => el("label.rotulado", {}, el("span", {}, titulo), control, ayuda && el("small", {}, ayuda));

export function interruptor(activo, alCambiar, datos = {}) {
  const i = el("input", {type: "checkbox", role: "switch", checked: activo, ...datos});
  i.addEventListener("change", async () => { if (await alCambiar(i.checked) === false) i.checked = !i.checked; });
  return i;
}

export function segmentos(etiqueta, opciones, actual, alCambiar) {
  const caja = el("div.segmentos", {role: "group", "aria-label": etiqueta});
  caja.poner = v => { actual = v; for (const b of caja.children) b.setAttribute("aria-pressed", b.valor === v); };
  for (const [valor, texto, datos] of opciones) {
    const b = boton(texto, async () => {
      const antes = actual;
      caja.poner(valor);
      if (await alCambiar(valor) === false) caja.poner(antes);
    }, datos, "segmento");
    b.valor = valor;
    caja.append(b);
  }
  caja.poner(actual);
  return caja;
}

export function elegir(opciones, actual, alCambiar = () => {}, datos = {}) {
  const s = el("select", datos, opciones.map(([valor, texto]) => el("option", {value: valor}, texto)));
  s.value = actual;
  s.addEventListener("change", async () => { if (await alCambiar(s.value) === false) s.value = actual; else actual = s.value; });
  return s;
}

export function deslizador(minimo, maximo, paso, actual, enPalabras, alCambiar) {
  const i = el("input", {type: "range", min: minimo, max: maximo, step: paso, value: actual}), o = el("output", {}, enPalabras(actual));
  i.addEventListener("input", () => { o.textContent = enPalabras(Number(i.value)); });
  i.addEventListener("change", async () => {
    if (await alCambiar(Number(i.value)) === false) i.value = actual;
    actual = Number(i.value);
    o.textContent = enPalabras(actual);
  });
  return el("span.deslizador", {}, i, o);
}

/** Un texto que se guarda al salir del campo o con Enter. */
export function campo(actual, alCambiar, datos = {}, etiqueta = "input") {
  const i = el(etiqueta, {value: actual, ...datos});
  i.addEventListener("change", async () => { if (await alCambiar(i.value.trim()) === false) i.value = actual; else actual = i.value.trim(); });
  return i;
}

/** Busca mientras se escribe, sin apurarse. */
export function buscador(etiqueta, alBuscar) {
  let espera;
  const i = el("input", {type: "search", placeholder: etiqueta, "aria-label": etiqueta});
  i.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(alBuscar, 200); });
  return i;
}

/** Se elige apretando las teclas. */
export function campoAtajo(actual, alCambiar) {
  const enPalabras = t => t.split("+").map(x => x.charAt(0).toUpperCase() + x.slice(1)).join(" + ");
  const b = boton(enPalabras(actual), () => { b.textContent = "Aprieta las teclas…"; b.dataset.espera = "1"; });
  const dejar = () => { delete b.dataset.espera; b.textContent = enPalabras(actual); };
  b.addEventListener("blur", dejar);
  b.addEventListener("keydown", async e => {
    if (!b.dataset.espera) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") return dejar();
    const m = e.code.match(/^(?:Key([A-Z])|Digit(\d)|(F\d{1,2}))$/);
    if (!m) return;
    const nuevo = [e.ctrlKey && "ctrl", e.altKey && "alt", e.shiftKey && "shift", (m[1] || m[2] || m[3]).toLowerCase()].filter(Boolean).join("+");
    delete b.dataset.espera;
    if (await alCambiar(nuevo) !== false) actual = nuevo;
    dejar();
  });
  return b;
}

/** Textos cortos que se agregan y se quitan de a uno. alCambiar recibe la lista nueva. */
export function fichas(valores, alCambiar, {etiqueta, ejemplo = "", enPalabras = v => v, limpiar = v => v} = {}) {
  let actuales = [...valores];
  const caja = el("div.fichas"), nuevo = el("input", {placeholder: ejemplo, "aria-label": `Agregar: ${etiqueta}`});
  const dibujar = () => caja.replaceChildren(...actuales.map(v => el("span.ficha", {}, enPalabras(v),
    boton("", () => poner(actuales.filter(x => x !== v)), {icono: "cerrar", "aria-label": `Quitar ${enPalabras(v)}`, title: "Quitar"}, ""))));
  const poner = async nuevas => {
    const antes = actuales;
    actuales = nuevas;
    dibujar();
    if (await alCambiar(nuevas) === false) { actuales = antes; dibujar(); }
  };
  const agregar = () => {
    const v = limpiar(nuevo.value.trim());
    nuevo.value = "";
    if (v && !actuales.some(x => x.toLowerCase() === v.toLowerCase())) poner([...actuales, v]);
  };
  nuevo.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); agregar(); } });
  nuevo.addEventListener("change", agregar);  // también al salir del campo, para no perder lo escrito
  dibujar();
  return el("div.con-fichas", {}, caja, nuevo);
}

// ---------- Vistas y tablas ----------

/** Varias vistas en un mismo panel. vistas: {id: [título, caja => ({al, cerrar}), dibujo si lleva]}. Quedan a mano al bajar. */
export function pestanas(caja, vistas, elegida, alElegir = () => {}) {
  let hueco = el("div.vista-panel"), viva = null;
  if (!vistas[elegida]) elegida = Object.keys(vistas)[0];
  const abrir = id => {
    viva?.cerrar?.();
    const nuevo = el("div.vista-panel");  // uno nuevo cada vez: lo que la vista anterior todavía espere no cae en esta
    hueco.replaceWith(nuevo);
    hueco = nuevo;
    viva = vistas[id][1](nuevo) || {};
    alElegir(id);
  };
  const tiras = segmentos("Vista", Object.entries(vistas).map(([id, [titulo, , dibujo]]) => [id, titulo, dibujo && {icono: dibujo}]), elegida, abrir);
  tiras.classList.add("vistas");
  caja.append(tiras, hueco);
  abrir(elegida);
  return {al: new Proxy({}, {get: (_, tipo) => e => viva?.al?.[tipo]?.(e)}), cerrar: () => viva?.cerrar?.()};
}

export const tabla = (titulos, filas, datos = {}) => el("table.tabla", datos,
  el("thead", {}, el("tr", {}, titulos.map(t => el("th", {scope: "col"}, t)))),
  el("tbody", {}, filas.map(f => el("tr", {}, f.map((celda, i) => i ? el("td", {}, celda) : el("th", {scope: "row"}, celda))))));
