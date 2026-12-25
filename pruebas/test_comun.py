"""La PC de quien corre las pruebas no se toca sin pedirlo."""

import subprocess
import sys
import unittest
from pathlib import Path

from windows import apagado, entrada, sonido, ventanas

import comun

_DISTRAIDA = '''
import sys
sys.path.insert(0, sys.argv[1])
from comun import Laboratorio
antes = __import__("windows.sonido", fromlist=["x"]).volumen()
r = Laboratorio().usar("poner_volumen", porcentaje=(antes[0] + 7) % 100)
print(r.ok, antes == __import__("windows.sonido", fromlist=["x"]).volumen())
'''


class Cuidada(unittest.TestCase):
    def test_nada_real_sin_pedirlo(self):
        for modulo, nombre in ((sonido, "poner_volumen"), (apagado, "programar"), (entrada, "clic"), (ventanas, "cerrar")):
            self.assertIsNot(getattr(modulo, nombre), comun._reales[modulo, nombre], nombre)

    def test_una_prueba_distraida_no_pasa(self):
        p = subprocess.run([sys.executable, "-c", _DISTRAIDA, str(Path(__file__).parent)], capture_output=True, encoding="utf-8", timeout=40)
        self.assertEqual((p.stdout.strip(), p.returncode), ("False True", 1), p.stderr)
        self.assertIn("windows.sonido.poner_volumen", p.stderr)


if __name__ == "__main__":
    unittest.main()
