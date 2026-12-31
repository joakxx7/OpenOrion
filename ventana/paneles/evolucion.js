// Evolución: cómo viene andando ORION. Cada número sale de lo que pasó de verdad, y donde no hay datos no hay número.

import {idioma} from "../idioma.js";
import {avisar, boton, botonSeguro, cuando, el, frase, intentar, mayuscula, numero} from "../nucleo.js";
import {barras, cifras, columnas} from "../graficos.js";
import {barra, bloque, cabecera, elegir, estado, grupo, hileras, interruptor, nota, opcion, pestanas, punteada, rotulado, segmentos, sinNada, tabla} from "../piezas.js";
import {ias} from "./ias.js";
import {plegado, renglon} from "./pasos.js";

/** «cambios» ya no es una pestaña: es la última parte de Pruebas, que es de donde sale. */
export const evolucion = (caja, p, vista = "resumen") => pestanas(caja, {
  resumen: ["Resumen", c => resumen(c, p)], pruebas: ["Pruebas", c => pruebas(c, p, vista === "cambios")], mejoras: ["Mejoras", c => mejoras(c, p)], ias: ["IA propia", c => ias(c, p)]}, vista === "cambios" ? "pruebas" : vista);

const fecha = (dia, forma) => new Date(`${dia}T12:00`).toLocaleDateString(idioma, forma);
const duracion = s => s < 90 ? `${Math.round(s)} segundos` : s < 5400 ? `${Math.round(s / 60)} minutos` : `${numero(s / 3600, 1)} horas`;
const veces = n => `${n} ${n === 1 ? "vez" : "veces"}`;

// ---------- Resumen: el uso de todos los días ----------

function resumen(caja, p) {
  const cuerpo = el("div.espera"), abiertos = new Set();
  let dias = 30;
  const cerrado = (titulo, hijos, detalle) => plegado(titulo, hijos, {detalle, abierto: abiertos.has(titulo), alCambiar: si => abiertos[si ? "add" : "delete"](titulo)});
  const dibujar = async () => {
    const e = await intentar("evolucion", {dias});
    if (!e) return;
    const u = e.uso, h = u.hasta_hablar, v = u.velocidad, opiniones = u.opiniones.bien + u.opiniones.mal, mal = e.fallas.mal_pedidas.reduce((n, x) => n + x.veces, 0);
    cuerpo.replaceChildren(...[
      e.falta.length > 0 && bloque("Lo que me falta para andar completo", hileras(e.falta.map(f => renglon({icono: "ojo", tono: "ojo", titulo: f.titulo, detalle: f.detalle})))),
      e.pendientes.length > 0 && bloque("Sin terminar", hileras(e.pendientes.map(t => renglon({titulo: t.pedido, detalle: t.motivo && frase(t.motivo), lineas: [estado(t.estado)]},
        t.se_puede_seguir && boton("Seguir", () => intentar("mision", {id: t.id, accion: "seguir"}).then(dibujar), {"aria-label": `Seguir: ${t.pedido}`}))))),
      u.total ? cifras([
        {titulo: "Con todo hecho", valor: `${u.bien} de ${u.total}`, detalle: "pedidos terminados"},
        {titulo: "Tarda en contestar", valor: h ? `${numero(h.mediana, 1)} s` : "—", detalle: h ? `9 de cada 10, antes de ${numero(h.peor, 1)} s` : "Sin datos todavía"},
        {titulo: "Te gustaron", valor: opiniones ? `${u.opiniones.bien} de ${opiniones}` : "—", detalle: "respuestas que valoraste"},
        {titulo: "Velocidad", valor: v ? numero(v.mediana) : "—", detalle: "tokens por segundo"}]) : sinNada("evolucion", "En estos días no me pediste nada", "Acá vas a ver cómo salió cada cosa."),
      u.total > 0 && bloque("Pedidos por día", [el("div", {}, columnas("Pedidos por día", u.por_dia.map(d => ({dia: mayuscula(fecha(d.dia, {weekday: "long", day: "numeric", month: "long"})),
        corto: fecha(d.dia, {day: "numeric", month: "short"}), valores: [d.bien, d.resto]})), ["Con todo hecho", "No del todo"])),
        grupo("Ver como tabla", tabla(["Día", "Con todo hecho", "No del todo"], u.por_dia.filter(d => d.bien + d.resto).map(d => [fecha(d.dia, {weekday: "short", day: "numeric", month: "short"}), d.bien, d.resto])))]),
      bloque("Lo que más falla", e.fallas.frecuentes.length ? [hileras(e.fallas.frecuentes.map(f => renglon({icono: "cerrar", tono: "mal", titulo: f.accion, detalle: frase(f.motivo), lineas: [e.clases[f.clase]]}, el("b", {}, `${f.veces} de ${f.usos}`)))),
        mal > 0 && nota(`Además, el modelo pidió mal algo ${veces(mal)} y lo corrigió solo.`)] : [el("small", {}, "Nada falló en estos días."), mal > 0 && nota(`El modelo pidió mal algo ${veces(mal)} y lo corrigió solo.`)]),
      bloque("Lo que sé hacer", [e.habilidades.total ? el("div.fichas", {}, Object.entries(e.habilidades.estados).filter(([, n]) => n).map(([cual, n]) => el("span.ficha.suelta", {}, estado(cual, `${n} ${cual}`)))) : el("small", {}, "Todavía no aprendí ninguna."),
        e.habilidades.revisar.length > 0 && hileras(e.habilidades.revisar.map(x => renglon({icono: "ojo", tono: "ojo", titulo: x.nombre, detalle: frase(x.motivo)})))],
      {accion: boton("Ver las habilidades", () => p.abrir("habilidades"), {}, "boton chico")}),
      el("div.plegados", {},
        u.por_etapa.length > 0 && cerrado("En qué se va el tiempo", [barras(u.por_etapa.map(x => ({nombre: e.etapas[x.etapa], valor: x.segundos, texto: `${numero(x.segundos, 1)} s`, nota: `${x.parte} % del tiempo`}))),
          nota(`Promedio de ${u.medidos} pedidos.`)], u.cuello ? `Lo que más demora: ${e.etapas[u.cuello].toLowerCase()}` : ""),
        e.soluciones.length > 0 && cerrado("Lo que aprendí para resolverlo", hileras(e.soluciones.map(s => renglon({icono: "memoria", titulo: s.texto, detalle: `${s.de === "error" ? "De un error" : "Investigando"} · ${cuando(s.momento)}`}))), `${e.soluciones.length} soluciones`),
        cerrado("Informe técnico", [opcion("Guardarlo en un archivo", "No lleva nada personal.", boton("Exportar", async () => { const r = await intentar("evolucion_exportar"); if (r?.archivo) avisar(`Guardé el informe en ${r.archivo}. No lleva nada personal.`); }, {icono: "descargar"}))], "Todos estos números, para compartirlos"))].filter(Boolean));
  };
  caja.append(cabecera("Cómo me viene saliendo lo que me pides.", segmentos("Días", [[7, "7 días"], [30, "30 días"], [90, "90 días"]], dias, d => { dias = d; dibujar(); })), cuerpo);
  dibujar();
  return {al: {misiones: dibujar}};
}

// ---------- Pruebas: el laboratorio ----------

const cuantasBien = r => `${r.bien} de ${r.bien + r.a_veces + r.mal}`;
const PENSAR = {nunca: "Nunca", auto: "Cuando hace falta", siempre: "Siempre"};

function pruebas(caja, p, verCambios) {
  const marcha = el("div"), nueva = el("div"), hechas = el("div.espera"), portada = el("div", {}, cabecera("Me tomo examen sobre una PC simulada: no toco tus archivos ni tus programas."), marcha, nueva, hechas);
  let abierto = verCambios;
  caja.append(portada);
  const empezar = async datos => { if (await intentar("evaluacion_empezar", datos)) dibujar(); };

  const progreso = e => {
    nueva.hidden = Boolean(e?.id);
    if (!e?.id) return marcha.replaceChildren();
    const relleno = el("i");
    relleno.style.setProperty("--cuanto", e.hechos / e.total);
    marcha.replaceChildren(bloque("En marcha", [el("div", {}, el("b", {}, e.titulo), el("div.barra", {role: "progressbar", "aria-valuenow": e.hechos, "aria-valuemax": e.total, "aria-label": e.titulo}, relleno),
      el("small", {}, `${e.hechos} de ${e.total} pruebas, ${e.bien} bien${e.espera ? `. Espera: ${e.espera}` : ""}`)), barra(boton("Detener", () => intentar("evaluacion_parar")))]));
  };

  const formulario = l => {
    const cambios = {}, cuanto = el("small"), porCategoria = rotulado("De qué", elegir(Object.entries(l.categorias), "comprension", c => { categoria = c; contar(); }));
    let tipo = "rapida", categoria = "comprension";
    const contar = () => {
      porCategoria.hidden = tipo !== "elegida";
      const n = l.pruebas.filter(x => tipo === "rapida" ? x.basico : tipo !== "elegida" || x.categoria === categoria).length * (tipo === "repetida" ? 3 : 1);
      cuanto.textContent = `${n} pruebas${l.duracion ? `, cerca de ${duracion(n * l.duracion)}` : ""}. Usa la placa de video.${Object.keys(cambios).length ? " Si hace falta, mide también cómo andas ahora, para comparar." : ""}`;
    };
    contar();
    return bloque("Probar ahora", [
      el("div.con-texto", {}, segmentos("Cuántas", [["rapida", "Rápida"], ["normal", "Completa"], ["repetida", "Tres veces"], ["elegida", "Por tema"]], tipo, t => { tipo = t; contar(); }), porCategoria,
        el("div.opcion", {}, cuanto, boton("Empezar", () => empezar({tipo, categoria: tipo === "elegida" ? categoria : "", cambios}), {icono: "lanzar"}, "boton fuerte"))),
      grupo("Comparar con otra configuración", nota("No cambia la que usas. Al final te digo si anda mejor o peor."), l.opciones.map(o => opcion(o.nombre, "",
        elegir([["", `Ahora: ${PENSAR[o.actual] || numeroONombre(o.actual)}`], ...o.valores.map((v, i) => [String(i), PENSAR[v] || numeroONombre(v)])], "", i => {
          if (i === "") delete cambios[o.clave]; else cambios[o.clave] = o.valores[i];
          contar();
        })))),
      opcion("Repetirlas solas cuando algo cambie", "Después de una actualización o de cambiar de modelo, cuando nadie usa la PC. Si algo empeora, te aviso.",
        interruptor(p.datos.ajustes["laboratorio.automatico"], v => p.ajustar("laboratorio.automatico", v)))]);
  };

  const dibujar = async () => {
    const historia = intentar("evolucion"), l = await intentar("laboratorio");  // la historia tarda más: mientras, ya se puede empezar una
    if (!l) return;
    nueva.replaceChildren(formulario(l));
    progreso(l.en_marcha);
    const e = await historia;
    if (!e) return;
    hechas.replaceChildren(...[
      bloque("Resultados", e.evaluaciones.length ? hileras(e.evaluaciones.map(x => renglon({icono: "evolucion", titulo: x.titulo, detalle: [cuando(x.momento), x.automatica && "salió sola", x.estado !== "lista" && (x.motivo || x.estado)].filter(Boolean).join(" · "),
        lineas: [x.comparada && estado(x.comparada.veredicto, `${mayuscula(x.comparada.veredicto)}${x.contra ? " que la anterior" : ""}`)], accion: "Ver", alTocar: () => ver(x.id)}, el("b", {title: "Salieron bien"}, cuantasBien(x.resumen)))))
        : el("small", {}, "Todavía no hice ninguna. La rápida sirve para saber si todo anda bien.")),
      e.modelos.modelos.length > 0 && bloque("Modelos", [tabla(["Modelo", "Bien", "Por prueba", "Tokens/s", "Memoria"], e.modelos.modelos.map(m => [m.modelo, `${m.bien} de ${m.probadas}`,
        `${numero(m.segundos, 1)} s`, numero(m.velocidad), m.memoria ? `${numero(m.memoria / 2 ** 30, 1)} GB` : "—"])), e.modelos.modelos.length > 1 && nota(`Con las ${e.modelos.pruebas} pruebas que tienen en común.`)]),
      losCambios(e, {abierto, alCambiar: si => { abierto = si; }})].filter(Boolean));
    if (verCambios) { verCambios = false; hechas.lastChild.scrollIntoView({block: "start"}); }
  };

  const ver = async id => {
    const x = await intentar("evaluacion", {id});
    if (!x) return;
    const r = x.resumen, c = x.comparada, malas = x.resultados.filter(y => y.resultado === "mal"), nombres = Object.fromEntries(x.resultados.map(y => [y.caso, y.titulo]));
    const volver = () => { caja.replaceChildren(portada); dibujar(); };
    const hacer = async (ruta, dicho) => { const y = await intentar(ruta, {id}); if (!y) return; if (y.ajustes) Object.assign(p.datos.ajustes, y.ajustes); avisar(dicho); volver(); };
    const comunes = c && [`${c.pares} pruebas en común.`, c.tiempo?.clara && `Tarda ${numero(Math.abs(c.tiempo.cambio))} % ${c.tiempo.cambio < 0 ? "menos" : "más"} por prueba.`].filter(Boolean).join(" ");
    const cuales = (dicho, casos) => casos.length > 0 && grupo(`${dicho} ${casos.length}`, punteada(casos.map(y => nombres[y] || y)));
    const clases = Object.entries(r.categorias).sort(([a], [b]) => CATEGORIAS.indexOf(a) - CATEGORIAS.indexOf(b));
    caja.replaceChildren(el("div", {}, boton("Todas las pruebas", volver, {icono: "volver"}, "volver"), el("h2.grande", {}, x.titulo),
      el("small", {}, [cuando(x.momento), x.modelo, x.vueltas > 1 && `${x.vueltas} vueltas`, x.segundos && duracion(x.segundos)].filter(Boolean).join(" · ")),
      barra(Object.keys(x.cambios).length > 0 && !x.antes && boton("Usar esta configuración", () => hacer("evaluacion_aplicar", "Listo, desde ahora uso esa configuración."), {}, "boton fuerte"),
        x.antes && boton("Volver a la de antes", () => hacer("evaluacion_volver", "Listo, volví a la configuración de antes.")),
        boton("Repetir", () => { volver(); empezar({tipo: x.tipo, casos: x.casos, vueltas: x.vueltas, cambios: x.cambios}); }, {icono: "girar"}), botonSeguro("Borrar", "¿Borrarla?", () => hacer("evaluacion_borrar", "La borré."), "boton peligro al-final")),
      c && bloque("Contra la anterior", [el("div", {}, estado(c.veredicto, `${mayuscula(c.veredicto)} que la anterior`), el("p", {}, comunes)), cuales("Mejoraron", c.mejoraron), cuales("Empeoraron", c.empeoraron)]),
      malas.length > 0 && bloque(`Las que salieron mal (${malas.length})`, hileras(malas.map(y => renglon({icono: "cerrar", tono: "mal", titulo: y.titulo, detalle: frase(y.motivo)})))),
      bloque("Por tema", [tabla(["Tema", "", "Bien", "A veces", "Mal"], clases.map(([n, y]) => [x.categorias?.[n] || TEMAS[n] || mayuscula(n), proporcion(y), y.bien, y.a_veces, y.mal])),
        r.sin_probar > 0 && nota(`${r.sin_probar} no se pudieron probar en esta PC.`)]),
      !malas.length && estado("bien", "Ninguna salió mal.")));
    caja.closest("#contenido").scrollTop = 0;
  };

  dibujar();
  return {al: {evaluacion: e => { progreso(e); if (!e.id) dibujar(); }}};
}

const TEMAS = {comprension: "Comprensión", razonamiento: "Razonamiento", planificacion: "Planificación", investigacion: "Investigación", memoria: "Memoria", instrucciones: "Seguir instrucciones",
  windows: "Control de Windows", vision: "Visión", voz: "Voz", programacion: "Programación", robustez: "Errores e interrupciones", seguridad: "Seguridad", aprendizaje: "Aprendizaje"};
const CATEGORIAS = Object.keys(TEMAS);
const numeroONombre = v => typeof v === "number" ? numero(v, 2) : String(v);

/** Cuánto salió bien, a veces y mal. Los números van al lado, así que no depende del color. */
function proporcion(r) {
  return el("div.proporcion", {"aria-hidden": "true"}, ["bien", "a_veces", "mal"].filter(k => r[k]).map(k => { const i = el("i", {"data-que": k}); i.style.setProperty("--parte", r[k]); return i; }));
}

/** Qué versión de cada cosa había en cada momento, y cuándo eso se notó. */
function losCambios(e, datos) {
  const claras = e.evaluaciones.filter(x => x.comparada?.clara), {versiones} = e;
  const deVersion = (v, n) => el("div", {}, el("b", {}, cuando(v.momento)), v.cambios.length ? punteada(v.cambios.map(mayuscula)) : el("small", {}, "La primera que anoté."),
    n === 0 && grupo("Todo lo que hay ahora", tabla(["Pieza", "Versión"], Object.entries(v.datos).map(([a, b]) => [mayuscula(a), b]))));
  return plegado("Qué fue cambiando", [
    el("div", {}, el("h3", {}, "Mejoras y retrocesos"), claras.length ? el("ul.simples", {}, claras.map(x => el("li", {}, estado(x.comparada.veredicto), el("span", {}, x.titulo, el("small", {}, `${cuando(x.momento)} · ${cuantasBien(x.resumen)} bien`)))))
      : el("small", {}, "Todavía no hay dos pruebas con una diferencia clara. Las que son parejas no se cuentan como mejora.")),
    el("div", {}, el("h3", {}, "Versiones"), versiones.length ? el("div.versiones", {}, versiones.map(deVersion)) : el("small", {}, "Se anota cada vez que hago las pruebas."))],
  {detalle: "Mejoras, retrocesos y la versión de cada pieza", ...datos});
}

// ---------- Mejoras: lo que ORION cambia de sí mismo ----------

const COMO_MEJORA = {no: "Solo cuando me lo pides, y te muestro lo que encuentre.", proponer: "Una vez por día, con la PC quieta. Lo que sirve te lo muestro, y lo uso si lo apruebas.",
  sola: "Una vez por día, con la PC quieta. Lo que sirve lo empiezo a usar y te aviso. Se puede sacar cuando quieras."};
const enCuantas = ([bien, n]) => `${bien} de ${veces(n)}`;

function mejoras(caja, p) {
  const arriba = el("div.espera"), abajo = el("div.plegados"), como = el("small", {}, COMO_MEJORA[p.datos.ajustes.automejora]), abiertas = new Map();
  const hacer = (ruta, id) => intentar(ruta, {id});
  const recordado = titulo => ({abierto: abiertas.get(titulo), alCambiar: si => abiertas.set(titulo, si)});
  const dibujar = async () => {
    const r = await intentar("mejoras");
    if (!r) return;
    const de = (...cuales) => r.mejoras.filter(m => cuales.includes(m.estado)), tema = elegir([["", "Lo que peor me salga"], ...Object.entries(r.temas)], "", () => {}, {"aria-label": "Qué mejorar"}), viejas = de("descartada", "revertida");
    const parte = (titulo, m) => m.length > 0 && bloque(titulo, m.map(tarjeta), {suelto: true});
    arriba.replaceChildren(...[
      parte("Para aprobar", de("propuesta")),
      r.buscando ? bloque("Buscando ahora", [el("div", {}, estado("en curso", r.buscando), el("small", {}, "Entre diez minutos y media hora. Si me pides algo, primero te atiendo.")), barra(boton("Dejarlo", () => intentar("mejora_parar")))])
        : bloque("Buscar ahora", el("div.con-texto", {}, el("div.preguntar", {}, tema, boton("Buscar qué mejorar", () => intentar("mejora_buscar", {tema: tema.value}), {icono: "lanzar"}, "boton fuerte")),
          el("small", {}, "Repito mis pruebas, miro qué me sale mal y pruebo arreglos sobre una PC simulada. Uso la placa de video."))),
      parte("En uso", de("activa", "en prueba")),
      !r.mejoras.length && nota("Todavía no hay ninguna. Una mejora queda solo si arregla algo que me salía mal sin empeorar lo demás.")].filter(Boolean));
    abajo.replaceChildren(...[viejas.length > 0 && plegado("Las que no quedaron", el("div.tarjetas", {}, viejas.map(tarjeta)), {detalle: `${viejas.length} que probé y no uso`, ...recordado("viejas")}),
      r.errores.length > 0 && plegado("Errores de mi código", hileras(r.errores.map(e => renglon({icono: "ojo", titulo: e.error, detalle: `En ${e.modulo}.${e.funcion} · ${veces(e.veces)} · ${cuando(e.ultima)}`}))), {detalle: `${r.errores.length} para arreglar`, ...recordado("errores")})].filter(Boolean));
  };

  function tarjeta(m) {
    const x = m.resultado;
    const nodo = el("details.recuadro.habilidad", {open: abiertas.get(m.id) ?? m.estado === "propuesta"}, el("summary", {}, el("b", {}, m.titulo), estado(m.estado),
      el("small", {}, `${m.tipo === "consejo" ? "Un consejo para mí" : "Un arreglo en mi código"} · ${cuando(m.creada)}`)),
      m.motivo && el("p.ojo", {}, frase(m.motivo)), m.origen.pedido && el("p", {}, `Salió de «${m.origen.pedido}».`), m.porque && el("p", {}, m.tipo === "consejo" ? m.porque : `El error: ${m.porque}`),
      x && el("p", {}, [x.caso && `Esa prueba salía bien ${enCuantas(x.caso.antes)}, y con esto ${enCuantas(x.caso.ahora)}.`,
        `De las otras ${x.otras} que repetí, ${x.peores.length ? `${x.peores.length} ${x.peores.length === 1 ? "salió" : "salieron"} peor` : "ninguna salió peor"}.`].filter(Boolean).join(" ")),
      m.diferencia && grupo("Ver qué cambia en el código", el("div.vista.cambio", {tabindex: "0"}, m.diferencia.map(l => el("span", {"data-que": l[0] || " "}, `${l}\n`)))),
      barra(["propuesta", "revertida"].includes(m.estado) && boton(m.estado === "propuesta" ? "Usarla" : "Volver a usarla", () => hacer("mejora_aprobar", m.id), {}, m.estado === "propuesta" ? "boton fuerte" : "boton"),
        m.estado === "activa" ? boton("Dejar de usarla", () => hacer("mejora_volver", m.id)) : m.estado !== "en prueba" && botonSeguro("Borrar", "¿Borrarla?", () => hacer("mejora_borrar", m.id), "boton peligro al-final")));
    nodo.addEventListener("toggle", e => { if (e.target === nodo) abiertas.set(m.id, nodo.open); });
    return nodo;
  }

  const suyo = miCodigo();
  caja.append(cabecera("Lo que cambio de mí para que las cosas me salgan mejor. Nunca toco los permisos, las claves, la consola ni lo que te cuida."), arriba,
    bloque("Por mi cuenta", [el("div.con-texto", {}, rotulado("Mejorarme por mi cuenta", segmentos("Mejorarme por mi cuenta", [["no", "No"], ["proponer", "Proponerte"], ["sola", "Hacerlo solo"]], p.datos.ajustes.automejora, async v => {
      if (await p.ajustar("automejora", v) === false) return false;
      como.textContent = COMO_MEJORA[v];
    })), como),
    opcion("Estudiar por mi cuenta", "Una vez por día, con la PC quieta, elijo un tema que me sirva para ayudarte y lo busco en internet. Nunca sobre ti ni sobre nada privado. Lo que aprendo se ve y se borra en Habilidades.",
      interruptor(p.datos.ajustes.estudiar_solo, v => p.ajustar("estudiar_solo", v)))]), suyo.nodo, abajo);
  dibujar();
  return {al: {mejoras: dibujar, evaluacion: e => { if (!e.hechos) dibujar(); }, tarea: e => { if (e.estado !== "en curso") suyo.dibujar(); }}};
}

// ---------- Mi código: los cambios al programa entero, hechos en una copia ----------

const COMO_QUEDO = {"a prueba": ["en prueba", "A prueba"], "en uso": ["activa", "En uso"], reemplazada: ["igual", "La reemplazó otra"], sacada: ["revertida", "Sacada"]};
const diferencia = partes => partes.map(x => grupo(`${x.archivo} · ${x.estado}`, el("div.vista.cambio", {tabindex: "0"}, x.lineas.map(l => el("span", {"data-que": l[0] || " "}, `${l}\n`)))));

function miCodigo() {
  const nodo = el("div.espera");
  let historia = false;
  const dibujar = async () => {
    const r = await intentar("codigo");
    if (!r) return;
    const {copia} = r, hay = copia.existe && (copia.cambios.length > 0 || copia.problemas.length > 0);
    const hacer = async (ruta, datos) => { const x = await intentar(ruta, datos); await dibujar(); return x; };
    const preparar = async () => {
      const x = await hacer("codigo_preparar");
      if (x) avisar(x.choques.length ? `La actualización también había cambiado ${x.choques.join(", ")}: lo tuyo quedó en «Cambios anteriores».` : `Está en ${copia.carpeta}`);
    };
    nodo.replaceChildren(bloque("Mi código", [
      hay && el("div.recuadro", {}, estado(copia.problemas.length ? "atención" : "propuesta", copia.cambios.length ? "Hay cambios sin usar en la copia" : "La copia no se puede usar así"),
        ...copia.problemas.map(x => el("p.ojo", {}, frase(x))), ...copia.avisos.map(x => el("p", {}, `Ojo: ${x}.`)), diferencia(copia.cambios),
        barra(!copia.problemas.length && botonSeguro("Probar y usar", "¿Usarlo y reiniciarme?", () => hacer("codigo_usar", {huella: copia.huella}), "boton fuerte"),
          copia.cambios.length > 0 && botonSeguro("Descartar", "¿Descartarlos?", () => hacer("codigo_descartar"), "boton peligro al-final"))),
      r.uso.length > 0 && el("div.recuadro", {}, estado(r.a_prueba ? "en prueba" : "activa", `Uso ${r.uso.length} ${r.uso.length === 1 ? "archivo cambiado" : "archivos cambiados"}, desde ${cuando(r.desde).toLowerCase()}`),
        diferencia(r.uso), barra(botonSeguro("Volver a lo de antes", "¿Volver y reiniciarme?", () => hacer("codigo_volver")),
          r.hay_anterior && botonSeguro("Volver al de fábrica", "¿Sacar todos los cambios?", () => hacer("codigo_volver", {a_fabrica: true})))),
      copia.existe && !hay && !r.uso.length && el("small", {}, "Uso mi código de fábrica, y en la copia no hay nada cambiado."),
      barra(boton(copia.existe ? `Abrir la copia${r.editor ? ` en ${r.editor}` : ""}` : "Preparar una copia para cambiarlo", preparar, {icono: "carpeta"})),
      r.historia.length > 0 && plegado("Cada vez que cambió", hileras(r.historia.map(h => renglon({titulo: h.archivos.join(", ") || "Mi código", detalle: [cuando(h.momento), h.que, h.motivo].filter(Boolean).join(" · "), lineas: [estado(...COMO_QUEDO[h.estado])]}))),
        {detalle: `${r.historia.length} ${r.historia.length === 1 ? "cambio" : "cambios"}`, abierto: historia, alCambiar: si => { historia = si; }})],
    {suelto: true, detalle: "Pídeme «cambia tu código para…», o cámbialo tú en la copia. Lo pruebo aparte, y si algo sale mal vuelvo solo a como estaba."}));
  };
  dibujar();
  return {nodo, dibujar};
}
