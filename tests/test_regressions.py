"""Düzeltilen hataların geri gelmesini önleyen testler."""

from __future__ import annotations

import builtins
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QPushButton

from qbtranslator import application, i18n
from qbtranslator.core import autostart, ocr, storage, translator, win32util
from qbtranslator.core.langs import label_to_code, normalize_code
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.ui.hotkey_dialog import HotkeyCaptureDialog
from qbtranslator.ui.study_dialog import StudyDialog


def _llm_reply(content) -> str:
    return json.dumps({"choices": [{"message": {"content": content}}]})


class TranslatorRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        i18n.set_language("tr")

    def test_llm_prompt_uses_english_language_names(self) -> None:
        with patch.object(translator, "_http_post_json", return_value=_llm_reply("x")) as post:
            translator.llm_translate("a", "de", "pt-BR", "http://localhost/v1", "m")
        prompt = post.call_args.args[1]["messages"][1]["content"]
        self.assertIn("from German to Portuguese (Brazil).", prompt)

    def test_llm_reasoning_block_is_removed(self) -> None:
        reply = _llm_reply("<think>\nönce düşüneyim\n</think>\n\nMerhaba")
        with patch.object(translator, "_http_post_json", return_value=reply):
            text, _source = translator.llm_translate("Hi", "en", "tr", "http://localhost/v1", "m")
        self.assertEqual(text, "Merhaba")

    def test_fallback_result_is_not_cached(self) -> None:
        config = {"engine": "google", "backup_engines": True}
        failure = translator.TranslationError("geçici")
        with patch.object(
            translator, "google_translate", side_effect=[failure, ("asıl", "en")]
        ), patch.object(translator, "mymemory_translate", return_value=("yedek", "en")):
            first = translator.translate("yedek önbellek testi", "auto", "tr", config)
            second = translator.translate("yedek önbellek testi", "auto", "tr", config)
        self.assertEqual((first.engine, second.engine), ("mymemory", "google"))

    def test_google_chunks_keep_paragraph_breaks(self) -> None:
        text = "\n\n".join(f"Paragraf {index}. " + "kelime " * 150 for index in range(4)).strip()
        with patch.object(
            translator, "_google_once", side_effect=lambda chunk, *_: (chunk.strip(), "tr")
        ):
            translated, _detected = translator.google_translate(text, "auto", "en")
        self.assertEqual(translated, text)

    def test_lone_surrogate_and_long_text(self) -> None:
        with patch.object(translator, "_http_post_json", return_value=_llm_reply("x")) as post:
            translator.translate("kesik \ud83d", "en", "tr", {"engine": "llm", "llm_model": "m",
                                 "llm_endpoint": "http://localhost/v1"})
        json.dumps(post.call_args.args[1], ensure_ascii=False).encode("utf-8")
        with self.assertRaises(translator.TranslationError):
            translator.translate("a" * (translator.MAX_TEXT_CHARS + 1), "en", "tr", {})

    def test_parallel_google_requests_do_not_wait_for_each_other(self) -> None:
        barrier = threading.Barrier(2, timeout=3)
        errors: list[Exception] = []

        class Response:
            status = 200
            will_close = False

            def read(self, _limit: int) -> bytes:
                barrier.wait()
                return b"{}"

        class Connection:
            def __init__(self, *_args, **_kwargs) -> None:
                return None

            def request(self, *_args, **_kwargs) -> None:
                return None

            def getresponse(self) -> Response:
                return Response()

            def close(self) -> None:
                return None

        def fetch() -> None:
            try:
                translator._http_get_google("https://ornek.example/a?q=1")
            except Exception as error:
                errors.append(error)

        with patch("http.client.HTTPSConnection", Connection), patch.object(
            translator, "_proxy_configured", return_value=False
        ), patch.dict(translator._idle_connections, clear=True):
            threads = [threading.Thread(target=fetch) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(5)
        self.assertEqual(errors, [])

    def test_stale_idle_connection_is_replaced_once(self) -> None:
        opened: list[int] = []

        class Stale:
            def request(self, *_args, **_kwargs) -> None:
                raise ConnectionResetError("kapalı")

            def close(self) -> None:
                return None

        class Broken(Stale):
            def __init__(self, *_args, **_kwargs) -> None:
                opened.append(1)

        with patch("http.client.HTTPSConnection", Broken), patch.object(
            translator, "_proxy_configured", return_value=False
        ), patch.dict(translator._idle_connections, {"h": [Stale()]}, clear=True):
            with self.assertRaises(ConnectionResetError):
                translator._http_get_google("https://h/a")
        self.assertEqual(len(opened), 1)


class LanguageRegressionTests(unittest.TestCase):
    def test_detected_codes_are_normalized(self) -> None:
        expected = {"iw": "he", "en-GB": "en", "zh": "zh-CN", "zh-Hant": "zh-TW", "pt-BR": "pt-BR",
                    "auto": "auto", "": "", "xx": "xx"}
        for code, result in expected.items():
            self.assertEqual(normalize_code(code), result, code)

    def test_typed_language_names_are_understood(self) -> None:
        for typed in ("german", "Almanca", "almanca", "DE"):
            self.assertEqual(label_to_code(typed, "tr"), "de", typed)
        self.assertEqual(label_to_code("zzz", "tr"), "tr")
        self.assertEqual(label_to_code("x (../../y)", "tr"), "tr")


class HotkeyRegressionTests(unittest.TestCase):
    def test_shortcuts_that_break_typing_or_copying_are_rejected(self) -> None:
        for spec in ("shift+a", "shift+1", "shift+insert", "ctrl+c", "ctrl+insert"):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                win32util.parse_hotkey(spec)
        for spec in ("shift+f5", "ctrl+shift+c", "ctrl+alt+c"):
            win32util.parse_hotkey(spec)

    def test_errors_follow_interface_language(self) -> None:
        i18n.set_language("en")
        try:
            with self.assertRaises(ValueError) as caught:
                win32util.parse_hotkey("ctrl+bozuk")
            self.assertEqual(str(caught.exception), "Unknown key: bozuk")
        finally:
            i18n.set_language("tr")


class StorageRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_regression_"))
        self._old_data_dir = storage.DATA_DIR
        storage.DATA_DIR = self.temp_dir

    def tearDown(self) -> None:
        storage.DATA_DIR = self._old_data_dir
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _locked_open(self, failures: int):
        real_open = builtins.open
        remaining = [failures]

        def fake_open(file, *args, **kwargs):
            if str(file).endswith("history.json") and "w" not in str(args) and remaining[0]:
                remaining[0] -= 1
                raise PermissionError(13, "kilitli")
            return real_open(file, *args, **kwargs)

        return patch("builtins.open", side_effect=fake_open)

    def test_temporarily_locked_history_is_not_lost(self) -> None:
        storage.Store().add_history("değerli", "kayıt", "tr", "en", "google")
        with patch.object(storage, "READ_RETRY_DELAY", 0), self._locked_open(2):
            store = storage.Store()
        self.assertEqual(len(store.history), 1)
        self.assertFalse((self.temp_dir / "history.json.corrupt").exists())

    def test_permanently_locked_history_is_kept_aside(self) -> None:
        storage.Store().add_history("değerli", "kayıt", "tr", "en", "google")
        with patch.object(storage, "READ_RETRY_DELAY", 0), self._locked_open(99):
            store = storage.Store()
        store.add_history("yeni", "x", "tr", "en", "google")
        store.add_history("daha yeni", "y", "tr", "en", "google")
        kept = (self.temp_dir / "history.json.unreadable").read_text(encoding="utf-8")
        self.assertIn("değerli", kept)

    def test_lone_surrogate_does_not_block_saving(self) -> None:
        store = storage.Store()
        store.add_history("kesik \ud83d", "x", "tr", "en", "google")
        store.add_history("sonraki", "y", "tr", "en", "google")
        self.assertEqual(len(storage.Store().history), 2)

    def test_lower_limit_removes_old_records(self) -> None:
        store = storage.Store()
        for index in range(5):
            store.add_history(f"m{index}", "x", "tr", "en", "google")
        store.config["history_limit"] = 2
        self.assertTrue(store.trim_history())
        self.assertFalse(store.trim_history())
        self.assertEqual([item["source_text"] for item in storage.Store().history], ["m4", "m3"])

    def test_unusable_engine_and_target_fall_back(self) -> None:
        (self.temp_dir / "config.json").write_text(
            json.dumps({"engine": "yok", "target_lang": "auto"}), encoding="utf-8"
        )
        config = storage.Store().config
        self.assertEqual((config["engine"], config["target_lang"]), ("google", "tr"))


class PlatformRegressionTests(unittest.TestCase):
    def test_autostart_without_run_script_uses_module(self) -> None:
        with patch.object(autostart, "_launch_script", return_value=Path(r"C:\yok\run.py")):
            command = autostart.command_line()
        self.assertTrue(command.endswith(" -m qbtranslator --background"))

    def test_window_lookup_requires_matching_class(self) -> None:
        with patch.object(win32util, "find_window_by_title", return_value=0) as find:
            win32util.close_window_by_title("QBTranslator")
            win32util.activate_window_by_title("QBTranslator")
        for call in find.call_args_list:
            self.assertEqual(call.kwargs["class_prefix"], "Qt")

    def test_no_message_box_when_existing_window_was_activated(self) -> None:
        with patch("qbtranslator.core.tray.notify_existing_instance", return_value=False), patch(
            "qbtranslator.core.win32util.activate_window_by_title", return_value=True
        ), patch.object(application, "_message_box") as box:
            application._notify_existing(background=False)
        box.assert_not_called()

    def test_ocr_retries_each_color_mode_once(self) -> None:
        modes: list[str] = []

        def preprocess(_source, _target, mode, _scale) -> str:
            modes.append(mode)
            return "invert" if mode == "auto" else mode

        with patch.object(ocr, "capture_region_to_png", return_value=""), patch.object(
            ocr, "ocr_image_file", return_value=("", "")
        ), patch.object(ocr, "preprocess_image", side_effect=preprocess), patch.object(
            ocr, "_tesseract_fallback", return_value=("", "")
        ), patch.object(ocr.time, "sleep"):
            ocr.recognize_region(0, 0, 100, 50)
        self.assertEqual(modes, ["auto", "normal"])


class DialogRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_buttons_do_not_steal_card_shortcuts(self) -> None:
        dialog = StudyDialog(None, None, [{"word": "a", "translation": "b"}])
        try:
            for button in dialog.findChildren(QPushButton):
                self.assertEqual(button.focusPolicy(), Qt.NoFocus)
        finally:
            dialog.deleteLater()

    def test_enter_accepts_captured_shortcut(self) -> None:
        dialog = HotkeyCaptureDialog(None)
        try:
            enter = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)
            dialog.keyPressEvent(enter)
            self.assertEqual(dialog.result(), 0)
            dialog.keyPressEvent(
                QKeyEvent(QEvent.KeyPress, Qt.Key_T, Qt.ControlModifier | Qt.AltModifier)
            )
            dialog.keyPressEvent(enter)
            self.assertEqual(dialog.result(), 1)
            self.assertEqual(dialog.spec, "ctrl+alt+t")
        finally:
            dialog.deleteLater()


class WindowRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["QB_DISABLE_AUTOSTART"] = "1"
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from qbtranslator.ui.main_window import MainWindow

        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_window_regression_"))
        self._old_data_dir = storage.DATA_DIR
        storage.DATA_DIR = self.temp_dir
        config = {
            "ui_language": "en",
            "hotkey": "ctrl+alt+shift+f9",
            "ocr_hotkey": "ctrl+alt+shift+f8",
            "ocr_enabled": True,
            "target_lang": "tr",
            "tray_icon": False,
            "autostart": False,
            "popup_autohide_seconds": 0,
        }
        (self.temp_dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
        self.window = MainWindow()

    def tearDown(self) -> None:
        self.window._force_quit = True
        self.window._shutdown()
        self.window.deleteLater()
        self.app.processEvents()
        storage.DATA_DIR = self._old_data_dir
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        i18n.set_language("tr")

    def test_negative_window_position_is_restored(self) -> None:
        window = self.window
        window.setGeometry(-40, 60, 1000, 700)
        window._save_geometry()
        self.assertEqual(window.config["window_geometry"], "1000x700-40+60")
        for saved in ("1000x700-40+60", "1000x700+-40+60"):
            window.setGeometry(200, 200, 1100, 750)
            window.config["window_geometry"] = saved
            window._restore_geometry()
            self.assertEqual((window.geometry().x(), window.geometry().y()), (-40, 60), saved)

    def test_closing_ocr_overlay_releases_ocr(self) -> None:
        self.window._on_ocr_hotkey()
        self.assertTrue(self.window._ocr_active)
        self.window._ocr_selector.close()
        self.assertFalse(self.window._ocr_active)

    def test_popup_swap_keeps_default_target(self) -> None:
        with patch.object(self.window, "_queue_translate") as queue:
            self.window._popup_translate("hello")
            self.window.popup.show_result(TranslationOutcome("merhaba", "en", "tr", "google"))
            self.window.popup._on_swap()
        self.assertEqual(queue.call_args.args[:3], ("merhaba", "tr", "en"))
        self.assertEqual(self.window.config["target_lang"], "tr")

    def test_long_translation_can_be_scrolled(self) -> None:
        with patch.object(self.window, "_queue_translate"):
            self.window._popup_translate("x")
        popup = self.window.popup
        popup.show_result(TranslationOutcome("uzun cümle devam ediyor. " * 120, "en", "tr", "google"))
        self.app.processEvents()
        self.assertGreater(popup.result_label.height(), popup.result_scroll.height())
        self.assertGreater(popup.result_scroll.verticalScrollBar().maximum(), 0)

    def test_unknown_target_text_is_reverted(self) -> None:
        combo = self.window.target_combo
        combo.setCurrentText("german")
        self.window._on_main_target_changed()
        self.assertEqual(combo.currentText(), "German (de)")
        self.assertEqual(self.window.config["target_lang"], "de")
        combo.setCurrentText("zzz")
        self.window._on_main_target_changed()
        self.assertEqual(combo.currentText(), "German (de)")

    def test_other_settings_apply_when_hotkey_is_taken(self) -> None:
        window = self.window
        window.settings_monitor.setChecked(True)
        window.settings_hotkey.setText("ctrl+alt+shift+f7")
        real_start = window.hotkey.start
        attempts: list[int] = []

        def start(*args, **kwargs) -> bool:
            attempts.append(1)
            return False if len(attempts) == 1 else real_start(*args, **kwargs)

        with patch.object(window.hotkey, "start", side_effect=start):
            window._save_general_settings()
        self.assertEqual(window.config["hotkey"], "ctrl+alt+shift+f9")
        self.assertTrue(window.config["clipboard_monitor"])
        self.assertTrue(window.clipboard.is_alive())

    def test_clipboard_is_ignored_while_capturing(self) -> None:
        window = self.window
        window.config["clipboard_monitor"] = True
        window._suppress_clipboard_until = 0
        received: list[str] = []
        window.clipboard_bridge.text.disconnect()
        window.clipboard_bridge.text.connect(received.append)
        window._capturing = True
        window._on_clipboard_text("yakalanan metin")
        window._capturing = False
        window._on_clipboard_text("kopyalanan metin")
        self.assertEqual(received, ["kopyalanan metin"])

    def test_hidden_history_list_is_refreshed_lazily(self) -> None:
        window = self.window
        with patch.object(window, "_reload_history", wraps=window._reload_history) as reload:
            window._on_task_finished(
                TranslationOutcome("selam", "en", "tr", "google"), 0.1, ("popup", 0, "hi", "auto", "tr")
            )
            reload.assert_not_called()
            self.assertEqual(window.recent_list.count(), 1)
            window._set_page(1)
        self.assertEqual(window.history_list.count(), 1)
        self.assertIn("selam", window.history_list.item(0).text())

    def test_running_task_is_reported(self) -> None:
        release = threading.Event()
        with patch("qbtranslator.ui.main_window.translate", side_effect=lambda *_: release.wait(5)):
            self.window._queue_translate("a", "en", "tr", ("popup", 0, "a", "en", "tr"))
            deadline = time.time() + 2
            while not self.window.has_running_tasks() and time.time() < deadline:
                time.sleep(0.01)
            self.assertTrue(self.window.has_running_tasks())
            release.set()
            self.window.thread_pool.waitForDone(2000)
        self.assertFalse(self.window.has_running_tasks())


if __name__ == "__main__":
    unittest.main()
