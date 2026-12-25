// El registro: todo lo que ORION hizo en la PC, con cómo salió y con la opción de deshacerlo.

import {avisar, boton, cuando, el, frase, intentar} from "../nucleo.js";
import {buscador, cabecera, segmentos, sinNada} from "../piezas.js";
import {porFecha, renglon} from "./pasos.js";

const DIBUJOS = {"hecho": ["bien", "bien"], "falló": ["cerrar", "mal"], "bloqueado": ["permisos", "ojo"], "rechazado": ["permisos", "ojo"], "cancelado": ["menos"], "interrumpido": ["ojo", "ojo"], "en curso": ["girar"]};

export function registro(caja) {
  let cuales = "";
  const filas = el("div"), buscar = buscador("Buscar en el registro", () => dibujar());
  const dibujar = async () => {
    const r = await intentar("registro", {texto: buscar.value, cuales});
    if (!r) return;
    filas.replaceChildren(...(r.acciones.length ? porFecha(r.acciones, a => a.momento, accion)
      : [buscar.value || cuales ? sinNada("buscar", "No hay ninguna así", "Prueba con otra palabra, o mira en «Todo».") : sinNada("registro", "Todavía no hice nada en tu PC", "Cada cosa que haga queda anotada acá, con cómo salió.")]));
  };
  caja.append(cabecera("Todo lo que hice en tu PC y cómo salió. Lo que tiene vuelta atrás se deshace desde acá."),
    el("div.filtros", {}, buscar, segmentos("Cuáles", [["", "Todo"], ["hechas", "Hecho"], ["fallaron", "No salió"], ["frenadas", "No permitido"]], cuales, v => { cuales = v; return dibujar(); })), filas);
  dibujar();
  return {al: {accion_registrada: dibujar}};
}

function accion(a) {
  const comprobado = a.estado === "hecho" && !a.deshecho && a.comprobado != null && (a.comprobado ? "comprobado" : "sin comprobar"), [dibujo, tono] = a.deshecho ? ["volver"] : DIBUJOS[a.estado] || ["punto"];
  return renglon({icono: dibujo, tono, titulo: a.detalle, title: a.estado === "hecho" ? a.resultado : null,
    detalle: [cuando(a.momento), a.deshecho ? "deshecho" : a.estado, comprobado, a.permiso === "lo permitiste" && "con tu permiso"].filter(Boolean).join(" · "),
    lineas: [a.resultado && a.estado !== "hecho" && frase(a.resultado)]},
  a.se_puede_deshacer && boton("Deshacer", async () => { const x = await intentar("deshacer", {id: a.id}); if (x) avisar(frase(x.texto)); }, {"aria-label": `Deshacer: ${a.detalle}`}));
}
