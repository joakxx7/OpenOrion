// El escritorio se consulta al editar. Descargas solo se recorre al pulsar Revisar.
import {$, al, avisar, boton, botonSeguro, el, gustos, icono, intentar} from "./nucleo.js";

const posiciones = {mover: "Conservar tamaño", maximizar: "Maximizar", izquierda: "Izquierda", derecha: "Derecha"};
const fila = (...hijos) => el("div.fila-inicio", {}, hijos);
const principal = (texto, clic, dibujo) => boton(texto, clic, {icono: dibujo}, "boton fuerte");
const titulo = (rotulo, texto, ayuda) => [el("small.rotulo", {}, rotulo), el("h2", {}, texto), ayuda && el("p", {}, ayuda)];
const campo = (nombre, value, placeholder, maxlength = 80) => el("input", {value, placeholder, maxlength, "aria-label": nombre});
const numeros = filas => [...new Set(filas.map(f => f.monitor))].sort((a, b) => a - b);

function diagrama(filas) {
  return el("div.pantallas", {}, numeros(filas).map((n, i) => {
    const apps = filas.filter(f => f.monitor === n).sort((a, b) => (a.accion === "derecha") - (b.accion === "derecha"));
    return el("figure", {}, el("div.monitor", {}, apps.map((f, j) => el("div.programa", {title: f.programa + " · " + posiciones[f.accion]},
      icono(["proyectos", "enlace", "charla", "archivo"][(i + j) % 4]), el("b", {}, f.programa), el("small", {}, posiciones[f.accion])))),
      el("figcaption", {}, "Monitor " + n));
  }));
}

function elegir(etiqueta, valores, actual, cambiar) {
  const s = el("select", {"aria-label": etiqueta, onchange: () => cambiar(s.value)},
    Object.entries(valores).map(([value, texto]) => el("option", {value}, texto)));
  s.value = actual;
  return s;
}

export function conectarInicio(paneles, orbe) {
  const mesa = el("aside", {id: "mesa", "aria-label": "Inicio"}), contenido = el("div.contenido-inicio");
  const secciones = [["Espacios", "equipo"], ["Cambios", "archivo"], ["Atajos", "rutinas"], ["Proyecto", "proyectos"]];
  const tabs = secciones.map(([nombre, dibujo], i) => boton(nombre, () => mostrar(i), {icono: dibujo}, "solapa"));
  const compacto = matchMedia("(max-width: 1050px)");
  const abrir = boton("", () => desplegar(mesa.hidden), {id: "ver-mesa", icono: "equipo", title: "Panel de inicio", "aria-label": "Panel de inicio"}, "redondo");
  const ahorro = boton("Ahorrar energía", () => { gustos.ahorroInicio = !orbe.ahorro; rendimiento(); },
    {icono: "chip", title: "Limita el orbe a 12 cuadros por segundo en reposo"}, "chico");
  function rendimiento() {
    orbe.ahorro = Boolean(gustos.ahorroInicio);
    ahorro.setAttribute("aria-pressed", String(orbe.ahorro));
    orbe.despertar();
  }
  rendimiento();
  $("detener").before(abrir);
  const resumen = el("summary");
  const pendientes = el("details.pendientes-inicio", {}, resumen);
  const actualizarAgenda = () => {
    const enCurso = $("marcha").childElementCount, n = $("agenda").querySelectorAll("li").length;
    resumen.textContent = [enCurso && "En marcha", n && "Agenda (" + n + ")"].filter(Boolean).join(" · ");
    pendientes.hidden = !enCurso && !n;
  };
  const observar = new MutationObserver(actualizarAgenda);
  for (const x of [$("marcha"), $("agenda")]) observar.observe(x, {childList: true, subtree: true});
  actualizarAgenda();
  mesa.append(el("div.solapas", {}, tabs), contenido, pendientes, el("footer", {}, ahorro,
    boton("Ocultar", () => desplegar(false), {icono: "menos"}, "chico")));
  $("escena").append(mesa);
  function desplegar(si, recordar = true) {
    if (recordar && !compacto.matches) gustos.ocultarInicio = !si;
    mesa.hidden = !si;
    abrir.setAttribute("aria-expanded", String(si));
    if (si) pendientes.append($("lado"));
    else $("centro").before($("lado"));
    orbe.despertar();
  }
  const ajustar = () => desplegar(!compacto.matches && !gustos.ocultarInicio, false);
  compacto.addEventListener("change", ajustar);
  ajustar();
  al("abrir permiso parada", () => { if (compacto.matches) desplegar(false); });
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && compacto.matches && !mesa.hidden && !paneles.id && !document.querySelector("dialog[open]")) {
      e.stopPropagation();
      desplegar(false);
    }
  });
  let datos = {espacios: []}, id, seccion = 0, turno = 0, ultimo, consulta = 0;
  const actual = () => datos.espacios.find(e => e.id === id) || datos.espacios[0];
  async function actualizar(forzar = false) {
    const n = ++consulta, r = await intentar("inicio_panel");
    if (r && n === consulta) {
      datos = r;
      if (forzar || (seccion !== 1 && !contenido.querySelector("input,select"))) mostrar(seccion);
    }
  }
  al("rutinas proyectos", () => actualizar());
  actualizar();

  function mostrar(i) {
    seccion = i;
    pendientes.open = false;
    turno++;
    tabs.forEach((b, n) => b.setAttribute("aria-pressed", String(i === n)));
    contenido.replaceChildren();
    contenido.scrollTop = 0;
    [espacios, cambios, atajos, proyecto][i]();
  }
  function selector() {
    if (datos.espacios.length < 2) return;
    return el("div.selector-espacio", {}, datos.espacios.map(e => boton(e.nombre, () => {
      id = e.id; mostrar(seccion);
    }, {"aria-pressed": String(e === actual())}, "opcion")));
  }
  function espacios() {
    const e = actual();
    if (!e) {
      contenido.append(...titulo("Mis espacios", "Tu escritorio a un clic", "Guarda dónde quieres cada programa. Podrás volver a acomodarlo con una frase."),
        el("div.ejemplo", {}, diagrama([{programa: "Editor", monitor: 1, accion: "izquierda"}, {programa: "Navegador", monitor: 1, accion: "derecha"}]),
          el("p", {}, "Ejemplo · Dos ventanas en una pantalla")),
        principal("Crear mi primer espacio", () => editar(), "mas"));
      return;
    }
    const n = e.ventanas.length, m = numeros(e.ventanas).length;
    contenido.append(...titulo("Mis espacios", e.nombre, n + (n === 1 ? " programa" : " programas") + " · " + m + (m === 1 ? " monitor" : " monitores")),
      selector() || "", diagrama(e.ventanas), el("p", {}, e.frase ? "Di «" + e.frase + "»" : "Con los programas abiertos, vuelve a colocar sus ventanas."),
      fila(boton("Editar", () => editar(e), {icono: "lapiz"}),
        e.activa ? principal("Preparar espacio", async () => {
          if (await intentar("espacio_preparar", {id: e.id}) && compacto.matches) desplegar(false);
        }, "lanzar") : boton("Activar en Rutinas", () => paneles.abrir("rutinas"))),
      fila(boton("Nuevo espacio", () => editar(), {icono: "mas"}, "chico"), boton("Mis rutinas", () => paneles.abrir("rutinas"), {}, "chico")));
  }
  async function guardar(nombre, frase, filas, idAnterior) {
    const r = await intentar("espacio_guardar", {nombre, frase, filas, id: idAnterior});
    if (!r) return;
    id = r.id;
    avisar("Espacio guardado");
    await actualizar(true);
  }
  async function editar(e) {
    const t = ++turno, d = await intentar("inicio_ventanas");
    if (!d || t !== turno) return;
    const nombre = campo("Nombre del espacio", e?.nombre || "", "Trabajo, Juego, Estudio…", 50);
    const frase = campo("Frase opcional", e?.frase || "", "Por ejemplo, hora de estudiar");
    const monitores = Object.fromEntries(d.monitores.map(m => [m.numero, "Monitor " + m.numero]));
    const lista = el("div.lista-inicio"), vista = el("div");
    const filas = (e?.ventanas || []).map(f => ({...f}));
    const pintar = () => vista.replaceChildren(diagrama(filas));
    const apps = [...new Set([...filas, ...d.ventanas].map(f => f.programa))];
    for (const programa of apps) {
      const abierta = d.ventanas.find(f => f.programa === programa);
      const seleccion = filas.find(f => f.programa === programa);
      const f = seleccion || {...abierta};
      const monitor = elegir("Monitor de " + programa, monitores, f.monitor, v => { f.monitor = Number(v); pintar(); });
      const modo = elegir("Posición de " + programa, posiciones, f.accion, v => { f.accion = v; pintar(); });
      const opciones = fila(monitor, modo);
      opciones.hidden = !seleccion;
      const marcar = el("input", {type: "checkbox", checked: Boolean(seleccion), onchange: () => {
        if (marcar.checked) filas.push(f);
        else filas.splice(filas.indexOf(f), 1);
        opciones.hidden = !marcar.checked;
        pintar();
      }});
      lista.append(el("label", {}, marcar, programa, !abierta && " · No disponible"), opciones);
    }
    pintar();
    contenido.replaceChildren(...titulo("Mis espacios", e ? "Editar espacio" : "Nuevo espacio", "Elige hasta 12 programas abiertos, con una ventana por programa."),
      el("label", {}, "Nombre", nombre), el("label", {}, "Frase opcional", frase),
      d.repetidas.length ? el("p", {}, "Deja una sola ventana de " + d.repetidas.join(", ") + ".") : "",
      apps.length ? lista : el("p", {}, "Abre un programa y vuelve a entrar."), vista,
      d.monitores.length === 2 ? boton("Intercambiar monitores", () => {
        const [a, b] = d.monitores.map(m => m.numero);
        for (const s of lista.querySelectorAll("select:first-child")) {
          s.value = Number(s.value) === a ? b : a;
          s.dispatchEvent(new Event("change"));
        }
      }, {icono: "girar"}) : "",
      fila(boton("Cancelar", () => mostrar(0)), principal("Guardar espacio", () => guardar(nombre.value, frase.value, filas, e?.id), "bien")));
  }

  function atajos() {
    const e = actual();
    contenido.append(...titulo("Atajos", "Una frase para tu espacio", "Escríbela en el chat o dísela a ORION con el micrófono."));
    if (!e) return contenido.append(boton("Crear un espacio", () => mostrar(0)));
    const frase = campo("Frase del espacio", e.frase, "Por ejemplo, a trabajar");
    contenido.append(selector() || "", el("label", {}, e.nombre, frase),
      el("p", {}, e.activa ? "Deja el campo vacío para quitar el atajo." : "Activa la rutina para usar la frase."),
      principal("Guardar atajo", () => guardar(e.nombre, frase.value, e.ventanas, e.id), "bien"),
      boton("Ver todas las rutinas", () => paneles.abrir("rutinas"), {icono: "rutinas"}));
  }

  function cambios() {
    contenido.append(...titulo("Cambios", "Ordenar Descargas", "Revisa hasta 100 archivos por vez. Solo se moverán los que marques."),
      principal("Revisar Descargas", revisar, "carpeta"));
    if (ultimo) contenido.append(boton("Revisar para deshacer", async () => {
      const trabajo = ultimo, t = turno, r = await intentar("deshacibles", {trabajo});
      if (!r || t !== turno) return;
      if (!r.acciones.length) return avisar("Todavía no hay cambios para deshacer.");
      contenido.replaceChildren(...titulo("Cambios", "Deshacer movimientos", "Revisa qué va a volver a su lugar."),
        ...r.acciones.map(a => el("p", {}, a)), fila(boton("Cancelar", () => mostrar(1)),
          botonSeguro("Deshacer", "¿Deshacer ahora?", async () => {
            const r = await intentar("deshacer_trabajo", {trabajo});
            if (r) { avisar(r.texto); ultimo = null; mostrar(1); }
          })));
    }, {icono: "volver"}));
    contenido.append(boton("Ver registro", () => paneles.abrir("registro"), {icono: "registro"}));
  }
  async function revisar() {
    const t = ++turno, r = await intentar("inicio_descargas");
    if (!r || t !== turno) return;
    const marcas = new Set(), lista = el("div.lista-inicio");
    const mover = principal("Mover selección", async () => {
      mover.disabled = true;
      const hecho = await intentar("inicio_ordenar", {seleccion: [...marcas]});
      if (hecho) {
        ultimo = hecho.trabajo;
        if (t === turno) mostrar(1);
        if (compacto.matches) desplegar(false);
      } else mover.disabled = false;
    }, "carpeta");
    mover.disabled = true;
    for (const f of r.archivos) {
      lista.append(el("label", {}, el("input", {type: "checkbox", onchange: ev => {
        if (ev.target.checked) marcas.add(f.marca);
        else marcas.delete(f.marca);
        mover.disabled = !marcas.size || marcas.size > 30;
        mover.textContent = marcas.size > 30 ? "Máximo 30 archivos" :
          marcas.size === 1 ? "Mover 1 archivo" : marcas.size ? "Mover " + marcas.size + " archivos" : "Mover selección";
      }}), el("span", {}, f.nombre, el("small", {}, " → " + f.destino))));
    }
    contenido.replaceChildren(...titulo("Descargas", "Revisar movimientos", r.archivos.length ? "Marca hasta 30 archivos. Cada carpeta se crea dentro de Descargas." : "No hay archivos aptos para mover."),
      lista, fila(boton("Volver", () => mostrar(1)), mover));
  }

  function proyecto() {
    const p = datos.proyecto;
    contenido.append(...titulo("Proyecto activo", p?.nombre || "Elige un proyecto", p ? "ORION tendrá en cuenta estas notas cuando trabajes en este proyecto." : "Retoma tu trabajo con sus notas y su carpeta."));
    if (p) {
      const nota = campo("Nota del proyecto", "", "¿Por dónde seguimos?", 200);
      contenido.append(...p.notas.map(n => el("p.nota-inicio", {}, n.texto)), nota,
        principal("Guardar nota", async () => {
          if (await intentar("inicio_nota", {id: p.id, texto: nota.value})) await actualizar(true);
        }, "memoria"),
        boton("Abrir carpeta", () => intentar("proyecto_abrir", {id: p.id}), {icono: "carpeta"}));
    }
    contenido.append(boton("Ver proyectos", () => paneles.abrir("proyectos"), {icono: "proyectos"}));
  }
}
