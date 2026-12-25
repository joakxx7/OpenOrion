// Memoria: lo que ORION sabe de ti y de tus proyectos, y las charlas que tuvieron. Todo se puede corregir y borrar.

import {avisar, boton, botonSeguro, conFormato, cuando, el, intentar} from "../nucleo.js";
import {bloque, buscador, cabecera, campo, elegir, hileras, interruptor, nota, opcion, pestanas, sinNada} from "../piezas.js";
import {formularioDe, plegado, porFecha, renglon} from "./pasos.js";

const TIPOS = {preferencia: "Preferencia", persona: "Persona", proyecto: "Proyecto", programa: "Programa", correccion: "Corrección", dato: "Dato", leccion: "Lección"};
const DIBUJOS = {preferencia: "gusta", persona: "charla", proyecto: "proyectos", programa: "chip", correccion: "lapiz", dato: "info", leccion: "memoria"};

/** vista: «recuerdos», «charlas», o ["charlas", una] para empezar leyendo esa. */
export function memoria(caja, p, vista = "recuerdos") {
  let [cual, una] = [vista].flat();
  return pestanas(caja, {recuerdos: ["Recuerdos", c => recuerdos(c, p)], correcciones: ["Correcciones", c => correcciones(c)], charlas: ["Charlas", c => { charlas(c, p, una); una = null; }]}, cual);
}

/** Una fila para corregir, confirmar u olvidar. También la usa el panel de cada proyecto. */
export function recuerdo(x, alCambiar) {
  const guardar = async texto => { if (await intentar("memoria_guardar", {texto, tipo: x.tipo, id: x.id})) alCambiar(); };
  const texto = el("span", {}, x.texto);
  const nodo = renglon({icono: DIBUJOS[x.tipo] || "info", titulo: texto, detalle: [TIPOS[x.tipo], x.confirmado ? "confirmado" : `suposición de ${x.origen === "el usuario" ? "ORION" : x.origen}`].join(" · ")},
    !x.confirmado && boton("", () => guardar(x.texto), {icono: "bien", "aria-label": `Es cierto: ${x.texto}`, title: "Es cierto"}, "redondo"),
    boton("", () => {
      const i = campo(x.texto, guardar, {"aria-label": "Corregir"});
      i.addEventListener("keydown", e => { if (e.key === "Escape") { e.stopPropagation(); alCambiar(); } });
      texto.replaceWith(i);
      i.focus();
    }, {icono: "lapiz", "aria-label": `Corregir: ${x.texto}`, title: "Corregir"}, "redondo"),
    boton("", async () => { if (await intentar("memoria_borrar", {id: x.id})) alCambiar(); }, {icono: "basura", "aria-label": `Olvidar: ${x.texto}`, title: "Olvidar"}, "redondo"));
  nodo.classList.toggle("dudoso", !x.confirmado);
  return nodo;
}

function recuerdos(caja, p) {
  const texto = el("input", {placeholder: "Algo que quieras que recuerde", "aria-label": "Recuerdo nuevo", maxlength: "500"}), resultados = el("div"), apagada = el("div");
  const tipo = elegir(Object.entries(TIPOS).filter(([t]) => t !== "leccion"), "dato", () => {}, {"aria-label": "Qué es"}), buscar = buscador("Buscar en la memoria", () => dibujar());
  const nuevo = formularioDe("Agregar", "Un recuerdo nuevo", async () => {
    if (!await intentar("memoria_guardar", {texto: texto.value, tipo: tipo.value})) return false;
    texto.value = "";
    dibujar();
    return true;
  }, [texto, tipo]);
  const dibujar = async () => {
    const r = await intentar("memoria_buscar", {texto: buscar.value});
    if (!r) return;
    const parte = (titulo, cuales, datos) => cuales.length > 0 && bloque(titulo, hileras(cuales.map(x => recuerdo(x, dibujar))), datos);
    resultados.replaceChildren(...(r.recuerdos.length ? [
      parte("¿Es cierto?", r.recuerdos.filter(x => !x.confirmado), {detalle: "Lo supuse yo. Confírmalo, corrígelo u olvídalo."}),
      parte("Lo que sé", r.recuerdos.filter(x => x.confirmado))].filter(Boolean)
      : [buscar.value ? sinNada("buscar", "No encontré nada con esas palabras") : sinNada("memoria", "Todavía no guardé nada", "Dime, por ejemplo: «acuérdate de que mi proyecto se llama Faro».", boton("Agregar el primero", () => nuevo.poner(true), {icono: "mas"}))]));
  };
  const avisarApagada = () => apagada.replaceChildren(...(p.datos.ajustes.recordar ? [] : [bloque("", hileras([renglon({icono: "ojo", tono: "ojo", titulo: "La memoria está apagada", detalle: "No recuerdo ni aprendo nada nuevo."})]))]));
  avisarApagada();
  caja.append(cabecera("Lo que sé de ti y de lo tuyo. Todo queda en esta PC.", nuevo.abrir), nuevo.forma, apagada, el("div.filtros", {}, buscar), resultados,
    bloque("En archivos", opcion("Lo que aprendí", "También lo tienes en archivos, siempre al día. Es una copia para leer: para que olvide algo, bórralo aquí.",
      boton("Abrir la carpeta", () => intentar("cuaderno_abrir"), {icono: "carpeta"}))),
    plegado("Opciones de la memoria", [
      opcion("Usar la memoria", "Si la apagas, no recuerdo ni aprendo nada nuevo. Lo guardado queda.", interruptor(p.datos.ajustes.recordar, async v => { const bien = await p.ajustar("recordar", v); avisarApagada(); return bien; })),
      opcion("Guardar una copia", "Un archivo con todo lo que recuerdo.", boton("Exportar", async () => { const r = await intentar("memoria_exportar"); if (r?.archivo) avisar(`Guardé una copia en ${r.archivo}.`); }, {icono: "descargar"})),
      opcion("Empezar de cero", "Olvido todo lo que sé. No se recupera.", botonSeguro("Olvidar todo", "¿Seguro?", async () => { if (await intentar("recuerdos_borrar")) { avisar("Olvidé todo lo que sabía."); dibujar(); } })),
      nota("Acá no van contraseñas ni números de tarjeta: para eso está Contraseñas, en Permisos.")], {detalle: "Apagarla, exportarla o borrarla"}));
  dibujar();
  return {al: {recuerdo_nuevo: dibujar, accion_registrada: dibujar}};
}

/** Lo que me dijiste que hice mal: es lo que miro antes de volver a hacer algo parecido. */
function correcciones(caja) {
  const filas = el("div");
  const dibujar = async () => {
    const r = await intentar("correcciones");
    if (r) filas.replaceChildren(...(r.correcciones.length ? porFecha(r.correcciones, x => x.creado, x => renglon({icono: "disgusta", titulo: x.pedido, detalle: x.nota && `Me dijiste: «${x.nota}»`,
      lineas: [[cuando(x.creado), x.hizo.length ? `había hecho: ${x.hizo.join("; ")}` : "había contestado sin hacer nada"].join(" · "), x.sirvio.length && `Después sirvió: ${x.sirvio.join("; ")}`]},
    boton("", async () => { if (await intentar("correccion_olvidar", {id: x.id})) dibujar(); }, {icono: "basura", "aria-label": `Olvidar la corrección de: ${x.pedido}`, title: "Olvidar"}, "redondo")))
      : [sinNada("disgusta", "Todavía no me corregiste nada", "Cuando algo salga mal, dime «eso está mal» y qué esperabas, o toca el pulgar para abajo.")]));
  };
  caja.append(cabecera("Lo que hice mal según tú. Lo miro antes de hacer algo parecido. Si una ya no vale, olvídala."), filas);
  dibujar();
  return {al: {accion_registrada: dibujar}};
}

function charlas(caja, p, una) {
  const resultados = el("div"), portada = el("div"), buscar = buscador("Buscar en las charlas", () => dibujar());
  const dibujar = async () => {
    const r = await intentar("charlas", {texto: buscar.value});
    if (r) resultados.replaceChildren(...(r.charlas.length ? porFecha(r.charlas, x => x.desde, x => renglon({icono: "charla", titulo: x.primero, detalle: `${cuando(x.desde)} · ${x.mensajes} mensajes`, accion: "Leer", alTocar: () => leer(x)}))
      : [buscar.value ? sinNada("buscar", "No hay charlas con esas palabras") : sinNada("charla", "Todavía no hay charlas guardadas", "Lo que hablemos queda acá, para volver a leerlo.")]));
  };
  const leer = async x => {
    const r = await intentar("charla", {id: x.id}), volver = () => { caja.replaceChildren(portada); dibujar(); };
    if (!r) return;
    caja.replaceChildren(boton("Todas las charlas", volver, {icono: "volver"}, "volver"), el("div.charla-leida", {}, el("small", {}, cuando(x.desde)),
      botonSeguro("Borrar esta charla", "¿Borrarla?", async () => { if (await intentar("charla_borrar", {id: x.id})) volver(); })),
    el("div.charla", {}, r.mensajes.map(m => m.rol === "usuario" ? el("p.yo", {}, m.texto) : el("div.orion", {}, conFormato(m.texto)))));
    caja.closest("#contenido").scrollTop = 0;
  };
  portada.append(cabecera(`Lo que hablamos. Se borran solas después de ${p.datos.ajustes.dias_charlas} días.`, boton("Cambiar", () => p.abrir("ajustes", "privacidad"), {"aria-label": "Cambiar cuántos días se guardan, en Ajustes"})), el("div.filtros", {}, buscar), resultados);
  caja.append(portada);
  if (una) leer(una);
  else dibujar();
}
