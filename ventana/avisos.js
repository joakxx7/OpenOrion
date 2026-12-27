// Las tarjetas de arriba a la derecha: recordatorios, lo que terminó por su cuenta, descargas en curso y problemas.

import {$, al, api, avisar, boton, conFormato, el, frase, gustos, icono, intentar, mayuscula, peso, quitar} from "./nucleo.js";
import {estado, fila, lista} from "./piezas.js";

/** Se queda hasta que el usuario la cierre. */
export function tarjeta(dibujo, titulo, cuerpo, botones, datos = {role: "status"}) {
  const t = el("div.aviso.fijo", datos, el("header", {}, icono(dibujo), el("strong", {}, titulo)), el("div", {}, cuerpo), el("div.botones", {}, botones));
  $("avisos").prepend(t);
  return t;
}

/** Una versión nueva. Se instala solo con ese clic. */
export function ofrecerVersion(r) {
  const t = tarjeta("info", `Hay una versión nueva: ${r.version}`, conFormato(mayuscula(r.notas || "")),
    [boton("Actualizar", () => { intentar("actualizar_instalar"); quitar(t); }, {}, "boton fuerte"), boton("Ahora no", () => quitar(t))]);
}

const reloj = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

export function conectarAvisos(datos, voz, paneles) {
  const hablar = texto => { if (gustos.hablar !== "nunca") voz.boca.decir(texto, {oculta: true}); };
  const ver = (panel, vista, antes = () => {}) => boton("Ver", () => { antes(); paneles.abrir(panel, vista); });

  // ---------- Recordatorios y avisos ----------

  // La tarjeta y la campana llegan en el momento. La lectura espera el final de la respuesta.
  const pendientes = new Map();
  al("fin", e => {
    const leer = pendientes.get(e.trabajo);
    pendientes.delete(e.trabajo);
    if (!leer || datos.parada || paneles.escena.actual?.id !== e.trabajo || e.estado === "cancelado") return;
    for (const aviso of leer) if (aviso.tarjeta.isConnected) hablar(aviso.texto);
  });
  al("parada ajustes", e => { if (e.activa || e.charla_nueva || datos.ajustes.silencio) pendientes.clear(); });
  al("recordatorio", e => {
    const t = tarjeta("campana", "Recordatorio", [e.texto, e.cuando && el("small", {}, `Era ${e.cuando}`)], [boton("Listo", () => quitar(t)), boton("En 10 minutos", async () => {
      if (await intentar("agenda_agregar", {tipo: "recordatorio", texto: e.texto, cuando: "en 10 minutos"})) quitar(t);
    })], {role: "alert"});
    voz.campana(784, 988, 1175);
    const texto = `Recordatorio: ${e.texto}.${e.cuando ? ` Era ${e.cuando}.` : ""}`;
    const actual = paneles.escena.actual;
    if (actual && !actual.listo && (voz.boca.hablando || actual.estado === "hablando")) {
      if (gustos.hablar === "nunca" || voz.boca.callada) return;
      if (!pendientes.has(actual.id)) pendientes.set(actual.id, []);
      pendientes.get(actual.id).push({tarjeta: t, texto});
    } else hablar(texto);
  });

  al("aviso", e => {
    const t = tarjeta("ojo", e.titulo, e.texto, [e.panel && ver(e.panel, e.vista, () => quitar(t)), boton("Listo", () => quitar(t))].filter(Boolean));
    voz.campana(660, 520);
  });

  al("version_nueva", ofrecerVersion);

  al("habito", e => {  // algo que pide siempre a la misma hora
    const contestar = async acepta => {
      if (await intentar("habito", {clave: e.clave, acepta}) === null) return;
      quitar(t);
      if (acepta) avisar("Listo, queda en Tareas. Desde ahí lo cambias o lo sacas.");
    };
    const t = tarjeta("reloj", "¿Lo dejo fijo?", e.texto, [boton(e.si, () => contestar(true), {}, "boton fuerte"), boton("No, gracias", () => contestar(false))]);
  });

  al("resumen_dia", e => {
    const t = tarjeta("reloj", "Tu día", conFormato(e.texto), [boton("Listo", () => quitar(t))]);
    voz.campana(660, 784, 988);
  });

  const dichos = new Map();
  al("aviso_interno", e => {  // el mismo problema no se repite más de una vez por minuto
    if (performance.now() - (dichos.get(e.texto) ?? -1e9) < 60000) return;
    dichos.set(e.texto, performance.now());
    avisar(frase(e.texto), "error", 10);
  });
  al("recuerdo_nuevo", e => avisar(`Lo tendré en cuenta: ${e.texto}. Puedes corregirlo en Memoria.`));

  // ---------- Lo que terminó por su cuenta ----------

  const misiones = new Set();
  const quitarlas = () => { for (const t of misiones) quitar(t); misiones.clear(); };
  const mostrar = (titulo, cuerpo, dibujo, vista = "misiones") => {
    const t = tarjeta(dibujo, titulo, cuerpo, [ver("tareas", vista, () => { quitarlas(); intentar("vistos"); }), boton("Listo", () => {
      quitar(t);
      misiones.delete(t);
      if (!misiones.size) intentar("vistos");
    })]);
    t.classList.add("terminado");  // en una ventana angosta espera a que se cierre el panel, para no taparlo
    misiones.add(t);
  };
  al("misiones_vistas", quitarlas);
  al("mision_lista", e => {
    if (paneles.id === "tareas" || e.simulado) return;
    if (e.estado === "en pausa" && e.motivo === "la pausaste" || e.callado && e.estado !== "hecho") return;
    const corta = e.respuesta.length > 180 ? e.respuesta.slice(0, 180).replace(/\s+\S*$/, "…") : e.respuesta;
    mostrar(e.pedido, [estado(e.estado), el("small", {}, corta || frase(e.motivo || ""))], "tareas");
    if (e.callado || e.ocupado) return;  // la tarjeta queda sin interrumpir la respuesta en curso
    voz.campana(660, 880, 1100);
    hablar(e.estado === "hecho" ? `Terminé esto: ${e.pedido}.` : `Esto no salió del todo: ${e.pedido}.`);
  });

  /** Un encargo que se cortó al cerrarse ORION no sigue solo: lo decide el usuario. */
  function aMedias(x) {
    const decidir = accion => async () => { if (await intentar("mision", {id: x.id, accion}) === null) return; quitar(t); misiones.delete(t); if (!misiones.size) intentar("vistos"); };
    const t = tarjeta("ojo", "Quedó a medias", [el("span", {}, x.pedido.length > 160 ? `${x.pedido.slice(0, 160)}…` : x.pedido), el("small", {}, "Se cerró ORION mientras lo hacía. ¿Sigo desde donde quedé?")],
      [boton("Seguir", decidir("seguir"), {}, "boton fuerte"), boton("Dejarlo así", decidir("cancelar")), ver("tareas", "misiones", quitarlas)]);
    misiones.add(t);
  }

  /** Lo que pasó mientras el usuario no estaba, junto y sin repetir las tarjetas sueltas. */
  function resumen(titulo, todos) {
    if (!todos.length || paneles.id === "tareas") return;
    quitarlas();
    const trabajos = todos.filter(x => !x.cortado);
    for (const x of todos.filter(x => x.cortado).slice(-3)) aMedias(x);
    if (!trabajos.length) return;
    mostrar(titulo, [lista(trabajos.slice(-4).map(x => { const f = fila(x.pedido); f.append(estado(x.estado)); return f; })), trabajos.length > 4 && el("small", {}, `y ${trabajos.length - 4} más`)], "reloj",
      trabajos.some(x => ["mision", "estudio"].includes(x.origen)) ? "misiones" : "historial");
  }
  al("resumen", e => resumen(e.minutos < 60 ? `Mientras no estabas (${e.minutos} minutos)` : "Mientras no estabas", e.trabajos));
  resumen("Desde la última vez", datos.sin_ver);

  // ---------- Descargas, reparaciones y mediciones ----------

  const progresos = new Map();
  al("tarea", async e => {
    let p = progresos.get(e.titulo);
    if (e.estado === "en curso") {
      if (!p) {
        const paso = el("small"), barra = el("div.barra", {}, el("i"));
        p = {nodo: tarjeta("girar", e.titulo, [paso, barra], [boton("Cancelar", () => intentar("cancelar_tarea", {titulo: e.titulo}))]), paso, barra};
        progresos.set(e.titulo, p);
      }
      p.paso.textContent = [e.paso, e.detalle].filter(Boolean).join(" · ") || "Empezando";
      p.barra.hidden = e.total == null;  // todavía no se sabe cuánto falta
      p.barra.style.setProperty("--cuanto", e.total ?? 0);
      return;
    }
    quitar(p?.nodo);
    progresos.delete(e.titulo);
    if (e.estado === "error") avisar(`${e.titulo}: ${frase(e.error)}`, "error", 15);
    else avisar(`${e.titulo}: ${e.estado === "listo" ? "listo" : "cancelado"}.`);
    const {oido, boca} = await api("estado").catch(() => datos);
    Object.assign(datos, {oido, boca});
  });

  // ---------- Si se instaló sin descargar los modelos, o si alguien los borró ----------

  api("componentes").then(({piezas}) => {
    const mudo = datos.ajustes.motor === "claude", faltan = piezas.filter(x => x.estado !== "listo" && !(mudo && /^(ollama$|qwen)/.test(x.id)));
    if (!faltan.length) return;
    const t = tarjeta("ojo", "Me falta algo para andar completo", [lista(faltan.map(x => fila(x.titulo, peso(x.megas)))),
      el("small", {}, "Si se corta, sigue desde donde quedó.")],
      [boton("Descargar", async () => { if (await intentar("reparar", {todo: false})) quitar(t); }, {}, "boton fuerte"), boton("Después", () => quitar(t))]);
  }).catch(() => {});

  // ---------- Mientras mira cómo se hace algo ----------

  let mirando = null, descartar = false;
  setInterval(() => { if (mirando) mirando.tiempo.textContent = `${reloj((performance.now() - mirando.desde) / 1000)} de ${reloj(mirando.maximo)}`; }, 500);
  function ensenanza(e) {
    if (e.activo) {
      if (!mirando) {
        const tiempo = el("b"), pasos = el("ol.numerada");
        const nodo = tarjeta("ojear", "Te estoy mirando", [tiempo, pasos], [
          boton("Terminé", () => intentar("ensenanza", {activa: false}), {}, "boton fuerte"), boton("Descartar", () => { descartar = true; intentar("ensenanza", {activa: false}); })], {role: "status"});
        nodo.classList.add("mirando");
        mirando = {nodo, tiempo, pasos};
      }
      Object.assign(mirando, {desde: performance.now() - e.segundos * 1000, maximo: e.maximo});
      const desde = Math.max(0, e.pasos.length - 4);
      mirando.pasos.replaceChildren(...e.pasos.slice(desde).map(x => el("li", {}, x)));
      mirando.pasos.style.setProperty("counter-reset", `paso ${desde}`);
      return;
    }
    if (!mirando) return;
    quitar(mirando.nodo);
    mirando = null;
    if (e.motivo) avisar(`Dejé de mirar: ${frase(e.motivo)}`);
    if (!descartar && e.pasos.length) paneles.abrir("rutinas", {borrador: {nombre: e.nombre, pasos: e.pasos}});
    descartar = false;
  }
  al("ensenanza", ensenanza);
  if (datos.ensenanza.activo) ensenanza(datos.ensenanza);
}
