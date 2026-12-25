"""Un comando con permisos de administrador. Windows se lo pregunta al usuario; ORION sigue siendo un programa común, y solo recibe lo que dijo."""

import ctypes
import hashlib
import secrets
import threading
import time
from ctypes import wintypes as w
from multiprocessing.connection import Listener

# Lo corre el proceso con permisos: comprueba que el comando sea el que se aprobó, cuenta lo que dice y lo corta si ORION deja de escuchar.
# Sin comillas dobles: va entero en la línea de comandos.
_GUION = """
$t=New-Object IO.Pipes.NamedPipeClientStream('.','{tubo}',3,0,1);$t.Connect(9000)
$r=New-Object IO.StreamReader($t);$w=New-Object IO.StreamWriter($t);$w.AutoFlush=$true;$c=$r.ReadLine()
$h=[BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::ASCII.GetBytes($c))).Replace('-','')
if($h -ne '{huella}'){{exit 9}}
$i=New-Object Diagnostics.ProcessStartInfo('{powershell}',('-NoProfile -NonInteractive -EncodedCommand '+$c))
$i.UseShellExecute=$false;$i.CreateNoWindow=$true;$i.RedirectStandardOutput=$true;$i.RedirectStandardError=$true;$i.StandardOutputEncoding=[Text.Encoding]::UTF8
$p=[Diagnostics.Process]::Start($i);$l=@($p.StandardOutput,$p.StandardError);$q=@($l[0].ReadLineAsync(),$l[1].ReadLineAsync());$f=(Get-Date).AddMinutes({minutos})
try{{while($q[0] -or $q[1]){{$a=$false
foreach($n in 0,1){{if($q[$n] -and $q[$n].IsCompleted){{$a=$true;if($q[$n].Result -eq $null){{$q[$n]=$null}}else{{$w.WriteLine('s'+$q[$n].Result);$q[$n]=$l[$n].ReadLineAsync()}}}}}}
if(!$a){{$w.WriteLine('.');Start-Sleep -Milliseconds 200}};if((Get-Date) -gt $f){{throw 'tarde'}}}}
$p.WaitForExit();$w.WriteLine('f'+$p.ExitCode)}}catch{{taskkill.exe /PID $p.Id /T /F|Out-Null}}
"""


class _Pedido(ctypes.Structure):
    _fields_ = [("cbSize", w.DWORD), ("marcas", w.ULONG), ("hwnd", w.HWND), ("verbo", w.LPCWSTR), ("archivo", w.LPCWSTR), ("argumentos", w.LPCWSTR), ("carpeta", w.LPCWSTR),
                ("mostrar", ctypes.c_int), ("app", w.HINSTANCE), ("lista", ctypes.c_void_p), ("clase", w.LPCWSTR), ("raiz", w.HKEY), ("tecla", w.DWORD), ("icono", w.HANDLE), ("proceso", w.HANDLE)]


_shell, _k = ctypes.WinDLL("shell32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
_k.WaitForSingleObject.argtypes, _k.CloseHandle.argtypes = [w.HANDLE, w.DWORD], [w.HANDLE]


class NoQuiso(Exception):
    """El usuario dijo que no en el aviso de Windows."""


def _abrir(powershell, guion, verbo):
    p = _Pedido(marcas=0x40 | 0x100, hwnd=ctypes.windll.user32.GetForegroundWindow(), verbo=verbo, archivo=powershell, mostrar=0,
                argumentos=f'-NoProfile -NonInteractive -WindowStyle Hidden -Command "{";".join(guion.strip().splitlines())}"')
    p.cbSize = ctypes.sizeof(p)
    if not _shell.ShellExecuteExW(ctypes.byref(p)):
        if ctypes.get_last_error() == 1223:
            raise NoQuiso("no le diste permiso de administrador en el aviso de Windows")
        raise RuntimeError(f"Windows no dejó pedir permiso de administrador: {ctypes.WinError(ctypes.get_last_error()).strerror}")
    return p.proceso


def correr(powershell, codificado, minutos=10, comprobar=lambda: None, al_decir=lambda linea: None, verbo="runas"):
    """(código de salida, lo que dijo). codificado: el texto ya listo para -EncodedCommand. comprobar: se llama cada tanto; si lanza algo, se corta."""
    tubo = "orion-" + secrets.token_hex(16)
    guion = _GUION.format(tubo=tubo, huella=hashlib.sha256(codificado.encode()).hexdigest().upper(), powershell=powershell, minutos=int(minutos))
    escucha, llego = Listener(rf"\\.\pipe\{tubo}", "AF_PIPE"), []

    def atender():
        try:
            llego.append(escucha.accept())
        except OSError:
            pass  # se cerró sin que nadie se conectara
    threading.Thread(target=atender, daemon=True, name="administrador").start()
    proceso = _abrir(powershell, guion, verbo)
    try:
        limite = time.monotonic() + 20
        while not llego:
            comprobar()
            if time.monotonic() > limite or _k.WaitForSingleObject(proceso, 50) == 0 and not llego:
                raise RuntimeError("el comando con permisos de administrador no arrancó")
        with llego[0] as con:
            con.send_bytes(codificado.encode() + b"\n")
            return _escuchar(con, comprobar, al_decir)
    finally:
        escucha.close()
        _k.CloseHandle(proceso)


def _escuchar(con, comprobar, al_decir):
    dicho, resto, codigo = [], b"", None
    while codigo is None:
        comprobar()
        try:
            if not con.poll(0.3):
                continue
            resto += con.recv_bytes()
        except (EOFError, OSError):
            raise RuntimeError("el comando con permisos de administrador se cortó: puede haber tardado demasiado") from None
        *lineas, resto = resto.split(b"\n")
        for x in (l.decode("utf-8", "replace").rstrip("\r") for l in lineas):
            if x.startswith("s"):
                dicho.append(x[1:])
                al_decir(x[1:])
            elif x.startswith("f"):
                codigo = int(x[1:])
    return codigo, "\n".join(dicho).strip()
