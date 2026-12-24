"""Ekran görüntüsünü OCR için hazırlar (PowerShell yerine Qt ile, uygulamanın içinde)."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from qbtranslator.core import ocr
from qbtranslator.i18n import t

MAX_SIDE = 4000
DARK_THRESHOLD = 110


def is_dark(image: QImage) -> bool:
    """Koyu zeminli görüntü mü? Küçültülmüş kopyanın ortalama parlaklığına bakar."""
    small = image.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(
        QImage.Format_Grayscale8
    )
    values = [small.pixelColor(x, y).lightness() for x in range(24) for y in range(24)]
    return sum(values) / len(values) < DARK_THRESHOLD


def enlarge(image: QImage) -> QImage:
    """Küçük yazıyı okunur boyuta büyütür; en-boy oranı korunur."""
    scale = 3 if image.width() < 450 or image.height() < 140 else 2
    scale = min(scale, MAX_SIDE / max(image.width(), image.height()))
    if scale <= 1:
        return image.copy()
    return image.scaled(
        round(image.width() * scale),
        round(image.height() * scale),
        Qt.KeepAspectRatio,
        Qt.SmoothTransformation,
    )


def prepare_files(image: QImage, folder: Path) -> list[str]:
    """Asıl görüntüyü ve iki işlenmiş sürümünü yazar; olası sürüm önce gelir."""
    image = image.convertToFormat(QImage.Format_RGB32)
    normal = enlarge(image)
    inverted = normal.copy()
    inverted.invertPixels()
    variants = (inverted, normal) if is_dark(image) else (normal, inverted)
    paths = [str(folder / "capture.png"), str(folder / "first.bmp"), str(folder / "second.bmp")]
    # İşlenmiş sürümler büyük olabilir; BMP sıkıştırma beklemeden yazılır.
    for picture, path in zip((image, *variants), paths, strict=True):
        if not picture.save(path):
            raise OSError(t("ocr.error.capture"))
    return paths


def recognize_image(image: QImage, language: str = "auto") -> tuple[str, str]:
    """Görüntüdeki metni tanır: (metin, hata). Geçici dosyalar her durumda silinir."""
    if image.isNull():
        return "", t("ocr.error.invalid_region")
    ocr.clear_last_capture()
    folder = Path(tempfile.mkdtemp(prefix="qb_ocr_"))
    try:
        return ocr.recognize_files(prepare_files(image, folder), language)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
