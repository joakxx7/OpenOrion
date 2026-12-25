// Pausas guiadas con el orbe: respirar, estirar y descansar la vista. Se cortan pidiendo cualquier otra cosa, o con Esc.

import {al, boton, intentar, quitar} from "./nucleo.js";
import {tarjeta} from "./avisos.js";

const AIRE = [["Toma aire", 4, 1.3], ["Sostén", 2, 1.3], ["Suéltalo despacio", 6, .8]];
const PASOS = {
  estirar: [["Gira los hombros hacia atrás, sin apuro", 15], ["Inclina la cabeza hacia un lado y hacia el otro", 20], ["Estira los brazos bien arriba", 15],
    ["Abre y cierra las manos, y gira las muñecas", 15]],
  vista: [["Mira algo que esté lejos, a más de seis metros", 20], ["Cierra los ojos y descánsalos", 15], ["Parpadea despacio unas diez veces", 15]]};

export function conectarPausas(escena, orbe, voz) {
  let corte = null;
  const esperar = (ms, senal) => new Promise(listo => {
    const t = setTimeout(listo, ms);
    senal.addEventListener("abort", () => { clearTimeout(t); listo(); }, {once: true});
  });

  async function guiar(ejercicio, minutos = 1) {
    corte?.abort();
    const {signal} = corte = new AbortController();
    const paso = async (texto, segundos, tamano, decir) => {
      if (signal.aborted) return;
      if (decir) voz.boca.decir(`${texto}.`, {muda: escena.muda, oculta: true});
      orbe.respirar(tamano, segundos);
      for (let s = segundos; s > 0 && !signal.aborted; s--) {
        escena.ejercicio = `${texto} · ${s}`;
        escena.pintar();
        await esperar(1000, signal);
      }
    };
    if (ejercicio === "respirar") {
      for (let n = 0; n < minutos * 5; n++) for (const [texto, s, tamano] of AIRE) await paso(texto, s, tamano, n === 0);
    } else {
      for (let n = 0; n < minutos; n++) for (const [texto, s] of PASOS[ejercicio]) await paso(texto, s, 1.12, true);
    }
    if (corte?.signal !== signal) return;  // ya empezó otra
    corte = null;
    escena.ejercicio = "";
    orbe.respirar(1, .8);
    escena.pintar();
    if (!signal.aborted) escena.decir("Listo. Cuando quieras, seguimos.");
  }

  const cortar = () => { const habia = Boolean(corte); corte?.abort(); return habia; };
  al("ejercicio", e => setTimeout(() => guiar(e.ejercicio, e.minutos), e.trabajo ? 2600 : 0));  // si lo pidió en la charla, que alcance a decir cómo es
  al("trabajo", e => { if (e.origen === "charla") cortar(); });
  al("pausa", e => {
    const t = tarjeta("reloj", e.titulo, e.texto, [
      boton(e.si, () => { quitar(t); escena.actual = null; escena.limpiar(); guiar(e.ejercicio); }, {}, "boton fuerte"),
      boton("Ahora no", () => quitar(t)), boton("Hoy no más", () => { quitar(t); intentar("pausa_no"); })]);
    voz.campana(520, 660);
  });
  return cortar;
}
