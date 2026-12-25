// Los modelos de IA que corren en esta PC: cuál hace cada cosa, los que hay, los que se están instalando y los que se pueden sumar.

import {boton, botonSeguro, el, frase, intentar, mayuscula, numero} from "../nucleo.js";
import {barra, bloque, elegir, enlace, estado, fila, lista, nota, opcion, sinNada, vacio} from "../piezas.js";

const PARA = {principal: "para pensar", ligero: "en modo gaming", vision: "para mirar la pantalla", pesado: "para programar y los encargos"};
const pesa = b => b >= 2 ** 30 ? `${numero(b / 2 ** 30, 1)} GB` : `${numero(b / 2 ** 20)} MB`;
const juntos = (...partes) => partes.filter(Boolean).join(" · ");

export function modelos(p, guardar) {
  const {ajustes: a} = p.datos, usados = el("div.filas.espera"), lugar = el("div"), camino = el("div"), propuesto = el("div"), instalados = el("div.espera"), hallados = el("div");
  const que = el("input", {type: "search", placeholder: "gemma, coder, vision, o un enlace", "aria-label": "Buscar un modelo", onkeydown: e => { if (e.key === "Enter") buscar(); }});
  const nodos = [propuesto, bloque("Cuál uso para cada cosa", [usados]),
    bloque("Modelos en esta PC", [camino, instalados, lugar], {accion: boton("Comparar modelos", () => p.abrir("evolucion", "pruebas"))}),
    bloque("Sumar otro", [el("div.junto", {}, que, boton("Buscar", () => buscar(), {icono: "buscar"})), hallados,
      barra(boton("Elegir un archivo GGUF", async () => { if (await intentar("modelo_archivo")) ver(); }, {icono: "carpeta"}))],
      {suelto: true, detalle: "Los busco en Ollama y en Hugging Face. Bajo uno, lo pruebo y te digo cómo anda antes de usarlo."}),
    bloque("Por mi cuenta", [opcion("Buscar modelos mejores por mi cuenta", "Una vez por semana, con la PC quieta. Los comparo con las mismas pruebas y me quedo con el que ande mejor.",
      elegir([["no", "No"], ["proponer", "Te lo propongo"], ["sola", "Lo hago solo"]], a.modelos_solo, guardar("modelos_solo")))])];
  let hay = [], andando = 0, turno = 0;

  const instalar = async (nombre, para, preguntar = false) => { if ((await intentar("modelo_instalar", {nombre, para, preguntar}))?.nombre) { await ver(); camino.scrollIntoView({block: "nearest"}); } };

  async function ver() {
    const r = await intentar("modelos");
    if (!r) return;
    hay = r.instalados;
    const rol = (clave, titulo, detalle, vacia) => opcion(titulo, detalle,
      elegir([...(vacia ? [["", vacia]] : []), ...[...new Set([...hay.map(m => m.nombre), a[clave]])].filter(Boolean).map(m => [m, m])], a[clave],
        async v => { const bien = await guardar(clave)(v); if (bien !== false) dibujar(r); return bien; }));
    usados.replaceChildren(rol("modelos.principal", "Modelo principal", ""), rol("modelos.ligero", "Modelo en modo gaming", "Trabaja en el procesador."),
      rol("modelos.vision", "Modelo para mirar la pantalla", "", "El principal"), rol("modelos.pesado", "Modelo para programar y encargos", "", "El principal"));
    dibujar(r);
    enCamino(r);
  }

  function dibujar(r) {
    const usos = m => Object.keys(PARA).filter(u => a[`modelos.${u}`] === m.nombre);
    instalados.replaceChildren(r.instalados.length ? lista(r.instalados.map(m => {
      const suyos = usos(m);
      return fila(m.nombre, [juntos(pesa(m.bytes), m.con, suyos.length > 0 && `lo uso ${suyos.map(u => PARA[u]).join(" y ")}`,
        m.cargado && (m.placa ? `cargado, usa ${pesa(m.placa)} de la placa` : "cargado en el procesador")), m.prueba && [el("br"), frase(m.prueba)]],
        !suyos.length && botonSeguro("Quitar", "¿Lo borro?", async () => { if (await intentar("modelo_quitar", {nombre: m.nombre})) ver(); }));
    })) : sinNada("chip", "Todavía no hay ninguno", "O Ollama está cerrado. Busca uno abajo, en «Sumar otro»."));
    const otra = de_siempre => async () => { if (await intentar("modelos_carpeta", {de_siempre})) ver(); };
    lugar.replaceChildren(lista([fila("Dónde se guardan", `${r.lugar.carpeta} · quedan ${pesa(r.lugar.libre)} libres`)]),
      barra(boton("Elegir otra carpeta", otra(false), {icono: "carpeta"}), !r.lugar.de_siempre && boton("Volver al de siempre", otra(true))));
    if (r.uso?.por_segundo) instalados.append(nota(`Última respuesta: ${numero(r.uso.por_segundo, 1)} tokens por segundo.`));
    const x = r.propuesto;
    propuesto.replaceChildren(...(x ? [el("div.recuadro", {}, el("header", {}, enlace(x.nombre, x.url), el("small", {}, pesa(x.bytes))),
      el("p", {}, "Es más nuevo que el que uso, y entra en tu placa. Si quieres lo bajo, lo comparo con el de ahora y me quedo con el que ande mejor."),
      barra(boton("Instalar y comparar", () => instalar(x.nombre, "comparar"), {}, "boton fuerte"), boton("No, gracias", async () => { await intentar("modelo_descartar"); ver(); })))] : []));
  }

  /** Los que se están instalando. Mientras haya alguno a la vista, se vuelve a mirar cada dos segundos. */
  function enCamino(r) {
    const todo = [...(r.mudanza ? [r.mudanza] : []), ...r.cola];
    camino.replaceChildren(todo.length ? lista(todo.map(x => {
      const f = fila(x.nombre || x.titulo, juntos(x.bytes && pesa(x.bytes), x.paso, x.detalle, x.solo && "lo encontré por mi cuenta"),
        boton("Cancelar", async () => { await intentar("cancelar_tarea", {titulo: x.titulo || `Instalar ${x.nombre}`}); ver(); }));
      if (x.total != null) {
        const b = el("div.barra", {}, el("i"));
        b.style.setProperty("--cuanto", x.total);
        f.firstChild.append(b);
      }
      return f;
    })) : "");
    andando = todo.length;
    clearTimeout(turno);
    if (andando) turno = setTimeout(async () => {
      if (!camino.isConnected || !camino.offsetParent) return;
      const otra = await intentar("modelos");
      if (otra) otra.cola.length + !!otra.mudanza === andando ? enCamino(otra) : ver();
    }, 2000);
  }

  async function buscar() {
    const dicho = que.value.trim();
    hallados.replaceChildren(vacio(dicho ? "Buscando…" : "Miro cuáles se están usando más…"));
    const r = await intentar("modelo_buscar", {que: dicho});
    if (!r) return hallados.replaceChildren();
    hallados.replaceChildren(...r.modelos.map(m => el("div.recuadro", {},
      el("header", {}, m.url ? enlace(m.nombre, m.url) : el("b", {}, m.nombre), m.instalado && estado("bien", "Instalado")),
      el("small", {}, juntos(m.sitio, m.bytes > 0 && pesa(m.bytes), m.entra, m.sabe && mayuscula(m.sabe), m.descargas > 0 && `${numero(m.descargas)} descargas`, m.licencia && `licencia ${m.licencia}`)),
      m.detalle && el("p", {lang: "en"}, m.detalle),
      !m.instalado && barra(boton("Instalar", () => instalar(m.nombre, "")), boton("Instalar y comparar", () => instalar(m.nombre, "comparar")),
        boton("Elegir dónde…", () => instalar(m.nombre, "", true), {icono: "carpeta"})))),
      ...(r.modelos.length ? [] : [vacio("No encontré ninguno. Prueba con otra palabra, en inglés.")]), ...(r.fallan.length ? [nota(`${r.fallan.join(" y ")} no contestó: puede haber más.`)] : []));
  }

  return {nodos, ver, alCambiar: () => { if (camino.isConnected) ver(); }};
}
