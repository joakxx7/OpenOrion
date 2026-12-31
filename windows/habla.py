"""La voz que ya trae Windows, para cuando la propia no está, y cómo hacer sonar algo con la ventana cerrada."""

import io
import wave
import winsound

import comtypes
import comtypes.client

import idiomas

_FAMILIA = {"es": 0x0A, "en": 0x09, "pt": 0x16}


def boca():
    """Un hablante del idioma elegido, o None si Windows no tiene ninguno."""
    b = comtypes.client.CreateObject("SAPI.SpVoice")
    for voz in b.GetVoices():
        suyos = voz.GetAttribute("Language").split(";")
        if any(int(x, 16) & 0x3FF == _FAMILIA[idiomas.actual()] for x in suyos if x):
            b.Voice = voz
            return b
    return None


def _dicho(texto):
    return texto.replace("ORION", "Orión" if idiomas.actual() == "es" else "Orion")  # en mayúsculas y sin tilde, algunas voces lo deletrean


def en_memoria(texto):
    """La frase dicha, sin que suene, como la entrega el micrófono: 16.000 muestras por segundo, de 16 bits y un canal."""
    b = boca()
    if not b:
        return b""
    audio = comtypes.client.CreateObject("SAPI.SpMemoryStream")
    audio.Format.Type = 18
    b.AudioOutputStream = audio
    b.Speak(_dicho(texto))
    return bytes(audio.GetData())


def sonar(pcm, ritmo):
    """Muestras de 16 bits, por los parlantes. Espera a que terminen."""
    archivo = io.BytesIO()
    with wave.open(archivo, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(ritmo)
        w.writeframes(pcm)
    winsound.PlaySound(archivo.getvalue(), winsound.SND_MEMORY)


def decir(texto):
    """Espera a que termine de hablar: conviene llamarla en un hilo aparte."""
    comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    try:
        b = boca()
        if b:
            b.Speak(_dicho(texto))
    finally:
        comtypes.CoUninitialize()
