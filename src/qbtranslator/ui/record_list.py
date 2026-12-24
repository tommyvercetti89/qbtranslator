"""
Geçmiş ve kelimeler için iki sütunlu liste.

Yalnızca görünen satırlar çizilir; binlerce kayıtta da hızlı kalır.
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QModelIndex, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import QListView, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from qbtranslator.core.langs import fold_text
from qbtranslator.core.textutil import plain_tooltip
from qbtranslator.ui.theme import palette
from qbtranslator.ui.widgets import plain_label

ROW_HEIGHT = 46
META_WIDTH = 130


def one_line(text: str, limit: int = 300) -> str:
    return " ".join(text[: limit * 4].split())[:limit]


class RecordModel(QAbstractListModel):
    def __init__(self, source_key: str, meta_key: str, parent=None) -> None:
        super().__init__(parent)
        self.source_key = source_key
        self.meta_key = meta_key
        self.records: list[dict] = []

    def set_records(self, records: list[dict]) -> None:
        self.beginResetModel()
        self.records = records
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self.records)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid():
            return None
        record = self.records[index.row()]
        source, translation = record.get(self.source_key, ""), record.get("translation", "")
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            return f"{one_line(source)}: {one_line(translation)}"
        if role == Qt.ToolTipRole:
            return plain_tooltip(f"{source}\n\n{translation}")
        if role == Qt.UserRole:
            return record
        return None


class RecordDelegate(QStyledItemDelegate):
    def sizeHint(self, _option, _index) -> QSize:
        return QSize(200, ROW_HEIGHT)

    def paint(self, painter, option, index) -> None:
        colors = palette()
        model = index.model()
        record = index.data(Qt.UserRole)
        painter.save()
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(colors.selected))
        elif option.state & QStyle.State_MouseOver:
            painter.fillRect(option.rect, QColor(colors.hover))
        inner = option.rect.adjusted(12, 0, -12, 0)
        column = (inner.width() - META_WIDTH) // 2
        cells = (
            (0, column - 20, record.get(model.source_key, ""), colors.ink, False, Qt.AlignLeft),
            (column, column - 20, record.get("translation", ""), colors.link, True, Qt.AlignLeft),
            (2 * column, META_WIDTH, record.get(model.meta_key, ""), colors.soft, False, Qt.AlignRight),
        )
        for offset, width, text, color, strong, align in cells:
            font = QFont(option.font)
            font.setWeight(QFont.DemiBold if strong else QFont.Normal)
            painter.setFont(font)
            painter.setPen(QColor(color))
            box = QRect(inner.left() + offset, inner.top(), width, inner.height())
            line = painter.fontMetrics().elidedText(one_line(text), Qt.ElideRight, width)
            painter.drawText(box, int(align | Qt.AlignVCenter), line)
        painter.setPen(QColor(colors.line))
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        painter.restore()


class RecordList(QWidget):
    """Aranabilir kayıt listesi. Boşken açıklama gösterir."""

    def __init__(self, source_key: str, meta_key: str, name: str, empty: str, no_match: str) -> None:
        super().__init__()
        self._empty, self._no_match = empty, no_match
        self._all: list[dict] = []
        self._folded: dict[str, str] = {}
        self._query = ""
        self.model = RecordModel(source_key, meta_key, self)
        self.view = QListView()
        self.view.setModel(self.model)
        self.view.setItemDelegate(RecordDelegate(self.view))
        self.view.setUniformItemSizes(True)
        self.view.setMouseTracking(True)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setAccessibleName(name)
        self.message = plain_label(name="Soft", wrap=True)
        self.message.setContentsMargins(12, 12, 12, 12)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.message)
        layout.addWidget(self.view, 1)

    def _key(self, record: dict) -> str:
        record_id = record.get("id", "")
        folded = self._folded.get(record_id)
        if folded is None:
            folded = fold_text(
                f"{record.get(self.model.source_key, '')} {record.get('translation', '')}"
            )
            self._folded[record_id] = folded
        return folded

    def set_records(self, records: list[dict]) -> None:
        self._all = list(records)
        if len(self._folded) > 2 * len(self._all) + 100:
            self._folded.clear()
        self._apply()

    def search(self, query: str) -> None:
        self._query = fold_text(query.strip())
        self._apply()

    def _apply(self) -> None:
        selected = self.current()
        shown = [r for r in self._all if self._query in self._key(r)] if self._query else self._all
        self.model.set_records(shown)
        self.message.setVisible(not shown)
        self.message.setText(self._no_match if self._all else self._empty)
        if selected in shown:
            self.select(shown.index(selected))

    def current(self) -> dict | None:
        index = self.view.currentIndex()
        return index.data(Qt.UserRole) if index.isValid() else None

    def select(self, row: int) -> None:
        self.view.setCurrentIndex(self.model.index(row, 0))

    def count(self) -> int:
        return self.model.rowCount()
