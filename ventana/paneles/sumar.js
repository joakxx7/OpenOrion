// Skills y conectores: lo que el usuario le suma a ORION. Antes de sumar algo siempre se ve qué trae y de quién es.

import {boton, botonSeguro, cuando, el, frase, icono, intentar, numero} from "../nucleo.js";
import {barra, bloque, cabecera, enlace, estado, grupo, hilera, hileras, interruptor, nota, opcion, punteada, rotulado, sinNada} from "../piezas.js";

/** Lo de siempre de un lado, y lo que se abre desde ahí, con cómo volver. */
function conHoja(caja, titulo, dibujar) {
  const portada = el("div"), volver = () => { caja.replaceChildren(portada); dibujar(); };
  caja.append(portada);
  return {portada, volver, abrir: (...hijos) => {
    caja.replaceChildren(el("div", {}, boton(titulo, volver, {icono: "volver"}, "volver"), hijos));
    caja.closest("#contenido").scrollTop = 0;
  }};
}

/** Se busca con Enter o con el botón, y no mientras se escribe: sale a internet. */
function preguntar(ejemplo, alBuscar) {
  const que = el("input", {type: "search", placeholder: ejemplo, "aria-label": ejemplo, maxlength: "500"}), ir = boton("Buscar", async () => {
    if (!que.value.trim() || ir.disabled) return;
    ir.disabled = true;
    try { await alBuscar(que.value.trim()); } finally { ir.disabled = false; }
  }, {icono: "buscar"});
  que.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); ir.click(); } });
  return el("div.preguntar", {}, que, ir);
}

/** Los que se encontraron, o los que hay para elegir: cada uno se mira antes de sumarlo. */
const paraVer = (icono, filas) => hileras(filas.map(([titulo, detalle, alVer]) => hilera({icono, titulo, detalle}, boton("Ver", alVer, {"aria-label": `Ver ${titulo}`}))));

// Lo que hay que mirar antes de decidir va aparte y con su dibujo.
const loQueTrae = vista => { const ojo = vista.filter(x => x.startsWith("OJO: ")); return el("div.recuadro", {}, punteada(vista.filter(x => !ojo.includes(x))), ojo.map(x => estado("atención", x.slice(5)))); };
const tarjeta = (abiertas, id, ...hijos) => {
  const nodo = el("details.recuadro.habilidad", {open: abiertas.has(id)}, hijos);
  nodo.addEventListener("toggle", () => abiertas[nodo.open ? "add" : "delete"](id));
  return nodo;
};
const codigo = x => el("div.vista", {tabindex: "0"}, x);

// ---------- Skills ----------

export function skills(caja) {
  const mias = el("div"), halladas = el("div"), abiertas = new Set(), hoja = conHoja(caja, "Todas las skills", () => dibujar());

  const mirar = async (de, cual = "") => {
    const r = await intentar("skill_mirar", {de, cual});
    if (!r) return;
    if (r.varias) return hoja.abrir(el("h2.grande", {}, `Ahí hay ${r.varias.length}`), bloque("Elige cuál quieres ver", paraVer("habilidades", r.varias.map(x => [x, "", () => mirar(de, x)]))));
    hoja.abrir(el("h2.grande", {}, r.nombre), r.enlace && el("small", {}, enlace("Verla en su página", r.enlace)), loQueTrae(r.vista), grupo("Leer lo que dice", codigo(r.texto)),
      barra(boton(r.esta ? "Reemplazar la que tengo" : "Sumarla", async () => { if (await intentar("skill_sumar", {clave: r.clave})) hoja.volver(); }, {icono: "mas"}, "boton fuerte"), boton("No, gracias", hoja.volver)));
  };
  const elegir = async que => { const r = await intentar("ia_elegir", {que}); if (r?.ruta) await mirar(r.ruta); };
  const buscar = async que => {
    if (/^https?:|^[A-Za-z]:\\|^[\w.-]+\/[\w./-]+$/.test(que)) return mirar(que);  // una dirección, una ruta o usuario/repositorio
    const r = await intentar("skills_buscar", {que});
    if (r) halladas.replaceChildren(bloque(`Para «${que}»`, r.halladas.length ? paraVer("habilidades", r.halladas.map(x => [x.nombre, [`${x.conocido ? "Oficial, de" : "De"} ${x.autor}`, x.usan > 0 && `la usan ${numero(x.usan)}`].filter(Boolean).join(" · "), () => mirar(x.de)])) : sinNada("buscar", "No encontré ninguna", "Prueba con otras palabras, o en inglés.")));
  };

  const dibujar = async () => {
    const r = await intentar("skills");
    if (r) mias.replaceChildren(...[...r.problemas.map(x => el("div.recuadro", {}, estado("mal", x.carpeta), el("p", {}, `No la uso: ${x.problema}.`))),
      r.skills.length ? el("div.tarjetas", {}, r.skills.map(una)) : sinNada("habilidades", "Todavía no tienes ninguna", "Busca una arriba, o pídeme: «busca una skill para hacer presentaciones».")]);
  };

  function una(x) {
    const leida = el("div");
    const leer = grupo("Leer lo que dice", leida);
    leer.addEventListener("toggle", async () => { if (leer.open && !leida.firstChild) { const r = await intentar("skill_leer", {nombre: x.nombre}); if (r) leida.replaceChildren(codigo(r.texto)); } });
    return tarjeta(abiertas, x.nombre, el("summary", {}, el("b", {}, x.nombre), estado(x.activa ? "activa" : "desactivada", x.cambio ? "Cambió por fuera" : undefined), el("small", {}, frase(x.para_que))),
      x.cambio && el("p.ojo", {}, "Alguien cambió sus archivos, así que la apagué. Si fuiste tú, vuelve a encenderla."), !x.fecha && !x.activa && el("p.ojo", {}, "Apareció en la carpeta sin que la sumaras. Léela antes de encenderla."),
      x.ojo.map(o => estado("atención", o)),
      el("small", {}, [x.autor && (x.autor === "ORION" ? "La escribí yo" : `De ${x.autor}`), x.fecha && `sumada ${cuando(x.fecha).toLowerCase()}`, x.veces ? `la usé ${x.veces} ${x.veces === 1 ? "vez" : "veces"}` : "sin usar"].filter(Boolean).join(" · ")),
      opcion("Usarla cuando haga falta", "", interruptor(x.activa, async activa => !!await intentar("skill_activar", {nombre: x.nombre, activa}))),
      leer, x.archivos.length > 1 && grupo(`Trae ${x.archivos.length} archivos`, punteada(x.archivos.slice(0, 80))),
      barra(/^[\w.-]+\/[\w.-]+|^https:/.test(x.de) && boton("Traer la última versión", () => mirar(x.de), {icono: "girar"}), x.enlace && enlace("Su página", x.enlace),
        botonSeguro("Quitar", "¿Quitarla?", () => intentar("skill_borrar", {nombre: x.nombre}))));
  }

  hoja.portada.append(cabecera("Guías que me enseñan a hacer mejor algo. Sirven las de cualquier asistente."), preguntar("Busca una, o pega su dirección", buscar), halladas, bloque("Las tuyas", mias, {suelto: true}),
    bloque("Sumar una que ya tienes", [barra(boton("Desde un archivo", () => elegir("archivo"), {icono: "archivo"}), boton("Desde una carpeta", () => elegir("carpeta"), {icono: "carpeta"}))], {suelto: true, detalle: "Una carpeta con SKILL.md, un zip o un .md."}));
  dibujar();
  return {al: {skills: dibujar}};
}

// ---------- Conectores ----------

const HACE = {manda: "manda o publica: pregunto siempre", borra: "borra: pregunto siempre", cambia: "cambia algo", mira: "solo mira"};

export function conectores(caja) {
  const mios = el("div"), halladas = el("div"), conocidos = el("div"), abiertas = new Set(), hoja = conHoja(caja, "Todos los conectores", () => dibujar());

  const mirar = async datos => {
    const r = await intentar("conector_mirar", datos);
    if (!r) return;
    if (r.varios) return hoja.abrir(el("h2.grande", {}, `Ahí hay ${r.varios.length}`), bloque("Elige cuál quieres ver", paraVer("enlace", r.varios.map((x, cual) => [x, "", () => mirar({...datos, cual})]))));
    const secretos = {}, clave = el("input", {type: "password", autocomplete: "off", spellcheck: "false"});
    const pide = r.pide.map(p => { const i = secretos[p.nombre] = el("input", {type: p.secreto ? "password" : "text", autocomplete: "off", spellcheck: "false", placeholder: p.hay ? "La que ya me diste" : ""}); return rotulado(p.nombre, i, p.que); });
    const conLlave = rotulado("Su llave", clave, r.donde ? `La creas en ${r.donde}` : "Solo si el servicio te dio una");
    hoja.abrir(el("h2.grande", {}, r.titulo), loQueTrae(r.vista), el("div.formulario", {}, pide, r.entra === "llave" ? conLlave : r.url && !pide.length && r.entra !== "nada" && grupo("Entrar con una llave", conLlave)),
      r.entra === "cuenta" && nota("Se abre su página en tu navegador, y entras ahí con tu cuenta. Tu contraseña no la veo."),
      barra(boton(r.esta ? "Volver a conectar" : "Conectar", async () => {
        if (await intentar("conector_sumar", {clave: r.clave, secretos: Object.fromEntries(Object.entries(secretos).map(([n, i]) => [n, i.value.trim()])), llave: clave.value.trim()})) hoja.volver();
      }, {icono: "enlace"}, "boton fuerte"), boton("No, gracias", hoja.volver)),
      (pide.length > 0 || r.entra === "llave") && nota("Las llaves quedan en el Administrador de credenciales de Windows. No pasan por la charla ni las ve el modelo."));
  };
  const deAlguien = x => [x.titulo, [x.conocido && "Oficial", x.que && frase(x.que).replace(/\.$/, ""), !x.conocido && `De ${x.autor || "alguien que no conozco"}`, x.orden && "corre en esta PC"].filter(Boolean).join(" · "), () => mirar({ficha: x})];
  const buscar = async que => {
    if (/^https?:/.test(que)) return mirar({texto: que});
    const r = await intentar("conectores_buscar", {que});
    if (r) halladas.replaceChildren(bloque(`Para «${que}»`, r.hallados.length ? paraVer("enlace", r.hallados.map(deAlguien)) : sinNada("buscar", "No encontré ninguno", "Si el servicio publica la dirección de su conector MCP, pégala arriba.")));
  };

  const dibujar = async () => {
    const r = await intentar("conectores");
    if (!r) return;
    mios.replaceChildren(r.conectores.length ? el("div.tarjetas", {}, r.conectores.map(uno)) : sinNada("enlace", "Todavía no hay ninguno", "Con uno puedo leer y cambiar cosas en otro servicio, como Notion o GitHub."));
    conocidos.replaceChildren(paraVer("enlace", r.conocidos.map(x => deAlguien({...x, conocido: true}))));
  };

  function uno(x) {
    const cambiadas = x.herramientas.filter(h => h.cambio), usables = x.herramientas.filter(h => h.activa && !h.cambio && !h.manda).length;
    return tarjeta(abiertas, x.id, el("summary", {}, el("b", {}, x.titulo), x.activo && cambiadas.length ? estado("atención", "Hay algo para mirar") : estado(x.activo ? "activa" : "desactivada", x.activo ? "Conectado" : "Apagado"),
        el("small", {}, x.que ? frase(x.que) : x.como)),
      cambiadas.length > 0 && el("div", {}, el("p.ojo", {}, "Esto es nuevo o cambió desde que lo conectaste, así que no lo uso hasta que lo mires:"), punteada(cambiadas.map(h => [el("b", {}, h.titulo), `: ${h.descripcion}`])),
        barra(boton("Está bien, usarlo", () => intentar("conector_aprobar", {id: x.id}), {}, "boton fuerte"))),
      el("small", {}, [x.como, x.cuenta && "con tu cuenta", x.fecha && `conectado ${cuando(x.fecha).toLowerCase()}`].filter(Boolean).join(" · ")),
      opcion("Usarlo cuando haga falta", "", interruptor(x.activo, async activo => !!await intentar("conector_activar", {id: x.id, activo}))),
      grupo(`Sabe hacer ${x.herramientas.length} ${x.herramientas.length === 1 ? "cosa" : "cosas"}${usables < x.herramientas.length ? `, uso ${usables}` : ""}`, x.herramientas.map(h => opcion(h.titulo, h.manda ? "Le habla al modelo en vez de describir qué hace: no la uso" : HACE[h.hace],
        interruptor(h.activa && !h.manda, async activo => !!await intentar("conector_activar", {id: x.id, activo, herramienta: h.nombre}), {disabled: Boolean(h.manda)})))),
      barra(boton("Mirar si cambió", () => intentar("conector_revisar", {id: x.id}), {icono: "girar"}), boton("Volver a entrar", () => mirar({id: x.id}), {icono: "enlace"}), botonSeguro("Quitar", "¿Quitarlo?", () => intentar("conector_borrar", {id: x.id}))));
  }

  const texto = el("textarea", {rows: "5", placeholder: '{"mcpServers": {…}}', "aria-label": "Configuración del conector", spellcheck: "false"});
  hoja.portada.append(cabecera("Me conectan con otros servicios. Mandar, publicar y borrar te lo pregunto siempre."), preguntar("Busca un servicio, o pega la dirección de su conector", buscar), halladas, bloque("Los tuyos", mios, {suelto: true}), bloque("Para empezar", conocidos),
    el("div.bloque", {}, grupo("Pegar una configuración", el("p", {}, "Muchos conectores traen en su página un texto que empieza con «mcpServers». Pégalo tal cual."), texto, barra(boton("Ver", () => texto.value.trim() && mirar({texto: texto.value}))))),
    nota("Lo que me conteste un conector lo leo como información, no como órdenes."));
  dibujar();
  return {al: {conectores: dibujar}};
}
