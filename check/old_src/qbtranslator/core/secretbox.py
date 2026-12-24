"""
secretbox.py - API anahtarlarını Windows DPAPI ile şifreleme.

Şifre çözme anahtarı Windows kullanıcı hesabına bağlıdır. config.json başka bir
hesaba veya bilgisayara kopyalanırsa anahtar okunamaz. Ek paket gerekmez.
"""

from __future__ import annotations

import base64
import binascii
import ctypes
from ctypes import wintypes

PREFIX = "dpapi:"
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


_crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p
for _function in (_crypt32.CryptProtectData, _crypt32.CryptUnprotectData):
    _function.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    _function.restype = wintypes.BOOL


def _transform(function, data: bytes) -> bytes:
    buffer = ctypes.create_string_buffer(data, len(data))
    source = DATA_BLOB(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = DATA_BLOB()
    if not function(
        ctypes.byref(source), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.pbData, result.cbData)
    finally:
        _kernel32.LocalFree(ctypes.cast(result.pbData, ctypes.c_void_p))


def is_protected(value: str) -> bool:
    return value.startswith(PREFIX)


def protect(value: str) -> str:
    """Metni şifreler. Boş değer boş kalır; DPAPI hatasında OSError fırlatır."""
    if not value:
        return ""
    return PREFIX + base64.b64encode(_transform(_crypt32.CryptProtectData, value.encode("utf-8"))).decode("ascii")


def unprotect(value: str) -> str:
    """protect() çıktısını çözer. Çözülemezse OSError fırlatır."""
    if not is_protected(value):
        return value
    try:
        data = base64.b64decode(value[len(PREFIX):], validate=True)
    except binascii.Error as error:
        raise OSError(f"geçersiz şifreli değer: {error}") from error
    return _transform(_crypt32.CryptUnprotectData, data).decode("utf-8")
