// Ajustes: la lista de apartados, agrupados, y el que esté abierto. Con lugar se ven los dos a la vez; si no, de a uno. El buscador llega a cualquier ajuste.

import {t as traducir} from "../idioma.js";
import {ofrecerVersion} from "../avisos.js";
import {avisar, boton, botonSeguro, conFormato, cuando, el, emitir, frase, gustos, icono, intentar, llano, mayuscula, numero, peso} from "../nucleo.js";
import {barra, bloque, buscador, campo, campoAtajo, deslizador, elegir, enlace, estado, fila, grupo, hilera, hileras, interruptor, lista, nota, opcion, punteada, rotulado, sinNada} from "../piezas.js";
import {FORMAS_DE_LA_BOLITA} from "../formas.js";
import {elegido, microfonos, probarMicrofono} from "../microfono.js";
import {COLORES, ESTILOS} from "../orbe.js";
import {modelos} from "./modelos.js";

const CARACTERES = [["clasica", "Clásica"], ["profesional", "Profesional"], ["relajada", "Relajada"], ["tecnica", "Técnica"], ["gaming", "Gaming"]];
const TRATOS = [["", "Sin tratamiento"], ["señor", "Señor"], ["señora", "Señora"]];
const LARGOS = [["auto", "Según el caso"], ["breve", "Breves"], ["normal", "Normales"], ["detallado", "Detalladas"]];
const CUANDO = [["hablar", "Cuando me hablas"], ["siempre", "Siempre"], ["nunca", "Nunca"]];
const dicho = (opciones, valor) => opciones.find(([v]) => v === valor)?.[1] || "";
const juntos = (...partes) => partes.filter(Boolean).join(" · ");
const teclas = t => t.split("+").map(mayuscula).join(" + ");

// Cada apartado: dibujo, nombre, cómo está ahora, lo que tiene adentro (para el buscador) y la función que lo dibuja, que puede devolver {al: {evento: función}}.
// Al final, si hace falta, otras palabras con las que se lo puede buscar.
const APARTADOS = {
  general: ["ajustes", "General", ({datos: d}) => juntos(d.nombre && `Te llamo ${d.nombre}`, d.arranque ? "me abro con la PC" : "me abres tú"),
    ["Idioma", "Cómo te llamo", "Abrir al encender la PC", "Seguir al cerrar la ventana", "Vigilar la salud de la PC", "Resumen del día"], general],
  apariencia: ["ojear", "Apariencia", ({datos: {ajustes: a}}) => juntos(ESTILOS[a["circulo.estilo"]]?.nombre, COLORES[a["circulo.color"]]?.nombre.toLowerCase(), !gustos.animar && "sin animaciones"),
    ["Estilo del círculo", "Color del círculo", "Animaciones"], apariencia],
  habla: ["ondas", "Cómo te hablo", ({datos: {ajustes: a}}) => juntos(dicho(CARACTERES, a.personalidad), `respuestas ${dicho(LARGOS, a.detalle).toLowerCase()}`, a.silencio && "en silencio"),
    ["Personalidad", "Respuestas", "Modo silencioso", "Responder en voz alta", "Voz", "Velocidad", "Tono", "Mezclar voces", "Importar perfil"], habla],
  escucha: ["micro", "Cómo te escucho", ({datos: {ajustes: a}}) => juntos(a.oido === "local" ? "En esta PC" : "Con Microsoft", gustos.siempre ? "atento a «ORION»" : "solo cuando tocas el micrófono"),
    ["Micrófono", "Probar el micrófono", "Atender cuando digo «ORION»", "Seguir la charla sin repetir mi nombre", "Quién entiende lo que dices"], escucha],
  celular: ["celular", "Celular", ({datos: {ajustes: a}}) => a["celular.activo"] ? "Encendido, en la red de tu casa" : "Apagado", ["Hablarme desde el celular", "Sumar un celular"], celular],
  atajos: ["teclado", "Atajos de teclado", ({datos: {ajustes: a}}) => `${teclas(a.atajo_hablar)} para hablarme`, ["Atajo para hablarme", "Atajo para detener todo", "Ver todos los atajos"], atajos],
  bolita: ["flotante", "La bolita", ({datos: {ajustes: a}}) => dicho(CUANDO, a["bolita.cuando"]),
    ["Cuándo aparece", "Con un clic", "Forma", "Tamaño", "Transparencia", "Mostrar lo que digo al lado", "Verla ahora", "Volver a su esquina"], bolita],
  inteligencia: ["chip", "Inteligencia", ({datos: {ajustes: a}}) => a.motor === "local" ? "Pienso en esta PC, gratis y en privado" : a.motor === "claude" ? "Piensa Claude, por internet" : "Piensa otra IA por internet",
    ["Quién piensa", "Con qué busco en internet", "Cuánto recuerdo de la charla", "Pensar antes de contestar", "Otras IA por internet", "ChatGPT (OpenAI)", "Gemini (Google)", "DeepSeek", "Groq (rápido y gratis)", "Mistral", "OpenRouter (muchos modelos)", "Grok (xAI)", "Together", "Kimi (Moonshot)", "Qwen (Alibaba)", "GLM (Z.ai)", "MiniMax", "Cerebras", "NVIDIA NIM", "Hugging Face (muchos modelos)", "Fireworks", "Cohere", "SambaNova", "Ollama Cloud", "LM Studio (en esta PC)", "Jan (en esta PC)", "Conectar otra IA"], inteligencia],
  modelos: ["descargar", "Modelos de IA", ({datos: {ajustes: a}}) => a["modelos.principal"],
    ["Modelo principal", "Modelo en modo gaming", "Modelo para mirar la pantalla", "Modelo para programar y encargos", "Sumar otro", "Elegir otra carpeta", "Buscar modelos mejores por mi cuenta"], losModelos],
  especialistas: ["habilidades", "Qué sé hacer", ({datos: {ajustes: a}}) => { const n = a.especialistas_apagados.length; return !n ? "Todo activo" : n === 1 ? "Un grupo apagado" : `${n} grupos apagados`; }, [], especialistas],
  programas: ["lanzar", "Tus programas", ({datos: {ajustes: a}}) => { const n = a["programas.propios"]?.length; return !n ? "Los que no están en el menú Inicio" : n === 1 ? "Uno sumado" : `${n} sumados`; },
    ["Buscar en una carpeta"], programas, ({datos: {ajustes: a}}) => `exe juegos abrir instalados portables ${(a["programas.propios"] || []).map(x => `${x.nombre} ${x.ruta}`).join(" ")}`],
  extensiones: ["mas", "Skills y extensiones", () => "Suman cosas nuevas sin tocar el programa", ["Skills", "Conectores", "Instalar una extensión"], extensiones],
  privacidad: ["privado", "Privacidad y datos", ({datos: {ajustes: a}}) => juntos(a["privado.activo"] ? "Modo privado activo" : "Modo privado apagado", `charlas: ${a.dias_charlas} días`),
    ["Modo privado", "Apagar el micrófono", "No mirar la pantalla", "No guardar recuerdos", "Guardar las charlas", "Aprender de nuestras charlas", "Borrar todas las charlas", "Abrir la carpeta de datos"], privacidad],
  claves: ["permisos", "Claves y contraseñas", () => "Las guardas tú, y el modelo no las ve", ["Archivo de claves", "Mis contraseñas"], claves],
  casa: ["enlace", "Casa inteligente", ({datos: {ajustes: a}}) => a.home_assistant_url || "Sin configurar", ["Dirección de Home Assistant"], casa],
  componentes: ["equipo", "Componentes y reparación", () => "Revisar que esté todo y arreglar lo que falte", ["Revisar y reparar", "Crear y cambiar imágenes", "Crear videos cortos"], componentes, () => "generar dibujar fotos video creador"],
  actualizaciones: ["girar", "Versión y actualizaciones", ({datos: d}) => `ORION ${d.version}`, ["Buscar una versión nueva", "Esta PC", "Dirección de actualizaciones"], actualizaciones]};
// Lo que más se usa, primero.
const TRAMOS = [["Lo de todos los días", ["general", "apariencia", "habla", "escucha"]], ["Desde dónde me usas", ["bolita", "atajos", "celular"]],
  ["Cómo pienso y qué sé hacer", ["inteligencia", "modelos", "especialistas", "programas", "extensiones"]], ["Tus datos y el programa", ["privacidad", "claves", "casa", "componentes", "actualizaciones"]]];
const DOBLE = 590;  // desde este ancho se ven la lista y el apartado: el mismo número está en estilo.css

/** Para buscar: [dibujo, qué, en qué apartado, [apartado, ajuste], otras palabras]. Sin p, faltan las palabras que dependen de lo que tenga el usuario. */
export const losAjustes = p => Object.entries(APARTADOS).flatMap(([id, [dibujo, titulo, , dentro, , otras]]) => [[dibujo, titulo, "Ajustes", [id], p && otras?.(p) || ""], ...dentro.map(x => [dibujo, x, `Ajustes, ${titulo}`, [id, x]])]);

/** Lo que coincide con todas las palabras, con lo que mejor le queda primero. */
export function buscarAjuste(texto, p) {
  const palabras = llano(texto).split(/\s+/).filter(Boolean);
  const enNombre = ([, que]) => palabras.filter(w => llano(que).includes(w)).length;
  return losAjustes(p).filter(([, que, lugar, , otras = ""]) => palabras.every(w => llano(`${que} ${lugar} ${otras}`).includes(w) || llano(`${traducir(que)} ${traducir(lugar)}`).includes(w))).sort((a, b) => enNombre(b) - enNombre(a));
}

/** abierto: un apartado, o [apartado, ajuste] para llegar a uno y marcarlo. */
export function ajustes(caja, p, abierto = "") {
  let viva = null, actual = "", bajada = 0;
  const guardar = clave => v => p.ajustar(clave, v);
  const detalles = el("div"), buscar = buscador("Buscar un ajuste", () => dibujar()), hoja = el("section.ajustes-hoja"), como = el("small");
  const {ficha, version} = p.datos, pc = [ficha.cpu.replace(/ \d+-Core Processor/, ""), ficha.gpu || "sin placa NVIDIA", `${numero(ficha.ram)} GB`, ficha.windows];
  const lado = el("nav.ajustes-lista", {"aria-label": "Apartados de Ajustes"}, buscar, detalles, el("p.nota.ajustes-pie", {}, `ORION ${version} · ${pc.join(" · ")}`));
  const todo = el("div.ajustes", {"data-vista": "lista"}, lado, hoja), rollo = () => caja.closest("#contenido"), doble = () => caja.clientWidth >= DOBLE;
  const entrada = (dibujo, titulo, detalle, [id, cual]) => el("li", {}, el("button.entrada", {type: "button", "data-apartado": id, "aria-current": !cual && id === actual && "true", onclick: () => abrir(id, cual)}, icono(dibujo), el("span", {}, titulo, detalle && el("small", {}, detalle))));

  function abrir(id, cual) {
    const [dibujo, titulo, estadoDe, , dibujar] = APARTADOS[id], hueco = el("div.apartado");
    if (todo.dataset.vista === "lista") bajada = rollo()?.scrollTop || 0;
    actual = id;
    como.textContent = estadoDe(p);
    hoja.replaceChildren(boton("Todos los ajustes", portada, {icono: "volver"}, "volver"), el("header.titulo-apartado", {}, icono(dibujo), el("div", {}, el("h2", {}, titulo), como)), hueco);
    todo.dataset.vista = "hoja";
    for (const b of lado.querySelectorAll("[data-apartado]")) b.dataset.apartado === id && !b.closest(".hallados") ? b.setAttribute("aria-current", "true") : b.removeAttribute("aria-current");
    if (rollo()) rollo().scrollTop = 0;
    viva = dibujar(hueco, p, guardar) || {};
    if (cual) marcar(hueco, cual);
  }

  /** Lleva la vista a ese ajuste. Algunos tardan un momento en aparecer, porque hay que preguntar cómo están. */
  function marcar(hueco, cual, intentos = 30) {
    const este = [...hueco.querySelectorAll(".opcion > span:first-child, .rotulado > span:first-child, .hilera-titulo, .boton, h2, h3, summary > strong")].find(x => [...x.childNodes].some(n => n.nodeType === 3 && [cual, traducir(cual)].includes(n.textContent)));
    if (!este) return intentos && hueco.isConnected && setTimeout(() => marcar(hueco, cual, intentos - 1), 100);
    const marcado = este.closest(".opcion, .rotulado, .nube, .hilera") || este;
    if (marcado.matches(".nube")) marcado.open = true;
    marcado.scrollIntoView({block: "center"});
    marcado.classList.add("buscado");
    setTimeout(() => marcado.classList.remove("buscado"), 2600);
  }

  /** Los apartados, o lo que se encontró. */
  function dibujar() {
    if (!buscar.value.trim()) return detalles.replaceChildren(...TRAMOS.flatMap(([titulo, t]) => [el("h2", {}, titulo), el("ul.entradas", {}, t.map(id => entrada(APARTADOS[id][0], APARTADOS[id][1], APARTADOS[id][2](p), [id])))]));
    const hay = buscarAjuste(buscar.value, p);
    detalles.replaceChildren(hay.length ? el("ul.entradas.hallados", {}, hay.map(([dibujo, que, lugar, donde]) => entrada(dibujo, que, lugar, donde))) : sinNada("buscar", "No hay ningún ajuste con esas palabras", "También puedes pedírmelo por el chat."));
  }

  function portada() {
    viva = null;
    const venia = actual;
    actual = "";
    dibujar();
    hoja.replaceChildren();
    todo.dataset.vista = "lista";
    if (rollo()) rollo().scrollTop = bajada;
    lado.querySelector(`[data-apartado="${venia}"]`)?.focus({preventScroll: true});
  }

  buscar.addEventListener("keydown", e => { if (e.key === "Enter" && buscar.value.trim()) { dibujar(); lado.querySelector(".hallados .entrada")?.click(); } });
  const [id, cual] = [abierto].flat();
  dibujar();
  caja.append(todo);
  if (APARTADOS[id]) abrir(id, cual);
  const mira = new ResizeObserver(() => requestAnimationFrame(() => { if (!actual && doble() && todo.isConnected) abrir(TRAMOS[0][1][0]); }));  // con lugar para los dos, el de la derecha no queda vacío. En el cuadro siguiente: al abrirlo puede aparecer la barra y cambiar el ancho que se está midiendo
  mira.observe(caja);
  const ponerAlDia = () => {  // cambió algo, quizá hablando: que lo que se lee sea lo de ahora
    if (actual) como.textContent = APARTADOS[actual][2](p);
    if (!buscar.value.trim()) for (const b of lado.querySelectorAll("[data-apartado]")) b.querySelector("small").textContent = APARTADOS[b.dataset.apartado][2](p);
  };
  return {al: new Proxy({}, {get: (_, tipo) => e => { if (tipo === "ajustes" || tipo === "gusto") ponerAlDia(); viva?.al?.[tipo]?.(e); }}), cerrar: () => { mira.disconnect(); viva?.cerrar?.(); }};
}

// ---------- General ----------

function general(caja, p, guardar) {
  const {datos} = p, a = datos.ajustes;
  caja.append(
    bloque("Idioma", [opcion("Idioma", "En qué idioma te hablo, te escucho y se ve la ventana.",
      elegir([["auto", "El de Windows"], ["es", "Español"], ["en", "English"], ["pt", "Português"]], a.idioma, async v => { if (await p.ajustar("idioma", v) === false) return false; location.reload(); }))]),
    bloque("Tú", [opcion("Cómo te llamo", "", campo(datos.nombre, async v => { if (await p.ajustar("nombre", v) === false) return false; datos.nombre = v; }, {maxlength: "40"}))]),
    bloque("Al encender y al cerrar", [
      datos.arranque !== null && opcion("Abrir al encender la PC", "", interruptor(datos.arranque, async v => { if (!await intentar("arranque", {activo: v})) return false; datos.arranque = v; })),
      opcion("Seguir al cerrar la ventana", "Quedo junto al reloj, con los recordatorios y los atajos.", interruptor(a.seguir_al_cerrar, guardar("seguir_al_cerrar")))]),
    bloque("Lo que te aviso", [
      opcion("Vigilar la salud de la PC", "Aviso si un disco se llena, si algo falla seguido o si se apagó de golpe.", interruptor(a["avisos.salud"], guardar("avisos.salud"))),
      opcion("Resumen del día", "Qué hicimos, qué quedó y qué viene mañana. También me lo puedes pedir.", elegir([["no", "Solo si lo pido"], ...["18", "19", "20", "21", "22", "23"].map(h => [h, `A las ${h}:00`])], a["resumen.hora"], guardar("resumen.hora")))]));
}

function apariencia(caja, p, guardar) {
  const a = p.datos.ajustes;
  caja.append(
    bloque("El círculo", [
      opcion("Estilo del círculo", "", elegir(Object.entries(ESTILOS).map(([id, e]) => [id, e.nombre]), a["circulo.estilo"], guardar("circulo.estilo"))),
      opcion("Color del círculo", "También el de la bolita. Si te pido permiso o algo falla, cambia igual.", elegir(Object.entries(COLORES).map(([id, c]) => [id, c.nombre]), a["circulo.color"], guardar("circulo.color")))]),
    bloque("La ventana", [opcion("Animaciones", "Apágalas si la ventana va lenta.", interruptor(gustos.animar, v => { gustos.animar = v; }))]));
}

/** La que queda adelante de los demás programas cuando esta ventana no está a la vista. */
function bolita(caja, p, guardar) {
  const a = p.datos.ajustes, ver = () => intentar("bolita_ver"), alCambiar = clave => async v => { const r = await guardar(clave)(v); ver(); return r; };
  caja.append(nota("Aparece adelante de todo cuando esta ventana no está a la vista. Con el modo gaming no sale."),
    bloque("Cuándo y cómo", [
    opcion("Cuándo aparece", "", elegir(CUANDO, a["bolita.cuando"], guardar("bolita.cuando"))),
    opcion("Con un clic", "", elegir([["hablar", "Te escucho"], ["abrir", "Me abro"]], a["bolita.clic"], guardar("bolita.clic"))),
    opcion("Mostrar lo que digo al lado", "", interruptor(a["bolita.texto"], guardar("bolita.texto")))]),
    bloque("Cómo se ve", [
    opcion("Forma", "Sola: escudo si pido permiso, estrella al terminar, nube si pienso, flor si creo algo…", elegir([["sola", "Cambia sola"], ...Object.entries(FORMAS_DE_LA_BOLITA).map(([id, [nombre]]) => [id, nombre])], a["bolita.forma"], alCambiar("bolita.forma"))),
    opcion("Tamaño", "", deslizador(64, 180, 4, a["bolita.tamano"], v => `${v}`, alCambiar("bolita.tamano"))),
    opcion("Transparencia", "", deslizador(0, 70, 5, a["bolita.transparencia"], v => `${v} %`, alCambiar("bolita.transparencia")))]),
    barra(boton("Verla ahora", ver, {icono: "flotante"}), boton("Volver a su esquina", async () => { await intentar("bolita_esquina"); ver(); }, {icono: "volver"})),
    bloque("Con el mouse", [punteada(["Arrástrala a cualquier monitor: se queda donde la dejes.", "Doble clic y me abro. Clic derecho y sale su menú.", "Con la rueda cambia de tamaño."])]));
}

/** El código para la cámara, dibujado sobre blanco y con su borde, como lo necesitan los celulares. */
function codigoQr(filas) {
  const c = el("canvas.qr", {role: "img", "aria-label": "Código para leer con la cámara del celular"}), punto = 6, lado = (filas.length + 8) * punto, g = c.getContext("2d");
  c.width = c.height = lado;
  g.fillStyle = "#fff";
  g.fillRect(0, 0, lado, lado);
  g.fillStyle = "#000";
  filas.forEach((f, y) => [...f].forEach((x, i) => x === "1" && g.fillRect((i + 4) * punto, (y + 4) * punto, punto, punto)));
  return c;
}

function celular(caja, p, guardar) {
  const como = el("div"), nuevo = el("div"), cuales = el("div");
  const ver = async () => {
    const e = await intentar("celular");
    if (!e) return;
    const mas = boton("Sumar un celular", sumar, {icono: "mas"}, "boton fuerte");
    mas.disabled = !e.anda;
    como.replaceChildren(e.anda ? estado("bien", "Encendido") : e.problema ? estado("ojo", e.problema) : el("small", {}, "Enciéndelo para poder sumar uno."), barra(mas));
    if (!e.anda) nuevo.replaceChildren();
    cuales.replaceChildren(...(e.celulares.length ? [bloque("Celulares sumados", hileras(e.celulares.map(c => hilera({icono: "celular", titulo: c.nombre, detalle: c.visto ? `Última vez: ${cuando(c.visto)}` : ""},
      botonSeguro("Sacar", "¿Sacarlo?", () => intentar("celular_quitar", {id: c.id}))))))] : []));
  };
  const sumar = async () => {
    const r = await intentar("celular_sumar");
    if (!r) return;
    nuevo.replaceChildren(bloque("Léelo con la cámara del celular", el("div.sumar-celular", {}, codigoQr(r.dibujo), el("p", {}, "Tiene que estar en el wifi de tu casa. Si no lo lee, abre "), el("p", {}, el("b", {}, r.direccion)), el("p", {}, "y escribe este código:"), el("p", {}, el("b.codigo", {}, r.codigo)),
      nota(`Sirve para un solo celular y vence en ${r.minutos} minutos. No se lo pases a nadie: con él te hablan a tu PC.`))));
  };
  caja.append(nota("Para pedirme cosas desde el celular, solo dentro de tu casa. Lo delicado espera igual tu clic en la PC, y desde ahí no se tocan los permisos, las claves ni estos ajustes."),
    bloque("En tu red", [opcion("Hablarme desde el celular", "La primera vez, Windows te va a preguntar si dejas que use la red: marca solo las privadas.", interruptor(p.datos.ajustes["celular.activo"], async v => { const r = await guardar("celular.activo")(v); await ver(); return r; })),
      como]), nuevo, cuales);
  ver();
  return {al: {celular: () => { ver(); nuevo.replaceChildren(); }}};
}

function atajos(caja, p, guardar) {
  const a = p.datos.ajustes;
  caja.append(nota("Funcionan en cualquier programa, aunque esta ventana esté cerrada. Toca uno y aprieta las teclas nuevas."),
    bloque("En cualquier programa", [opcion("Atajo para hablarme", "Un toque y te escucho. O mantenlo apretado mientras hablas.", campoAtajo(a.atajo_hablar, guardar("atajo_hablar"))),
      opcion("Atajo para detener todo", "Corta al instante lo que esté haciendo.", campoAtajo(a.atajo_parada, guardar("atajo_parada")))]),
    barra(boton("Ver todos los atajos", async () => (await import("../paleta.js")).ayuda(p.datos.ajustes), {icono: "teclado"})));
}

// ---------- Cómo habla y cómo escucha ----------

const PAISES = new Intl.DisplayNames(navigator.language, {type: "region"});

// Estrellas de la constelación de Orión, en el orden de las voces: las cinco primeras son más agudas.
const ESTRELLAS = ["Bellatrix", "Mintaka", "Meissa", "Alnilam", "Alnitak", "Tabit", "Betelgeuse", "Rigel", "Saiph", "Hatysa"];

/** «Microsoft Tomas Online (Natural) - Spanish (Argentina)» es «Tomas, Argentina, en línea». */
function nombreDeVoz(v) {
  const pais = v.lang.split("-")[1];
  return [v.name.replace(/^Microsoft /, "").replace(/ (?:Online|Desktop|-) .*| Desktop$/, ""), /^[A-Z]{2}$/.test(pais) && PAISES.of(pais), !v.localService && "en línea"].filter(Boolean).join(", ");
}

function habla(caja, {datos, voz}, guardar) {
  const {ajustes: a} = datos, voces = el("div");
  const probar = () => { voz.boca.callar(); voz.boca.decir("Así sueno con esta voz.", {oculta: true}); };
  const alVoces = () => {
    const perfiles = [["relator", "Relator deportivo"], ["calma", "Calma"], ["narrador", "Narrador"]];
    if (a.voz.startsWith("mezcla:")) perfiles.push([a.voz, "Mi mezcla"]);
    if (datos.perfil_voz || a.voz === "importada") perfiles.push(["importada", "Perfil importado"]);
    const mias = datos.boca ? ESTRELLAS.map((x, i) => [String(i), `${x}, ${i < 5 ? "aguda" : "grave"}`]) : [];
    if (datos.boca) mias.push(...perfiles);
    voces.replaceChildren(opcion("Voz", datos.boca ? "Las de las estrellas son mías: no usan internet ni la placa de video. Si eliges una «en línea», el texto que digo pasa por Microsoft." :
      "Las «en línea» suenan mejor, pero el texto que digo pasa por Microsoft. La mía se instala en Componentes.",
      elegir([...mias, ...voz.boca.voces().map(v => ["w:" + v.name, `De Windows: ${nombreDeVoz(v)}`])], mias.length && a.voz !== "windows" ? a.voz : "w:" + voz.boca.voz()?.name, async v => {
        const deWindows = v.startsWith("w:");
        if (deWindows) gustos.voz = v.slice(2);
        if (await guardar("voz")(deWindows ? "windows" : v) === false) return false;
        a.voz = deWindows ? "windows" : v;
        probar();
      })));
  };
  alVoces();
  const velocidad = deslizador(.8, 1.5, .05, gustos.velocidad, v => `${numero(v, 2)}×`, v => { gustos.velocidad = v; probar(); });
  caja.append(
    bloque("Qué te digo", [
      opcion("Personalidad", "Cambia cómo te hablo, no lo que sé hacer.", elegir(CARACTERES, a.personalidad, guardar("personalidad"))),
      opcion("Trato", "Cómo te llamo al hablarte.", elegir(TRATOS, a.trato, guardar("trato"))),
      opcion("Respuestas", "", elegir(LARGOS, a.detalle, guardar("detalle")))]),
    bloque("En voz alta o por escrito", [
      opcion("Responder en voz alta", "", elegir([["siempre", "Siempre"], ["voz", "Solo si me hablas"], ["nunca", "Nunca"]], gustos.hablar, v => { gustos.hablar = v; })),
      opcion("Modo silencioso", "Contesto solo por escrito, y sin sonidos.", interruptor(a.silencio, guardar("silencio")))]),
    bloque("Mi voz", [voces, opcion("Velocidad", "", velocidad),
    opcion("Tono", "Más agudo o más grave, sin cambiar la velocidad.", deslizador(-5, 5, 1, gustos.tono, v => v === 0 ? "Normal" : v > 0 ? `+${v}, más agudo` : `${v}, más grave`, v => { gustos.tono = v; probar(); })),
    barra(boton("Escuchar cómo sueno", probar, {icono: "lanzar"}))]));
  if (datos.boca) {
    const bases = ESTRELLAS.map((nombre, i) => [String(i), nombre]);
    const [, primera, segunda, cantidad] = a.voz.startsWith("mezcla:") ? a.voz.split(":") : ["", "7", "5", "40"];
    const uno = elegir(bases, primera), dos = elegir(bases, segunda);
    const parte = deslizador(1, 99, 1, Number(cantidad), n => n + " %", () => {});
    const mezclar = async () => {
      const valor = ["mezcla", uno.value, dos.value, parte.querySelector("input").value].join(":");
      if (await guardar("voz")(valor) === false) return;
      a.voz = valor;
      alVoces();
      avisar("Tu mezcla quedó seleccionada.");
    };
    const importar = async () => {
      const r = await intentar("voz_importar");
      if (!r?.importada) return;
      datos.perfil_voz = true;
      a.voz = "importada";
      alVoces();
      avisar("Perfil importado y seleccionado.");
    };
    caja.append(bloque("Mezclar voces", [opcion("Primera voz", "", uno), opcion("Segunda voz", "", dos),
      opcion("Proporción de la segunda", "La mezcla se crea en tu PC.", parte),
      barra(boton("Usar mezcla", mezclar, {icono: "bien"}, "boton fuerte"), boton("Escuchar", probar, {icono: "lanzar"}))]),
      bloque("Importar perfil", [nota("Elige un JSON de Supertonic 3 que tengas permiso de usar. Reemplaza el perfil importado anterior. No admite grabaciones."),
        barra(botonSeguro("Importar perfil", "¿Elegir y usar el perfil?", importar, "boton"))]));
  }
  return {al: {voces: alVoces, gusto: e => {
    if (e.cual !== "velocidad") return;
    const control = velocidad.querySelector("input");
    control.value = e.valor;
    control.dispatchEvent(new Event("input"));
  }}};
}

/** Con qué micrófono, y una prueba para saber si anda. */
function microfono(datos, voz) {
  const caja = el("div"), nivel = el("div.nivel", {role: "img", "aria-label": "Qué tan fuerte te escucho"}), como = el("p.nota", {role: "status"});
  const dibujar = async () => {
    const hay = await microfonos().catch(() => []), quiere = gustos.microfono, mio = elegido(hay);
    const opciones = [["", "El que usa Windows"], ...hay.map(m => [m.id, m.nombre]), ...(quiere && !mio ? [["falta", `${quiere.nombre} (desenchufado)`]] : [])];
    const cual = elegir(opciones, mio?.id || (quiere ? "falta" : ""), v => {
      if (v === "falta") return;
      gustos.microfono = hay.find(m => m.id === v) || null;
      como.textContent = "";
      voz.reabrir();
      dibujar();
    });
    const probar = boton("Probar el micrófono", async () => {
      if (voz.apagado) return avisar("El micrófono está apagado por el modo privado.");
      probar.disabled = true;
      como.textContent = "Di algo…";
      nivel.hidden = false;
      try {
        const oyo = await probarMicrofono(x => nivel.style.setProperty("--va", x));
        como.textContent = oyo ? "Te escucho bien." : "No me llegó tu voz. Fíjate que no esté silenciado, o elige otro.";
      } catch (e) {
        como.textContent = e.name === "NotAllowedError" ? "Falta el permiso para usar el micrófono." : e.name === "NotFoundError" ? "No encuentro ningún micrófono." : "No pude abrirlo: puede que lo esté usando otro programa.";
      }
      nivel.hidden = true;
      if (!hay.length) return dibujar();  // recién ahora, con el permiso, se pueden ver
      probar.disabled = false;
    }, {icono: "micro"});
    const detalle = datos.ajustes.oido !== "local" && !datos.ajustes["privado.activo"] ? "Con el oído de Microsoft se usa siempre el de Windows." : hay.length ? "Si lo desenchufas, uso el de Windows hasta que vuelva." : "Pruébalo una vez, y acá te muestro los que hay.";
    caja.replaceChildren(opcion("Micrófono", detalle, cual), barra(probar), nivel, como);
  };
  nivel.hidden = true;
  const alEnchufar = () => { if (caja.isConnected) dibujar(); else navigator.mediaDevices.removeEventListener("devicechange", alEnchufar); };
  navigator.mediaDevices.addEventListener("devicechange", alEnchufar);
  dibujar();
  return caja;
}

function escucha(caja, {datos, voz}, guardar) {
  caja.append(
    bloque("Cuándo te escucho", [
    opcion("Atender cuando digo «ORION»", "Escucho todo el tiempo, y contesto solo si dices mi nombre.", interruptor(gustos.siempre, v => { gustos.siempre = v; voz.revisar(); })),
    opcion("Seguir la charla sin repetir mi nombre", "Después de contestarte, espero siete segundos por si sigues.", interruptor(gustos.seguir, v => { gustos.seguir = v; }))]),
    bloque("Con qué te escucho", [microfono(datos, voz),
    opcion("Quién entiende lo que dices", "El oído de esta PC no saca el audio de acá. El de Microsoft lo manda a internet.",
      elegir([["local", "En esta PC"], ["microsoft", "Con Microsoft"]], datos.ajustes.oido, async v => { const r = await guardar("oido")(v); voz.reabrir(); return r; }))]));
}

// ---------- Privacidad ----------

function privacidad(caja, p, guardar) {
  const a = p.datos.ajustes;
  caja.append(
    bloque("Para que no quede nada", [opcion("Modo privado", "Lo que me pidas no queda escrito en ningún lado.", interruptor(a["privado.activo"], guardar("privado.activo")))]),
    bloque("Mientras el modo privado está activo", [
      opcion("Apagar el micrófono", "", interruptor(a["privado.microfono"], guardar("privado.microfono"))),
      opcion("No mirar la pantalla", "Ni capturas, ni leer ventanas, ni usar sus botones.", interruptor(a["privado.pantalla"], guardar("privado.pantalla"))),
      opcion("No guardar recuerdos", "", interruptor(a["privado.memoria"], guardar("privado.memoria"))),
      nota("Además uso solo voces de esta PC. La cámara no la uso nunca. Las tareas, los avisos y las misiones que crees sí se guardan, lo que cambie en la PC queda en el registro, y las búsquedas en internet salen igual.")]),
    bloque("Lo que guardo", [opcion("Guardar las charlas", "", deslizador(1, 365, 1, Math.min(a.dias_charlas, 365), v => `${v} días`, guardar("dias_charlas"))),
      opcion("Aprender de nuestras charlas", "Guarda preferencias como suposiciones. Las ves y borras en Memoria.", interruptor(a.segundo_plano, guardar("segundo_plano")))]),
      barra(boton("Abrir la carpeta de datos", () => intentar("abrir_datos"), {icono: "carpeta"}),
        botonSeguro("Borrar todas las charlas", "¿Seguro? No se recuperan", async () => { if (await intentar("charlas_borrar")) { p.escena.charlaNueva(); avisar("Borré todas las charlas."); } })));
}

// ---------- Qué modelo piensa ----------

function inteligencia(caja, p, guardar) {
  const {ajustes: a} = p.datos;
  const quien = el("div.espera"), nubesCaja = el("div.filas.nubes.espera");
  const verNubes = async () => {
    const r = await intentar("nubes");
    if (!r) return;
    const puestas = [...r.conocidas, ...r.aparte].filter(n => n.puesta);
    quien.replaceChildren(opcion("Quién piensa", "En esta PC es gratis y privado. Las demás no gastan tu placa, pero el pedido viaja a esa empresa.",
      elegir([["local", "En esta PC (gratis)"], ["claude", "Claude"], ...puestas.map(n => [n.id, n.nombre])], r.motor, guardar("motor"))));
    nubesCaja.replaceChildren(...[...r.conocidas, ...r.aparte].sort((x, y) => y.puesta - x.puesta).map(n => unaNube(n, verNubes)), otraNube(verNubes));
  };
  const buscaCon = opcion("Con qué busco en internet", "", elegir([["auto", "El que ande mejor"], ["Parallel", "Parallel"], ["Firecrawl", "Firecrawl"], ["Ollama", "Ollama, con clave"], ["Brave", "Brave, con clave"]], a.buscador, guardar("buscador")));
  caja.append(bloque("Al pensar", [quien,
    opcion("Cuánto recuerdo de la charla", "Más contexto usa más memoria de video.",
      elegir([[8192, "8 mil tokens"], [16384, "16 mil tokens"], [32768, "32 mil tokens"], [49152, "49 mil tokens"], [65536, "65 mil tokens"]], a.contexto, v => p.ajustar("contexto", Number(v)))),
    opcion("Pensar antes de contestar", "«Si es difícil»: solo con cuentas, acertijos y pedidos de varios pasos. «Siempre» tarda el doble, y no acertó más.", elegir([["nunca", "Nunca"], ["auto", "Si es difícil"], ["siempre", "Siempre"]], a.pensar, guardar("pensar")))]),
    bloque("Al buscar", [buscaCon]),
    bloque("Otras IA por internet", [nubesCaja], {detalle: "Conéctalas con su clave, o un programa de esta PC como LM Studio, sin clave. No usan tu placa. La clave queda en tu archivo de claves: el modelo no la ve, y no pasa por la charla."}),
    barra(boton("Ver los modelos de IA", () => p.abrir("ajustes", "modelos"), {icono: "descargar"}), boton("Abrir el archivo de claves", () => intentar("abrir_claves"), {icono: "carpeta"})));
  verNubes();
}

/** Una tarjeta para conectar o cambiar una IA de internet. */
function unaNube(n, recargar) {
  const modeloCaja = el("div.elige-modelo");
  let leerModelo = () => n.modelo;  // cómo sacar el modelo elegido al guardar
  const aviso = t => el("small", {}, t);

  const ponerTexto = (valor, ayuda) => {
    const i = el("input", {value: valor || "", placeholder: "nombre del modelo", "aria-label": `Modelo de ${n.nombre}`});
    leerModelo = () => i.value.trim() || n.modelo;
    modeloCaja.replaceChildren(i, ...(ayuda ? [aviso(ayuda)] : []));
  };

  const ponerLista = (modelos, sugerido) => {
    const otro = "__a_mano__";
    const preferido = modelos.includes(n.modelo) ? n.modelo : sugerido || modelos[0];
    const aMano = el("input", {value: preferido || "", placeholder: "nombre del modelo", "aria-label": `Modelo a mano de ${n.nombre}`, hidden: true});
    const sel = elegir([...modelos.map(m => [m, m]), [otro, "Otro (a mano)…"]], preferido,
      v => { aMano.hidden = v !== otro; if (v !== otro) aMano.value = v; });
    leerModelo = () => sel.value === otro ? (aMano.value.trim() || preferido) : sel.value;
    const nota = !n.modelo || modelos.includes(n.modelo) ? el("span")
      : aviso(`Antes usabas «${n.modelo}», que ya no figura. Elige uno de la lista.`);
    modeloCaja.replaceChildren(sel, aMano, nota);
  };

  if (n.con_clave && !n.puesta && n.aca) {
    ponerTexto(n.modelo, "Abre el programa, enciende su servidor local y toca Conectar.");
  } else if (n.con_clave) {
    ponerTexto(n.modelo, "Buscando los modelos disponibles…");
    intentar("nube_modelos", {id: n.id}).then(r => {
      if (r && r.modelos && r.modelos.length) ponerLista(r.modelos, r.sugerido);
      else ponerTexto(n.modelo, r && r.error ? r.error : "No pude traer la lista; escribe el nombre del modelo.");
    });
  } else {
    ponerTexto(n.modelo, "Pega tu clave y toca Conectar: elijo uno de los que ofrece hoy, y después lo cambias si quieres.");
  }

  const clavec = el("input", {type: "password", placeholder: n.con_clave ? "Ya tiene clave: pega otra para cambiarla" : "Pega tu clave aquí", "aria-label": `Clave de ${n.nombre}`});
  const conectar = boton(n.puesta ? "Guardar" : "Conectar", async () => {
    const datos = {id: n.id, modelo: leerModelo()};
    if (clavec.value.trim()) datos.clave_valor = clavec.value.trim();
    const r = await intentar("nube_guardar", datos);
    if (r) { clavec.value = ""; avisar(`${n.nombre} quedó con el modelo ${r.modelo}. Para usarla, elígela en «Quién piensa».`); recargar(); }
  }, {}, "boton fuerte");
  const quitar = n.puesta && botonSeguro("Quitar", "¿Quitar esta IA?", async () => { if (await intentar("nube_borrar", {id: n.id})) recargar(); });
  return el("details.recuadro.nube", {open: n.puesta && !n.con_clave},
    el("summary", {}, el("strong", {}, n.nombre), n.puesta ? estado(n.con_clave ? "bien" : "atención", n.con_clave ? "Conectada" : "Falta la clave") : el("small", {}, "Sin conectar")),
    n.sacar && nota(`Saca tu clave en ${n.sacar}`),
    rotulado("Modelo", modeloCaja, n.aca ? "" : "La lista sale de tu clave; también puedes escribirlo a mano."),
    !n.aca && rotulado("Clave", clavec),
    barra(conectar, quitar));
}

/** Una que no está en la lista: alcanza con que hable como OpenAI. */
function otraNube(recargar) {
  const nombre = el("input", {placeholder: "Cómo la llamas"}), url = el("input", {placeholder: "https://api.ejemplo.com/v1"});
  const modelo = el("input", {placeholder: "Vacío: elijo uno de los que ofrece"}), clavec = el("input", {type: "password", placeholder: "Si es de esta PC, puede ir vacía"});
  return el("details.recuadro.nube", {},
    el("summary", {}, el("strong", {}, "Conectar otra IA"), el("small", {}, "Con su dirección")),
    nota("Sirve cualquiera que diga «compatible con OpenAI». La dirección suele terminar en /v1. Tus pedidos y tu clave van a esa dirección: pon solo una en la que confíes."),
    rotulado("Nombre", nombre), rotulado("Dirección", url), rotulado("Modelo", modelo), rotulado("Clave", clavec),
    barra(boton("Conectar", async () => {
      const r = await intentar("nube_guardar", {id: "", nombre: nombre.value.trim(), url: url.value.trim(), modelo: modelo.value.trim(), ...(clavec.value.trim() ? {clave_valor: clavec.value.trim()} : {})});
      if (r) { clavec.value = ""; avisar(`${nombre.value.trim()} quedó con el modelo ${r.modelo}. Para usarla, elígela en «Quién piensa».`); recargar(); }
    }, {}, "boton fuerte")));
}

function losModelos(caja, p, guardar) {
  const {ver, alCambiar, nodos} = modelos(p, guardar);
  caja.append(...nodos);
  ver();
  return {al: {modelos: alCambiar, tarea: e => { if (e.estado !== "en curso") alCambiar(); }}};
}

// ---------- Especialistas y extensiones ----------

function especialistas(caja) {
  const filas = el("div.filas");
  caja.append(nota("Cada grupo sabe hacer una clase de cosas. Apaga los que no uses: elijo mejor entre menos opciones."), bloque("", [filas]));
  intentar("especialistas").then(r => r && filas.replaceChildren(...r.especialistas.map(x => el("div.especialista", {}, opcion(x.titulo, x.detalle, interruptor(x.activo, async activo => !!await intentar("especialista_activar", {id: x.id, activo}))),
    grupo(`${x.herramientas.length} cosas que sabe hacer`, punteada(x.herramientas.map(h => h.titulo)))))));
}

/** Los que Windows no muestra en el menú Inicio: se buscan en una carpeta, y desde ahí se piden por su nombre. */
function programas(caja, p) {
  const suyos = el("div"), hallados = el("div"), a = p.datos.ajustes;
  let visto = "";
  const hacer = async (ruta, datos) => {
    const r = await intentar(ruta, datos);
    if (!r) return false;
    Object.assign(a, r.ajustes);
    ver();
    emitir({tipo: "ajustes", clave: "programas.propios"});
  };
  const buscar = () => boton("Buscar en una carpeta", async () => { const r = await intentar("programas_buscar"); if (r?.carpeta) elegirCuales(r); }, {icono: "carpeta"}, "boton fuerte");

  function ver() {
    const lista = a["programas.propios"] || [], ahora = JSON.stringify(lista);
    if (ahora === visto) return;  // con los mismos no se toca: puede haber un nombre a medio escribir
    visto = ahora;
    suyos.replaceChildren(lista.length ? bloque("Los que sumaste", hileras(lista.map(x => hilera({icono: "lanzar", detalle: x.ruta,
      titulo: campo(x.nombre, v => v ? hacer("programa_nombrar", {ruta: x.ruta, nombre: v}) : false, {"aria-label": `Cómo llamas a ${x.nombre}`, maxlength: "60"})},
    botonSeguro("Quitar", "¿Quitarlo?", () => hacer("programa_quitar", {ruta: x.ruta}))))), {detalle: "El nombre es como me lo pides: cámbialo si le dices de otra forma. Quitarlo no borra el programa.", accion: buscar()}) :
      bloque("", [sinNada("lanzar", "Todavía no sumaste ninguno", "Elige la carpeta donde está, y te muestro los que encuentre.", buscar())]));
  }

  function elegirCuales({carpeta, programas: hay}) {
    const cerrar = () => hallados.replaceChildren();
    if (!hay.length) return hallados.replaceChildren(bloque("Lo que encontré", [sinNada("buscar", "Ahí no hay programas para sumar", carpeta)]));
    const marcas = hay.map(x => el("input", {type: "checkbox", value: x.ruta, checked: true, onchange: () => contar()}));
    const sumar = boton("Sumar", async () => { if (await hacer("programas_sumar", {rutas: marcas.filter(m => m.checked).map(m => m.value)}) !== false) cerrar(); }, {icono: "mas"}, "boton fuerte");
    const todos = boton("", () => { const poner = !marcas.every(m => m.checked); for (const m of marcas) m.checked = poner; contar(); });
    const contar = () => {
      const n = marcas.filter(m => m.checked).length;
      sumar.lastChild.textContent = n ? `Sumar ${n}` : "Sumar";
      sumar.disabled = !n;
      todos.textContent = marcas.every(m => m.checked) ? "Ninguno" : "Todos";
    };
    contar();
    hallados.replaceChildren(bloque("Lo que encontré", [el("div.filas", {}, hay.map((x, i) => opcion(x.nombre, x.ruta, marcas[i]))), barra(sumar, boton("No, gracias", cerrar))], {detalle: carpeta, accion: hay.length > 3 && todos}));
    hallados.scrollIntoView({block: "nearest"});
  }

  caja.append(nota("Los que no están en el menú Inicio. Súmalos y pídemelos por su nombre."), hallados, suyos);
  ver();
  return {al: {ajustes: ver}};
}

function extensiones(caja, p) {
  const filas = el("div");
  const ver = async () => {
    const r = await intentar("extensiones");
    if (!r) return;
    filas.replaceChildren(...[
      ...r.extensiones.map(x => el("div.recuadro", {}, opcion(`${x.titulo} ${x.version}`, x.descripcion, interruptor(x.activa, async activa => !!await intentar("extension_activar", {nombre: x.nombre, activa}))),
        x.cambio && estado("atención", "Cambió desde que la aprobaste: por eso está apagada"), x.sitios.length > 0 && el("small", {}, `Se conecta con ${x.sitios.join(", ")}`),
        grupo("Qué hace exactamente", x.herramientas.map(h => el("div", {}, el("p", {}, h.descripcion), punteada(h.hace)))),
        x.resultado && lista(x.resultado.filas.map(f => fila([icono(f.bien ? "bien" : "cerrar"), el("span", {}, mayuscula(f.herramienta.replaceAll("_", " ")))], f.detalle))),
        barra(x.pruebas > 0 && boton("Probarla", async () => { if (await intentar("extension_probar", {nombre: x.nombre})) ver(); }), botonSeguro("Quitar", "¿Quitarla?", async () => { if (await intentar("extension_borrar", {nombre: x.nombre})) ver(); })))),
      ...r.problemas.map(x => nota(`${x.archivo}: ${frase(x.problema)}`)),
      r.ejemplos.length > 0 && bloque("Para empezar", hileras(r.ejemplos.map(x => hilera({titulo: x.titulo, detalle: x.descripcion}, boton("Instalar", async () => { if (await intentar("extension_instalar", {ejemplo: x.nombre})) ver(); })))))].filter(Boolean));
  };
  caja.append(bloque("Están en Habilidades", hileras([hilera({icono: "habilidades", titulo: "Skills", detalle: "Guías que me enseñan a hacer mejor algo.", alTocar: () => p.abrir("habilidades", "skills")}),
    hilera({icono: "enlace", titulo: "Conectores", detalle: "Para usar otros servicios, como Notion, GitHub o Canva.", alTocar: () => p.abrir("habilidades", "conectores")})])),
  bloque("Extensiones", [filas], {suelto: true, detalle: "No traen código: solo leen los sitios que declaran o encadenan acciones mías, y llegan apagadas.",
    accion: boton("Instalar una extensión", async () => { if (await intentar("extension_instalar")) ver(); }, {icono: "mas", title: "Desde un archivo"})}));
  ver();
  return {al: {extensiones: ver}};
}

function casa(caja, p, guardar) {
  caja.append(nota("Luces, enchufes, cerraduras y alarma, con Home Assistant. Su dirección va acá, y su clave, en el archivo de claves."),
    bloque("Home Assistant", [rotulado("Dirección de Home Assistant", campo(p.datos.ajustes.home_assistant_url, guardar("home_assistant_url"), {placeholder: "http://192.168.1.10:8123"})),
      barra(boton("Abrir el archivo de claves", () => intentar("abrir_claves"), {icono: "carpeta"}))]));
}

function claves(caja, p) {
  caja.append(bloque("", hileras([
    hilera({icono: "archivo", titulo: "Archivo de claves", detalle: "Las de servicios, como Claude, un buscador o Home Assistant. Yo no las muestro nunca.", alTocar: () => intentar("abrir_claves")}),
    hilera({icono: "permisos", titulo: "Mis contraseñas", detalle: "Las que puedo escribir por ti en un sitio o en un programa. Están en Permisos.", alTocar: () => p.abrir("permisos", "claves")})])),
    nota("Las claves de otras IA se ponen más fácil en Inteligencia."));
}

// ---------- Componentes y versión ----------

/** Lo que hace falta para crear imágenes y videos. Pesa mucho: se baja solo con ese clic, y el avance va en la tarjeta de arriba. */
function creador() {
  const caja = el("div.espera"), bajando = new Set();
  const CUALES = [["imagen", "ojear", "Crear y cambiar imágenes", "Instalar el creador de imágenes"], ["video", "lanzar", "Crear videos cortos", "Instalar el creador de videos"]];
  const ver = async () => {
    const r = await intentar("creador_ver");
    if (!r) return;
    caja.replaceChildren(hileras(CUALES.map(([id, icono, titulo, tarea]) => {
      const x = r.piezas.find(z => z.id === id) || {}, instalar = boton(bajando.has(tarea) ? "Instalando…" : `Instalar (${numero(r.gigas[id], 1)} GB)`, async () => {
        instalar.disabled = true;
        if (await intentar("creador_instalar", {para: id})) bajando.add(tarea);
        ver();
      }, {icono: "descargar", disabled: bajando.has(tarea)});
      return hilera({icono, titulo, detalle: [juntos(x.titulo, x.licencia && `licencia ${x.licencia}`, x.megas > 0 && `pesa ${peso(x.megas)}`), x.pagina && [" · ", enlace("su página", x.pagina)], x.detalle && [el("br"), x.detalle]]}, r.listo[id] ? estado("bien", "Listo") : instalar);
    })));
  };
  const alAvanzar = e => {
    if (!CUALES.some(([, , , t]) => t === e.titulo)) return;
    const antes = bajando.has(e.titulo), ahora = e.estado === "en curso";
    bajando[ahora ? "add" : "delete"](e.titulo);
    if (antes !== ahora || !ahora) ver();
  };
  return {caja, ver, alAvanzar};
}

function componentes(caja) {
  const piezas = el("div.espera"), revision = el("div.espera"), crear = creador();
  const ver = async () => {
    const [r, d] = await Promise.all([intentar("componentes"), intentar("diagnostico")]);
    if (r) piezas.replaceChildren(lista(r.piezas.map(x => fila([icono(x.estado === "listo" ? "bien" : "cerrar"), el("span", {}, x.titulo)], x.estado === "listo" ? x.detalle : `Falta. Son ${peso(x.megas)}`))));
    if (d) revision.replaceChildren(lista(d.filas.map(f => { const x = fila([icono(f.bien ? "bien" : f.bien === null ? "menos" : "ojo"), el("span", {}, f.titulo)], f.detalle); x.classList.toggle("ojo", f.bien === false); return x; })));
  };
  caja.append(nota("Si algo anda mal, este botón comprueba cada parte y vuelve a bajar la que falte o esté dañada."), barra(boton("Revisar y reparar", () => intentar("reparar"), {icono: "girar"}, "boton fuerte")),
    bloque("Crear imágenes y videos", [crear.caja], {detalle: "Se hacen en esta PC, gratis y en privado. Es una descarga grande: empieza solo si tocas Instalar."}),
    bloque("Partes", [piezas]), bloque("Revisión", [revision]));
  ver();
  crear.ver();
  return {al: {tarea: e => { crear.alAvanzar(e); if (e.estado !== "en curso") ver(); }}};
}

function actualizaciones(caja, p, guardar) {
  const {datos} = p, {ficha} = datos, guardadas = el("div");
  const dato = (que, cual) => el("div", {}, el("dt", {}, que), el("dd", {}, cual));
  caja.append(bloque("Tu versión", [el("div", {}, `ORION ${datos.version}`, el("small", {}, "Al actualizar, tus datos quedan como están.")), barra(boton("Buscar una versión nueva", buscarVersion, {icono: "girar"}, "boton fuerte"))]), guardadas,
    bloque("Esta PC", [el("dl.datos-pc", {}, dato("Procesador", ficha.cpu.replace(/ \d+-Core Processor/, "")), dato("Placa de video", ficha.gpu || "sin placa NVIDIA"), dato("Memoria", `${numero(ficha.ram)} GB`), dato("Windows", ficha.windows))]),
    bloque("Dónde busco", [opcion("Avisarme cuando salga una versión nueva", "Miro una vez por día y no mando ningún dato tuyo. Se instala solo si tocas Actualizar.", interruptor(datos.ajustes["avisos.versiones"], guardar("avisos.versiones"))),
      rotulado("Dirección de actualizaciones", campo(datos.ajustes.actualizaciones_url, guardar("actualizaciones_url"), {placeholder: "El GitHub de OpenOrion"}))]));
  intentar("versiones_guardadas").then(r => r?.versiones.length && guardadas.replaceChildren(bloque("Versiones anteriores", hileras(r.versiones.map(v => hilera({titulo: `Versión ${v.version}`, detalle: `Instalada: ${cuando(v.momento).toLowerCase()}`},
    botonSeguro("Volver a esta", "¿Seguro? Tus datos quedan", () => intentar("version_volver", {version: v.version}), "boton")))))));
}

async function buscarVersion() {
  const r = await intentar("actualizar_buscar");
  if (!r) return;
  if (!r.hay) return avisar(`Ya tienes la última versión, la ${r.actual}.`);
  ofrecerVersion(r);
}
