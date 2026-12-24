"""Kayıtlı kelimelerle kart çalışması."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.langs import language_name
from qbtranslator.i18n import get_language, t
from qbtranslator.ui.widgets import plain_label


class StudyDialog(QDialog):
    def __init__(self, parent, app, words: list[dict]) -> None:
        super().__init__(parent)
        self.app = app
        self.words = words
        self.index = 0
        self.revealed = False
        self.setWindowTitle(t("words.study_title"))
        # Yalnızca ana pencereyi kilitler; bu sırada açılan çeviri balonu kullanılabilir kalır.
        self.setWindowModality(Qt.WindowModal)
        self.resize(580, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 16)
        layout.setSpacing(0)
        self.counter = plain_label(name="Soft")
        self.word = plain_label(name="Title", wrap=True)
        self.translation = plain_label(name="PopupResult", wrap=True)
        for pane_name, labels in (
            ("SourcePane", (self.counter, self.word)),
            ("TargetPane", (self.translation,)),
        ):
            pane = QWidget()
            pane.setObjectName(pane_name)
            pane.setAttribute(Qt.WA_StyledBackground, True)
            box = QVBoxLayout(pane)
            box.setContentsMargins(28, 16, 28, 20)
            for label in labels:
                box.addWidget(label, 0 if label is self.counter else 1)
            layout.addWidget(pane, 1)
        hint = plain_label(t("words.study_hint"), "Soft")
        hint.setContentsMargins(28, 12, 28, 10)
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(28, 0, 28, 0)
        buttons.setSpacing(8)
        all_buttons = []
        for key, callback, style in (
            ("words.study_reveal", self._reveal, "Primary"),
            ("words.study_previous", self._previous, ""),
            ("words.study_next", self._next, ""),
            ("common.read", self._speak, ""),
            ("common.close", self.accept, "Flat"),
        ):
            button = QPushButton(t(key))
            button.setObjectName(style)
            button.clicked.connect(callback)
            buttons.addWidget(button)
            all_buttons.append(button)
        buttons.addStretch(1)
        self.reveal_button = all_buttons[0]
        layout.addLayout(buttons)

        # Odak düğmede olursa Boşluk ve ok tuşlarını düğme yutar; kart
        # kısayolları ancak odak iletişim kutusundayken çalışır.
        for button in all_buttons:
            button.setFocusPolicy(Qt.NoFocus)
            button.setAutoDefault(False)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()

        self._refresh()

    def _current(self) -> dict | None:
        return self.words[self.index] if self.words else None

    def _refresh(self) -> None:
        record = self._current()
        if not record:
            self.counter.setText("")
            self.word.setText(t("words.study_empty"))
            self.translation.setText("")
            self.reveal_button.setEnabled(False)
            return
        self.reveal_button.setEnabled(True)
        self.counter.setText(
            t(
                "words.study_counter",
                index=self.index + 1,
                count=len(self.words),
                source=language_name(record.get("source_lang", ""), get_language()),
                target=language_name(record.get("target_lang", ""), get_language()),
            )
        )
        self.word.setText(record.get("word", ""))
        self.translation.setText(
            record.get("translation", "") if self.revealed else "\u2022 \u2022 \u2022 \u2022"
        )

    def _reveal(self) -> None:
        self.revealed = not self.revealed
        self._refresh()

    def _next(self) -> None:
        if not self.words:
            return
        self.index = (self.index + 1) % len(self.words)
        self.revealed = False
        self._refresh()

    def _previous(self) -> None:
        if not self.words:
            return
        self.index = (self.index - 1) % len(self.words)
        self.revealed = False
        self._refresh()

    def _speak(self) -> None:
        record = self._current()
        if record:
            self.app.speak_text(record.get("translation", ""))

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Space:
            self._reveal()
            return
        if event.key() == Qt.Key_Right:
            self._next()
            return
        if event.key() == Qt.Key_Left:
            self._previous()
            return
        if event.key() == Qt.Key_Escape:
            self.accept()
            return
        super().keyPressEvent(event)
