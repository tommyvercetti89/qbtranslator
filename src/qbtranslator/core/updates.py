"""
updates.py - Yeni sürüm denetimi.

Yalnızca kullanıcı izin verdiyse veya "Şimdi denetle" düğmesine bastıysa
çalışır. Hiçbir şey indirmez ve çalıştırmaz; sürüm numarasını okur.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from qbtranslator.core.appinfo import APP_VERSION, RELEASES_URL, UPDATE_API_URL
from qbtranslator.core.translator import http_get

_VERSION = re.compile(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})")


@dataclass(frozen=True)
class Release:
    version: str
    url: str


def parse_version(value: str) -> tuple[int, int, int] | None:
    match = _VERSION.fullmatch((value or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def find_update(current: str = APP_VERSION) -> Release | None:
    """
    Daha yeni bir sürüm varsa döndürür, yoksa None.

    Ağ veya yanıt hatasında istisna fırlatır; çağıran sessizce geçebilir.
    """
    data = json.loads(http_get(UPDATE_API_URL))
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    latest = parse_version(str(data.get("tag_name") or ""))
    installed = parse_version(current)
    if latest is None or installed is None or latest <= installed:
        return None
    version = ".".join(str(part) for part in latest)
    # Yanıttaki adrese güvenilmez; bağlantı bilinen repo adresinden kurulur.
    return Release(version, f"{RELEASES_URL}/tag/v{version}")
