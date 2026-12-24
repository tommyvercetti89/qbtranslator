"""textutil.py - Dış kaynaklı metni güvenli biçimde işleme yardımcıları."""

from __future__ import annotations

import html

TOOLTIP_LIMIT = 600

# Excel/LibreOffice bu karakterlerle başlayan hücreleri formül olarak çalıştırır.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def clean_text(text: str) -> str:
    """
    Eşi olmayan UTF-16 vekil (surrogate) karakterlerini temizler.

    Yarım kopyalanan bir emoji bu karakterleri üretir; UTF-8'e çevrilemedikleri
    için hem istek hem de geçmiş dosyası yazımı hata verir.
    """
    text = text or ""
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def plain_tooltip(text: str) -> str:
    """
    Metni Qt ipucunda aynen (HTML olarak yorumlanmadan) gösterecek biçime çevirir.

    Qt, HTML'e benzeyen ipuçlarını zengin metin sayar ve içindeki görselleri
    yükler. "file://sunucu/..." adresi Windows'ta SMB bağlantısı açar.
    """
    text = text or ""
    if len(text) > TOOLTIP_LIMIT:
        text = text[: TOOLTIP_LIMIT - 3] + "..."
    return f'<p style="white-space: pre-wrap">{html.escape(text)}</p>'


def csv_safe(value: str) -> str:
    """CSV hücresinin tablo programında formül olarak çalışmasını engeller."""
    value = value or ""
    return "'" + value if value.startswith(_FORMULA_PREFIXES) else value
