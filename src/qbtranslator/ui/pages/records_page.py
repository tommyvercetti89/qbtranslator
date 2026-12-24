"""Geçmiş ve kelimeler sayfaları."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from qbtranslator.i18n import t
from qbtranslator.ui.record_list import RecordList
from qbtranslator.ui.widgets import plain_label


class RecordsPage(QWidget):
    """Arama, liste ve seçili kayda uygulanan düğmeler. Sinyaller kaydı taşır."""

    open_requested = Signal(object)
    copy_requested = Signal(str)
    speak_requested = Signal(str)
    save_requested = Signal(object)
    delete_requested = Signal(object)
    clear_requested = Signal()
    export_requested = Signal()
    study_requested = Signal()

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.setObjectName("SourcePane")
        self.setAttribute(Qt.WA_StyledBackground, True)
        history = kind == "history"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 18)
        layout.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        header.addWidget(plain_label(t(f"{kind}.title"), "Title"))
        header.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("common.search"))
        self.search.setAccessibleName(t("common.search"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        header.addWidget(self.search)
        layout.addLayout(header)

        self.list = RecordList(
            "source_text" if history else "word",
            "ts" if history else "created",
            t(f"{kind}.title"),
            t(f"{kind}.empty"),
            t(f"{kind}.no_match"),
        )
        self.search.textChanged.connect(self.list.search)
        layout.addWidget(self.list, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.open_button = self._action(actions, "common.open", self._open, "Primary")
        self.copy_button = self._action(actions, "common.copy", self._copy)
        self.speak_button = self._action(actions, "common.read", self._speak)
        self.save_button = self._action(actions, "history.save_word", self._save)
        if not history:
            # setVisible(True) henüz sayfaya eklenmemiş düğmeyi ayrı pencere olarak açar.
            self.save_button.hide()
        self.delete_button = self._action(actions, "common.delete", self._delete)
        actions.addStretch(1)
        if not history:
            for key, signal in (
                ("words.study", self.study_requested),
                ("words.export", self.export_requested),
            ):
                button = QPushButton(t(key))
                button.clicked.connect(lambda _checked=False, s=signal: s.emit())
                actions.addWidget(button)
        clear = QPushButton(t("common.clear_all"))
        clear.setObjectName("Danger")
        clear.clicked.connect(lambda: self.clear_requested.emit())
        actions.addWidget(clear)
        layout.addLayout(actions)

        self.list.view.doubleClicked.connect(lambda _index: self._open())
        self.list.view.selectionModel().currentChanged.connect(lambda *_: self._sync())
        self.list.model.modelReset.connect(self._sync)
        for key, action in ((QKeySequence.Delete, self._delete), (QKeySequence.Copy, self._copy)):
            QShortcut(key, self.list.view, activated=action, context=Qt.WidgetShortcut)
        QShortcut(QKeySequence.Find, self, activated=self.search.setFocus)
        self._sync()

    @staticmethod
    def _action(layout: QHBoxLayout, key: str, callback, style: str = "") -> QPushButton:
        button = QPushButton(t(key))
        button.setObjectName(style)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _sync(self) -> None:
        enabled = self.list.current() is not None
        for button in (
            self.open_button, self.copy_button, self.speak_button, self.save_button, self.delete_button
        ):
            button.setEnabled(enabled)

    def set_records(self, records: list[dict]) -> None:
        self.list.set_records(records)

    def _with_current(self, action) -> None:
        record = self.list.current()
        if record is not None:
            action(record)

    def _open(self) -> None:
        self._with_current(self.open_requested.emit)

    def _copy(self) -> None:
        self._with_current(lambda record: self.copy_requested.emit(record.get("translation", "")))

    def _speak(self) -> None:
        self._with_current(lambda record: self.speak_requested.emit(record.get("translation", "")))

    def _save(self) -> None:
        self._with_current(self.save_requested.emit)

    def _delete(self) -> None:
        self._with_current(self.delete_requested.emit)
