// Las IA propias: chicas, hechas en esta PC. Acá se les habla, se les enseña, y se ve con pruebas si de verdad mejoran.

import {avisar, boton, botonSeguro, conFormato, cuando, el, intentar, numero} from "../nucleo.js";
import {barra, bloque, cabecera, elegir, estado, grupo, interruptor, lista, fila, nota, opcion, rotulado} from "../piezas.js";

const pesa = b => b >= 2 ** 30 ? `${numero(b / 2 ** 30, 1)} GB` : `${numero(b / 2 ** 20)} MB`;
const juntos = (...partes) => partes.filter(Boolean).join(" · "), varios = (n, uno, muchos) => `${numero(n)} ${n === 1 ? uno : muchos}`;
const hilos = (total, actual, guardar) => elegir([[0, "Los que convengan"], ...[1, 2, 4, 6, 8, 12, 16, 24, 32].filter(n => n <= total).map(n => [n, varios(n, "hilo", "hilos")])], actual, guardar);

export function ias(caja, p) {
  const tarjetas = el("div.tarjetas"), nueva = el("div"), guardado = el("div"), hechas = new Map();
  let turno = 0, claves = null;

  async function ver() {
    const r = await intentar("ias");
    if (!r || !caja.isConnected) return;
    for (const clave of [...hechas.keys()]) if (!r.ias.some(f => f.clave === clave)) { hechas.get(clave).nodo.remove(); hechas.delete(clave); }
    for (const f of r.ias) {
      if (!hechas.has(f.clave)) {
        const t = tarjeta(f, r);
        hechas.set(f.clave, t);
        tarjetas.append(t.nodo);
        t.nodo.open = r.ias.length === 1;
      }
      hechas.get(f.clave).poner(f);
    }
    const hay = r.ias.map(f => f.clave).join();
    if (hay !== claves) { claves = hay; nueva.replaceChildren(...crear(r)); }  // con las mismas, no se toca: puede haber algo a medio escribir
    guardado.replaceChildren(opcion("Guardar en una carpeta lo que aprendo", r.aprendido ? `En ${r.aprendido}. Lo mantengo al día.` : "Lo que sé de ti, lo que estudié con sus fuentes y cómo se hacen las cosas, en archivos que se leen con cualquier programa.",
      r.aprendido ? boton("Dejar de hacerlo", async () => { if (await intentar("aprendido_carpeta", {si: false})) ver(); }) : boton("Elegir carpeta", async () => { if (await intentar("aprendido_carpeta")) ver(); }, {icono: "carpeta"})));
    clearTimeout(turno);
    if (r.ias.some(f => f.trabajando)) turno = setTimeout(() => { if (caja.offsetParent) ver(); }, 2000);
  }

  // ---------- Una ----------

  function tarjeta(f, r) {
    const {clave} = f, chapa = el("span"), resumen = el("small"), va = el("div"), datos = el("div"), botones = el("div"), pasadas = el("div"), lugar = el("div");
    const hacer = async (ruta, mas) => { const x = await intentar(ruta, {clave, ...mas}); if (x) ver(); return x; };
    const nodo = el("details.recuadro.habilidad", {}, el("summary", {}, el("b", {}, f.nombre), chapa, resumen), va, !f.cerebro && charla(f), datos, botones,
      grupo("Con qué trabaja",
        opcion("Usar la placa de video", "Sin la placa no molesta a los juegos, pero aprender le lleva horas.", interruptor(f.recursos.placa, async placa => !!await intentar("ia_recursos", {clave, placa}), {disabled: !r.placa})),
        opcion("Hilos del procesador", "", hilos(r.hilos, f.recursos.hilos, async v => !!await intentar("ia_recursos", {clave, hilos: Number(v)}))),
        opcion("Mejorarla por mi cuenta", "Una vez por día como mucho, si hay algo nuevo y nadie está usando la PC.", interruptor(f.sola, async sola => !!await intentar("ia_recursos", {clave, sola})))),
      pasadas, grupo("Dónde está", lugar));

    function poner(f) {
      const t = f.trabajando, ultima = f.versiones.find(v => v.n === f.version);
      nodo.querySelector("summary b").textContent = f.nombre;
      chapa.replaceChildren(t ? estado("en curso", "Aprendiendo") : f.version ? estado("bien", `Versión ${f.version}`) : estado("hipótesis", "Todavía sin entrenar"));
      resumen.textContent = juntos(f.cerebro ? "La que trabaja como yo" : f.para, f.usos.includes("ligero") && "la uso en modo gaming");
      va.replaceChildren(...(t ? avance(f, t, hacer) : []));
      datos.replaceChildren(el("p", {}, juntos(ultima && `Aprendió de ${varios(ultima.ejemplos, "ejemplo", "ejemplos")}`, f.nuevos > 0 && `tiene ${varios(f.nuevos, "cosa nueva", "cosas nuevas")} para la próxima`,
        f.partes > 0 && `leyó ${varios(f.partes, "parte", "partes")} de textos`, `ocupa ${pesa(f.ocupa)}`)) || "");
      botones.replaceChildren(barra(!t && boton(f.version ? "Mejorarla ahora" : "Enseñarle ahora", () => hacer("ia_mejorar"), {icono: "subir"}, "boton fuerte"),
        !f.cerebro && boton("Que lea una carpeta", () => leer("carpeta"), {icono: "carpeta"}), !f.cerebro && boton("Que lea un archivo", () => leer("archivo")),
        f.version > 0 && !t && botonSeguro("Volver a la anterior", "¿Volver?", () => hacer("ia_volver")),
        f.cerebro && f.version > 0 && boton(f.usos.includes("ligero") ? "No usarla en modo gaming" : "Usarla en modo gaming", () => hacer("ia_usar", {si: !f.usos.includes("ligero")}))));
      const abiertas = pasadas.firstChild?.open;
      pasadas.replaceChildren(...(f.versiones.length ? [Object.assign(grupo("Cómo fue mejorando", lista([...f.versiones].reverse().map(v => fila(`Versión ${v.n}`, juntos(cuando(v.momento), varios(v.ejemplos, "ejemplo", "ejemplos"),
        f.cerebro ? `resolvió bien ${v.bien} de ${v.total}, y antes ${v.antes}` : `en ${v.total} preguntas nuevas, ganó ${v.bien} y perdió ${v.antes}`),
      v.n === f.version ? estado("activa") : estado(v.sirvio ? "bien" : "descartada", v.sirvio ? "Sirvió" : undefined))))), {open: abiertas})] : []));
      lugar.replaceChildren(el("p", {}, f.carpeta), barra(boton("Guardarla en otra carpeta", () => hacer("ia_mudar"), {icono: "carpeta"}),
        boton("Enseñarle en internet", async () => { if (await intentar("ia_nube", {clave})) ver(); }, {title: "Prepara una carpeta para enseñarle en Google Colab, sin usar esta PC"}),
        boton("Traer lo que aprendió", () => hacer("ia_traer")), botonSeguro("Borrarla", "¿Borrar todo lo que sabe?", () => hacer("ia_borrar"))));
    }

    async function leer(que) {
      const x = await intentar("ia_saber", {clave, que});
      if (x?.archivos != null) avisar(`Leyó ${varios(x.archivos, "archivo", "archivos")}.${x.sin_leer.length ? ` No pude leer ${x.sin_leer.slice(0, 4).join(", ")}.` : ""}`);
      ver();
    }
    return {nodo, poner};
  }

  function avance(f, t, hacer) {
    const b = t.total != null && el("div.barra", {}, el("i"));
    if (b) b.style.setProperty("--cuanto", t.total);
    return [el("p", {}, juntos(t.paso, t.detalle)), b || "", barra(boton("Detener", () => intentar("cancelar_tarea", {titulo: `Enseñándole a ${f.nombre}`}).then(ver)))];
  }

  /** Hablarle, y decirle ahí mismo qué tenía que haber contestado. */
  function charla(f) {
    const dichos = el("div.dichos", {"aria-live": "polite"}), que = el("input", {placeholder: `Pregúntale a ${f.nombre}`, "aria-label": `Pregúntale a ${f.nombre}`, onkeydown: e => { if (e.key === "Enter") preguntar(); }});
    const enviar = boton("Preguntar", () => preguntar(), {icono: "enviar"});
    async function preguntar() {
      const pregunta = que.value.trim();
      if (!pregunta || enviar.disabled) return;
      enviar.disabled = true;
      que.value = "";
      const espera = el("p.vacio", {}, "Pensando…"), suyo = el("div.dicho", {}, el("b", {}, pregunta), espera);
      dichos.append(suyo);
      suyo.scrollIntoView({block: "nearest"});
      const r = await intentar("ia_preguntar", {clave: f.clave, pregunta});
      enviar.disabled = false;
      if (!r) { suyo.remove(); que.value = pregunta; return; }
      espera.replaceWith(el("div.contesta", {}, conFormato(r.respuesta)), corregir(f, pregunta, r.respuesta));
      suyo.scrollIntoView({block: "nearest"});
      que.focus();
      ver();
    }
    return el("div", {}, dichos, el("div.junto", {}, que, enviar));
  }

  function corregir(f, pregunta, dijo) {
    const abrir = boton("Corregirla", () => {
      const bien = el("textarea", {rows: "4", value: dijo, "aria-label": "Lo que tenía que contestar"});
      const forma = el("div", {}, rotulado("Lo que tenía que contestar", bien), barra(boton("Enseñarle esto", async () => {
        if (!await intentar("ia_ensenar", {clave: f.clave, respuesta: bien.value, pregunta})) return;
        forma.replaceWith(estado("bien", "Aprendido: ya lo tiene en cuenta"));
        ver();
      }, {}, "boton fuerte"), boton("Cancelar", () => forma.replaceWith(abrir))));
      abrir.replaceWith(forma);
      bien.focus();
    }, {icono: "lapiz"});
    return abrir;
  }

  // ---------- Crear otra ----------

  function crear(r) {
    const nombre = el("input", {maxlength: "40", placeholder: "Por ejemplo, Chef"}), para = el("textarea", {rows: "2", maxlength: "600", placeholder: "Por ejemplo: ayudarme a cocinar con lo que haya en casa"});
    const caracter = el("input", {maxlength: "600", placeholder: "Por ejemplo: habla corto y con humor"}), leer = [], leidos = el("div");
    let placa = r.placa, cuantos = 0;
    const dibujar = () => leidos.replaceChildren(...(leer.length ? [lista(leer.map((x, n) => fila(x.split("\\").pop(), x, boton("", () => { leer.splice(n, 1); dibujar(); }, {icono: "cerrar", title: "Quitar", "aria-label": `Quitar ${x}`}))))] : []));
    const sumar = async que => { const x = await intentar("ia_elegir", {que}); if (x?.ruta && !leer.includes(x.ruta)) { leer.push(x.ruta); dibujar(); } };
    const hecha = async datos => {
      const x = await intentar("ia_crear", {placa, hilos: cuantos, ...datos});
      if (!x) return;
      avisar(`Lista. ${x.leyo.archivos ? `Leyó ${varios(x.leyo.archivos, "archivo", "archivos")}. ` : ""}Ahora le enseño: puedes seguir usando la PC.`);
      ver();
    };
    const baja = r.bajar > 0 && nota(`La primera vez que le enseñe a una descargo ${pesa(r.bajar)}, de python.org, pypi.org, pytorch.org y huggingface.co. Después no hace falta más.`);
    const parte = (titulo, ...hijos) => r.ias.length ? grupo(titulo, ...hijos) : bloque(titulo, [el("div.formulario", {}, hijos)]);
    return [parte(r.ias.length ? "Crear otra" : "Crear una", el("div.formulario", {}, rotulado("Cómo se llama", nombre), rotulado("Para qué es", para), rotulado("Cómo es", caracter, "Si quieres"),
      rotulado("Qué tiene que leer", el("span"), "Recetas, apuntes, manuales, lo que quieras que sepa. Lo lee en esta PC."), leidos, barra(boton("Sumar una carpeta", () => sumar("carpeta"), {icono: "carpeta"}), boton("Sumar un archivo", () => sumar("archivo"))),
      opcion("Usar la placa de video para enseñarle", r.placa ? "Unos minutos. Sin la placa, horas." : "Esta PC no tiene una que sirva: aprende con el procesador, y tarda horas.", interruptor(placa, v => { placa = v; }, {disabled: !r.placa})),
      opcion("Hilos del procesador", "", hilos(r.hilos, 0, v => { cuantos = Number(v); }))), baja, barra(boton("Crearla", () => hecha({nombre: nombre.value, para: para.value, caracter: caracter.value, saber: leer}), {}, "boton fuerte"))),
    !r.ias.some(f => f.cerebro) && parte("La que trabaja como yo", nota(`Un modelo chico que aprende de lo que me pides y salió bien${r.juntados ? `: ya junté ${varios(r.juntados, "ejemplo", "ejemplos")}` : ""}. Si en las pruebas trabaja mejor que el chico de ahora, pienso con ella en modo gaming.`),
      barra(boton("Crearla", () => hecha({nombre: "ORION chico", para: "ser el cerebro de ORION cuando hay que gastar poco", cerebro: true}))))].filter(Boolean);
  }

  caja.append(cabecera("Una IA propia es un modelo chico al que le enseño lo tuyo. Corre en esta PC, y mejora con lo que le corriges y con lo que le preguntas."), tarjetas, nueva, bloque("Lo que aprende ORION", guardado));
  ver();
  return {al: {ias: ver}, cerrar: () => clearTimeout(turno)};
}
