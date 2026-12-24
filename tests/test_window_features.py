"""Ana pencere: sayfalar, anında kaydedilen ayarlar, pano, OCR ve güncelleme."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog
from window_case import WindowCase

from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.core.updates import Release
from qbtranslator.ui import theme
from qbtranslator.ui.pages.settings_page import SECTIONS, display_path
from qbtranslator.ui.widgets import SettingRow

CARD = "4111 1111 1111 1111"


def outcome(text: str = "merhaba", source: str = "en", target: str = "tr") -> TranslationOutcome:
    return TranslationOutcome(text, source, target, "google")


class SettingsTests(WindowCase):
    def _toggle(self, title: str) -> QCheckBox:
        for row in self.window.settings_page.findChildren(SettingRow):
            if row.control.accessibleName() == title:
                return row.control
        self.fail(f"Ayar satırı yok: {title}")

    def test_changes_are_saved_immediately_and_reloaded(self) -> None:
        page = self.open_window().settings_page
        self._toggle("Translate copied text").click()
        page.engines["libretranslate"].radio.click()
        edit = page.engines["libretranslate"].edits["libretranslate_endpoint"]
        edit.setText("http://127.0.0.1:5000 ")
        edit.editingFinished.emit()
        saved = self.saved_config()
        self.assertTrue(saved["clipboard_monitor"])
        self.assertEqual(saved["engine"], "libretranslate")
        self.assertEqual(saved["libretranslate_endpoint"], "http://127.0.0.1:5000")
        self.assertTrue(self.window.popups.watcher.is_alive())

        self.close_window()
        page = self.open_window().settings_page
        self.assertTrue(page.engines["libretranslate"].radio.isChecked())
        self.assertFalse(page.engines["libretranslate"].fields.isHidden())
        self.assertTrue(page.engines["google"].fields.isHidden())

    def test_undo_restores_last_change(self) -> None:
        window = self.open_window()
        page = window.settings_page
        self.assertFalse(page.undo_button.isEnabled())
        page.change_requested.emit({"popup_autohide_seconds": 30})
        self.assertTrue(page.undo_button.isEnabled())
        page.undo_button.click()
        self.assertEqual(window.config["popup_autohide_seconds"], 0)
        self.assertEqual(self.saved_config()["popup_autohide_seconds"], 0)
        self.assertFalse(page.undo_button.isEnabled())

    def test_values_outside_the_list_are_kept(self) -> None:
        self.write_config(tts_rate=-7, history_limit=750)
        window = self.open_window()
        window.settings_page.refresh()
        self.assertEqual((window.config["tts_rate"], window.config["history_limit"]), (-7, 750))

    def test_invalid_and_duplicate_hotkeys_are_rejected(self) -> None:
        window = self.open_window()
        window._change_settings({"ocr_enabled": True})
        for spec in ("bozuk", "ctrl+alt+shift+f8"):
            window._change_settings({"hotkey": spec})
            self.assertEqual(window.config["hotkey"], "ctrl+alt+shift+f9")
        self.assertIn("shortcut", window.status_label.full_text)

    def test_taken_hotkey_returns_to_previous_one(self) -> None:
        window = self.open_window()
        attempts: list[str] = []

        def start(spec, *_args) -> bool:
            attempts.append(spec)
            return len(attempts) > 1

        with patch.object(window.settings.hotkey, "start", side_effect=start):
            window._change_settings({"hotkey": "ctrl+alt+shift+f7"})
        self.assertEqual(attempts, ["ctrl+alt+shift+f7", "ctrl+alt+shift+f9"])
        self.assertEqual(self.saved_config()["hotkey"], "ctrl+alt+shift+f9")
        self.assertTrue(window.settings.hotkey_ok)
        self.assertFalse(window.settings.can_undo)

    def test_failed_save_reverts_the_control(self) -> None:
        window = self.open_window()
        box = self._toggle("Try backup engines")
        with patch.object(window.store, "save_config", return_value=False):
            box.click()
        self.assertFalse(window.config["backup_engines"])
        self.assertFalse(box.isChecked())

    def test_lower_history_limit_asks_before_deleting(self) -> None:
        window = self.open_window()
        for index in range(60):
            window.store.add_history(f"metin {index}", f"text {index}", "tr", "en", "google")
        with patch.object(window, "confirm", return_value=False):
            window._change_settings({"history_limit": 50})
        self.assertEqual((window.config["history_limit"], len(window.store.history)), (500, 60))
        with patch.object(window, "confirm", return_value=True):
            window._change_settings({"history_limit": 50})
        self.assertEqual(len(window.store.history), 50)
        self.assertFalse(window.settings.can_undo)

    def test_target_and_second_language_never_match(self) -> None:
        window = self.open_window()
        window._change_settings({"target_lang": "en"})
        self.assertEqual((window.config["target_lang"], window.config["second_lang"]), ("en", "tr"))
        self.assertEqual(window.translate_page.target_button.code, "en")
        window._change_settings({"second_lang": "en"})
        self.assertEqual(window.config["second_lang"], "tr")

    def test_reset_keeps_records_and_update_choice(self) -> None:
        self.write_config(engine="lingva", llm_api_key="gizli")
        window = self.open_window()
        window.store.add_word("a", "b", "en", "tr")
        with patch.object(window, "confirm", return_value=True):
            window._reset_settings()
        self.assertEqual((window.config["engine"], window.config["llm_api_key"]), ("google", ""))
        self.assertEqual(window.config["update_check"], "off")
        self.assertEqual(len(window.store.words), 1)
        self.assertEqual(self.saved_config()["llm_api_key"], "")

    def test_theme_changes_live(self) -> None:
        window = self.open_window()
        try:
            window._change_settings({"theme": "dark"})
            self.assertTrue(theme.palette().dark)
            self.assertIn(theme.DARK.ground, self.app.styleSheet())
            window._change_settings({"theme": "light"})
            self.assertFalse(theme.palette().dark)
        finally:
            theme.apply_theme(self.app, "system")

    def test_settings_background_follows_theme(self) -> None:
        """2.1.0'da açık temalı Windows'ta ayarların boş alanları beyaz kalıyordu."""
        self.write_config(theme="dark")
        window = self.open_window()
        try:
            window.show_page("settings")
            window.show()
            for section in SECTIONS:
                window.settings_page.show_section(section)
                self.app.processEvents()
                image = window.settings_page.grab().toImage()
                color = image.pixelColor(image.width() - 40, image.height() // 2)
                self.assertLess(color.lightness(), 60, section)
        finally:
            window.hide()
            theme.apply_theme(self.app, "system")

    def test_language_changes_without_restart(self) -> None:
        window = self.open_window()
        window.translate_page.input.setPlainText("yarım kalan metin")
        window._change_settings({"ui_language": "tr"})
        self.app.processEvents()
        self.assertEqual(window._nav.button(1).text(), "Geçmiş")
        self.assertEqual(window.translate_page.input.toPlainText(), "yarım kalan metin")
        self.assertIs(window.stack.currentWidget(), window.settings_page)

    def test_local_only_marks_remote_engines(self) -> None:
        window = self.open_window()
        page = window.settings_page
        self.assertIn("translate.googleapis.com", page.engines["google"].note.text())
        self.assertIn("this computer", page.engines["llm"].note.text())
        window._change_settings({"local_only": True})
        self.assertIn("Not available", page.engines["google"].note.text())

    def test_data_folder_hides_user_name(self) -> None:
        with patch.dict(os.environ, {"LOCALAPPDATA": r"C:\Users\ali\AppData\Local"}):
            shown = display_path(r"C:\Users\ali\AppData\Local\QBTranslator\data")
        self.assertEqual(shown, r"%LOCALAPPDATA%\QBTranslator\data")

    def test_window_geometry_persists(self) -> None:
        self.open_window().setGeometry(120, 140, 1000, 640)
        self.close_window()
        window = self.open_window()
        self.assertEqual((window.width(), window.height()), (1000, 640))


class TranslatePageTests(WindowCase):
    def test_request_result_and_save(self) -> None:
        window = self.open_window()
        page = window.translate_page
        page.input.setPlainText(" hello ")
        page.request_translation()
        request = self.requests[0]
        self.assertEqual((request.text, request.source, request.target), ("hello", "auto", "tr"))
        self.assertFalse(page.translate_button.isEnabled())
        window._on_translated(outcome(), 0.2, request)
        self.assertEqual(page.output.toPlainText(), "merhaba")
        self.assertEqual(page.source_button.text(), "English (detected)")
        self.assertEqual(page.source_button.code, "auto")
        page.save_button.click()
        self.assertEqual(window.store.words[0]["word"], "hello")
        self.assertEqual(window.words_page.list.count(), 1)

    def test_editing_source_clears_stale_result(self) -> None:
        page = self.open_window().translate_page
        page.input.setPlainText("hello")
        page.show_outcome("hello", outcome(), 0.1)
        page.input.setPlainText("hello there")
        self.assertIsNone(page.outcome)
        self.assertEqual(page.output.toPlainText(), "")
        self.assertFalse(page.save_button.isEnabled())

    def test_second_language_result_is_labelled(self) -> None:
        window = self.open_window()
        page = window.translate_page
        page.input.setPlainText("merhaba")
        page.show_outcome("merhaba", outcome("hello", "tr", "en"), 0.1)
        self.assertEqual(page.target_button.text(), "English")
        self.assertIn("Turkish", page.meta_label.text())
        # Görünen dil değiştirilirse ikinci dil değişir; hedef dil aynı kalır.
        page.target_button._on_picked("de")
        self.assertEqual((window.config["target_lang"], window.config["second_lang"]), ("tr", "de"))
        request = self.requests[-1]
        self.assertEqual((request.target, request.explicit), ("de", True))

    def test_new_target_is_remembered_and_retranslated(self) -> None:
        window = self.open_window()
        page = window.translate_page
        page.input.setPlainText("hello")
        page.show_outcome("hello", outcome(), 0.1)
        page.target_button._on_picked("de")
        self.assertEqual(self.saved_config()["target_lang"], "de")
        self.assertEqual(self.requests[-1].target, "de")

    def test_swap_uses_detected_language(self) -> None:
        window = self.open_window()
        page = window.translate_page
        page.input.setPlainText("hello")
        page.show_outcome("hello", outcome(), 0.1)
        page.swap_button.click()
        request = self.requests[-1]
        self.assertEqual((request.text, request.source, request.target), ("merhaba", "tr", "en"))
        self.assertEqual(window.config["target_lang"], "tr")

    def test_opening_a_record_keeps_preferences(self) -> None:
        window = self.open_window()
        window.store.add_history("guten Tag", "bonjour", "de", "fr", "google")
        window._refresh_history()
        window.translate_page.recent[0].click()
        self.assertEqual(window.translate_page.output.toPlainText(), "bonjour")
        self.assertEqual(window.translate_page.target_button.text(), "French")
        self.assertEqual(self.saved_config()["target_lang"], "tr")

    def test_late_answer_does_not_replace_opened_record(self) -> None:
        window = self.open_window()
        window.translate_page.input.setPlainText("hello")
        window.translate_page.request_translation()
        window._open_record({"id": "1", "source_text": "a", "translation": "b"})
        window._on_translated(outcome("geç kalan"), 9.0, self.requests[0])
        self.assertEqual(window.translate_page.output.toPlainText(), "b")
        self.assertTrue(window.translate_page.translate_button.isEnabled())


class RecordsTests(WindowCase):
    def test_history_search_copy_save_and_delete(self) -> None:
        window = self.open_window()
        window.store.add_history("Merhaba dünya", "Hello world", "tr", "en", "google")
        window.store.add_history("Kitaplar", "Books", "tr", "en", "google")
        window._on_history_changed()
        window.show_page("history")
        page = window.history_page
        self.assertFalse(page.copy_button.isEnabled())
        page.search.setText("DUNYA")
        self.assertEqual(page.list.count(), 1)
        page.search.clear()
        page.list.select(0)
        page.copy_button.click()
        self.assertEqual(QApplication.clipboard().text(), "Books")
        page.save_button.click()
        self.assertEqual(window.store.words[0]["word"], "Kitaplar")
        with patch.object(window, "confirm", return_value=True):
            page.delete_button.click()
        self.assertEqual([r["translation"] for r in window.store.history], ["Hello world"])

    def test_words_export_and_delete(self) -> None:
        window = self.open_window()
        window.store.add_word("merhaba", "hello", "tr", "en")
        window.words_page.set_records(window.store.words)
        path = self.temp_dir / "words.csv"
        with patch(
            "qbtranslator.ui.main_window.QFileDialog.getSaveFileName", return_value=(str(path), "")
        ):
            window._export_words()
        self.assertIn("merhaba,hello,tr,en", path.read_text(encoding="utf-8-sig"))
        window.words_page.list.select(0)
        with patch.object(window, "confirm", return_value=True):
            window.words_page.delete_button.click()
        self.assertEqual(window.store.words, [])

    def test_large_history_opens_quickly(self) -> None:
        window = self.open_window()
        window.store.history = [
            {"id": str(i), "ts": "", "source_text": f"kaynak {i}", "translation": f"çeviri {i}"}
            for i in range(5000)
        ]
        window._refresh_history()
        self.assertEqual(window.history_page.list.count(), 5000)
        window.history_page.search.setText("kaynak 4999")
        self.assertEqual(window.history_page.list.count(), 1)


class ClipboardAndOcrTests(WindowCase):
    config = {"clipboard_monitor": True, "ocr_enabled": True}

    def _copy(self, text: str) -> None:
        self.window.popups._on_clipboard_text(text)
        self.app.processEvents()

    def test_monitor_filters_short_text_and_links(self) -> None:
        window = self.open_window()
        self.assertTrue(window.popups.watcher.is_alive())
        for text in ("x", "https://example.com", "Translate this."):
            self._copy(text)
        self.assertEqual([request.text for request in self.requests], ["Translate this."])
        window._change_settings({"clipboard_monitor": False})
        self.assertFalse(window.popups.watcher.is_alive())

    def test_private_text_is_not_sent_without_approval(self) -> None:
        window = self.open_window()
        self._copy(CARD)
        popup = window.popups.popup
        self.assertEqual(self.requests, [])
        self.assertNotIn("4111", popup.source_label.text())
        self.assertIn("card number", popup.result_label.text())
        self.assertIn("translate.googleapis.com", popup.result_label.text())

        popup.confirm_button.click()
        request = self.requests[0]
        self.assertEqual((request.text, request.remember), (CARD, False))
        window._on_translated(outcome(CARD), 0.1, request)
        self.assertEqual(window.store.history, [])
        # Aynı balonda dil değiştirmek de gizliliği korur.
        popup.target_button._on_picked("de")
        self.assertFalse(self.requests[-1].remember)

    def test_private_text_goes_to_local_engine_without_question(self) -> None:
        self.write_config(clipboard_monitor=True, engine="llm")
        self.open_window()
        self._copy(CARD)
        self.assertEqual(len(self.requests), 1)

    def test_backup_engines_make_local_engine_ask(self) -> None:
        self.write_config(clipboard_monitor=True, engine="llm", backup_engines=True)
        self.open_window()
        self._copy(CARD)
        self.assertEqual(self.requests, [])

    def test_empty_selection_is_reported_next_to_cursor(self) -> None:
        window = self.open_window()
        window.popups._on_captured("")
        self.assertIn("Select some text", window.popups.popup.result_label.text())
        self.assertTrue(window.popups.popup.copy_button.isHidden())

    def test_ocr_result_is_translated_in_the_same_popup(self) -> None:
        window = self.open_window()
        with patch.object(window.pool, "start") as start:
            window.popups._on_region(QImage(40, 20, QImage.Format_RGB32))
        start.assert_called_once()
        popup = window.popups.popup
        window.popups._on_recognized(" Exit ", "")
        self.assertIs(window.popups.popup, popup)
        self.assertEqual(self.requests[0].text, "Exit")

    def test_closing_the_popup_cancels_ocr(self) -> None:
        window = self.open_window()
        with patch.object(window.pool, "start"):
            window.popups._on_region(QImage(40, 20, QImage.Format_RGB32))
        window.popups.popup.close()
        window.popups._on_recognized("Exit", "")
        self.assertEqual(self.requests, [])
        self.assertIsNone(window.popups.popup)

    def test_ocr_disabled_does_nothing(self) -> None:
        self.write_config(ocr_enabled=False)
        window = self.open_window()
        window.popups.select_region()
        self.assertFalse(window.popups._ocr_busy)


class FirstRunAndUpdateTests(WindowCase):
    def _new_user(self):
        (self.temp_dir / "config.json").unlink()
        return self.open_window()

    def test_nothing_happens_before_first_run_answer(self) -> None:
        window = self._new_user()
        with patch.object(window.pool, "start") as start:
            window._check_updates_daily()
        start.assert_not_called()
        self.assertFalse(window.config["autostart"])
        self.assertFalse((self.temp_dir / "config.json").exists())

    def test_first_run_applies_choices_once(self) -> None:
        window = self._new_user()

        def answer(dialog) -> int:
            dialog.target.set_code("de")
            dialog.updates.setChecked(True)
            return QDialog.Accepted

        with patch("qbtranslator.ui.first_run.FirstRunDialog.exec", answer), patch.object(
            window.pool, "start"
        ) as start:
            window.offer_first_run()
        self.assertEqual(self.saved_config()["target_lang"], "de")
        self.assertEqual(self.saved_config()["update_check"], "on")
        start.assert_called_once()
        self.assertFalse(window.store.is_new)

    def test_closing_first_run_keeps_defaults(self) -> None:
        window = self._new_user()
        with patch("qbtranslator.ui.first_run.FirstRunDialog.exec", return_value=QDialog.Rejected):
            window.offer_first_run()
        saved = json.loads((self.temp_dir / "config.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["autostart"], saved["update_check"]), (False, "off"))

    def test_existing_user_is_asked_once(self) -> None:
        self.write_config(update_check="ask")
        window = self.open_window()
        window.offer_first_run()
        self.assertFalse(window.banner.isHidden())
        window.banner.dismiss_button.click()
        self.assertEqual(self.saved_config()["update_check"], "off")
        window.offer_first_run()
        self.assertTrue(window.banner.isHidden())

    def test_new_release_banner(self) -> None:
        self.write_config(update_check="on")
        window = self.open_window()
        release = Release("9.0.0", "https://github.com/x")
        window._on_update_checked(release, "", False)
        self.assertIn("9.0.0", window.banner.label.text())
        with patch("qbtranslator.ui.main_window.open_url") as open_url:
            window.banner.accept_button.click()
        open_url.assert_called_once_with("https://github.com/x")
        window._on_update_checked(release, "", False)
        window.banner.dismiss_button.click()
        window._on_update_checked(release, "", False)
        self.assertTrue(window.banner.isHidden())
        # Aynı gün ikinci kez kendiliğinden denetlenmez.
        with patch.object(window.pool, "start") as start:
            window._check_updates_daily()
        start.assert_not_called()

    def test_failed_check_is_silent_unless_requested(self) -> None:
        window = self.open_window()
        window._on_update_checked(None, "ağ yok", False)
        self.assertTrue(window.settings_page.update_status.isHidden())
        window._on_update_checked(None, "ağ yok", True)
        self.assertIn("ağ yok", window.settings_page.update_status.text())


class NavigationTests(WindowCase):
    def test_interface_languages(self) -> None:
        window = self.open_window()
        self.assertEqual([window._nav.button(i).text() for i in range(3)], ["Translate", "History", "Words"])
        self.close_window()
        self.write_config(ui_language="tr")
        window = self.open_window()
        self.assertEqual(window.translate_page.translate_button.text(), "Çevir")

    def test_every_interactive_control_has_a_name(self) -> None:
        window = self.open_window()
        page = window.settings_page
        for box in page.findChildren(QCheckBox):
            self.assertTrue(box.accessibleName())
        self.assertTrue(window._nav.button(3).accessibleName())
        self.assertTrue(window.translate_page.swap_button.accessibleName())

    def test_texts_fit_in_the_smallest_window(self) -> None:
        for language in ("tr", "en"):
            self.close_window()
            self.write_config(ui_language=language)
            window = self.open_window()
            window.resize(window.minimumSize())
            window.show()
            self.app.processEvents()
            self.assertEqual(window.size(), window.minimumSize(), language)
            page = window.translate_page
            for button in (page.copy_button, page.speak_button, page.save_button):
                area = QRect(button.mapTo(window, button.rect().topLeft()), button.size())
                self.assertTrue(window.rect().contains(area))
                self.assertGreaterEqual(button.width(), button.sizeHint().width())
            window.hide()

    def test_hidden_window_does_not_flash_child_widgets(self) -> None:
        window = self.open_window()
        shown = [w for w in QApplication.topLevelWidgets() if w.isVisible() and w is not window]
        self.assertEqual([type(w).__name__ for w in shown], [])
        self.assertFalse(window.testAttribute(Qt.WA_WState_Visible))


if __name__ == "__main__":
    unittest.main()
