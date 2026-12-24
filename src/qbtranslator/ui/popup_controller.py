"""
Çeviri balonunun akışı: seçili metin, pano izleme ve ekrandan çeviri.

Ana pencere gizliyken de çalışır; kullanıcıya her sonucu balonda gösterir.
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer

from qbtranslator.core import ocr, sensitive
from qbtranslator.core.translator import engine_host, engine_is_local
from qbtranslator.core.win32util import ClipboardWatcher
from qbtranslator.i18n import t
from qbtranslator.ui.popup import TranslationPopup
from qbtranslator.ui.region_selector import RegionSelector
from qbtranslator.ui.tasks import CaptureTask, OCRTask, Request

OCR_TEXT_LIMIT = 5000
CLIPBOARD_TEXT_LIMIT = 5000
# Balonun ekrandan silinmesi için; yoksa ekran görüntüsünde kalır.
SCREENSHOT_DELAY_MS = 80


def stays_local(config: dict) -> bool:
    """Metin hiçbir durumda bu bilgisayardan çıkmıyor mu? (yedek motorlar dahil)"""
    if config.get("local_only"):
        return True
    return engine_is_local(config["engine"], config) and not config.get("backup_engines")


class PopupController(QObject):
    """host: ana pencere. start_translation, notify, copy_text, speak_text ve save_word sağlar."""

    def __init__(self, host) -> None:
        super().__init__(host)
        self.host = host
        self.config = host.config
        self.popup: TranslationPopup | None = None
        self.watcher = ClipboardWatcher(self._on_clipboard_text)
        self.selector: RegionSelector | None = None
        self._sequence = 0
        self._capturing = False
        self._ocr_busy = False
        self._closing = False
        self._last_clipboard = ""
        self._ignore_clipboard_until = 0.0

        bridge = host.bridge
        bridge.hotkey.connect(self.capture_selection)
        bridge.ocr_hotkey.connect(self.select_region)
        bridge.clipboard.connect(self._on_clipboard_changed)
        bridge.captured.connect(self._on_captured)
        bridge.recognized.connect(self._on_recognized)

    # ------------------------------------------------------------------
    # Balon
    # ------------------------------------------------------------------
    def _open(self, text: str) -> TranslationPopup:
        if self.popup:
            self.popup.close()
        self.popup = TranslationPopup(self, text)
        return self.popup

    def _send(self, source: str, target: str, remember: bool = True, explicit: bool = False) -> None:
        self._sequence += 1
        self.popup.request_id = self._sequence
        self.popup.remember = remember
        self.popup.show_loading()
        self.host.start_translation(
            Request(
                "popup", self._sequence, self.popup.source_text, source, target, remember, explicit
            )
        )

    def translate(self, text: str) -> None:
        self._open(text)
        self._send("auto", self.config["target_lang"])

    def show_message(self, message: str) -> None:
        self._open("").show_error(message)

    def show_outcome(self, request: Request, outcome) -> None:
        if self.popup and self.popup.request_id == request.id:
            self.popup.show_result(outcome)

    def show_failure(self, request: Request, message: str) -> None:
        if self.popup and self.popup.request_id == request.id:
            self.popup.show_error(message)

    def on_popup_target_changed(self, popup: TranslationPopup, code: str) -> None:
        if popup is not self.popup or not popup.source_text.strip():
            return
        self.host.choose_target(code, popup.result)
        self._send("auto", code, popup.remember, explicit=True)

    def swap_popup(self, popup: TranslationPopup) -> None:
        """Çeviriyi kaynak yapar. Yalnızca bu balonu etkiler; varsayılan dil değişmez."""
        if popup is not self.popup or not popup.result:
            return
        result = popup.result
        if result.source_lang in ("", "auto"):
            return
        popup.set_source(result.text, result.target_lang)
        popup.target_button.set_code(result.source_lang)
        self._send(result.target_lang, result.source_lang, popup.remember)

    def on_popup_closed(self, popup: TranslationPopup) -> None:
        if popup is self.popup:
            self.popup = None
        popup.deleteLater()

    def save_popup_word(self, popup: TranslationPopup) -> bool:
        return bool(popup.result) and self.host.save_word(popup.source_text, popup.result)

    def copy_text(self, text: str) -> None:
        self.host.copy_text(text)

    def speak_text(self, text: str) -> None:
        self.host.speak_text(text)

    # ------------------------------------------------------------------
    # Seçili metin
    # ------------------------------------------------------------------
    def capture_selection(self) -> None:
        if self._capturing or self._closing:
            return
        self._capturing = True
        self.ignore_clipboard(1.6)
        self.host.notify(t("status.selection"))
        self.host.pool.start(CaptureTask(bool(self.config["restore_clipboard"]), self.host.bridge))

    def _on_captured(self, text: str) -> None:
        self._capturing = False
        if self._closing:
            return
        self.ignore_clipboard()
        if text:
            self.translate(text)
        else:
            self.host.notify(t("status.selection_empty"), True)
            self.show_message(t("status.selection_empty"))

    # ------------------------------------------------------------------
    # Pano
    # ------------------------------------------------------------------
    def apply_clipboard_monitor(self) -> None:
        wanted = bool(self.config["clipboard_monitor"])
        if wanted and not self.watcher.is_alive():
            self.watcher = ClipboardWatcher(self._on_clipboard_text)
            self.watcher.start()
        elif not wanted and self.watcher.is_alive():
            self.watcher.stop()

    def ignore_clipboard(self, seconds: float = 0.8) -> None:
        """Uygulamanın kendi pano işlemleri çeviri başlatmasın."""
        self._ignore_clipboard_until = time.monotonic() + seconds
        self.watcher.sync()

    def _on_clipboard_text(self, text: str) -> None:
        """İzleyici thread'inde çalışır; arayüze yalnızca sinyalle dokunur."""
        if self._capturing or time.monotonic() < self._ignore_clipboard_until:
            return
        text = (text or "").strip()
        if not 2 <= len(text) <= CLIPBOARD_TEXT_LIMIT:
            return
        if text.lower().startswith(("http://", "https://")) and " " not in text:
            return
        self.host.bridge.clipboard.emit(text)

    def _on_clipboard_changed(self, text: str) -> None:
        if self._closing or not self.config["clipboard_monitor"] or text == self._last_clipboard:
            return
        self._last_clipboard = text
        kind = sensitive.detect(text) if self.config["sensitive_check"] else ""
        if not kind or stays_local(self.config):
            self.translate(text)
            return
        # Gizli veri ekranda da açık gösterilmez.
        popup = self._open(text)
        popup.set_source(text, masked=True)
        host = engine_host(self.config["engine"], self.config) or t("popup.sensitive_server")
        popup.show_confirm(
            t("popup.sensitive", kind=t(f"sensitive.{kind}"), host=host),
            lambda: self._send_private(popup),
        )

    def _send_private(self, popup: TranslationPopup) -> None:
        if popup is self.popup:
            popup.set_source(popup.source_text)
            self._send("auto", self.config["target_lang"], remember=False)

    # ------------------------------------------------------------------
    # Ekrandan çeviri
    # ------------------------------------------------------------------
    def select_region(self) -> None:
        if self._ocr_busy or self._closing or not self.config["ocr_enabled"]:
            return
        self._ocr_busy = True
        if self.popup:
            self.popup.close()
        self.host.notify(t("status.ocr_selecting"))
        QTimer.singleShot(SCREENSHOT_DELAY_MS, self, self._open_selector)

    def _open_selector(self) -> None:
        if self._closing:
            return
        self.selector = RegionSelector(self)
        self.selector.selected.connect(self._on_region)
        self.selector.cancelled.connect(self._on_region_cancelled)
        self.selector.show()

    def _on_region_cancelled(self) -> None:
        self.selector = None
        self._ocr_busy = False
        self.host.notify("")

    def _on_region(self, image) -> None:
        self.selector = None
        self.host.notify(t("status.ocr_recognizing"))
        popup = self._open("")
        popup.show_loading(t("status.ocr_recognizing"))
        popup.request_id = -1
        self.host.pool.start(OCRTask(image, self.config["ocr_language"], self.host.bridge))

    def _on_recognized(self, text: str, error: str) -> None:
        self._ocr_busy = False
        if self._closing:
            return
        # Kullanıcı beklerken balonu kapattıysa sonuçtan vazgeçmiştir.
        waiting = self.popup is not None and self.popup.request_id == -1
        text = text.strip()
        if text and not error:
            self.host.notify("")
            if waiting:
                self.popup.set_source(text[:OCR_TEXT_LIMIT])
                self._send("auto", self.config["target_lang"])
            return
        message = error or t("status.ocr_empty")
        self.host.notify(message, True)
        if waiting:
            capture = ocr.last_capture_path()
            if capture:
                message += f"\n\n{t('ocr.last_capture')}:\n{capture}"
            self.popup.show_error(message)

    # ------------------------------------------------------------------
    def stop(self) -> None:
        self._closing = True
        self.watcher.stop()
        if self.selector is not None:
            self.selector.cancel()
        if self.popup:
            self.popup.close()
