"""Güvenlik düzeltmeleri için regresyon testleri."""

from __future__ import annotations

import csv
import http.server
import json
import os
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtWidgets import QApplication, QTextEdit

from qbtranslator import i18n
from qbtranslator.core import ocr, powershell, secretbox, storage, translator, win32util
from qbtranslator.core.textutil import csv_safe, plain_tooltip
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.ui.popup import TranslationPopup
from qbtranslator.ui.study_dialog import StudyDialog

UNC_IMAGE = 'metin <img src="file://sunucu.example/paylasim/a.png">'


class _Server:
    """Verilen yanıtı döndüren ve gelen istekleri kaydeden yerel sunucu."""

    def __init__(self, status: int = 200, body: bytes = b"{}", location: str = "") -> None:
        self.requests: list[tuple[str, str | None]] = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def _reply(self) -> None:
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.requests.append((self.command, self.headers.get("Authorization")))
                self.send_response(status)
                if location:
                    self.send_header("Location", location)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = _reply

            def log_message(self, *_args) -> None:
                return None

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def __enter__(self) -> "_Server":
        return self

    def __exit__(self, *_exc) -> None:
        self._server.shutdown()
        self._server.server_close()


class NetworkSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        i18n.set_language("tr")

    def test_api_key_is_not_forwarded_on_redirect(self) -> None:
        with _Server() as other, _Server(302, location=f"{other.url}/baska") as first:
            with self.assertRaises(translator.TranslationError):
                translator.llm_translate("a", "en", "tr", first.url, "m", "sk-gizli")
            self.assertEqual(first.requests, [("POST", "Bearer sk-gizli")])
            self.assertEqual(other.requests, [])

    def test_only_http_urls_are_opened(self) -> None:
        for url in ("file:///C:/Windows/win.ini", "ftp://example.com/a", "data:,x", "http://"):
            with self.subTest(url=url), self.assertRaises(translator.TranslationError):
                translator._http_get(url)

    def test_api_key_requires_https_on_the_internet(self) -> None:
        with patch("qbtranslator.core.translator._http_post_json") as post:
            with self.assertRaises(translator.TranslationError):
                translator.llm_translate("a", "en", "tr", "http://api.example.com/v1", "m", "sk")
            with self.assertRaises(translator.TranslationError):
                translator.libretranslate_translate("a", "en", "tr", "http://8.8.8.8", "anahtar")
        post.assert_not_called()

    def test_api_key_is_allowed_on_local_network(self) -> None:
        for endpoint in (
            "http://localhost:11434/v1",
            "http://192.168.1.20:1234/v1",
            "http://nas:5000",
            "http://sunucu.local:5000",
            "https://api.example.com/v1",
        ):
            with self.subTest(endpoint=endpoint):
                translator._check_key_transport(endpoint, "sk")

    def test_oversized_response_is_rejected(self) -> None:
        with patch.object(translator, "MAX_RESPONSE_BYTES", 100), _Server(body=b"x" * 500) as server:
            with self.assertRaises(translator.TranslationError):
                translator._http_get(server.url)

    def test_http_error_shows_server_message(self) -> None:
        body = json.dumps({"error": {"message": "model bulunamadı"}}).encode("utf-8")
        with _Server(404, body) as server:
            with self.assertRaises(translator.TranslationError) as caught:
                translator.llm_translate("a", "en", "tr", server.url, "m")
        self.assertIn("404", str(caught.exception))
        self.assertIn("model bulunamadı", str(caught.exception))

    def test_lingva_path_is_quoted(self) -> None:
        with patch(
            "qbtranslator.core.translator._http_get", return_value='{"translation": "x"}'
        ) as get:
            translator.lingva_translate("a/b", "auto", "../../x", "https://l.example")
        self.assertEqual(
            get.call_args.args[0], "https://l.example/api/v1/auto/..%2F..%2Fx/a%2Fb"
        )


class ProcessPathTests(unittest.TestCase):
    def test_powershell_uses_absolute_system_path(self) -> None:
        executable = powershell.command("exit")[0]
        self.assertTrue(os.path.isabs(executable))
        self.assertTrue(executable.lower().endswith(r"\windowspowershell\v1.0\powershell.exe"))

    def test_module_path_is_not_inherited(self) -> None:
        with patch.dict(os.environ, {"PSModulePath": r"C:\kotu"}):
            env = powershell.environment({"QB": "1"})
        self.assertNotIn("PSMODULEPATH", {key.upper() for key in env})
        self.assertEqual(env["QB"], "1")

    def test_tesseract_ignores_working_directory(self) -> None:
        folder = tempfile.mkdtemp(prefix="qb_tesseract_")
        previous = os.getcwd()
        try:
            Path(folder, "tesseract.exe").write_bytes(b"")
            os.chdir(folder)
            with patch.dict(os.environ, {"PATH": ".;;bagil"}):
                self.assertNotIn(folder.lower(), ocr._find_tesseract().lower())
            with patch.dict(os.environ, {"PATH": folder}):
                self.assertEqual(ocr._find_tesseract(), os.path.join(folder, "tesseract.exe"))
        finally:
            os.chdir(previous)
            shutil.rmtree(folder, ignore_errors=True)


class ClipboardPrivacyTests(unittest.TestCase):
    def tearDown(self) -> None:
        win32util.set_clipboard_text("")

    def test_private_marker_roundtrip(self) -> None:
        self.assertTrue(win32util.set_clipboard_text("açık metin ğüş"))
        self.assertEqual(win32util.read_clipboard(), ("açık metin ğüş", False))
        self.assertTrue(win32util.set_clipboard_text("parola", private=True))
        self.assertEqual(win32util.read_clipboard(), ("parola", True))

    def test_read_limit(self) -> None:
        win32util.set_clipboard_text("a" * 1000)
        self.assertEqual(win32util.read_clipboard(10), ("a" * 10, False))

    def test_restore_keeps_private_marker(self) -> None:
        win32util.set_clipboard_text("parola", private=True)
        with patch.object(
            win32util, "send_copy", side_effect=lambda: win32util.set_clipboard_text("seçim")
        ), patch.object(win32util, "wait_modifiers_released", return_value=True):
            self.assertEqual(win32util.capture_selected_text(True), "seçim")
        self.assertEqual(win32util.read_clipboard(), ("parola", True))

    def test_nothing_is_sent_while_modifiers_are_held(self) -> None:
        with patch.object(win32util, "send_copy") as send, patch.object(
            win32util, "wait_modifiers_released", return_value=False
        ):
            self.assertEqual(win32util.capture_selected_text(True), "")
        send.assert_not_called()

    def test_terminal_does_not_receive_ctrl_c(self) -> None:
        with patch.object(win32util, "_send_ctrl", return_value=True) as send:
            with patch.object(win32util, "foreground_is_terminal", return_value=True):
                win32util.send_copy()
            self.assertEqual(send.call_args.args[0], win32util.VK_INSERT)
            with patch.object(win32util, "foreground_is_terminal", return_value=False):
                win32util.send_copy()
            self.assertEqual(send.call_args.args[0], win32util.VK_C)


class PlainTextTests(unittest.TestCase):
    """Dış kaynaklı metin hiçbir yerde HTML olarak yorumlanmamalı."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_popup_labels_are_plain(self) -> None:
        class FakeApp:
            config = {"target_lang": "tr", "popup_autohide_seconds": 0}

            def on_popup_closed(self, _popup) -> None:
                return None

        popup = TranslationPopup(FakeApp(), UNC_IMAGE)
        try:
            popup.show_result(TranslationOutcome(UNC_IMAGE, "en", "tr", "google"))
            for label in (popup.source_label, popup.result_label, popup.status_label):
                self.assertEqual(label.textFormat(), Qt.PlainText)
        finally:
            popup.close()

    def test_study_cards_are_plain(self) -> None:
        dialog = StudyDialog(None, None, [{"word": UNC_IMAGE, "translation": UNC_IMAGE}])
        try:
            self.assertEqual(dialog.word.textFormat(), Qt.PlainText)
            self.assertEqual(dialog.translation.textFormat(), Qt.PlainText)
        finally:
            dialog.deleteLater()

    def test_tooltip_is_escaped_and_bounded(self) -> None:
        tip = plain_tooltip(UNC_IMAGE)
        self.assertNotIn("<img", tip)
        self.assertIn("&lt;img", tip)
        self.assertLess(len(plain_tooltip("a" * 50_000)), 1000)


class CsvTests(unittest.TestCase):
    def test_formula_cells_are_neutralized(self) -> None:
        for value in ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1"):
            self.assertEqual(csv_safe(value), "'" + value)
        self.assertEqual(csv_safe("kitap"), "kitap")
        self.assertEqual(csv_safe(""), "")


class LocalDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_security_"))
        self._old_data_dir = storage.DATA_DIR
        storage.DATA_DIR = self.temp_dir

    def tearDown(self) -> None:
        storage.DATA_DIR = self._old_data_dir
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _files_containing(self, text: str) -> list[str]:
        return [
            path.name
            for path in self.temp_dir.iterdir()
            if path.is_file() and text in path.read_text(encoding="utf-8")
        ]

    def test_secretbox_roundtrip(self) -> None:
        protected = secretbox.protect("sk-gizli-ğüş")
        self.assertTrue(secretbox.is_protected(protected))
        self.assertNotIn("gizli", protected)
        self.assertEqual(secretbox.unprotect(protected), "sk-gizli-ğüş")
        self.assertEqual(secretbox.protect(""), "")
        with self.assertRaises(OSError):
            secretbox.unprotect(secretbox.PREFIX + "AAAA")

    def test_plain_api_keys_are_migrated_and_encrypted(self) -> None:
        for name in ("config.json", "config.json.bak"):
            (self.temp_dir / name).write_text(
                json.dumps({"llm_api_key": "sk-duz-metin"}), encoding="utf-8"
            )
        store = storage.Store()
        self.assertEqual(store.config["llm_api_key"], "sk-duz-metin")
        self.assertEqual(self._files_containing("sk-duz-metin"), [])
        self.assertEqual(storage.Store().config["llm_api_key"], "sk-duz-metin")

    def test_unreadable_api_key_does_not_break_startup(self) -> None:
        (self.temp_dir / "config.json").write_text(
            json.dumps({"llm_api_key": "dpapi:AAAA", "target_lang": "de"}), encoding="utf-8"
        )
        store = storage.Store()
        self.assertEqual(store.config["llm_api_key"], "")
        self.assertEqual(store.config["target_lang"], "de")

    def test_cleared_and_deleted_records_leave_no_copy(self) -> None:
        store = storage.Store()
        store.add_history("gizli metin", "x", "tr", "en", "google")
        store.add_history("ikinci", "y", "tr", "en", "google")
        store.delete_history(store.history[1]["id"])
        self.assertEqual(self._files_containing("gizli metin"), [])
        (self.temp_dir / "history.json.corrupt").write_text("gizli metin", encoding="utf-8")
        store.clear_history()
        self.assertEqual(self._files_containing("ikinci"), [])
        self.assertEqual(self._files_containing("gizli metin"), [])

        store.add_word("gizli kelime", "x", "tr", "en")
        store.add_word("diğer", "y", "tr", "en")
        store.clear_words()
        self.assertEqual(self._files_containing("gizli kelime"), [])


class WindowSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ["QB_DISABLE_AUTOSTART"] = "1"
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        from qbtranslator.ui.main_window import MainWindow

        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_window_security_"))
        self._old_data_dir = storage.DATA_DIR
        storage.DATA_DIR = self.temp_dir
        config = {
            "ui_language": "en",
            "hotkey": "ctrl+alt+shift+f9",
            "tray_icon": False,
            "autostart": False,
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

    def test_pasted_html_becomes_plain_text(self) -> None:
        data = QMimeData()
        data.setHtml(UNC_IMAGE)
        data.setText("metin")
        QTextEdit.insertFromMimeData(self.window.input_text, data)
        self.assertNotIn("<img", self.window.input_text.toHtml())
        self.assertEqual(self.window.input_text.toPlainText(), "metin")

    def test_history_tooltips_are_escaped(self) -> None:
        self.window.store.add_history(UNC_IMAGE, UNC_IMAGE, "en", "tr", "google")
        self.window._reload_history()
        for widget in (self.window.history_list, self.window.recent_list):
            self.assertNotIn("<img", widget.item(0).toolTip())

    def test_csv_export_neutralizes_formulas(self) -> None:
        self.window.store.add_word('=HYPERLINK("http://x","tikla")', "@a", "en", "tr")
        target = self.temp_dir / "words.csv"
        with patch(
            "qbtranslator.ui.main_window.QFileDialog.getSaveFileName",
            return_value=(str(target), "CSV (*.csv)"),
        ):
            self.window._export_words_csv()
        with open(target, encoding="utf-8-sig", newline="") as handle:
            row = list(csv.reader(handle))[1]
        self.assertTrue(row[0].startswith("'="))
        self.assertTrue(row[1].startswith("'@"))


if __name__ == "__main__":
    unittest.main()
