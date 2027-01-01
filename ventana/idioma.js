// En qué idioma se ve la ventana. Los textos están escritos en español y se cambian al mostrarlos, con el catálogo de textos/*.json: las mismas reglas que idiomas.py.
// En español no hace nada.

let exactos = null, moldes = [], ya = new Map();
export let idioma = "es";

const escapar = t => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const HUECO = /\{\d+\}/g;

function uno(texto) {
  if (Object.hasOwn(exactos, texto)) return exactos[texto];
  const a = texto.charAt(0), otra = a === a.toLowerCase() ? a.toUpperCase() : a.toLowerCase(), igual = otra + texto.slice(1);
  if (Object.hasOwn(exactos, igual)) {
    const r = exactos[igual];
    return (a === a.toLowerCase() ? r.charAt(0).toLowerCase() : r.charAt(0).toUpperCase()) + r.slice(1);
  }
  for (const [fijo, patron, huecos, destino, , fijos] of moldes) {
    if (!texto.includes(fijo) || [" · ", "\n"].some(x => texto.includes(x) && !fijos.includes(x))) continue;
    const m = texto.match(patron);
    if (!m) continue;
    const dentro = Object.fromEntries(huecos.map((h, i) => [h, uno(m[i + 1]) ?? m[i + 1]]));
    return destino.replace(HUECO, h => dentro[h] ?? "");
  }
  if (texto.length > 1 && texto.endsWith(".") && !texto.endsWith("..")) {
    const r = uno(texto.slice(0, -1));
    if (r != null) return r + ".";
  }
  return null;
}

function entero(texto) {
  const limpio = texto.trim(), oraciones = limpio.split(/((?<=[.!?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡]))/);
  if (oraciones.length > 1 && !Object.hasOwn(exactos, limpio)) {  // si cada una tiene la suya, ningún hueco se come dos
    const cada = oraciones.map((x, i) => i % 2 ? x : uno(x));
    if (!cada.includes(null)) return texto.replace(limpio, () => cada.join(""));
  }
  const r = limpio && uno(limpio);
  if (r != null && limpio) return texto.replace(limpio, () => r);
  for (const corte of [/(\n)/, /( · )/, /((?<=[.!?…])\s+)/]) {
    const partes = texto.split(corte);
    if (partes.length > 1) return partes.map((p, i) => i % 2 || !p.trim() ? p : entero(p)).join("");
  }
  return texto;
}

/** Un texto del programa en el idioma elegido. Lo que no conoce vuelve igual. */
export function t(texto) {
  if (!exactos || typeof texto !== "string" || !/\p{L}{2}/u.test(texto)) return texto;
  let r = ya.get(texto);
  if (r === undefined) {
    if (ya.size > 4000) ya.clear();
    ya.set(texto, r = entero(texto));
  }
  return r;
}

// Lo que escribió el usuario o contestó el modelo, el código y los archivos van tal cual.
const TAL_CUAL = "[data-tal-cual], #pedido, #dicho, .yo, .orion, .mensaje, .usuario, pre, code, kbd, textarea, script, style, svg, .editor, .hoja-archivo";
const ATRIBUTOS = ["title", "placeholder", "aria-label"];
const puesto = new WeakMap();  // lo último que se escribió en cada texto: no se traduce dos veces

function textoDe(n) {
  if (puesto.get(n) === n.data || n.parentElement?.closest(TAL_CUAL)) return;
  const r = t(n.data);
  puesto.set(n, r);
  if (r !== n.data) n.data = r;
}

function atributosDe(e, cuales = ATRIBUTOS) {
  for (const a of cuales) {
    const v = e.getAttribute(a), clave = "idioma-" + a;
    if (!v || e[clave] === v) continue;
    e[clave] = t(v);
    if (e[clave] !== v) e.setAttribute(a, e[clave]);
  }
}

function recorrer(raiz) {
  if (raiz.nodeType === 3) return textoDe(raiz);
  if (raiz.nodeType !== 1) return;
  atributosDe(raiz);
  for (const e of raiz.querySelectorAll("[title],[placeholder],[aria-label]")) atributosDe(e);
  const paso = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT);
  while (paso.nextNode()) textoDe(paso.currentNode);
}

/** Traduce lo que aparezca en ese documento. La bolita y la ventana chica tienen el suyo. */
export function traducirTodo(doc = document) {
  if (!exactos) return;
  doc.documentElement.lang = idioma;
  recorrer(doc.body);
  new MutationObserver(cambios => {
    for (const c of cambios) {
      if (c.type === "childList") c.addedNodes.forEach(recorrer);
      else if (c.type === "characterData") textoDe(c.target);
      else atributosDe(c.target, [c.attributeName]);
    }
  }).observe(doc.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATRIBUTOS});
}

/** datos: {idioma, textos}, como los da /textos. */
export function ponerIdioma({idioma: cual, textos}) {
  idioma = cual;
  if (cual === "es") return;
  exactos = textos;
  moldes = Object.entries(textos).map(([es, otro]) => [es, otro, es.split(HUECO)])
    .filter(([es, , fijos]) => fijos.length > 1 && /\p{L}{2}/u.test(fijos.join("")))
    .map(([es, otro, fijos]) => [fijos.reduce((a, b) => b.length > a.length ? b : a), new RegExp("^" + fijos.map(escapar).join(!fijos[0] && fijos.join("").replace(/\P{L}/gu, "").length <= 2 ? "([\\d.,]+)" : "([^]+?)") + "$"), es.match(HUECO), otro, fijos.join("").length, fijos.join("")])
    .sort((a, b) => b[4] - a[4]);
  traducirTodo();
}
