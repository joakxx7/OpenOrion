"""Programas auxiliares que viven y mueren con ORION: si se cierra de golpe, Windows también los cierra."""

import ctypes
import json
import os
import re
import subprocess
import threading
import time
from ctypes import wintypes as w

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.CreateJobObjectW.argtypes, _k.CreateJobObjectW.restype = [ctypes.c_void_p, w.LPCWSTR], w.HANDLE
_k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
_k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
_k.TerminateJobObject.argtypes = [w.HANDLE, w.UINT]
_k.CloseHandle.argtypes = [w.HANDLE]
_k.OpenProcess.restype, _k.WaitForSingleObject.argtypes = w.HANDLE, [w.HANDLE, w.DWORD]
_nt = ctypes.WinDLL("ntdll")
_nt.NtResumeProcess.argtypes = [w.HANDLE]


class _Limites(ctypes.Structure):
    _fields_ = [("tiempo", ctypes.c_int64 * 2), ("marcas", w.DWORD), ("minimo", ctypes.c_size_t),
                ("maximo", ctypes.c_size_t), ("activos", w.DWORD), ("afinidad", ctypes.c_size_t),
                ("prioridad", w.DWORD), ("clase", w.DWORD), ("entrada", ctypes.c_uint64 * 6),
                ("memoria", ctypes.c_size_t * 4)]


def _nuevo_grupo(memoria=0, solo=False):
    """Al cerrarse el grupo, se cierran todos los que estén adentro. memoria: el máximo entre todos, en bytes. solo: no puede abrir otros."""
    grupo = _k.CreateJobObjectW(None, None)
    limites = _Limites(marcas=0x2000 | (0x200 if memoria else 0) | (0x8 if solo else 0), activos=1)
    limites.memoria[1] = memoria
    _k.SetInformationJobObject(grupo, 9, ctypes.byref(limites), ctypes.sizeof(limites))
    return grupo


_grupo = _nuevo_grupo()


def lanzar(orden, carpeta, prioridad_baja=False, **mas):
    p = subprocess.Popen(orden, cwd=carpeta, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW | (0x4000 if prioridad_baja else 0), **mas)
    _k.AssignProcessToJobObject(_grupo, int(p._handle))
    return p


def quien_abrio():
    """Una función que dice si el programa que abrió a este sigue abierto."""
    padre = _k.OpenProcess(0x100000, False, os.getppid())
    return lambda: not padre or _k.WaitForSingleObject(padre, 0) != 0


class Dialogo:
    """Un programa con el que se habla por líneas de JSON, que no puede abrir otros ni pasarse de memoria."""
    _LINEA = 20_000_000

    def __init__(self, orden, carpeta, entorno, memoria):
        self._grupo = _nuevo_grupo(memoria, solo=True)
        self.vencio = False
        self._p = subprocess.Popen(orden, cwd=carpeta, env=entorno, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   creationflags=0x8 | 0x4000 | 0x4)  # sin consola, prioridad baja, y detenido hasta estar en el grupo
        if not _k.AssignProcessToJobObject(self._grupo, int(self._p._handle)):
            self._p.kill()
            raise OSError("Windows no dejó controlar ese programa")
        _nt.NtResumeProcess(int(self._p._handle))

    def mandar(self, **datos):
        try:
            self._p.stdin.write(json.dumps(datos, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
            self._p.stdin.flush()
        except OSError:
            pass  # ya se cerró: se nota al recibir

    def recibir(self, segundos):
        """Lo próximo que diga, o None si se cerró. Si no dice nada en ese tiempo, se corta."""
        def vencer():
            self.vencio = True
            self.cortar()
        reloj = threading.Timer(max(0.01, segundos), vencer)
        reloj.start()
        try:
            linea = self._p.stdout.readline(self._LINEA)
            return json.loads(linea) if linea.endswith(b"\n") else None
        except ValueError:  # la tubería se cerró mientras leía
            return None
        finally:
            reloj.cancel()

    def cortar(self):
        grupo, self._grupo = self._grupo, None
        if grupo:
            _k.TerminateJobObject(grupo, 1)
            _k.CloseHandle(grupo)

    def cerrar(self):
        self.cortar()
        self._p.wait(5)
        for tuberia in (self._p.stdin, self._p.stdout):
            try:
                tuberia.close()
            except OSError:
                pass


class Hablador:
    """Un programa que habla por líneas de JSON cuando quiere, y que puede abrir otros. Se cierra con todo lo que haya abierto."""
    _LINEA = 20_000_000

    def __init__(self, orden, carpeta, entorno):
        self._grupo, self._candado = _nuevo_grupo(), threading.Lock()
        self._p = subprocess.Popen([str(x) for x in orden], cwd=str(carpeta), env=entorno, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   creationflags=subprocess.CREATE_NO_WINDOW | 0x4000 | 0x4)
        if not _k.AssignProcessToJobObject(self._grupo, int(self._p._handle)):
            self._p.kill()
            raise OSError("Windows no dejó controlar ese programa")
        _nt.NtResumeProcess(int(self._p._handle))

    def escuchar(self, al_llegar, al_decir=lambda linea: None):
        """al_llegar(dato): cada cosa que mande. al_decir(texto): lo que escriba aparte, que suele ser cómo viene."""
        def leer():
            while linea := self._p.stdout.readline(self._LINEA):
                try:
                    dato = json.loads(linea)
                except ValueError:
                    continue  # algunos escriben ahí sus avisos
                al_llegar(dato)

        def oir():
            for linea in self._p.stderr:
                al_decir(_COLORES.sub("", linea.decode("utf-8", "replace")).strip()[:500])
        for f in (leer, oir):
            threading.Thread(target=f, daemon=True, name="conector").start()

    def mandar(self, datos):
        try:
            with self._candado:
                self._p.stdin.write(json.dumps(datos, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
                self._p.stdin.flush()
        except (OSError, ValueError):
            pass  # ya se cerró: se nota en «vivo»

    @property
    def vivo(self):
        return self._grupo is not None and self._p.poll() is None

    def cerrar(self):
        grupo, self._grupo = self._grupo, None
        if grupo:
            _k.TerminateJobObject(grupo, 1)
            _k.CloseHandle(grupo)


# ---------- Comandos con resultado ----------

_COLORES = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][A-Z0-9]")
_PRINCIPIO, _FINAL = 20_000, 200_000


class Corrida:
    """Un programa de consola con todo lo que abra. Se corta entero, y se va leyendo lo que dice."""

    def __init__(self, orden, carpeta, entorno=None, memoria=0):
        self._grupo = _nuevo_grupo(memoria)
        self._candado = threading.Lock()
        self._principio, self._final, self._largo = b"", b"", 0
        self.empezo = time.monotonic()
        # Arranca detenido: así no llega a abrir nada antes de estar dentro del grupo.
        self._p = self._abrir(orden, carpeta, entorno)
        if not _k.AssignProcessToJobObject(self._grupo, int(self._p._handle)):
            self._p.kill()
            raise OSError("Windows no dejó controlar ese programa")
        _nt.NtResumeProcess(int(self._p._handle))
        self._lector = threading.Thread(target=self._leer, daemon=True, name="salida")
        self._lector.start()

    def _abrir(self, orden, carpeta, entorno):
        return subprocess.Popen(orden, cwd=carpeta, env=entorno, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW | 0x4000 | 0x4)

    def _leer(self):
        while trozo := os.read(self._p.stdout.fileno(), 65536):
            with self._candado:
                self._largo += len(trozo)
                falta = _PRINCIPIO - len(self._principio)
                self._principio += trozo[:max(0, falta)]
                self._final = (self._final + trozo[max(0, falta):])[-_FINAL:]
        self._p.stdout.close()

    def esperar(self, segundos):
        """Si terminó en ese tiempo."""
        try:
            self._p.wait(segundos)
        except subprocess.TimeoutExpired:
            return False
        self._lector.join(0.3)
        self.cortar()  # si dejó algo andando, también termina
        self._lector.join(2)
        return True

    @property
    def codigo(self):
        return self._p.returncode

    @property
    def pid(self):
        return self._p.pid

    @property
    def segundos(self):
        return time.monotonic() - self.empezo

    @property
    def salida(self):
        """Lo que dijo hasta ahora, legible. De algo larguísimo, el principio y el final."""
        with self._candado:
            salteado = self._largo - len(self._principio) - len(self._final)
            crudo = self._principio + (b"\n[...]\n" if salteado else b"") + self._final
        try:
            texto = crudo.decode("utf-8")
        except UnicodeDecodeError:
            texto = crudo.decode("oem", "replace")  # como escriben los programas viejos de Windows
        lineas = (l.rstrip("\r").rpartition("\r")[2].rstrip() for l in _COLORES.sub("", texto).split("\n"))
        return "\n".join(lineas).strip()

    def cortar(self):
        with self._candado:
            grupo, self._grupo = self._grupo, None
        if grupo:
            _k.TerminateJobObject(grupo, 1)
            _k.CloseHandle(grupo)
