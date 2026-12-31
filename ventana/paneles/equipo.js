// Equipo: cómo está la PC ahora, qué problemas tiene, cuánto puede usar ORION, y si un cambio la mejoró o la empeoró.

import {idioma} from "../idioma.js";
import {api, avisar, boton, botonSeguro, cuando, el, emitir, frase, icono, intentar, mayuscula, numero} from "../nucleo.js";
import {barras, cifras, columnas, grafico, medidor} from "../graficos.js";
import {barra, bloque, cabecera, deslizador, elegir, estado, fichas, hileras, interruptor, nota, opcion, pestanas, rotulado, segmentos, sinNada, tabla} from "../piezas.js";
import {formularioDe, plegado, renglon} from "./pasos.js";

const REVISAR_CADA = 2000;

export const equipo = (caja, p, vista = "ahora") => pestanas(caja, {ahora: ["Ahora", c => ahora(c, p)], salud: ["Salud", salud], consumo: ["Consumo", c => consumo(c, p)],
  tiempo: ["Tiempo", c => tiempo(c, p)], comparar: ["Comparar", comparar]}, vista);

const corta = cpu => cpu.replace(/ \d+-Core Processor/, "");

// ---------- Ahora ----------

function ahora(caja, p) {
  const {ficha, gaming} = p.datos, numeroGrande = () => el("b.cifra", {}, "—"), detalle = () => el("small");
  const cpu = {cifra: numeroGrande(), nota: detalle(), curva: grafico("Uso del procesador", ["Uso"], "%", 100)};
  const gpu = {cifra: numeroGrande(), nota: detalle(), curva: grafico("Uso de la placa de video", ["Uso"], "%", 100)};
  const vram = medidor("Memoria de video"), ram = medidor("Memoria RAM"), red = grafico("Red", ["Baja", "Sube"], "MB/s");
  const discos = el("ul.hileras"), redAhora = el("small"), programas = el("div.dos.programas"), jugando = el("div");
  const tarjeta = (titulo, modelo, x) => el("div.tarjeta", {}, el("h3", {}, titulo), el("small.modelo", {}, modelo), x.cifra, x.nota, x.curva.nodo);
  const ponerGaming = () => jugando.replaceChildren(...(gaming.activo ? [hileras([renglon({icono: "mando", titulo: "Modo gaming encendido", detalle: frase(gaming.texto), accion: "Cambiar", alTocar: () => p.abrir("equipo", "consumo")})])] : []));
  ponerGaming();
  caja.append(
    cabecera("Cómo está la PC en este momento. Se actualiza solo.", boton("Revisar problemas", () => p.abrir("equipo", "salud"), {icono: "buscar"})),
    el("div.aviso-seccion", {}, jugando),
    el("div.dos.uso", {}, tarjeta("Procesador", corta(ficha.cpu), cpu), tarjeta("Placa de video", ficha.gpu.replace("NVIDIA GeForce ", "") || "Sin placa NVIDIA", gpu)),
    bloque("Memoria", [vram.nodo, ram.nodo]), bloque("Los que más usan", programas),
    el("div.pareja", {}, bloque("Discos", discos), bloque("Red", [el("div.red", {}, redAhora, red.nodo)])));

  const pintar = e => {
    cpu.cifra.textContent = `${e.cpu.uso} %`;
    cpu.nota.textContent = [e.cpu.ghz && `${numero(e.cpu.ghz, 1)} GHz`, e.cpu.temperatura ? `${e.cpu.temperatura} °C` : "Windows no informa su temperatura"].filter(Boolean).join(" · ");
    cpu.curva.agregar(e.cpu.uso);
    const g = e.gpu;
    gpu.cifra.textContent = g?.uso == null ? "—" : `${g.uso} %`;
    gpu.nota.textContent = g ? [g.temperatura != null && `${g.temperatura} °C`, g.vatios != null && `${g.vatios} de ${g.vatios_max} W`,
      g.ventilador != null && `ventilador ${g.ventilador} %`].filter(Boolean).join(" · ") : "Sin datos";
    gpu.curva.agregar(g?.uso);
    vram.poner(g ? g.vram_usada / g.vram_total * 100 : 0, g ? `${numero(g.vram_usada, 1)} de ${numero(g.vram_total, 1)} GB` : "Sin datos");
    ram.poner(e.ram.uso, `${numero(e.ram.usada, 1)} de ${numero(e.ram.total, 1)} GB`);
    discos.replaceChildren(...e.discos.map(d => renglon({titulo: d.unidades.join(" ") || `Disco ${d.disco}`, detalle: d.espacio.map(s => `${s.libre} GB libres de ${s.total}`).join(", "),
      lineas: [[`lee ${numero(d.lee, 1)} y escribe ${numero(d.escribe, 1)} MB/s`, d.temperatura ? `${d.temperatura} °C` : "no informa su temperatura"].join(" · ")]}, el("b", {}, `${d.uso} %`))));
    redAhora.textContent = `Baja ${numero(e.red.baja, 2)} MB/s · Sube ${numero(e.red.sube, 2)} MB/s`;
    red.agregar(e.red.baja, e.red.sube);
  };
  const pintarProgramas = x => programas.replaceChildren(
    el("table", {}, el("caption", {}, "Procesador"), x.por_procesador.map(y => el("tr", {}, el("td", {}, y.programa), el("td", {}, `${numero(y.cpu, 1)} %`)))),
    el("table", {}, el("caption", {}, "Memoria"), x.por_memoria.map(y => el("tr", {}, el("td", {}, y.programa), el("td", {}, `${numero(y.ram_mb / 1024, 1)} GB`)))));
  let vivo = true, vuelta = 0;
  const revisar = async () => {
    if (!document.hidden) {
      const e = await api("equipo").catch(() => null), x = vuelta++ % 5 === 0 && await api("procesos").catch(() => null);
      if (vivo && e) pintar(e);
      if (vivo && x) pintarProgramas(x);
    }
    if (vivo) setTimeout(revisar, REVISAR_CADA);
  };
  revisar();
  return {al: {gaming: ponerGaming}, cerrar: () => { vivo = false; }};
}

// ---------- Consumo: cuánto puede usar ORION, y cuánto usa ----------

function consumo(caja, p) {
  const juegos = gaming(p), impacto = medirImpacto();
  caja.append(cabecera("Cuánto de tu PC usa ORION, y cuándo se corre para dejarte jugar.",
    boton("Liberar la placa", async () => { if (await intentar("soltar_modelo")) avisar("Listo: ORION no está usando la placa de video."); },
      {icono: "chip", title: "Saca el modelo de la memoria de video sin esperar. Vuelve solo cuando le pidas algo, en unos segundos."})),
  juegos.nodo, limites(p), impacto.nodo);
  return {al: {gaming: juegos.poner, impacto: impacto.ver, tarea: impacto.tarea}};
}

function gaming(p) {
  const {ajustes: a, gaming} = p.datos, texto = el("small");
  const modo = segmentos("Modo gaming", [[null, "Automático"], [true, "Activado"], [false, "Desactivado"]], gaming.elegido, async v => !!await intentar("gaming", {activo: v}));
  const poner = () => { modo.poner(gaming.elegido); texto.textContent = frase(gaming.texto); };
  poner();
  return {poner, nodo: bloque("Modo gaming", [el("div.con-texto", {}, modo, texto),
    opcion("Mientras juegas", "Reducir contesta más lento, sin tocar la placa de video. Suspender apaga el modelo.",
      elegir([["reducir", "Reducir"], ["suspender", "Suspender"]], a["gaming.inferencia"], v => p.ajustar("gaming.inferencia", v))),
    opcion("Atender «ORION» mientras juegas", "Usa un poco de procesador cada vez que alguien habla.", interruptor(a["gaming.escuchar"], v => p.ajustar("gaming.escuchar", v))),
    el("div.rotulado", {}, el("span", {}, "Se activa solo con estos programas, o con cualquier cosa a pantalla completa"),
      fichas(a["gaming.programas"], v => p.ajustar("gaming.programas", v), {etiqueta: "Un juego", ejemplo: "Agregar otro, por ejemplo juego.exe",
        enPalabras: v => v.replace(/\.exe$/i, ""), limpiar: v => !v || /\.exe$/i.test(v) ? v : v + ".exe"}))])};
}

function limites(p) {
  const {ajustes: a, ficha} = p.datos, hilos = ficha.hilos || 8;
  return bloque("Límites", [
    opcion("Modelo en memoria sin usarlo", "Más tiempo: contesta antes. Menos: libera antes la memoria de video.", deslizador(0, 60, 1, a["limites.minutos_cargado"], v => v ? `${v} min` : "nada", v => p.ajustar("limites.minutos_cargado", v))),
    opcion("Hilos del procesador", "Para el oído y los modelos que no entran en la placa.", deslizador(1, hilos, 1, Math.min(a["limites.hilos"], hilos), v => `${v} de ${hilos}`, v => p.ajustar("limites.hilos", v))),
    opcion("Hilos en modo gaming", "", deslizador(1, hilos, 1, Math.min(a["gaming.hilos"], hilos), v => `${v} de ${hilos}`, v => p.ajustar("gaming.hilos", v))),
    opcion("Pedidos a la vez", "", deslizador(1, 4, 1, a["limites.trabajos"], String, v => p.ajustar("limites.trabajos", v))),
    opcion("Cuadros por segundo de la animación", "", deslizador(10, 144, 1, a["limites.cuadros"], String, v => p.ajustar("limites.cuadros", v)))]);
}

/** Cuánto usa ORION en cuatro momentos. */
function medirImpacto() {
  const caja = el("div"), empezar = boton("Medir a ORION", async () => { if (await intentar("impacto")) empezar.disabled = true; });
  const cortos = {"Sin el modelo cargado": "Sin modelo", "Modelo cargado, sin usarlo": "Cargado", "Respondiendo": "Contesta", "Respondiendo en modo gaming": "Gaming"};
  const medidas = [["Procesador", "cpu", "%"], ["RAM en uso", "ram", "GB"], ["Placa de video", "gpu", "%"], ["Memoria de video", "vram", "GB"], ["Consumo de la placa", "vatios", "W"],
    ["Temperatura", "grados", "°C"], ["Velocidad", "por_segundo", "tokens/s"]];
  return {
    ver(e) {
      const notas = e.filas.filter(f => f.nota).map(f => nota(`${f.etapa}: ${frase(f.nota)}`)), hay = e.filas.filter(f => !f.nota);
      caja.replaceChildren(...[hay.length > 0 && tabla(["", ...hay.map(f => cortos[f.etapa])], medidas.map(([titulo, clave, unidad]) => [[titulo, el("small", {}, unidad)], ...hay.map(f => numero(f[clave], 1))])),
        ...notas, e.etapa && nota(`Midiendo: ${mayuscula(e.etapa.toLowerCase())}…`)].filter(Boolean));
    },
    tarea(e) { if (e.titulo === "Medir el impacto" && e.estado !== "en curso") empezar.disabled = false; },
    nodo: bloque("Cuánto usa ORION", [el("div.opcion", {}, el("span", {}, "Medirlo ahora", el("small", {}, "Sin el modelo, con el modelo cargado, contestando y en modo gaming. Tarda menos de un minuto.")), empezar), caja])};
}

// ---------- Salud ----------

const AREAS = {rendimiento: "Rendimiento", discos: "Discos", memoria: "Memoria", errores: "Errores", internet: "Internet", arranque: "Arranque", servicios: "Servicios",
  energia: "Energía", pantallas: "Pantallas", seguridad: "Seguridad"};

function salud(caja) {
  const cuerpo = el("div"), otra = boton("Revisar de nuevo", () => revisar(), {icono: "girar"});
  const revisar = async () => {
    otra.disabled = true;
    cuerpo.replaceChildren(el("p.vacio.en-curso.revisando", {role: "status"}, icono("girar"), "Revisando la PC. Tarda unos segundos porque mide de verdad."));
    const r = await intentar("salud");
    otra.disabled = false;
    if (!r) return cuerpo.replaceChildren(sinNada("ojo", "No pude terminar la revisión", "Prueba de nuevo en un rato."));
    const todo = Object.entries(r.areas).flatMap(([a, x]) => x.map(y => ({...y, area: AREAS[a] || a}))), una = x => renglon({icono: x.nivel === "grave" ? "cerrar" : x.nivel === "bien" ? "bien" : "ojo",
      tono: x.nivel === "grave" ? "mal" : x.nivel === "bien" ? "bien" : "ojo", titulo: frase(x.que), detalle: x.nivel === "bien" ? x.area : `${x.area} · ${x.nivel}`, lineas: [x.consejo && frase(x.consejo)]});
    const de = nivel => todo.filter(x => x.nivel === nivel), graves = de("grave"), bien = de("bien"), otros = todo.filter(x => !["grave", "bien"].includes(x.nivel));
    cuerpo.replaceChildren(...[graves.length > 0 && bloque(`Lo grave (${graves.length})`, hileras(graves.map(una))), otros.length > 0 && bloque(`Para mirar (${otros.length})`, hileras(otros.map(una))),
      !graves.length && !otros.length && sinNada("bien", "No encontré ningún problema", "La PC está bien."),
      plegado(`Lo que está bien (${bien.length})`, hileras(bien.map(una))),
      nota("Esto solo mira y aconseja. Si quieres que lo arregle, pídemelo por el chat: te muestro qué voy a cambiar y espero tu clic.")].filter(Boolean));
  };
  caja.append(cabecera("Reviso discos, memoria, errores, internet y seguridad.", otra), cuerpo);
  revisar();
}

// ---------- Comparar: medir antes y después de un cambio ----------

function comparar(caja) {
  const nombre = el("input", {placeholder: "Por ejemplo: antes de cambiar la RAM", "aria-label": "Nombre de la medición", maxlength: "80"}), hechas = el("div");
  const segundos = elegir([["30", "30 segundos"], ["60", "Un minuto"], ["300", "Cinco minutos"], ["900", "Quince minutos"]], "60"), cuanto = rotulado("Durante", segundos);
  let tipo = "carga";
  const poner = t => { tipo = t; cuanto.hidden = t !== "uso"; };
  poner(tipo);
  const nueva = formularioDe("Medir ahora", "Medir la PC", async () => {
    if (!await intentar("medir", {nombre: nombre.value, tipo, segundos: tipo === "uso" ? Number(segundos.value) : 60})) return false;
    nombre.value = "";
    return true;
  }, [nombre, segmentos("Qué medir", [["carga", "A fondo, 15 segundos"], ["uso", "Mientras la uso"]], tipo, poner), cuanto], {enviar: "Empezar a medir", dibujo: "lanzar"});
  caja.append(cabecera("Mide la PC, haz tu cambio y mide otra vez: te digo qué mejoró y qué empeoró.", nueva.abrir), nueva.forma, hechas);

  const dibujar = async () => {
    const r = await intentar("mediciones");
    if (!r) return;
    const m = r.mediciones, resultado = el("div");
    const nombres = m.map(x => [String(x.id), `${x.nombre} (${x.tipo === "carga" ? "a fondo" : "en uso"})`]);
    // Solo se comparan dos del mismo tipo: empieza por las últimas dos que se puedan.
    const ultima = m.find((x, i) => m.slice(i + 1).some(y => y.tipo === x.tipo)) || m[0], vieja = m.find(x => x.tipo === ultima.tipo && x.id !== ultima.id) || m[1];
    const antes = elegir(nombres, String(vieja?.id ?? ""), () => {}, {"aria-label": "Antes"}), despues = elegir(nombres, String(ultima?.id ?? ""), () => {}, {"aria-label": "Después"});
    const ver = async () => {
      const c = await intentar("mediciones_comparar", {antes: Number(antes.value), despues: Number(despues.value)});
      if (!c) return;
      resultado.replaceChildren(tabla(["Medida", "Antes", "Después", ""], c.filas.map(f => {
        const [titulo, unidad] = r.medidas[f.medida] || [f.medida, ""];
        return [titulo, `${numero(f.antes, 1)} ${unidad}`, `${numero(f.despues, 1)} ${unidad}`, !f.clara ? estado("igual", "Sin diferencia clara") : f.mejor == null ? estado("igual", "Cambió") : estado(f.mejor ? "mejor" : "peor")];
      })), c.cambios.length > 0 && nota(`Entre una y otra cambió: ${c.cambios.join("; ")}.`) || "");
    };
    hechas.replaceChildren(...(m.length ? [
      m.length > 1 && bloque("Antes y después", [el("div.dos", {}, rotulado("Antes", antes), rotulado("Después", despues)), barra(boton("Comparar", ver, {}, "boton fuerte")), resultado]),
      bloque("Mediciones", hileras(m.map(x => renglon({icono: "equipo", titulo: x.nombre, detalle: `${cuando(x.momento)} · ${x.tipo === "carga" ? "a fondo" : "mientras la usabas"}`},
        boton("", async () => { if (await intentar("medicion_borrar", {id: x.id})) dibujar(); }, {icono: "basura", "aria-label": `Borrar: ${x.nombre}`, title: "Borrar"}, "redondo")))),
      {detalle: m.length === 1 ? "Haz tu cambio y mide otra vez para poder comparar." : ""})].filter(Boolean)
      : [sinNada("equipo", "Todavía no mediste nada", "La primera es para saber cómo anda hoy.", boton("Medir ahora", () => nueva.poner(true), {icono: "lanzar"}))]));
  };
  dibujar();
  return {al: {tarea: e => { nueva.abrir.disabled = e.estado === "en curso"; if (e.estado === "listo") dibujar(); }}};
}

// ---------- Tiempo de pantalla y pausas ----------

const PAUSAS = [["0", "Nunca"], ["30", "Cada media hora"], ["45", "Cada 45 minutos"], ["60", "Cada hora"], ["90", "Cada hora y media"], ["120", "Cada dos horas"]];
const enHoras = s => { const m = Math.round(s / 60), h = Math.floor(m / 60); return h ? `${h} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`; };
const porDia = dias => { const con = dias.filter(d => d.segundos >= 60); return con.length ? con.reduce((t, d) => t + d.segundos, 0) / con.length : 0; };

function tiempo(caja, p) {
  const a = p.datos.ajustes, arriba = el("div"), vista = el("div");
  const dibujar = async () => {
    const r = await intentar("tiempo");
    if (!r) return;
    const semana = r.dias.slice(7), antes = porDia(r.dias.slice(0, 7));
    const masUsados = (titulo, filas) => filas.length > 0 && bloque(titulo, barras(filas.map(f => ({nombre: f.programa, valor: f.segundos, texto: enHoras(f.segundos)}))));
    const columna = d => {
      const f = new Date(`${d.dia}T12:00`), decir = como => mayuscula(f.toLocaleDateString(idioma, como));
      return {dia: decir({weekday: "long", day: "numeric"}), corto: decir({weekday: "short", day: "numeric"}), valores: [d.segundos / 3600]};
    };
    const hay = r.semana.length > 0;
    arriba.replaceChildren(hay ? cifras([{titulo: "Hoy", valor: enHoras(semana.at(-1).segundos), detalle: r.seguido >= 300 ? `${enHoras(r.seguido)} sin parar` : "Descansaste hace poco"},
      {titulo: "Por día", valor: enHoras(porDia(semana)), detalle: antes ? `La semana anterior: ${enHoras(antes)}` : "En los últimos siete días"}])
      : sinNada("reloj", "Todavía no anoté nada", "Cuento mientras ORION está abierto y usas la PC."));
    vista.replaceChildren(...(hay ? [bloque("Últimos siete días", el("div", {}, columnas("Tiempo de uso por día", semana.map(columna), ["De uso"], h => enHoras(h * 3600)))),
      el("div.pareja", {}, masUsados("Lo que más usaste hoy", r.hoy), masUsados("Lo que más usaste en la semana", r.semana))] : []));
  };
  const ejercicio = (cual, texto) => boton(texto, () => emitir({tipo: "ejercicio", ejercicio: cual, minutos: 1}));
  caja.append(cabecera("Cuánto usas la PC, y pausas para cuidarte. Queda todo acá."), arriba,
    bloque("Una pausa ahora", el("div.barra-botones.parejos", {}, ejercicio("respirar", "Respirar un minuto"), ejercicio("estirar", "Estirar"), ejercicio("vista", "Descansar la vista"))), vista,
    plegado("Qué cuento y cuándo aviso", [
      opcion("Contar el tiempo de pantalla", "Solo qué programa está adelante, nunca lo que dice ni lo que escribes. Queda en tu PC.", interruptor(a["bienestar.tiempo"], v => p.ajustar("bienestar.tiempo", v))),
      opcion("Proponer pausas", "Si no paras. Nunca mientras juegas o hay algo a pantalla completa.", elegir(PAUSAS, String(a["bienestar.pausas"]), v => p.ajustar("bienestar.pausas", Number(v)))),
      opcion("Notar cuando estás cargado", "Por cuánto hace que no paras, la hora, y si algo no sale. Te ofrezco un minuto de respiración, nada más.", interruptor(a["bienestar.animo"], v => p.ajustar("bienestar.animo", v))),
      opcion("Empezar de cero", "Borra el tiempo anotado hasta ahora.", botonSeguro("Borrar lo anotado", "¿Borrarlo todo?", async () => { await intentar("tiempo_borrar"); dibujar(); }))], {detalle: "Tiempo de pantalla, pausas y ánimo"}));
  dibujar();
  const turno = setInterval(dibujar, 60000);
  return {cerrar: () => clearInterval(turno)};
}
