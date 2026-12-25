"""Carpetas de mentira: Escritorio, Documentos, Descargas y las demás salen nuevas y vacías, dentro de la carpeta de prueba.

Lo importa toda prueba donde decide un modelo de verdad: así un malentendido no toca archivos del usuario.
"""

from comun import CASA

from laboratorio.encierro import carpetas_propias, poner

PERSONALES, _cambios = carpetas_propias(CASA / "usuario")
poner(_cambios)
