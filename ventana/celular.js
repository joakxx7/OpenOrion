// ORION en el celular. El código se lee de la pantalla de la PC y queda guardado acá: nunca viaja. Con él se cifra y se firma todo (el mismo sobre que celular.py).
// Se calcula a mano porque el navegador solo presta su cifrado a las páginas https, y en la red de una casa no hay quien certifique a la PC.

import {ponerIdioma} from "./idioma.js";

await fetch("/textos").then(r => r.json()).then(ponerIdioma).catch(() => {});  // sin catálogo queda en español

const $ = id => document.getElementById(id);
const letras = t => new TextEncoder().encode(t);
const unir = (...partes) => { const r = new Uint8Array(partes.reduce((n, p) => n + p.length, 0)); let i = 0; for (const p of partes) { r.set(p, i); i += p.length; } return r; };

const RAICES = [], INICIO = [];
for (let n = 2; RAICES.length < 64; n++) {
  let primo = true;
  for (let d = 2; d * d <= n; d++) if (n % d === 0) primo = false;
  if (!primo) continue;
  const parte = x => (x - Math.floor(x)) * 2 ** 32 | 0;
  if (INICIO.length < 8) INICIO.push(parte(Math.sqrt(n)));
  RAICES.push(parte(Math.cbrt(n)));
}

export function sha256(datos) {
  const h = [...INICIO], largo = datos.length, bloques = new Uint8Array((largo + 9 + 63 >> 6) * 64), w = new Int32Array(64), gira = (x, n) => x >>> n | x << 32 - n;
  bloques.set(datos);
  bloques[largo] = 128;
  const vista = new DataView(bloques.buffer);
  vista.setUint32(bloques.length - 4, largo * 8);
  for (let i = 0; i < bloques.length; i += 64) {
    for (let t = 0; t < 64; t++) {
      if (t < 16) { w[t] = vista.getInt32(i + t * 4); continue; }
      const a = w[t - 15], b = w[t - 2];
      w[t] = w[t - 16] + (gira(a, 7) ^ gira(a, 18) ^ a >>> 3) + w[t - 7] + (gira(b, 17) ^ gira(b, 19) ^ b >>> 10);
    }
    let [a, b, c, d, e, f, g, k] = h;
    for (let t = 0; t < 64; t++) {
      const uno = k + (gira(e, 6) ^ gira(e, 11) ^ gira(e, 25)) + (e & f ^ ~e & g) + RAICES[t] + w[t] | 0, dos = (gira(a, 2) ^ gira(a, 13) ^ gira(a, 22)) + (a & b ^ a & c ^ b & c) | 0;
      [k, g, f, e, d, c, b, a] = [g, f, e, d + uno | 0, c, b, a, uno + dos | 0];
    }
    [a, b, c, d, e, f, g, k].forEach((v, n) => { h[n] = h[n] + v | 0; });
  }
  const r = new DataView(new ArrayBuffer(32));
  h.forEach((v, n) => r.setInt32(n * 4, v));
  return new Uint8Array(r.buffer);
}

export function hmac(clave, ...partes) {
  const k = new Uint8Array(64);
  k.set(clave.length > 64 ? sha256(clave) : clave);
  return sha256(unir(k.map(x => x ^ 0x5c), sha256(unir(k.map(x => x ^ 0x36), ...partes))));
}

function cifrar(clave, unico, datos) {
  const r = new Uint8Array(datos.length);
  for (let i = 0; i < datos.length; i += 32) {
    const n = i / 32, tira = hmac(clave, unico, Uint8Array.of(n >>> 24, n >>> 16, n >>> 8, n));
    for (let k = 0; k < 32 && i + k < datos.length; k++) r[i + k] = datos[i + k] ^ tira[k];
  }
  return r;
}

export function cerrar(secreto, lado, datos, unico = crypto.getRandomValues(new Uint8Array(16)), atado = new Uint8Array()) {
  const oculto = cifrar(hmac(secreto, letras("cifra "), letras(lado)), unico, datos);
  return unir(unico, oculto, hmac(hmac(secreto, letras("firma "), letras(lado)), unico, atado, oculto));
}

export function abrir(secreto, lado, sobre, atado = new Uint8Array()) {
  const unico = sobre.slice(0, 16), oculto = sobre.slice(16, -32), firma = sobre.slice(-32), bien = hmac(hmac(secreto, letras("firma "), letras(lado)), unico, atado, oculto);
  if (sobre.length < 48 || firma.reduce((n, x, i) => n | x ^ bien[i], 0)) throw new Error("no es de tu PC");
  return cifrar(hmac(secreto, letras("cifra "), letras(lado)), unico, oculto);
}

// ---------- Hablar con la PC, de a un pedido por vez ----------

const guardado = {get codigo() { return localStorage.getItem("codigo") || ""; }, set codigo(v) { v ? localStorage.setItem("codigo", v) : localStorage.removeItem("codigo"); }};
let turno = Promise.resolve();

class Ajeno extends Error {}

function hablar(datos) {
  const va = turno.then(async () => {
    const secreto = letras(guardado.codigo), n = Math.max(Date.now(), Number(localStorage.getItem("n") || 0) + 1);
    localStorage.setItem("n", n);
    const sobre = cerrar(secreto, "ida", letras(JSON.stringify({...datos, n})));
    const r = await fetch("/orion", {method: "POST", body: unir(hmac(secreto, letras("quien")).slice(0, 8), sobre), signal: AbortSignal.timeout(20000)});
    if (r.status === 403) throw new Ajeno();
    if (!r.ok) throw new Error("no contestó");
    return JSON.parse(new TextDecoder().decode(abrir(secreto, "vuelta", new Uint8Array(await r.arrayBuffer()), sobre.slice(0, 16))));
  });
  turno = va.catch(() => {});
  return va;
}

const modelo = () => /iPhone|iPad/.exec(navigator.userAgent)?.[0] || /Android [\d.]+; ([^);]+)/.exec(navigator.userAgent)?.[1] || (/Android/.test(navigator.userAgent) ? "Android" : "Celular");

// ---------- Dibujar ----------

const HACE = {pensando: "Pensando…", planificando: "Armando un plan…", esperando: "Esperando tu clic en la PC", "en cola": "En la fila…"};
let ultima = "", enviando = "", nota = "", espera, fallas = 0;

const dicho = (rol, texto) => {
  const d = document.createElement("div");
  d.className = rol === "usuario" ? "dicho mio" : "dicho";
  // Entre ``` va código: tal cual, con su propia caja que se corre de costado.
  texto.split(/^```[^\n]*\n([\s\S]*?)(?:\n```[ \t]*$|$(?![\s\S]))/m).forEach((parte, i) => {
    if (i % 2) { const p = document.createElement("pre"); p.textContent = parte; d.append(p); }
    else if (parte.trim()) d.append(parte.trim().replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s+/gm, ""));
  });
  return d;
};

function dibujar(e) {
  const trabajo = e.trabajos?.[0];
  $("luz").className = trabajo ? "trabaja" : "";
  $("estado").textContent = e.privado ? "Modo privado" : e.detenido ? "Detenido desde la PC" : trabajo ? HACE[trabajo.estado] || "Trabajando…" : e.jugando ? "Jugando: contesto más corto" : "Listo";
  $("parar").hidden = !trabajo;
  $("aviso").hidden = !e.espera_clic && !e.privado;
  $("aviso").textContent = e.privado ? "ORION está en modo privado: desde acá no muestra ni hace nada." : "Hay algo que espera tu permiso. Por seguridad, eso se aprueba con un clic en la PC.";
  const dichos = e.charla || [], falta = trabajo?.charla && !dichos.slice(-2).some(m => m.rol === "usuario" && m.texto.startsWith(trabajo.pedido.slice(0, 80)));  // se anota recién al terminar
  const charla = [...dichos, ...(falta && !enviando ? [{rol: "usuario", texto: trabajo.pedido}] : []), ...(enviando ? [{rol: "usuario", texto: enviando}] : []), ...(nota ? [{rol: "orion", texto: nota}] : [])], ahora = JSON.stringify(charla);
  if (ahora === ultima) return;
  const caja = $("charla"), abajo = !ultima || caja.scrollHeight - caja.scrollTop - caja.clientHeight < 80;
  ultima = ahora;
  if (charla.length) caja.replaceChildren(...charla.map(m => dicho(m.rol, m.texto)));
  else { const p = document.createElement("p"); p.className = "vacio"; p.textContent = "Pídele algo a tu PC. Por ejemplo: «¿qué tengo pendiente?» o «descarga la actualización»."; caja.replaceChildren(p); }
  if (abajo) caja.scrollTop = caja.scrollHeight;
}

function pantalla(entrar, mal = "") {
  $("entrar").hidden = !entrar;
  $("charla").hidden = $("pedir").hidden = entrar;
  if (entrar) { $("aviso").hidden = $("parar").hidden = true; $("estado").textContent = "Sin sumar"; $("mal").textContent = mal; }
}

async function mirar() {
  clearTimeout(espera);
  if (!guardado.codigo || document.hidden) return;
  try {
    const e = await hablar({que: "estado", nombre: modelo()});
    fallas = 0;
    pantalla(false);
    dibujar(e);
    espera = setTimeout(mirar, e.trabajos?.length ? 1200 : 3000);
  } catch (x) {
    if (x instanceof Ajeno && ++fallas >= 2) { guardado.codigo = ""; return pantalla(true, "Ese código ya no sirve. Pide uno nuevo en la PC."); }
    $("luz").className = "lejos";
    $("estado").textContent = "No encuentro la PC. ¿Estás en el wifi de tu casa?";
    espera = setTimeout(mirar, 4000);
  }
}

async function pedir(datos) {
  try {
    const r = await hablar(datos);
    nota = r.error ? `${r.error[0].toUpperCase()}${r.error.slice(1)}` : r.respuesta || "";
  } catch { nota = "No pude avisarle a la PC. Prueba de nuevo."; }
  enviando = nota ? enviando : "";
  await mirar();
}

function probar(codigo) {
  codigo = codigo.toUpperCase().replace(/[^A-Z0-9]/g, "");
  if (codigo.length !== 16) return pantalla(true, "El código tiene 16 letras y números.");
  guardado.codigo = codigo;
  fallas = 1;  // acaba de escribirlo: si no sirve, que lo diga ya
  $("mal").textContent = "Probando…";
  mirar();
}

if (document.getElementById("charla")) {
  $("con-codigo").addEventListener("submit", e => { e.preventDefault(); probar($("codigo").value); });
  $("pedir").addEventListener("submit", e => {
    e.preventDefault();
    const texto = $("texto").value.trim();
    if (!texto) return;
    [enviando, nota, $("texto").value, $("texto").style.height] = [texto, "", "", ""];
    pedir({que: "pedir", texto});
  });
  $("texto").addEventListener("input", () => { const t = $("texto"); t.style.height = ""; t.style.height = `${t.scrollHeight + 2}px`; });
  $("texto").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("pedir").requestSubmit(); } });
  $("parar").addEventListener("click", () => pedir({que: "parar"}));
  document.addEventListener("visibilitychange", mirar);
  const traido = decodeURIComponent(location.hash.slice(1));
  if (traido) { history.replaceState(null, "", "/"); probar(traido); }  // que el código no quede en la dirección
  else if (guardado.codigo) mirar();
  else pantalla(true);
}
