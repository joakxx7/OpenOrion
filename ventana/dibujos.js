// Los dibujos del círculo: líneas que los mismos puntos del orbe van a ocupar. Sumar uno es una entrada más en DIBUJOS:
// la placa no trabaja más por eso. Las medidas van de -1 a 1, con el cero en el centro y la y hacia arriba.

const RAD = Math.PI / 180;
const linea = (...p) => ({p});
const arco = (x, y, r, de, a, alto = r) => ({p: Array.from({length: 41}, (_, i) => { const g = (de + (a - de) * i / 40) * RAD; return [x + r * Math.cos(g), y + alto * Math.sin(g)]; })});
const caja = (a, b, c, d) => linea([a, b], [c, b], [c, d], [a, d], [a, b]);
const disco = (x, y, r) => ({p: Array.from({length: 121}, (_, i) => { const g = i / 120 * 7 * 2 * Math.PI, s = r * Math.sqrt(i / 120); return [x + s * Math.cos(g), y + s * Math.sin(g)]; })});
const gira = (...t) => t.flat().map(x => ({...x, gira: 1}));
const rayos = (cuantos, de, a) => Array.from({length: cuantos}, (_, i) => { const g = i / cuantos * 2 * Math.PI; return linea([de * Math.cos(g), de * Math.sin(g)], [a * Math.cos(g), a * Math.sin(g)]); });
const punta = (r, grados, para = 1) => { const g = grados * RAD, x = r * Math.cos(g), y = r * Math.sin(g), t = g + para * Math.PI / 2, s = .17;  // la flecha en la punta de un arco
  return linea([x - s * Math.cos(t - .6), y - s * Math.sin(t - .6)], [x, y], [x - s * Math.cos(t + .6), y - s * Math.sin(t + .6)]); };
const estrella = (puntas, r, hueco, giro = 90) => linea(...Array.from({length: puntas * 2 + 1}, (_, i) => { const g = (giro + i * 180 / puntas) * RAD, s = i % 2 ? hueco : r; return [s * Math.cos(g), s * Math.sin(g)]; }));
const engranaje = dientes => linea(...Array.from({length: dientes * 4 + 1}, (_, i) => { const g = (i + .5) / dientes / 4 * 2 * Math.PI, s = i % 4 < 2 ? .68 : .52; return [s * Math.cos(g), s * Math.sin(g)]; }));
const BORDE = {...arco(0, 0, 1.02, 0, 360), tenue: 1};

const ROJO = [1, .42, .38], CLARO = [1, .60, .54], NARANJA = [1, .52, .34], ROSA = [1, .46, .56], AMBAR = [1, .78, .28], APAGADO = [.82, .46, .46];
const dibujo = (color, trazos, vueltas = 0, borde = true) => ({forma: "dibujo", color, otro: color === AMBAR ? [1, .46, .12] : [color[0] * .92, color[1] * .22, color[2] * .34], giro: 0, brillo: 1.25, red: 0, pulso: .3, vueltas,
  trazos: borde ? [BORDE, ...trazos] : trazos});

export const DIBUJOS = {
  despierta: dibujo(CLARO, [disco(0, 0, .24), ...gira(rayos(16, .38, .86))], .5),
  contesta: dibujo(ROJO, [disco(-.42, 0, .13), disco(0, 0, .13), disco(.42, 0, .13)]),
  pregunta: dibujo(AMBAR, [arco(0, .26, .28, 180, -50), linea([.18, .045], [0, -.10], [0, -.26]), disco(0, -.48, .07)]),
  logro: dibujo(CLARO, [linea([-.42, 0], [-.12, -.32], [.46, .36]), ...gira(rayos(14, .80, .95))], .4),
  cancela: dibujo(APAGADO, [linea([-.36, .36], [.36, -.36]), linea([-.36, -.36], [.36, .36])]),
  pausado: dibujo(APAGADO, [caja(-.32, -.42, -.10, .42), caja(.10, -.42, .32, .42)]),
  privado: dibujo(ROSA, [caja(-.42, -.55, .42, .10), arco(0, .10, .28, 0, 180, .40), disco(0, -.16, .08), linea([0, -.22], [0, -.40])]),
  silencio: dibujo(APAGADO, [arco(0, .26, .18, 0, 180), arco(0, -.02, .18, 180, 360), linea([-.18, .26], [-.18, -.02]), linea([.18, .26], [.18, -.02]), arco(0, -.02, .34, 200, 340), linea([0, -.36], [0, -.58]), linea([-.18, -.58], [.18, -.58]), linea([-.62, .62], [.62, -.62])]),
  rutina: dibujo(NARANJA, [...rayos(12, .82, .93), linea([0, 0], [.36, .14]), ...gira(linea([0, 0], [0, .66]))], -1.4),
  vigila: dibujo(ROSA, [arco(0, -.42, .75, 35, 145), arco(0, .42, .75, 215, 325), arco(0, 0, .22, 0, 360), disco(0, 0, .09)]),
  clima: dibujo(CLARO, [arco(-.34, .10, .24, 80, 270), arco(-.04, .24, .31, 12, 160), arco(.34, .10, .24, -90, 72), linea([-.34, -.14], [.34, -.14]), ...[-.30, 0, .30].map(x => linea([x + .05, -.27], [x - .05, -.54]))]),
  video: dibujo(ROJO, [linea([-.26, .44], [.50, 0], [-.26, -.44], [-.26, .44]), linea([-.14, .22], [.24, 0], [-.14, -.22], [-.14, .22])]),
  volumen: dibujo(ROSA, [linea([-.54, .16], [-.32, .16], [-.04, .42], [-.04, -.42], [-.32, -.16], [-.54, -.16], [-.54, .16]), arco(-.04, 0, .30, -45, 45), arco(-.04, 0, .50, -45, 45), arco(-.04, 0, .70, -40, 40)]),
  escribe: dibujo(CLARO, [...[[.30, 5], [.06, 5]].flatMap(([y, n]) => Array.from({length: n}, (_, i) => caja(-.60 + i * .25, y - .09, -.42 + i * .25, y + .09))), caja(-.36, -.30, .36, -.14)]),
  copia: dibujo(ROJO, [caja(-.45, -.22, .18, .55), linea([-.18, -.22], [-.18, -.55], [.45, -.55], [.45, .22], [.18, .22])]),
  acomoda: dibujo(NARANJA, [caja(-.62, .06, -.06, .50), caja(.06, .06, .62, .50), caja(-.62, -.50, -.06, -.06), caja(.06, -.50, .62, -.06)]),
  resume: dibujo(CLARO, [[.50, .56], [.28, .42], [.06, .28], [-.16, .15]].map(([y, x]) => linea([-x, y], [x, y])).concat(disco(0, -.46, .10))),
  convierte: dibujo(NARANJA, gira(arco(0, 0, .56, 20, 155), punta(.56, 155), arco(0, 0, .56, 200, 335), punta(.56, 335)), .9),
  descomprime: dibujo(ROJO, [caja(-.18, -.18, .18, .18), ...[[1, 1], [-1, 1], [-1, -1], [1, -1]].flatMap(([x, y]) => [linea([.28 * x, .28 * y], [.60 * x, .60 * y]), linea([.60 * x, .38 * y], [.60 * x, .60 * y], [.38 * x, .60 * y])])]),
  grafica: dibujo(ROJO, [linea([-.54, .54], [-.54, -.46], [.60, -.46]), caja(-.38, -.46, -.16, -.10), caja(-.04, -.46, .18, .16), caja(.30, -.46, .52, .44)]),
  consola: dibujo(NARANJA, [linea([-.52, .34], [-.16, 0], [-.52, -.34]), linea([.02, -.34], [.50, -.34])]),
  ajusta: dibujo(ROJO, [...gira(engranaje(9)), arco(0, 0, .24, 0, 360)], .5),
  energia: dibujo(CLARO, [arco(0, -.04, .54, 122, 418), linea([0, .70], [0, .10])]),
  respalda: dibujo(ROSA, [...[.44, .02, -.40].map(y => arco(0, y, .50, 0, 360, .16)), linea([-.50, .44], [-.50, -.40]), linea([.50, .44], [.50, -.40])]),
  deshace: dibujo(APAGADO, gira(arco(0, 0, .52, -70, 200), punta(.52, 200)), 1.1),
  casa: dibujo(NARANJA, [linea([-.60, .02], [0, .56], [.60, .02]), linea([-.42, .16], [-.42, -.48], [.42, -.48], [.42, .16]), caja(-.11, -.48, .11, -.12)]),
  consulta: dibujo(ROSA, [disco(-.54, 0, .20), disco(.54, 0, .20), arco(0, -.20, .56, 38, 142), arco(0, .20, .56, 218, 322)]),
  modelo: dibujo(CLARO, [caja(-.38, -.38, .38, .38), caja(-.17, -.17, .17, .17), ...[-.24, 0, .24].flatMap(x => [linea([x, .38], [x, .60]), linea([x, -.38], [x, -.60]), linea([.38, x], [.60, x]), linea([-.38, x], [-.60, x])])]),
  skill: dibujo(NARANJA, gira(estrella(5, .66, .28)), .35),
};

/** Reparte esa cantidad de puntos por las líneas: {x, y, por dónde va del trazo, si gira o es tenue}. */
export function repartir(trazos, cuantos) {
  const tramos = [];
  let total = 0;
  for (const t of trazos) {
    const largos = t.p.slice(1).map((b, i) => Math.hypot(b[0] - t.p[i][0], b[1] - t.p[i][1])), suma = largos.reduce((a, b) => a + b, 0);
    let va = 0;
    largos.forEach((largo, i) => { tramos.push({de: t.p[i], a: t.p[i + 1], desde: total + va, largo, antes: va / suma, parte: largo / suma, como: t.tenue ? -1 : t.gira || 0}); va += largo; });
    total += suma;
  }
  const salen = new Float32Array(cuantos * 4);
  for (let i = 0; i < cuantos; i++) {
    const donde = (i * .61803399 % 1) * total;
    let bajo = 0, alto = tramos.length - 1;
    while (bajo < alto) { const medio = (bajo + alto + 1) >> 1; if (tramos[medio].desde <= donde) bajo = medio; else alto = medio - 1; }
    const t = tramos[bajo], k = t.largo ? Math.min(1, (donde - t.desde) / t.largo) : 0;
    salen.set([t.de[0] + (t.a[0] - t.de[0]) * k, t.de[1] + (t.a[1] - t.de[1]) * k, t.antes + t.parte * k, t.como], i * 4);
  }
  return salen;
}
