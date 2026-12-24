"""Çeviri balonunun durumları."""

from __future__ import annotations

import unittest

from PySide6.QtWidgets import QApplication

from qbtranslator import i18n
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.ui.popup import TranslationPopup


class FakeApp:
    def __init__(self) -> None:
        self.config = {"target_lang": "tr", "popup_autohide_seconds": 0}
        self.copied: list[str] = []
        self.closed: list = []
        self.targets: list[str] = []

    def copy_text(self, text: str) -> None:
        self.copied.append(text)

    def speak_text(self, _text: str) -> None:
        return None

    def save_popup_word(self, _popup) -> bool:
        return True

    def on_popup_target_changed(self, _popup, code: str) -> None:
        self.targets.append(code)

    def swap_popup(self, _popup) -> None:
        return None

    def on_popup_closed(self, popup) -> None:
        self.closed.append(popup)


def outcome(text: str = "merhaba", source: str = "en", target: str = "tr") -> TranslationOutcome:
    return TranslationOutcome(text, source, target, "mymemory")


class PopupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        i18n.set_language("tr")
        self.fake_app = FakeApp()
        self.popup = TranslationPopup(self.fake_app, "hello")

    def tearDown(self) -> None:
        self.popup.close()
        self.popup.deleteLater()
        self.app.processEvents()

    def test_result_enables_actions(self) -> None:
        result = outcome()
        self.popup.show_result(result)
        self.assertIs(self.popup.result, result)
        self.assertEqual(self.popup.source_language.text(), "İngilizce")
        self.popup.copy_button.click()
        self.assertEqual(self.fake_app.copied, ["merhaba"])
        self.assertTrue(self.popup.swap_button.isEnabled())

    def test_unknown_source_language_disables_swap(self) -> None:
        self.popup.show_result(outcome(source=""))
        self.assertFalse(self.popup.swap_button.isEnabled())

    def test_loading_and_error_clear_result(self) -> None:
        for change in (self.popup.show_loading, lambda: self.popup.show_error("hata")):
            self.popup.show_result(outcome())
            change()
            self.assertIsNone(self.popup.result)
            self.assertFalse(self.popup.copy_button.isEnabled())

    def test_second_language_is_shown_on_the_button(self) -> None:
        self.popup.show_result(outcome("hello", "tr", "en"))
        self.assertEqual(self.popup.target_button.text(), "İngilizce")
        self.assertEqual(self.popup.target_button.code, "tr")

    def test_long_result_scrolls_and_popup_shrinks_again(self) -> None:
        self.popup.show_result(outcome("uzun cümle devam ediyor. " * 120))
        self.app.processEvents()
        tall = self.popup.height()
        self.assertGreater(self.popup.result_scroll.verticalScrollBar().maximum(), 0)
        self.popup.show_result(outcome("kısa"))
        self.assertLess(self.popup.height(), tall / 2)
        self.app.processEvents()
        self.assertEqual(self.popup.result_scroll.verticalScrollBar().maximum(), 0)

    def test_confirmation_runs_once_and_does_not_time_out(self) -> None:
        self.fake_app.config["popup_autohide_seconds"] = 5
        accepted: list[bool] = []
        self.popup.set_source("Gizli-Parola1!", masked=True)
        self.popup.show_confirm("Emin misiniz?", lambda: accepted.append(True))
        self.assertNotIn("Parola", self.popup.source_label.text())
        self.assertFalse(self.popup._hide_timer.isActive())
        self.popup.confirm_button.click()
        self.popup.confirm_button.click()
        self.assertEqual(accepted, [True])

    def test_autohide_waits_for_the_translation(self) -> None:
        self.fake_app.config["popup_autohide_seconds"] = 5
        self.popup.show_loading()
        self.assertFalse(self.popup._hide_timer.isActive())
        self.popup.show_result(outcome())
        self.assertTrue(self.popup._hide_timer.isActive())
        self.popup.target_button.opened.emit()
        self.assertFalse(self.popup._hide_timer.isActive())

    def test_close_is_reported_once(self) -> None:
        self.popup.show_loading()
        self.popup.close()
        self.popup.close()
        self.assertEqual(len(self.fake_app.closed), 1)


if __name__ == "__main__":
    unittest.main()
