// Tareas: la agenda, las misiones que hace por su cuenta y lo que ya pasó.

import {ICONO_PASO} from "../escena.js";
import {tarjeta} from "../avisos.js";
import {avisar, boton, conFormato, cuando, dia, el, emitir, frase, icono, intentar, numero, plazo, quitar} from "../nucleo.js";
import {barra, bloque, cabecera, elegir, estado, fila, grupo, hileras, lista, pestanas, rotulado, segmentos, sinNada} from "../piezas.js";
import {formularioDe, porFecha, renglon} from "./pasos.js";

const REPETIR = [["no", "No se repite"], ["diario", "Todos los días"], ["laborables", "De lunes a viernes"], ["semanal", "Cada semana"], ["mensual", "Cada mes"], ["anual", "Cada año"]];

export const tareas = (caja, p, vista = "agenda") => pestanas(caja, {agenda: ["Agenda", c => agenda(c, p)], misiones: ["Misiones", c => misiones(c)], historial: ["Historial", historial]}, vista);

// ---------- Agenda ----------

function agenda(caja, p) {
  const guia = {tarea: "¿Qué hay que hacer?", recordatorio: "¿Qué te recuerdo?", fecha: "¿Qué fecha? Por ejemplo: cumpleaños de Ana", programada: "¿Qué quieres que haga solo?", nota: "¿Qué anoto?"};
  const plazos = {tarea: "Para cuándo, si tiene plazo: el viernes", fecha: "Qué día: 14 de marzo"};
  const texto = el("input", {"aria-label": "Texto", maxlength: "500"}), momento = el("input", {"aria-label": "Cuándo"});
  const repetir = elegir(REPETIR, "no", () => {}, {"aria-label": "Repetir"}), horario = el("div.dos", {}, momento, repetir), listas = el("div");
  let tipo = "tarea";
  const poner = t => {
    tipo = t;
    texto.placeholder = guia[t];
    momento.placeholder = plazos[t] || "Mañana a las 9, en 20 minutos…";
    horario.hidden = t === "nota";
    repetir.hidden = t === "tarea" || t === "fecha";
  };
  poner(tipo);
  const nueva = formularioDe("Agregar", "Agregar a la agenda", async () => {  // queda abierto: se suelen anotar varias seguidas
    if (await intentar("agenda_agregar", {tipo, texto: texto.value, cuando: momento.value, repetir: repetir.value})) { texto.value = momento.value = ""; texto.focus(); }
  }, [segmentos("Qué agregar", [["tarea", "Tarea"], ["recordatorio", "Aviso"], ["fecha", "Fecha"], ["programada", "Automática"], ["nota", "Nota"]], tipo, poner), texto, horario], {enviar: "Agregar", volver: "Cerrar"});
  caja.append(cabecera("Lo que tienes pendiente y lo que te voy a recordar.", nueva.abrir), nueva.forma, listas);

  const cerrar = (x, estado) => () => intentar("agenda_estado", {id: x.id, estado});
  const quitar = (x, titulo = "Quitar") => boton("", cerrar(x, "cancelada"), {icono: "cerrar", "aria-label": `${titulo}: ${x.texto}`, title: titulo}, "redondo");
  const vencio = x => plazo(x).startsWith("Venció");
  const deTarea = x => {
    const espera = x.espera?.length > 0, f = renglon({icono: vencio(x) ? "ojo" : espera ? "pausa" : x.cuando ? "reloj" : "tareas", tono: vencio(x) && "mal", titulo: x.texto,
      detalle: [plazo(x), espera && `espera a ${x.espera.join(", ")}`].filter(Boolean).join(" · ")},
    boton("", cerrar(x, "hecha"), {icono: "bien", "aria-label": `Hecha: ${x.texto}`, title: "Hecha"}, "redondo"), quitar(x));
    f.classList.toggle("frenada", espera);
    return f;
  };
  const deProyecto = q => {
    const avance = el("div.barra", {role: "img", "aria-label": `${q.hechas} de ${q.total} hechas`}, el("i"));
    avance.style.setProperty("--cuanto", q.hechas / q.total);
    return bloque(q.nombre, [el("div.avance", {}, avance), hileras(q.tareas.map(deTarea))], {accion: el("small", {}, `${q.hechas} de ${q.total}`)});
  };
  const deAviso = x => renglon({icono: x.tipo === "programada" ? "lanzar" : "campana", titulo: x.texto,
    detalle: [cuando(x.cuando), x.repetir !== "no" && REPETIR.find(r => r[0] === x.repetir)[1].toLowerCase(), x.tipo === "programada" && "lo hago solo"].filter(Boolean).join(" · ")}, quitar(x, "Cancelar"));
  const dibujar = () => {
    const {tareas, proximos, notas, fechas, proyectos} = p.datos.agenda, vencidas = tareas.filter(vencio), resto = tareas.filter(x => !vencio(x));
    const parte = (titulo, cosas, una) => cosas.length > 0 && bloque(titulo, hileras(cosas.map(una)));
    const partes = [parte("Se pasó la fecha", vencidas, deTarea), parte("Próximo", proximos, deAviso), parte("Pendientes", resto, deTarea), ...proyectos.map(deProyecto),
      parte("Cumpleaños y fechas", fechas, x => renglon({icono: "campana", titulo: x.texto, detalle: `${dia(x.cuando)} · cada año`}, quitar(x))),
      parte("Notas", notas, x => renglon({icono: "lapiz", titulo: x.texto}, quitar(x)))].filter(Boolean);
    listas.replaceChildren(...(partes.length ? partes : [sinNada("tareas", "No hay nada pendiente", "Anota una tarea, un aviso o un cumpleaños. También puedes decirme: «recuérdame estirar en una hora».",
      boton("Agregar algo", () => nueva.poner(true), {icono: "mas"}))]));
  };
  dibujar();
  return {al: {agenda_lista: dibujar}};
}

// ---------- Misiones ----------

const TIEMPOS = [["0", "Sin límite"], ["15", "15 minutos"], ["30", "Media hora"], ["60", "Una hora"], ["120", "Dos horas"], ["240", "Cuatro horas"], ["480", "Ocho horas"], ["1440", "Un día entero"], ["4320", "Tres días"], ["10080", "Una semana"]];
const llevaba = s => s < 90 ? "" : s < 5400 ? `lleva ${Math.round(s / 60)} min` : `lleva ${numero(s / 3600, 1)} h`;
const VIVAS = ["en curso", "en cola", "en pausa"];

function misiones(caja) {
  const objetivo = el("textarea", {rows: "3", placeholder: "Por ejemplo: busca las facturas de este año, júntalas en una carpeta y dime cuánto suman", "aria-label": "Qué tiene que lograr", maxlength: "4000"});
  const tiempo = elegir(TIEMPOS, "0"), prioridad = elegir([["alta", "Alta"], ["normal", "Normal"], ["baja", "Baja"]], "normal");
  const listas = el("div"), abiertas = new Map();
  let espera;
  const nueva = formularioDe("Encargar una", "Encargar una misión", async () => {
    if (!await intentar("mision_crear", {objetivo: objetivo.value, minutos: Number(tiempo.value), prioridad: prioridad.value})) return false;
    objetivo.value = "";
    return true;
  }, [objetivo, el("div.dos", {}, rotulado("Cuánto puede tardar", tiempo), rotulado("Prioridad", prioridad)),
    el("small", {}, "Sigo aunque cierres esta ventana, y si se apaga la PC te pregunto si retomo donde quedé. Si algo necesita tu permiso, espero a que contestes.")], {enviar: "Encargar"});
  caja.append(cabecera("Encargos largos que hago por mi cuenta, paso a paso.", nueva.abrir), nueva.forma, listas);

  /** Lo que se abrió o se cerró a mano queda así al actualizarse. */
  const recordar = (nodo, clave, deEntrada = false) => {
    nodo.open = abiertas.get(clave) ?? deEntrada;
    nodo.addEventListener("toggle", e => { if (e.target === nodo) abiertas.set(clave, nodo.open); });
    return nodo;
  };
  const losPasos = m => {
    const pasos = m.plan?.pasos || [];
    return pasos.length > 1 && recordar(grupo(`${pasos.filter(x => x.estado === "hecho").length} de ${pasos.length} pasos`, el("ol.pasos-lista", {}, pasos.map(x => el("li." + x.estado.replace(" ", "-"), {},
      icono(ICONO_PASO[x.estado] || "punto"), el("span", {}, x.que, x.nota && el("small", {}, frase(x.nota))))))), `pasos${m.id}`);
  };
  const hacer = (m, accion) => () => intentar("mision", {id: m.id, accion});
  const cuandoFue = m => [m.simulado && "simulación", VIVAS.includes(m.estado) && llevaba(m.usados), cuando(m.terminado || m.creado)].filter(Boolean).join(" · ");
  const motivo = m => m.motivo && m.estado !== "hecho" && el("small", {}, frase(m.motivo));
  const seguir = m => m.se_puede_seguir && boton("Seguir", hacer(m, "seguir"), {icono: "lanzar"}, "boton fuerte");

  const deshacer = m => m.deshacibles > 0 && botonDeshacer(m);

  const viva = m => el("article.recuadro.mision", {}, el("header", {}, estado(m.estado, m.origen === "estudio" && m.estado === "en curso" ? "Estudiando" : undefined), el("small", {}, cuandoFue(m))),
    el("p.pedido-mision", {}, m.pedido), motivo(m), m.apuntes && el("div.apuntes", {}, m.apuntes.split("\n").map(x => el("p", {}, x))), losPasos(m),
    barra(seguir(m), ["en curso", "en cola"].includes(m.estado) && boton("Pausar", hacer(m, "pausar"), {icono: "pausa"}), boton("Cancelar", hacer(m, "cancelar"))));
  const terminada = (m, abierta) => recordar(el("details.recuadro.habilidad.mision", {}, el("summary", {}, el("b", {}, m.pedido), estado(m.estado), el("small", {}, cuandoFue(m))),
    motivo(m), m.respuesta && el("div.orion", {}, conFormato(m.respuesta)), losPasos(m), (m.se_puede_seguir || m.deshacibles > 0) && barra(seguir(m), deshacer(m))), m.id, abierta);

  const dibujar = async () => {
    const r = await intentar("misiones");
    if (!r) return;
    const vivas = r.misiones.filter(m => VIVAS.includes(m.estado)), hechas = r.misiones.filter(m => !VIVAS.includes(m.estado));
    listas.replaceChildren(...[vivas.length > 0 && bloque("Ahora", vivas.map(viva), {suelto: true}),
      hechas.length > 0 && bloque("Terminadas", hechas.map((m, i) => terminada(m, !vivas.length && i === 0)), {suelto: true}),  // si no hay nada en marcha, la última ya se lee
      !r.misiones.length && sinNada("tareas", "Todavía no me encargaste ninguna", "Sirven para lo que lleva rato: juntar información, ordenar muchos archivos o armar un proyecto.",
        boton("Encargar la primera", () => nueva.poner(true), {icono: "mas"}))].filter(Boolean));
  };
  const pronto = () => { clearTimeout(espera); espera = setTimeout(dibujar, 250); };  // varios avisos seguidos son un solo cambio
  dibujar();
  intentar("vistos").then(() => emitir({tipo: "misiones_vistas"}));
  return {al: {misiones: pronto, plan: pronto, fin: pronto}, cerrar: () => clearTimeout(espera)};
}

/** Vuelve atrás todo lo que hizo un encargo. Antes muestra qué. */
function botonDeshacer(t, alTerminar = () => {}) {
  return boton("Deshacer todo", async () => {
    const r = await intentar("deshacibles", {trabajo: t.id});
    if (!r) return;
    const n = r.acciones.length;
    if (!n) return avisar("De eso no queda nada que se pueda deshacer.");
    const aviso = tarjeta("volver", n === 1 ? "¿Deshago esto?" : `¿Deshago estas ${n} cosas?`, [lista(r.acciones.slice(0, 6).map(x => fila(x))), n > 6 && el("small", {}, `y ${n - 6} más`),
      el("small", {}, "Lo que había creado va a la Papelera. Lo que no aparece acá no tiene vuelta atrás.")],
    [boton("Deshacer todo", async () => { quitar(aviso); const x = await intentar("deshacer_trabajo", {trabajo: t.id}); if (x) avisar(frase(x.texto)); alTerminar(); }, {}, "boton fuerte"), boton("No", () => quitar(aviso))]);
  }, {"aria-label": `Deshacer todo: ${t.pedido}`});
}

// ---------- Historial ----------

const COMO = {hecha: "Hecha", cancelada: "Cancelada", vencida: "No se hizo"};

function historial(caja) {
  const listas = el("div");
  let cual = "pedidos", h = null;
  const dePedido = t => renglon({titulo: t.pedido === "[privado]" ? "Pedido en modo privado" : t.pedido, detalle: [cuando(t.creado), t.simulado && "simulación", t.motivo && t.estado !== "hecho" && frase(t.motivo)].filter(Boolean).join(" · ")}, t.deshacibles > 0 && botonDeshacer(t, dibujar), estado(t.estado));
  const deAgenda = x => renglon({icono: x.estado === "hecha" ? "bien" : "menos", tono: x.estado === "hecha" && "bien", titulo: x.texto, detalle: [COMO[x.estado], cuando(x.terminado), x.resultado].filter(Boolean).join(" · ")},
    boton("Reabrir", () => intentar("agenda_estado", {id: x.id, estado: "pendiente"}), {"aria-label": `Reabrir: ${x.texto}`}));
  const ver = () => {
    if (!h) return;
    const partes = cual === "pedidos" ? porFecha(h.trabajos, t => t.creado, dePedido) : porFecha(h.agenda, x => x.terminado, deAgenda);
    listas.replaceChildren(...(partes.length ? partes : [cual === "pedidos" ? sinNada("charla", "Todavía no me pediste nada", "Acá queda cada pedido, con cómo salió.")
      : sinNada("tareas", "Todavía no terminaste nada", "Lo que marques como hecho queda acá, y se puede reabrir.")]));
  };
  const dibujar = async () => { h = await intentar("historial") || h; ver(); };
  caja.append(cabecera("Lo que ya pasó: lo que me pediste y lo que terminaste."), el("div.filtros", {}, segmentos("Cuál", [["pedidos", "Lo que me pediste"], ["agenda", "De la agenda"]], cual, v => { cual = v; ver(); })), listas);
  dibujar();
  return {al: {agenda_lista: dibujar, fin: dibujar}};
}
