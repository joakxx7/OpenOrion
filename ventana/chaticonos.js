// Los dibujos que usa el chat y no están en index.html. Se suman a los demás, y después se piden igual: icono("copiar").

const HOJA = "M5 5h14a1.500 1.500 0 0 1 1.500 1.500v11A1.500 1.500 0 0 1 19 19H5a1.500 1.500 0 0 1-1.500-1.500v-11A1.500 1.500 0 0 1 5 5Z";
const NUEVOS = {
  "copiar": ["M9 8.500h9a1.500 1.500 0 0 1 1.500 1.500v9a1.500 1.500 0 0 1-1.500 1.500H9A1.500 1.500 0 0 1 7.500 19v-9A1.500 1.500 0 0 1 9 8.500Z", "M4.500 15V5A1.500 1.500 0 0 1 6 3.500h9.500"],
  "al-lado": [HOJA, "M13.500 5v14"],
  "lista-chat": [HOJA, "M9.500 5v14"],
  "reintentar": ["M19.500 12a7.500 7.500 0 1 1-2.300-5.400", "M19.500 3.800v4h-4"],
  "imagen": [HOJA, "m4 17 4.800-4.800 3.700 3.700 3-3 4.700 4.600", "M15.500 9.200v.1"],
  "video": ["M4.500 6.500h10A1.500 1.500 0 0 1 16 8v8a1.500 1.500 0 0 1-1.500 1.500h-10A1.500 1.500 0 0 1 3 16V8a1.500 1.500 0 0 1 1.500-1.500Z", "m16 11 5-3v8l-5-3"],
  "sonido": ["M9 17.500V6l10-2v11.500", "M9 17.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0ZM19 15.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0Z"],
  "guardar": ["M5.500 4.500h10.500l3.500 3.500v10a1.500 1.500 0 0 1-1.500 1.500H5.500A1.500 1.500 0 0 1 4 18V6a1.500 1.500 0 0 1 1.500-1.500Z", "M8 4.500V9h7V4.500M8 19.500v-6h8v6"]};

const caja = document.querySelector("svg[hidden]");
for (const [nombre, trazos] of Object.entries(NUEVOS)) {
  if (!caja || document.getElementById("i-" + nombre)) continue;
  const s = document.createElementNS(caja.namespaceURI, "symbol");
  s.id = "i-" + nombre;
  s.setAttribute("viewBox", "0 0 24 24");
  for (const d of trazos) {
    const p = document.createElementNS(caja.namespaceURI, "path");
    p.setAttribute("d", d);
    s.append(p);
  }
  caja.append(s);
}
