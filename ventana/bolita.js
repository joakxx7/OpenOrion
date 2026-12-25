// La bolita que queda adelante cuando esta ventana no está a la vista. Se dibuja acá, con el mismo círculo, y cada cuadro
// va a windows/bolita.py, que lo pone en la pantalla y atiende el mouse.

import {Borde, LADOS, formaDe} from "./formas.js";
import {al, gustos, mandarCuadro} from "./nucleo.js";
import {Orbe} from "./orbe.js";

const DESPIERTAN = ["atento", "escucha", "entiende", "habla", "permiso", "pregunta"];
const QUIETOS = ["reposo", "juega", "privado", "silencio", "despierta", "fondo"];
const PREGUNTAN = ["permiso", "pregunta"];
const TERMINAN = ["listo", "logro"];
const VUELTA = 2 * Math.PI;
const MARGEN = 1.7;           // igual en windows/bolita.py
const TARDA = 1800;           // milisegundos que se queda después de terminar
const LETRA = 14, RENGLON = 19, ANCHO = 270, RENGLONES = 5;

/** El mismo círculo, sin tocar nada del de la ventana: dibuja solo cuando se lo piden. */
class Chico extends Orbe {
  ritmo() { return 0; }
  vestir(ajustes) { super.vestir({...ajustes, "circulo.estilo": "constelacion"}); }   // en chico, solo el color
  placa() {}
  get sinLienzos() { return true; }   // la bolita ya tiene su vidrio, su nebulosa y sus chispas
  set sinLienzos(_) {}
}

/** Un resorte: llega a su lugar pasándose un poco, como una ventana que salta. */
class Resorte {
  constructor() { this.v = this.x = this.meta = 0; }
  paso(dt) {
    if (!gustos.animar) { this.x = this.meta; this.v = 0; return; }
    const cierra = this.meta === 0;
    for (let k = Math.ceil(dt / .004), t = dt / k; k > 0; k--) {   // de a pasitos: rebota igual aunque la PC esté lenta
      this.v += ((this.meta - this.x) * (cierra ? 500 : 361) - this.v * (cierra ? 45 : 19)) * t;
      this.x = Math.max(0, this.x + this.v * t);
    }
    if (cierra && this.x < .02) this.x = this.v = 0;
    if (Math.abs(this.x - this.meta) < .004 && Math.abs(this.v) < .05) { this.x = this.meta; this.v = 0; }
  }
  get quieto() { return this.x === this.meta && this.v === 0; }
}

/** El texto en renglones que entran en ese ancho. Lo que sobra se corta con puntos. */
export function enRenglones(texto, mide, ancho, maximo = RENGLONES) {
  const salen = [];
  let va = "";
  for (let palabra of texto.split(/\s+/).filter(Boolean)) {
    while (mide(palabra) > ancho && palabra.length > 1) {   // una dirección larguísima
      let n = palabra.length;
      while (n > 1 && mide(palabra.slice(0, n)) > ancho) n--;
      if (va) { salen.push(va); va = ""; }
      salen.push(palabra.slice(0, n));
      palabra = palabra.slice(n);
    }
    const junto = va ? `${va} ${palabra}` : palabra;
    if (mide(junto) > ancho) { salen.push(va); va = palabra; } else va = junto;
  }
  if (va) salen.push(va);
  if (salen.length <= maximo) return salen;
  const cortos = salen.slice(0, maximo);
  let ultimo = cortos[maximo - 1];
  while (ultimo && mide(ultimo + "…") > ancho) ultimo = ultimo.slice(0, -1);
  cortos[maximo - 1] = ultimo.trimEnd() + "…";
  return cortos;
}

export function conectarBolita(datos, escena, voz) {
  const hoja = document.createElement("canvas"), h = hoja.getContext("2d", {willReadFrequently: true});
  const papel = document.createElement("canvas"), g = papel.getContext("2d", {willReadFrequently: true});
  const bola = new Resorte(), globo = new Resorte(), donde = {escala: 1, izquierda: true, encima: false, lleva: false, ...datos.bolita};
  let orbe = null, tapada = false, activa = false, oculta = false, prueba = 0, modo = "reposo", texto = "", dicho = "", nivel = 0;
  let reloj = 0, cada = 0, antes = 0, seFue = 0, mostrada = false, conGlobo = false, enviando = {bola: false, globo: false};
  const ajuste = clave => datos.ajustes[`bolita.${clave}`];

  const quiere = () => performance.now() < prueba ||
    tapada && !oculta && !datos.gaming.activo && ajuste("cuando") !== "nunca" && (activa || ajuste("cuando") === "siempre");

  /** Como los quiere Windows: azul, verde, rojo, y ya multiplicados por la opacidad. */
  function puntos(lienzo, contexto) {
    const d = contexto.getImageData(0, 0, lienzo.width, lienzo.height).data;
    for (let i = 0; i < d.length; i += 4) {
      const a = d[i + 3] / 255, rojo = d[i];
      d[i] = d[i + 2] * a; d[i + 1] *= a; d[i + 2] = rojo * a;
    }
    return d;
  }

  const mouse = {x: 0, y: 0, cerca: 0}, corre = {x: 0, y: 0, lugar: null, t: 0};
  /** Lo que pasa alrededor: el mouse que se acerca, y a qué velocidad la llevan. */
  function sentir({mouse: m, lugar} = {}) {
    if (!m) return;
    const lejos = Math.hypot(...m), t = performance.now();
    mouse.meta = lejos < 6 ? [m[0] / Math.max(1, lejos), m[1] / Math.max(1, lejos), Math.min(1, (6 - lejos) / 4)] : [0, 0, 0];
    if (corre.lugar && t > corre.t) {
      const vx = (lugar[0] - corre.lugar[0]) / (t - corre.t), vy = (lugar[1] - corre.lugar[1]) / (t - corre.t), v = Math.hypot(vx, vy);
      [corre.x, corre.y] = donde.lleva && v > .05 ? [vx / v * Math.min(1, v / 2.2), vy / v * Math.min(1, v / 2.2)] : [0, 0];
    }
    Object.assign(corre, {lugar, t});
  }

  async function mandar(que, lienzo, contexto) {
    if (enviando[que]) return false;   // si va lento se saltea un cuadro, en vez de acumularlos
    enviando[que] = true;
    try {
      const vuelve = await mandarCuadro(lienzo ? puntos(lienzo, contexto) : new Uint8Array(), {que, ancho: lienzo?.width || 0, alto: lienzo?.height || 0, modo});
      if (que === "bola") sentir(vuelve);
    } catch { /* se está cerrando */ } finally { enviando[que] = false; }
    return true;
  }

  /** Cuánto lleva hecho lo que está haciendo, de 0 a 1. Si no se sabe, 0. */
  function avance() {
    const w = escena.actual, pasos = w?.plan?.pasos;
    if (w?.avance?.total > 1) return w.avance.hecho / w.avance.total;
    return pasos?.length > 1 ? pasos.filter(x => x.estado === "hecho").length / pasos.length : 0;
  }

  const contorno = new Borde(), ondas = [];           // los anillos que salen de la bolita: {va: de 0 a 1, fuerza}
  let tiempo = 0, trabaja = 0, habla = 0, hecho = 0, ultima = 0, sacude = 0, destello = 0;

  function dibujarBola(dt, k) {
    const e = donde.escala, lado = ajuste("tamano"), T = Math.round(lado * MARGEN * e), L = lado * e, suave = 1 - Math.exp(-dt * 6);
    if (hoja.width !== T) hoja.width = hoja.height = T;
    // El círculo, al doble de detalle: después se achica y queda nítido
    orbe ??= new Chico(document.createElement("canvas"));
    orbe.fuente = () => escena.sonido();
    orbe.dpr = e * 2;
    orbe.poner(modo);
    orbe.lugar = {getBoundingClientRect: () => ({left: 0, top: 0, width: lado * 1.12, height: lado * 1.12})};
    orbe.donde = null;
    if (orbe.gl) orbe.dibujar(dt);

    const sonido = Math.min(1, escena.sonido()), ocupada = !QUIETOS.includes(modo) && !DESPIERTAN.includes(modo) && !TERMINAN.includes(modo) && !["falla", "cancela", "detenido"].includes(modo);
    const mueve = gustos.animar;
    tiempo += mueve ? dt : 0;
    nivel += (sonido - nivel) * (1 - Math.exp(-dt * (sonido > nivel ? 24 : 9)));
    trabaja += ((ocupada ? 1 : 0) - trabaja) * suave;
    habla += ((modo === "habla" ? 1 : 0) - habla) * suave;
    hecho += ((ocupada ? avance() : 0) - hecho) * suave;
    sacude = Math.max(0, sacude - dt * 2);
    if (mueve && (modo === "escucha" || modo === "atento") && tiempo - ultima > (nivel > .12 ? .38 : 1.1)) { ondas.push({va: 0, fuerza: .35 + .65 * nivel}); ultima = tiempo; }
    for (const o of ondas) o.va += dt * 1.05;
    while (ondas[0]?.va >= 1) ondas.shift();

    if (contorno.poner(formaDe(modo, ajuste("forma")))) { contorno.tocar(1.1, 3); destello = 1; }   // de una forma a otra pasa temblando, con un destello
    destello = Math.max(0, destello - dt * 1.8);
    const [mx, my, mc] = mouse.meta || [0, 0, 0];
    mouse.x += (mx * mc - mouse.x) * suave; mouse.y += (my * mc - mouse.y) * suave; mouse.cerca += (mc - mouse.cerca) * suave;
    if (mueve) contorno.estirar(corre.x, corre.y);
    contorno.paso(dt, tiempo, nivel, mueve);
    contorno.giro = Math.sin(tiempo * .9) * .07 * (1 - trabaja) + Math.sin(tiempo * 1.5) * .16 * trabaja;
    orbe.vestir(datos.ajustes);
    const [R, G, B] = orbe.color.map(v => Math.round(Math.min(1, v) * 255)), tinta = (o, blanco = 0) => `rgba(${[R, G, B].map(v => Math.round(v + (255 - v) * blanco)).join()},${o})`;
    const late = PREGUNTAN.includes(modo) ? .5 + .5 * Math.sin(tiempo * 4.2) : 0, r = L * .43 * (1 + .012 * Math.sin(tiempo * 1.7) + .045 * nivel);
    h.setTransform(1, 0, 0, 1, 0, 0);
    h.clearRect(0, 0, T, T);
    h.globalAlpha = Math.min(1, k * 2.5) * (1 - ajuste("transparencia") / 100);
    h.translate(T / 2 + Math.sin(sacude * 34) * sacude * L * .05, T / 2); h.scale(k, k);
    const cuerpo = contorno.camino(r), raya = (tamano, trazo, ancho) => { h.strokeStyle = trazo; h.lineWidth = ancho; h.stroke(contorno.camino(r * tamano)); };
    const disco = (radio, relleno) => { h.fillStyle = relleno; h.beginPath(); h.arc(0, 0, radio, 0, VUELTA); h.fill(); };
    const manchas = (x, y, radio, ...tonos) => { const g = h.createRadialGradient(x, y, 0, x, y, radio); tonos.forEach(([d, color]) => g.addColorStop(d, color)); return g; };

    // La luz que da alrededor, y las ondas
    const luz = .30 + .5 * nivel + .35 * late + .4 * destello + .22 * mouse.cerca + (donde.encima ? .12 : 0), lejos = r * 1.58, g0 = h.createRadialGradient(0, 0, r * .9, 0, 0, lejos);
    g0.addColorStop(0, tinta(Math.min(.95, luz))); g0.addColorStop(.35, tinta(luz * .35)); g0.addColorStop(1, tinta(0));
    disco(lejos, g0);
    h.shadowColor = "rgba(0,0,0,.5)"; h.shadowBlur = L * .10 * k; h.shadowOffsetY = L * .055 * k; h.fillStyle = "rgb(20,4,7)"; h.fill(cuerpo); h.shadowOffsetY = 0;   // flota: deja sombra
    h.shadowColor = tinta(Math.min(1, .55 + luz)); h.shadowBlur = L * (.07 + .07 * nivel + .05 * late) * k; h.fillStyle = "rgb(20,4,7)"; h.fill(cuerpo); h.shadowBlur = 0;
    for (const o of ondas) if (o.va >= 0) raya(1 + .5 * o.va, tinta(o.fuerza * (1 - o.va) ** 1.6, .25), e * (2.2 - 1.4 * o.va));
    if (habla > .02) {   // su voz, en rayitas alrededor
      h.lineWidth = Math.max(1, 1.6 * e); h.lineCap = "round";
      for (let i = 0; i < 64; i++) {
        const a = i / 64 * VUELTA + contorno.giro, forma = .35 + .65 * Math.abs(Math.sin(i * 1.9 + tiempo * 7) * Math.sin(i * .53 - tiempo * 4.1)), largo = r * (.03 + .36 * nivel * forma) * habla, desde = r * 1.07 * contorno.radio(Math.round(i / 64 * LADOS));
        h.strokeStyle = tinta((.35 + .6 * nivel) * habla, .3);
        h.beginPath(); h.moveTo(Math.cos(a) * desde, Math.sin(a) * desde); h.lineTo(Math.cos(a) * (desde + largo), Math.sin(a) * (desde + largo)); h.stroke();
      }
    }
    // Chispas que le dan vueltas mientras trabaja: pasan por atrás y por adelante
    const chispas = adelante => {
      if (trabaja < .02) return;
      for (let i = 0; i < 3; i++) for (let cola = 0; cola < 9; cola++) {
        const a = tiempo * (2.5 + i * .35) + i * VUELTA / 3 - cola * .075, giro = -.45 + i * .95, x = Math.cos(a) * r * 1.28, y = Math.sin(a) * r * .42;
        if (Math.sin(a) > 0 !== adelante) continue;
        h.fillStyle = tinta(trabaja * (1 - cola / 9) ** 1.5 * (adelante ? .95 : .5), cola ? .35 : .85);
        h.beginPath(); h.arc(x * Math.cos(giro) - y * Math.sin(giro), x * Math.sin(giro) + y * Math.cos(giro), Math.max(.5, e * (2.1 - cola * .17) * (lado / 104)), 0, VUELTA); h.fill();
      }
    };
    chispas(false);

    // La esfera: vidrio oscuro con el círculo adentro
    const todo = r * 1.4;
    h.save();
    h.clip(cuerpo);
    disco(todo, manchas(-r * .25, -r * .35, r * 1.5, [0, "rgb(64,14,20)"], [.5, "rgb(26,5,8)"], [1, "rgb(8,1,3)"]));
    h.globalCompositeOperation = "lighter";
    disco(todo, manchas(0, 0, todo, [0, tinta(.20 + .45 * nivel + .2 * late)], [.55, tinta(.08 + .15 * nivel)], [1, tinta(0)]));
    for (let i = 0; i < 4; i++) {   // la nebulosa: manchas de luz que dan vueltas adentro
      const a = tiempo * (.55 + .8 * trabaja) * (i % 2 ? -1 : 1) + i * 1.7, d = r * (.34 + .16 * Math.sin(tiempo * .8 + i * 2)), x = Math.cos(a) * d + mouse.x * r * .16, y = Math.sin(a * 1.2) * d + mouse.y * r * .16, g = r * (.62 + .25 * nivel);
      const claro = h.createRadialGradient(x, y, 0, x, y, g), o = (.17 + .3 * nivel + .25 * destello + .08 * mouse.cerca) * (i === 3 ? 1.3 : 1);
      claro.addColorStop(0, tinta(Math.min(.8, o), i === 3 ? .45 : .1 * i)); claro.addColorStop(1, tinta(0));
      disco(todo, claro);
    }
    // Lo de adentro se corre hacia el mouse un poco menos que el vidrio: eso le da hondura
    if (orbe.gl) { const f = orbe.lienzo, z = 1 + .06 * nivel + .1 * destello; h.drawImage(f, -f.width / 4 * z + mouse.x * r * .07, -f.height / 4 * z + mouse.y * r * .07, f.width / 2 * z, f.height / 2 * z); }
    disco(todo, manchas(0, r * .95, r * .95, [0, tinta(.5, .15)], [.5, tinta(.14)], [1, tinta(0)]));   // la luz que rebota abajo
    h.globalCompositeOperation = "source-over";
    for (const [ancho, o] of [[.42, .13], [.26, .18], [.12, .24]]) { h.strokeStyle = `rgba(6,0,2,${o})`; h.lineWidth = r * ancho; h.stroke(cuerpo); }   // hondura hacia el borde
    h.lineWidth = Math.max(1, 1.3 * e); h.strokeStyle = tinta(.30 + .3 * nivel, .5); h.stroke(contorno.camino(r * .93));   // el grosor del vidrio
    h.save(); h.translate(r * (.42 - .1 * mouse.x), r * (.50 - .1 * mouse.y)); h.rotate(-.7); h.scale(1, .5);   // un brillo chico del otro lado
    disco(r * .22, manchas(0, 0, r * .22, [0, "rgba(255,235,235,.38)"], [1, "rgba(255,220,220,0)"]));
    h.restore();
    h.save(); h.translate(r * (-.14 + .30 * mouse.x), r * (-.60 + .20 * mouse.y)); h.rotate(-.2 + .3 * mouse.x); h.scale(1, .42);   // el reflejo, que sigue al mouse
    disco(r * .62, manchas(0, 0, r * .62, [0, "rgba(255,244,244,.60)"], [.5, "rgba(255,228,228,.17)"], [1, "rgba(255,220,220,0)"]));
    h.restore(); h.restore();

    // El borde, con una luz que lo recorre
    const borde = h.createConicGradient(tiempo * (.5 + 2.6 * trabaja), 0, 0);
    for (const [d, o, blanco] of [[0, .95, .55], [.12, .55, .1], [.45, .28, 0], [.62, .7, .25], [.8, .3, 0], [1, .95, .55]]) borde.addColorStop(d, tinta(Math.min(1, o + .4 * nivel + .3 * late), blanco));
    h.strokeStyle = borde; h.lineWidth = Math.max(1, e * (1.5 + 1.2 * nivel)); h.lineJoin = "round"; h.stroke(cuerpo);
    if (hecho > .01) {   // cuánto lleva
      const anillo = r * 1.34;
      h.lineCap = "round"; h.lineWidth = 2.6 * e;
      h.strokeStyle = tinta(.2); h.beginPath(); h.arc(0, 0, anillo, 0, VUELTA); h.stroke();
      h.strokeStyle = tinta(1, .3); h.beginPath(); h.arc(0, 0, anillo, -VUELTA / 4, -VUELTA / 4 + VUELTA * hecho); h.stroke();
    }
    chispas(true);
  }

  function dibujarGlobo(k) {
    const e = donde.escala, letra = `${LETRA * e}px Bahnschrift, "Segoe UI", sans-serif`, borde = 14 * e, alto = 9 * e, aire = 10 * e;
    g.setTransform(1, 0, 0, 1, 0, 0);
    g.font = letra;
    const filas = enRenglones(dicho, t => g.measureText(t).width, ANCHO * e), ancho = Math.max(...filas.map(t => g.measureText(t).width)) + borde * 2, caja = filas.length * RENGLON * e + alto * 2;
    const W = Math.ceil(ancho * 1.18 + aire * 2), H = Math.ceil(caja * 1.18 + aire * 2);   // con lugar para el rebote
    if (papel.width !== W || papel.height !== H) { papel.width = W; papel.height = H; }
    g.clearRect(0, 0, W, H);
    g.globalAlpha = Math.min(1, k * 2);
    g.translate(donde.izquierda ? W - aire : aire, H / 2); g.scale(k, k);
    const x = donde.izquierda ? -ancho : 0;
    const tono = g.createLinearGradient(0, -caja / 2, 0, caja / 2), color = PREGUNTAN.includes(modo) ? "255,180,60" : "255,90,98";
    tono.addColorStop(0, "rgba(38,14,18,.96)"); tono.addColorStop(1, "rgba(15,5,7,.96)");
    g.beginPath(); g.roundRect(x, -caja / 2, ancho, caja, Math.min(caja / 2, 16 * e));
    g.shadowColor = "rgba(0,0,0,.45)"; g.shadowBlur = 9 * e; g.shadowOffsetY = 2 * e; g.fillStyle = tono; g.fill();
    g.shadowColor = "transparent"; g.strokeStyle = `rgba(${color},.42)`; g.lineWidth = e; g.stroke();
    g.font = letra; g.fillStyle = "#f7eeee"; g.textBaseline = "middle";
    filas.forEach((t, i) => g.fillText(t, x + borde, -caja / 2 + alto + (i + .55) * RENGLON * e));
  }

  function paso() {
    const t = performance.now(), dt = Math.min(.08, (t - antes) / 1000), si = quiere();
    antes = t;
    bola.meta = si ? donde.lleva ? 1.12 : donde.encima ? 1.06 : 1 : 0;
    const quiereTexto = si && ajuste("texto") && texto && !donde.lleva;
    if (quiereTexto && texto !== dicho) { if (globo.x > .5) globo.x = .93; dicho = texto; conGlobo = false; }
    globo.meta = quiereTexto ? 1 : 0;
    const quietoAntes = globo.quieto;
    bola.paso(dt); globo.paso(dt);
    if (bola.x > .02) { dibujarBola(dt, bola.x); mandar("bola", hoja, h); mostrada = true; }
    else if (mostrada) { mandar("bola").then(bien => { if (bien) mostrada = false; }); }
    if (globo.x > .02 && dicho) {
      if (!quietoAntes || !globo.quieto || !conGlobo) { dibujarGlobo(globo.x); mandar("globo", papel, g).then(bien => { conGlobo = bien && globo.quieto; }); }
    } else if (dicho) mandar("globo").then(bien => { if (bien) { dicho = ""; conGlobo = false; } });
    revisar();
  }

  /** Dibuja solo mientras hace falta, y más despacio si no está pasando nada. */
  function revisar() {
    const hace = quiere() || mostrada || dicho, calma = QUIETOS.includes(modo) && bola.quieto && globo.quieto;
    const ritmo = hace ? !gustos.animar ? 250 : calma ? 90 : 33 : 0;
    if (ritmo === cada) return;
    clearInterval(reloj);
    if (!cada) antes = performance.now() - 16;
    cada = ritmo;
    reloj = ritmo && setInterval(paso, ritmo);
  }

  /** Para que quede algo a la vista si se cierra esta ventana. */
  function guardarDormida() {
    if (ajuste("cuando") !== "siempre") return;
    const era = modo;
    modo = "reposo";
    for (let k = 0; k < 40; k++) dibujarBola(.05, 1);
    modo = era;
    mandarCuadro(puntos(hoja, h), {que: "bola", ancho: hoja.width, alto: hoja.height, dormida: true}).catch(() => {});
  }

  al("modo", e => {
    if (DESPIERTAN.includes(e.modo) && e.modo !== modo) { activa = true; oculta = false; }
    if (e.modo !== modo && TERMINAN.includes(e.modo)) ondas.push({va: 0, fuerza: 1}, {va: -.16, fuerza: .7});   // un festejo cortito
    if (e.modo !== modo && e.modo === "falla") sacude = gustos.animar ? 1 : 0;
    modo = e.modo;
    texto = PREGUNTAN.includes(modo) ? `${e.texto}. Tócame y lo ves.` : modo === "habla" ? e.dicha || "" : QUIETOS.includes(modo) || modo === "listo" ? "" : e.texto;
    clearTimeout(seFue);
    if (QUIETOS.includes(modo)) seFue = setTimeout(() => { activa = false; revisar(); }, TARDA);
    revisar();
  });
  al("tapada", e => { tapada = e.si; if (!tapada) oculta = false; revisar(); });
  al("hablar", e => { if (e.fondo) { tapada = activa = true; oculta = false; revisar(); } });
  al("bolita", e => {
    const {tipo, n, gesto, ...cambios} = e;
    if ("lleva" in cambios && cambios.lleva !== donde.lleva) contorno.tocar(cambios.lleva ? 2.2 : -3);   // al agarrarla y al soltarla
    Object.assign(donde, cambios);
    if (gesto === "ocultar") { oculta = true; activa = false; prueba = 0; }
    if (gesto === "callar") escena.callarse();
    if (gesto === "dejar") voz.dejar();
    if (gesto === "probar") { prueba = performance.now() + 6000; oculta = false; texto = "Así me ves. Arrástrame a donde quieras."; setTimeout(revisar, 6100); setTimeout(() => { if (texto.startsWith("Así me ves")) texto = ""; }, 6000); }
    if ("escala" in cambios || "izquierda" in cambios) conGlobo = false;
    revisar();
  });
  al("ajustes gaming gusto", e => { if (e.tipo === "ajustes" && Object.keys(e.ajustes || {}).some(c => c.startsWith("bolita."))) setTimeout(guardarDormida, 50); revisar(); });
  setTimeout(guardarDormida, 3000);
  revisar();
  return {bola, globo, donde, contorno, ver: () => ({quiere: quiere(), modo, texto, dicho, x: bola.x, tapada, activa, cada}), hoja, papel};
}
