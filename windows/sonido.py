"""Volumen de la PC, con el mezclador de Windows, y teclas de música."""

import ctypes
import sys
from ctypes import POINTER, c_float, c_uint, c_void_p, wintypes as w

sys.coinit_flags = 0

import comtypes
import comtypes.client
from comtypes import COMMETHOD, GUID, HRESULT, IUnknown


class _Volumen(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint))),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevel", (["in"], c_uint), (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "SetChannelVolumeLevelScalar", (["in"], c_uint), (["in"], c_float), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint), (["out"], POINTER(c_float))),
        COMMETHOD([], HRESULT, "SetMute", (["in"], w.BOOL), (["in"], c_void_p)),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(w.BOOL))),
    ]


class _Aparato(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [COMMETHOD([], HRESULT, "Activate", (["in"], POINTER(GUID)), (["in"], w.DWORD),
                           (["in"], c_void_p), (["out"], POINTER(POINTER(IUnknown)))),
                 COMMETHOD([], HRESULT, "OpenPropertyStore", (["in"], w.DWORD), (["out"], POINTER(c_void_p))), COMMETHOD([], HRESULT, "GetId", (["out"], POINTER(w.LPWSTR)))]


class _Aparatos(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD([], HRESULT, "EnumAudioEndpoints", (["in"], w.DWORD), (["in"], w.DWORD), (["out"], POINTER(c_void_p))),
        COMMETHOD([], HRESULT, "GetDefaultAudioEndpoint", (["in"], w.DWORD), (["in"], w.DWORD),
                  (["out"], POINTER(POINTER(_Aparato)))),
    ]


def _mezclador():
    """El del parlante que se está usando ahora: puede cambiar mientras ORION está abierto."""
    try:
        aparatos = comtypes.CoCreateInstance(
            GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}"), _Aparatos, comtypes.CLSCTX_INPROC_SERVER)
        aparato = aparatos.GetDefaultAudioEndpoint(0, 1)
        return aparato.Activate(_Volumen._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(_Volumen)
    except comtypes.COMError as e:
        raise RuntimeError("Windows no encuentra ninguna salida de sonido") from e


def volumen():
    """(porcentaje, silenciado)"""
    m = _mezclador()
    return round(m.GetMasterVolumeLevelScalar() * 100), bool(m.GetMute())


def poner_volumen(porcentaje, silencio=None):
    m = _mezclador()
    m.SetMasterVolumeLevelScalar(porcentaje / 100, None)
    if silencio is not None:
        m.SetMute(silencio, None)


def silenciar(si):
    _mezclador().SetMute(si, None)


def tecla_de_musica(cual):
    codigo = {"reproducir_o_pausar": 0xB3, "siguiente": 0xB0, "anterior": 0xB1}[cual]
    user32 = ctypes.windll.user32
    user32.keybd_event(codigo, 0, 1, 0)
    user32.keybd_event(codigo, 0, 3, 0)
