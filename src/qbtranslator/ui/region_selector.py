"""
OCR için ekran bölgesi seçimi.

Her monitörün görüntüsü katman açılmadan alınır ve monitör başına ayrı bir
pencerede gösterilir. Farklı ölçekli monitörlerde koordinat çevirmeye gerek
kalmaz; seçim doğrudan o monitörün görüntüsünden kesilir.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from qbtranslator.i18n import t

MIN_SIZE = 12
SHADE = QColor(8, 14, 14, 150)
FRAME = QColor("#7cc9c3")


def crop(shot: QPixmap, rect: QRect) -> QPixmap:
    """Mantıksal koordinattaki seçimi görüntünün gerçek piksellerinden keser."""
    ratio = shot.devicePixelRatio()
    left, top = round(rect.left() * ratio), round(rect.top() * ratio)
    right = round((rect.left() + rect.width()) * ratio)
    bottom = round((rect.top() + rect.height()) * ratio)
    part = shot.copy(QRect(left, top, right - left, bottom - top))
    part.setDevicePixelRatio(1)
    return part


class ScreenOverlay(QWidget):
    selected = Signal(object)
    cancelled = Signal()

    def __init__(self, screen, shot: QPixmap) -> None:
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setCursor(Qt.CrossCursor)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self._shot = shot
        self._start: QPoint | None = None
        self._current: QPoint | None = None

    def selection(self) -> QRect:
        if self._start is None or self._current is None:
            return QRect()
        a, b = self._start, self._current
        # QRect.normalized() ters yönde sürüklemede kenar piksellerini dışarıda bırakır.
        corner = QPoint(min(a.x(), b.x()), min(a.y(), b.y()))
        opposite = QPoint(max(a.x(), b.x()), max(a.y(), b.y()))
        return QRect(corner, opposite).intersected(self.rect())

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._shot)
        area = self.selection()
        if area.isNull():
            painter.fillRect(self.rect(), SHADE)
        else:
            full = self.rect()
            bottom, right = area.y() + area.height(), area.x() + area.width()
            painter.fillRect(0, 0, full.width(), area.y(), SHADE)
            painter.fillRect(0, bottom, full.width(), full.height() - bottom, SHADE)
            painter.fillRect(0, area.y(), area.x(), area.height(), SHADE)
            painter.fillRect(right, area.y(), full.width() - right, area.height(), SHADE)
            painter.setPen(QPen(FRAME, 2))
            painter.drawRect(area)
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setPixelSize(18)
        painter.setFont(font)
        painter.drawText(
            QRect(0, 24, self.width(), 30),
            Qt.AlignCenter,
            f"{t('ocr.selection_hint')}   ({t('ocr.cancel_hint')})",
        )
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self.cancelled.emit()
        elif event.button() == Qt.LeftButton:
            self._start = self._current = event.position().toPoint()
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._start is not None:
            self._current = event.position().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton or self._start is None:
            return
        self._current = event.position().toPoint()
        area = self.selection()
        if area.width() < MIN_SIZE or area.height() < MIN_SIZE:
            self.cancelled.emit()
        else:
            self.selected.emit(crop(self._shot, area).toImage())

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.cancelled.emit()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        # Alt+F4 ile kapatılırsa seçim iptal sayılır; yoksa OCR kilitli kalırdı.
        self.cancelled.emit()
        super().closeEvent(event)


class RegionSelector(QObject):
    """Bütün monitörleri kaplar. selected: QImage; cancelled: vazgeçildi."""

    selected = Signal(object)
    cancelled = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._done = False
        self.overlays: list[ScreenOverlay] = []
        for screen in QGuiApplication.screens():
            overlay = ScreenOverlay(screen, screen.grabWindow(0))
            overlay.selected.connect(self._on_selected)
            overlay.cancelled.connect(self.cancel)
            self.overlays.append(overlay)

    def show(self) -> None:
        cursor = QCursor.pos()
        for overlay in self.overlays:
            overlay.show()
            overlay.raise_()
        for overlay in self.overlays:
            if overlay.geometry().contains(cursor):
                overlay.activateWindow()
                overlay.setFocus(Qt.OtherFocusReason)

    def _finish(self) -> bool:
        if self._done:
            return False
        self._done = True
        for overlay in self.overlays:
            overlay.hide()
            overlay.deleteLater()
        self.overlays = []
        return True

    def _on_selected(self, image) -> None:
        if self._finish():
            self.selected.emit(image)
            self.deleteLater()

    def cancel(self) -> None:
        if self._finish():
            self.cancelled.emit()
            self.deleteLater()
