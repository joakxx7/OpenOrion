// El chat ocupa toda la ventana, así que no se dibuja adentro del panel: lo arma chat.js y, al salir, deja todo como estaba.

import {Chat} from "../chat.js";

export function charla(caja, p, vista) {
  const chat = new Chat(p, vista);
  return {al: chat.al, cerrar: () => chat.cerrar()};
}
