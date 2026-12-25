"""Abre el programa completo con datos y carpetas de mentira, para probar la ventana sin tocar nada del usuario.

    set ORION_PRUEBA=<carpeta de datos> && python pruebas/abrir.py --sin-ventana
"""

import aislado  # noqa: F401  primero: aparta los datos y las carpetas de prueba

import principal

principal.main()
principal.os._exit(0)
