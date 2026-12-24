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
from qbtranslator.core.win32util import GlobalHotkey
from qbtranslator.ui.screen_capture import recognize_image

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

    def _image(self, background: str, text: str) -> QImage:
        image = QImage(700, 200, QImage.Format_RGB32)
        image.fill(QColor(background))
        painter = QPainter(image)
        painter.setPen(QColor("white" if background == "black" else "black"))
        painter.setFont(QFont("Arial", 40))
        painter.drawText(QRect(0, 0, 700, 200), Qt.AlignCenter, text)
        painter.end()
        return image

    def test_windows_ocr_reads_light_and_dark_text(self) -> None:
        for background in ("white", "black"):
            text, error = recognize_image(self._image(background, "HELLO WORLD"), "en")
            if error:
                self.skipTest(f"Windows OCR kullanılamıyor: {error}")
            self.assertIn("HELLO", text.upper(), background)

    def test_ocr_falls_back_to_later_images(self) -> None:
        """İlk görüntüde yazı yoksa aynı süreçte sıradaki görüntü denenir."""
        paths = []
        for name, text in (("a.png", ""), ("b.bmp", "HELLO WORLD")):
            paths.append(str(self.temp_dir / name))
            self.assertTrue(self._image("white", text).save(paths[-1]))
        text, error = ocr.recognize_files(paths, "en")
        if error:
            self.skipTest(f"Windows OCR kullanılamıyor: {error}")
        self.assertIn("HELLO", text.upper())


@unittest.skipIf(IS_WINE, "Wine kısayolu ikinci kez serbest bırakmıyor")
class HotkeyTests(unittest.TestCase):
    def test_shortcut_can_be_registered_again(self) -> None:
        listener = GlobalHotkey()
        for _attempt in range(3):
            self.assertTrue(listener.start("ctrl+alt+shift+f11", lambda: None))
        listener.stop()


if __name__ == "__main__":
    unittest.main()
