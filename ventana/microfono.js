// Con qué micrófono escucha. Se elige en Ajustes. Si el elegido no está enchufado, usa el de Windows hasta que vuelva.

import {avisar, gustos} from "./nucleo.js";

const LIMPIO = {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1};
const pedir = mio => navigator.mediaDevices.getUserMedia({audio: {...LIMPIO, ...(mio && {deviceId: {exact: mio.id}})}});
const cortar = flujo => { for (const p of flujo?.getTracks() || []) p.stop(); };
let avisado = "";

/** Los que hay: [{id, nombre}]. Vacía si todavía no hay permiso, porque ahí el navegador no los nombra. */
export async function microfonos() {
  const todos = await navigator.mediaDevices.enumerateDevices();
  return todos.filter(d => d.kind === "audioinput" && d.label && !["", "default", "communications"].includes(d.deviceId)).map(d => ({id: d.deviceId, nombre: d.label.replace(/ \([0-9a-f]{4}:[0-9a-f]{4}\)$/i, "")}));
}

/** El que eligió el usuario, si está enchufado. Al cambiarlo de lugar puede cambiar de número: ahí vale el nombre. */
export function elegido(hay) {
  const m = gustos.microfono;
  return m ? hay.find(x => x.id === m.id) || hay.find(x => x.nombre === m.nombre) || null : null;
}

/** Abre el elegido. Devuelve {flujo, usa}: usa es su número, o «» si es el de Windows. */
export async function abrirMicrofono() {
  let flujo, hay = await microfonos();
  if (!hay.length) {  // la primera vez: con el permiso dado, ya se pueden ver
    flujo = await pedir();
    hay = await microfonos();
  }
  const mio = elegido(hay), quiere = gustos.microfono;
  if (mio) {
    try {
      const suyo = await pedir(mio);
      cortar(flujo);
      avisado = "";
      return {flujo: suyo, usa: mio.id};
    } catch (e) {
      if (e.name === "NotAllowedError") { cortar(flujo); throw e; }  // enchufado, pero no anda o lo tiene otro programa
    }
  }
  flujo ??= await pedir();
  if (quiere && avisado !== quiere.nombre) {
    avisado = quiere.nombre;
    avisar(`${mio ? "No pude abrir" : "No encuentro"} «${quiere.nombre}». Mientras tanto te escucho con el micrófono de Windows.`, "", 9);
  }
  return {flujo, usa: ""};
}

/** Unos segundos de prueba, sin guardar nada ni mandarlo a ningún lado. alSonar recibe de 0 a 1. Devuelve si se oyó algo. */
export async function probarMicrofono(alSonar, segundos = 5) {
  const {flujo} = await abrirMicrofono(), sonido = new AudioContext(), mira = sonido.createAnalyser(), datos = new Float32Array(1024);
  mira.fftSize = 1024;
  sonido.createMediaStreamSource(flujo).connect(mira);
  let mejor = -100;
  try {
    await sonido.resume();
    for (const fin = performance.now() + segundos * 1000; performance.now() < fin;) {
      await new Promise(r => setTimeout(r, 50));
      mira.getFloatTimeDomainData(datos);
      const db = 10 * Math.log10(datos.reduce((n, x) => n + x * x, 0) / datos.length + 1e-10);
      mejor = Math.max(mejor, db);
      alSonar(Math.max(0, Math.min(1, (db + 60) / 45)));
    }
  } finally {
    cortar(flujo);
    sonido.close();
    alSonar(0);
  }
  return mejor > -42;
}
