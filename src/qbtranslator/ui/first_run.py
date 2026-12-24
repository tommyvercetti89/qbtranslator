"""İlk açılış ekranı. Kullanıcı onaylamadan ağa çıkılmaz, başlangıca eklenmez."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QPushButton, QVBoxLayout

from qbtranslator.core.translator import engine_host, engine_is_local
from qbtranslator.i18n import t
from qbtranslator.ui.language_picker import LanguageButton
from qbtranslator.ui.settings_controller import hotkey_label
from qbtranslator.ui.widgets import SelectBox, SettingRow, plain_label, separator

# Ek ayar istemeden çalışan motorlar ve kendi bilgisayarındaki LLM.
ENGINES = ("google", "mymemory", "llm")


class FirstRunDialog(QDialog):
    def __init__(self, parent, config: dict) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle(t("app.name"))
        self.setModal(True)
        self.setFixedWidth(620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(0)
        layout.addWidget(plain_label(t("first_run.title"), "Title", wrap=True))
        layout.addSpacing(4)
        layout.addWidget(
            plain_label(t("first_run.text", hotkey=hotkey_label(config["hotkey"])), "Soft", wrap=True)
        )
        layout.addSpacing(10)

        self.target = LanguageButton(t("common.target_language"), config["target_lang"])
        self.second = LanguageButton(
            t("settings.second_lang"), config["second_lang"], ((t("settings.off"), ""),)
        )
        self.engine = SelectBox([(t(f"engine.option.{name}"), name) for name in ENGINES])
        self.autostart = QCheckBox()
        self.updates = QCheckBox()
        for control in (self.target, self.second, self.engine):
            control.setMinimumWidth(220)
        for title, control, note in (
            (t("common.target_language"), self.target, ""),
            (t("settings.second_lang"), self.second, t("settings.second_lang_note")),
            (t("settings.engine"), self.engine, ""),
            (t("settings.autostart"), self.autostart, t("settings.autostart_note")),
            (t("settings.update_check"), self.updates, t("settings.update_check_note")),
        ):
            layout.addWidget(SettingRow(title, control, note))
            if control is self.engine:
                self.engine_note = plain_label(name="Soft", wrap=True)
                self.engine_note.setContentsMargins(0, 0, 0, 12)
                layout.addWidget(self.engine_note)
            layout.addWidget(separator())
        self.engine.currentIndexChanged.connect(lambda _index: self._describe_engine())
        self._describe_engine()

        layout.addSpacing(18)
        row = QHBoxLayout()
        row.addWidget(plain_label(t("first_run.later"), "Soft", wrap=True), 1)
        start = QPushButton(t("first_run.start"))
        start.setObjectName("Primary")
        start.setDefault(True)
        start.clicked.connect(self.accept)
        row.addWidget(start, 0, Qt.AlignRight)
        layout.addLayout(row)
        start.setFocus()

    def _describe_engine(self) -> None:
        engine = self.engine.currentData()
        if engine_is_local(engine, self.config):
            note = t("settings.engine_local") + " " + t("first_run.llm")
        else:
            note = t("settings.engine_host", host=engine_host(engine, self.config))
        self.engine_note.setText(note)

    def choices(self) -> dict:
        second = self.second.code if self.second.code != self.target.code else ""
        return {
            "target_lang": self.target.code,
            "second_lang": second,
            "engine": self.engine.currentData(),
            "autostart": self.autostart.isChecked(),
            "update_check": "on" if self.updates.isChecked() else "off",
        }
