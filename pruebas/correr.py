"""Corre todas las pruebas: python pruebas/correr.py [grupo...]

Los grupos independientes van a la vez. Los que usan la pantalla, de a uno, y solo si hace rato que nadie
toca la PC: mueven el mouse y ponen ventanas adelante. Ninguno puede colgarse: cada uno tiene un límite de tiempo.
Termina con 0 si todo salió bien, 1 si algo falló y 2 si quedó algo sin correr.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent))

from windows.entrada import segundos_sin_usar
from windows.ventanas import manda_adelante

QUIETA = 180  # segundos sin que nadie use el mouse ni el teclado para poder usarlos en una prueba
# nombre: (qué corre, segundos como máximo, usa la pantalla)
GRUPOS = {
    "nucleo": (["test_nucleo", "test_comun"], 60, False),
    "cerebro": (["test_cerebro"], 60, False),
    "aprendizaje": (["test_aprendizaje"], 60, False), "cuaderno": (["test_cuaderno"], 90, False), "idiomas": (["test_idiomas"], 60, False), "conocidos": (["test_conocidos"], 90, False), "visor": (["test_visor"], 60, False), "creador": (["test_creador"], 90, False),
    "rutinas": (["test_rutinas"], 60, False), "condiciones": (["test_condiciones"], 60, False),
    "comandos": (["test_proyectos.ComandosPermitidos", "test_proyectos.Corridas"], 45, False),
    "proyectos": (["test_proyectos.Proyectos", "test_proyectos.Codigo"], 45, False),
    "ejecutar": (["test_proyectos.Ejecutar"], 60, False),
    "reglas": (["test_proyectos.Reglas"], 45, False),
    "mantenimiento": (["test_mantenimiento"], 90, False),
    "extensiones": (["test_extensiones"], 60, False),
    "taller": (["test_taller"], 60, False),
    "mejoras": (["test_mejoras"], 60, False),
    "codigo": ([f"test_codigo.{c}" for c in ("LaCopia", "Revision", "Usarlo")], 90, False), "codigo_hablando": (["test_codigo.Hablando", "test_codigo.DeVerdad"], 90, False),
    "skills": (["test_skills"], 60, False), "conectores": (["test_conectores"], 60, False), "crear": (["test_crear"], 60, False),
    "poderes": (["test_consola", "test_poderes"], 90, False),
    "boca": (["test_boca"], 60, False), "bolita": (["test_bolita"], 60, False), "adjuntos": (["test_adjuntos"], 60, False),
    "oficio": (["test_oficio"], 120, False),  # incluye abrir varias páginas en Edge y detectar una que se cuelga
    "saberes": (["test_saberes"], 60, False),
    "yo": (["test_yo"], 60, False),
    "funciones": (["test_funciones"], 90, False), "largas": (["test_largas"], 60, False),
    "modelos": (["test_modelos"], 60, False), "lugares": (["test_lugares"], 60, False), "control": (["test_control"], 60, False), "ias": (["test_ias"], 60, False),
    "archivos": (["test_herramientas.Archivos", "test_herramientas.Casa"], 90, False),
    "sistema": (["test_herramientas.Sistema", "test_herramientas.Internet"], 90, False),
    "internet": (["test_internet"], 60, False),
    "ventanas": (["test_windows"], 90, True),
    "programas": (["test_herramientas.Programas", "test_herramientas.Sonido"], 90, True),
    "ensenanza": (["test_ensenanza"], 90, True),
    "instalar": (["test_herramientas.Instalar"], 90, False),
    "motores": (["test_motores"], 60, False),
    "componentes": (["test_componentes"], 60, False),
    "voz": (["test_voz"], 60, False),
    "servidor": (["test_servidor"], 60, False), "celular": (["test_celular"], 60, False),
    "privacidad": (["test_privacidad"], 60, False),
    "laboratorio": ([f"test_laboratorio.{c}" for c in ("Encierro", "Simulado", "Casos", "Cuentas", "Evolucion")], 60, False),
    "evaluaciones": (["test_laboratorio.Completa"], 120, False),
}


def correr(nombre, salida):
    que, limite, _ = GRUPOS[nombre]
    t0 = time.monotonic()
    p = subprocess.Popen([sys.executable, "-m", "unittest", *que], cwd=AQUI, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
                         env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        texto, _ = p.communicate(timeout=limite)
        bien = p.returncode == 0
    except subprocess.TimeoutExpired:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
        texto, _ = p.communicate()
        texto, bien = texto + f"\nTardó más de {limite} segundos: lo corté.", False
    resumen = next((l for l in texto.splitlines()[::-1] if l.startswith("Ran ")), "")
    salida[nombre] = bien
    salteadas = next((l.partition("skipped=")[2].strip(")") for l in texto.splitlines()[::-1] if "skipped=" in l), "")
    print(f"{'BIEN' if bien else 'MAL '} {nombre}: {resumen or 'sin resumen'} ({time.monotonic() - t0:.0f} s)"
          + (f", {salteadas} salteadas" if salteadas else "")
          + ("" if bien else f"\n{texto.strip()}\n"), flush=True)


def main():
    elegidos = sys.argv[1:] or list(GRUPOS)
    salida = {}

    def en_fila():
        hace_falta = QUIETA
        for g in elegidos:
            if not GRUPOS[g][2]:
                continue
            quieta = segundos_sin_usar()
            if quieta < hace_falta:
                salida[g] = None
                print(f"SIN CORRER {g}: alguien usó la PC hace {quieta:.0f} s, y esta prueba mueve el mouse", flush=True)
                continue
            if manda := manda_adelante():
                salida[g] = None
                print(f"SIN CORRER {g}: adelante está {manda}, que corre como administrador, y Windows no deja sacarle el lugar", flush=True)
                continue
            correr(g, salida)
            # El mouse que movió la prueba no es de una persona. Si después se mueve, sí.
            time.sleep(4)
            hace_falta = 3
    hilos = [threading.Thread(target=correr, args=(g, salida)) for g in elegidos if not GRUPOS[g][2]]
    hilos.append(threading.Thread(target=en_fila))
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    sys.exit(1 if False in salida.values() else 2 if None in salida.values() else 0)


if __name__ == "__main__":
    main()
