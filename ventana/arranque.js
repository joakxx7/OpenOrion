// Va antes que todo lo demás. Si un solo archivo de la ventana no llega, no funciona nada: se carga de nuevo sola.

addEventListener("error", e => {
  if (e.target?.tagName !== "SCRIPT") return;
  const van = Number(sessionStorage.getItem("cargas") || 0) + 1;
  sessionStorage.setItem("cargas", van);
  if (van < 6) setTimeout(() => location.reload(), van * 400);
  else document.getElementById("estado").textContent = "No pude abrir la ventana entera. Ciérrala y vuelve a abrir ORION.";
}, true);
