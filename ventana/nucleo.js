// Lo que comparten todas las partes de la ventana: hablar con ORION, enterarse de lo que pasa y crear elementos.

const LLAVE = new URLSearchParams(location.search).get("llave") || "";
const CABECERAS = {"Content-Type": "application/json", "X-Orion": LLAVE};

// ---------- Pedidos ----------

async function mandar(ruta, cuerpo) {
  let r;
  try {
    r = await fetch("/" + ruta, {method: "POST", headers: CABECERAS, body: cuerpo});
  } catch {
    throw new Error("No puedo hablar con ORION. Si lo cerraste, ábrelo desde su ícono.");
  }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(frase(d.error || "Algo falló"));
  return d;
}

export const api = (ruta, datos = {}) => mandar(ruta, JSON.stringify(datos));

/** Manda algo que no es texto: cuatro bytes con el largo de los datos, los datos y el contenido. */
function mandarCrudo(ruta, bytes, datos) {
  const texto = new TextEncoder().encode(JSON.stringify(datos));
  const cuerpo = new Uint8Array(4 + texto.length + bytes.byteLength);
  new DataView(cuerpo.buffer).setUint32(0, texto.length, true);
  cuerpo.set(texto, 4);
  cuerpo.set(bytes, 4 + texto.length);
  return mandar(ruta, cuerpo);
}
export const mandarAudio = (pcm, datos) => mandarCrudo("oir", new Uint8Array(pcm.buffer), datos);
export const mandarCuadro = (puntos, datos) => mandarCrudo("cuadro", puntos, datos);
export const mandarArchivo = (contenido, datos) => mandarCrudo("recibir", new Uint8Array(contenido), datos);

/** Pide una frase dicha por la voz de ORION. Llegan cuatro bytes con las muestras por segundo, y las muestras. */
export async function pedirVoz(texto, velocidad, signal) {
  const r = await fetch("/decir", {method: "POST", headers: CABECERAS, body: JSON.stringify({texto, velocidad, tono: gustos.tono || 0}), signal});
  if (!r.ok) throw new Error(frase((await r.json().catch(() => ({}))).error || "Algo falló"));
  const d = await r.arrayBuffer();
  return {ritmo: new DataView(d).getUint32(0, true), muestras: new Int16Array(d, 4)};
}

/** Para los botones: hace el pedido y, si falla, lo cuenta. Devuelve null si falló. */
export async function intentar(ruta, datos) {
  try {
    return await api(ruta, datos);
  } catch (e) {
    avisar(e.message, "error");
    return null;
  }
}

// ---------- Lo que va pasando ----------

const oyentes = new Map();

export function al(tipos, funcion) {
  for (const t of tipos.split(" ")) oyentes.set(t, [...(oyentes.get(t) || []), funcion]);
}

/** Avisa a quienes esperan ese tipo, y a quienes escuchan todo con «*». */
export function emitir(e) {
  for (const f of [...(oyentes.get(e.tipo) || []), ...(oyentes.get("*") || [])]) {
    try { f(e); } catch (x) { console.error(e.tipo, x); }  // una parte que falla no frena a las demás
  }
}

export async function escuchar(n) {
  let fallas = 0;
  for (;;) {
    try {
      const r = await fetch("/eventos", {method: "POST", headers: CABECERAS, body: JSON.stringify({desde: n})});
      if (!r.ok) throw new Error(r.status);
      const lector = r.body.pipeThrough(new TextDecoderStream()).getReader();
      let resto = "";
      for (;;) {
        const {value, done} = await lector.read();
        if (done) break;
        if (fallas) emitir({tipo: "conexion", bien: true});
        fallas = 0;
        const lineas = (resto + value).split("\n");
        resto = lineas.pop();
        for (const linea of lineas) {
          const e = JSON.parse(linea);
          if (e.tipo === "recargar") return location.reload();
          n = e.n ?? n;
          emitir(e);
        }
      }
    } catch { /* se cortó: se vuelve a intentar */ }
    emitir({tipo: "conexion", bien: false, fallas: ++fallas});
    await pausa(Math.min(fallas * 700, 4000));
  }
}

// ---------- Elementos ----------

/** el("div.clase", {atributos, onclick}, hijos…). El texto siempre entra como texto, nunca como código. */
export function el(que, datos = {}, ...hijos) {
  const [etiqueta, ...clases] = que.split(".");
  const e = document.createElement(etiqueta || "div");
  if (clases.length) e.className = clases.join(" ");
  for (const [k, v] of Object.entries(datos)) {
    if (v == null || v === false) continue;
    if (typeof v === "function") e.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "checked") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...hijos.flat(3).filter(h => h != null && h !== false && h !== ""));
  return e;
}

export const $ = id => document.getElementById(id);

export function icono(nombre) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const u = document.createElementNS(s.namespaceURI, "use");
  s.setAttribute("class", "icono");
  s.setAttribute("aria-hidden", "true");
  u.setAttribute("href", "#i-" + nombre);
  s.append(u);
  return s;
}

export function boton(texto, accion, datos = {}, clase = "boton") {
  const {icono: dibujo, ...resto} = datos;
  return el("button." + clase.replaceAll(" ", "."), {type: "button", onclick: accion, ...resto}, dibujo && icono(dibujo), texto);
}

/** Para lo que no se puede deshacer: el primer clic pregunta y el segundo hace. */
export function botonSeguro(texto, pregunta, accion, clase = "boton peligro") {
  let espera;
  const b = boton(texto, () => {
    if (espera) {
      clearTimeout(espera);
      espera = null;
      b.textContent = texto;
      return accion();
    }
    b.textContent = pregunta;
    espera = setTimeout(() => { espera = null; b.textContent = texto; }, 4000);
  }, {}, clase);
  return b;
}

export function avisar(texto, clase = "", segundos = 6) {
  const a = el("div.aviso" + (clase && "." + clase), {role: clase === "error" ? "alert" : "status"}, icono(clase === "error" ? "ojo" : "info"), el("span", {}, texto));
  a.addEventListener("click", () => quitar(a));
  $("avisos").prepend(a);
  for (const viejo of [...$("avisos").querySelectorAll(".aviso:not(.fijo)")].slice(4)) viejo.remove();
  setTimeout(() => quitar(a), segundos * 1000);
}

// ---------- Textos ----------

/** Lo saca, dejando que se vea cómo se va. */
export function quitar(nodo) {
  if (!nodo || !gustos.animar) return nodo?.remove();
  nodo.inert = true;
  nodo.classList.add("sale");
  setTimeout(() => nodo.remove(), 200);
}
export const pausa = ms => new Promise(r => setTimeout(r, ms));
/** Sin acentos ni mayúsculas, para buscar. */
export const llano = t => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
export const mayuscula = t => t.charAt(0).toUpperCase() + t.slice(1);
export const frase = t => mayuscula(t.trim()).replace(/([^.!?…»)])$/, "$1.");
export const numero = (n, decimales = 0) => n == null ? "—" : n.toLocaleString("es", {maximumFractionDigits: decimales, minimumFractionDigits: 0});
export const peso = megas => megas < 1000 ? `${numero(megas)} MB` : `${numero(megas / 1024, 1)} GB`;

const hoyA = (d, dias) => { const x = new Date(); x.setDate(x.getDate() + dias); return x.toDateString() === d.toDateString(); };

export function dia(iso) {
  const d = new Date(iso);
  return hoyA(d, 0) ? "Hoy" : hoyA(d, 1) ? "Mañana" : hoyA(d, -1) ? "Ayer" : mayuscula(d.toLocaleDateString("es", {weekday: "short", day: "numeric", month: "short"}));
}

export const cuando = iso => `${dia(iso)} ${new Date(iso).toLocaleTimeString("es", {hour: "2-digit", minute: "2-digit", hourCycle: "h23"})}`;

/** Hasta cuándo hay tiempo: «Vence mañana», «Venció ayer», o nada. */
export const plazo = x => x.cuando ? `${new Date(x.cuando) < new Date() ? "Venció" : "Vence"} ${dia(x.cuando).toLowerCase()}` : "";

/** conFormato(texto): los elementos de un texto con párrafos, listas, tablas, enlaces y bloques de código. */
export {conFormato} from "./chatformato.js";

// ---------- Preferencias de esta ventana ----------

const FABRICA = {voz: "", hablar: "siempre", siempre: false, seguir: true, animar: true, velocidad: 1.05, tono: 0, saludo: 0, lista: true};  // lista: las conversaciones, a la vista en el chat

export const gustos = new Proxy({}, {
  get: (_, k) => { try { return JSON.parse(localStorage.getItem(k)) ?? FABRICA[k]; } catch { return FABRICA[k]; } },
  set: (_, k, v) => { localStorage.setItem(k, JSON.stringify(v)); emitir({tipo: "gusto", cual: k, valor: v}); return true; },
});
