// La boca y el oído de ORION. Escucha y habla a la vez: por eso se lo puede interrumpir.

import {abrirMicrofono, elegido, microfonos} from "./microfono.js";
import {idioma, t as traducir} from "./idioma.js";
import {al, api, avisar, emitir, gustos, mandarAudio, pausa, pedirVoz} from "./nucleo.js";

const limitar = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const CORTA = /^\W*(par[aáe]|basta|c[aá]llate|callate|silencio|cort[aá]|ya est[aá]|stop(?: it)?|enough|quiet|shut up|cancel|pare|chega|sil[eê]ncio|cala a boca)\W*$/i;

/** Solo frases completas. Repetir la lectura nunca vuelve a ejecutar el pedido. */
export function ordenDeVoz(texto) {
  const t = texto.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/[^a-z0-9]+/g, " ").trim()
    .replace(/^(?:orion |por favor |please )+/, "").replace(/ (?:por favor|please)$/, "").replace(/^(?:puedes|podes|can you|could you|pode|voce pode) /, "");
  if (/^(?:repeat|say) (?:that|it|the last (?:one|answer|thing)|what you said)(?: again)?$|^(?:repita|repete|repetir) (?:isso|o ultimo|a ultima resposta|o que disse)$/.test(t)) return "repetir";
  if (/^(?:speak|talk|read) (?:more slowly|slower|slowly)$|^(?:fale|fala|leia) mais (?:devagar|lento)$/.test(t)) return "lento";
  if (/^(?:speak|talk|read) (?:faster|more quickly)$|^(?:fale|fala|leia) mais rapido$/.test(t)) return "rapido";
  if (/^(?:speak|talk|read) (?:at )?normal(?: speed)?$|^(?:fale|fala|leia) (?:em |na )?velocidade normal$/.test(t)) return "normal";
  if (/^(?:repite|repeti|repetime|repiteme|repitete) (?:lo ultimo|la ultima respuesta|lo que dijiste)$/.test(t)
      || /^(?:vuelve|volve) a leer (?:lo ultimo|la ultima respuesta)$/.test(t)) return "repetir";
  if (/^(?:habla|hablar|hablame|lee|leer) mas (?:despacio|lento|lenta)$/.test(t)) return "lento";
  if (/^(?:habla|hablar|hablame|lee|leer) mas (?:rapido|rapida)$/.test(t)) return "rapido";
  if (/^(?:(?:habla|hablar|lee|leer) (?:a )?velocidad normal|(?:restaura|restablece) (?:la )?velocidad de (?:la |tu )?voz)$/.test(t)) return "normal";
  return "";
}

// ---------- Boca ----------

const paraDecir = t => t.replace(/```[\s\S]*?(?:```|$)/g, " ").replace(/\bORION\b/g, idioma === "es" ? "Orión" : "Orion")
  .replace(/\[([^\]\n]+)\]\(https?:\/\/[^\s)]+\)/g, "$1").replace(/https?:\/\/\S+/g, traducir("el enlace")).replace(/[*_`#>|]/g, "")
  .replace(/^\s*[-•]\s+/gm, "").replace(/([^\s.!?…:,;])\s*\n+/g, "$1. ").replace(/\p{Extended_Pictographic}/gu, "")
  .replace(/\s+/g, " ").trim();

/** Las frases largas se dividen por pausas naturales y, si no las hay, entre palabras. */
function trozos(o) {
  const partes = [];
  while (o.length > 240) {
    const comienzo = o.slice(0, 240);
    let corte = comienzo.search(/[,;:]\s+[^,;:]*$/);
    corte = corte >= 90 ? corte + 1 : comienzo.lastIndexOf(" ");
    if (corte <= 0) corte = 240;
    partes.push(o.slice(0, corte));
    o = o.slice(corte).trimStart();
  }
  return [...partes, o];
}

const oraciones = t => paraDecir(t).split(/(?<=[.!?…]["»)]?)\s+/).flatMap(trozos)
  .filter(o => /[\p{L}\p{N}]/u.test(o));

class Boca {
  constructor(datos) {
    this.datos = datos;
    this.idioma = datos.idioma;
    this.cola = [];
    this.actual = null;
    this.n = 0;
    this.ultima = this.anterior = "";
    this.termino = -Infinity;
    this.sinRed = 0;          // hasta cuándo conviene usar una voz de esta PC
    this.sinPropia = 0;       // si la de ORION falló, hasta cuándo habla la de Windows
    this.fuente = null;       // lo que está sonando con la voz de ORION
    this.corte = new AbortController();
    speechSynthesis.cancel();
    speechSynthesis.onvoiceschanged = () => emitir({tipo: "voces"});
  }

  /** Si habla con la voz de ORION, que sale de esta PC. Si no, con una de Windows. */
  get propia() { return Boolean(this.datos.boca) && this.datos.ajustes.voz !== "windows" && performance.now() >= this.sinPropia; }

  voces() {
    const puntos = v => (v.name === gustos.voz) * 16 + /natural/i.test(v.name) * 6 + (v.lang === this.idioma) * 4
      + /tom[aá]s|jorge|[aá]lvaro|gonzalo/i.test(v.name) * 2 + (v.lang === "es-MX") + /aria|guy|jenny|francisca|antonio/i.test(v.name) * 2;
    return speechSynthesis.getVoices().filter(v => v.lang.startsWith(idioma)).sort((a, b) => puntos(b) - puntos(a));
  }

  voz() {
    const todas = this.voces(), privado = this.datos.ajustes["privado.activo"], local = privado || !navigator.onLine || performance.now() < this.sinRed;
    return (local ? todas.find(v => v.localService) : todas[0]) || null;
  }

  /** En silencio no habla. En modo privado, solo con una voz de esta PC: las otras mandan el texto a Microsoft. */
  get callada() { return this.datos.ajustes.silencio || (this.datos.ajustes["privado.activo"] && !this.propia && !this.voz()); }

  get hablando() { return Boolean(this.actual || this.cola.length); }

  // Solo cuenta lo que llegó a sonar. Una frase cancelada durante la síntesis no produjo eco.
  get diciendo() {
    if (performance.now() - this.termino >= 1500) return this.sonando ? this.ultima : "";
    return [this.anterior, this.ultima].filter(Boolean).join(" ");
  }

  alSonar(texto) {
    this.anterior = performance.now() - this.termino < 1500 ? this.ultima : "";
    this.ultima = texto;
    this.sonando = true;
  }

  alTerminar() {
    if (this.sonando) this.termino = performance.now();
    this.sonando = false;
  }

  /** muda: solo se muestra. oculta: solo se oye. */
  decir(texto, {muda = false, oculta = false} = {}) {
    muda ||= this.callada;
    texto = traducir(texto);
    for (const o of oraciones(texto)) {
      const frase = {n: ++this.n, texto: o, muda};
      if (!oculta) emitir({tipo: "frase", ...frase});
      if (!muda) this.cola.push(frase);
    }
    this.seguir();
    this.adelantar();
  }

  seguir() {
    if (this.actual || !this.cola.length) return;
    if (this.callada) {
      for (const {n} of this.cola) emitir({tipo: "dice", n, desde: Infinity});
      this.callar();
      return;
    }
    if (this.propia) this.sonar(this.cola[0]);
    else this.leer();
  }

  /** Mientras suena una frase, la siguiente ya se está preparando: así no quedan huecos. */
  adelantar() {
    if (this.propia && this.cola[1]) this.preparar(this.cola[1]).catch(() => {});
  }

  preparar(frase) { return frase.audio ??= pedirVoz(frase.texto, gustos.velocidad, this.corte.signal); }

  cambiarVelocidad(orden) {
    const paso = orden === "lento" ? -.1 : .1;
    gustos.velocidad = orden === "normal" ? 1.05 : limitar(Math.round((gustos.velocidad + paso) * 100) / 100, .8, 1.5);
    // La frase en curso sigue sonando. La siguiente se prepara con el nuevo ritmo.
    if (this.cola[1]?.audio) {
      delete this.cola[1].audio;
      this.adelantar();
    }
  }

  pasar() {
    this.alTerminar();
    this.actual = this.fuente = null;
    this.cola.shift();
    if (this.cola.length) { this.seguir(); this.adelantar(); }
    else {
      emitir({tipo: "callo"});
      setTimeout(() => { if (!this.hablando) this.salida?.suspend(); }, 1500);
    }
  }

  /** Con la voz de ORION. */
  async sonar(frase) {
    const {n, texto} = frase;
    this.actual = frase;
    try {
      const {muestras, ritmo} = await this.preparar(frase);
      if (this.actual !== frase) return;
      if (!this.salida) {
        this.salida = new AudioContext();
        this.medidor = new AnalyserNode(this.salida, {fftSize: 1024});
        this.medidor.connect(this.salida.destination);
        this.onda = new Float32Array(1024);
      }
      const a = this.salida;
      if (a.state !== "running") await a.resume();
      if (this.actual !== frase) return;  // lo callaron mientras se preparaba
      const b = a.createBuffer(1, muestras.length, ritmo), canal = b.getChannelData(0), f = a.createBufferSource();
      for (let i = 0; i < muestras.length; i++) canal[i] = muestras[i] / 32768;
      f.buffer = b;
      f.connect(this.medidor);
      this.fuente = f;
      f.start();
      this.alSonar(texto);
      const t0 = a.currentTime, dice = desde => { if (this.actual === frase) emitir({tipo: "dice", n, desde}); };
      const reloj = setInterval(() => dice(Math.floor((a.currentTime - t0) / b.duration * texto.length)), 80);
      f.onended = () => { clearInterval(reloj); dice(Infinity); if (this.actual === frase) this.pasar(); };
      dice(0);
    } catch {
      if (this.actual !== frase) return;
      this.sinPropia = performance.now() + 60000;  // esta la dice la voz de Windows
      this.actual = null;
      this.seguir();
    }
  }

  /** Cuánto suena ahora la voz de ORION, de 0 a 1. De las de Windows no se puede saber. */
  get nivel() {
    if (!this.fuente) return null;
    this.medidor.getFloatTimeDomainData(this.onda);
    let suma = 0;
    for (const x of this.onda) suma += x * x;
    return limitar(Math.sqrt(suma / this.onda.length) * 5);
  }

  /** Con una voz de Windows. */
  leer() {
    const frase = this.cola[0], {n, texto} = frase, inicio = frase.desde || 0;
    const u = new SpeechSynthesisUtterance(texto.slice(inicio)), voz = this.voz();
    u.voice = voz;
    u.lang = voz?.lang || this.idioma;
    u.rate = gustos.velocidad;
    this.actual = u;
    const dice = desde => emitir({tipo: "dice", n, desde});
    const fin = () => {
      clearTimeout(reloj);
      if (this.actual !== u) return;
      dice(Infinity);
      this.pasar();
    };
    // Algunas voces no avisan que terminaron: si pasa demasiado tiempo, sigue con la próxima.
    const reloj = setTimeout(fin, 6000 + texto.length * 130 / gustos.velocidad);
    u.onstart = () => { if (this.actual === u) { this.alSonar(u.text); dice(inicio); } };
    u.onboundary = e => {
      if (this.actual !== u) return;
      const desde = inicio + e.charIndex;
      dice(desde);
      if (e.name === "word") frase.desde = desde + (e.charLength || 0);
    };
    u.onend = fin;
    u.onerror = e => {
      if (this.actual === u && voz && !voz.localService && !frase.reintento && e.error !== "interrupted" && e.error !== "canceled") {
        this.sinRed = performance.now() + 300000;
        if (!texto.slice(frase.desde || 0).match(/[\p{L}\p{N}]/u)) return fin();
        clearTimeout(reloj);
        frase.reintento = true;
        this.alTerminar();
        this.actual = null;
        return this.seguir();
      }
      fin();
    };
    speechSynthesis.speak(u);
  }

  callar() {
    const hablaba = this.hablando;
    this.alTerminar();
    this.cola = [];
    this.actual = null;
    this.corte.abort();
    this.corte = new AbortController();
    this.fuente?.stop();
    this.fuente = null;
    speechSynthesis.cancel();
    if (hablaba) emitir({tipo: "callo"});
    return hablaba;
  }
}

// ---------- Oído ----------

/** Los trozos de sonido, pegados y en 16 bits. */
function enBytes(trozos) {
  const pcm = new Int16Array(trozos.length * 512);
  trozos.forEach((t, i) => t.forEach((x, j) => { pcm[i * 512 + j] = limitar(x, -1, 1) * 32767; }));
  return pcm;
}

// Cuánto silencio, en trozos de 32 milésimas, da por terminada una frase.
const PAUSA = 9, YA = 14, NORMAL = 22, ESPERA = 40, HABLANDO = 12;

/** Escucha con el motor de esta PC. Corta el sonido en frases y manda solo las que parecen voz. */
class OidoLocal {
  constructor(alOir, contexto) {
    this.alOir = alOir;         // recibe {texto, nombrado, eco}
    this.contexto = contexto;   // qué espera ahora: {llamar, diciendo, hablando, sostenido}
    this.piso = -55;            // cuánto suena la habitación en silencio, en decibeles
    this.fila = Promise.resolve();
    this.previos = [];
    this.frase = null;
    this.fuertes = this.callado = this.nivel = 0;
  }

  async abrir() {
    ({flujo: this.flujo, usa: this.usa} = await abrirMicrofono());
    this.flujo.getAudioTracks()[0].onended = () => emitir({tipo: "microfono_perdido"});  // lo desenchufaron
    this.sonido = new AudioContext({sampleRate: 16000});
    await this.sonido.audioWorklet.addModule("/captor.js");
    const captor = new AudioWorkletNode(this.sonido, "captor");
    captor.port.onmessage = e => this.cuadro(e.data);
    this.sonido.createMediaStreamSource(this.flujo).connect(captor).connect(this.sonido.destination);
    await this.sonido.resume();
    api("preparar_oido").catch(() => {});  // mientras hablas, ya se va cargando
  }

  cerrar() {
    for (const pista of this.flujo?.getTracks() || []) {
      pista.onended = null;
      pista.stop();
    }
    this.sonido?.close();
    this.nivel = 0;
  }

  /** Llega un trozo de 32 milésimas. */
  cuadro(trozo) {
    let suma = 0;
    for (const x of trozo) suma += x * x;
    const db = 10 * Math.log10(suma / trozo.length + 1e-10), ahora = this.contexto();
    const suena = db > Math.max(this.piso + (ahora.hablando ? 14 : 9), -50);
    this.nivel = limitar((db - this.piso) / 38);
    if (!this.frase) {
      // Aprende cuánto ruido hay: baja rápido y sube despacio.
      this.piso += db < this.piso ? (db - this.piso) * .2 : Math.min((db - this.piso) * .02, .08);
      this.previos.push(trozo);
      if (this.previos.length > 10) this.previos.shift();
      this.fuertes = suena ? this.fuertes + 1 : Math.max(0, this.fuertes - 1);
      if (this.fuertes < 3 && !ahora.sostenido) return;  // con el botón apretado vale desde el principio
      this.frase = this.previos;
      this.previos = [];
      this.callado = 0;
      this.suenan = this.fuertes;
      this.inicio = ahora;
      emitir({tipo: "oyendo", si: true});
      return;
    }
    this.frase.push(trozo);
    this.callado = suena ? 0 : this.callado + 1;
    this.suenan += suena;
    if (suena) this.adelanto = null;  // siguió hablando: lo que se había entendido no alcanza
    else if (this.callado === PAUSA && this.suenan >= 3 && !ahora.sostenido && !ahora.hablando) this.adelantar(ahora);
    const falta = ahora.hablando ? HABLANDO : {ya: YA, espera: ESPERA}[this.adelanto?.r?.fin] || NORMAL;
    // Mientras él habla se corta antes: un «pará» tiene que llegar enseguida. Con el botón apretado, los silencios no cortan.
    if (this.frase.length < (ahora.sostenido ? 1800 : 870) && (ahora.sostenido || this.callado < falta)) return;
    this.cortar();
  }

  /** Hizo una pausa: mientras se ve si terminó, ya se va entendiendo lo que dijo. Si era una orden entera, no se espera más. */
  adelantar(ahora) {
    const {inicio} = this, datos = {llamar: inicio.llamar && ahora.llamar, diciendo: ahora.diciendo || inicio.diciendo}, a = {datos};
    this.adelanto = a;
    a.promesa = this.fila.then(() => this.adelanto === a || a.cortada ? mandarAudio(enBytes(this.adelanto === a ? this.frase : a.cortada), {...datos, adelanto: true}) : null).catch(() => null);
    a.promesa.then(r => { a.r = r; });
    this.fila = a.promesa.then(() => {});
  }

  /** Hasta acá llegó la frase: se manda a entender. */
  cortar() {
    if (!this.frase) return;
    const {frase, inicio, suenan, adelanto} = this, ahora = this.contexto();
    if (adelanto) adelanto.cortada = frase;
    this.frase = this.adelanto = null;
    this.fuertes = 0;
    emitir({tipo: "oyendo", si: false});
    if (suenan < 3) return;  // mantuvo el botón sin decir nada
    // Vale lo que se esperaba al empezar la frase: el tiempo para contestar pudo vencer mientras hablabas.
    const datos = {llamar: inicio.llamar && ahora.llamar, diciendo: ahora.diciendo || inicio.diciendo};
    this.fila = this.fila.then(() => this.entender(frase, datos, adelanto)).catch(e => avisar(e.message, "error"));
  }

  async entender(trozos, datos, adelanto) {
    emitir({tipo: "entendiendo", si: !datos.llamar});
    try {
      const antes = adelanto && adelanto.datos.llamar === datos.llamar ? await adelanto.promesa : null;
      const r = antes && !antes.duda ? antes : await mandarAudio(enBytes(trozos), datos);
      if (r.texto || r.nombrado) this.alOir(r);
      else if (trozos.length > 200) this.piso += 6;  // un ruido largo y parejo: se acostumbra
    } finally {
      emitir({tipo: "entendiendo", si: false});
    }
  }
}

/** Alternativa: el reconocimiento de Edge, que manda el audio a Microsoft. */
class OidoMicrosoft {
  constructor(alOir, contexto, idioma) {
    this.alOir = alOir;
    this.contexto = contexto;
    this.idioma = idioma;
    this.nivel = 0;
  }

  async abrir() {
    const Reconocedor = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Reconocedor) throw new Error("Este Edge no trae reconocimiento de voz. Usa el oído local");
    this.abierto = true;
    this.r = new Reconocedor();
    this.r.lang = this.idioma;
    this.r.continuous = true;
    const oyendo = si => { this.nivel = si ? .5 : 0; emitir({tipo: "oyendo", si}); };
    this.r.onspeechstart = () => oyendo(true);
    this.r.onspeechend = () => oyendo(false);
    this.r.onresult = e => {
      const texto = e.results[e.results.length - 1][0].transcript.trim(), {llamar, hablando} = this.contexto();
      const m = texto.match(/^\W*(?:(?:hey|oye|che|hola)\W+)?(?:(?:g|gu?e|hey?|che)?h?[ou]\s?r+[iy]+\s?[oóe]n|h?o['’\s]?r[iy]an)\b[\s,.:;]*(.*)$/i);
      if (hablando && !m && !CORTA.test(texto)) return;  // no sabe distinguir su propia voz
      if (m || !llamar) this.alOir({texto: m ? m[1] : texto, nombrado: Boolean(m), eco: false});
    };
    this.r.onerror = e => {
      if (["no-speech", "aborted", "network"].includes(e.error)) return;
      this.abierto = false;
      avisar(e.error === "not-allowed" ? "Falta el permiso para usar el micrófono." : "Falló el reconocimiento de voz.", "error");
    };
    this.r.onend = () => { if (this.abierto) setTimeout(() => { try { this.r.start(); } catch { /* ya estaba */ } }, 250); };
    this.r.start();
  }

  /** Que entregue ya lo que oyó. Tarda un momento en llegar. */
  cortar() { this.r?.stop(); }

  cerrar() {
    this.abierto = false;
    this.r?.abort();
  }
}

// ---------- La conversación hablada ----------

/** Un clic escucha una frase. Mantenerlo apretado escucha hasta que lo sueltes. antes: qué cortar primero. */
export function botonDeHablar(b, voz, antes) {
  let reloj, estaba = false, sostuvo = false;
  const soltar = () => { clearTimeout(reloj); if (sostuvo) voz.soltar(); };
  b.addEventListener("pointerdown", e => {
    if (e.button) return;
    estaba = voz.atento;
    sostuvo = false;
    b.setPointerCapture(e.pointerId);
    if (!estaba) { antes(); voz.frase(); }
    reloj = setTimeout(() => { sostuvo = true; voz.sostener(); }, 350);
  });
  b.addEventListener("pointerup", soltar);
  b.addEventListener("pointercancel", soltar);
  b.addEventListener("click", e => {
    if (e.detail && !estaba) return;  // con el mouse ya empezó al apretar; con el teclado empieza acá
    if (sostuvo) return;
    if (voz.atento) voz.dejar();
    else { antes(); voz.frase(); }
  });
}

/** Decide cuándo está abierto el micrófono y a qué le hace caso. */
export class Voz {
  constructor(datos, alPedir) {
    this.datos = datos;         // {idioma, ajustes, oido, gaming}
    this.alPedir = alPedir;
    this.boca = new Boca(datos);
    this.oido = null;
    this.hasta = 0;             // hasta cuándo acepta una frase sin que lo nombres
    this.sostenido = false;     // mientras se mantiene apretado el botón o el atajo
    this.conversa = false;      // el pedido en curso se hizo hablando
    this.abriendo = null;
    al("microfono_perdido", () => { this.cerrar(); this.revisar(); });
    al("ajustes", () => { if (this.oido && (this.apagado || this.local !== this.oido instanceof OidoLocal)) this.reabrir(); });
    let reloj;
    navigator.mediaDevices?.addEventListener("devicechange", () => { clearTimeout(reloj); reloj = setTimeout(() => this.otroMicrofono(), 900); });  // avisa varias veces seguidas
    setInterval(() => this.revisar(), 500);
  }

  get abierto() { return Boolean(this.oido); }
  get atento() { return this.abierto && performance.now() < this.hasta; }
  /** El modo privado cierra el micrófono, salvo que el usuario lo haya dejado. Y si lo dejó, el audio no sale de la PC. */
  get apagado() { return this.datos.ajustes["privado.activo"] && this.datos.ajustes["privado.microfono"]; }
  get local() { return this.datos.ajustes["privado.activo"] || this.datos.ajustes.oido === "local"; }
  /** Atiende en cualquier momento si lo nombras. En modo gaming se apaga, salvo que elijas lo contrario. */
  get siempre() { return gustos.siempre && !this.apagado && !(this.datos.gaming.activo && !this.datos.ajustes["gaming.escuchar"]); }
  get nivel() { return this.oido?.nivel || 0; }

  /** Espera una frase ahora mismo, sin que haga falta nombrarlo. */
  async frase(segundos = 12, conCampana = true, suelta = false) {
    this.suelta = suelta;  // sigue atento por su cuenta: lo que oiga puede no ser para él
    this.hasta = performance.now() + 30000;  // abrir el micrófono puede tardar, sobre todo la primera vez
    const abrio = await this.abrir();
    if (!this.sostenido) this.hasta = abrio && this.hasta ? performance.now() + segundos * 1000 : 0;  // pudo arrepentirse mientras abría
    if (!abrio || !this.hasta) return;
    api("calentar", {voz: gustos.hablar !== "nunca"}).catch(() => {});  // mientras hablas, el modelo y la voz se van preparando
    if (conCampana) this.campana(660, 880);
  }

  dejar() {
    this.hasta = 0;
    this.sostenido = false;
    this.revisar();
  }

  /** Mientras mantengas apretado el botón o el atajo: escucha todo seguido, sin cortar en los silencios. */
  async sostener() {
    this.sostenido = true;
    this.suelta = false;
    this.hasta = performance.now() + 65000;
    if (!await this.abrir()) this.dejar();
  }

  /** Lo soltaste: lo que dijiste hasta acá es el pedido. */
  async soltar() {
    if (!this.sostenido) return;
    await pausa(250);  // la última palabra todavía viene en camino
    this.sostenido = false;
    this.oido?.cortar();
    this.hasta = this.oido instanceof OidoMicrosoft ? performance.now() + 2500 : 0;
    this.revisar();
  }

  async abrir() {
    if (this.apagado) {
      avisar("El micrófono está apagado por el modo privado. Se cambia en Ajustes.");
      this.hasta = 0;
      return false;
    }
    if (this.oido) return true;
    this.abriendo ??= this._abrir().finally(() => { this.abriendo = null; });
    return this.abriendo;
  }

  async _abrir() {
    const {local} = this;
    if (local && !this.datos.oido) {
      gustos.siempre = false;
      avisar("Falta instalar el oído local. Está en Ajustes, en Componentes.", "error");
      return false;
    }
    const contexto = () => {
      const hablando = this.boca.hablando;
      return {hablando, sostenido: this.sostenido, llamar: !this.atento && !hablando, diciendo: this.boca.diciendo};
    };
    const o = new (local ? OidoLocal : OidoMicrosoft)(r => this.oyo(r), contexto, this.datos.idioma);
    try {
      await o.abrir();
    } catch (e) {
      o.cerrar();
      gustos.siempre = false;
      avisar(e.name === "NotAllowedError" ? "Falta el permiso para usar el micrófono. Pulsa el micrófono y elige «Permitir»." :
        e.name === "NotFoundError" ? "No encuentro ningún micrófono." : `No pude abrir el micrófono: ${e.message}.`, "error", 9);
      return false;
    }
    this.oido = o;
    emitir({tipo: "microfono"});
    if (this.siempre) api("calentar", {voz: gustos.hablar !== "nunca"}).catch(() => {});  // queda escuchando: que lo primero que le digas no espere a que cargue
    return true;
  }

  cerrar() {
    this.oido?.cerrar();
    this.oido = null;
    emitir({tipo: "oyendo", si: false});
    emitir({tipo: "microfono"});
  }

  /** Cambió un ajuste del oído: se abre de nuevo con lo que corresponda. */
  reabrir() {
    if (this.oido) this.cerrar();
    this.revisar();
  }

  /** Enchufaron o desenchufaron algo: si volvió el que eligió el usuario, pasa a ese. */
  async otroMicrofono() {
    if (!(this.oido instanceof OidoLocal)) return;
    const mio = elegido(await microfonos());
    if (!(this.oido instanceof OidoLocal) || !mio || mio.id === this.oido.usa) return;
    if (this.oido.frase) setTimeout(() => this.otroMicrofono(), 700);  // está hablando: cuando termine
    else this.reabrir();
  }

  /** El micrófono está abierto solo mientras haga falta. */
  revisar() {
    const hace_falta = !this.apagado && (this.siempre || performance.now() < this.hasta || (this.conversa && this.boca.hablando));
    if (hace_falta && !this.oido) this.abrir();
    else if (!hace_falta && this.oido && !this.oido.frase) this.cerrar();
  }

  oyo(r) {
    if (r.eco) return;
    // Mientras habla, lo que se oiga puede ser la tele: solo valen su nombre, un «pará» o la charla en curso.
    if (this.boca.hablando && !this.conversa && !r.nombrado && !CORTA.test(r.texto)) return;
    const hablaba = this.boca.hablando;
    if (r.nombrado && !r.texto) {
      this.boca.callar();
      return this.frase(9);  // solo «ORION»: espera el pedido
    }
    this.hasta = 0;
    this.conversa = true;
    const suelta = !r.nombrado && (this.suelta || hablaba);
    if (!this.sostenido) this.suelta = true;  // el botón vale para una frase: lo que se diga justo después puede ser de otro
    this.alPedir(r.texto, hablaba && CORTA.test(r.texto), r.segundos || 0, suelta);
  }

  /** Terminó de contestar algo dicho en voz alta: por un momento se puede seguir sin repetir su nombre. */
  seguir() {
    const seguia = this.conversa;
    this.conversa = false;
    if (seguia && gustos.seguir && !this.datos.gaming.activo) this.frase(7, false, true);
  }

  campana(...notas) {
    if (this.datos.ajustes.silencio) return;
    const a = this.sonidos ??= new AudioContext();
    notas.forEach((nota, i) => {
      const o = a.createOscillator(), v = a.createGain(), t = a.currentTime + i * .09;
      o.frequency.value = nota;
      v.gain.setValueAtTime(0, t);
      v.gain.linearRampToValueAtTime(.07, t + .015);
      v.gain.exponentialRampToValueAtTime(.0001, t + .16);
      o.connect(v).connect(a.destination);
      o.start(t);
      o.stop(t + .17);
    });
  }
}
