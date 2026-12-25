"""Modo enseñanza de verdad: se usa una ventana de prueba con el mouse y el teclado, y después ORION lo repite solo.

Mueve el mouse unos segundos. No toca ninguna otra ventana.
"""

import time
import unittest

from comun import Laboratorio, de_verdad
from test_windows import abrir_formulario

from windows import controles, entrada, ventanas


de_verdad(entrada, ventanas)


class Ensenanza(unittest.TestCase):
    def setUp(self):
        self.lab = Laboratorio(guion=[])
        self.addCleanup(self.lab.ensenanza.terminar)
        self.abrir()

    def abrir(self):
        self.proceso, self.v = abrir_formulario("Taller de prueba")
        self.addCleanup(self.cerrar, self.proceso)

    @staticmethod
    def cerrar(proceso):
        proceso.kill()
        proceso.wait(10)

    despacio = False  # un toque en un panel táctil es instantáneo; con el mouse el botón queda abajo un momento

    def clic(self, nombre, doble=False, derecho=False):
        """Como lo haría una persona: con el mouse, sobre el control."""
        enviar = entrada._enviar

        def con_pausa(*entradas):
            for e in entradas:
                enviar(e)
                if self.despacio and e.tipo == 0 and e.u.mouse.marcas in (0x2, 0x8):
                    time.sleep(0.09)
        entrada._enviar = con_pausa
        try:
            controles.clic_en(self.v.id, controles.encontrar(self.v.id, nombre), doble, derecho)
        finally:
            entrada._enviar = enviar
        time.sleep(0.4)

    def estado(self):
        return next(c.nombre for c in controles.leer(self.v.id)[0] if c.id == "estado")

    def test_con_clics_rapidos(self):
        self.mostrar_y_repetir()

    def test_con_clics_de_persona(self):
        self.despacio = True
        self.mostrar_y_repetir()

    def test_barra_de_titulo_y_fondo(self):
        entrada.esperar_al_usuario(lambda: None, 30)
        self.lab.ensenar("mover")
        ventanas.activar(self.v.id)
        i, a, d, b = ventanas.marco(self.v.id)
        for x, y in ((i + 150, a + 12), (d - 40, b - 60)):  # el título, y un lugar vacío: no son pasos
            entrada.clic(self.v.id, x, y)
            time.sleep(0.4)
        self.clic("Enviar mensaje", doble=True)
        self.clic("Ciudad")
        self.clic("Ciudad")  # la abrió y la cerró sin elegir
        entrada.clic(self.v.id, d - 70, a + 12)  # maximizar
        time.sleep(1.2)
        self.assertEqual(ventanas.ventana(self.v.id).estado, "maximizada")
        i, a, d, b = ventanas.marco(self.v.id)
        entrada.clic(self.v.id, d - 20, a + 10)  # cerrar
        time.sleep(0.6)
        pasos = self.lab.ensenanza.terminar()
        self.assertEqual([p["argumentos"].get("accion", p["herramienta"]) for p in pasos], ["doble clic", "maximizar", "cerrar_programa"],
                         [p["que"] for p in pasos])

    def mostrar_y_repetir(self):
        entrada.esperar_al_usuario(lambda: None, 30)
        self.assertIn("te miro", self.lab.pedir("Te voy a mostrar cómo se carga el formulario")["respuesta"])
        self.clic("Nombre")
        entrada.escribir(self.v.id, "Faro del sur")
        time.sleep(0.4)
        self.clic("Recibir avisos")
        self.clic("Ciudad")   # abre la lista, que para Windows es otra ventana
        self.clic("Mendoza")
        self.clic("Clave")
        entrada.escribir(self.v.id, "supersecreta")
        time.sleep(0.4)
        self.clic("Guardar")
        esperado = self.estado()
        self.assertEqual(esperado, "Guardado: Faro del sur, Mendoza, avisos True")
        entrada.teclas(self.v.id, "ctrl+f5")
        time.sleep(0.2)
        ventanas.acomodar(self.v.id, "derecha", ventanas.monitores()[-1].numero)
        time.sleep(1.8)
        r = self.lab.pedir("terminé")
        pasos = self.lab.ensenanza.pasos
        self.assertEqual([(p["tipo"], p["argumentos"].get("accion") or p["argumentos"].get("teclas")) for p in pasos], [
            ("accion", "escribir"), ("accion", "marcar"), ("accion", "elegir"), ("confirmar", None), ("accion", "pulsar"),
            ("accion", "ctrl+f5"), ("accion", "derecha")], [p["que"] for p in pasos])
        self.assertIn("anoté 7 pasos", r["respuesta"])
        self.assertNotIn("supersecreta", str([self.lab.eventos, pasos]))
        ultimo = [e for e in self.lab.eventos if e["tipo"] == "ensenanza"][-1]
        self.assertEqual((ultimo["activo"], ultimo["nombre"], ultimo["pasos"]), (False, "carga el formulario", pasos))

        # En una ventana nueva, la rutina deja lo mismo.
        self.cerrar(self.proceso)
        self.abrir()
        id = self.lab.rutinas.guardar({"nombre": "Cargar", "pasos": pasos, "frases": ["cargá el formulario"]})
        fila = self.lab.termino(self.lab.pedir("cargá el formulario")["trabajo"], 60)
        self.assertEqual(fila["estado"], "hecho", (fila["respuesta"], [(p["que"], p["nota"]) for p in fila["plan"]["pasos"]]))
        self.assertEqual((self.estado(), self.lab.rutinas.una(id)["veces"]), (esperado, 1))
        self.assertEqual(ventanas.monitor_de(self.v.id).numero, ventanas.monitores()[-1].numero)

    def test_un_juego_la_corta(self):
        antes, ventanas.juegos = ventanas.juegos, {self.v.exe}
        try:
            entrada.esperar_al_usuario(lambda: None, 30)
            self.lab.ensenar()
            self.clic("Guardar")
            self.lab.hasta(lambda: not self.lab.ensenanza.activa)
        finally:
            ventanas.juegos = antes
        ultimo = [e for e in self.lab.eventos if e["tipo"] == "ensenanza"][-1]
        self.assertEqual((ultimo["pasos"], ultimo["motivo"]), ([], "no miro dentro de los juegos"))


if __name__ == "__main__":
    unittest.main()
