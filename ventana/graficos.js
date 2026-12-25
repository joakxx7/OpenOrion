// Los medidores y gráficos de los paneles. Cada uno tiene un solo eje, y lo que se ve también se puede leer.

import {el, numero} from "./nucleo.js";

const SVG = "http://www.w3.org/2000/svg";
const redondo = x => [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 5000].find(n => n >= x) || x;

/** Una barra con su valor. Si queda poco margen cambia de color, y además lo dice. */
export function medidor(titulo) {
  const valor = el("b"), relleno = el("i"), nota = el("small");
  const barra = el("div.barra", {role: "meter", "aria-label": titulo, "aria-valuemin": "0", "aria-valuemax": "100"}, relleno);
  const nodo = el("div.medidor", {}, el("div.renglon", {}, el("span", {}, titulo), valor), barra, nota);
  return {nodo, poner(porciento, texto, detalle = "") {
    const cuanto = Math.max(0, Math.min(100, porciento ?? 0));
    nodo.dataset.nivel = cuanto >= 95 ? "mal" : cuanto >= 85 ? "ojo" : "";
    relleno.style.setProperty("--cuanto", cuanto / 100);
    barra.setAttribute("aria-valuenow", Math.round(cuanto));
    valor.textContent = texto;
    nota.textContent = [cuanto >= 95 ? "Casi al límite" : cuanto >= 85 ? "Queda poco margen" : "", detalle].filter(Boolean).join(" · ");
  }};
}

/** Con el puntero o las flechas se elige un punto del gráfico. donde(0 a 1) dice cuál es, y elegir(null) lo suelta. */
function senalable(plano, donde, elegir, actual) {
  plano.addEventListener("pointermove", e => {
    const caja = plano.getBoundingClientRect();
    elegir(donde((e.clientX - caja.left) / caja.width));
  });
  plano.addEventListener("pointerleave", () => elegir(null));
  plano.addEventListener("blur", () => elegir(null));
  plano.addEventListener("keydown", e => {
    const paso = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (paso) { e.preventDefault(); elegir(actual(paso)); }
  });
}

const leyenda = nombres => el("div.leyenda", {}, nombres.map((n, i) => el("span", {}, el(`i.s${i + 1}`), n)));

// ---------- Líneas: lo que está pasando ----------

const MUESTRAS = 60;

/** Los últimos dos minutos, en una o dos líneas. series: nombres. Sin maximo, la escala se acomoda sola. */
export function grafico(titulo, series, unidad, maximo) {
  const datos = [], svg = document.createElementNS(SVG, "svg"), lineas = [], areas = [];
  svg.setAttribute("viewBox", "0 0 100 100");
  svg.setAttribute("preserveAspectRatio", "none");
  const forma = clase => { const p = document.createElementNS(SVG, "path"); p.setAttribute("class", clase); svg.append(p); return p; };
  if (series.length === 1) areas.push(forma("area s1"));
  series.forEach((_, i) => lineas.push(forma(`linea s${i + 1}`)));
  const puntas = series.map((_, i) => el(`i.punta.s${i + 1}`)), tope = el("small.tope"), guia = el("i.guia"), globo = el("div.globo");
  const plano = el("div.plano", {tabindex: "0", role: "img"}, svg, puntas, guia, globo, tope);
  const nodo = el("div.grafico", {}, series.length > 1 && leyenda(series), plano);
  let escala = maximo || 1, elegida = null;
  const x = i => (MUESTRAS - datos.length + i) / (MUESTRAS - 1) * 100, y = v => 100 - Math.min(v / escala, 1) * 100;
  const valor = v => `${numero(v, 2)} ${unidad}`;

  function dibujar() {
    if (!maximo) escala = redondo(Math.max(.5, ...datos.flat()));
    tope.textContent = `${numero(escala)} ${unidad}`;
    series.forEach((_, s) => {
      const camino = datos.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(2)} ${y(d[s]).toFixed(2)}`).join("");
      lineas[s].setAttribute("d", camino);
      areas[s]?.setAttribute("d", `${camino}L100 100L${x(0).toFixed(2)} 100Z`);
      puntas[s].style.setProperty("--y", y(datos.at(-1)[s]) / 100);
    });
    plano.setAttribute("aria-label", `${titulo}, últimos dos minutos. Ahora: ${series.map((s, i) => `${s} ${valor(datos.at(-1)[i])}`).join(", ")}`);
    senalar();
  }

  function senalar() {
    const d = elegida == null ? null : datos[elegida];
    plano.classList.toggle("mira", Boolean(d));
    if (!d) return;
    plano.style.setProperty("--x", x(elegida) / 100);
    const hace = (datos.length - 1 - elegida) * 2;
    globo.replaceChildren(el("small", {}, hace ? `Hace ${hace} s` : "Ahora"), ...series.map((s, i) =>
      el("span", {}, el(`i.s${i + 1}`), el("b", {}, valor(d[i])), series.length > 1 && ` ${s.toLowerCase()}`)));
  }
  senalable(plano, parte => Math.round(parte * (MUESTRAS - 1)) - (MUESTRAS - datos.length),
    i => { elegida = i == null ? null : Math.max(0, Math.min(datos.length - 1, i)); senalar(); }, paso => (elegida ?? datos.length) + paso);
  return {nodo, agregar(...valores) {
    datos.push(valores.map(v => v ?? 0));
    if (datos.length > MUESTRAS) datos.shift();
    dibujar();
  }};
}

// ---------- Columnas y barras: lo que ya pasó ----------

/** Una columna por día. filas: [{dia, corto, valores}]; nombres: qué es cada parte, de abajo hacia arriba; decir: cómo se lee un valor. */
export function columnas(titulo, filas, nombres, decir = v => numero(v)) {
  const suma = f => f.valores.reduce((a, b) => a + b, 0), escala = redondo(Math.max(1, ...filas.map(suma)));
  const dibujos = filas.map(f => el("div.columna", {}, f.valores.map((v, i) => {
    if (!v) return null;
    const parte = el(`i.s${i + 1}`);
    parte.style.setProperty("--alto", v / escala);
    return parte;
  }).reverse()));
  const globo = el("div.globo");
  const plano = el("div.plano.de-columnas", {tabindex: "0", role: "img",
    "aria-label": `${titulo}: ${nombres.map((n, i) => `${decir(filas.reduce((a, f) => a + f.valores[i], 0))} ${n.toLowerCase()}`).join(" y ")}`}, dibujos, globo, el("small.tope", {}, decir(escala)));
  let elegida = null;
  const elegir = i => {
    if (elegida != null) dibujos[elegida].classList.remove("elegida");
    elegida = i == null ? null : Math.max(0, Math.min(filas.length - 1, i));
    plano.classList.toggle("mira", elegida != null);
    if (elegida == null) return;
    const f = filas[elegida];
    dibujos[elegida].classList.add("elegida");
    plano.style.setProperty("--x", (elegida + .5) / filas.length);
    globo.replaceChildren(el("small", {}, f.dia), ...nombres.map((n, n_) => el("span", {}, el(`i.s${n_ + 1}`), el("b", {}, decir(f.valores[n_])), ` ${n.toLowerCase()}`)));
  };
  senalable(plano, parte => Math.floor(parte * filas.length), elegir, paso => (elegida ?? (paso > 0 ? -1 : filas.length)) + paso);
  return el("div.grafico", {}, nombres.length > 1 && leyenda(nombres), plano,
    el("div.eje", {}, [0, Math.floor((filas.length - 1) / 2), filas.length - 1].map(i => el("small", {}, filas[i].corto))));
}

/** Barras acostadas, todas de la misma medida. filas: [{nombre, valor, texto, nota}]. */
export function barras(filas) {
  const mayor = Math.max(1e-9, ...filas.map(f => f.valor));
  return el("ul.barras", {}, filas.map(f => {
    const i = el("i");
    i.style.setProperty("--cuanto", f.valor / mayor);
    return el("li", {title: f.nota}, el("span", {}, f.nombre), el("div.tira", {}, i), el("b", {}, f.texto));
  }));
}

/** Los números que se miran primero. filas: [{titulo, valor, detalle}]. */
export const cifras = filas => el("div.cifras", {}, filas.map(f => el("div.tarjeta", {}, el("h3", {}, f.titulo), el("b.cifra", {}, f.valor), el("small", {}, f.detalle))));
