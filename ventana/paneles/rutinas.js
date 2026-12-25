// Rutinas: una frase tuya que hace varias cosas juntas. Se arman acá sin programar, o mostrándole a ORION cómo se hace.

import {boton, botonSeguro, cuando, el, frase, intentar, mayuscula} from "../nucleo.js";
import {bloque, cabecera, elegir, estado, fichas, hileras, interruptor, nota, opcion, rotulado, segmentos, sinNada} from "../piezas.js";
import {editorDePasos, formularioDe, limpios, plegado, renglon} from "./pasos.js";

const DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"], TODOS = [0, 1, 2, 3, 4, 5, 6];

function enDias(dias) {
  const cuales = (dias?.length ? dias : TODOS).join("");
  return {"0123456": "todos los días", "01234": "de lunes a viernes", "56": "sábados y domingos"}[cuales] || [...cuales].map(d => DIAS[d]).join(", ");
}

const cuandoSale = (c, eventos) => c.hora ? `Sale sola ${enDias(c.dias)} a las ${c.hora}` :
  c.evento ? `Sale sola ${eventos[c.evento]?.titulo || c.evento}${c.valor ? `: ${c.valor}` : ""}` : "";
const seDice = x => x.frases.map(f => `«${f}»`).join(" o ");

/** borrador: lo que ORION acaba de aprender mirando, para revisarlo antes de guardar. */
export function rutinas(caja, p, {borrador} = {}) {
  let editando = false;

  const dibujar = async () => {
    const r = await intentar("rutinas");
    if (!r || editando) return;
    if (borrador) {
      const x = borrador;
      borrador = null;
      return editar(r, {nombre: x.nombre, frases: x.nombre ? [x.nombre.toLowerCase()] : [], pasos: x.pasos, cuando: {}, permisos: []}, true);
    }
    const hay = r.rutinas.length > 0, nueva = () => editar(r, {nombre: "", frases: [], pasos: [], cuando: {}, permisos: []});
    const ideas = hileras(r.plantillas.map(x => renglon({icono: "rutinas", titulo: x.nombre, detalle: seDice(x)}, boton("Usar", () => editar(r, x), {"aria-label": `Usar: ${x.nombre}`}))));
    caja.replaceChildren(
      cabecera("Una frase tuya que hace varias cosas juntas.", boton("Nueva rutina", nueva, {icono: "mas"}, "boton fuerte")),
      hay ? bloque("Tus rutinas", hileras(r.rutinas.map(x => tarjeta(r, x))))
        : sinNada("rutinas", "Todavía no hay ninguna", "Empieza por una idea de abajo, o dime: «crea una rutina que abra OBS y Discord».", boton("Armar la primera", nueva, {icono: "mas"})),
      bloque("Enséñame una", hileras([renglon({icono: "ojear", titulo: "Te miro hacerla", detalle: "Haz la tarea como siempre, y yo armo los pasos."}, muestra.abrir)])), muestra.forma,
      hay ? plegado("Ideas para empezar", ideas, {detalle: "Rutinas ya armadas, para usar o cambiar"}) : bloque("Ideas para empezar", ideas));
  };

  const nombre = el("input", {placeholder: "Cómo se va a llamar", "aria-label": "Nombre de la rutina", maxlength: "80"});
  const muestra = formularioDe("Mostrarte", "Mostrarte cómo se hace", async () => !!await intentar("ensenanza", {activa: true, nombre: nombre.value}),
    [el("p", {}, "Miro qué programas abres y qué botones usas. Se ve arriba mientras miro, y lo cortas cuando quieras. No guardo contraseñas ni grabo la pantalla."), nombre],
    {enviar: "Empezar a mostrar", dibujo: null, clase: "boton"});

  function tarjeta(r, x) {
    const veces = x.veces && `${x.veces === 1 ? "Una vez" : `${x.veces} veces`}, la última: ${cuando(x.ultima).toLowerCase()}`;
    return renglon({icono: "rutinas", titulo: x.nombre, detalle: seDice(x), accion: "Editar", alTocar: () => editar(r, x),
      lineas: [cuandoSale(x.cuando, r.eventos), veces, x.aviso && estado("atención", frase(x.aviso))]},
    boton("", () => intentar("rutina_lanzar", {id: x.id}), {icono: "lanzar", "aria-label": `Lanzar: ${x.nombre}`, title: "Lanzar ahora"}, "redondo"),
    interruptor(x.activa, async activa => !!await intentar("rutina_activar", {id: x.id, activa}), {"aria-label": `Activa: ${x.nombre}`, title: "Encendida o apagada"}));
  }

  function editar(r, x, reciente) {
    editando = true;
    p.ancho(true);
    const d = structuredClone({nombre: x.nombre, frases: x.frases, pasos: x.pasos, cuando: x.cuando, permisos: x.permisos});
    const nombre = el("input", {value: d.nombre, maxlength: "80", placeholder: "Por ejemplo, Preparar mi directo"});
    const datos = () => ({nombre: nombre.value, frases: d.frases, pasos: limpios(d.pasos), cuando: d.cuando, permisos: d.permisos}), id = x.id ?? null;
    const volver = () => { editando = false; p.ancho(false); dibujar(); };
    caja.replaceChildren(el("div.editor-seccion", {},
      boton("Todas las rutinas", volver, {icono: "volver"}, "volver"),
      reciente && nota("Esto es lo que entendí mientras mirabas. Revísalo, corrige lo que haga falta y guárdalo."),
      bloque("Cómo se llama", [rotulado("Nombre", nombre),
        el("div.rotulado", {}, el("span", {}, "Se lanza cuando dices"), fichas(d.frases, v => { d.frases = v; }, {etiqueta: "Frase", ejemplo: "Escribe una frase y Enter", enPalabras: v => `«${v}»`}),
          el("small", {}, "Con llaves dejas un hueco: «estudia {tema}». Después usas {tema} en los pasos."))]),
      bloque("Pasos", editorDePasos(d.pasos, r), {suelto: true}), bloque("Cuándo", el("div.campos", {}, momento(d, r))),
      plegado("Hacerlo sin preguntarte", [r.permisos.map(c => opcion(c.titulo, c.detalle, interruptor(d.permisos.includes(c.categoria), v => {
        d.permisos = v ? [...d.permisos, c.categoria] : d.permisos.filter(y => y !== c.categoria);
      }))), nota("Borrar, instalar y mandar mensajes siempre se preguntan.")], {detalle: "Vale solo para los pasos de esta rutina"})),
    el("div.pie", {}, boton("Guardar", async () => { if (await intentar("rutina_guardar", {datos: datos(), id})) volver(); }, {}, "boton fuerte"),
      boton("Probar sin tocar nada", () => intentar("rutina_probar", {datos: datos(), id}), {icono: "lanzar"}),
      id && botonSeguro("Borrar", "¿Borrarla?", async () => { if (await intentar("rutina_borrar", {id})) volver(); }, "boton peligro al-final")));
    caja.closest("#contenido").scrollTop = 0;
  }

  dibujar();
  return {al: {rutinas: dibujar}};
}

/** Cuándo sale: solo si se la piden, a una hora o cuando pasa algo. */
function momento(d, r) {
  const campos = el("div.campos"), numero = (nombre, minimo, maximo) => {
    const i = el("input", {type: "number", value: d.cuando[nombre] ?? "", min: minimo, max: maximo});
    i.addEventListener("input", () => { d.cuando[nombre] = Number(i.value); });
    return i;
  };
  const jugando = () => opcion("También mientras juegas", "", interruptor(d.cuando.en_juego, v => { d.cuando.en_juego = v; }));

  function deHora() {
    const hora = el("input", {type: "time", value: d.cuando.hora});
    hora.addEventListener("input", () => { d.cuando.hora = hora.value; });
    const dias = el("div.dias", {role: "group", "aria-label": "Días"}, DIAS.map((dia, n) => {
      const b = boton(mayuscula(dia.slice(0, 2)), () => {
        const tiene = d.cuando.dias.includes(n);
        d.cuando.dias = tiene ? d.cuando.dias.filter(x => x !== n) : [...d.cuando.dias, n].sort();
        b.setAttribute("aria-pressed", !tiene);
      }, {"aria-pressed": d.cuando.dias.includes(n), "aria-label": mayuscula(dia)}, "segmento");
      return b;
    }));
    return [rotulado("Hora", hora), dias, jugando()];
  }

  function deEvento() {
    const e = r.eventos[d.cuando.evento], valor = el("input", {value: d.cuando.valor ?? "", placeholder: e.falta, "aria-label": e.falta});
    valor.addEventListener("input", () => { d.cuando.valor = valor.value; });
    return [rotulado("Qué tiene que pasar", elegir(Object.entries(r.eventos).map(([n, x]) => [n, mayuscula(x.titulo)]), d.cuando.evento, n => { d.cuando = {evento: n, en_juego: d.cuando.en_juego}; ver(); })),
      e.falta && valor, d.cuando.evento === "archivo_nuevo" && nota("En los pasos puedes usar {archivo}: es el que llegó."),
      rotulado("Descanso entre una vez y otra, en minutos", numero("cada", 0, 1440)), jugando()];
  }

  const ver = () => campos.replaceChildren(...(d.cuando.hora != null ? deHora() : d.cuando.evento ? deEvento() : []).filter(Boolean));
  const elegida = d.cuando.hora != null ? "hora" : d.cuando.evento ? "evento" : "pedido";
  ver();
  return [segmentos("Cuándo sale", [["pedido", "Si me la pides"], ["hora", "A una hora"], ["evento", "Cuando pase algo"]], elegida, v => {
    d.cuando = v === "hora" ? {hora: "08:30", dias: [0, 1, 2, 3, 4]} : v === "evento" ? {evento: Object.keys(r.eventos)[0]} : {};
    ver();
  }), campos];
}
