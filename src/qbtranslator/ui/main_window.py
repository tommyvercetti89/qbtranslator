"""
QBTranslator ana penceresi.

Sayfaları, balonu ve ayarları birbirine bağlar. Balonun akışı popup_controller,
ayarların doğrulanması settings_controller, arka plan işleri tasks modülündedir.
"""

from __future__ import annotations

import csv
import datetime
import re

from PySide6.QtCore import QRect, Qt, QThreadPool, QTimer
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.langs import fold_text
from qbtranslator.core.ocr import cleanup_temp_captures, clear_last_capture
from qbtranslator.core.paths import ASSETS_DIR
from qbtranslator.core.storage import Store
from qbtranslator.core.textutil import csv_safe
from qbtranslator.core.translator import TranslationOutcome
from qbtranslator.core.tray import TrayIcon
from qbtranslator.core.tts import SpeechEngine
from qbtranslator.i18n import resolve_language, set_language, t
from qbtranslator.ui import theme
from qbtranslator.ui.first_run import FirstRunDialog
from qbtranslator.ui.hotkey_dialog import HotkeyCaptureDialog
from qbtranslator.ui.pages.records_page import RecordsPage
from qbtranslator.ui.pages.settings_page import SettingsPage, open_url
from qbtranslator.ui.pages.translate_page import RECENT_COUNT, TranslatePage
from qbtranslator.ui.popup_controller import PopupController
from qbtranslator.ui.settings_controller import SettingsController, hotkey_label
from qbtranslator.ui.study_dialog import StudyDialog
from qbtranslator.ui.tasks import Bridge, Request, SpeechThread, TranslateTask, UpdateTask
from qbtranslator.ui.widgets import Banner, ElidedLabel, IconButton, separator, set_state

PAGES = ("translate", "history", "words", "settings")
MIN_WIDTH, MIN_HEIGHT = 820, 560
NOTICE_MS = 4000
UPDATE_DELAY_MS = 15_000
UPDATE_INTERVAL_MS = 6 * 60 * 60 * 1000


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        clear_last_capture()
        cleanup_temp_captures()
        self.store = Store()
        self.config = self.store.config
        self.ui_lang = resolve_language(self.config["ui_language"])
        set_language(self.ui_lang)

        self.setWindowTitle(t("app.name"))
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        # Küçük ekranda varsayılan boyut görev çubuğunun altına taşmasın.
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1040, screen.width() - 40), min(680, screen.height() - 60))

        self.bridge = Bridge(self)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.tts = SpeechEngine()
        self.tray: TrayIcon | None = None
        self.settings = SettingsController(self.store, self.bridge, self)
        self.popups = PopupController(self)
        self._manual_id = 0
        self._force_quit = False
        self._shutdown_done = False
        self._tray_hint_shown = False
        self._stale_history = True
        self._checking_updates = False
        self._new_release = None

        self.bridge.translated.connect(self._on_translated)
        self.bridge.failed.connect(self._on_failed)
        self.bridge.show_window.connect(self.show_from_tray)
        self.bridge.quit.connect(self.quit_app)
        self.bridge.speech_finished.connect(self._sync_speaking)
        self.bridge.update_checked.connect(self._on_update_checked)
        self.settings.applied.connect(self._on_settings_applied)
        self.settings.undo_changed.connect(self._on_undo_changed)
        self.settings.notice.connect(self.notify)

        self._apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_system_theme)
        self._build_ui()
        self._restore_geometry()

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(self._show_hint)
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(UPDATE_INTERVAL_MS)
        self._update_timer.timeout.connect(self._check_updates_daily)
        self._update_timer.start()
        QTimer.singleShot(UPDATE_DELAY_MS, self, self._check_updates_daily)

        self.settings.start()
        self.popups.apply_clipboard_monitor()
        self._apply_tray()
        if not self._notice_timer.isActive():
            self._show_hint()

    # ------------------------------------------------------------------
    # Arayüz
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QHBoxLayout()
        bar.setContentsMargins(16, 8, 16, 8)
        bar.setSpacing(4)
        self._nav = QButtonGroup(root)
        for index, name in enumerate(PAGES):
            if name == "settings":
                self.status_label = ElidedLabel()
                self.status_label.setObjectName("Soft")
                bar.addWidget(self.status_label, 1)
                bar.addSpacing(8)
                button = IconButton("settings", t("nav.settings"))
            else:
                button = QPushButton(t(f"nav.{name}"))
                button.setObjectName("Nav")
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, page=name: self.show_page(page))
            QShortcut(
                QKeySequence(f"Ctrl+{index + 1}"), root,
                activated=lambda page=name: self.show_page(page),
            )
            self._nav.addButton(button, index)
            bar.addWidget(button)
        layout.addLayout(bar)
        self.banner = Banner()
        self.banner.accepted.connect(self._on_banner_accepted)
        self.banner.dismissed.connect(self._on_banner_dismissed)
        layout.addWidget(self.banner)
        layout.addWidget(separator())

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.translate_page = self._build_translate_page()
        self.history_page = self._build_records_page("history")
        self.words_page = self._build_records_page("words")
        # Ayarlar sayfasında çok bileşen var; ilk açılışta kurulur, başlangıcı yavaşlatmaz.
        self._settings_page: SettingsPage | None = None
        for page in (self.translate_page, self.history_page, self.words_page):
            self.stack.addWidget(page)
        self.setCentralWidget(root)
        self._refresh_history()
        self.words_page.set_records(self.store.words)
        self.show_page("translate")

    def _build_translate_page(self) -> TranslatePage:
        page = TranslatePage(self.config["source_lang"], self.config["target_lang"])
        page.translate_requested.connect(self._translate_manual)
        page.copy_requested.connect(self.copy_text)
        page.speak_requested.connect(self.speak_text)
        page.save_requested.connect(self._save_manual_word)
        page.source_changed.connect(
            lambda code: self.settings.change({"source_lang": code}, undoable=False)
        )
        page.target_changed.connect(lambda code: self.choose_target(code, page.outcome))
        page.record_opened.connect(self._open_record)
        page.history_requested.connect(lambda: self.show_page("history"))
        page.message.connect(self.notify)
        return page

    def _build_records_page(self, kind: str) -> RecordsPage:
        page = RecordsPage(kind)
        history = kind == "history"
        page.open_requested.connect(self._open_record)
        page.copy_requested.connect(self.copy_text)
        page.speak_requested.connect(self.speak_text)
        page.delete_requested.connect(self._delete_history if history else self._delete_word)
        page.clear_requested.connect(self.clear_history if history else self._clear_words)
        if history:
            page.save_requested.connect(
                lambda record: self._report_saved(
                    self.save_word(record["source_text"], self._outcome_of(record))
                )
            )
        else:
            page.export_requested.connect(self._export_words)
            page.study_requested.connect(self._study_words)
        return page

    @property
    def settings_page(self) -> SettingsPage:
        if self._settings_page is None:
            page = SettingsPage(self.config)
            page.change_requested.connect(self._change_settings)
            page.hotkey_requested.connect(self._capture_hotkey)
            page.undo_requested.connect(self._undo_settings)
            page.reset_requested.connect(self._reset_settings)
            page.hide_requested.connect(self.hide_to_tray)
            page.quit_requested.connect(self._confirm_quit)
            page.clear_history_requested.connect(self.clear_history)
            page.update_check_requested.connect(lambda: self.check_updates(manual=True))
            page.set_undo_available(self.settings.can_undo)
            self._settings_page = page
            self.stack.addWidget(page)
        return self._settings_page

    def show_page(self, name: str) -> None:
        index = PAGES.index(name)
        if name == "settings":
            self.stack.setCurrentWidget(self.settings_page)
        else:
            self.stack.setCurrentIndex(index)
        self._nav.button(index).setChecked(True)
        if name == "history" and self._stale_history:
            self._refresh_history()
        elif name == "translate":
            self.translate_page.input.setFocus()

    def confirm(self, title: str, text: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        yes = box.addButton(t("common.yes"), QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton(t("common.no"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        return box.clickedButton() is yes

    # ------------------------------------------------------------------
    # Tema ve bildirim
    # ------------------------------------------------------------------
    def _apply_theme(self) -> None:
        theme.apply_theme(QApplication.instance(), self.config["theme"])

    def _on_system_theme(self, _scheme) -> None:
        if self.config["theme"] == "system":
            QTimer.singleShot(0, self, self._apply_theme)

    def notify(self, text: str, error: bool = False) -> None:
        """Kısa süreli bildirim. Boş metin, bildirimi kaldırır."""
        if not text:
            self._show_hint()
            return
        set_state(self.status_label, "tone", "error" if error else "ok")
        self.status_label.show_text(text)
        self._notice_timer.start(NOTICE_MS)

    def _show_hint(self) -> None:
        ready = self.settings.hotkey_ok
        set_state(self.status_label, "tone", "" if ready else "error")
        hotkey = hotkey_label(self.config["hotkey"])
        key = "status.hint" if ready else "status.hotkey_missing"
        self.status_label.show_text(t(key, hotkey=hotkey))

    # ------------------------------------------------------------------
    # Çeviri
    # ------------------------------------------------------------------
    def start_translation(self, request: Request) -> None:
        self.pool.start(TranslateTask(request, dict(self.config), self.bridge))

    def _translate_manual(self, text: str, source: str, target: str, explicit: bool) -> None:
        self._manual_id += 1
        self.start_translation(
            Request("manual", self._manual_id, text, source, target, explicit=explicit)
        )

    def _on_translated(self, outcome: TranslationOutcome, seconds: float, request: Request) -> None:
        if request.kind == "popup":
            self.popups.show_outcome(request, outcome)
        elif request.id == self._manual_id:
            self.translate_page.show_outcome(request.text, outcome, seconds)
        if request.remember:
            self.store.add_history(
                request.text, outcome.text, outcome.source_lang, outcome.target_lang, outcome.engine
            )
            self._on_history_changed()

    def _on_failed(self, message: str, request: Request) -> None:
        if request.kind == "popup":
            self.popups.show_failure(request, message)
        elif request.id == self._manual_id:
            self.translate_page.show_error(message)

    def choose_target(self, code: str, previous: TranslationOutcome | None) -> None:
        """
        Kullanıcının seçtiği hedefi kaydeder.

        Önceki sonuç ikinci dile çevrildiyse değiştirilen dil odur; asıl hedef
        dil aynı kalır.
        """
        target = self.config["target_lang"]
        used_second = (
            previous is not None
            and previous.source_lang == target
            and previous.target_lang == self.config["second_lang"]
        )
        if not used_second:
            self.settings.change(self.settings.target_changes(code), undoable=False)
        elif code != target:
            self.settings.change({"second_lang": code}, undoable=False)

    @staticmethod
    def _outcome_of(record: dict) -> TranslationOutcome:
        return TranslationOutcome(
            text=record.get("translation", ""),
            source_lang=record.get("source_lang", ""),
            target_lang=record.get("target_lang", ""),
            engine=record.get("engine", ""),
        )

    def _open_record(self, record: dict) -> None:
        """Kaydı çeviri sayfasında açar; kayıtlı dil tercihlerini değiştirmez."""
        self._manual_id += 1
        source = record.get("source_text") or record.get("word", "")
        self.translate_page.show_record(source, self._outcome_of(record))
        self.show_page("translate")

    # ------------------------------------------------------------------
    # Kopyala, oku, kaydet
    # ------------------------------------------------------------------
    def copy_text(self, text: str) -> None:
        if text:
            QApplication.clipboard().setText(text)
            self.popups.ignore_clipboard()
            self.notify(t("status.copied"))

    def speak_text(self, text: str) -> None:
        if self.tts.is_speaking:
            self.tts.stop()
        elif text:
            SpeechThread(self.tts, text, self.config["tts_rate"], self.bridge).start()
            self._set_speaking(True)

    def _sync_speaking(self) -> None:
        self._set_speaking(self.tts.is_speaking)

    def _set_speaking(self, speaking: bool) -> None:
        self.translate_page.set_speaking(speaking)
        if self.popups.popup:
            self.popups.popup.set_speaking(speaking)

    def save_word(self, word: str, outcome: TranslationOutcome) -> bool:
        """Kelimeyi kaydeder. Zaten kayıtlıysa False döner."""
        key = (fold_text(word.strip()), fold_text(outcome.text.strip()))
        known = any(
            (fold_text(item["word"]), fold_text(item["translation"])) == key
            for item in self.store.words
        )
        if not known:
            self.store.add_word(word, outcome.text, outcome.source_lang, outcome.target_lang)
            self.words_page.set_records(self.store.words)
        return not known

    def _save_manual_word(self, word: str, outcome: TranslationOutcome) -> None:
        self._report_saved(self.save_word(word, outcome))

    def _report_saved(self, saved: bool) -> None:
        self.notify(t("status.word_saved") if saved else t("status.word_exists"))

    # ------------------------------------------------------------------
    # Geçmiş ve kelimeler
    # ------------------------------------------------------------------
    def _on_history_changed(self) -> None:
        """Yalnızca görünen listeyi yeniler; binlerce kayıt her çeviride dizilmesin."""
        self.translate_page.set_recent(self.store.history[:RECENT_COUNT])
        self._stale_history = True
        if self.isVisible() and self.stack.currentWidget() is self.history_page:
            self._refresh_history()

    def _refresh_history(self) -> None:
        self._stale_history = False
        self.history_page.set_records(self.store.history)
        self.translate_page.set_recent(self.store.history[:RECENT_COUNT])

    def _delete_history(self, record: dict) -> None:
        if self.confirm(t("common.delete"), t("history.delete_confirm")):
            self.store.delete_history(record["id"])
            self._refresh_history()

    def clear_history(self) -> None:
        if self.store.history and self.confirm(
            t("history.clear_confirm_title"), t("history.clear_confirm")
        ):
            self.store.clear_history()
            self._refresh_history()
            self.notify(t("status.history_cleared"))

    def _delete_word(self, record: dict) -> None:
        if self.confirm(t("common.delete"), t("words.delete_confirm")):
            self.store.delete_word(record["id"])
            self.words_page.set_records(self.store.words)

    def _clear_words(self) -> None:
        if self.store.words and self.confirm(
            t("words.clear_confirm_title"), t("words.clear_confirm")
        ):
            self.store.clear_words()
            self.words_page.set_records(self.store.words)

    def _export_words(self) -> None:
        if not self.store.words:
            self.notify(t("words.export_empty"), True)
            return
        path, _filter = QFileDialog.getSaveFileName(self, t("words.export_title"), "", "CSV (*.csv)")
        if not path:
            return
        columns = ("word", "translation", "source", "target", "date")
        try:
            with open(path, "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow([t(f"words.csv_{name}") for name in columns])
                for record in self.store.words:
                    writer.writerow(
                        [
                            csv_safe(record.get(key, ""))
                            for key in ("word", "translation", "source_lang", "target_lang", "created")
                        ]
                    )
        except OSError as error:
            self.notify(t("words.export_error", error=error), True)
            return
        self.notify(t("words.export_success", path=path))

    def _study_words(self) -> None:
        if not self.store.words:
            self.notify(t("words.study_empty"), True)
            return
        StudyDialog(self, self, list(self.store.words)).exec()

    # ------------------------------------------------------------------
    # Ayarlar
    # ------------------------------------------------------------------
    def _change_settings(self, changes: dict) -> None:
        limit = changes.get("history_limit")
        excess = len(self.store.history) - limit if limit is not None else 0
        if excess > 0 and not self.confirm(
            t("settings.history_limit"), t("settings.history_limit_confirm", count=excess)
        ):
            self.settings_page.refresh()
            return
        if "target_lang" in changes:
            changes = self.settings.target_changes(changes["target_lang"])
        self.settings.change(changes, undoable=excess <= 0)
        # Reddedilen değişiklikte denetimler eski değerine döner.
        self.settings_page.refresh()

    def _on_settings_applied(self, changes: dict) -> None:
        if "theme" in changes:
            self._apply_theme()
        if "tray_icon" in changes:
            self._apply_tray()
        if "clipboard_monitor" in changes:
            self.popups.apply_clipboard_monitor()
        if "history_limit" in changes and self.store.trim_history():
            self._refresh_history()
        if "target_lang" in changes:
            self.translate_page.target_button.set_code(self.config["target_lang"])
        if "hotkey" in changes:
            self._show_hint()
        if self._settings_page is not None:
            self._settings_page.refresh()
        if "ui_language" in changes and resolve_language(self.config["ui_language"]) != self.ui_lang:
            # Sinyali yayan bileşen silinmeden önce işini bitirsin.
            QTimer.singleShot(0, self, self._rebuild_for_language)

    def _on_undo_changed(self, available: bool) -> None:
        if self._settings_page is not None:
            self._settings_page.set_undo_available(available)

    def _undo_settings(self) -> None:
        self.settings.undo()
        self.settings_page.refresh()

    def _reset_settings(self) -> None:
        if self.confirm(t("settings.reset"), t("settings.reset_confirm")):
            self.settings.reset()
            self.settings_page.refresh()

    def _rebuild_for_language(self) -> None:
        """Arayüzü yeni dilde yeniden kurar; yazılmış metin korunur."""
        self.ui_lang = resolve_language(self.config["ui_language"])
        set_language(self.ui_lang)
        text = self.translate_page.input.toPlainText()
        old = self.takeCentralWidget()
        self._build_ui()
        old.deleteLater()
        self.translate_page.input.setPlainText(text)
        self.show_page("settings")
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
            self._apply_tray()
        self._show_hint()

    def _capture_hotkey(self, key: str) -> None:
        # Kısayollar açıkken basılan kombinasyon pencereye ulaşmadan çeviri başlatır.
        self.settings.stop_hotkeys()
        try:
            dialog = HotkeyCaptureDialog(self, self.config[key])
            accepted = dialog.exec() == QDialog.Accepted
        finally:
            self.settings.resume_hotkeys()
        if accepted and dialog.spec:
            self._change_settings({key: dialog.spec})

    # ------------------------------------------------------------------
    # İlk açılış ve güncelleme
    # ------------------------------------------------------------------
    def offer_first_run(self) -> None:
        """İlk açılışta seçimleri sorar; eski kullanıcıya yalnızca güncelleme iznini."""
        if not self.store.is_new:
            if self.config["update_check"] == "ask":
                self.banner.ask(
                    "updates", t("update.ask"), t("update.ask_yes"), t("update.ask_no")
                )
            return
        self.store.is_new = False
        dialog = FirstRunDialog(self, self.config)
        choices = dialog.choices()
        if dialog.exec() == QDialog.Accepted:
            choices = dialog.choices()
        self.settings.change(choices, undoable=False)
        # Hiçbir şey değişmese de dosya yazılır; ekran bir daha açılmaz.
        self.store.save_config()
        self._check_updates_daily()

    def _on_banner_accepted(self) -> None:
        if self.banner.kind == "updates":
            self.settings.change({"update_check": "on"}, undoable=False)
            self.check_updates(manual=False)
        elif self._new_release is not None:
            open_url(self._new_release.url)

    def _on_banner_dismissed(self) -> None:
        if self.banner.kind == "updates":
            self.settings.change({"update_check": "off"}, undoable=False)
        elif self._new_release is not None:
            self.settings.change({"update_skipped": self._new_release.version}, undoable=False)

    def _check_updates_daily(self) -> None:
        today = datetime.date.today().isoformat()
        if self.config["update_check"] == "on" and self.config["update_last_check"] != today:
            self.check_updates(manual=False)

    def check_updates(self, manual: bool) -> None:
        if self._checking_updates or self._shutdown_done:
            return
        self._checking_updates = True
        if manual:
            self.settings_page.show_update_status(t("update.checking"))
        self.pool.start(UpdateTask(manual, self.bridge))

    def _on_update_checked(self, release, error: str, manual: bool) -> None:
        self._checking_updates = False
        if error:
            if manual:
                self.settings_page.show_update_status(t("update.failed", error=error), True)
            return
        self.settings.change(
            {"update_last_check": datetime.date.today().isoformat()}, undoable=False
        )
        if manual:
            self.settings_page.show_update_status(
                t("update.found", version=release.version) if release else t("update.none")
            )
        if release and (manual or release.version != self.config["update_skipped"]):
            self._new_release = release
            self.banner.ask(
                "release",
                t("update.found", version=release.version),
                t("update.open"),
                t("common.close"),
            )

    # ------------------------------------------------------------------
    # Tepsi ve kapanış
    # ------------------------------------------------------------------
    def _apply_tray(self) -> None:
        if not self.config["tray_icon"]:
            if self.tray is not None:
                self.tray.stop()
                self.tray = None
            return
        if self.tray is not None and self.tray.available:
            return
        tray = TrayIcon(
            tooltip=t("app.name"),
            on_show=self.bridge.show_window.emit,
            on_quit=self.bridge.quit.emit,
            icon_path=str(ASSETS_DIR / "QBTranslator.ico"),
            open_label=t("tray.open"),
            quit_label=t("tray.quit"),
        )
        self.tray = tray if tray.start() else None
        if self.tray is None:
            self.notify(t("status.tray_unavailable"), True)

    @property
    def _tray_ready(self) -> bool:
        return self.tray is not None and self.tray.available

    def show_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.offer_first_run()

    def start_in_background(self) -> None:
        if not self._tray_ready:
            self.showMinimized()

    def hide_to_tray(self) -> None:
        self._save_geometry()
        self.store.save_config()
        if not self._tray_ready:
            self.showMinimized()
            return
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.show_balloon(t("app.name"), t("tray.balloon_text"))

    def _confirm_quit(self) -> None:
        if self.confirm(t("settings.quit"), t("settings.quit_confirm")):
            self.quit_app()

    def closeEvent(self, event) -> None:
        if self._force_quit or not self._tray_ready:
            event.accept()
            self.quit_app()
        else:
            event.ignore()
            self.hide_to_tray()

    def quit_app(self) -> None:
        self._force_quit = True
        self._shutdown()
        app = QApplication.instance()
        if app:
            app.quit()

    def has_running_tasks(self) -> bool:
        return self.pool.activeThreadCount() > 0

    def _shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._save_geometry()
        self.store.save_config()
        self.settings.stop_hotkeys()
        self.popups.stop()
        self.tts.stop()
        if self.tray is not None:
            self.tray.stop()
            self.tray = None
        self.pool.waitForDone(1000)
        # Başarısız OCR'dan kalan ekran görüntüsü kapanıştan sonra diskte kalmasın.
        clear_last_capture()

    # ------------------------------------------------------------------
    # Pencere konumu
    # ------------------------------------------------------------------
    def _restore_geometry(self) -> None:
        # Eski sürüm negatif konumu "+-40" olarak yazıyordu; o biçim de okunur.
        match = re.fullmatch(
            r"(\d+)x(\d+)\+?([+-]\d+)\+?([+-]\d+)", self.config["window_geometry"]
        )
        if not match:
            return
        width, height, x, y = (int(value) for value in match.groups())
        rect = QRect(x, y, max(width, MIN_WIDTH), max(height, MIN_HEIGHT))
        if any(rect.intersects(screen.availableGeometry()) for screen in QGuiApplication.screens()):
            self.setGeometry(rect)

    def _save_geometry(self) -> None:
        geometry = self.normalGeometry()
        if not geometry.isValid():
            geometry = self.geometry()
        self.config["window_geometry"] = (
            f"{geometry.width()}x{geometry.height()}{geometry.x():+d}{geometry.y():+d}"
        )

    # ------------------------------------------------------------------
    # Geliştirici denetimi (--smoke-translate)
    # ------------------------------------------------------------------
    def smoke_translate(self) -> None:
        self.translate_page.input.setPlainText("Merhaba dünya, bugün hava çok güzel.")
        self.translate_page.request_translation()
        QTimer.singleShot(6000, self, self._smoke_report)

    def _smoke_report(self) -> None:
        print("output:", repr(self.translate_page.output.toPlainText()), flush=True)
        print("meta:", repr(self.translate_page.meta_label.text()), flush=True)
        print("hotkey_registered:", self.settings.hotkey_ok, flush=True)
        self.quit_app()
