"""Ayarlar sayfası. Kaydet düğmesi yoktur; her değişiklik hemen yayılır."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.appinfo import APP_VERSION, ISSUES_URL, RELEASES_URL
from qbtranslator.core.paths import DATA_DIR
from qbtranslator.core.translator import ENGINE_LABELS, engine_host, engine_is_local
from qbtranslator.i18n import t, ui_language_options
from qbtranslator.ui.language_picker import LanguageButton
from qbtranslator.ui.settings_controller import hotkey_label
from qbtranslator.ui.widgets import (
    SelectBox,
    SettingRow,
    plain_label,
    separator,
    set_state,
)

SECTIONS = ("general", "translation", "shortcuts", "ocr", "appearance", "privacy", "about")
CONTENT_WIDTH = 720

ENGINE_FIELDS = {
    "libretranslate": (
        ("libretranslate_endpoint", "settings.endpoint", False),
        ("libretranslate_api_key", "settings.api_key", True),
    ),
    "lingva": (("lingva_endpoint", "settings.endpoint", False),),
    "llm": (
        ("llm_endpoint", "settings.endpoint", False),
        ("llm_model", "settings.model", False),
        ("llm_api_key", "settings.api_key", True),
    ),
}


def display_path(path) -> str:
    """Ekran görüntüsü paylaşanların Windows kullanıcı adı görünmesin."""
    text, base = str(path), os.environ.get("LOCALAPPDATA", "")
    if base and text.lower().startswith(base.lower() + "\\"):
        return "%LOCALAPPDATA%" + text[len(base):]
    return text


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class EngineOption(QFrame):
    """Motor seçeneği: metnin nereye gittiği ve seçiliyken motorun kendi alanları."""

    def __init__(self, engine: str) -> None:
        super().__init__()
        self.engine = engine
        self.setObjectName("Option")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(4)
        self.radio = QRadioButton(t(f"engine.option.{engine}"))
        layout.addWidget(self.radio)
        self.note = plain_label(name="Soft", wrap=True)
        self.note.setContentsMargins(24, 0, 0, 0)
        layout.addWidget(self.note)
        self.fields = QWidget()
        grid = QGridLayout(self.fields)
        grid.setContentsMargins(24, 6, 0, 4)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.edits: dict[str, QLineEdit] = {}
        for row, (key, label_key, secret) in enumerate(ENGINE_FIELDS.get(engine, ())):
            edit = QLineEdit()
            edit.setAccessibleName(t(label_key))
            if secret:
                edit.setEchoMode(QLineEdit.Password)
            grid.addWidget(plain_label(t(label_key), "Soft"), row, 0)
            grid.addWidget(edit, row, 1)
            self.edits[key] = edit
        layout.addWidget(self.fields)

    def refresh(self, config: dict) -> None:
        selected = config["engine"] == self.engine
        self.radio.setChecked(selected)
        set_state(self, "on", "true" if selected else "false")
        self.fields.setVisible(selected and bool(self.edits))
        host = engine_host(self.engine, config)
        if engine_is_local(self.engine, config):
            note = t("settings.engine_local")
        elif config["local_only"]:
            note = t("settings.engine_blocked")
        elif host:
            note = t("settings.engine_host", host=host)
        else:
            note = t("settings.engine_no_host")
        self.note.setText(note)
        for key, edit in self.edits.items():
            if edit.text() != config[key]:
                edit.setText(config[key])


class SettingsPage(QWidget):
    change_requested = Signal(object)
    hotkey_requested = Signal(str)
    undo_requested = Signal()
    reset_requested = Signal()
    hide_requested = Signal()
    quit_requested = Signal()
    clear_history_requested = Signal()
    update_check_requested = Signal()

    def __init__(self, config: dict) -> None:
        super().__init__()
        self.setObjectName("SourcePane")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.config = config
        self._loading = True
        self._readers: list = []

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        side = QWidget()
        side.setFixedWidth(220)
        self._side = QVBoxLayout(side)
        self._side.setContentsMargins(16, 20, 12, 16)
        self._side.setSpacing(4)
        outer.addWidget(side)

        right = QVBoxLayout()
        right.setContentsMargins(20, 0, 0, 0)
        right.setSpacing(0)
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)
        footer = QHBoxLayout()
        footer.setContentsMargins(0, 10, 28, 12)
        footer.addWidget(plain_label(t("settings.instant"), "Soft"), 1)
        self.undo_button = QPushButton(t("settings.undo"))
        self.undo_button.setEnabled(False)
        self.undo_button.clicked.connect(lambda: self.undo_requested.emit())
        footer.addWidget(self.undo_button)
        right.addWidget(separator())
        right.addLayout(footer)
        outer.addLayout(right, 1)

        self._group = QButtonGroup(self)
        for index, section in enumerate(SECTIONS):
            button = QPushButton(t(f"settings.section.{section}"))
            button.setObjectName("Side")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, i=index: self.stack.setCurrentIndex(i))
            self._group.addButton(button, index)
            self._side.addWidget(button)
            self.stack.addWidget(self._section(section))
        self._side.addStretch(1)
        self.show_section("general")
        self.refresh()

    # ------------------------------------------------------------------
    # Yapı taşları
    # ------------------------------------------------------------------
    def _section(self, name: str) -> QScrollArea:
        page = QWidget()
        page.setObjectName("Page")
        holder = QHBoxLayout(page)
        holder.setContentsMargins(0, 20, 28, 20)
        body = QWidget()
        body.setMaximumWidth(CONTENT_WIDTH)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(plain_label(t(f"settings.section.{name}"), "Title"))
        layout.addSpacing(6)
        getattr(self, f"_build_{name}")(layout)
        layout.addStretch(1)
        holder.addWidget(body, 1)
        holder.addStretch(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Görünüm alanı sistem paletiyle boyanırsa açık temalı Windows'ta beyaz kalır.
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(page)
        page.setAutoFillBackground(False)
        return scroll

    def show_section(self, name: str) -> None:
        index = SECTIONS.index(name)
        self._group.button(index).setChecked(True)
        self.stack.setCurrentIndex(index)

    def _emit(self, key: str, value) -> None:
        if not self._loading and self.config.get(key) != value:
            self.change_requested.emit({key: value})

    def _row(self, layout: QVBoxLayout, title: str, control: QWidget, note: str = "") -> QWidget:
        row = SettingRow(title, control, note)
        layout.addWidget(row)
        layout.addWidget(separator())
        return row

    def _toggle(self, layout: QVBoxLayout, key: str, title_key: str, note_key: str = "") -> QCheckBox:
        box = QCheckBox()
        box.toggled.connect(lambda checked: self._emit(key, checked))
        self._readers.append(lambda: box.setChecked(bool(self.config[key])))
        self._row(layout, t(title_key), box, t(note_key) if note_key else "")
        return box

    def _select(
        self, layout: QVBoxLayout, key: str, title_key: str, options: list[tuple[str, object]],
        note_key: str = "",
    ) -> SelectBox:
        box = SelectBox(options)
        box.setMinimumWidth(210)

        def read() -> None:
            value = self.config[key]
            if box.findData(value) < 0:
                # Elle düzenlenmiş veya eski sürümden kalan değer korunur.
                box.addItem(str(value), value)
            box.setCurrentIndex(box.findData(value))

        self._readers.append(read)
        box.currentIndexChanged.connect(lambda _index: self._emit(key, box.currentData()))
        self._row(layout, t(title_key), box, t(note_key) if note_key else "")
        return box

    def _language(
        self, layout: QVBoxLayout, key: str, title_key: str, note_key: str = "", extra=()
    ) -> LanguageButton:
        button = LanguageButton(t(title_key), "", extra)
        button.setMinimumWidth(210)
        button.code_changed.connect(lambda code: self._emit(key, code))
        self._readers.append(lambda: button.set_code(self.config[key]))
        self._row(layout, t(title_key), button, t(note_key) if note_key else "")
        return button

    def _hotkey(self, layout: QVBoxLayout, key: str, title_key: str, note_key: str) -> QPushButton:
        button = QPushButton()
        button.setMinimumWidth(210)
        button.clicked.connect(lambda: self.hotkey_requested.emit(key))

        def read() -> None:
            label = hotkey_label(self.config[key])
            button.setText(label)
            button.setAccessibleName(f"{t(title_key)}: {label}")

        self._readers.append(read)
        self._row(layout, t(title_key), button, t(note_key))
        return button

    def _buttons(self, layout: QVBoxLayout, *items) -> list[QPushButton]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 16, 0, 8)
        row.setSpacing(8)
        buttons = []
        for text, callback, style in items:
            button = QPushButton(text)
            button.setObjectName(style)
            button.clicked.connect(lambda _checked=False, call=callback: call())
            row.addWidget(button)
            buttons.append(button)
        row.addStretch(1)
        layout.addLayout(row)
        return buttons

    # ------------------------------------------------------------------
    # Bölümler
    # ------------------------------------------------------------------
    def _build_general(self, layout: QVBoxLayout) -> None:
        self._select(
            layout, "ui_language", "settings.ui_language",
            [(label, code) for code, label in ui_language_options()],
        )
        self._toggle(layout, "autostart", "settings.autostart", "settings.autostart_note")
        self._toggle(layout, "tray_icon", "settings.tray_icon", "settings.background_text")
        self._buttons(
            layout,
            (t("settings.hide_to_tray"), self.hide_requested.emit, ""),
            (t("settings.quit"), self.quit_requested.emit, ""),
            (t("settings.reset"), self.reset_requested.emit, "Danger"),
        )

    def _build_translation(self, layout: QVBoxLayout) -> None:
        self.target_button = self._language(layout, "target_lang", "common.target_language")
        self.second_button = self._language(
            layout, "second_lang", "settings.second_lang", "settings.second_lang_note",
            ((t("settings.off"), ""),),
        )
        self.local_only = self._toggle(
            layout, "local_only", "settings.local_only", "settings.local_only_note"
        )
        layout.addSpacing(14)
        layout.addWidget(plain_label(t("settings.engine"), "Strong"))
        layout.addSpacing(6)
        group = QButtonGroup(self)
        self.engines: dict[str, EngineOption] = {}
        for engine in ENGINE_LABELS:
            option = EngineOption(engine)
            group.addButton(option.radio)
            option.radio.toggled.connect(
                lambda checked, code=engine: checked and self._emit("engine", code)
            )
            for key, edit in option.edits.items():
                edit.editingFinished.connect(
                    lambda k=key, e=edit: self._emit(k, e.text().strip())
                )
            self._readers.append(lambda o=option: o.refresh(self.config))
            self.engines[engine] = option
            layout.addWidget(option)
        layout.addSpacing(8)
        layout.addWidget(separator())
        self._toggle(layout, "backup_engines", "settings.backup", "settings.backup_note")

    def _build_shortcuts(self, layout: QVBoxLayout) -> None:
        self._hotkey(layout, "hotkey", "settings.hotkey", "settings.hotkey_note")
        self._hotkey(layout, "ocr_hotkey", "settings.ocr_hotkey", "settings.ocr_hotkey_note")
        self._toggle(
            layout, "restore_clipboard", "settings.restore_clipboard",
            "settings.restore_clipboard_note",
        )

    def _build_ocr(self, layout: QVBoxLayout) -> None:
        self._toggle(layout, "ocr_enabled", "settings.ocr_enabled", "settings.ocr_note")
        self._language(
            layout, "ocr_language", "settings.ocr_language", "settings.ocr_language_note",
            ((t("language.auto"), "auto"),),
        )

    def _build_appearance(self, layout: QVBoxLayout) -> None:
        self._select(
            layout, "theme", "settings.theme",
            [(t(f"settings.theme.{name}"), name) for name in ("system", "light", "dark")],
        )
        self._select(
            layout, "popup_autohide_seconds", "settings.popup_autohide",
            [(t("settings.seconds", count=value), value) for value in (4, 8, 15, 30)]
            + [(t("settings.autohide_never"), 0)],
            "settings.popup_autohide_note",
        )
        self._select(
            layout, "tts_rate", "settings.tts_rate",
            [(t(f"settings.tts.{name}"), rate) for name, rate in
             (("slow", -4), ("normal", 0), ("fast", 4))],
        )

    def _build_privacy(self, layout: QVBoxLayout) -> None:
        self._toggle(layout, "clipboard_monitor", "settings.monitor", "settings.monitor_note")
        self._toggle(
            layout, "sensitive_check", "settings.sensitive_check", "settings.sensitive_check_note"
        )
        self._select(
            layout, "history_limit", "settings.history_limit",
            [(t("settings.records", count=value), value) for value in (50, 100, 500, 1000, 5000)],
        )
        self._buttons(
            layout, (t("settings.clear_history"), self.clear_history_requested.emit, "Danger")
        )
        layout.addWidget(plain_label(t("settings.note"), "Soft", wrap=True))

    def _build_about(self, layout: QVBoxLayout) -> None:
        self.update_button = QPushButton(t("settings.update_now"))
        self.update_button.clicked.connect(lambda: self.update_check_requested.emit())
        self._row(layout, t("settings.version", version=APP_VERSION), self.update_button)
        self.update_status = plain_label(name="Soft", wrap=True)
        self.update_status.setContentsMargins(0, 8, 0, 0)
        self.update_status.hide()
        layout.addWidget(self.update_status)
        box = QCheckBox()
        box.toggled.connect(lambda checked: self._emit("update_check", "on" if checked else "off"))
        self._readers.append(lambda: box.setChecked(self.config["update_check"] == "on"))
        self._row(layout, t("settings.update_check"), box, t("settings.update_check_note"))
        folder = QPushButton(t("settings.open_folder"))
        folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR)))
        )
        self._row(layout, t("about.data_dir"), folder, display_path(DATA_DIR))
        self._buttons(
            layout,
            (t("about.releases"), lambda: open_url(RELEASES_URL), ""),
            (t("about.report"), lambda: open_url(ISSUES_URL), ""),
        )
        layout.addWidget(plain_label(t("about.content"), "Soft", wrap=True))

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        """Bütün denetimleri kayıtlı ayarlardan yeniden okur."""
        self._loading = True
        try:
            for read in self._readers:
                read()
        finally:
            self._loading = False

    def set_undo_available(self, available: bool) -> None:
        self.undo_button.setEnabled(available)

    def show_update_status(self, text: str, error: bool = False) -> None:
        self.update_status.setText(text)
        set_state(self.update_status, "tone", "error" if error else "ok")
        self.update_status.show()
