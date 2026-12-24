"""Geçici veri klasörüyle gerçek ana pencere açan ortak test sınıfı."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from qbtranslator import i18n
from qbtranslator.application import create_application
from qbtranslator.core import storage
from qbtranslator.ui.main_window import MainWindow

os.environ["QB_DISABLE_AUTOSTART"] = "1"

BASE_CONFIG = {
    "ui_language": "en",
    "target_lang": "tr",
    "second_lang": "en",
    "hotkey": "ctrl+alt+shift+f9",
    "ocr_hotkey": "ctrl+alt+shift+f8",
    "tray_icon": False,
    "popup_autohide_seconds": 0,
    "update_check": "off",
}


class WindowCase(unittest.TestCase):
    config: dict = {}

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or create_application([])

    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="qb_window_test_"))
        self._old_data_dir = storage.DATA_DIR
        storage.DATA_DIR = self.temp_dir
        self.window: MainWindow | None = None
        self.write_config(**self.config)

    def tearDown(self) -> None:
        self.close_window()
        storage.DATA_DIR = self._old_data_dir
        shutil.rmtree(self.temp_dir, ignore_errors=True)
        i18n.set_language("tr")

    def write_config(self, **overrides) -> None:
        (self.temp_dir / "config.json").write_text(
            json.dumps({**BASE_CONFIG, **overrides}), encoding="utf-8"
        )

    def saved_config(self) -> dict:
        return json.loads((self.temp_dir / "config.json").read_text(encoding="utf-8"))

    def open_window(self) -> MainWindow:
        self.window = MainWindow()
        # Testler ağa çıkmaz; istekler yalnızca kaydedilir.
        self.requests: list = []
        self.window.start_translation = self.requests.append
        return self.window

    def close_window(self) -> None:
        if self.window is not None:
            self.window._shutdown()
            self.window.deleteLater()
            self.window = None
            self.app.processEvents()
            # processEvents ertelenmiş silmeyi işlemez; pencereler birikip testleri yavaşlatır.
            self.app.sendPostedEvents(None, QEvent.DeferredDelete)
