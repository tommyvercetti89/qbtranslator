"""Aranabilir dil seçimi: düğme ve altında açılan liste."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QFrame,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from qbtranslator.core.langs import filter_target_languages, fold_text, language_name
from qbtranslator.i18n import get_language, t
from qbtranslator.ui.theme import palette
from qbtranslator.ui.widgets import draw_icon, round_corners

WIDTH = 280
HEIGHT = 340


class LanguagePicker(QFrame):
    """Türkçe veya İngilizce adla, aksan farkı gözetmeden arar."""

    picked = Signal(str)

    def __init__(self, parent, current: str = "", extra: tuple[tuple[str, str], ...] = ()) -> None:
        super().__init__(parent, Qt.Popup)
        self.setObjectName("Picker")
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setFixedSize(WIDTH, HEIGHT)
        self._extra = extra
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("language_picker.search"))
        self.search.setAccessibleName(t("language_picker.search"))
        self.search.textChanged.connect(self._reload)
        self.search.returnPressed.connect(self._pick_current)
        self.search.installEventFilter(self)
        layout.addWidget(self.search)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.itemClicked.connect(lambda _item: self._pick_current())
        self.list.itemActivated.connect(lambda _item: self._pick_current())
        layout.addWidget(self.list, 1)
        self._reload()
        for row in range(self.list.count()):
            if self.list.item(row).data(Qt.UserRole) == current:
                self.list.setCurrentRow(row)
                break

    def _reload(self) -> None:
        query = fold_text(self.search.text())
        self.list.clear()
        options = [(label, code) for label, code in self._extra if query in fold_text(label)]
        options += filter_target_languages(query, get_language())
        for label, code in options:
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, code)
            self.list.addItem(item)
        if options:
            self.list.setCurrentRow(0)

    def _pick_current(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            self.picked.emit(str(item.data(Qt.UserRole)))
            self.close()

    def eventFilter(self, obj, event) -> bool:
        if obj is self.search and event.type() == QEvent.KeyPress:
            step = {Qt.Key_Down: 1, Qt.Key_Up: -1}.get(event.key())
            if step:
                row = self.list.currentRow() + step
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
                return True
        return super().eventFilter(obj, event)

    def open_below(self, widget) -> None:
        corner = widget.mapToGlobal(QPoint(0, widget.height() + 4))
        area = widget.screen().availableGeometry()
        x = max(area.left(), min(corner.x(), area.right() - WIDTH))
        if corner.y() + HEIGHT > area.bottom():
            corner.setY(max(area.top(), widget.mapToGlobal(QPoint(0, 0)).y() - HEIGHT - 4))
        self.move(x, corner.y())
        round_corners(self, small=True)
        self.show()
        self.search.setFocus()


class LanguageButton(QPushButton):
    """
    Seçili dili gösteren düğme.

    code_changed yalnızca kullanıcı seçiminde yayılır. on_target: turkuaz zemin.
    """

    code_changed = Signal(str)
    opened = Signal()
    closed = Signal()

    def __init__(
        self,
        name: str,
        code: str = "",
        extra: tuple[tuple[str, str], ...] = (),
        style: str = "Select",
        on_target: bool = False,
    ) -> None:
        super().__init__()
        self._name = name
        self._extra = extra
        self._on_target = on_target
        self._code = ""
        self._shown = ""
        self.setObjectName(style)
        # Stil sayfası ok için sağda yer bırakır.
        self.setProperty("arrow", True)
        self.clicked.connect(self._open)
        self.set_code(code)

    @property
    def code(self) -> str:
        return self._code

    def set_code(self, code: str, detected: str = "", actual: str = "") -> None:
        """
        Seçimi değiştirir. Yalnızca gösterilen, seçimi değiştirmeyen diller:

        detected: "otomatik" seçiliyken algılanan kaynak dil
        actual: seçilen hedef yerine kullanılan ikinci dil
        """
        self._code = code
        self._shown = detected or actual
        ui_lang = get_language()
        if detected:
            text = t("language_picker.detected", language=language_name(detected, ui_lang))
        elif actual:
            text = language_name(actual, ui_lang)
        else:
            text = dict((value, label) for label, value in self._extra).get(code)
            text = text or language_name(code, ui_lang)
        self.setText(text)
        self.setAccessibleName(f"{self._name}: {text}")

    def _open(self) -> None:
        picker = LanguagePicker(self, self._code, self._extra)
        picker.picked.connect(self._on_picked)
        picker.destroyed.connect(self.closed)
        self.opened.emit()
        picker.open_below(self)

    def _on_picked(self, code: str) -> None:
        if code != self._code or self._shown:
            self.set_code(code)
            self.code_changed.emit(code)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        color = palette().target_soft if self._on_target else palette().soft
        draw_icon(painter, "chevron", QRectF(self.width() - 27, (self.height() - 16) / 2, 16, 16), color)
        painter.end()
