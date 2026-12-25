// Proyectos: cada uno con su memoria, su estado, lo que no se toca y sus copias.

import {avisar, boton, botonSeguro, cuando, el, intentar, mayuscula, numero} from "../nucleo.js";
import {barra, bloque, cabecera, campo, estado, fichas, grupo, hileras, nota, punteada, rotulado, sinNada} from "../piezas.js";
import {recuerdo} from "./memoria.js";
import {formularioDe, plegado, renglon} from "./pasos.js";

export function proyectos(caja, p, abierto = null) {
  const nombre = el("input", {placeholder: "Nombre, por ejemplo Farolito", "aria-label": "Nombre del proyecto", maxlength: "80"}), descripcion = el("input", {placeholder: "Qué es, en pocas palabras", "aria-label": "Descripción", maxlength: "300"});
  const filas = el("div"), portada = el("div"), abiertos = new Set();
  let actual = abierto;
  const nuevo = formularioDe("Agregar", "Agregar un proyecto", async () => {
    const r = await intentar("proyecto_crear", {nombre: nombre.value, descripcion: descripcion.value});
    if (!r?.id) return false;
    nombre.value = descripcion.value = "";
    nuevo.poner(false);
    actual = r.id;
    ver(r.id);
  }, [nombre, descripcion, el("small", {}, "Después eliges la carpeta donde está.")], {enviar: "Elegir su carpeta"});

  const dibujar = async () => {
    const r = await intentar("proyectos");
    if (!r) return;
    if (actual != null) return ver(actual);
    caja.replaceChildren(portada);
    const uno = x => renglon({icono: x.existe ? "proyectos" : "ojo", tono: !x.existe && "ojo", titulo: x.nombre, detalle: x.descripcion, accion: "Abrir", alTocar: () => { actual = x.id; ver(x.id); },
      lineas: [x.estado && `Va por: ${x.estado}`, !x.existe && "No encuentro su carpeta", x.andando > 0 && `${x.andando} ${x.andando === 1 ? "comando" : "comandos"} andando`]});
    const enUso = r.proyectos.filter(x => x.id === r.activo), otros = r.proyectos.filter(x => x.id !== r.activo);
    filas.replaceChildren(...(r.proyectos.length ? [enUso.length > 0 && bloque("En el que estás", hileras(enUso.map(uno))), otros.length > 0 && bloque(enUso.length ? "Los demás" : "Tus proyectos", hileras(otros.map(uno)))].filter(Boolean)
      : [sinNada("proyectos", "Todavía no hay ninguno", "Agrega la carpeta de un proyecto y voy a recordar cómo está hecho y por dónde ibas.", boton("Agregar el primero", () => nuevo.poner(true), {icono: "mas"}))]));
  };

  async function ver(id) {
    const x = await intentar("proyecto", {id});
    if (!x || actual !== id) return;
    const guardar = clave => async v => !!await intentar("proyecto_guardar", {id, datos: {[clave]: v}}), volver = () => { actual = null; dibujar(); }, otra = () => ver(id);
    const proteger = carpeta => async () => { if (await intentar("proyecto_proteger", {id, carpeta})) otra(); };
    const cerrado = (titulo, hijos, detalle) => plegado(titulo, hijos, {detalle, abierto: abiertos.has(titulo), alCambiar: si => abiertos[si ? "add" : "delete"](titulo)});  // al actualizarse, lo que abriste sigue abierto
    const copia = c => renglon({icono: "archivo", titulo: cuando(c.archivo.replace(/^(\S+) (\d\d)\.(\d\d)\.(\d\d).*$/, "$1T$2:$3:$4")), detalle: c.mb < .1 ? "Menos de 0,1 MB" : `${numero(c.mb, 1)} MB`},
      botonSeguro("Volver a esta", "¿Reemplazo todo?", async () => { const r = await intentar("proyecto_restaurar", {id, archivo: c.archivo}); if (r) { avisar("Volví a esa copia. Lo que había quedó guardado en otra."); otra(); } }, "boton"));
    caja.replaceChildren(el("div", {}, boton("Todos los proyectos", volver, {icono: "volver"}, "volver"), el("h2.grande", {}, x.nombre),
      el("small", {}, [x.version && `Versión ${x.version}`, x.rama && `rama ${x.rama}`, x.tecnologias?.join(", ")].filter(Boolean).join(" · ")),
      !x.existe && estado("atención", "No encuentro su carpeta. ¿La moviste?"),
      barra(boton("Trabajar en este", async () => { if (await intentar("proyecto_activar", {id})) avisar(`Desde ahora, «el proyecto» es ${x.nombre}.`); }, {}, "boton fuerte"), boton("Abrir la carpeta", () => intentar("proyecto_abrir", {id}), {icono: "carpeta"})),
      x.andando.length > 0 && bloque("Andando ahora", [hileras(x.andando.map(c => renglon({icono: "lanzar", tono: "bien", titulo: c.texto, detalle: `Desde ${cuando(c.desde).toLowerCase()}`},
        boton("Detener", async () => { if (await intentar("proyecto_detener", {id, comando: c.texto})) otra(); }, {"aria-label": `Detener: ${c.texto}`})))),
      x.andando.map(c => c.salida && grupo(`Lo que escribe ${c.texto}`, el("pre.vista", {}, c.salida)))]),
      bloque("Cómo viene", [rotulado("Por dónde va", campo(x.estado, guardar("estado"), {maxlength: "500", placeholder: "Qué falta, en qué quedaste"})), rotulado("Qué es", campo(x.descripcion, guardar("descripcion"), {maxlength: "300"}))]),
      bloque("Lo que recuerdo", [x.recuerdos.length > 0 ? hileras(x.recuerdos.map(y => recuerdo(y, otra))) : el("small", {}, "Nada todavía. Escribe acá lo que tengo que saber."), recuerdoNuevo(id, otra)]),
      bloque("Copias", x.respaldos.length ? hileras(x.respaldos.map(copia)) : el("small", {}, "Todavía no hay ninguna. Con una puedes volver atrás."),
        {accion: boton("Hacer una copia", async () => { if (await intentar("proyecto_respaldar", {id})) otra(); }, {icono: "mas"}, "boton chico")}),
      el("div.plegados", {},
        cerrado("Lo que no toco nunca", [fichas(x.protegidos, guardar("protegidos"), {etiqueta: "Archivo o carpeta protegida", ejemplo: "Agregar, por ejemplo src/nucleo"}),
          barra(boton("Elegir una carpeta", proteger(true), {icono: "carpeta"}), boton("Elegir un archivo", proteger(false), {icono: "archivo"})),
          nota("Ni yo ni los comandos que ejecute. Vale para la carpeta con todo lo de adentro.")], x.protegidos.length ? x.protegidos.join(", ") : "Todavía nada"),
        x.comandos?.length > 0 && cerrado("Comandos que conozco", [punteada(x.comandos.map(c => el("code", {}, c))), nota("Pídemelos con palabras: «prueba el proyecto». Antes de ejecutar te muestro el comando.")], `${x.comandos.length} para compilar, probar o abrir`),
        x.notas.length > 0 && cerrado("Notas y decisiones", hileras(x.notas.map(n => renglon({icono: n.tipo === "trabajo" ? "bien" : "lapiz", titulo: n.texto, detalle: `${n.tipo === "trabajo" ? "Lo hice yo" : mayuscula(n.tipo)} · ${cuando(n.momento)}`}))), `${x.notas.length} anotadas`),
        x.estructura && cerrado("Cómo está armado", el("pre.vista", {}, x.estructura), "Sus carpetas y archivos")),
      el("div.barra-botones.al-final", {}, botonSeguro("Quitar de ORION", "¿Quitarlo? Los archivos quedan", async () => { if (await intentar("proyecto_borrar", {id})) volver(); }))));
  }

  portada.append(cabecera("Lo que estás haciendo: recuerdo cómo está hecho cada uno y por dónde ibas.", nuevo.abrir), nuevo.forma, filas);
  dibujar();
  return {al: {proyectos: dibujar}};
}

function recuerdoNuevo(id, alGuardar) {
  const texto = el("input", {placeholder: "Algo que tengo que saber de este proyecto", "aria-label": "Recuerdo del proyecto", maxlength: "500"});
  return el("form.renglon-nuevo", {onsubmit: async e => {
    e.preventDefault();
    if (await intentar("memoria_guardar", {texto: texto.value, tipo: "proyecto", proyecto: id})) alGuardar();
  }}, texto, el("button.boton", {}, "Guardar"));
}
