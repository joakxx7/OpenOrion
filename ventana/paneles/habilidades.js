// Habilidades: lo que ORION aprendió a hacer, qué tan probado está, y lo que averiguó con sus fuentes.

import {avisar, boton, botonSeguro, cuando, el, frase, icono, intentar, mayuscula} from "../nucleo.js";
import {barra, bloque, buscador, cabecera, elegir, enlace, estado, grupo, grupoVivo, hileras, interruptor, nota, numerada, opcion, pestanas, punteada, rotulado, sinNada, sitio, vacio} from "../piezas.js";
import {editorDePasos, limpios, plegado, porFecha, renglon} from "./pasos.js";
import {conectores, skills} from "./sumar.js";

export const habilidades = (caja, p, vista = "habilidades") => pestanas(caja, {habilidades: ["Aprendidas", c => catalogo(c, p)], skills: ["Skills", skills], conectores: ["Conectores", conectores],
  herramientas: ["Propias", propias], investigaciones: ["Investigado", investigaciones]}, vista);

const DIFICULTAD = ["", "fácil", "media", "difícil"], ORIGEN = {usuario: "La escribiste tú", experiencia: "La aprendí haciéndola", investigación: "La averigüé", importada: "Vino de otra instalación"};
const texto = pasos => pasos.map(x => typeof x === "string" ? x : x.que);

/** Una ficha que se abre. Lo que abriste sigue abierto al actualizarse. */
function ficha(abiertas, id, ...hijos) {
  const nodo = el("details.recuadro.habilidad", {open: abiertas.has(id)}, hijos);
  nodo.addEventListener("toggle", e => { if (e.target === nodo) abiertas[nodo.open ? "add" : "delete"](id); });
  return nodo;
}

// ---------- Catálogo ----------

function catalogo(caja, p) {
  const filas = el("div"), portada = el("div"), buscar = buscador("Buscar una habilidad", () => dibujar()), abiertas = new Set();
  let categoria = "", editando = false;
  const elegida = el("div");
  const dibujar = async () => {
    const r = await intentar("habilidades", {texto: buscar.value});
    if (!r || editando) return;
    elegida.replaceChildren(elegir([["", "Todas las categorías"], ...r.especialidades.map(c => [c, mayuscula(c)])], categoria, c => { categoria = c; dibujar(); }, {"aria-label": "Categoría"}));
    const ver = r.habilidades.filter(h => !categoria || h.categoria === categoria);
    filas.replaceChildren(...[
      r.revisar.length > 0 && bloque("Para revisar", hileras(r.revisar.map(x => renglon({icono: "ojo", tono: "ojo", titulo: x.nombre, detalle: frase(x.motivo)})))),
      ver.length ? bloque("Lo que sé hacer", ver.map(tarjeta), {suelto: true})
        : buscar.value || categoria ? sinNada("buscar", "No hay ninguna así", "Prueba con otras palabras o con todas las categorías.")
          : sinNada("habilidades", "Todavía no aprendí ninguna", "Aprendo cuando resuelvo algo nuevo. También puedes escribirme una.", boton("Escribir la primera", () => editar(), {icono: "mas"}))].filter(Boolean));
  };

  function tarjeta(h) {
    const hacer = async (ruta, datos) => { if (await intentar(ruta, {id: h.id, ...datos})) dibujar(); }, activa = h.estado !== "desactivada", veces = h.bien + h.mal;
    return ficha(abiertas, h.id, el("summary", {}, el("b", {}, h.nombre), estado(h.estado),
      el("small", {}, [mayuscula(h.categoria), DIFICULTAD[h.dificultad], veces ? `salió bien ${h.bien} de ${veces}` : "sin usar"].filter(Boolean).join(" · "))),
    h.motivo && el("p.ojo", {}, frase(h.motivo)), h.cuando && el("p", {}, `La uso cuando me pides: «${h.cuando}».`),
    activa && barra(boton("Usar", () => intentar("habilidad_usar", {id: h.id}), {icono: "lanzar"}, "boton fuerte"), boton("Probar sin tocar nada", () => intentar("habilidad_usar", {id: h.id, simulado: true}))),
    el("h3", {}, "Pasos"), numerada(texto(h.pasos)),
    h.requisitos.length > 0 && [el("h3", {}, "Hace falta"), punteada(h.requisitos)], h.riesgos.length > 0 && [el("h3", {}, "Cuidado con"), punteada(h.riesgos)],
    h.comprobar && el("p", {}, el("b", {}, "Cómo sé que salió: "), h.comprobar),
    h.fuentes.length > 0 && [el("h3", {}, "Fuentes"), el("ul.simples", {}, h.fuentes.map(f => el("li", {}, el("span", {}, enlace(f.titulo || f.url, f.url), el("small", {}, [sitio(f.url), f.oficial && "oficial", f.fecha].filter(Boolean).join(" · "))))))],
    el("div.opciones", {}, opcion("Usarla cuando haga falta", "", interruptor(activa, async activa => { if (!await intentar("habilidad_activar", {id: h.id, activa})) return false; dibujar(); })),
      opcion("Hacerla sin preguntar cada paso", "Salvo borrar, instalar o mandar mensajes, que se preguntan siempre.", interruptor(Boolean(h.autorizada), async si => !!await intentar("habilidad_autorizar", {id: h.id, si})))),
    h.version > 1 && versiones(h, dibujar),
    el("small", {}, [ORIGEN[h.origen], h.programa_version && `con la versión ${h.programa_version}`, h.usada && `usada ${cuando(h.usada).toLowerCase()}`, `versión ${h.version}`].filter(Boolean).join(" · ")),
    barra(boton("Editar", () => editar(h), {icono: "lapiz"}), botonSeguro("Borrar", "¿Borrarla?", () => hacer("habilidad_borrar"), "boton peligro al-final")));
  }

  async function editar(h = {nombre: "", cuando: "", categoria: "otras", pasos: [], requisitos: [], riesgos: [], comprobar: ""}) {
    const [r, c] = await Promise.all([intentar("rutinas"), intentar("habilidades")]);
    if (!r || !c) return;
    editando = true;
    p.ancho(true);
    const pasos = structuredClone(h.pasos).map(x => typeof x === "string" ? {tipo: "pedido", que: x} : x.tipo === "accion" ? x : {tipo: "pedido", que: x.que});
    const area = (valor, ejemplo) => el("textarea", {rows: "2", value: valor.join("\n"), placeholder: ejemplo}), lineas = t => t.value.split("\n").map(x => x.trim()).filter(Boolean);
    const nombre = el("input", {value: h.nombre, maxlength: "120", placeholder: "Por ejemplo, Exportar un video corto"}), cuando_ = el("input", {value: h.cuando, maxlength: "200", placeholder: "Por ejemplo: exporta el corto"});
    const cat = elegir(c.especialidades.map(x => [x, mayuscula(x)]), h.categoria), requisitos = area(h.requisitos, "Uno por renglón"), riesgos = area(h.riesgos, "Uno por renglón"), comprobar = el("input", {value: h.comprobar, placeholder: "Cómo se ve que salió bien"});
    const volver = () => { editando = false; p.ancho(false); caja.replaceChildren(portada); dibujar(); };
    const guardar = async () => {
      const datos = {nombre: nombre.value, cuando: cuando_.value, categoria: cat.value, pasos: limpios(pasos), requisitos: lineas(requisitos), riesgos: lineas(riesgos), comprobar: comprobar.value};
      if (await intentar("habilidad_guardar", {datos, id: h.id ?? null})) volver();
    };
    caja.replaceChildren(el("div.editor-seccion", {}, boton("Todas las habilidades", volver, {icono: "volver"}, "volver"),
      bloque("Qué es", [rotulado("Nombre", nombre), rotulado("Cuando me pides", cuando_), rotulado("Categoría", cat)]),
      bloque("Pasos", editorDePasos(pasos, r, ["accion", "pedido"]), {suelto: true}),
      plegado("Cuidados y cómo comprobarla", [rotulado("Qué hace falta", requisitos), rotulado("Riesgos", riesgos), rotulado("Cómo comprobarlo", comprobar)], {detalle: "Si quieres", abierto: Boolean(h.requisitos.length || h.riesgos.length || h.comprobar)})),
    el("div.pie", {}, boton("Guardar", guardar, {}, "boton fuerte"), boton("Cancelar", volver)));
    caja.closest("#contenido").scrollTop = 0;
  }

  portada.append(cabecera("Lo que aprendí a hacer y qué tan probado está.", boton("Escribir una", () => editar(), {icono: "mas"}, "boton fuerte")), el("div.filtros.dos", {}, buscar, elegida), filas,
    plegado("Llevarlas a otra PC", [
      opcion("Exportar todas", "Un archivo sin nada personal.", boton("Exportar", async () => { const r = await intentar("habilidades_exportar"); if (r?.archivo) avisar(`Guardé ${r.cuantas} en ${r.archivo}. No llevan nada personal.`); }, {icono: "descargar", "aria-label": "Exportar todas"})),
      opcion("Importar", "Entran apagadas, hasta que las revises.", boton("Elegir archivo", async () => { const r = await intentar("habilidades_importar"); if (r?.nuevas != null) { avisar(`Entraron ${contar(r.nuevas)}, apagadas hasta que las revises.${contar(r.descartadas) ? ` Descarté ${contar(r.descartadas)}.` : ""}`); dibujar(); } }, {icono: "carpeta", "aria-label": "Importar"}))],
    {detalle: "Exportar o importar"}));
  caja.append(portada);
  dibujar();
  return {al: {habilidades: dibujar}};
}

const contar = x => Array.isArray(x) ? x.length : x || 0;
const anteriores = (lista, volver) => el("ul.simples", {}, lista.map(({titulo, detalle, version, actual}) => el("li", {}, el("span", {}, titulo, detalle && el("small", {}, detalle)), !actual && boton("Volver a esta", () => volver(version), {"aria-label": `Volver a la ${titulo.toLowerCase()}`}, "boton chico"))));

function versiones(h, alVolver) {
  const filas = el("div");
  return grupoVivo("Versiones anteriores", async () => {
    const r = await intentar("habilidad_versiones", {id: h.id});
    if (r) filas.replaceChildren(anteriores(r.versiones.map(v => ({titulo: `Versión ${v.version}`, detalle: [cuando(v.momento), v.motivo].filter(Boolean).join(" · "), version: v.version, actual: v.version === h.version})),
      async version => { if (await intentar("habilidad_restaurar", {id: h.id, version})) alVolver(); }));
  }, filas);
}

// ---------- Las herramientas que programó ORION ----------

function propias(caja) {
  const filas = el("div"), abiertas = new Set(), codigo = x => el("div.vista", {tabindex: "0"}, x);
  const hacer = async (ruta, datos) => !!await intentar(ruta, datos);
  const dibujar = async () => {
    const r = await intentar("taller");
    if (!r) return;
    const atencion = [
      ...r.esperan.map(x => el("div.recuadro", {}, estado("atención", `Espera que la apruebes: ${x.titulo}`), codigo(x.vista.join("\n")), barra(boton("Usarla", () => hacer("taller_aprobar", {nombre: x.nombre}), {}, "boton fuerte")))),
      ...r.problemas.map(x => el("div.recuadro", {}, estado("mal", x.archivo), el("p", {}, `No la uso: ${x.problema}.`)))];
    filas.replaceChildren(...[atencion.length > 0 && bloque("Para mirar", atencion, {suelto: true}), r.herramientas.length > 0 && bloque("Las que programé", r.herramientas.map(tarjeta), {suelto: true}),
      !r.herramientas.length && !r.esperan.length && sinNada("lanzar", "Todavía no programé ninguna", "Pídeme algo que no sepa hacer, por ejemplo: «prográmate una herramienta que pase números a romanos».")].filter(Boolean));
  };

  function tarjeta(h) {
    const probadas = h.resultado?.filas || [], bien = probadas.filter(f => f.bien).length, datos = f => Object.entries(f.argumentos).map(([k, v]) => `${k} ${v}`).join(", ");
    return ficha(abiertas, h.nombre, el("summary", {}, el("b", {}, h.titulo), estado(h.activa ? "activa" : "desactivada", h.cambio ? "Cambió por fuera" : undefined),
      el("small", {}, [h.veces ? `la usé ${h.veces} ${h.veces === 1 ? "vez" : "veces"}` : "sin usar", h.version > 1 && `versión ${h.version}`].filter(Boolean).join(" · "))),
    h.cambio && el("p.ojo", {}, "Alguien cambió su archivo, así que la apagué. Si fuiste tú, vuelve a encenderla."), el("p", {}, h.descripcion), el("p", {}, icono("permisos"), ` ${h.toca}.`),
    el("div.opciones", {}, opcion("Usarla cuando haga falta", "", interruptor(h.activa, activa => hacer("taller_activar", {nombre: h.nombre, activa})))),
    h.parametros.length > 0 && [el("h3", {}, "Le doy"), punteada(h.parametros.map(x => `${x.descripcion}${x.opcional ? " (si hace falta)" : ""}`))],
    probadas.length > 0 && grupo(`Pruebas: ${bien} de ${probadas.length} bien`, punteada(probadas.map(f => `${datos(f) || "Sin datos"}: ${f.detalle}`)), el("small", {}, cuando(h.resultado.momento))),
    grupo("Ver el código", codigo(h.codigo)),
    h.anteriores.length > 0 && grupo("Versiones anteriores", anteriores(h.anteriores.map(v => ({titulo: `Versión ${v}`, version: v})), version => hacer("taller_volver", {nombre: h.nombre, version}))),
    el("small", {}, `La pediste ${cuando(h.creada).toLowerCase()}: «${h.pedido}»`),
    barra(boton("Probarla", () => hacer("taller_probar", {nombre: h.nombre}), {icono: "lanzar"}), botonSeguro("Borrar", "¿Borrarla?", () => hacer("taller_borrar", {nombre: h.nombre}), "boton peligro al-final")));
  }

  caja.append(cabecera("Programas chicos que me hice para algo que no sabía. Para cambiar uno, pídemelo."), filas,
    nota("Cada una corre encerrada: no llega a tus archivos ni a internet, salvo a lo que dice su ficha."));
  dibujar();
  return {al: {taller: dibujar}};
}

// ---------- Investigaciones ----------

const RESPALDO = {ninguno: ["mal", "Sin respaldo"], bajo: ["atención", "Poco respaldo"], medio: ["bien", "Respaldo medio"], alto: ["bien", "Bien respaldado"]};
const respaldo = (cual, detalle) => estado(RESPALDO[cual]?.[0] || "menos", [RESPALDO[cual]?.[1] || cual, detalle].filter(Boolean).join(": "));

function investigaciones(caja) {
  const filas = el("div"), portada = el("div"), buscar = buscador("Buscar en lo que averigüé", () => dibujar());
  const una = x => renglon({icono: x.tipo === "estudio" ? "memoria" : "buscar", titulo: x.tema, detalle: [x.tipo === "estudio" ? "Estudio" : "Consulta", cuando(x.momento), x.fuentes && `${x.fuentes} fuentes`].filter(Boolean).join(" · "),
    lineas: [x.respaldo && x.estado === "terminada" ? respaldo(x.respaldo) : estado(x.estado)], accion: "Leer", alTocar: () => leer(x.id)});
  const dibujar = async () => {
    const r = await intentar("investigaciones", {texto: buscar.value});
    if (r) filas.replaceChildren(...(r.investigaciones.length ? porFecha(r.investigaciones, x => x.momento, una)
      : [buscar.value ? sinNada("buscar", "No averigüé nada con esas palabras") : sinNada("buscar", "Todavía no investigué nada", "Pídeme, por ejemplo: «investiga por qué OBS se ve entrecortado».")]));
  };
  const leer = async id => {
    const x = await intentar("investigacion", {id});
    if (!x) return;
    const volver = () => { caja.replaceChildren(portada); dibujar(); }, i = x.informe || {};
    caja.replaceChildren(el("div", {}, boton("Todas las investigaciones", volver, {icono: "volver"}, "volver"), el("h2.grande", {}, x.tema),
      el("small", {}, [x.tipo === "estudio" ? `Estudio de ${Math.round((i.usados || 0) / 60)} de ${i.minutos || 0} minutos` : "Consulta", cuando(x.momento)].join(" · ")),
      x.tipo === "estudio" ? estudio(i) : informe(i),
      el("div.barra-botones.al-final", {}, botonSeguro("Borrar", "¿Borrarla?", async () => { if (await intentar("investigacion_borrar", {id})) volver(); }))));
    caja.closest("#contenido").scrollTop = 0;
  };
  portada.append(cabecera("Lo que busqué en internet, con sus fuentes y qué tan de acuerdo estaban."), el("div.filtros", {}, buscar), filas);
  caja.append(portada);
  dibujar();
  return {al: {fin: dibujar}};
}

const conFuentes = paso => [paso.que, paso.fuentes?.length > 0 && el("small", {}, `Según ${paso.fuentes.map(n => `[${n}]`).join(" ")}`)];

function informe(i) {
  const parte = (titulo, textos) => textos?.length > 0 && bloque(titulo, punteada(textos));
  return el("div.informe", {}, i.respuesta ? el("p.respuesta", {}, i.respuesta) : vacio("No encontré una respuesta confiable."), i.respaldo && respaldo(i.respaldo, i.respaldo_detalle),
    i.pasos?.length > 0 && bloque("Pasos", numerada(i.pasos.map(conFuentes))), parte("Hace falta", i.requisitos), parte("Cuidado con", i.riesgos),
    i.comprobar && bloque("Cómo comprobarlo", el("p", {}, i.comprobar)), parte("En esto no se ponen de acuerdo", i.contradicciones), parte("Quedó viejo", i.viejo), parte("No lo pude averiguar", i.falta),
    i.fuentes?.length > 0 && bloque("Fuentes", i.fuentes.map(f => el("div.fuente", {}, el("b", {}, `[${f.n}] `), enlace(f.titulo || f.url, f.url),
      el("small", {}, [sitio(f.url), f.oficial && "oficial", f.fecha, f.version].filter(Boolean).join(" · ")), el("small", {}, mayuscula(f.visto || "")),
      f.notas?.length > 0 && grupo("Qué saqué de acá", punteada(f.notas.map(n => n.dato)))))));
}

const estudio = i => el("div.informe", {}, i.resumen && el("p.respuesta", {}, i.resumen), i.ideas?.length > 0 && bloque("Ideas principales", punteada(i.ideas)),
  i.temario?.length > 0 && bloque("Temario", el("ol.pasos-lista", {}, i.temario.map((t, n) => el("li", {}, icono(i.partes?.[n]?.respuesta ? "bien" : "punto"), el("span", {}, t))))),
  (i.partes || []).map(x => plegado(x.tema, informe(x))));
