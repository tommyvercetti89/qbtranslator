"""OCR hazırlığı ve motor sırası."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtGui import QColor, QImage

from qbtranslator import i18n
from qbtranslator.core import ocr
from qbtranslator.ui import screen_capture


def picture(color: str, width: int = 400, height: int = 100) -> QImage:
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(QColor(color))
    return image


class ScreenCaptureTests(unittest.TestCase):
    def setUp(self) -> None:
        i18n.set_language("en")

    def tearDown(self) -> None:
        ocr.clear_last_capture()
        i18n.set_language("tr")

    def test_dark_images_are_inverted_first(self) -> None:
        for color, first_is_light in (("black", True), ("white", True)):
            seen: list[QImage] = []

            def recognize(paths, _language, seen=seen):
                seen.extend(QImage(path) for path in paths)
                return "ok", ""

            with patch.object(ocr, "recognize_files", side_effect=recognize):
                self.assertEqual(screen_capture.recognize_image(picture(color)), ("ok", ""))
            original, first, second = seen
            self.assertEqual((original.width(), original.height()), (400, 100))
            self.assertEqual((first.width(), first.height()), (1200, 300))
            self.assertEqual(first.pixelColor(5, 5).lightness() > 200, first_is_light)
            self.assertLess(second.pixelColor(5, 5).lightness(), 50)

    def test_large_selection_keeps_aspect_ratio_and_limit(self) -> None:
        result = screen_capture.enlarge(picture("white", 3840, 500))
        self.assertEqual(result.width(), 4000)
        self.assertAlmostEqual(result.height(), 4000 * 500 / 3840, delta=1)
        result = screen_capture.enlarge(picture("white", 7680, 400))
        self.assertEqual((result.width(), result.height()), (7680, 400))

    def test_temporary_files_are_deleted_after_errors(self) -> None:
        folders: list[Path] = []

        def fail(paths, _language):
            folders.append(Path(paths[0]).parent)
            raise RuntimeError("motor")

        with patch.object(ocr, "recognize_files", side_effect=fail), self.assertRaises(RuntimeError):
            screen_capture.recognize_image(picture("white"))
        self.assertFalse(folders[0].exists())

    def test_empty_image_is_rejected(self) -> None:
        text, error = screen_capture.recognize_image(QImage())
        self.assertEqual((text, error), ("", "Invalid selection area."))

    def test_one_powershell_process_reads_every_version(self) -> None:
        calls: list[dict] = []

        def run(_script, variables, timeout):
            calls.append(variables)
            Path(variables["QB_OCR_OUT"]).write_text("Merhaba\n", encoding="utf-8")

        with patch.object(ocr, "_run_powershell", side_effect=run):
            self.assertEqual(screen_capture.recognize_image(picture("white")), ("Merhaba", ""))
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(calls[0]["QB_OCR_IMAGES"].split("|")), 3)

    def test_failure_keeps_one_diagnostic_picture(self) -> None:
        with patch.object(ocr, "_windows_ocr", return_value=("", "")), patch.object(
            ocr, "_find_tesseract", return_value=""
        ):
            text, error = screen_capture.recognize_image(picture("white"))
        self.assertEqual((text, error), ("", "OCR could not recognize text."))
        self.assertTrue(ocr.last_capture_path())


class TesseractTests(unittest.TestCase):
    def test_language_mapping(self) -> None:
        for code, expected in (
            ("tr", "tur"), ("en", "eng"), ("zh-CN", "chi_sim"), ("pt-BR", "por"), ("auto", ""), ("yok", "")
        ):
            self.assertEqual(ocr._tesseract_language(code), expected)


if __name__ == "__main__":
    unittest.main()
