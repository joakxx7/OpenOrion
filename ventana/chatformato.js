// De lo que escribe ORION a lo que se lee: párrafos, títulos, listas, tablas, citas, enlaces y bloques de código.
// El texto entra siempre como texto. Si llega a medias (una tabla sin terminar, un bloque sin cerrar) se muestra igual, y se completa cuando llega el resto.

import {avisar, boton, el, emitir, icono, intentar, numero} from "./nucleo.js";
import {colorear, lenguaje} from "./chatcolor.js";
import "./chaticonos.js";

const CERCA = /^(\s*)(`{3,}|~{3,})\s*([^`]*)$/, MARCA = /^(\s*)([-*•]|\d{1,3}[.)])\s+(.*)/, TITULO = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/, CITA = /^\s*>\s?/;
const RAYA = /^\s*([-*_])(?:\s*\1){2,}\s*$/, BAJO_TABLA = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$/;
const sangria = l => l.match(/^\s*/)[0].replaceAll("\t", "    ").length;

// ---------- Separar en bloques ----------

const esTabla = (l, i) => l[i].includes("|") && Boolean(l[i + 1]?.includes("|")) && BAJO_TABLA.test(l[i + 1]);
const empiezaOtro = (l, i) => CERCA.test(l[i]) || TITULO.test(l[i]) || CITA.test(l[i]) || RAYA.test(l[i]) || MARCA.test(l[i]) || esTabla(l, i);
const celdas = l => l.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(x => x.trim().replaceAll("\\|", "|"));

function bloques(texto) {
  const l = texto.replace(/\r\n?/g, "\n").split("\n"), salida = [];
  let i = 0;
  while (i < l.length) {
    if (!l[i].trim()) { i++; continue; }
    const desde = i;
    let b, m;
    if ((m = l[i].match(CERCA))) {
      const cierre = new RegExp(`^\\s*${m[2][0]}{${m[2].length},}\\s*$`), dentro = [], corre = m[1].length;
      for (i++; i < l.length && !cierre.test(l[i]); i++) dentro.push(l[i].slice(Math.min(corre, l[i].match(/^\s*/)[0].length)));
      const abierto = i++ >= l.length;
      if (abierto && /^\s*[`~]{1,2}$/.test(dentro.at(-1) || "")) dentro.pop();  // el cierre, que está llegando
      b = {tipo: "codigo", info: m[3].trim(), texto: dentro.join("\n"), abierto};
    } else if (RAYA.test(l[i])) {
      b = {tipo: "raya"};
      i++;
    } else if ((m = l[i].match(TITULO))) {
      b = {tipo: "titulo", nivel: m[1].length, texto: m[2]};
      i++;
    } else if (esTabla(l, i)) {
      const lados = celdas(l[i + 1]).map(x => x.endsWith(":") ? x.startsWith(":") ? "centro" : "fin" : ""), filas = [];
      b = {tipo: "tabla", titulos: celdas(l[i]), lados, filas};
      for (i += 2; i < l.length && l[i].includes("|"); i++) filas.push(celdas(l[i]));
    } else if (CITA.test(l[i])) {
      const dentro = [];
      for (; i < l.length && CITA.test(l[i]); i++) dentro.push(l[i].replace(CITA, ""));
      b = {tipo: "cita", texto: dentro.join("\n")};
    } else if (MARCA.test(l[i])) {
      const puntos = [];
      for (; i < l.length; i++) {
        if (!l[i].trim()) {  // un renglón en blanco no corta la lista si después sigue
          let n = i + 1;
          while (n < l.length && !l[n].trim()) n++;
          if (n >= l.length || !(MARCA.test(l[n]) || sangria(l[n]) > 1 && !CERCA.test(l[n]))) break;
        } else if ((m = l[i].match(MARCA)) && !RAYA.test(l[i])) puntos.push({corre: sangria(l[i]), n: parseInt(m[2]), partes: [m[3]]});
        else if (sangria(l[i]) > 1 && !CERCA.test(l[i])) puntos.at(-1).partes.push(l[i].trim());
        else break;
      }
      b = {tipo: "lista", puntos};
    } else {
      const partes = [];
      do partes.push(l[i++]); while (i < l.length && l[i].trim() && !empiezaOtro(l, i));
      b = {tipo: "parrafo", partes};
    }
    b.fuente = l.slice(desde, i).join("\n");
    salida.push(b);
  }
  return salida;
}

// ---------- Dibujar cada uno ----------

const conCortes = partes => partes.flatMap((p, n) => [...(n ? [el("br")] : []), ...conEnfasis(p)]);

function lista(puntos) {
  const salida = [], base = puntos[0].corre;
  let actual = null;
  for (let i = 0; i < puntos.length; i++) {
    const p = puntos[i];
    if (actual && p.corre > base + 1) {  // adentro del punto anterior
      let hasta = i;
      while (hasta < puntos.length && puntos[hasta].corre > base + 1) hasta++;
      actual.nodo.lastChild.append(...lista(puntos.slice(i, hasta)));
      i = hasta - 1;
      continue;
    }
    const numerada = !Number.isNaN(p.n);
    if (actual?.numerada !== numerada) {
      actual = {numerada, nodo: el(numerada ? "ol.con-numeros" : "ul.con-puntos", numerada && p.n !== 1 ? {start: p.n} : {})};
      salida.push(actual.nodo);
    }
    const [primera, ...resto] = p.partes, casilla = primera.match(/^\[([ xX])\]\s+(.*)/);
    actual.nodo.append(el("li", {}, conCortes(casilla ? [`${casilla[1] === " " ? "☐" : "☑"} ${casilla[2]}`, ...resto] : p.partes)));
  }
  return salida;
}

const conLado = (que, b, i) => que + (b.lados[i] ? "." + b.lados[i] : "");
const DIBUJAR = {
  codigo: b => cuadroCodigo(b),
  raya: () => el("hr"),
  titulo: b => el("p.titulo-texto.nivel-" + Math.min(b.nivel, 4), {role: "heading", "aria-level": Math.min(b.nivel + 2, 6)}, conEnfasis(b.texto)),
  cita: b => el("blockquote", {}, conFormato(b.texto)),
  lista: b => { const partes = lista(b.puntos); return partes.length === 1 ? partes[0] : el("div.listas", {}, partes); },
  parrafo: b => el("p", {}, conCortes(b.partes)),
  tabla: b => el("div.con-tabla", {tabindex: "0", role: "region", "aria-label": "Tabla"}, el("table", {}, el("thead", {}, el("tr", {}, b.titulos.map((t, i) => el(conLado("th", b, i), {scope: "col"}, conEnfasis(t))))),
    el("tbody", {}, b.filas.map(f => el("tr", {}, b.titulos.map((_, i) => el(conLado("td", b, i), {}, conEnfasis(f[i] || ""))))))))};

/** Los elementos de un texto con formato. */
export function conFormato(texto) {
  return bloques(texto).map(b => DIBUJAR[b.tipo](b));
}

/** Lo mismo, adentro de una caja que va creciendo: solo se vuelve a dibujar lo que cambió, así no se pierde lo que estabas seleccionando ni tocando. */
export function ponerFormato(caja, texto) {
  const antes = caja.bloques || [], ahora = bloques(texto);
  ahora.forEach((b, i) => {
    const viejo = antes[i], nodo = caja.children[i];
    if (viejo && nodo && viejo.tipo === b.tipo && viejo.fuente === b.fuente && viejo.abierto === b.abierto) return;
    if (viejo && nodo?.poner && b.tipo === "codigo" && viejo.info === b.info) return nodo.poner(b);
    const nuevo = DIBUJAR[b.tipo](b);
    if (nodo) nodo.replaceWith(nuevo); else caja.append(nuevo);
  });
  while (caja.children.length > ahora.length) caja.lastElementChild.remove();
  caja.bloques = ahora;
}

// ---------- Adentro de un renglón ----------

const ENFASIS = new RegExp([
  /(?<cerca>`+)(?!`)(?<codigo>.*?[^`])\k<cerca>(?!`)/, /\*\*(?=\S)(?<fuerte>.+?)\*\*(?!\*)/, /~~(?=\S)(?<tachado>.+?)~~/, /\[(?<dicho>[^\]]+)\]\(\s*<?(?<adonde>https?:\/\/[^\s)>]+)>?[^)]*\)/,
  /(?<url>https?:\/\/[^\s<>"'`]+)/, /(?<![\w*])\*(?=[^\s*])(?<curva>[^*]*[^\s*])\*(?![\w*])/, /(?<![\w_])_(?=[^\s_])(?<curva2>[^_]*[^\s_])_(?![\w_])/].map(x => x.source).join("|"), "g");
const RUTA = /^[A-Za-z]:\\(?:[^<>:"|?*\\/\n]+\\)*[^<>:"|?*\\/\n]+\.\w{1,8}$/;
const corta = u => { const t = u.replace(/^https?:\/\/(?:www\.)?/, "").replace(/\/$/, ""); return t.length > 60 ? t.slice(0, 58) + "…" : t; };
const enlace = (que, url) => el("button.enlace", {type: "button", title: url, onclick: () => intentar("enlace", {url})}, que);

function conEnfasis(linea) {
  const salida = [];
  let ultimo = 0;
  for (const m of linea.matchAll(ENFASIS)) {
    if (m.index > ultimo) salida.push(linea.slice(ultimo, m.index));
    ultimo = m.index + m[0].length;
    const g = m.groups;
    if (g.codigo !== undefined) {
      const code = el("code", {}, g.codigo.length > 2 ? g.codigo.replace(/^ (.*) $/, "$1") : g.codigo);
      salida.push(RUTA.test(g.codigo) ? el("button.ruta", {type: "button", title: "Abrir al costado", onclick: () => verAlLado({ruta: g.codigo})}, code) : code);
    } else if (g.fuerte !== undefined) salida.push(el("strong", {}, conEnfasis(g.fuerte)));
    else if (g.tachado !== undefined) salida.push(el("s", {}, conEnfasis(g.tachado)));
    else if (g.adonde) salida.push(enlace(g.dicho.replaceAll("**", ""), g.adonde));
    else if (g.url) {
      const sobra = g.url.match(g.url.includes("(") ? /[.,;:!?*]+$/ : /[.,;:!?*)\]]+$/)?.[0] || "", url = g.url.slice(0, g.url.length - sobra.length);
      salida.push(enlace(corta(url), url), ...(sobra ? [sobra] : []));
    } else salida.push(el("em", {}, conEnfasis(g.curva ?? g.curva2)));
  }
  if (ultimo < linea.length) salida.push(linea.slice(ultimo));
  return salida;
}

// ---------- Un bloque de código ----------

/** Abre algo en el panel de al lado del chat: {ruta} o {codigo, nombre, lenguaje}. */
export const verAlLado = que => emitir({tipo: "ver_al_lado", que});

/** Copia y lo dice en el mismo botón. */
export async function copiar(texto, b) {
  try {
    await navigator.clipboard.writeText(texto);
  } catch {
    const t = el("textarea.oculto", {value: texto, readonly: true});  // si la ventana no tiene el foco, Windows no deja con lo anterior
    document.body.append(t);
    t.select();
    const pudo = document.execCommand("copy");
    t.remove();
    if (!pudo) return avisar("No pude copiarlo. Selecciónalo y usa Ctrl C.", "error");
  }
  if (!b) return;
  b.deAntes ??= [...b.childNodes];
  clearTimeout(b.espera);
  b.replaceChildren(icono("bien"), ...(b.deAntes.length > 1 ? ["Copiado"] : []));
  b.classList.add("ya-esta");
  b.espera = setTimeout(() => { b.replaceChildren(...b.deAntes); b.deAntes = null; b.classList.remove("ya-esta"); }, 1600);
}

/** De «python gastos.py», «js title="x.js"» o «gastos.py» a qué lenguaje es y cómo se llama el archivo. */
function deQue({info, texto}) {
  const [primera = "", ...resto] = info.replace(/[{}]/g, " ").replace(/^\s*\./, "").trim().split(/[\s:,]+/);
  const dicho = resto.join(" ").match(/([\p{L}\w\-./\\]*[\p{L}\w\-]\.\w{1,8})/u)?.[1] || (/^[^.]+\.\w{1,8}$/.test(primera) && primera) ||
    texto.slice(0, 200).split("\n")[0].match(/^\s*(?:#|\/\/|--|<!--|\/\*|::|;)\s*(?:archivo:?\s*)?([\p{L}\w\-./\\]*[\p{L}\w\-]\.\w{1,8})\s*(?:-->|\*\/)?\s*$/iu)?.[1] || "";
  const archivo = dicho.split(/[\\/]/).pop(), x = lenguaje(primera.includes(".") && archivo ? archivo : primera || archivo);
  return {...x, archivo: archivo || `codigo.${x.extension}`, nombrado: archivo};
}

function cuadroCodigo(b) {
  let actual = {texto: ""}, que, guardado = null;
  const code = el("code"), pre = el("pre", {tabindex: "0"}, code), titulo = el("span.que-codigo"), pie = el("div.pie-codigo");
  const uno = (texto, dibujo, accion) => boton(texto, accion, {icono: dibujo, title: texto}, "chico");
  const botones = [uno("Copiar", "copiar", e => copiar(actual.texto, e.currentTarget)), uno("Guardar", "guardar", () => guardado ? contar() : formulario()),
    uno("Abrir al costado", "al-lado", () => verAlLado(guardado ? {ruta: guardado.ruta} : {codigo: actual.texto, nombre: que.archivo, lenguaje: que.id || que.archivo}))];
  const caja = el("figure.codigo", {}, el("figcaption", {}, titulo, el("span.botones-codigo", {}, botones)), pre, pie);

  function formulario() {
    const nombre = el("input", {value: que.archivo, "aria-label": "Nombre del archivo", maxlength: "100", spellcheck: "false"});
    pie.replaceChildren(el("form", {onsubmit: async e => {
      e.preventDefault();
      if (!nombre.value.trim()) return nombre.focus();
      const r = await intentar("visor_nuevo", {nombre: nombre.value.trim(), texto: actual.texto});
      if (!r) return;
      guardado = r;
      contar();
    }}, nombre, el("button.boton.fuerte", {}, "Guardar"), boton("Cancelar", () => pie.replaceChildren())), el("small", {}, "Va a Documentos, en la carpeta ORION. Si ya hay uno con ese nombre, no lo piso."));
    nombre.focus();
    nombre.setSelectionRange(0, nombre.value.lastIndexOf(".") > 0 ? nombre.value.lastIndexOf(".") : nombre.value.length);
  }
  function contar() {
    pie.replaceChildren(el("span.guardado", {role: "status"}, icono("bien"), `Guardado como ${guardado.nombre}`), boton("Abrir", () => verAlLado({ruta: guardado.ruta}), {}, "enlace"),
      boton("Mostrar en su carpeta", () => intentar("mostrar_archivo", {ruta: guardado.ruta}), {}, "enlace"));
  }

  caja.poner = nuevo => {
    if (nuevo.texto !== actual.texto) guardado = null;
    const abajo = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 40, renglones = nuevo.texto ? nuevo.texto.split("\n").length : 0;
    actual = nuevo;
    que = deQue(nuevo);
    titulo.replaceChildren(el("b", {}, que.nombrado || que.nombre), el("small", {}, [que.nombrado && que.nombre, nuevo.abierto ? "escribiendo…" : renglones > 1 && `${numero(renglones)} líneas`].filter(Boolean).join(" · ")));
    code.replaceChildren(...colorear(nuevo.texto, que.familia));
    pre.setAttribute("aria-label", `Código en ${que.nombre}`);
    caja.classList.toggle("escribiendo", nuevo.abierto);
    for (const x of botones) x.disabled = nuevo.abierto;
    if (nuevo.abierto && abajo) pre.scrollTop = pre.scrollHeight;
  };
  caja.poner(b);
  return caja;
}
