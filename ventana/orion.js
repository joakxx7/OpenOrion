// La ventana de ORION empieza acá: pide el estado, arma cada parte y las conecta.

import {$, al, api, avisar, boton, cuando, dia, el, emitir, escuchar, frase, gustos, icono, intentar, mayuscula, pausa, plazo} from "./nucleo.js";
import {Adjuntos} from "./adjuntos.js";
import {conectarAvisos} from "./avisos.js";
import {conectarBolita} from "./bolita.js";
import {conectarConsumo} from "./consumo.js";
import {conectarPausas} from "./pausa.js";
import {Escena} from "./escena.js";
import {conectarInicio} from "./inicio.js";
import {flotante, sePuede} from "./flotante.js";
import {Orbe} from "./orbe.js";
import {idioma, ponerIdioma, t as traducir} from "./idioma.js";
import {ayuda, buscarTodo} from "./paleta.js";
import {LISTA, Paneles} from "./paneles.js";
import {Voz, botonDeHablar} from "./voz.js";

sessionStorage.removeItem("cargas");  // cargó todo: ver arranque.js

const orbe = new Orbe($("orbe"));
orbe.sobre($("lugar"));

const datos = await (async () => {
  for (let n = 1; ; n++) {
    try {
      ponerIdioma(await api("textos"));
      return await api("estado");
    } catch (e) {
      $("estado").textContent = n < 8 ? "Despertando…" : e.message;
      await pausa(Math.min(n * 300, 3000));
    }
  }
})();
$("estado").textContent = "";

// Lo primero al llegar un cambio es anotarlo; después se entera cada parte.
al("gaming", e => Object.assign(datos.gaming, e));
al("parada", e => { datos.parada = e.activa; });
al("ajustes", e => { if (e.ajustes) Object.assign(datos.ajustes, e.ajustes); });
al("agenda", async () => {
  datos.agenda = await api("agenda").catch(() => datos.agenda);
  emitir({tipo: "agenda_lista"});
});

let escena;
const voz = new Voz(datos, (texto, soloCallar, oido, suelto) => escena.pedir(texto, {voz: true, soloCallar, oido, suelto}));
escena = new Escena(datos, orbe, voz);
const paneles = new Paneles(datos, escena, voz, orbe);
conectarInicio(paneles, orbe);
conectarAvisos(datos, voz, paneles);
conectarConsumo(orbe, paneles);
conectarBolita(datos, escena, voz);
const cortarPausa = conectarPausas(escena, orbe, voz);
al("abrir", e => paneles.abrir(e.panel, e.vista));
al("ajustes", e => { if (e.charla_nueva) escena.vaciarCharla(); });  // lo de una charla privada no se mezcla con lo demás

// ---------- Reloj ----------

let proximoMinuto;
function ponerHora() {
  clearTimeout(proximoMinuto);
  if (document.hidden) return;
  const a = new Date(), hora = a.toLocaleTimeString(idioma, {hour: "2-digit", minute: "2-digit", hourCycle: "h23"}), caja = $("hora");
  proximoMinuto = setTimeout(ponerHora, 60000 - a.getTime() % 60000);
  const fecha = mayuscula(a.toLocaleDateString(idioma, {weekday: "long", day: "numeric", month: "long"}));
  if ($("fecha").textContent !== fecha) $("fecha").textContent = fecha;
  if (caja.getAttribute("aria-label") === hora) return;
  caja.setAttribute("aria-label", hora);
  if (!caja.children.length) caja.append(...[...hora].map(c => c === ":" ? el("span", {}, ":") : el("span.rueda", {}, el("span", {}, [..."0123456789"].map(d => el("i", {}, d))))));
  [...hora].forEach((c, i) => caja.children[i].style.setProperty("--digito", c));
}
document.addEventListener("visibilitychange", ponerHora);
ponerHora();

// ---------- Agenda del inicio ----------

function verAgenda() {
  const {proximos, tareas, fechas, proyectos} = datos.agenda, orden = (a, b) => (a.cuando || "9") < (b.cuando || "9") ? -1 : 1;
  const parte = (titulo, filas) => filas.length ? [el("h2", {}, titulo), el("ul", {}, filas)] : [];
  const cerca = [...proximos, ...fechas.filter(x => new Date(x.cuando) - Date.now() < 7 * 864e5)].sort(orden);
  const libres = [...tareas, ...proyectos.flatMap(q => q.tareas.filter(x => !x.espera.length).map(x => ({...x, de: q.nombre})))].sort(orden);  // de cada proyecto, lo que ya se puede hacer
  $("agenda").replaceChildren(
    ...parte("Próximo", cerca.slice(0, 4).map(x => el("li", {}, el("span", {}, x.texto, el("small", {}, x.tipo === "fecha" ? dia(x.cuando) : cuando(x.cuando)))))),
    ...parte("Pendientes", libres.slice(0, 6).map(x => el("li", {}, el("span", {}, x.texto, (x.de || x.cuando) && el("small", {}, [x.de, plazo(x)].filter(Boolean).join(" · "))),
      boton("", () => intentar("agenda_estado", {id: x.id, estado: "hecha"}), {icono: "bien", "aria-label": `Hecha: ${x.texto}`, title: "Hecha"}, "redondo")))));
}
al("agenda_lista", verAgenda);
verAgenda();

// ---------- Arriba: lo que está cambiado respecto de lo normal ----------

let conexion = true;
function verMarcas() {
  const a = datos.ajustes, marca = (dibujo, texto, titulo, accion, clase = "") => boton(texto, accion, {icono: dibujo, title: titulo}, "marca" + clase);
  const apagar = clave => () => intentar("ajuste", {clave, valor: false});
  $("marcas").replaceChildren(...[
    !conexion && el("span.marca.ojo", {role: "alert"}, icono("ojo"), "Sin conexión con ORION"),
    a["privado.activo"] && marca("privado", "Modo privado", "Lo que me pidas no queda escrito. Un clic para salir", apagar("privado.activo"), " encendida"),
    a.silencio && marca("silencio", "En silencio", "Contesto solo por escrito. Un clic para que vuelva a hablar", apagar("silencio")),
    datos.gaming.activo && marca("mando", "Modo gaming", frase(datos.gaming.texto), () => paneles.abrir("equipo", "consumo")),
    a.motor === "claude" && marca("info", "Con Claude", "Los pedidos se mandan a Anthropic", () => paneles.abrir("ajustes", "inteligencia"))].filter(Boolean));
}
al("gaming ajustes", verMarcas);
al("conexion", e => { if (e.bien || e.fallas > 2) { conexion = e.bien; verMarcas(); } });
verMarcas();

$("flotante").hidden = !sePuede;
$("flotante").onclick = () => flotante(escena, voz).catch(() => avisar("Este Edge no deja abrir la ventana chica.", "error"));

// ---------- Lo que puedes tocar ----------

const pedidos = datos.charla.filter(m => m.rol === "usuario").map(m => m.texto);
let cual = 0;  // qué pedido anterior se está mirando, contando desde el último
const crecer = () => { const t = $("texto"); t.style.height = "auto"; t.style.height = `${Math.min(t.scrollHeight, 168)}px`; };
const escribir = texto => { $("texto").value = texto; crecer(); $("texto").focus(); };
const adjuntos = new Adjuntos();
const pedir = (texto, pasados = []) => {
  if (pedidos.at(-1) !== texto) pedidos.push(texto);
  cual = 0;
  escena.pedir(texto, {pasados});
};
$("entrada").onsubmit = e => {
  e.preventDefault();
  const texto = $("texto").value.trim();
  if (!texto && !adjuntos.lista.length) return;
  escribir("");
  const pasados = adjuntos.tomar();
  pedir(texto || traducir(pasados.length > 1 ? "Mira lo que te pasé y cuéntame qué es" : "Mira esto que te pasé y cuéntame qué es"), pasados);
};
$("texto").addEventListener("input", () => { crecer(); if ($("texto").value.length === 1) api("calentar", {voz: gustos.hablar === "siempre"}).catch(() => {}); }, {passive: true});
$("texto").addEventListener("keydown", e => {
  const paso = {ArrowUp: 1, ArrowDown: -1}[e.key];
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("entrada").requestSubmit();
  } else if (paso && pedidos.length && (!$("texto").value || $("texto").value === pedidos.at(-cual))) {  // los pedidos de antes, con las flechas
    e.preventDefault();
    cual = Math.max(0, Math.min(pedidos.length, cual + paso));
    escribir(cual ? pedidos.at(-cual) : "");
  }
});
botonDeHablar($("micro"), voz, () => escena.callarse());
$("siempre").onclick = () => { gustos.siempre = !gustos.siempre; voz.revisar(); };
// La bola mira al mouse, y se la puede hacer girar arrastrándola: eso no cuenta como un clic.
let agarre = null, giraba = false;
addEventListener("pointermove", e => {
  orbe.apuntar(e.clientX, e.clientY);
  if (!agarre) return;
  const dx = e.clientX - agarre.x, dy = e.clientY - agarre.y;
  if (!giraba && Math.hypot(dx, dy) < 6) return;
  giraba = true;
  Object.assign(agarre, {x: e.clientX, y: e.clientY});
  orbe.arrastrar(dx, dy);
}, {passive: true});
document.documentElement.addEventListener("pointerleave", () => orbe.irse());
$("lugar").addEventListener("pointerdown", e => {
  giraba = false;
  if (e.button) return;
  agarre = {x: e.clientX, y: e.clientY};
  $("lugar").setPointerCapture(e.pointerId);
  orbe.apuntar(e.clientX, e.clientY);
  orbe.golpear();
  orbe.tocar();
});
for (const fin of ["pointerup", "pointercancel"]) $("lugar").addEventListener(fin, () => { agarre = null; });
$("lugar").onclick = e => {
  if (giraba && e.detail) return;  // con el teclado nunca se arrastra
  if (!cortarPausa() && !escena.interrumpir()) voz.atento ? voz.dejar() : voz.frase();
};
$("detener").onclick = () => intentar("detener");
$("reanudar").onclick = () => intentar("reanudar");
const ponerAtajo = () => { $("detener").title = `Corta todo al instante. También con ${datos.ajustes.atajo_parada.toUpperCase().replaceAll("+", " + ")}`; };
al("ajustes", ponerAtajo);
ponerAtajo();

// El atajo global: un toque escucha una frase; mantenido, hasta que se lo suelte.
al("hablar", () => { escena.callarse(); voz.frase(); });
al("hablar_sostenido", () => voz.sostener());
al("hablar_fin", () => voz.soltar());

const buscar = () => buscarTodo({datos, escena, voz, paneles, pedir});
$("buscar").onclick = buscar;
let antesEscape = 0;
addEventListener("keydown", e => {
  const con = e.ctrlKey && !e.altKey && !e.shiftKey && !e.metaKey, seccion = con && (e.key === "," ? "ajustes" : LISTA[(e.code.match(/^Digit([1-9])$/)?.[1] || 0) - 1]);
  if (document.querySelector("dialog[open]")) return;  // el buscador y la ayuda tienen sus propias teclas
  if (con && e.code === "KeyK" || e.key === "F1" || con && e.code === "KeyM" || seccion) {
    e.preventDefault();
    if (e.code === "KeyK") buscar();
    else if (e.key === "F1") ayuda(datos.ajustes);
    else if (e.code === "KeyM") voz.atento ? voz.dejar() : (escena.callarse(), voz.frase());
    else if (paneles.id === seccion) paneles.cerrar();
    else paneles.abrir(seccion);
  } else if (e.key === "Escape") {
    const seguidos = performance.now() - antesEscape < 600;
    antesEscape = performance.now();
    if (seguidos && document.body.classList.contains("ocupado")) return intentar("cancelar");  // dos veces seguidas: también lo que va por su cuenta
    if (escena.rechazarPermiso() || cortarPausa() || escena.interrumpir()) return;
    if (voz.atento) voz.dejar();
    else if (paneles.id) paneles.cerrar();
  } else if (e.key.length === 1 && !e.ctrlKey && !e.altKey && !e.metaKey && e.target.matches("body, #lugar") && e.key !== " ") {
    if (e.key === "/") e.preventDefault();  // la barra solo lleva hasta ahí
    $("texto").focus();                    // se puede empezar a escribir en cualquier momento
  }
});

// ---------- Por dónde empezar ----------

const SUGERENCIAS = ["¿Qué puedes hacer?", "¿Cómo está mi PC?", "¿Qué tengo pendiente?", "Mira mi pantalla y dime qué ves"];
$("sugerencias").replaceChildren(...[...datos.frecuentes, ...SUGERENCIAS.map(traducir)].slice(0, 5).map(t => boton(t, () => pedir(t), {}, "sugerencia")));

// ---------- Preferencias ----------

function aplicar() {
  document.documentElement.classList.toggle("quieto", !gustos.animar);
  document.body.classList.toggle("juego", datos.gaming.activo);  // en gaming la aurora baja para no gastar
  orbe.quieto = !gustos.animar;
  orbe.vestir(datos.ajustes);
  orbe.cuadros = datos.gaming.activo ? 10 : datos.ajustes["limites.cuadros"];
  orbe.despertar();
}

// El brillo sigue al mouse, y todo se frena si la ventana pasa a segundo plano.
let raton;
addEventListener("pointermove", e => {
  if (!gustos.animar || document.hidden) return;
  cancelAnimationFrame(raton);
  raton = requestAnimationFrame(() => {
    document.body.style.setProperty("--mx", e.clientX + "px");
    document.body.style.setProperty("--my", e.clientY + "px");
  });
}, {passive: true});
const enSegundoPlano = () => document.body.classList.toggle("fuera", document.hidden);
document.addEventListener("visibilitychange", enSegundoPlano);
enSegundoPlano();
al("gusto ajustes gaming", aplicar);
al("gusto gaming ajustes", () => voz.revisar());
aplicar();

// ---------- Saludo ----------

escuchar(datos.n);
if (Date.now() - gustos.saludo > 3600000 && !datos.trabajos.length && !datos.parada) {
  gustos.saludo = Date.now();
  await pausa(900);  // las voces tardan un momento en cargarse
  const hoy = datos.agenda.proximos.filter(x => new Date(x.cuando).toDateString() === new Date().toDateString()).length, pendientes = datos.agenda.tareas.length + datos.agenda.proyectos.reduce((n, q) => n + q.tareas.length, 0);
  const cosas = [hoy && `${hoy} ${hoy === 1 ? "aviso" : "avisos"} para hoy`, pendientes && `${pendientes} ${pendientes === 1 ? "tarea pendiente" : "tareas pendientes"}`].filter(Boolean);
  const quien = datos.ajustes.trato || datos.nombre, cortados = datos.sin_ver.filter(x => x.cortado).length;
  const saludo = `${datos.saludo}${quien ? `, ${quien}` : ""}.`;
  if (cortados) escena.decir(`${saludo} ${cortados === 1 ? "Quedó un encargo a medias: tú dices si lo sigo." : `Quedaron ${cortados} encargos a medias: tú dices si los sigo.`}`);
  else escena.decir(`${saludo} ${cosas.length ? `Hay ${cosas.join(" y ")}.` : "¿En qué te ayudo?"}`);
}
