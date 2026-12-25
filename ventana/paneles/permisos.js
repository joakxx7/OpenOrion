// Permisos: qué puede hacer ORION solo, qué tiene que preguntar y qué no hace nunca. Nada cambia sin un clic.

import {boton, botonSeguro, cuando, el, intentar} from "../nucleo.js";
import {bloque, cabecera, elegir, hileras, interruptor, nota, opcion, pestanas, rotulado, segmentos, sinNada} from "../piezas.js";
import {formularioDe, plegado, renglon} from "./pasos.js";

export const permisos = (caja, p, vista = "permisos") => pestanas(caja, {permisos: ["Permisos", c => categorias(c, p)], reglas: ["Reglas", reglas], carpetas: ["Carpetas", carpetas],
  claves: ["Contraseñas", claves]}, vista);

const AUTONOMIA = {cuidadosa: ["Cuidadosa", "Miro, busco y anoto solo. Antes de tocar algo de tu PC, te pregunto."],
  normal: ["Normal", "Hago solo lo de todos los días. Pregunto si se puede perder algo, si es código o si se descarga."],
  total: ["Total", "Hago todo sin preguntar. Solo espero tu clic en lo delicado, y antes de mandar a internet algo de tus archivos."],
  "sin limites": ["Sin límites", "Hago todo lo que me pidas sin preguntar. Solo espero tu clic en contraseñas, compras, mensajes en tu nombre, cerraduras y lo que no tiene vuelta atrás, o si la idea salió de una página y no de ti."]};
const RATOS = [["hora", "Durante una hora"], ["hoy", "Por hoy"], ["siempre", "Hasta que lo apague"]];
const SUELTO = ["Borrar archivos, a la Papelera", "Instalar y desinstalar programas", "Usar la consola y el Registro", "Apagar o reiniciar la PC", "Programarme herramientas y cambiar mi código", "Sumar skills y conectores"];
const NIVELES = {permitida: "solo", preguntar: "te pregunto", bloqueada: "nunca"};

function categorias(caja, p) {
  const cuanta = el("div.autonomia"), filas = el("div.plegados"), abiertos = new Set();
  const dibujar = async () => {
    const r = await intentar("permisos");
    if (!r) return;
    const dice = nota(AUTONOMIA[r.autonomia]?.[1] || "A tu medida: elegiste algunos de a uno. Si tocas una de estas, los cambio todos menos los que pusiste en «Nunca».");
    if (r.autonomia === "sin limites") dice.append(r.libre === "siempre" ? " Queda así hasta que lo apagues." : ` Dura hasta ${cuando(r.libre)}.`);
    /** Encenderlo pide un clic más: acá se lee qué va a hacer sin preguntar. */
    const encender = () => {
      const rato = elegir(RATOS, "hoy", () => {}, {"aria-label": "Por cuánto tiempo"});
      dice.replaceWith(el("div.sin-limites", {}, el("p", {}, "Desde ahora hago esto sin preguntarte, cuando me lo pidas tú:"), el("ul.vista", {}, SUELTO.map(x => el("li", {}, x))),
        el("p", {}, "Puedo entender mal un pedido. Lo que haga queda en Registro, y casi todo se deshace desde ahí."),
        el("div.botones", {}, rato, boton("Encender", async () => { if (await intentar("autonomia", {cual: "sin limites", duracion: rato.value}) !== null) await dibujar(); }, {}, "boton fuerte"), boton("Mejor no", dibujar))));
    };
    cuanta.replaceChildren(segmentos("Cuánto hago solo", Object.entries(AUTONOMIA).map(([id, [titulo]]) => [id, titulo]), r.autonomia,
      async cual => { if (cual === "sin limites" && r.autonomia !== cual) { encender(); return; } if (!await intentar("autonomia", {cual})) return false; await dibujar(); }), dice);
    const tocado = document.activeElement?.dataset?.permiso;
    filas.replaceChildren(...[...new Set(r.categorias.map(c => c.grupo))].map(g => {
      const suyas = r.categorias.filter(c => c.grupo === g), cuantas = nivel => suyas.filter(c => c.nivel === nivel).length;
      return plegado(g, suyas.map(c => {
        const o = opcion(c.titulo, c.detalle, elegir([...(c.siempre_pregunta ? [] : [["permitida", "Lo hago solo"]]), ["preguntar", "Te pregunto"], ["bloqueada", "Nunca"]], c.nivel,
          async nivel => { if (!await intentar("permiso_cambiar", {categoria: c.categoria, nivel})) return false; await dibujar(); }, {"data-permiso": c.categoria}));
        o.classList.add("permiso-fila");
        return o;
      }), {detalle: Object.keys(NIVELES).filter(cuantas).map(n => `${cuantas(n)} ${NIVELES[n]}`).join(" · "), abierto: abiertos.has(g), alCambiar: si => abiertos[si ? "add" : "delete"](g)});
    }));
    if (tocado) filas.querySelector(`[data-permiso="${tocado}"]`)?.focus();  // cambiar uno con el teclado no te saca de ahí
  };
  caja.append(bloque("Cuánto hago solo", cuanta), bloque("Encargos", [opcion("Mostrarme el plan antes de un encargo largo", "Con cuatro pasos o más, te digo qué voy a hacer y espero un clic para empezar. Con «Sin límites» no hace falta.",
    interruptor(p.datos.ajustes["encargos.mostrar_plan"], si => p.ajustar("encargos.mostrar_plan", si)))]), bloque("De a uno", [filas], {suelto: true, detalle: "Abre un tema para elegir cada cosa."}),
    nota("Esto lo decides solo tú. Si me pides un cambio por el chat, te lo muestro y espera tu clic: ni una página ni un archivo que yo lea pueden cambiarlo. Apagar el antivirus, el firewall o los avisos de Windows no lo hago nunca."));
  dibujar();
}

// ---------- Contraseñas: las guarda Windows, y el modelo solo conoce sus nombres ----------

function claves(caja) {
  const hechas = el("div"), sitios = el("datalist", {id: "programas-de-claves"}), datos = {spellcheck: "false", autocomplete: "off"};
  const nombre = el("input", {...datos, placeholder: "correo", maxlength: 60}), usuario = el("input", {...datos, maxlength: 200}), valor = el("input", {type: "password", autocomplete: "new-password", maxlength: 400});
  const donde = el("input", {...datos, placeholder: "accounts.google.com", list: "programas-de-claves", maxlength: 100});
  let clase = "contraseña";
  const nueva = formularioDe("Guardar una", "Guardar una contraseña", async () => {
    const r = await intentar("clave_guardar", {nombre: nombre.value, valor: valor.value, usuario: usuario.value, donde: donde.value, clase});
    valor.value = "";
    if (!r) return false;
    nombre.value = usuario.value = donde.value = "";
    dibujar();
    return true;
  }, [segmentos("Qué es", [["contraseña", "Contraseña"], ["dato", "Tarjeta o documento"]], clase, v => { clase = v; }),
    rotulado("Cómo la vas a llamar", nombre), rotulado("Usuario, si lleva", usuario), rotulado("Lo que hay que escribir", valor),
    rotulado("Dónde se puede usar", donde, "El sitio que dice arriba el navegador cuando te la pide, o el programa. En ningún otro lado la escribo"), sitios,
    el("small", {}, "El código de seguridad de una tarjeta y los PIN no se guardan: esos los escribes tú.")]);
  const dibujar = async () => {
    const r = await intentar("claves");
    if (!r) return;
    sitios.replaceChildren(...r.programas.map(x => el("option", {value: x.exe}, x.nombre)));
    hechas.replaceChildren(r.claves.length ? bloque("Las que hay", hileras(r.claves.map(x => renglon({icono: "permisos", titulo: x.nombre, detalle: [x.usuario, `solo en ${x.donde}`].filter(Boolean).join(" · ")},
      botonSeguro("Borrar", "¿Borrarla?", async () => { if (await intentar("clave_borrar", {nombre: x.nombre})) dibujar(); })))))
      : sinNada("permisos", "Ninguna todavía", "Si guardas una, puedo entrar por ti en el sitio o el programa que elijas.", boton("Guardar la primera", () => nueva.poner(true), {icono: "mas"})));
  };
  caja.append(cabecera("Las guarda Windows, cifradas con tu cuenta.", nueva.abrir), nueva.forma, hechas,
    nota("Yo las escribo directo en su campo, y solo donde tú pongas. El modelo no las ve, y no quedan en el chat ni en el registro."));
  dibujar();
}

// ---------- Reglas: excepciones para un programa, una carpeta, un sitio o un proyecto ----------

const PARA = ["programa", "carpeta", "sitio", "proyecto"];

function reglas(caja) {
  const campos = el("div.formulario"), hechas = el("div");
  let crear = async () => false;
  const alta = formularioDe("Nueva regla", "Regla nueva", async () => {
    if (!await crear()) return false;
    dibujar();
    return true;
  }, [campos], {enviar: "Crear la regla"});
  const dibujar = async () => {
    const r = await intentar("permisos");
    if (!r) return;
    crear = nueva(campos, r);
    const una = x => renglon({icono: x.nivel === "permitida" ? "bien" : "alto", tono: x.nivel === "permitida" ? "bien" : "mal", titulo: x.texto, detalle: `${x.nivel === "permitida" ? "Permitido" : "Bloqueado"} · ${x.hasta ? `hasta ${cuando(x.hasta).toLowerCase()}` : "siempre"}`},
      boton("", async () => { if (await intentar("regla_borrar", {id: x.id})) dibujar(); }, {icono: "cerrar", "aria-label": `Quitar: ${x.texto}`, title: "Quitar"}, "redondo"));
    const parte = (titulo, cuales) => cuales.length > 0 && bloque(titulo, hileras(cuales.map(una)));
    hechas.replaceChildren(...(r.reglas.length ? [parte("Lo que no hago nunca", r.reglas.filter(x => x.nivel !== "permitida")), parte("Lo que hago sin preguntar", r.reglas.filter(x => x.nivel === "permitida"))].filter(Boolean)
      : [sinNada("permisos", "No hay ninguna regla", "También puedes crearlas desde una tarjeta de permiso, con «No volver a preguntar».", boton("Crear la primera", () => alta.poner(true), {icono: "mas"}))]));
  };
  caja.append(cabecera("Excepciones para algo puntual: por ejemplo, no tocar nunca Steam.", alta.abrir), alta.forma, hechas, nota("Si una regla bloquea, gana siempre."));
  dibujar();
}

/** Los campos de una regla nueva. Devuelve lo que la crea. */
function nueva(caja, r) {
  const valor = el("div"), libres = r.categorias.filter(c => !c.siempre_pregunta);
  let nivel = "bloqueada", tipo = "programa", categoria = null, leer = () => "";
  const cual = el("div"), duracion = elegir(Object.entries(r.duraciones).map(([d, t]) => [d, t[0].toUpperCase() + t.slice(1)]), "siempre");
  const verCual = () => {
    if (tipo === "programa") {
      const i = el("input", {placeholder: r.tipos.programa[1], list: "programas-abiertos"});
      leer = () => r.programas.find(x => x.nombre === i.value)?.exe || i.value;
      cual.replaceChildren(rotulado("Cuál", i), el("datalist", {id: "programas-abiertos"}, r.programas.map(x => el("option", {value: x.nombre}))));
    } else if (tipo === "proyecto") {
      const s = elegir(r.proyectos.map(x => [x.nombre, x.nombre]), r.proyectos[0]?.nombre);
      leer = () => s.value;
      cual.replaceChildren(r.proyectos.length ? rotulado("Cuál", s) : nota("Primero agrega un proyecto."));
    } else if (tipo === "carpeta") {
      leer = () => "";  // sin valor, el programa abre el cuadro para elegirla
      cual.replaceChildren(nota("La eliges al crear la regla."));
    } else {
      const i = el("input", {placeholder: r.tipos.sitio[1]});
      leer = () => i.value;
      cual.replaceChildren(rotulado("Cuál", i));
    }
  };
  const verQue = () => {
    const opciones = [...(nivel === "bloqueada" ? [["", "Todo"]] : []), ...(nivel === "bloqueada" ? r.categorias : libres).map(c => [c.categoria, c.titulo])];
    categoria = opciones[0][0] || null;
    valor.replaceChildren(rotulado(nivel === "bloqueada" ? "Qué no hacer nunca" : "Qué hacer sin preguntar", elegir(opciones, opciones[0][0], v => { categoria = v || null; })));
  };
  verCual();
  verQue();
  caja.replaceChildren(segmentos("Qué hace la regla", [["bloqueada", "Bloquear"], ["permitida", "Permitir"]], nivel, v => { nivel = v; verQue(); }),
    el("div.dos", {}, rotulado("Para", elegir(PARA.map(t => [t, r.tipos[t][0]]), tipo, v => { tipo = v; verCual(); })), rotulado("Hasta cuándo", duracion)), cual, valor);
  return async () => !!await intentar("regla_agregar", {nivel, tipo, valor: leer(), categoria, duracion: duracion.value});
}

// ---------- Carpetas ----------

function carpetas(caja) {
  const filas = el("div");
  const agregar = async () => { if (await intentar("carpeta_agregar")) dibujar(); };
  const dibujar = async () => {
    const r = await intentar("carpetas");
    if (!r) return;
    filas.replaceChildren(
      bloque("Las que sumaste", r.propias.length ? hileras(r.propias.map(ruta => renglon({icono: "carpeta", titulo: ruta.split("\\").pop() || ruta, detalle: ruta},
        boton("", async () => { if (await intentar("carpeta_quitar", {ruta})) dibujar(); }, {icono: "cerrar", "aria-label": `Quitar ${ruta}`, title: "Quitar"}, "redondo")))) : el("small", {}, "Ninguna todavía. Suma una si quieres que trabaje en otro lugar.")),
      bloque("Las tuyas de Windows", hileras(Object.entries(r.personales).map(([nombre, ruta]) => renglon({icono: "carpeta", titulo: nombre, detalle: ruta})))));
  };
  caja.append(cabecera("Solo busco, leo y cambio archivos dentro de estas.", boton("Agregar una", agregar, {icono: "mas"}, "boton fuerte")), filas);
  dibujar();
}
