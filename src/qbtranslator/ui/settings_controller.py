"""
Ayar değişikliklerini doğrular, kaydeder ve uygular.

Ayarlar tek tek ve anında kaydedilir. Uygulanamayan değişiklik (başka bir
uygulamanın tuttuğu kısayol gibi) eski değerine döner.
"""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, Signal

from qbtranslator.core import autostart
from qbtranslator.core.storage import DEFAULT_CONFIG, SECRET_KEYS, Store
from qbtranslator.core.win32util import GlobalHotkey, parse_hotkey
from qbtranslator.i18n import t

HOTKEY_KEYS = {"hotkey", "ocr_hotkey", "ocr_enabled"}
# Varsayılanlara dönüş bunlara dokunmaz.
KEPT_ON_RESET = {"window_geometry", "update_check", "update_last_check", "update_skipped"}


def hotkey_label(spec: str) -> str:
    """ "ctrl+alt+t" -> "Ctrl+Alt+T" """
    return "+".join(part[:1].upper() + part[1:] for part in (spec or "").split("+"))


class SettingsController(QObject):
    applied = Signal(object)
    undo_changed = Signal(bool)
    notice = Signal(str, bool)

    def __init__(self, store: Store, bridge, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.config = store.config
        self.bridge = bridge
        self.hotkey = GlobalHotkey()
        self.ocr_hotkey = GlobalHotkey()
        self.hotkey_ok = False
        self.ocr_hotkey_ok = True
        self._undo: dict | None = None

    # ------------------------------------------------------------------
    # Değişiklik
    # ------------------------------------------------------------------
    def change(self, changes: dict, undoable: bool = True) -> bool:
        """Değişikliği uygular. Reddedilir veya uygulanamazsa False döner."""
        changes = {key: value for key, value in changes.items() if self.config.get(key) != value}
        if not changes:
            return True
        problem = self._problem(changes)
        if problem:
            self.notice.emit(problem, True)
            return False

        old = {key: self.config.get(key) for key in changes}
        if not self._save(changes):
            self.config.update(old)
            self.notice.emit(t("status.settings_save_failed"), True)
            return False
        failure = self._activate(changes)
        if failure:
            self._save(old)
            self._activate(old)
            self.notice.emit(failure, True)
            return False

        if undoable:
            self._undo = old
            self.undo_changed.emit(True)
        self.applied.emit(changes)
        return True

    def undo(self) -> bool:
        changes, self._undo = self._undo, None
        self.undo_changed.emit(False)
        return bool(changes) and self.change(changes, undoable=False)

    @property
    def can_undo(self) -> bool:
        return self._undo is not None

    def reset(self) -> bool:
        return self.change(
            {key: value for key, value in DEFAULT_CONFIG.items() if key not in KEPT_ON_RESET}
        )

    def target_changes(self, code: str) -> dict:
        """Yeni hedef ikinci dille aynıysa ikisi yer değiştirir."""
        changes = {"target_lang": code}
        if code == self.config.get("second_lang"):
            changes["second_lang"] = self.config.get("target_lang", "")
        return changes

    def _save(self, changes: dict) -> bool:
        self.config.update(changes)
        # Silinen veya değişen anahtar yedek dosyada kalmasın.
        return self.store.save_config(forget=any(key in SECRET_KEYS for key in changes))

    def _problem(self, changes: dict) -> str:
        merged = {**self.config, **changes}
        if HOTKEY_KEYS & changes.keys():
            specs = [merged["hotkey"]] + ([merged["ocr_hotkey"]] if merged["ocr_enabled"] else [])
            try:
                parsed = [parse_hotkey(spec) for spec in specs]
            except ValueError as error:
                return t("status.invalid_hotkey", error=error)
            if len(parsed) == 2 and parsed[0] == parsed[1]:
                return t("settings.same_hotkey")
        if {"target_lang", "second_lang"} & changes.keys():
            if merged["target_lang"] == merged["second_lang"]:
                return t("settings.same_language")
        return ""

    def _activate(self, changes: dict) -> str:
        """Windows tarafını günceller. Başarısızsa hata metnini döndürür."""
        if "hotkey" in changes and not self._start_hotkey():
            return t("status.hotkey_failed")
        if {"ocr_hotkey", "ocr_enabled"} & changes.keys() and not self._start_ocr_hotkey():
            return t("status.ocr_hotkey_failed")
        if "autostart" in changes and not self._sync_autostart():
            return t("status.autostart_failed")
        return ""

    # ------------------------------------------------------------------
    # Kısayollar ve otomatik başlatma
    # ------------------------------------------------------------------
    def start(self) -> None:
        self.resume_hotkeys()
        if not self._sync_autostart():
            self.notice.emit(t("status.autostart_failed"), True)

    def resume_hotkeys(self) -> None:
        self._start_hotkey()
        if not self._start_ocr_hotkey():
            self.notice.emit(t("status.ocr_hotkey_failed"), True)

    def stop_hotkeys(self) -> None:
        self.hotkey.stop()
        self.ocr_hotkey.stop()

    def _start_hotkey(self) -> bool:
        self.hotkey_ok = self._register(self.hotkey, "hotkey", self.bridge.hotkey.emit)
        return self.hotkey_ok

    def _start_ocr_hotkey(self) -> bool:
        if self.config.get("ocr_enabled"):
            self.ocr_hotkey_ok = self._register(
                self.ocr_hotkey, "ocr_hotkey", self.bridge.ocr_hotkey.emit
            )
        else:
            self.ocr_hotkey.stop()
            self.ocr_hotkey_ok = True
        return self.ocr_hotkey_ok

    def _register(self, listener: GlobalHotkey, key: str, callback) -> bool:
        listener.stop()
        try:
            return bool(listener.start(self.config.get(key) or DEFAULT_CONFIG[key], callback))
        except ValueError:
            return False

    def _sync_autostart(self) -> bool:
        if os.environ.get("QB_DISABLE_AUTOSTART") == "1":
            return True
        return autostart.sync(bool(self.config.get("autostart")))
