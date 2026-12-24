"""Gerçek Windows PowerShell ile çalışan testler (Wine altında atlanır)."""

from __future__ import annotations

import ctypes
import shutil
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

from qbtranslator.core import ocr

IS_WINE = hasattr(ctypes.windll.ntdll, "wine_get_version")


@unittest.skipIf(IS_WINE, "Wine gerçek PowerShell içermez")
class PowerShellTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_powershell_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _image(self, width: int, height: int, background: str, text: str = "") -> str:
        image = QImage(width, height, QImage.Format_RGB32)
        image.fill(QColor(background))
        if text:
            painter = QPainter(image)
            painter.setPen(QColor("white" if background == "black" else "black"))
            painter.setFont(QFont("Arial", 40))
            painter.drawText(QRect(0, 0, width, height), Qt.AlignCenter, text)
            painter.end()
        path = str(self.temp_dir / f"{background}_{width}.png")
        self.assertTrue(image.save(path))
        return path

    def test_preprocess_detects_dark_image_and_scales(self) -> None:
        target = str(self.temp_dir / "out.png")
        source = self._image(400, 100, "black")
        self.assertEqual(ocr.preprocess_image(source, target, "auto", 2), "invert")
        result = QImage(target)
        self.assertEqual((result.width(), result.height()), (800, 200))
        self.assertGreater(result.pixelColor(10, 10).lightness(), 200)

    def test_preprocess_keeps_aspect_ratio_of_wide_image(self) -> None:
        target = str(self.temp_dir / "out.png")
        source = self._image(3840, 500, "white")
        self.assertEqual(ocr.preprocess_image(source, target, "auto", 2), "normal")
        result = QImage(target)
        self.assertEqual((result.width(), result.height()), (6000, 781))

    def test_windows_ocr_reads_text(self) -> None:
        text, error = ocr.ocr_image_file(self._image(700, 200, "white", "HELLO WORLD"), "en")
        if error:
            self.skipTest(f"Windows OCR kullanılamıyor: {error}")
        self.assertIn("HELLO", text.upper())

    def test_screen_capture(self) -> None:
        target = str(self.temp_dir / "capture.png")
        error = ocr.capture_region_to_png(0, 0, 60, 40, target)
        if error:
            self.skipTest(f"Ekran yakalanamıyor: {error}")
        result = QImage(target)
        self.assertEqual((result.width(), result.height()), (60, 40))


if __name__ == "__main__":
    unittest.main()
