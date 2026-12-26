"""Controla la sesión local de Spotify. No manda teclas globales ni toca otros reproductores."""

import os
import subprocess
from pathlib import Path

_OPERACIONES = {"reproducir": "TryPlayAsync", "pausar": "TryPauseAsync", "siguiente": "TrySkipNextAsync",
                "anterior": "TrySkipPreviousAsync", "estado": ""}
# Solo se sustituye un nombre de método fijo. Ningún texto de la conversación entra en PowerShell.
_SESION = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$tipo = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$asincrono = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation' + [char]96 + '1'
} | Select-Object -First 1
function Esperar-Operacion($operacion, $resultado) {
    $tarea = $asincrono.MakeGenericMethod($resultado).Invoke($null, @($operacion))
    if (!$tarea.Wait(5000)) { throw 'tiempo' }
    $tarea.Result
}
$control = Esperar-Operacion ($tipo::RequestAsync()) $tipo
$sesiones = @($control.GetSessions() | Where-Object {
    $_.SourceAppUserModelId -match '^(Spotify(\.exe)?|SpotifyAB\.SpotifyMusic_[a-z0-9]+!Spotify)$'
})
if ($sesiones.Count -ne 1) { 'sin_sesion'; exit }
$s = $sesiones[0]
$metodo = 'METODO'
if ($metodo) {
    $acepto = Esperar-Operacion ($s.$metodo()) ([bool])
    if (!$acepto) { 'rechazado'; exit }
    Start-Sleep -Milliseconds 300
}
$s.GetPlaybackInfo().PlaybackStatus.ToString()
"""


def controlar(accion):
    exe = Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        p = subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-Command", _SESION.replace("METODO", _OPERACIONES[accion])],
                           capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("Windows no contestó al pedir el control de Spotify") from None
    if p.returncode:
        raise ValueError("Windows no pudo consultar la sesión multimedia de Spotify")
    return p.stdout.decode("ascii", errors="replace").strip()
