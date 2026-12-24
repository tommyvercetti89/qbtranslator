"""
powershell.py - Windows PowerShell'i güvenli biçimde başlatma.

Yalnızca "powershell" adıyla başlatılan süreçte Windows önce uygulama
klasörüne, sonra çalışma klasörüne bakar. İndirilenler klasöründeki sahte bir
powershell.exe böylece çalıştırılabilir. Bu yüzden tam sistem yolu kullanılır.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
from ctypes import wintypes
from functools import lru_cache

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.GetSystemDirectoryW.argtypes = [wintypes.LPWSTR, wintypes.UINT]
_kernel32.GetSystemDirectoryW.restype = wintypes.UINT


def system_directory() -> str:
    """Windows sistem klasörünü ortam değişkenlerine güvenmeden döndürür."""
    buffer = ctypes.create_unicode_buffer(260)
    length = _kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if 0 < length < len(buffer):
        return buffer.value
    return r"C:\Windows\System32"


@lru_cache(maxsize=1)
def executable() -> str:
    return os.path.join(system_directory(), "WindowsPowerShell", "v1.0", "powershell.exe")


def command(script: str) -> list[str]:
    return [
        executable(),
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        script,
    ]


def environment(extra: dict[str, str]) -> dict[str, str]:
    """
    Alt süreç ortamını hazırlar.

    PSModulePath aktarılmaz: PowerShell 7'den devralınan değer Windows
    PowerShell'in kendi modüllerini yüklemesini bozabilir.
    """
    env = {key: value for key, value in os.environ.items() if key.upper() != "PSMODULEPATH"}
    env.update(extra)
    return env
