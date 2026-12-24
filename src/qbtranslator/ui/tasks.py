"""Arka plan işleri. İşler Qt bileşenlerine dokunmaz; sonuç sinyalle döner."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QRunnable, Signal
from PySide6.QtGui import QImage

from qbtranslator.core import updates
from qbtranslator.core.translator import translate
from qbtranslator.core.win32util import capture_selected_text
from qbtranslator.ui.screen_capture import recognize_image


@dataclass(frozen=True)
class Request:
    """
    Bir çeviri isteği.

    remember: False ise sonuç geçmişe yazılmaz (gizli veri).
    explicit: hedef dili kullanıcı bu metin için seçti; ikinci dile dönülmez.
    """

    kind: str
    id: int
    text: str
    source: str
    target: str
    remember: bool = True
    explicit: bool = False


class Bridge(QObject):
    """Qt dışındaki thread'lerden (kısayol, pano, tepsi) ana thread'e köprü."""

    hotkey = Signal()
    ocr_hotkey = Signal()
    clipboard = Signal(str)
    show_window = Signal()
    quit = Signal()

    translated = Signal(object, float, object)
    failed = Signal(str, object)
    captured = Signal(str)
    recognized = Signal(str, str)
    speech_finished = Signal()
    update_checked = Signal(object, str, bool)


class TranslateTask(QRunnable):
    def __init__(self, request: Request, config: dict, bridge: Bridge) -> None:
        super().__init__()
        self.request = request
        self.config = config
        self.bridge = bridge

    def run(self) -> None:
        started = time.perf_counter()
        request = self.request
        try:
            config = {**self.config, "second_lang": ""} if request.explicit else self.config
            outcome = translate(request.text, request.source, request.target, config)
        except Exception as error:
            self.bridge.failed.emit(str(error), request)
            return
        self.bridge.translated.emit(outcome, time.perf_counter() - started, request)


class CaptureTask(QRunnable):
    def __init__(self, restore_clipboard: bool, bridge: Bridge) -> None:
        super().__init__()
        self.restore_clipboard = restore_clipboard
        self.bridge = bridge

    def run(self) -> None:
        self.bridge.captured.emit(capture_selected_text(self.restore_clipboard) or "")


class OCRTask(QRunnable):
    def __init__(self, image: QImage, language: str, bridge: Bridge) -> None:
        super().__init__()
        self.image = image
        self.language = language
        self.bridge = bridge

    def run(self) -> None:
        try:
            text, error = recognize_image(self.image, self.language)
        except Exception as exc:
            text, error = "", str(exc)
        self.bridge.recognized.emit(text or "", error or "")


class SpeechThread(threading.Thread):
    """Okuma dakikalarca sürebilir; çeviri havuzunda yer kaplamasın."""

    def __init__(self, engine, text: str, rate: int, bridge: Bridge) -> None:
        super().__init__(daemon=True, name="TTSWorker")
        self.engine = engine
        self.text = text
        self.rate = rate
        self.bridge = bridge

    def run(self) -> None:
        self.engine.speak(self.text, self.rate)
        try:
            self.bridge.speech_finished.emit()
        except RuntimeError:
            # Uygulama kapanırken köprü silinmiş olabilir.
            pass


class UpdateTask(QRunnable):
    """manual: kullanıcı düğmeye bastı; sonuç ne olursa olsun gösterilir."""

    def __init__(self, manual: bool, bridge: Bridge) -> None:
        super().__init__()
        self.manual = manual
        self.bridge = bridge

    def run(self) -> None:
        try:
            release, error = updates.find_update(), ""
        except Exception as exc:
            release, error = None, str(exc) or exc.__class__.__name__
        self.bridge.update_checked.emit(release, error, self.manual)
