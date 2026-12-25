// Las formas que puede tomar la bolita. Cada una es a qué distancia del centro queda el borde en cada dirección: así se
// pasa de cualquiera a cualquier otra sin cortes.

export const LADOS = 144;
const VUELTA = 2 * Math.PI, ANGULOS = Array.from({length: LADOS}, (_, i) => i / LADOS * VUELTA);

/** Dónde corta el contorno un rayo que sale del centro en esa dirección. */
function hastaElBorde(puntos, a) {
  const dx = Math.cos(a), dy = Math.sin(a);
  let lejos = 0;
  puntos.forEach(([x1, y1], i) => {
    const [x2, y2] = puntos[(i + 1) % puntos.length], ex = x2 - x1, ey = y2 - y1, d = dx * ey - dy * ex;
    if (Math.abs(d) < 1e-9) return;
    const t = (x1 * ey - y1 * ex) / d, s = (x1 * dy - y1 * dx) / d;
    if (t > lejos && s >= -1e-9 && s <= 1 + 1e-9) lejos = t;
  });
  return lejos;
}

/** Con las puntas redondeadas y el mismo tamaño que el círculo. */
function pareja(radios, vueltas = 2) {
  for (; vueltas > 0; vueltas--) radios = radios.map((v, i) => (radios.at(i - 1) + 2 * v + radios[(i + 1) % LADOS]) / 4);
  const medio = Math.sqrt(radios.reduce((n, v) => n + v * v, 0) / LADOS), alto = Math.max(...radios) / medio;
  return radios.map(v => v / medio * Math.min(1, 1.3 / alto));
}

const poligono = (puntos, vueltas) => pareja(ANGULOS.map(a => hastaElBorde(puntos, a)), vueltas);
const regular = (n, giro = -VUELTA / 4) => Array.from({length: n}, (_, i) => [Math.cos(giro + i / n * VUELTA), Math.sin(giro + i / n * VUELTA)]);
const globos = circulos => pareja(ANGULOS.map(a => Math.max(...circulos.map(([x, y, r]) => { const b = x * Math.cos(a) + y * Math.sin(a), c = r * r - x * x - y * y + b * b; return c < 0 ? 0 : b + Math.sqrt(c); }))), 1);
const desdeArriba = a => Math.abs(Math.atan2(Math.sin(a + VUELTA / 4), Math.cos(a + VUELTA / 4)));

/** Cómo se llama y su contorno. */
export const FORMAS_DE_LA_BOLITA = {
  circulo: ["Esfera", ANGULOS.map(() => 1)],
  gota: ["Gota", pareja(ANGULOS.map(a => .86 + .56 * Math.exp(-desdeArriba(a) * 2.5)), 1)],
  estrella: ["Estrella", poligono(regular(10).map(([x, y], i) => i % 2 ? [x * .56, y * .56] : [x, y]), 5)],
  corazon: ["Corazón", poligono(Array.from({length: 90}, (_, i) => { const t = i / 90 * VUELTA; return [16 * Math.sin(t) ** 3, -(13 * Math.cos(t) - 5 * Math.cos(2 * t) - 2 * Math.cos(3 * t) - Math.cos(4 * t)) - 1]; }), 1)],
  flor: ["Flor", pareja(ANGULOS.map(a => 1 + .15 * Math.cos(6 * a)), 0)],
  nube: ["Nube", globos([[-.52, .16, .46], [.52, .16, .46], [-.12, -.22, .6], [.3, -.1, .48], [0, .22, .5]])],
  hexagono: ["Hexágono", poligono(regular(6), 5)],
  cuadrado: ["Cubo", poligono(regular(4, -VUELTA / 8), 9)],
  diamante: ["Diamante", poligono([[0, -1.1], [.92, 0], [0, 1.1], [-.92, 0]], 5)],
  escudo: ["Escudo", poligono([[-.86, -.72], [0, -1], [.86, -.72], [.82, .12], [.45, .74], [0, 1.08], [-.45, .74], [-.82, .12]], 4)],
};

// Qué forma toma sola según lo que esté haciendo. Lo que no está queda en esfera.
const POR_MODO = {
  permiso: "escudo", pregunta: "escudo", protege: "escudo", vigila: "escudo", privado: "escudo",
  listo: "estrella", logro: "estrella", habilidad: "estrella", skill: "estrella", mejora: "estrella",
  piensa: "nube", planifica: "nube", clima: "nube", entiende: "nube",
  crea: "flor", dibuja: "flor", grafica: "flor", acomoda: "flor", ordena: "flor",
  programa: "hexagono", calcula: "hexagono", mide: "hexagono", modelo: "hexagono", conecta: "hexagono", ajusta: "hexagono", instala: "hexagono",
  escribe: "cuadrado", anota: "cuadrado", copia: "cuadrado", lee: "cuadrado", resume: "cuadrado", consola: "cuadrado", convierte: "cuadrado",
  descarga: "gota", borra: "gota", espera: "gota",
  busca: "diamante", investiga: "diamante", consulta: "diamante", mira: "diamante",
  recuerda: "corazon", respira: "corazon", casa: "corazon", aprende: "corazon",
};
export const formaDe = (modo, elegida) => FORMAS_DE_LA_BOLITA[elegida] ? elegida : POR_MODO[modo] || "circulo";

/** El borde de la bolita, que se mueve como gelatina: cada punto es un resorte. */
export class Borde {
  constructor() {
    this.r = Float32Array.from(FORMAS_DE_LA_BOLITA.circulo[1]);
    this.v = new Float32Array(LADOS);
    this.nombre = "circulo";
    this.giro = 0;
  }

  poner(nombre) {
    if (nombre === this.nombre) return false;
    this.nombre = nombre;
    return true;
  }

  /** Un sacudón: se estira para un lado y se achata para el otro. */
  tocar(fuerza = 1, ondas = 2) { ANGULOS.forEach((a, i) => { this.v[i] += fuerza * Math.cos(ondas * a); }); }

  /** Hacia dónde se estira y cuánto: al arrastrarla rápido queda como una gota que corre. */
  estirar(x, y) {
    this.sx = (this.sx || 0) + (x - (this.sx || 0)) * .3;
    this.sy = (this.sy || 0) + (y - (this.sy || 0)) * .3;
  }

  /** voz: de 0 a 1, cuánto lo hace temblar lo que suena. */
  paso(dt, tiempo, voz, anima) {
    const meta = FORMAS_DE_LA_BOLITA[this.nombre][1];
    if (!anima) return void this.r.set(meta);
    for (let k = Math.ceil(dt / .004), t = dt / k; k > 0; k--) {
      for (let i = 0; i < LADOS; i++) {
        this.v[i] += ((meta[i] - this.r[i]) * 210 - this.v[i] * 13) * t;
        this.r[i] += this.v[i] * t;
      }
    }
    this.tiembla = i => { const a = ANGULOS[i]; return voz * .06 * (Math.sin(3 * a + tiempo * 5.3) + .7 * Math.sin(5 * a - tiempo * 7.1)) + .012 * Math.sin(2 * a + tiempo * 1.3); };
  }

  radio(i) {
    i %= LADOS;
    const fuerza = Math.hypot(this.sx || 0, this.sy || 0), hacia = fuerza > .01 ? Math.cos(ANGULOS[i] + this.giro - Math.atan2(this.sy, this.sx)) : 0;
    return Math.max(.3, (this.r[i] + (this.tiembla?.(i) || 0)) * (1 + fuerza * (.24 * hacia * hacia - .10 + (hacia < 0 ? .16 * hacia * hacia : 0))));   // más larga para atrás: la cola
  }

  /** El contorno, de ese tamaño. */
  camino(tamano) {
    const p = new Path2D(), en = i => { const a = ANGULOS[i % LADOS] + this.giro, d = this.radio(i) * tamano; return [Math.cos(a) * d, Math.sin(a) * d]; };
    let [x, y] = en(0);
    const [ux, uy] = en(LADOS - 1);
    p.moveTo((x + ux) / 2, (y + uy) / 2);
    for (let i = 0; i < LADOS; i++) {
      const [nx, ny] = en(i + 1);
      p.quadraticCurveTo(x, y, (x + nx) / 2, (y + ny) / 2);
      [x, y] = [nx, ny];
    }
    p.closePath();
    return p;
  }
}
