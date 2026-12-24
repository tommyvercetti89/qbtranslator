"""Çeviri sayfası: solda kaynak, sağda turkuaz zeminde çeviri, altta son çeviriler."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.langs import language_name
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.i18n import get_language, t
from qbtranslator.ui.language_picker import LanguageButton
from qbtranslator.ui.record_list import one_line
from qbtranslator.ui.widgets import IconButton, plain_label, separator, set_state

RECENT_COUNT = 3
LONG_TEXT = 350


class RecentItem(QPushButton):
    """Son çevirilerden biri: üstte kaynak, altta çeviri."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Recent")
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.record: dict | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(1)
        self.source = plain_label()
        self.translation = plain_label(name="Strong")
        set_state(self.translation, "tone", "ok")
        for label in (self.source, self.translation):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            layout.addWidget(label)

    def set_record(self, record: dict) -> None:
        self.record = record
        self._fit()
        self.setAccessibleName(f"{self._text('source_text')}: {self._text('translation')}")

    def _text(self, key: str) -> str:
        return one_line((self.record or {}).get(key, ""), 120)

    def _fit(self) -> None:
        width = max(40, self.width() - 26)
        for label, key in ((self.source, "source_text"), (self.translation, "translation")):
            label.setText(label.fontMetrics().elidedText(self._text(key), Qt.ElideRight, width))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()


class TranslatePage(QWidget):
    # metin, kaynak, hedef, hedefi kullanıcı şimdi mi seçti
    translate_requested = Signal(str, str, str, bool)
    copy_requested = Signal(str)
    speak_requested = Signal(str)
    save_requested = Signal(str, object)
    source_changed = Signal(str)
    target_changed = Signal(str)
    record_opened = Signal(object)
    history_requested = Signal()
    message = Signal(str, bool)

    def __init__(self, source: str, target: str) -> None:
        super().__init__()
        self.outcome: TranslationOutcome | None = None
        self._outcome_text = ""
        self._busy = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        panes = QHBoxLayout()
        panes.setSpacing(0)
        panes.addWidget(self._build_source(source), 1)
        panes.addWidget(self._build_target(target), 1)
        layout.addLayout(panes, 1)
        layout.addWidget(separator())
        layout.addWidget(self._build_recent())
        self._sync_actions()

    # ------------------------------------------------------------------
    def _pane(self, name: str) -> tuple[QWidget, QVBoxLayout]:
        pane = QWidget()
        pane.setObjectName(name)
        pane.setAttribute(Qt.WA_StyledBackground, True)
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(26, 14, 22, 18)
        layout.setSpacing(12)
        return pane, layout

    def _build_source(self, source: str) -> QWidget:
        pane, layout = self._pane("SourcePane")
        top = QHBoxLayout()
        self.source_button = LanguageButton(
            t("common.source_language"), source, ((t("language.auto"), "auto"),), "Flat"
        )
        self.source_button.code_changed.connect(self.source_changed)
        # Düğmenin iç boşluğu kadar sola; yazılar aynı hizada başlar.
        top.addSpacing(-12)
        top.addWidget(self.source_button)
        top.addStretch(1)
        self.swap_button = IconButton("swap", t("common.swap_languages"))
        self.swap_button.clicked.connect(self._swap)
        top.addWidget(self.swap_button)
        layout.addLayout(top)

        self.input = QPlainTextEdit()
        self.input.setObjectName("SourceText")
        self.input.setPlaceholderText(t("translate.placeholder"))
        self.input.setAccessibleName(t("common.source"))
        self.input.setTabChangesFocus(True)
        self.input.textChanged.connect(self._on_input_changed)
        layout.addWidget(self.input, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.translate_button = QPushButton(t("common.translate"))
        self.translate_button.setObjectName("Primary")
        self.translate_button.setToolTip("Ctrl+Enter")
        self.translate_button.clicked.connect(lambda: self.request_translation())
        actions.addWidget(self.translate_button)
        for key, callback in (("common.paste", self._paste), ("common.clear", self.input.clear)):
            button = QPushButton(t(key))
            button.setObjectName("Flat")
            button.clicked.connect(callback)
            actions.addWidget(button)
        actions.addStretch(1)
        self.count_label = plain_label(name="Soft")
        actions.addWidget(self.count_label)
        layout.addLayout(actions)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):
            QShortcut(QKeySequence(keys), self.input, activated=lambda: self.request_translation())
        self._on_input_changed()
        return pane

    def _build_target(self, target: str) -> QWidget:
        pane, layout = self._pane("TargetPane")
        top = QHBoxLayout()
        self.target_button = LanguageButton(
            t("common.target_language"), target, style="Plain", on_target=True
        )
        self.target_button.code_changed.connect(self._on_target_changed)
        top.addSpacing(-12)
        top.addWidget(self.target_button)
        top.addStretch(1)
        layout.addLayout(top)

        self.output = QPlainTextEdit()
        self.output.setObjectName("TargetText")
        self.output.setReadOnly(True)
        self.output.setAccessibleName(t("nav.translate"))
        self.output.setTabChangesFocus(True)
        layout.addWidget(self.output, 1)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.copy_button = QPushButton(t("common.copy"))
        self.copy_button.setObjectName("Main")
        self.speak_button = QPushButton(t("common.read"))
        self.save_button = QPushButton(t("common.save"))
        self.save_button.setToolTip(t("common.save_word"))
        for button, callback in (
            (self.copy_button, lambda: self._emit_outcome(self.copy_requested)),
            (self.speak_button, lambda: self._emit_outcome(self.speak_requested)),
            (self.save_button, self._save),
        ):
            button.clicked.connect(callback)
            actions.addWidget(button)
        self.meta_label = plain_label(wrap=True)
        self.meta_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        actions.addWidget(self.meta_label, 1)
        layout.addLayout(actions)
        return pane

    def _build_recent(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(16, 6, 16, 12)
        layout.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(12, 0, 12, 0)
        header.addWidget(plain_label(t("translate.recent"), "Strong"), 1)
        everything = QPushButton(t("common.all"))
        everything.setObjectName("Link")
        everything.clicked.connect(lambda: self.history_requested.emit())
        header.addWidget(everything)
        layout.addLayout(header)
        self.recent_empty = plain_label(t("history.empty"), "Soft")
        self.recent_empty.setContentsMargins(12, 8, 12, 22)
        layout.addWidget(self.recent_empty)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        self.recent: list[RecentItem] = []
        for column in range(RECENT_COUNT):
            item = RecentItem()
            item.clicked.connect(lambda _checked=False, i=item: self.record_opened.emit(i.record))
            grid.addWidget(item, 0, column)
            grid.setColumnStretch(column, 1)
            self.recent.append(item)
        layout.addLayout(grid)
        self.set_recent([])
        return box

    # ------------------------------------------------------------------
    def request_translation(self, explicit: bool = False) -> None:
        """explicit: hedef dil az önce seçildi; ikinci dile dönülmez."""
        if self._busy:
            return
        text = self.input.toPlainText().strip()
        if not text:
            self.message.emit(t("status.empty_text"), True)
            return
        self._busy = True
        self._clear_outcome()
        self.translate_button.setEnabled(False)
        self.meta_label.setText(t("common.translating"))
        self.translate_requested.emit(text, self.source_button.code, self.target_button.code, explicit)

    def _on_target_changed(self, code: str) -> None:
        self.target_changed.emit(code)
        if self.outcome is not None:
            self.request_translation(explicit=True)

    def _finish(self) -> None:
        self._busy = False
        self.translate_button.setEnabled(True)

    def show_outcome(self, text: str, outcome: TranslationOutcome, seconds: float | None) -> None:
        """seconds None ise sonuç geçmişten açılmıştır."""
        self._finish()
        self.outcome = outcome
        self._outcome_text = text
        self._set_output(outcome.text)
        source, target = self.source_button.code, self.target_button.code
        if outcome.source_lang not in ("", "auto", source):
            self.source_button.set_code(source, detected=outcome.source_lang)
        if outcome.target_lang not in ("", target):
            self.target_button.set_code(target, actual=outcome.target_lang)
        meta = outcome.engine_label
        if seconds is not None:
            elapsed = f"{seconds:.2f}"
            if get_language() == "tr":
                elapsed = elapsed.replace(".", ",")
            meta = t("translate.meta", engine=meta, seconds=elapsed)
            if outcome.source_lang == target != outcome.target_lang:
                name = language_name(target, get_language())
                meta = t("translate.second_used", language=name) + "\n" + meta
        self.meta_label.setText(meta)
        self._sync_actions()

    def show_error(self, message: str) -> None:
        self._finish()
        self._clear_outcome()
        self._set_output(message, small=True)
        self.meta_label.setText(t("status.translation_failed"))

    def show_record(self, text: str, outcome: TranslationOutcome) -> None:
        """Kaydedilmiş bir çeviriyi gösterir. Dil seçimleri aynı kalır."""
        self._busy = False
        self.input.setPlainText(text)
        self.show_outcome(text, outcome, None)

    def set_recent(self, records: list[dict]) -> None:
        self.recent_empty.setVisible(not records)
        for index, item in enumerate(self.recent):
            visible = index < len(records)
            if visible:
                item.set_record(records[index])
            policy = item.sizePolicy()
            policy.setRetainSizeWhenHidden(bool(records))
            item.setSizePolicy(policy)
            item.setVisible(visible)

    def set_speaking(self, speaking: bool) -> None:
        self.speak_button.setText(t("common.stop") if speaking else t("common.read"))

    # ------------------------------------------------------------------
    def _set_output(self, text: str, small: bool = False) -> None:
        set_state(self.output, "long", "true" if small or len(text) > LONG_TEXT else "false")
        self.output.setPlainText(text)

    def _clear_outcome(self) -> None:
        self.outcome = None
        self._outcome_text = ""
        self.output.clear()
        self.target_button.set_code(self.target_button.code)
        self.meta_label.setText("")
        self._sync_actions()

    def _sync_actions(self) -> None:
        for button in (self.copy_button, self.speak_button, self.save_button):
            button.setEnabled(self.outcome is not None)

    def _on_input_changed(self) -> None:
        text = self.input.toPlainText()
        self.count_label.setText(t("translate.char_count", count=len(text)) if text else "")
        if hasattr(self, "output"):
            if self.output.toPlainText() and not self._busy:
                self._clear_outcome()
            self.source_button.set_code(self.source_button.code)

    def _paste(self) -> None:
        text = QApplication.clipboard().text()
        if text:
            self.input.setPlainText(text)
            self.input.setFocus()

    def _swap(self) -> None:
        """Dilleri değiştirir; çeviri varsa onu kaynak metin yapar."""
        source = self.source_button.code
        if source == "auto" and self.outcome is not None:
            source = self.outcome.source_lang
        target = self.outcome.target_lang if self.outcome is not None else self.target_button.code
        if source in ("", "auto"):
            source = "en" if target != "en" else "tr"
        if source == target:
            return
        result = self.outcome.text if self.outcome is not None else ""
        self.source_button.set_code(target)
        self.target_button.set_code(source)
        self.source_changed.emit(target)
        if result:
            self.input.setPlainText(result)
            self.request_translation()

    def _emit_outcome(self, signal) -> None:
        if self.outcome is not None:
            signal.emit(self.outcome.text)

    def _save(self) -> None:
        if self.outcome is not None:
            self.save_requested.emit(self._outcome_text, self.outcome)
