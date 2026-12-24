"""Ortak küçük bileşenler: düz metin etiketi, çizgi simgeler, seçim kutusu, bilgi şeridi."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from qbtranslator.core.textutil import plain_tooltip
from qbtranslator.ui.theme import palette

# 20x20 birimlik çizimler: ("line", noktalar), ("rect", x, y, w, h), ("circle", x, y, r)
# veya ("arc", x, y, r, başlangıç açısı, yay açısı). Qt SVG modülü pakete alınmaz.
_ICONS: dict[str, tuple] = {
    "copy": (("rect", 7, 7, 10, 10), ("line", (13, 7), (13, 3), (3, 3), (3, 13), (7, 13))),
    "speak": (
        ("line", (3, 8), (3, 12), (6, 12), (10, 15), (10, 5), (6, 8), (3, 8)),
        ("arc", 10, 10, 4, -50, 100),
        ("arc", 10, 10, 7, -50, 100),
    ),
    "save": (("line", (5, 3), (15, 3), (15, 17), (10, 13.5), (5, 17), (5, 3)),),
    "swap": (
        ("line", (3, 7), (16, 7), (12.5, 3.5)),
        ("line", (17, 13), (4, 13), (7.5, 16.5)),
    ),
    "close": (("line", (5, 5), (15, 15)), ("line", (15, 5), (5, 15))),
    "chevron": (("line", (6, 8), (10, 12), (14, 8)),),
    "settings": (
        ("line", (3, 6), (10, 6)),
        ("line", (14, 6), (17, 6)),
        ("circle", 12, 6, 2),
        ("line", (3, 14), (6, 14)),
        ("line", (10, 14), (17, 14)),
        ("circle", 8, 14, 2),
    ),
}


def draw_icon(painter: QPainter, name: str, rect: QRectF, color: str) -> None:
    scale = rect.width() / 20
    painter.save()
    painter.translate(rect.topLeft())
    painter.scale(scale, scale)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(QPen(QColor(color), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    for shape, *args in _ICONS[name]:
        if shape == "line":
            painter.drawPolyline(QPolygonF([QPointF(*point) for point in args]))
        elif shape == "rect":
            painter.drawRoundedRect(QRectF(*args), 1.6, 1.6)
        elif shape == "circle":
            x, y, radius = args
            painter.drawEllipse(QPointF(x, y), radius, radius)
        else:
            x, y, radius, start, span = args
            box = QRectF(x - radius, y - radius, radius * 2, radius * 2)
            painter.drawArc(box, start * 16, span * 16)
    painter.restore()


ICON_SIZE = 18
ICON_GAP = 4


def make_icon(name: str, color: str, gap: int = 0) -> QIcon:
    """gap: simge ile düğme yazısı arasında bırakılacak boşluk."""
    size = ICON_SIZE
    icon = QIcon()
    for ratio in (1.0, 1.5, 2.0):
        pixmap = QPixmap(round((size + gap) * ratio), round(size * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        draw_icon(painter, name, QRectF(0, 0, size, size), color)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def plain_label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    """
    HTML yorumlamayan etiket.

    QLabel varsayılan olarak HTML'i işler ve metindeki görsel adreslerini açar.
    """
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(wrap)
    if name:
        label.setObjectName(name)
    return label


def round_corners(window: QWidget, small: bool = False) -> None:
    """Windows 11'de köşeyi ve gölgeyi pencere yöneticisine çizdirir; 10'da etkisizdir."""
    corner_attribute, rounded, rounded_small = 33, 2, 3
    try:
        value = ctypes.c_int(rounded_small if small else rounded)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(int(window.winId())),
            corner_attribute,
            ctypes.byref(value),
            ctypes.sizeof(value),
        )
    except (AttributeError, OSError):
        pass


def set_state(widget: QWidget, name: str, value: str) -> None:
    """Stil sayfasındaki [ad="değer"] seçicisini günceller."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def separator() -> QFrame:
    line = QFrame()
    line.setObjectName("Line")
    line.setFixedHeight(1)
    return line


class IconButton(QPushButton):
    """Simgesi tema rengini izleyen düğme. text boşsa name erişilebilir ad olur."""

    def __init__(
        self, icon: str, name: str, text: str = "", style: str = "", role: str = "ink"
    ) -> None:
        super().__init__(text)
        self._icon_name = icon
        self._role = role
        self._color = ""
        self._gap = ICON_GAP if text else 0
        self.setIconSize(QSize(ICON_SIZE + self._gap, ICON_SIZE))
        self.setAccessibleName(name)
        self.setObjectName(style or ("" if text else "Icon"))
        if not text:
            self.setToolTip(name)
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        color = getattr(palette(), self._role)
        if color != self._color:
            self._color = color
            self.setIcon(make_icon(self._icon_name, color, self._gap))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.PaletteChange, QEvent.StyleChange):
            self._refresh_icon()


class SelectBox(QComboBox):
    """Okunu kendisi çizen ve fare tekerleğiyle yanlışlıkla değişmeyen seçim kutusu."""

    def __init__(self, items: list[tuple[str, object]]) -> None:
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        for label, value in items:
            self.addItem(label, value)

    def wheelEvent(self, event) -> None:
        event.ignore()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        box = QRectF(self.width() - 27, (self.height() - 16) / 2, 16, 16)
        draw_icon(painter, "chevron", box, palette().soft)
        painter.end()


class Banner(QFrame):
    """Pencerenin üstünde, işi bölmeyen tek satırlık bilgi şeridi."""

    accepted = Signal()
    dismissed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("Banner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 6, 16, 6)
        layout.setSpacing(8)
        self.label = plain_label(wrap=True)
        self.label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout.addWidget(self.label, 1)
        self.accept_button = QPushButton()
        self.accept_button.clicked.connect(lambda: self._finish(self.accepted))
        layout.addWidget(self.accept_button)
        self.dismiss_button = QPushButton()
        self.dismiss_button.setObjectName("Flat")
        self.dismiss_button.clicked.connect(lambda: self._finish(self.dismissed))
        layout.addWidget(self.dismiss_button)
        self.kind = ""
        self.hide()

    def ask(self, kind: str, text: str, accept: str, dismiss: str) -> None:
        self.kind = kind
        self.label.setText(text)
        self.accept_button.setText(accept)
        self.dismiss_button.setText(dismiss)
        self.show()

    def _finish(self, signal) -> None:
        self.hide()
        signal.emit()


class SettingRow(QWidget):
    """Ayar satırı: solda başlık ve açıklama, sağda denetim."""

    def __init__(self, title: str, control: QWidget, note: str = "") -> None:
        super().__init__()
        self.control = control
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(24)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(plain_label(title, "Strong", wrap=True))
        if note:
            texts.addWidget(plain_label(note, "Soft", wrap=True))
        layout.addLayout(texts, 1)
        layout.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
        if not control.accessibleName():
            control.setAccessibleName(title)
        if note:
            control.setAccessibleDescription(note)

    def mouseReleaseEvent(self, event) -> None:
        # Küçük kutuyu nişan almak gerekmesin; satırın tamamı tıklanabilir.
        if event.button() == Qt.LeftButton and isinstance(self.control, QCheckBox):
            if self.rect().contains(event.position().toPoint()) and self.control.isEnabled():
                self.control.click()
        super().mouseReleaseEvent(event)


class ElidedLabel(QLabel):
    """Sığmayan metni kısaltır, tamamını ipucunda gösterir."""

    def __init__(self) -> None:
        super().__init__()
        self.setTextFormat(Qt.PlainText)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._full = ""

    @property
    def full_text(self) -> str:
        return self._full

    def show_text(self, text: str) -> None:
        self._full = text
        self._fit()

    def _fit(self) -> None:
        line = " ".join(self._full.split())
        shown = self.fontMetrics().elidedText(line, Qt.ElideRight, max(20, self.width() - 4))
        self.setText(shown)
        self.setToolTip(plain_tooltip(self._full) if shown != line else "")
        self.setAccessibleName(self._full)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()
