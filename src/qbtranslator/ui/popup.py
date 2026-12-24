"""
İmlecin yanında açılan çeviri balonu.

Üstte nötr zeminde kaynak, altta turkuaz zeminde çeviri durur. Gölgeyi ve köşe
yuvarlamasını Qt yerine Windows çizer.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.appinfo import APP_NAME
from qbtranslator.core.langs import language_name
from qbtranslator.core.win32util import GlobalHotkey
from qbtranslator.i18n import get_language, t
from qbtranslator.ui.language_picker import LanguageButton
from qbtranslator.ui.widgets import IconButton, plain_label, round_corners, set_state

WIDTH = 480
RESULT_WIDTH = WIDTH - 46
RESULT_MAX_HEIGHT = 300
SOURCE_LIMIT = 220
LONG_TEXT = 160


class _EscapeBridge(QObject):
    triggered = Signal()


class TranslationPopup(QWidget):
    """app: config, copy_text, speak_text, save_popup_word ve on_popup_* sağlayan nesne."""

    def __init__(self, app, source_text: str) -> None:
        super().__init__(None)
        self.app = app
        self.source_text = source_text or ""
        self.result = None
        self.request_id = 0
        self.remember = True
        self._confirm = None
        self._failed = False
        self._drag_pos: QPoint | None = None
        self._closing = False
        self._picker_open = False

        self.setObjectName("Popup")
        self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedWidth(WIDTH)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._on_autohide)
        self._escape_bridge = _EscapeBridge(self)
        self._escape_bridge.triggered.connect(self.close)
        self._escape_listener = GlobalHotkey()
        self._escape_started = False
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        # Bir piksellik kenar; gölge çizilmeyen Windows 10'da balonu zeminden ayırır.
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)

        self.head = QWidget()
        self.head.setObjectName("SourcePane")
        self.head.setAttribute(Qt.WA_StyledBackground, True)
        head = QHBoxLayout(self.head)
        head.setContentsMargins(22, 10, 10, 12)
        head.setSpacing(10)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        self.source_language = plain_label(name="Soft")
        texts.addWidget(self.source_language)
        # Düz metin: kopyalanan HTML'deki file:// görseli SMB bağlantısı açabilir.
        self.source_label = plain_label(name="PopupSource", wrap=True)
        texts.addWidget(self.source_label)
        head.addLayout(texts, 1)
        close_button = IconButton("close", t("popup.close_tooltip"), role="soft")
        close_button.clicked.connect(self.close)
        head.addWidget(close_button, 0, Qt.AlignTop)
        outer.addWidget(self.head)

        self.body = QWidget()
        self.body.setObjectName("TargetPane")
        self.body.setAttribute(Qt.WA_StyledBackground, True)
        body = QVBoxLayout(self.body)
        body.setContentsMargins(22, 10, 22, 16)
        body.setSpacing(8)
        top = QHBoxLayout()
        self.target_button = LanguageButton(
            t("common.target_language"),
            self.app.config.get("target_lang", "tr"),
            style="Plain",
            on_target=True,
        )
        self.target_button.code_changed.connect(
            lambda code: self.app.on_popup_target_changed(self, code)
        )
        self.target_button.opened.connect(lambda: self._set_picker_open(True))
        self.target_button.closed.connect(lambda: self._set_picker_open(False))
        top.addSpacing(-16)
        top.addWidget(self.target_button)
        top.addStretch(1)
        self.status_label = plain_label()
        top.addWidget(self.status_label)
        body.addLayout(top)

        self.result_label = plain_label("...", "PopupResult", wrap=True)
        self.result_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.result_scroll = QScrollArea()
        self.result_scroll.setFrameShape(QFrame.NoFrame)
        self.result_scroll.setWidgetResizable(True)
        self.result_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.result_scroll.setFixedWidth(RESULT_WIDTH)
        self.result_scroll.setWidget(self.result_label)
        self.result_scroll.viewport().setAutoFillBackground(False)
        self.result_label.setAutoFillBackground(False)
        body.addWidget(self.result_scroll)

        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.confirm_button = QPushButton(t("popup.translate_anyway"))
        self.confirm_button.clicked.connect(self._on_confirm)
        actions.addWidget(self.confirm_button)
        self.copy_button = IconButton("copy", t("common.copy"), t("common.copy"), "Main", "target_deep")
        self.copy_button.clicked.connect(self._copy)
        actions.addWidget(self.copy_button)
        self.speak_button = IconButton("speak", t("common.read"), t("common.read"), role="on_target")
        self.speak_button.clicked.connect(self._speak)
        actions.addWidget(self.speak_button)
        self.save_button = IconButton("save", t("common.save_word"), t("common.save"), role="on_target")
        self.save_button.clicked.connect(self._save)
        actions.addWidget(self.save_button)
        actions.addStretch(1)
        self.swap_button = IconButton("swap", t("popup.swap_tooltip"), role="on_target")
        self.swap_button.setObjectName("Plain")
        self.swap_button.clicked.connect(lambda: self.app.swap_popup(self))
        actions.addWidget(self.swap_button)
        body.addLayout(actions)
        outer.addWidget(self.body)

        for widget in (self, *self.findChildren(QWidget)):
            widget.installEventFilter(self)
        self.set_source(self.source_text)
        self._set_mode("loading")

    # ------------------------------------------------------------------
    def set_source(self, text: str, language: str = "", masked: bool = False) -> None:
        """masked: metin gizli veri olabilir; ekranda noktalarla gösterilir."""
        self.source_text = text or ""
        if not self.source_text.strip():
            self.source_language.setText(APP_NAME)
            self.source_label.hide()
            return
        self.source_label.show()
        shown = " ".join(self.source_text[: SOURCE_LIMIT * 4].split())
        if len(shown) > SOURCE_LIMIT:
            shown = shown[: SOURCE_LIMIT - 3] + "..."
        self.source_label.setText("\u2022" * 8 if masked else shown)
        name = language_name(language, get_language()) if language not in ("", "auto") else ""
        self.source_language.setText(name or t("common.source"))

    def _set_mode(self, mode: str) -> None:
        """mode: loading, result, error, confirm"""
        self._failed = mode == "error"
        has_result = mode == "result"
        has_text = bool(self.source_text.strip())
        for button in (self.copy_button, self.speak_button, self.save_button, self.swap_button):
            button.setVisible(has_text and mode in ("loading", "result"))
            button.setEnabled(has_result)
        self.confirm_button.setVisible(mode == "confirm")
        self.target_button.setVisible(mode != "confirm" and has_text)

    def show_loading(self, message: str = "") -> None:
        self.result = None
        self._show_status("" if message else t("common.translating"))
        self._show_text(message or "...", small=bool(message))
        self._set_mode("loading")
        self._present()

    def show_result(self, outcome) -> None:
        self.result = outcome
        self.set_source(self.source_text, outcome.source_lang)
        code = self.target_button.code
        actual = outcome.target_lang if outcome.target_lang != code else ""
        self.target_button.set_code(code, actual=actual)
        self._show_status(outcome.engine_label)
        self._show_text(outcome.text)
        self._set_mode("result")
        self.swap_button.setEnabled(outcome.source_lang not in ("", "auto"))
        self._present()

    def show_error(self, message: str) -> None:
        self.result = None
        self._show_status(t("common.error"))
        self._show_text(message, small=True)
        self._set_mode("error")
        self._present()

    def show_confirm(self, message: str, on_accept) -> None:
        """Metni göndermeden önce sorar. on_accept: kullanıcı onaylarsa çağrılır."""
        self._confirm = on_accept
        self._show_status("")
        self._show_text(message, small=True)
        self._set_mode("confirm")
        self._present()

    def _on_confirm(self) -> None:
        action, self._confirm = self._confirm, None
        if action is not None:
            action()

    def _show_status(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))

    def _show_text(self, text: str, small: bool = False) -> None:
        set_state(self.result_label, "long", "true" if small or len(text) > LONG_TEXT else "false")
        self.result_label.setText(text)

    def set_speaking(self, speaking: bool) -> None:
        self.speak_button.setText(t("common.stop") if speaking else t("common.read"))

    # ------------------------------------------------------------------
    def _copy(self) -> None:
        if self.result:
            self.app.copy_text(self.result.text)
            self._flash(self.copy_button, t("popup.copied"), t("common.copy"))

    def _speak(self) -> None:
        if self.result:
            self.app.speak_text(self.result.text)

    def _save(self) -> None:
        if self.result:
            saved = self.app.save_popup_word(self)
            self._flash(
                self.save_button, t("popup.saved") if saved else t("popup.exists"), t("common.save")
            )

    def _flash(self, button: QPushButton, text: str, original: str) -> None:
        button.setText(text)
        QTimer.singleShot(1300, button, lambda: button.setText(original))

    # ------------------------------------------------------------------
    def _present(self) -> None:
        """Boyutu metne göre ayarlar; kapalıysa imlecin yanında açar."""
        self.result_label.ensurePolished()
        needed = self.result_label.heightForWidth(RESULT_WIDTH) + 2
        self.result_scroll.setFixedHeight(max(32, min(RESULT_MAX_HEIGHT, needed)))
        self.result_scroll.verticalScrollBar().setValue(0)
        # Gizlenen düğmeler sonraki olay turunda hesaba katılır; balon ise şimdi boyutlanmalı.
        for pane in (self.head, self.body):
            pane.layout().invalidate()
            pane.layout().activate()
            pane.updateGeometry()
        self.layout().invalidate()
        self.layout().activate()
        self.resize(WIDTH, self.layout().totalHeightForWidth(WIDTH))
        if self.isVisible():
            self._keep_on_screen(self.pos())
        else:
            self._show_near_cursor()
        self._restart_autohide()

    def _screen_area(self, point: QPoint) -> QRect:
        screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        return screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)

    def _keep_on_screen(self, position: QPoint) -> None:
        area = self._screen_area(position)
        x = max(area.left() + 8, min(position.x(), area.right() - self.width() - 8))
        y = max(area.top() + 8, min(position.y(), area.bottom() - self.height() - 8))
        self.move(x, y)

    def _show_near_cursor(self) -> None:
        cursor = QCursor.pos()
        area = self._screen_area(cursor)
        x, y = cursor.x() + 14, cursor.y() + 22
        if x + self.width() > area.right() - 8:
            x = cursor.x() - self.width() - 14
        if y + self.height() > area.bottom() - 8:
            y = cursor.y() - self.height() - 16
        round_corners(self)
        self._keep_on_screen(QPoint(x, y))
        self.show()
        self.raise_()

    # ------------------------------------------------------------------
    def _set_picker_open(self, is_open: bool) -> None:
        # Dil listesi açıkken Esc yalnızca listeyi kapatmalı.
        self._picker_open = is_open
        if is_open:
            self._hide_timer.stop()
            self._stop_escape_listener()
        elif not self._closing and self.isVisible():
            self._start_escape_listener()
            self._restart_autohide()

    def _restart_autohide(self) -> None:
        self._hide_timer.stop()
        seconds = int(self.app.config.get("popup_autohide_seconds") or 0)
        # Çeviri sürerken veya onay beklerken balon kendiliğinden kapanmaz.
        waiting = self.result is None and not self._failed
        if seconds > 0 and not self._picker_open and not waiting:
            self._hide_timer.start(seconds * 1000)

    def _on_autohide(self) -> None:
        if self.geometry().contains(QCursor.pos()):
            self._restart_autohide()
        else:
            self.close()

    def enterEvent(self, event) -> None:
        self._hide_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._restart_autohide()
        super().leaveEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._start_escape_listener()

    def _start_escape_listener(self) -> None:
        if not self._escape_started:
            self._escape_started = self._escape_listener.start(
                "esc", self._escape_bridge.triggered.emit, allow_no_modifier=True
            )

    def _stop_escape_listener(self) -> None:
        self._escape_listener.stop()
        self._escape_started = False

    def eventFilter(self, obj, event) -> bool:
        kind = event.type()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.RightButton:
            self.close()
            return True
        if obj in (self.head, self.body, self.source_label, self.source_language):
            if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_pos = event.globalPosition().toPoint() - self.pos()
                return True
            if kind == QEvent.MouseMove and self._drag_pos is not None:
                self.move(event.globalPosition().toPoint() - self._drag_pos)
                return True
            if kind == QEvent.MouseButtonRelease:
                self._drag_pos = None
        return super().eventFilter(obj, event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self._hide_timer.stop()
        self._stop_escape_listener()
        if not self._closing:
            self._closing = True
            self.app.on_popup_closed(self)
        event.accept()
