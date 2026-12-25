"""Audio, video y PDF con lo que ya trae Windows, sin instalar nada: pasar de un formato a otro, y las hojas de un PDF como imágenes."""

import base64
import os
import re

from windows import hijos

SONIDO, VIDEO = set(".mp3 .wav .m4a .wma .flac .aac".split()), set(".mp4 .mov .mkv .avi .wmv .m4v .webm .3gp".split())
_MOTIVOS = {"InvalidProfile": "Windows no sabe pasarlo a ese formato", "CodecNotFound": "a Windows le falta el códec de ese archivo", "None": "ese archivo no se puede convertir"}

# Los guiones son siempre los mismos: las rutas les llegan aparte, como datos.
ESPERAR = r'''
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$formas = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 }
function Esperar($cosa, $tipo, $forma = 'IAsyncOperation`1') {
  $m = @($formas | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq $forma })[0]
  if ($tipo) { $m = $m.MakeGenericMethod($tipo) }
  $t = $m.Invoke($null, @($cosa))
  $null = $t.Wait()
  if ($forma -eq 'IAsyncOperation`1') { $t.Result }
}
'''
_COMUN = ESPERAR + r'''
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFolder, Windows.Storage, ContentType = WindowsRuntime]
function Nuevo($carpeta, $nombre) {
  $c = Esperar ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync($carpeta)) ([Windows.Storage.StorageFolder])
  Esperar ($c.CreateFileAsync($nombre, [Windows.Storage.CreationCollisionOption]::FailIfExists)) ([Windows.Storage.StorageFile])
}
$de = Esperar ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:ORION_DE)) ([Windows.Storage.StorageFile])
'''
_CONVERTIR = _COMUN + r'''
$null = [Windows.Media.Transcoding.MediaTranscoder, Windows.Media.Transcoding, ContentType = WindowsRuntime]
$null = [Windows.Media.MediaProperties.MediaEncodingProfile, Windows.Media.MediaProperties, ContentType = WindowsRuntime]
$perfiles = [Windows.Media.MediaProperties.MediaEncodingProfile]
$audio = [Windows.Media.MediaProperties.AudioEncodingQuality]::High
$perfil = switch ($env:ORION_TIPO) {
  "mp3" { $perfiles::CreateMp3($audio) } "wav" { $perfiles::CreateWav($audio) } "m4a" { $perfiles::CreateM4a($audio) }
  "mp4" { $perfiles::CreateMp4([Windows.Media.MediaProperties.VideoEncodingQuality]::Auto) }
}
$a = Nuevo (Split-Path $env:ORION_A) (Split-Path $env:ORION_A -Leaf)
$listo = Esperar ([Windows.Media.Transcoding.MediaTranscoder]::new().PrepareFileTranscodeAsync($de, $a, $perfil)) ([Windows.Media.Transcoding.PrepareTranscodeResult])
if (-not $listo.CanTranscode) { "NO " + $listo.FailureReason; exit 3 }
Esperar ($listo.TranscodeAsync()) ([double]) 'IAsyncActionWithProgress`1'
"LISTO"
'''
_HOJAS = _COMUN + r'''
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$pdf = Esperar ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($de)) ([Windows.Data.Pdf.PdfDocument])
$como = [Windows.Data.Pdf.PdfPageRenderOptions]::new()
$como.DestinationWidth = [int]$env:ORION_ANCHO
"HOJAS " + $pdf.PageCount
for ($i = 0; $i -lt [Math]::Min($pdf.PageCount, [int]$env:ORION_CUANTAS); $i++) {
  $hoja = $pdf.GetPage($i)
  $a = Nuevo $env:ORION_A ("{0:d4}.png" -f $i)
  $s = Esperar ($a.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)) ([Windows.Storage.Streams.IRandomAccessStream])
  Esperar ($hoja.RenderToStreamAsync($s, $como)) $null 'IAsyncAction'
  $s.Dispose(); $hoja.Dispose()
}
"LISTO"
'''


def correr(guion, carpeta, trabajo=None, **datos):
    """Corre uno de estos guiones con sus datos. Devuelve lo que dijo."""
    sistema = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0")
    corrida = hijos.Corrida(
        [os.path.join(sistema, "powershell.exe"), "-NoProfile", "-NonInteractive", "-EncodedCommand", base64.b64encode(guion.encode("utf-16-le")).decode()],
        str(carpeta), {**os.environ, "PSModulePath": os.path.join(sistema, "Modules"), **{f"ORION_{k}": str(v) for k, v in datos.items()}})
    try:
        while not corrida.esperar(0.3):
            if trabajo:
                trabajo.comprobar()
        return corrida.salida
    finally:
        corrida.cortar()


def convertir(origen, destino, trabajo=None):
    """destino es mp3, wav, m4a o mp4. De un video a los tres primeros, saca el sonido."""
    try:
        dijo = correr(_CONVERTIR, destino.parent, trabajo, DE=origen, A=destino, TIPO=destino.suffix.lower().lstrip("."))
        if "LISTO" not in dijo or not destino.exists() or not destino.stat().st_size:
            motivo = dijo.partition("NO ")[2].split("\n")[0].strip()
            raise ValueError(_MOTIVOS.get(motivo, "Windows no pudo convertir ese archivo: puede estar dañado o ser de un tipo que no conoce"))
    except BaseException:
        try:
            destino.unlink(missing_ok=True)  # lo que quedó por la mitad no sirve
        except OSError:
            pass
        raise


def hojas_de_pdf(origen, carpeta, trabajo=None, ancho=1600, cuantas=200):
    """Dibuja cada hoja de un PDF como PNG en esa carpeta. Devuelve (los archivos en orden, cuántas hojas tiene)."""
    dijo = correr(_HOJAS, carpeta, trabajo, DE=origen, A=carpeta, ANCHO=ancho, CUANTAS=cuantas)
    if "LISTO" not in dijo:
        raise ValueError("Windows no pudo abrir ese PDF: puede tener contraseña o estar dañado")
    return sorted(carpeta.glob("????.png")), int(re.search(r"HOJAS (\d+)", dijo)[1])
