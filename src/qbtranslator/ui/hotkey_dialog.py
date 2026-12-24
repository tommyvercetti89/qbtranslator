"""Genel kısayol yakalama penceresi."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from qbtranslator.core.win32util import parse_hotkey
from qbtranslator.i18n import t
from qbtranslator.ui.settings_controller import hotkey_label
from qbtranslator.ui.widgets import plain_label, set_state

_SPECIAL_KEYS = {
    Qt.Key_Space: "space",
    Qt.Key_Tab: "tab",
    Qt.Key_Return: "enter",
    Qt.Key_Enter: "enter",
    Qt.Key_Backspace: "backspace",
    Qt.Key_Delete: "delete",
    Qt.Key_Insert: "insert",
    Qt.Key_Home: "home",
    Qt.Key_End: "end",
    Qt.Key_PageUp: "pageup",
    Qt.Key_PageDown: "pagedown",
    Qt.Key_Left: "left",
    Qt.Key_Up: "up",
    Qt.Key_Right: "right",
    Qt.Key_Down: "down",
}


def key_to_token(key: int) -> str | None:
    if Qt.Key_A <= key <= Qt.Key_Z:
        return chr(key).lower()
    if Qt.Key_0 <= key <= Qt.Key_9:
        return chr(key)
    if Qt.Key_F1 <= key <= Qt.Key_F12:
        return f"f{key - Qt.Key_F1 + 1}"
    return _SPECIAL_KEYS.get(key)


class HotkeyCaptureDialog(QDialog):
    def __init__(self, parent, initial: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(t("hotkey.title"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self._spec = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        layout.addWidget(plain_label(t("hotkey.instruction"), "Strong", wrap=True))

        self.value = QLineEdit()
        self.value.setReadOnly(True)
        self.value.setPlaceholderText(t("hotkey.placeholder"))
        self.value.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.value)

        self.status = plain_label(wrap=True)
        layout.addWidget(self.status)

        layout.addWidget(plain_label(t("hotkey.note"), "Soft", wrap=True))

        buttons = QHBoxLayout()
        self.clear_button = QPushButton(t("common.clear"))
        self.clear_button.clicked.connect(self._clear)
        buttons.addWidget(self.clear_button)
        self.cancel_button = QPushButton(t("common.cancel"))
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        self.save_button = QPushButton(t("common.save"))
        self.save_button.setObjectName("Primary")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.accept)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

        if initial:
            try:
                parse_hotkey(initial)
                self._set_spec(initial)
            except ValueError:
                pass

        # Odak alan bir alt öğe Boşluk, Enter ve Ctrl+A gibi tuşları kendisi işler.
        for widget in (self.value, self.clear_button, self.cancel_button, self.save_button):
            widget.setFocusPolicy(Qt.NoFocus)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()

    @property
    def spec(self) -> str:
        return self._spec

    def _show_status(self, text: str, tone: str) -> None:
        self.status.setText(text)
        set_state(self.status, "tone", tone)

    def _set_spec(self, spec: str) -> None:
        self._spec = spec
        self.value.setText(hotkey_label(spec))
        self._show_status(t("hotkey.valid"), "ok")
        self.save_button.setEnabled(True)

    def _clear(self) -> None:
        self._spec = ""
        self.value.clear()
        self._show_status(t("hotkey.waiting"), "")
        self.save_button.setEnabled(False)

    def _modifier_text(self, event: QKeyEvent) -> str:
        modifiers = event.modifiers()
        parts: list[str] = []
        if modifiers & Qt.ControlModifier:
            parts.append("ctrl")
        if modifiers & Qt.AltModifier:
            parts.append("alt")
        if modifiers & Qt.ShiftModifier:
            parts.append("shift")
        if modifiers & Qt.MetaModifier:
            parts.append("win")
        return "+".join(parts)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        plain_enter = event.key() in (Qt.Key_Return, Qt.Key_Enter) and not self._modifier_text(event)
        if plain_enter and self.save_button.isEnabled():
            self.accept()
            return
        if event.key() in {
            Qt.Key_Control,
            Qt.Key_Shift,
            Qt.Key_Alt,
            Qt.Key_Meta,
            Qt.Key_AltGr,
        }:
            self._show_status(t("hotkey.waiting"), "")
            return
        token = key_to_token(event.key())
        if not token:
            self._show_status(t("hotkey.unsupported"), "error")
            return
        modifiers = self._modifier_text(event)
        if not modifiers:
            self._show_status(t("hotkey.modifier_required"), "error")
            return
        spec = f"{modifiers}+{token}"
        try:
            parse_hotkey(spec)
        except ValueError as error:
            self._show_status(t("hotkey.invalid", error=error), "error")
            return
        self._set_spec(spec)
