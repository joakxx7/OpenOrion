// El orbe: miles de puntos que cambian de forma y color según lo que ORION esté haciendo, con una nube y rayos adentro y polvo
// alrededor. Reacciona al mouse, a la voz y a los mensajes. Lo dibuja la placa de video y se frena solo: pocos cuadros en
// reposo, y ninguno si otra ventana la tapa. El lienzo ocupa solo el lugar del orbe: así la placa no vuelve a pintar toda la
// ventana en cada cuadro. Primero se arma en lienzos aparte, para que lo que brilla se derrame, y después se muestra.

import {DIBUJOS, repartir} from "./dibujos.js";

const FORMAS = ["esfera", "remolino", "bandas", "anillo", "punto", "oye", "habla", "orbitas", "grilla", "barrido", "arma", "entra", "lluvia", "mira", "roto",
  "radar", "renglones", "iris", "ecos", "trazo", "barras", "girasol", "disuelve", "helice", "nodos", "embudo", "flor", "pliega", "hexagonos", "medidor", "cubo", "rosa", "sube", "planeta", "cortes", "dibujo"];
const DIBUJO = FORMAS.length - 1;
// Cómo se ve, a gusto del usuario. puntos: cuántos, de los que entran. red, resplandor y brillo: cuánto de cada cosa. marcas: las rayitas de alrededor.
export const ESTILOS = {
  constelacion: {nombre: "Constelación", puntos: 1, red: 1, resplandor: 1, brillo: 1, marcas: true},
  red: {nombre: "Neuronas", puntos: .22, red: 2.1, resplandor: .8, brillo: 1, marcas: false},
  polvo: {nombre: "Polvo de estrellas", puntos: .45, red: 0, resplandor: .8, brillo: 2.1, marcas: false},
  brasa: {nombre: "Brasa", puntos: .8, red: .5, resplandor: 2.4, brillo: .8, marcas: false},
  aro: {nombre: "Reloj", puntos: .3, red: .6, resplandor: .7, brillo: 1.7, marcas: true}};
// El tono de cada color: cuánto lleva de rojo, verde y azul lo que en el de fábrica es rojo.
export const COLORES = {
  rojo: {nombre: "Rojo"}, azul: {nombre: "Azul", tono: [.10, .42, 1]}, celeste: {nombre: "Celeste", tono: [.08, .86, 1]}, verde: {nombre: "Verde", tono: [.08, .95, .42]},
  violeta: {nombre: "Violeta", tono: [.72, .36, 1]}, dorado: {nombre: "Dorado", tono: [1, .66, .08]}, blanco: {nombre: "Blanco", tono: [.92, .92, 1]}};
const DIBUJA = ["dibujo", "trazo", "renglones", "medidor", "hexagonos"];  // con pocos puntos no se entendería qué son
const AVISAN = ["permiso", "pregunta", "falla", "detenido"];  // estos no se tiñen: tienen que llamar la atención siempre igual
/** El mismo color, con otro tono: lo claro sigue claro y lo oscuro, oscuro. */
export const tenir = ([r, g, b], tono) => { if (!tono) return [r, g, b]; const gris = (g + b) / 2; return tono.map(t => gris + (r - gris) * t); };
// Todo en rojos: cada estado se distingue por su forma, su movimiento y su brillo. Solo el que espera al usuario va en ámbar, y lo que falló en naranja.
// red: cuánto se ve la red de adentro. pulso: a qué velocidad la recorren las chispas.
const MODOS = {
  reposo:    {forma: "esfera",   color: [1, .27, .30],   otro: [.62, .03, .08], giro: .10, brillo: .85, red: .55, pulso: .16},
  juega:     {forma: "esfera",   color: [.80, .24, .28], otro: [.40, .03, .08], giro: .05, brillo: .6,  red: .25, pulso: .08},
  atento:    {forma: "oye",      color: [1, .50, .50],   otro: [.85, .10, .18], giro: .16, brillo: .9,  red: .5,  pulso: .3},
  escucha:   {forma: "oye",      color: [1, .66, .62],   otro: [1, .16, .24],   giro: .22, brillo: 1.2, red: .6,  pulso: .5},
  entiende:  {forma: "esfera",   color: [1, .56, .44],   otro: [.90, .10, .16], giro: .22, brillo: .9,  red: 1.3, pulso: .9},
  piensa:    {forma: "remolino", color: [1, .46, .26],   otro: [.90, .06, .14], giro: .30, brillo: 1.1, red: 1.2, pulso: .7},
  planifica: {forma: "grilla",   color: [1, .52, .38],   otro: [.85, .08, .16], giro: .20, brillo: 1.2, red: .9,  pulso: .5},
  investiga: {forma: "orbitas",  color: [1, .44, .58],   otro: [.92, .08, .26], giro: .26, brillo: 1.3, red: 0,   pulso: .4},
  espera:    {forma: "esfera",   color: [.72, .46, .48], otro: [.36, .16, .18], giro: .05, brillo: .7,  red: .2,  pulso: .06},
  ejecuta:   {forma: "bandas",   color: [1, .34, .22],   otro: [1, .10, .16],   giro: .20, brillo: 1.15, red: 0,  pulso: .5},
  crea:      {forma: "arma",     color: [1, .50, .30],   otro: [1, .08, .14],   giro: .34, brillo: 1.2, red: .35, pulso: .6},
  instala:   {forma: "lluvia",   color: [1, .42, .36],   otro: [.95, .08, .14], giro: .10, brillo: 1.2, red: 0,   pulso: .4},
  maneja:    {forma: "mira",     color: [1, .52, .46],   otro: [1, .14, .20],   giro: 0,   brillo: 1.25, red: 0,  pulso: .4},
  aprende:   {forma: "entra",    color: [1, .56, .52],   otro: [.92, .06, .20], giro: .18, brillo: 1.2, red: .8,  pulso: .8},
  comprueba: {forma: "barrido",  color: [1, .60, .54],   otro: [.80, .08, .14], giro: .14, brillo: .9,  red: .3,  pulso: .4},
  habla:     {forma: "habla",    color: [1, .38, .36],   otro: [1, .07, .16],   giro: .24, brillo: 1.2, red: .6,  pulso: .5},
  listo:     {forma: "esfera",   color: [1, .74, .68],   otro: [1, .24, .28],   giro: .12, brillo: 1.35, red: 1,  pulso: 1.2},
  falla:     {forma: "roto",     color: [1, .52, .26],   otro: [.70, .20, .08], giro: .04, brillo: .95, red: 0,   pulso: .1},
  busca:     {forma: "radar", color: [1, .48, .40], otro: [.85, .08, .14], giro: 0, brillo: 1.2, red: 0, pulso: 0.3},
  lee:       {forma: "renglones", color: [1, .60, .52], otro: [.85, .10, .16], giro: 0, brillo: 1.2, red: 0, pulso: 0.3},
  mira:      {forma: "iris", color: [1, .46, .44], otro: [.95, .08, .16], giro: 0, brillo: 1.25, red: 0, pulso: 0.3},
  recuerda:  {forma: "ecos", color: [1, .52, .60], otro: [.80, .08, .24], giro: 0, brillo: 1.25, red: 0.5, pulso: 0.5},
  anota:     {forma: "trazo", color: [1, .58, .46], otro: [.90, .12, .14], giro: 0, brillo: 1.25, red: 0, pulso: 0.3},
  suena:     {forma: "barras", color: [1, .40, .50], otro: [1, .08, .22], giro: 0, brillo: 1.25, red: 0, pulso: 0.5},
  ordena:    {forma: "girasol", color: [1, .50, .36], otro: [.92, .10, .12], giro: 0, brillo: 1.2, red: 0, pulso: 0.3},
  borra:     {forma: "disuelve", color: [.95, .40, .34], otro: [.60, .06, .08], giro: .10, brillo: 1.05, red: 0, pulso: 0.2},
  programa:  {forma: "helice", color: [1, .46, .30], otro: [1, .08, .18], giro: 0, brillo: 1.25, red: 0, pulso: 0.5},
  conecta:   {forma: "nodos", color: [1, .54, .56], otro: [.95, .10, .22], giro: 0, brillo: 1.25, red: 0, pulso: 0.5},
  descarga:  {forma: "embudo", color: [1, .44, .40], otro: [.92, .06, .14], giro: 0, brillo: 1.2, red: 0, pulso: 0.4},
  abre:      {forma: "flor", color: [1, .56, .48], otro: [1, .12, .20], giro: 0, brillo: 1.2, red: 0, pulso: 0.4},
  cierra:    {forma: "pliega", color: [.95, .36, .36], otro: [.70, .05, .10], giro: .20, brillo: 1.1, red: 0.3, pulso: 0.3},
  protege:   {forma: "hexagonos", color: [1, .62, .44], otro: [.95, .16, .12], giro: 0, brillo: 1.25, red: 0, pulso: 0.3},
  mide:      {forma: "medidor", color: [1, .56, .42], otro: [.88, .10, .14], giro: 0, brillo: 1.25, red: 0, pulso: 0.3},
  calcula:   {forma: "cubo", color: [1, .56, .54], otro: [.95, .10, .18], giro: 0, brillo: 1.25, red: 0, pulso: 0.4},
  dibuja:    {forma: "rosa", color: [1, .50, .44], otro: [1, .10, .28], giro: 0, brillo: 1.25, red: 0, pulso: 0.3},
  mejora:    {forma: "sube", color: [1, .66, .50], otro: [1, .14, .16], giro: .20, brillo: 1.2, red: 0.6, pulso: 0.7},
  fondo:     {forma: "planeta", color: [1, .40, .38], otro: [.70, .06, .12], giro: .16, brillo: 0.95, red: 0, pulso: 0.2},
  sin_red:   {forma: "cortes", color: [.80, .52, .48], otro: [.45, .18, .16], giro: 0, brillo: 1, red: 0, pulso: 0},
  respira:   {forma: "esfera",   color: [1, .54, .50],   otro: [.80, .12, .20], giro: .05, brillo: 1.05, red: .4, pulso: .12},
  permiso:   {forma: "anillo",   color: [1, .78, .28],   otro: [1, .46, .12],   giro: .06, brillo: 1.2, red: 0,   pulso: .2},
  detenido:  {forma: "punto",    color: [.85, .20, .20], otro: [.45, .05, .08], giro: 0,   brillo: .8,  red: 0,   pulso: 0},
};
Object.assign(MODOS, DIBUJOS);
const TRANQUILOS = ["reposo", "detenido", "espera", "juega"];
const PUNTOS = 24000, NEURONAS = 150, ALCANCE = 3.9;  // hasta dónde llega el dibujo, en radios del orbe
const REDONDAS = ["esfera", "remolino", "oye", "habla", "barrido", "arma", "entra", "bandas", "disuelve", "punto"];  // las que llevan luz adentro
const VOCES = 32, GOLPES = 3;  // lo último que sonó, y cuántas ondas corren a la vez

// Ruido suave en tres dimensiones: de ahí salen las corrientes, la nube y el camino de los rayos.
const RUIDO = `
float azar3(vec3 p) { p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y) * p.z); }
float ruido(vec3 p) {
  vec3 i = floor(p), f = fract(p); f = f * f * f * (f * (f * 6. - 15.) + 10.);
  vec2 u = vec2(0., 1.);
  return mix(mix(mix(azar3(i), azar3(i + u.yxx), f.x), mix(azar3(i + u.xyx), azar3(i + u.yyx), f.x), f.y),
             mix(mix(azar3(i + u.xxy), azar3(i + u.yxy), f.x), mix(azar3(i + u.xyy), azar3(i + u.yyy), f.x), f.y), f.z);
}`;
const RAYOS = 16, TRAMOS = 44, POLVO = 5400;
// Dónde toca la superficie cada rayo. Los primeros van hacia el mouse, si está encima.
const PUNTA = `
vec3 punta(float k, float T, vec4 mano) {
  vec3 h = vec3(azar3(vec3(k, 1.3, 7.1)), azar3(vec3(k, 5.7, 2.9)), azar3(vec3(k, 9.1, 4.3)));
  vec3 e = normalize(vec3(sin(T * (.21 + .16 * h.x) + h.y * 40.), sin(T * (.17 + .18 * h.y) + h.z * 40.), sin(T * (.19 + .15 * h.z) + h.x * 40.)) + .001);
  float va = k < 5.5 ? mano.w : 0.;
  return normalize(mix(e, mano.xyz + (h - .5) * .45 + .10 * vec3(sin(T * 2.3 + k), cos(T * 2.9 + k * 2.), 0.), va));
}
float vida(float k, float T, vec4 mano, float rayos) {
  float late = .5 + .5 * sin(T * (.7 + .9 * azar3(vec3(k, 3.1, 8.8))) + k * 2.4);
  return smoothstep(k, k + 1.5, rayos + (k < 5.5 ? mano.w * 6. : 0.)) * mix(smoothstep(.25, .9, late), 1., k < 5.5 ? mano.w * .7 : 0.);
}`;

const COMUN = `
const float V = 6.2831853;
float azar(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float onda(vec3 q, float t) { return sin(q.x * 4. + t * 2.6) + sin(q.y * 5. - t * 2.1) + sin(q.z * 4. + t * 3.1); }
vec3 girar(vec3 q, float g) { float c = cos(g), s = sin(g); return vec3(q.x * c + q.z * s, q.y, q.z * c - q.x * s); }
uniform float voces[${VOCES}], suena, oyendo, cambio;
uniform vec4 mano, golpes[${GOLPES}];   // dónde está el mouse y cuánto pesa; de dónde sale cada onda y hace cuánto
uniform vec2 inclina;
vec3 vivir(vec3 v, out float brilla) {
  float largo = length(v), cuanto = smoothstep(.05, .5, largo);
  vec3 n = v / max(largo, .001);
  // La voz viaja por la superficie: al hablar sale del frente hacia atrás, y al escuchar entra.
  float donde = mix(1. - n.z, 1. + n.z, oyendo) * .5 * float(${VOCES - 2});
  int i = int(donde);
  float s = mix(voces[i], voces[i + 1], fract(donde)) * suena * cuanto;
  float corre = s * .30;
  brilla = s * 2.2;
  // Cerca del mouse se levanta y se enciende.
  vec3 lejos = n - mano.xyz;
  float cerca = mano.w * exp(-dot(lejos, lejos) * 5.) * cuanto;
  corre += cerca * .15;
  brilla += cerca * 1.5;
  for (int k = 0; k < ${GOLPES}; k++) {
    float hace = golpes[k].w;
    if (hace < 0.) continue;
    float d = (acos(clamp(dot(n, golpes[k].xyz), -1., 1.)) - hace * 3.) * 4.2, ola = exp(-d * d) * exp(-hace * 1.7) * cuanto;
    corre += ola * .20;
    brilla += ola * 3.;
  }
  v += n * corre;
  v += cambio * .22 * cuanto * vec3(sin(v.y * 6. + cambio * 9.), sin(v.z * 7. - cambio * 7.), sin(v.x * 6. + cambio * 8.));
  float a = cos(inclina.x), b = sin(inclina.x);
  v = vec3(v.x, v.y * a - v.z * b, v.y * b + v.z * a);
  return girar(v, inclina.y);
}`;

const VERTICES = `#version 300 es
precision highp float;
in vec4 a;                 // un punto parejo sobre la esfera, y un número al azar
in vec4 d0, d1;            // dónde va ese punto en el dibujo de antes y en el de ahora
uniform float mezcla, vueltas;
uniform float T, R, dpr, nivel, giro, brillo, p[${FORMAS.length}];
uniform vec2 centro, lienzo;
uniform vec3 color, otro;
uniform float estalla, llega, rayos, energia;
out vec3 tinta;
out float filo;
${RUIDO}${PUNTA}${COMUN}
vec3 q, fijo;              // fijo: lo que mira siempre de frente
float luz;
void plano(float cuanto, vec2 donde, float mas) { fijo += cuanto * vec3(donde * .9, .35); luz += cuanto * mas; }
void main() {
  float z1 = azar(a.w * 7.1), z2 = azar(a.w * 13.7), z3 = azar(a.w * 29.9);
  luz = 1.;
  q = fijo = vec3(0);
  vec3 sitio = normalize(a.xyz + .055 * (vec3(z1, z2, z3) - .5));
  vec3 lleva = sitio * 1.9 + vec3(T * .07, -T * .11, T * .05);
  float tuerce = ruido(lleva * .7), vena = 1. - abs(2. * ruido(lleva + 1.6 * tuerce) - 1.);
  vena = pow(vena, 9.);
  if (p[0] > .002) q += p[0] * sitio * (.99 + .075 * (ruido(sitio * 1.1 + vec3(3., T * .22, T * .12)) - .5) + .035 * (ruido(sitio * 2.3 - vec3(T * .2, 0., T * .1)) - .5) + .012 * sin(T * .9));
  if (p[1] > .002) {                                    // una esfera con un remolino adentro: de cualquier lado se ve redonda
    if (z3 < .42) q += p[1] * a.xyz * (1. + .022 * onda(a.xyz, T * .9));
    else {
      float r = .08 + .84 * sqrt(z1), g = floor(z2 * 3.) / 3. * V + r * 4.2 - T * (2.1 - r * 1.3) + (azar(a.w * 41.3) - .5) * .8;
      vec3 e = vec3(cos(g) * r, a.y * .22 * (1.1 - r), sin(g) * r);
      fijo += p[1] * vec3(e.x, e.y * .62 - e.z * .78, e.y * .78 + e.z * .62);
      luz += p[1] * .9 * (1. - r);
    }
  }
  if (p[2] > .002) {
    float fila = floor(a.y * 4. + .5), y = fila / 4., lado = mod(fila, 2.) < .5 ? 1. : -1.;
    float g = atan(a.z, a.x) + lado * T * (.9 + .25 * abs(fila)), r = sqrt(max(1.02 - y * y, .03));
    float hueco = step(.18, fract(g / V * 3.));
    q += p[2] * vec3(cos(g) * r, y + (z1 - .5) * .035, sin(g) * r) * mix(.93, 1.03, hueco);
  }
  if (p[3] > .002) {
    float g = a.w * V + T * .12, r = 1. + (z1 - .5) * .10 + .035 * sin(T * 3.2);
    fijo += p[3] * vec3(cos(g) * r, sin(g) * r, (z2 - .5) * .16);
  }
  if (p[4] > .002) q += p[4] * a.xyz * (.30 + .06 * z1);
  if (p[5] > .002) q += p[5] * sitio * (1. + (.015 + .05 * nivel) * sin(acos(clamp(a.y, -1., 1.)) * 9. - T * 7.));
  if (p[6] > .002) q += p[6] * sitio * (1. + (.16 + .22 * nivel) * (ruido(sitio * 1.5 + vec3(0., T * .5, T * .3)) - .5));
  if (p[7] > .002) {
    float k = floor(z1 * 3.), g = a.w * V * 5. + T * (.9 + .35 * k), r = .72 + .19 * k + (z2 - .5) * .03, i = .5 + k * 1.047;
    float y = sin(g) * r;
    vec3 e = vec3(cos(g) * r, y * cos(i), y * sin(i));     // tres órbitas cruzadas, y un núcleo
    q += p[7] * (z3 < .2 ? a.xyz * (.17 + .04 * nivel) : vec3(e.x * cos(i) - e.y * sin(i), e.x * sin(i) + e.y * cos(i), e.z));
  }
  if (p[8] > .002) {                                    // piezas que se acomodan en su lugar
    vec3 e = a.xyz * (.45 + .6 * z1), g = floor(e * 3.2 + .5) / 3.2;
    q += p[8] * mix(e, g + (vec3(z1, z2, z3) - .5) * .045, .88 + .12 * sin(T * 1.3 + g.x * 4. + g.y * 5.));
    luz += p[8] * 1.1 * pow(max(0., sin(T * 2.2 + g.x * 3. + g.y * 4. + g.z * 2.)), 6.);
  }
  if (p[9] > .002) {                                    // una franja de luz que lo repasa de punta a punta
    float d = (a.y - 1.08 * sin(T * 1.7)) * 7.;
    q += p[9] * a.xyz * (1. + .05 * exp(-d * d));
    luz += p[9] * (3.4 * exp(-d * d) - .25);
  }
  if (p[10] > .002) {                                   // se arma de abajo hacia arriba
    float alto = fract(T * .17) * 2.9 - 1.25, falta = max(0., a.y - alto), g = falta * 2.6 + T * step(.001, falta);
    q += p[10] * girar(a.xyz * (1. + .20 * smoothstep(0., .9, falta) + .05 * onda(a.xyz, T * 1.4) * step(.001, falta)), g);
    luz += p[10] * (2.6 * exp(-abs(a.y - alto) * 9.) - .55 * smoothstep(0., .5, falta));
  }
  if (p[11] > .002) {                                   // todo viaja hacia el centro
    float r = z3 < .35 ? 1. : 1. - fract(z1 + T * .30) * .86;
    q += p[11] * girar(a.xyz * r, (1. - r) * 2.4);
    luz += p[11] * (z3 < .35 ? -.25 : 1.5 * (1. - r));
  }
  if (p[12] > .002) {                                   // cae y se junta en la mitad de abajo
    float cae = fract(z1 + T * (.28 + .16 * z2)), g = a.w * V * 7.;
    bool vaso = z3 < .5;
    float r = vaso ? 1. : (.16 + .60 * cae) * sqrt(z2);
    q += p[12] * (vaso ? vec3(a.x, -abs(a.y), a.z) * (1. + .015 * onda(a.xyz, T)) : vec3(cos(g) * r, 1.02 - 1.55 * cae, sin(g) * r));
    luz += p[12] * (vaso ? -.15 : 1.2 * smoothstep(0., .25, cae) * smoothstep(1., .75, cae));
  }
  if (p[13] > .002) {                                   // una mira: usa tu mouse y tu teclado
    float g = a.w * V, late = .04 * sin(T * 3.);
    vec2 e = z3 < .55 ? vec2(cos(g), sin(g)) * (.98 + (z1 - .5) * .05) : z3 < .75 ? vec2(cos(g - T * .8), sin(g - T * .8)) * step(.12, fract(g / V * 4.)) * (.58 + late + (z1 - .5) * .04) :
      z3 < .93 ? (.70 + .56 * z1) * vec2(cos(floor(z2 * 4.) * V / 4.), sin(floor(z2 * 4.) * V / 4.)) + (vec2(z2 * 4., a.w * 31.) - floor(vec2(z2 * 4., a.w * 31.)) - .5) * .03 : a.xy * .10;
    fijo += p[13] * vec3(e, .35 * a.z * step(.93, z3));
    luz += p[13] * .5;
  }
  if (p[14] > .002) {                                   // partido en dos, y temblando apenas
    float corte = a.y + .16 * sin(a.x * 7.) + .10 * sin(a.x * 17. + 1.), lado = corte < 0. ? -1. : 1.;
    q += p[14] * (a.xyz + lado * vec3(.10, .11, 0.) + .012 * vec3(sin(T * 31. + a.w * 90.), cos(T * 27. + a.w * 70.), 0.));
    luz += p[14] * (1.6 * exp(-abs(corte) * 14.) - .2);
  }
  // ---- los que se ven de frente: la mayoría lleva un borde, para que siempre sea un círculo
  vec2 aro = vec2(cos(a.w * V), sin(a.w * V)), e = aro * (1.02 + (z1 - .5) * .03);
  bool borde = z3 < .2;
  float l = 0.;
  if (p[15] > .002) {                             // una línea que barre y va encendiendo lo que encuentra
    float r = sqrt(z1), hace = fract((T * 1.7 - a.w * V) / V);
    plano(p[15], borde ? e : z3 < .27 ? aro * .52 : z3 < .36 ? vec2(cos(T * 1.7), sin(T * 1.7)) * z2 : aro * r, borde ? .4 : z3 < .27 ? .1 : z3 < .36 ? 2.2 : 2.2 * exp(-hace * 5.) - .7);
  }
  if (p[16] > .002) {                         // renglones, y por dónde va leyendo
    float fila = floor(z1 * 9.), y = (4. - fila) / 4.9, largo = sqrt(max(.02, .86 - y * y)) * (.72 + .28 * azar(fila + 3.)), va = fract(T * .22) * 9.;
    plano(p[16], borde ? e : vec2((z2 * 2. - 1.) * largo, y + (a.x - .0) * .018), borde ? .3 : fila < floor(va) ? .5 : fila > floor(va) ? -.55 : (z2 < fract(va) ? 2.4 : -.3));
  }
  if (p[17] > .002) {                              // un ojo que mira para los costados
    float k = floor(z1 * 54.) / 54. * V, r = .36 + .54 * sqrt(z2) + .03 * sin(k * 7. + T * 2.);
    vec2 hacia = vec2(sin(T * .7), .5 * cos(T * .9)) * .15;
    plano(p[17], borde ? e : vec2(cos(k), sin(k)) * r + hacia * (1. - r), borde ? .5 : 1.3 * exp(-abs(r - .38) * 9.));
  }
  if (p[18] > .002) {                              // ondas que vuelven desde adentro
    float r = fract(floor(z1 * 5.) / 5. + T * .11);
    plano(p[18], borde ? e : aro * r, borde ? .1 : 1.9 * (1. - r) - .1);
  }
  if (p[19] > .002) {                             // un trazo que se va escribiendo
    float th = z1 * V;
    plano(p[19], borde ? e : vec2(sin(th * 3. + .5), sin(th * 2.)) * .70 + a.xy * .012, borde ? .2 : 3.2 * exp(-fract(T * .22 - z1) * 5.) - .5);
  }
  if (p[20] > .002) {                            // un ecualizador en ronda
    float k = floor(a.w * 40.), alto = .10 + .42 * abs(sin(k * 1.7 + T * 4.) * sin(k * .6 - T * 2.3)), g = k / 40. * V;
    plano(p[20], borde ? aro * .50 : vec2(cos(g), sin(g)) * (.56 + z1 * alto) + a.xy * .010, borde ? .3 : 1.8 * z1 * alto * 2.);
  }
  if (p[21] > .002) {                           // de cualquier manera a cada uno en su lugar
    float n = floor(z1 * 420.), r = sqrt(n / 420.), g = n * 2.39996 + T * .15, orden = smoothstep(-.5, .4, sin(T * 1.1 - r * 1.6));
    plano(p[21], vec2(cos(g), sin(g)) * r + (vec2(azar(n), azar(n + 9.)) - .5) * .62 * (1. - orden) + a.xy * .012, .9 * orden);
  }
  if (p[22] > .002) {                          // se va deshaciendo
    float f = fract(T * .20 + a.x * .22 + z1 * .4);
    q += p[22] * (a.xyz + vec3(.42, .30, 0.) * f * f + .05 * f * vec3(sin(T * 3. + z2 * 40.), cos(T * 2.6 + z1 * 40.), 0.));
    luz += p[22] * (.5 - 1.5 * f);
  }
  if (p[23] > .002) {                            // dos hebras y sus escalones
    float y = z1 * 2. - 1., escalon = floor(y * 9.) / 9.;
    bool une = z3 < .28;
    float g = (une ? escalon : y) * 4.2 + T * 1.3 + (z2 < .5 ? 0. : V * .5), r = une ? fract(z2 * 2.) * .76 : .76;
    q += p[23] * vec3(cos(g) * r, (une ? escalon : y) + a.y * .015, sin(g) * r);
    luz += p[23] * (une ? .1 : 1.4 * pow(max(0., sin(y * 5. - T * 3.)), 4.));
  }
  if (p[24] > .002) {                             // uno en el medio que habla con los de alrededor
    float g = floor(z1 * 7.) / 7. * V + T * .12, va = fract(z2 + T * .45);
    vec2 otro1 = vec2(cos(g), sin(g)) * .88;
    plano(p[24], z3 < .25 ? a.xy * .20 : z3 < .65 ? otro1 + a.xy * .13 : otro1 * (.2 + .66 * va), z3 < .65 ? .4 : 1.7 * sin(va * V * .5));
  }
  if (p[25] > .002) {                            // baja girando hasta un punto
    float h = fract(z1 + T * .16), r = mix(1., .06, sqrt(h)), g = a.w * V + h * 7. + T;
    q += p[25] * vec3(cos(g) * r, .86 - 1.72 * h, sin(g) * r);
    luz += p[25] * (2. * h - .3);
  }
  if (p[26] > .002) {                              // se abre
    float abre = .5 - .5 * cos(T * 1.5), petalo = abs(cos(a.w * V * 3. + T * .2)), r = (.25 + .70 * petalo * mix(.35, 1., abre)) * mix(.75, 1., sqrt(z1));
    plano(p[26], borde ? e : aro * r, borde ? .2 : 1.4 * abre * petalo);
  }
  if (p[27] > .002) {                            // se cierra sobre sí mismo
    float r = 1. - .72 * smoothstep(.1, .9, .5 - .5 * cos(T * 1.6));
    if (borde) plano(p[27], e, .1); else q += p[27] * girar(a.xyz * r, (1. - r) * 3.);
  }
  if (p[28] > .002) {                         // tres corazas que giran al revés una de otra
    float n = floor(z1 * 3.), g = a.w * V, r = (1.08 - .29 * n) * .866 / cos(mod(g, V / 6.) - V / 12.), gira = g + T * .22 * (mod(n, 2.) < .5 ? 1. : -1.);
    plano(p[28], vec2(cos(gira), sin(gira)) * r * (1. + (z2 - .5) * .035), .5 + 1.5 * pow(max(0., sin(T * 1.6 - n * 1.3)), 6.));
  }
  if (p[29] > .002) {                           // un medidor con su aguja
    float vale = .52 + .26 * sin(T * .9) + .10 * sin(T * 2.7), g = 3.927 - 4.712 * z1, aguja = 3.927 - 4.712 * vale;
    plano(p[29], z3 < .62 ? vec2(cos(g), sin(g)) * (.90 + .12 * z2) : z3 < .82 ? vec2(cos(aguja), sin(aguja)) * z2 * .80 + a.xy * .012 : z3 < .90 ? a.xy * .09 : aro * .62,
          z3 < .62 ? (z1 < vale ? 1.2 : -.6) : z3 < .90 ? 1.6 : -.5);
  }
  if (p[30] > .002) {                              // un cubo que rueda
    float k = floor(z1 * 3.), s1 = z2 < .5 ? -1. : 1., s2 = z3 < .5 ? -1. : 1., x = fract(a.w * 37.) * 2. - 1., c2 = cos(T * .7), n2 = sin(T * .7);
    vec3 b = (k < .5 ? vec3(x, s1, s2) : k < 1.5 ? vec3(s1, x, s2) : vec3(s1, s2, x)) * .64;
    b = girar(b, T * .9);
    q += p[30] * vec3(b.x, b.y * c2 - b.z * n2, b.y * n2 + b.z * c2);
    luz += p[30] * 1.8 * pow(max(0., sin(x * 2. + T * 3. + k * 2.)), 8.);
  }
  if (p[31] > .002) {                              // un dibujo que aparece de a poco
    float th = z1 * V * 2., hasta = fract(T * .13) * 1.35, r = cos(3.5 * th) * .90;
    plano(p[31], borde ? e : vec2(cos(th), sin(th)) * r + a.xy * .012, borde ? .2 : z1 < hasta ? .4 + 2.6 * exp(-(hasta - z1) * 22.) : -.8);
  }
  if (p[32] > .002) {                              // anillos que suben y se encienden
    float n = fract(floor(z1 * 7.) / 7. + T * .12), y = n * 2. - 1., r = sqrt(max(.0, 1.02 - y * y));
    q += p[32] * (z3 < .3 ? a.xyz : vec3(aro.x * r, y + (z2 - .5) * .03, aro.y * r));
    luz += p[32] * (z3 < .3 ? -.4 : 1.6 * n);
  }
  if (p[33] > .002) {                           // sigue en lo suyo: un planeta con su anillo
    float g = a.w * V + T * .5, r = .98 + .16 * z1;
    if (z3 < .6) q += p[33] * a.xyz * .60; else plano(p[33], vec2(cos(g) * r, sin(g) * r * .74 + cos(g) * r * .16), .3 + .5 * sin(g));
  }
  if (p[34] > .002) {                            // un círculo cortado, que titila
    float k = floor(a.w * 8.), titila = step(.25, azar(k + floor(T * 2.5)));
    plano(p[34], z3 < .75 ? vec2(cos((k + fract(a.w * 8.) * .62) / 8. * V), sin((k + fract(a.w * 8.) * .62) / 8. * V)) * (1. + (z1 - .5) * .07) : aro * (.30 + .05 * z1), z3 < .75 ? titila - .5 : -.2);
  }
  if (p[35] > .002) {                                   // un dibujo de dibujos.js, con una luz que recorre las líneas
    vec4 d = mix(d0, d1, mezcla);
    float g = max(d.w, 0.) * vueltas;
    plano(p[35], mat2(cos(g), sin(g), -sin(g), cos(g)) * d.xy + a.xy * .013, mix(.35 + 2.2 * exp(-fract(T * .38 - d.z) * 4.), .15, max(-d.w, 0.)));
  }
  float brilla, bulto = length(q) / (length(q) + length(fijo) + .001);
  vec3 v = vivir(girar(q, giro) + fijo, brilla);
  luz += brilla + vena * bulto * (1.5 + 2.2 * energia);
  v *= 1. + vena * bulto * (.012 + .03 * energia);
  for (int k = 0; k < 9; k++) {                       // donde pega un rayo, la superficie se enciende
    vec3 lejos = v - punta(float(k), T, mano);
    luz += bulto * 3.4 * vida(float(k), T, mano, rayos) * exp(-dot(lejos, lejos) * 46.);
  }
  vec3 n = v / max(length(v), .001);
  // Al terminar algo, unas chispas salen para todos lados; al mandarle un mensaje, entran desde abajo.
  float suelta = step(.94, z2), sola = 0.;
  if (estalla > .001 && suelta > .5) {
    float va = 1. - pow(1. - min(1., estalla * (.7 + .6 * z1)), 3.);
    v += n * va * (.25 + .62 * z3) + vec3(0., -.18, 0.) * estalla * estalla;
    luz += 3.2 * (1. - estalla); sola = 1. - estalla;
  }
  if (llega > .001 && z3 > .93) {
    float va = clamp(llega * 1.7 - z1 * .7, 0., 1.), curva = va * va * (3. - 2. * va);
    vec3 desde = vec3((z2 - .5) * 1.5, -1.9 - .3 * z1, .3);
    v = mix(desde, v, curva) + vec3(sin(va * 6. + z1 * 9.) * .18 * (1. - curva) * va, 0., 0.);
    luz += 4. * sin(va * 3.14159); sola = max(sola, sin(va * 3.14159));
  }
  float cerca = 2.6 / (2.6 - v.z * .75);
  vec2 px = centro + v.xy * vec2(1., -1.) * R * cerca;
  gl_Position = vec4(px / lienzo * vec2(2., -2.) + vec2(-1., 1.), 0., 1.);
  float hondo = clamp(v.z * .5 + .5, 0., 1.), activa = pow(max(0., sin(dot(a.xyz, vec3(1.7, 2.3, 1.1)) * 1.6 - T * 1.1)), 10.);
  // Luz de verdad: una que le da de arriba, y el borde encendido. Sin eso los puntos se ven como un disco.
  float da = max(0., dot(n, vec3(-.42, .66, .62))), borda = pow(1. - abs(n.z), 2.6), relieve = mix(1., .30 + .85 * da * da + 1.45 * borda, bulto);
  float estrella = step(.985, z3) * bulto, desenfoque = abs(hondo - .82);
  filo = mix(.55, .05, clamp(desenfoque * 1.3, 0., 1.));
  gl_PointSize = dpr * (R > 60. * dpr ? 1.05 + 1.05 * z3 * z3 + 1.5 * estrella + .9 * vena * bulto + 1.1 * sola : 1.) * cerca * (.70 + .45 * hondo + .8 * desenfoque * bulto);
  tinta = mix(otro, color, hondo * .75 + z2 * .25) * brillo * (.09 + .50 * hondo * hondo + .20 * activa + .5 * estrella) * (.7 + .6 * z1) * relieve * max(luz, .12);
}`;

// La red de adentro: neuronas unidas a las que tienen más cerca, y chispas que van de una a otra.
const RED = `#version 300 es
precision highp float;
in vec4 b;                 // dónde está, y en qué punta de la unión
in vec2 c;                 // cuándo le toca la chispa, y cuánto brilla
uniform float T, R, dpr, giro, brillo, red, impulso, neurona;
uniform vec2 centro, lienzo;
uniform vec3 color, otro;
out vec3 tinta;
out float punta, turno, fuerza;
${COMUN}
void main() {
  float brilla;
  vec3 v = vivir(girar(b.xyz * (1. + .025 * onda(b.xyz, T * .55)), giro), brilla);
  float cerca = 2.6 / (2.6 - v.z * .75), hondo = clamp(v.z * .5 + .5, 0., 1.);
  gl_Position = vec4((centro + v.xy * vec2(1., -1.) * R * cerca) / lienzo * vec2(2., -2.) + vec2(-1., 1.), 0., 1.);
  gl_PointSize = dpr * (3. + 3.5 * c.y) * cerca * max(1., R / (150. * dpr));
  punta = b.w;
  turno = fract(impulso * (.6 + .8 * c.y) + c.x);
  fuerza = red * brillo * (.25 + .75 * hondo) * (1. + brilla);
  tinta = mix(otro, color, .35 + .65 * hondo);
}`;
// Cada punto lleva la opacidad de su luz. Con opacidad cero se veía igual en casi todos los monitores, pero en los que Windows convierte los colores
// (HDR, o un perfil de color propio) el círculo entero desaparecía: para convertir se divide por la opacidad.
const LUCIENTE = "vec4 luciente(vec3 c) { return vec4(c, clamp(max(c.r, max(c.g, c.b)), 0., 1.)); }\n";
const CHISPA = `#version 300 es
precision mediump float;
in vec3 tinta;
in float punta, turno, fuerza;
uniform float neurona;
out vec4 sale;
${LUCIENTE}void main() {
  float d = (punta - turno * 1.8 + .4) * 6., chispa = exp(-d * d), late = exp(-turno * 7.);
  float luz = neurona > .5 ? smoothstep(1., .0, length(gl_PointCoord - .5) * 2.) * (.10 + .30 * late) : .13 + 1.1 * chispa;
  sale = luciente(mix(tinta, vec3(1., .86, .78), neurona > .5 ? late * .5 : chispa * .6) * luz * fuerza);
}`;

const TROZOS = `#version 300 es
precision mediump float;
in vec3 tinta;
in float filo;
out vec4 sale;
${LUCIENTE}void main() {
  float d = length(gl_PointCoord - .5) * 2.;
  sale = luciente(tinta * smoothstep(1., filo, d));
}`;

// El resplandor de atrás. El granito evita que se vean escalones en los tonos oscuros.
const PLANO = `#version 300 es
void main() { gl_Position = vec4(vec2(gl_VertexID == 1 ? 3. : -1., gl_VertexID == 2 ? 3. : -1.), 0., 1.); }`;
const RESPLANDOR = `#version 300 es
precision highp float;
uniform vec2 centro, lienzo;
uniform float R, brillo, nivel;
uniform vec3 color, otro;
out vec4 sale;
${LUCIENTE}void main() {
  vec2 q = vec2(gl_FragCoord.x, lienzo.y - gl_FragCoord.y);
  float d = length(q - centro) / R;
  float luz = (exp(-d * d * 1.1) * (.15 + .10 * nivel) + exp(-d * 1.05) * .12) * smoothstep(1.94, .9, d);
  float grano = fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453);
  sale = luciente(mix(otro, color, exp(-d)) * luz * brillo + grano / 255. * step(d, 1.9));
}`;

// La luz de adentro: una nube que se mueve despacio y se enciende con la voz. Se mira por capas, de atrás hacia adelante.
const NUBE = `#version 300 es
precision highp float;
uniform vec2 lienzo;
uniform float T, R, giro, brillo, nivel, nucleo, energia;
uniform vec2 inclina;
uniform vec3 color, otro;
out vec4 guarda;
${RUIDO}
void main() {
  vec2 q = (gl_FragCoord.xy - lienzo * .5) / R;
  float r2 = dot(q, q);
  guarda = vec4(0.);
  if (r2 > 1. || nucleo < .01) return;
  float medio = sqrt(1. - r2), c = cos(giro + inclina.y), s = sin(giro + inclina.y), humo = 0., hilo = 0.;
  float corre = azar3(vec3(gl_FragCoord.xy, 3.)) * .9;          // cada píxel empieza un poco corrido: no se ven las capas
  for (int i = 0; i < 18; i++) {
    float z = medio * ((float(i) + corre) / 9. - 1.);
    vec3 p = vec3(q, z);
    float r = length(p);
    p = vec3(p.x * c - p.z * s, p.y, p.z * c + p.x * s);
    vec3 e = p * 2.1 + vec3(0., -T * .17, T * .08);
    float dobla = ruido(e * .9 + T * .09), n = ruido(e + 2.1 * dobla), fino = ruido(e * 2.9 + 2.6 * dobla - T * .15);
    float cae = smoothstep(.98, .30, r), cerca = .35 + .65 * (z * .5 + .5);
    float f = pow(1. - abs(2. * n - 1.), 10.) * (.35 + .9 * fino);
    hilo += f * cae * cerca;
    humo += smoothstep(.45, .85, n * .7 + fino * .3) * cae * cerca;
  }
  float late = 1. + .10 * sin(T * 1.7) + .06 * sin(T * 4.1), r = sqrt(r2);
  float corazon = exp(-r2 * 70. / (1. + 3. * nivel)) * (.55 + 1.1 * nivel + .5 * energia) + exp(-r * (6.5 - 2. * nivel)) * (.30 + .55 * nivel);
  vec3 vivo = mix(otro, color, .6);
  vec3 luz = otro * humo * .050 + vivo * hilo * (.115 + .06 * energia) + mix(color, vec3(1.), .35) * corazon * late * .62;
  guarda = vec4(luz * brillo * nucleo * (1. + .45 * nivel), 1.);
}`;
// Los rayos: nacen en el corazón y llegan a la superficie. Cada uno es una cinta finita que se dobla con el ruido.
const RAYO = `#version 300 es
precision highp float;
uniform float T, R, nivel, brillo, rayos, nucleo, oyendo;
uniform vec2 centro, lienzo, inclina;
uniform vec4 mano;
uniform vec3 color, otro;
out vec3 tinta;
out float lado;
${RUIDO}${PUNTA}
vec3 camino(float t, float k, vec3 e) {
  vec3 u = normalize(cross(e, vec3(.31, .87, .39))), w = cross(e, u);
  float curva = sin(t * 3.14159), z = k * 11.3;
  vec2 d = curva * .46 * (vec2(ruido(vec3(t * 2.3, z, T * .8)), ruido(vec3(t * 2.3, z + 40., T * .8))) - .5)
         + (.05 + .10 * curva) * (vec2(ruido(vec3(t * 9., z + 7., T * 2.6)), ruido(vec3(t * 9., z + 70., T * 2.6))) - .5) * smoothstep(0., .15, t);
  return e * mix(.05, .985, t) + u * d.x + w * d.y;
}
vec2 enPantalla(vec3 v) {
  float a = cos(inclina.x), b = sin(inclina.x);
  v = vec3(v.x, v.y * a - v.z * b, v.y * b + v.z * a);
  return centro + v.xy * vec2(1., -1.) * R * 2.6 / (2.6 - v.z * .75);
}
void main() {
  float k = float(gl_InstanceID), t = float(gl_VertexID / 2) / float(${TRAMOS}), cuanto = vida(k, T, mano, rayos) * nucleo;
  lado = float(gl_VertexID % 2) * 2. - 1.;
  vec3 e = punta(k, T, mano), v = camino(t, k, e);
  vec2 aca = enPantalla(v), va = enPantalla(camino(t + .012, k, e)) - aca;
  va /= max(length(va), .001);
  float ancho = max(1.15, R * (.0065 + .010 * (1. - t))) * (.6 + .6 * cuanto) * 1.7;
  aca += vec2(-va.y, va.x) * lado * ancho;
  gl_Position = vec4(aca / lienzo * vec2(2., -2.) + vec2(-1., 1.), 0., 1.);
  if (cuanto < .02) gl_Position = vec4(2., 2., 0., 1.);
  float h = azar3(vec3(k, 2.2, 6.6)), viaja = fract(T * (.55 + .5 * h) + h), en = mix(viaja, 1. - viaja, oyendo) - t;
  float chispa = exp(-en * en * 90.), hondo = .45 + .55 * clamp(v.z * .5 + .5, 0., 1.);
  tinta = mix(mix(otro, color, .7), vec3(1., .93, .90), .25 + .5 * chispa) * cuanto * hondo * brillo * (.62 + 1.5 * chispa + .7 * nivel) * smoothstep(0., .06, t);
}`;
const CINTA = `#version 300 es
precision highp float;
in vec3 tinta;
in float lado;
out vec4 sale;
${LUCIENTE}void main() { float d = lado * lado; sale = luciente(tinta * (exp(-d * 9.) + .22 * (1. - d))); }`;
// El polvo de alrededor: tres anillos inclinados, cada uno con una cabeza que deja cola. Atrás de la bola casi no se ve.
const ANILLOS = `#version 300 es
precision highp float;
uniform float T, R, dpr, brillo, energia, nivel, polvo;
uniform vec2 centro, lienzo, inclina;
uniform vec3 color, otro;
out vec3 tinta;
out float filo;
${RUIDO}
void main() {
  float i = float(gl_VertexID), k = mod(i, 3.), h1 = azar3(vec3(i, 1.7, 4.1)), h2 = azar3(vec3(i, 6.3, 9.7)), h3 = azar3(vec3(i, 8.9, 2.3)), h4 = azar3(vec3(i, 3.3, 5.9));
  float sentido = k < 1.5 ? 1. : -1., g = h1 * 6.2831853 + sentido * T * (.16 + .05 * k) * (.8 + .4 * h2);
  float r = 1.24 + .17 * k + (h2 + h3 - 1.) * (.022 + .03 * k) + .04 * sin(g * 3. + T * .6) + .05 * nivel;
  vec3 v = vec3(cos(g) * r, (h4 - .5) * .035, sin(g) * r);
  float a = .30 + .52 * k + .06 * sin(T * .2 + k), b = -.42 + .85 * k + .05 * sin(T * .17 + k * 2.);   // cómo se inclina cada uno
  v = vec3(v.x, v.y * cos(a) - v.z * sin(a), v.y * sin(a) + v.z * cos(a));
  v = vec3(v.x * cos(b) - v.y * sin(b), v.x * sin(b) + v.y * cos(b), v.z);
  a = inclina.x * 1.5; b = inclina.y * 1.5;
  v = vec3(v.x, v.y * cos(a) - v.z * sin(a), v.y * sin(a) + v.z * cos(a));
  v = vec3(v.x * cos(b) + v.z * sin(b), v.y, v.z * cos(b) - v.x * sin(b));
  float cerca = 2.6 / (2.6 - v.z * .62), tapa = v.z < 0. ? smoothstep(.90, 1.06, length(v.xy)) : 1.;
  gl_Position = vec4((centro + v.xy * vec2(1., -1.) * R * cerca) / lienzo * vec2(2., -2.) + vec2(-1., 1.), 0., 1.);
  float cola = fract(sentido * (T * (.10 + .10 * energia) * (1. + .3 * k) + k * .37 - h1 * 1.) );
  cola = exp(-cola * 6.);
  gl_PointSize = dpr * (.9 + 1.3 * h3 * h3 + 1.6 * cola * h4) * cerca;
  filo = .25;
  tinta = mix(otro, color, .3 + .7 * h2) * brillo * polvo * (.17 + .34 * h3 * h3 + 2.1 * cola * (.4 + .6 * h4)) * (.45 + .55 * clamp(v.z * .5 + .5, 0., 1.)) * (.12 + .88 * tapa);
}`;
// Se queda con lo que más brilla y lo desparrama, en un lienzo chico: así cuesta poco.
const DESPARRAMA = `#version 300 es
precision highp float;
uniform sampler2D de;
uniform vec2 paso;
uniform float corta;
out vec4 guarda;
void main() {
  vec2 lugar = gl_FragCoord.xy / vec2(textureSize(de, 0)) * (corta > 0. ? vec2(4.) : vec2(1.));
  if (corta > 0.) {
    vec2 u = 1. / vec2(textureSize(de, 0));
    vec3 c = (texture(de, lugar + u * vec2(-1., -1.)).rgb + texture(de, lugar + u * vec2(1., -1.)).rgb + texture(de, lugar + u * vec2(-1., 1.)).rgb + texture(de, lugar + u * vec2(1., 1.)).rgb) * .25;
    float mas = max(c.r, max(c.g, c.b));
    guarda = vec4(c * smoothstep(corta * .3, corta * 1.6, mas) * min(1., .9 / max(mas, .001)), 1.);  // un punto muy brillante no hace una mancha
    return;
  }
  vec3 c = texture(de, lugar).rgb * .1964826;
  c += (texture(de, lugar + paso * 1.4117647).rgb + texture(de, lugar - paso * 1.4117647).rgb) * .2969069;
  c += (texture(de, lugar + paso * 3.2941176).rgb + texture(de, lugar - paso * 3.2941176).rgb) * .0944704;
  c += (texture(de, lugar + paso * 5.1764706).rgb + texture(de, lugar - paso * 5.1764706).rgb) * .0103814;
  guarda = vec4(c, 1.);
}`;
const ESTELA = `#version 300 es
precision highp float;
uniform sampler2D nitido, antes;
uniform vec2 lienzo;
uniform float queda;
out vec4 guarda;
void main() {
  vec2 lugar = gl_FragCoord.xy / lienzo;
  vec3 c = texture(nitido, lugar).rgb, v = texture(antes, lugar).rgb;
  c *= min(1., 1.1 / max(max(c.r, max(c.g, c.b)), .001));
  v *= queda * mix(vec3(1.), v / max(max(v.r, max(v.g, v.b)), .001), .16);  // al apagarse toma más color, y no se va al gris
  guarda = vec4(max(max(c, v), 0.), 1.);
}`;
const JUNTA = `#version 300 es
precision highp float;
uniform sampler2D nitido, nube, brillos, estela;
uniform vec2 lienzo;
out vec4 sale;
${LUCIENTE}void main() {
  vec2 lugar = gl_FragCoord.xy / lienzo;
  vec3 n = texture(nitido, lugar).rgb, c = n + max(texture(estela, lugar).rgb - n, 0.) * .34 + texture(nube, lugar).rgb + texture(brillos, lugar).rgb * .80;
  c *= smoothstep(1., .84, length(lugar * 2. - 1.));  // se apaga antes del borde del lienzo, para que no se note que es cuadrado
  float mas = max(c.r, max(c.g, c.b)), queda = mas < .55 ? mas : .55 + .45 * (1. - exp(-(mas - .55) / .45));  // lo muy brillante no se quema de golpe
  c = mix(c / max(mas, .0001), vec3(1.), .42 * smoothstep(1.2, 5.5, mas)) * queda;
  float grano = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
  sale = luciente(max(c + (grano - .5) / 255. * step(.002, mas), 0.));
}`;

// Sesenta marcas alrededor: cuentan los segundos y, al escuchar o hablar, se estiran con el sonido.
const MARCAS = `#version 300 es
precision highp float;
uniform vec2 centro, lienzo;
uniform float R, segundo, nivel, vivo, T;
uniform vec3 color;
out vec3 tinta;
float azar(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
void main() {
  float i = float(gl_VertexID / 2), punta = float(gl_VertexID % 2), g = i / 60. * 6.2831853;
  float mayor = mod(i, 5.) < .5 ? 1. : 0.;
  float largo = .035 + .03 * mayor + vivo * nivel * .26 * (.35 + .65 * azar(i + floor(T * 14.)));
  float r = R * (1.42 + punta * largo);
  vec2 q = centro + vec2(sin(g), -cos(g)) * r;
  gl_Position = vec4(q / lienzo * vec2(2., -2.) + vec2(-1., 1.), 0., 1.);
  float hace = mod(segundo - i + 60., 60.);
  tinta = color * (.13 + .10 * mayor + .85 * exp(-hace * .55) * step(0., segundo) + vivo * nivel * .5);
}`;
const LINEA = `#version 300 es
precision mediump float;
in vec3 tinta;
out vec4 sale;
${LUCIENTE}void main() { sale = luciente(tinta); }`;

function programa(gl, v, f) {
  const p = gl.createProgram();
  for (const [tipo, codigo] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) {
    const s = gl.createShader(tipo);
    gl.shaderSource(s, codigo);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
  const lugares = {};
  return {p, u: n => lugares[n] ??= gl.getUniformLocation(p, n)};
}

/** Las uniones de la red: cada neurona con sus tres vecinas. Son dos puntas por unión: {x, y, z, punta, turno, brillo}. */
function uniones() {
  const azar = n => { const x = Math.sin(n * 91.3458) * 47453.5453; return x - Math.floor(x); }, salen = [];
  const son = Array.from({length: NEURONAS}, (_, i) => {
    const y = 1 - 2 * (i + .5) / NEURONAS, r = Math.sqrt(1 - y * y), g = i * 2.39996323, lejos = .42 + .54 * Math.sqrt(azar(i + 1));
    return [r * Math.cos(g) * lejos, y * lejos, r * Math.sin(g) * lejos];
  });
  son.forEach((n, i) => {
    const vecinas = son.map((m, k) => [Math.hypot(n[0] - m[0], n[1] - m[1], n[2] - m[2]), k]).filter(([, k]) => k !== i).sort((x, y) => x[0] - y[0]).slice(0, 3);
    for (const [, k] of vecinas) {
      const cuando = azar(i * 7 + k), cuanto = azar(i * 3 + k * 5);
      salen.push(...n, 0, cuando, cuanto, ...son[k], 1, cuando, cuanto);
    }
  });
  return new Float32Array(salen);
}

export class Orbe {
  constructor(lienzo) {
    this.lienzo = lienzo;
    this.modo = MODOS.reposo;
    this.estilo = ESTILOS.constelacion;
    this.tono = null;      // null: los colores de fábrica
    this.nombre = "reposo";
    this.pesos = FORMAS.map(f => f === "esfera" ? 1 : 0);
    this.color = [...this.modo.color];
    this.otro = [...this.modo.otro];
    this.giro = 0;
    this.velocidad = this.modo.giro;
    this.brillo = 0;       // aparece de a poco
    this.nivel = 0;        // qué tan fuerte suena la voz, de 0 a 1
    this.voces = new Float32Array(VOCES);
    this.pide = 0;
    this.suena = this.oyendo = this.cambio = this.nucleo = this.rayos = this.energia = this.polvo = 0;
    this.golpes = Array.from({length: GOLPES}, () => ({de: [0, 0, 1], hace: -1}));
    this.mano = {x: 0, y: 0, cuanto: 0, quiere: 0};
    this.inclina = [0, 0];
    this.impulsoGiro = 0;  // lo que le queda de cuando la hicieron girar
    this.estalla = this.llega = 0;
    this.calidad = 1;      // baja sola si la placa no llega
    this.lentos = this.bien = 0;
    this.paciencia = 20;   // segundos sin tropiezos antes de volver a subirla
    this.proxima = 6;      // cada tanto, quieta, la recorre una onda suave
    this.fuente = () => 0;  // de dónde sale ese nivel
    this.vivo = 0;
    this.red = 0;          // cuánto se ve la red de adentro
    this.impulso = 0;      // por dónde van sus chispas
    this.mezcla = 1;       // del dibujo de antes al de ahora
    this.vueltas = 0;
    this.trazo = new Float32Array(PUNTOS * 4);
    this.aire = 1;         // cuánto creció, en las pausas para respirar
    this.soplo = null;
    this.lugar = null;     // sobre qué elemento flota
    this.cuadros = 60;
    this.quieto = false;
    this.tapado = false;   // si hay otra ventana encima: dibujar sería gastar por nada
    this.turno = this.lado = 0;
    this.antes = this.tiempo = 0;
    this.vistos = 0;
    this.atar(lienzo);
    addEventListener("resize", () => this.despertar());
    document.addEventListener("visibilitychange", () => this.despertar());
    addEventListener("focus", () => this.despertar());
    this.cuadro = this.cuadro.bind(this);
    this.armar();
  }

  atar(lienzo) {
    this.lienzo = lienzo;
    lienzo.addEventListener("webglcontextlost", e => { e.preventDefault(); if (lienzo === this.lienzo) this.sinPlaca(); });
    lienzo.addEventListener("webglcontextrestored", () => lienzo === this.lienzo && this.armar());
  }

  /** La placa se reinició o está llena, por ejemplo con un juego: mientras tanto hay un círculo simple, y se vuelve a intentar con un lienzo nuevo. */
  sinPlaca() {
    this.gl = null;
    this.placa(false);
    clearTimeout(this.otra);
    this.espera = Math.min(60000, (this.espera || 1500) * 2);
    this.otra = setTimeout(() => {
      const nuevo = this.lienzo.cloneNode();
      this.lienzo.replaceWith(nuevo);
      this.lado = 0;
      this.atar(nuevo);
      this.armar();
    }, this.espera);
  }

  /** Si la placa puede dibujarlo. Sin ella queda a la vista el círculo simple. */
  placa(anda) { document.body.classList.toggle("sin-orbe", !anda); }

  armar() {
    clearTimeout(this.otra);
    try {
      const gl = this.lienzo.getContext("webgl2", {alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: "low-power"});
      if (!gl || gl.isContextLost()) return this.sinPlaca();
      this.preparar(gl);
      this.gl = gl;
    } catch (e) {
      console.warn("No pude dibujar el círculo:", e);
      return this.sinPlaca();
    }
    this.espera = 0;
    this.placa(true);
    this.despertar();
  }

  preparar(gl) {
    const datos = new Float32Array(PUNTOS * 4);
    for (let i = 0; i < PUNTOS; i++) {
      // En orden mezclado: al dibujar solo una parte, la esfera sigue pareja.
      const k = (i * 5381) % PUNTOS, y = 1 - 2 * (k + .5) / PUNTOS, r = Math.sqrt(1 - y * y), g = k * 2.39996323;
      datos.set([r * Math.cos(g), y, r * Math.sin(g), (k * .61803399) % 1], i * 4);
    }
    this.puntos = programa(gl, VERTICES, TROZOS);
    this.fondo = programa(gl, PLANO, RESPLANDOR);
    this.marcas = programa(gl, MARCAS, LINEA);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, datos, gl.STATIC_DRAW);
    const a = gl.getAttribLocation(this.puntos.p, "a");
    this.nube = programa(gl, PLANO, NUBE);
    this.desparrama = programa(gl, PLANO, DESPARRAMA);
    this.rayo = programa(gl, RAYO, CINTA);
    this.anillos = programa(gl, ANILLOS, TROZOS);
    this.conEstela = programa(gl, PLANO, ESTELA);
    this.junta = programa(gl, PLANO, JUNTA);
    this.fino = !!(gl.getExtension("EXT_color_buffer_half_float") || gl.getExtension("EXT_color_buffer_float"));
    this.lienzos = null;
    this.conPuntos = gl.createVertexArray();
    gl.bindVertexArray(this.conPuntos);
    gl.enableVertexAttribArray(a);
    gl.vertexAttribPointer(a, 4, gl.FLOAT, false, 0, 0);
    this.trazos = ["d0", "d1"].map(nombre => {
      const lugar = gl.getAttribLocation(this.puntos.p, nombre), guarda = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, guarda);
      gl.bufferData(gl.ARRAY_BUFFER, this.trazo, gl.DYNAMIC_DRAW);
      gl.enableVertexAttribArray(lugar);
      gl.vertexAttribPointer(lugar, 4, gl.FLOAT, false, 0, 0);
      return guarda;
    });
    this.neuronas = programa(gl, RED, CHISPA);
    const red = uniones();
    this.puntas = red.length / 6;
    this.conRed = gl.createVertexArray();
    gl.bindVertexArray(this.conRed);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, red, gl.STATIC_DRAW);
    for (const [nombre, cuantos, desde] of [["b", 4, 0], ["c", 2, 16]]) {
      const lugar = gl.getAttribLocation(this.neuronas.p, nombre);
      gl.enableVertexAttribArray(lugar);
      gl.vertexAttribPointer(lugar, cuantos, gl.FLOAT, false, 24, desde);
    }
    this.sinPuntos = gl.createVertexArray();
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
  }

  /** Los lienzos donde se arma antes de mostrarla: la imagen, la nube a la mitad y los brillos a la cuarta parte. */
  preparados(lado) {
    if (this.lienzos?.lado === lado) return this.lienzos;
    const gl = this.gl, viejos = this.lienzos;
    if (viejos) for (const x of viejos.todos) { gl.deleteTexture(x.imagen); gl.deleteFramebuffer(x.donde); }
    const uno = l => {
      const imagen = gl.createTexture(), donde = gl.createFramebuffer();
      gl.bindTexture(gl.TEXTURE_2D, imagen);
      gl.texImage2D(gl.TEXTURE_2D, 0, this.fino ? gl.RGBA16F : gl.RGBA8, l, l, 0, gl.RGBA, this.fino ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
      for (const [que, como] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, que, como);
      gl.bindFramebuffer(gl.FRAMEBUFFER, donde);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, imagen, 0);
      if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) throw new Error("la placa no deja armar la imagen");
      return {imagen, donde, l};
    };
    const nitido = uno(lado), nube = uno(lado / 2), a = uno(lado / 4), b = uno(lado / 4), va = uno(lado / 2), viene = uno(lado / 2);
    return this.lienzos = {lado, nitido, nube, a, b, va, viene, todos: [nitido, nube, a, b, va, viene]};
  }

  // ---------- Cómo reacciona ----------

  /** Dónde está el mouse, en la ventana. De cerca la superficie se levanta; de lejos apenas se inclina para mirarlo. */
  apuntar(x, y) {
    const caja = this.tapado || this.quieto || this.nombre === "respira" ? null : this.lugar?.getBoundingClientRect();
    if (!caja?.width) return this.irse();
    const r = Math.min(caja.width, caja.height) * .315;
    this.mano.x = (x - caja.left - caja.width / 2) / r;
    this.mano.y = -(y - caja.top - caja.height / 2) / r;
    this.mano.quiere = Math.hypot(this.mano.x, this.mano.y) < 1.25 ? 1 : 0;
    if (this.mano.quiere) this.despertar();
  }

  irse() { this.mano.quiere = 0; }

  /** Ese lugar de la ventana, sobre la superficie que se ve. */
  enLaBola() {
    const {x, y} = this.mano, d = Math.hypot(x, y);
    return d < .98 ? [x, y, Math.sqrt(1 - d * d)] : [x / d, y / d, 0];
  }

  /** Una onda que sale de ahí y le da la vuelta. */
  golpear(de = this.enLaBola()) {
    if (this.quieto || this.nombre === "respira") return;
    const g = this.golpes.reduce((a, b) => (a.hace < 0 ? 99 : a.hace) >= (b.hace < 0 ? 99 : b.hace) ? a : b);
    Object.assign(g, {de, hace: 0});
    this.despertar();
  }

  /** La hacen girar arrastrándola: sigue sola un rato. */
  arrastrar(dx, dy) {
    this.impulsoGiro = Math.max(-9, Math.min(9, dx * .35));
    this.giro += dx * .006;
    this.inclina[0] = Math.max(-1.1, Math.min(1.1, this.inclina[0] + dy * .005));
    this.despertar();
  }

  /** Le mandaron un mensaje: unas chispas entran desde abajo. */
  recibir() { if (!this.quieto && !this.tapado) { this.llega = .001; this.despertar(); } }

  /** Terminó algo: chispas para todos lados. */
  festejar() { if (!this.quieto) { this.estalla = .001; this.golpear([0, 0, 1]); } }

  /** Un paso de todo lo que reacciona. */
  mover(dt) {
    const m = this.mano;
    m.cuanto += (m.quiere - m.cuanto) * (1 - Math.exp(-dt * 7));
    const mira = this.quieto ? 0 : 1, lejos = Math.max(1, Math.hypot(m.x, m.y));
    this.inclina[0] += (-m.y / lejos * .22 * mira - this.inclina[0]) * (1 - Math.exp(-dt * 2.6));
    this.inclina[1] += (m.x / lejos * .28 * mira - this.inclina[1]) * (1 - Math.exp(-dt * 2.6));
    this.giro += this.impulsoGiro * dt;
    this.impulsoGiro *= Math.exp(-dt * 1.4);
    for (const g of this.golpes) if (g.hace >= 0 && (g.hace += dt) > 2.4) g.hace = -1;
    this.cambio *= Math.exp(-dt * 3.4);
    for (const [cual, dura] of [["estalla", 1.5], ["llega", 1.1]]) if (this[cual] && (this[cual] += dt / dura) >= 1) this[cual] = 0;
    for (this.pide += dt; this.pide > .018; this.pide -= .018) { this.voces.copyWithin(1, 0); this.voces[0] = this.nivel; }
    if (this.nombre === "reposo" && !this.quieto && (this.proxima -= dt) < 0) {
      this.proxima = 7 + Math.random() * 8;
      const g = Math.random() * 6.28;
      this.golpes[0].hace < 0 && Object.assign(this.golpes[0], {de: [Math.cos(g) * .8, Math.sin(g) * .8, .6], hace: .45});
    }
  }

  /** Si la placa no llega, menos detalle antes que ir a los saltos. Puede ser por un rato, mientras piensa el modelo: después vuelve a probar, cada vez más espaciado. */
  medir(dt) {
    if (this.ritmo() < 50 || document.hidden) return;
    this.lentos = Math.max(0, this.lentos + (dt > .030 ? 1 : -.25));
    if (this.lentos > 40 && this.calidad > .3) {
      this.calidad = this.calidad > .8 ? .6 : .3;
      this.lentos = this.bien = 0;
      this.paciencia = Math.min(600, this.paciencia * 2);
    } else if (this.calidad < 1 && !this.lentos && (this.bien += dt) > this.paciencia) {
      this.calidad = this.calidad < .5 ? .6 : 1;
      this.bien = 0;
    }
  }

  /** Lo que eligió el usuario en Ajustes. */
  vestir({"circulo.estilo": estilo, "circulo.color": color}) {
    this.estilo = ESTILOS[estilo] || ESTILOS.constelacion;
    this.tono = COLORES[color]?.tono || null;
    this.despertar();
  }

  poner(modo) {
    if (modo === this.nombre) return;
    this.nombre = modo;
    this.modo = MODOS[modo];
    if (this.modo.trazos) this.trazar(this.modo);
    if (!this.quieto) this.cambio = Math.min(1, this.cambio + .8);
    if (modo === "listo" || modo === "logro") this.festejar();
    this.despertar();
  }

  /** Si ya había un dibujo, los puntos viajan de uno al otro. */
  trazar(m) {
    const antes = this.trazo, viaja = this.pesos[DIBUJO] > .1, gl = this.gl;
    this.trazo = m.puntos ??= repartir(m.trazos, PUNTOS);
    this.mezcla = viaja ? 0 : 1;
    if (!viaja) this.vueltas = 0;
    if (!gl) return;
    [viaja ? antes : this.trazo, this.trazo].forEach((datos, i) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, this.trazos[i]);
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, datos);
    });
  }

  /** Crece o se achica hasta ese tamaño, en esos segundos: para respirar con él. */
  respirar(tamano, segundos) {
    this.soplo = {de: this.aire, a: tamano, desde: performance.now(), dura: segundos * 1000};
    this.despertar();
    this.hasta = Math.max(this.hasta, performance.now() + segundos * 1000 + 300);
  }

  /** Lo tocaron: se hunde y vuelve con un rebote. */
  tocar() {
    if (this.quieto || this.nombre === "respira") return;
    clearTimeout(this.vuelta);
    this.respirar(.9, .09);
    this.vuelta = setTimeout(() => { this.respirar(1.08, .16); this.vuelta = setTimeout(() => { this.respirar(.98, .14); this.vuelta = setTimeout(() => this.nombre !== "respira" && this.respirar(1, .16), 140); }, 160); }, 90);
  }

  /** Un latido corto: terminó algo. */
  latir() {
    if (this.quieto || this.nombre === "respira") return;
    this.respirar(1.12, .22);
    clearTimeout(this.vuelta);
    this.vuelta = setTimeout(() => this.nombre !== "respira" && this.respirar(1, .6), 240);
  }

  /** Flota sobre ese elemento. Si cambia, vuela hasta el nuevo. */
  sobre(elemento) { this.lugar = elemento; this.despertar(); }

  /** Con la animación detenida, dibuja un momento más para llegar a la forma nueva. */
  despertar() {
    this.hasta = performance.now() + 1600;
    if (!this.turno) this.seguir();
  }

  tapar(si) {
    this.tapado = si;
    if (!si) this.despertar();
  }

  ritmo() {
    if (document.hidden) return 0;
    if (this.tapado) return performance.now() < this.hasta ? 30 : 0;  // alcanza para que nunca quede sin dibujar
    if (this.quieto) return performance.now() < this.hasta ? 30 : 0;
    if (this.ahorro && TRANQUILOS.includes(this.nombre) && performance.now() >= this.hasta)
      return Math.min(this.cuadros, document.hasFocus() ? 12 : 5);
    if (TRANQUILOS.includes(this.nombre) && performance.now() >= this.hasta) return Math.min(this.cuadros, document.hasFocus() ? 30 : 10);
    return this.cuadros;
  }

  /** Pide el próximo cuadro recién cuando toca: pedirlo en cada refresco despierta a la placa aunque no haya nada que dibujar. */
  seguir() {
    const ritmo = this.gl ? this.ritmo() : 0;
    this.turno = ritmo && setTimeout(() => requestAnimationFrame(this.cuadro), Math.max(0, 1000 / ritmo - 6));
  }

  cuadro(t) {
    this.seguir();
    if (!this.gl || !this.turno) return;
    const dt = Math.min((t - this.antes) / 1000, .1);
    this.antes = t;
    this.tiempo += dt;
    this.vistos++;
    this.medir(dt);
    this.dibujar(dt);
  }

  dibujar(dt) {
    const gl = this.gl, dpr = this.dpr || devicePixelRatio, m = this.modo;
    const suave = 1 - Math.exp(-dt * 5), hacia = (a, b, s = suave) => a + (b - a) * s, suena = this.fuente();
    this.pesos = this.pesos.map((v, i) => hacia(v, FORMAS[i] === m.forma ? 1 : 0));
    const tono = AVISAN.includes(this.nombre) ? null : this.tono, color = tenir(m.color, tono), otro = tenir(m.otro, tono), {estilo} = this;
    this.color = this.color.map((v, i) => hacia(v, color[i]));
    this.otro = this.otro.map((v, i) => hacia(v, otro[i]));
    this.velocidad = hacia(this.velocidad, m.giro);
    this.brillo = hacia(this.brillo, m.brillo, 1 - Math.exp(-dt * 2.5));
    this.nivel = hacia(this.nivel, suena, 1 - Math.exp(-dt * (suena > this.nivel ? 22 : 8)));
    this.vivo = hacia(this.vivo, m.forma === "oye" || m.forma === "habla" ? 1 : 0);
    this.suena = this.vivo;
    this.oyendo = hacia(this.oyendo, m.forma === "oye" ? 1 : 0);
    this.nucleo = hacia(this.nucleo, REDONDAS.includes(m.forma) ? 1 : .03);
    const redonda = REDONDAS.includes(m.forma);
    this.energia = hacia(this.energia, Math.min(1, Math.max(0, m.pulso * .9 - .1) + this.nivel * .5 + this.cambio * .5), 1 - Math.exp(-dt * 3));
    this.rayos = hacia(this.rayos, !redonda || m.forma === "punto" ? 0 : this.nombre === "respira" ? 2 : TRANQUILOS.includes(this.nombre) ? 7 : 8 + 6 * m.pulso + 4 * this.nivel, 1 - Math.exp(-dt * 3));
    this.polvo = hacia(this.polvo, m.forma === "punto" ? .15 : redonda ? 1 : .25, 1 - Math.exp(-dt * 3));
    this.mover(dt);
    this.giro += this.velocidad * dt;
    this.red = hacia(this.red, m.red * estilo.red, 1 - Math.exp(-dt * 3));
    this.impulso += m.pulso * dt;
    this.mezcla = hacia(this.mezcla, 1);
    this.vueltas += (m.vueltas || 0) * dt;

    const caja = this.lugar?.getBoundingClientRect();
    if (!caja?.width) return;
    const chico = caja.width < 90;
    const meta = [(caja.left + caja.width / 2) * dpr, (caja.top + caja.height / 2) * dpr,
      Math.min(caja.width, caja.height) * dpr * (chico ? .40 : .315)];
    this.donde = this.donde ? this.donde.map((v, i) => hacia(v, meta[i], 1 - Math.exp(-dt * 7))) : meta;
    if (this.soplo) {
      const {de, a, desde, dura} = this.soplo, parte = Math.min(1, (performance.now() - desde) / dura);
      this.aire = de + (a - de) * (.5 - Math.cos(parte * Math.PI) / 2);
      if (parte === 1) this.soplo = null;
    }
    const [x, y, base] = this.donde, R = base * this.aire, a = new Date(), segundo = a.getSeconds() + a.getMilliseconds() / 1000;
    // De a saltos: mientras vuela o cambia de tamaño no hace falta un lienzo nuevo en cada cuadro.
    const lado = Math.ceil(Math.max(base, meta[2]) * (this.nombre === "respira" ? 1.3 : Math.max(1, this.aire)) * ALCANCE / 64) * 64, medio = lado / 2, {style} = this.lienzo;
    if (lado !== this.lado) {
      this.lado = this.lienzo.width = this.lienzo.height = lado;
      style.width = style.height = `${lado / dpr}px`;
      gl.viewport(0, 0, lado, lado);
    }
    style.transform = `translate(${Math.round(x - medio) / dpr}px, ${Math.round(y - medio) / dpr}px)`;

    gl.clearColor(0, 0, 0, 0);
    const lindo = !chico && this.calidad > .3 && !this.sinLienzos;
    let hojas = null;
    if (lindo) try { hojas = this.preparados(lado); } catch { this.sinLienzos = true; }
    gl.bindFramebuffer(gl.FRAMEBUFFER, hojas ? hojas.nitido.donde : null);
    gl.viewport(0, 0, lado, lado);
    gl.enable(gl.BLEND);
    gl.clear(gl.COLOR_BUFFER_BIT);
    const mano = [...this.enLaBola(), this.mano.cuanto], golpes = this.golpes.flatMap(g => [...g.de, g.hace]);
    const reacciona = q => {
      gl.uniform1fv(q.u("voces"), this.voces);
      gl.uniform1f(q.u("suena"), this.suena);
      gl.uniform1f(q.u("oyendo"), this.oyendo);
      gl.uniform1f(q.u("cambio"), this.cambio);
      gl.uniform4fv(q.u("mano"), mano);
      gl.uniform4fv(q.u("golpes"), golpes);
      gl.uniform2fv(q.u("inclina"), this.inclina);
      gl.uniform1f(q.u("rayos"), this.rayos * estilo.red);
      gl.uniform1f(q.u("energia"), this.energia);
    };
    const comunes = q => {
      gl.useProgram(q.p);
      gl.uniform2f(q.u("centro"), medio, medio);
      gl.uniform2f(q.u("lienzo"), lado, lado);
      gl.uniform1f(q.u("R"), R);
      gl.uniform1f(q.u("nivel"), this.nivel);
      gl.uniform3fv(q.u("color"), this.color);
    };
    gl.bindVertexArray(this.sinPuntos);
    comunes(this.fondo);
    gl.uniform3fv(this.fondo.u("otro"), this.otro);
    gl.uniform1f(this.fondo.u("brillo"), this.brillo * estilo.resplandor * (chico ? .55 : 1));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (R > 70 * dpr && estilo.marcas) {
      comunes(this.marcas);
      gl.uniform1f(this.marcas.u("segundo"), this.quieto ? -1 : segundo);
      gl.uniform1f(this.marcas.u("vivo"), this.vivo);
      gl.uniform1f(this.marcas.u("T"), this.tiempo);
      gl.drawArrays(gl.LINES, 0, 120);
    }
    if (!chico && this.red > .02) {
      const q = this.neuronas;
      gl.bindVertexArray(this.conRed);
      comunes(q);
      reacciona(q);
      gl.uniform3fv(q.u("otro"), this.otro);
      for (const [n, v] of [["T", this.tiempo], ["dpr", dpr], ["giro", this.giro], ["brillo", this.brillo], ["red", this.red], ["impulso", this.impulso]]) gl.uniform1f(q.u(n), v);
      for (const [n, como] of [[0, gl.LINES], [1, gl.POINTS]]) {
        gl.uniform1f(q.u("neurona"), n);
        gl.drawArrays(como, 0, this.puntas);
      }
    }
    if (hojas && estilo.red && this.nucleo > .15) {
      const q = this.rayo;
      gl.bindVertexArray(this.sinPuntos);
      comunes(q);
      reacciona(q);
      gl.uniform3fv(q.u("otro"), this.otro);
      for (const [n, v] of [["T", this.tiempo], ["brillo", this.brillo], ["nucleo", this.nucleo], ["oyendo", this.oyendo]]) gl.uniform1f(q.u(n), v);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, (TRAMOS + 1) * 2, RAYOS);
    }
    if (hojas) {
      const q = this.anillos;
      gl.bindVertexArray(this.sinPuntos);
      comunes(q);
      reacciona(q);
      gl.uniform3fv(q.u("otro"), this.otro);
      for (const [n, v] of [["T", this.tiempo], ["dpr", dpr], ["brillo", this.brillo * Math.min(1.6, estilo.brillo)], ["polvo", this.polvo]]) gl.uniform1f(q.u(n), v);
      gl.drawArrays(gl.POINTS, 0, POLVO * this.calidad);
    }
    gl.bindVertexArray(this.conPuntos);
    comunes(this.puntos);
    reacciona(this.puntos);
    gl.uniform1f(this.puntos.u("estalla"), this.estalla);
    gl.uniform1f(this.puntos.u("llega"), this.llega);
    gl.uniform3fv(this.puntos.u("otro"), this.otro);
    gl.uniform1f(this.puntos.u("T"), this.tiempo);
    gl.uniform1f(this.puntos.u("dpr"), dpr);
    gl.uniform1f(this.puntos.u("giro"), this.giro);
    gl.uniform1f(this.puntos.u("brillo"), this.brillo * estilo.brillo * (chico ? 1.7 : 1));
    gl.uniform1fv(this.puntos.u("p"), this.pesos);
    gl.uniform1f(this.puntos.u("mezcla"), this.mezcla);
    gl.uniform1f(this.puntos.u("vueltas"), this.vueltas);
    gl.drawArrays(gl.POINTS, 0, Math.round(Math.min(PUNTOS, Math.max(700, (R / dpr) ** 2 * (chico ? .42 : 1.1 * this.calidad))) * (DIBUJA.includes(m.forma) ? 1 : estilo.puntos)));
    if (hojas) this.terminar(hojas, lado, R, estilo, dt);
  }

  /** La nube de adentro, el brillo que se derrama, y todo junto al lienzo que se ve. */
  terminar(hojas, lado, R, estilo, dt) {
    const gl = this.gl, {nitido, nube, a, b, va, viene} = hojas;
    gl.bindVertexArray(this.sinPuntos);
    gl.disable(gl.BLEND);
    const en = (donde, q, l) => { gl.bindFramebuffer(gl.FRAMEBUFFER, donde); gl.viewport(0, 0, l, l); gl.useProgram(q.p); };
    const con = (n, imagen, u) => { gl.activeTexture(gl.TEXTURE0 + n); gl.bindTexture(gl.TEXTURE_2D, imagen); gl.uniform1i(u, n); };
    const pinta = () => gl.drawArrays(gl.TRIANGLES, 0, 3);
    let q = this.nube;
    for (let i = 0; i < 4; i++) con(i, null, null);
    en(nube.donde, q, nube.l);
    gl.uniform2f(q.u("lienzo"), nube.l, nube.l);
    for (const [n, v] of [["T", this.tiempo], ["R", R / 2], ["giro", this.giro], ["brillo", this.brillo * estilo.resplandor], ["nivel", this.nivel], ["nucleo", this.nucleo], ["energia", this.energia]]) gl.uniform1f(q.u(n), v);
    gl.uniform2fv(q.u("inclina"), this.inclina);
    gl.uniform3fv(q.u("color"), this.color);
    gl.uniform3fv(q.u("otro"), this.otro);
    pinta();
    q = this.desparrama;
    en(a.donde, q, a.l);
    con(0, nitido.imagen, q.u("de"));
    gl.uniform1f(q.u("corta"), .16);
    gl.uniform2f(q.u("paso"), 0, 0);
    pinta();
    gl.uniform1f(q.u("corta"), 0);
    for (const ancho of [1, 2.2]) for (const [de, hacia, x, y] of [[a, b, ancho, 0], [b, a, 0, ancho]]) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, hacia.donde);
      con(0, de.imagen, q.u("de"));
      gl.uniform2f(q.u("paso"), x / a.l, y / a.l);
      pinta();
    }
    q = this.conEstela;
    en(va.donde, q, va.l);
    gl.uniform2f(q.u("lienzo"), va.l, va.l);
    gl.uniform1f(q.u("queda"), Math.exp(-dt * 8));
    con(0, nitido.imagen, q.u("nitido"));
    con(1, viene.imagen, q.u("antes"));
    pinta();
    [hojas.va, hojas.viene] = [viene, va];
    q = this.junta;
    en(null, q, lado);
    gl.uniform2f(q.u("lienzo"), lado, lado);
    con(0, nitido.imagen, q.u("nitido"));
    con(1, nube.imagen, q.u("nube"));
    con(2, a.imagen, q.u("brillos"));
    con(3, va.imagen, q.u("estela"));
    pinta();
  }
}
