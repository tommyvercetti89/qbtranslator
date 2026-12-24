"""Yeni PySide6 iletişim kutuları ve yardımcı bileşen testleri."""

from __future__ import annotations

import unittest

from PySide6.QtCore import QEvent, QPointF, QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from qbtranslator import i18n
from qbtranslator.ui.hotkey_dialog import HotkeyCaptureDialog, key_to_token
from qbtranslator.ui.language_picker import LanguageButton, LanguagePicker
from qbtranslator.ui.region_selector import RegionSelector, crop
from qbtranslator.ui.study_dialog import StudyDialog


class FakeApp:
    def __init__(self) -> None:
        self.copied: list[str] = []
        self.spoken: list[str] = []

    def copy_text(self, text: str) -> None:
        self.copied.append(text)

    def speak_text(self, text: str) -> bool:
        self.spoken.append(text)
        return False


def _key(key: int, modifiers: Qt.KeyboardModifier = Qt.NoModifier) -> QKeyEvent:
    return QKeyEvent(QEvent.KeyPress, key, modifiers)


class HotkeyDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_key_token_mapping(self) -> None:
        self.assertEqual(key_to_token(Qt.Key_A), "a")
        self.assertEqual(key_to_token(Qt.Key_7), "7")
        self.assertEqual(key_to_token(Qt.Key_F12), "f12")
        self.assertEqual(key_to_token(Qt.Key_Space), "space")
        self.assertIsNone(key_to_token(Qt.Key_Escape))
        self.assertIsNone(key_to_token(Qt.Key_Menu))

    def test_captures_combination(self) -> None:
        dialog = HotkeyCaptureDialog(None)
        try:
            dialog.keyPressEvent(_key(Qt.Key_T, Qt.ControlModifier | Qt.ShiftModifier))
            self.assertEqual(dialog.spec, "ctrl+shift+t")
            self.assertTrue(dialog.save_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_bare_key_is_rejected(self) -> None:
        dialog = HotkeyCaptureDialog(None)
        try:
            dialog.keyPressEvent(_key(Qt.Key_T))
            self.assertEqual(dialog.spec, "")
            self.assertFalse(dialog.save_button.isEnabled())
        finally:
            dialog.deleteLater()

    def test_escape_cancels_dialog(self) -> None:
        dialog = HotkeyCaptureDialog(None)
        try:
            dialog.keyPressEvent(_key(Qt.Key_Escape))
            self.assertEqual(dialog.result(), 0)
        finally:
            dialog.deleteLater()


class LanguagePickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        i18n.set_language("tr")

    def _codes(self, picker: LanguagePicker) -> list[str]:
        return [picker.list.item(row).data(Qt.UserRole) for row in range(picker.list.count())]

    def test_accent_insensitive_search_and_enter(self) -> None:
        i18n.set_language("tr")
        picker = LanguagePicker(None, "en")
        picked: list[str] = []
        picker.picked.connect(picked.append)
        self.assertEqual(picker.list.currentItem().text(), "İngilizce")
        picker.search.setText("turkce")
        self.assertEqual(self._codes(picker)[0], "tr")
        picker.search.returnPressed.emit()
        self.assertEqual(picked, ["tr"])

    def test_no_match_picks_nothing(self) -> None:
        picker = LanguagePicker(None, "en")
        picked: list[str] = []
        picker.picked.connect(picked.append)
        picker.search.setText("zzzzzz")
        picker.search.returnPressed.emit()
        self.assertEqual((picker.list.count(), picked), (0, []))
        picker.close()

    def test_arrow_keys_move_the_selection_while_typing(self) -> None:
        picker = LanguagePicker(None, "")
        for key, row in ((Qt.Key_Down, 1), (Qt.Key_Down, 2), (Qt.Key_Up, 1)):
            QApplication.sendEvent(picker.search, _key(key))
            self.assertEqual(picker.list.currentRow(), row)
        picker.close()

    def test_button_reports_only_user_choices(self) -> None:
        i18n.set_language("en")
        button = LanguageButton("Source", "auto", (("Auto-detect", "auto"),))
        changes: list[str] = []
        button.code_changed.connect(changes.append)
        button.set_code("auto", detected="de")
        self.assertEqual((button.text(), button.code), ("German (detected)", "auto"))
        self.assertEqual(changes, [])
        # Algılanan dil gösterilirken yeniden "otomatik" seçmek de geçerli bir seçimdir.
        button._on_picked("auto")
        button._on_picked("auto")
        self.assertEqual(changes, ["auto"])
        self.assertEqual(button.text(), "Auto-detect")
        button.deleteLater()


class StudyDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        i18n.set_language("tr")
        self.words = [
            {
                "word": "merhaba",
                "translation": "hello",
                "source_lang": "tr",
                "target_lang": "en",
            },
            {
                "word": "kitap",
                "translation": "book",
                "source_lang": "tr",
                "target_lang": "en",
            },
        ]

    def test_reveal_and_navigation(self) -> None:
        dialog = StudyDialog(None, FakeApp(), self.words)
        try:
            self.assertEqual(dialog.word.text(), "merhaba")
            self.assertNotEqual(dialog.translation.text(), "hello")
            dialog._reveal()
            self.assertEqual(dialog.translation.text(), "hello")
            dialog._next()
            self.assertEqual(dialog.word.text(), "kitap")
            self.assertNotEqual(dialog.translation.text(), "book")
            dialog._previous()
            self.assertEqual(dialog.word.text(), "merhaba")
        finally:
            dialog.deleteLater()

    def test_keyboard_shortcuts(self) -> None:
        dialog = StudyDialog(None, FakeApp(), self.words)
        try:
            dialog.keyPressEvent(_key(Qt.Key_Space))
            self.assertEqual(dialog.translation.text(), "hello")
            dialog.keyPressEvent(_key(Qt.Key_Right))
            self.assertEqual(dialog.index, 1)
            dialog.keyPressEvent(_key(Qt.Key_Left))
            self.assertEqual(dialog.index, 0)
        finally:
            dialog.deleteLater()

    def test_empty_word_list(self) -> None:
        dialog = StudyDialog(None, FakeApp(), [])
        try:
            self.assertEqual(dialog.word.text(), i18n.t("words.study_empty"))
            self.assertFalse(dialog.reveal_button.isEnabled())
        finally:
            dialog.deleteLater()


class RegionSelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.selector = RegionSelector()
        self.events: list = []
        self.selector.cancelled.connect(lambda: self.events.append("cancelled"))
        self.selector.selected.connect(self.events.append)

    def tearDown(self) -> None:
        self.selector.cancel()

    def _mouse(self, overlay, name: str, x: int, y: int, button=Qt.LeftButton) -> None:
        kind = {
            "press": QEvent.MouseButtonPress,
            "move": QEvent.MouseMove,
            "release": QEvent.MouseButtonRelease,
        }[name]
        point = QPointF(x, y)
        event = QMouseEvent(kind, point, point, button, button, Qt.NoModifier)
        getattr(overlay, f"mouse{name.capitalize()}Event")(event)

    def test_every_screen_has_an_overlay(self) -> None:
        screens = QGuiApplication.screens()
        self.assertEqual(
            [o.geometry() for o in self.selector.overlays], [s.geometry() for s in screens]
        )

    def test_drag_returns_the_selected_pixels(self) -> None:
        overlay = self.selector.overlays[0]
        self._mouse(overlay, "press", 110, 120)
        self._mouse(overlay, "move", 60, 70)
        self._mouse(overlay, "release", 10, 20)
        self.assertEqual(len(self.events), 1)
        self.assertEqual((self.events[0].width(), self.events[0].height()), (101, 101))
        self.assertEqual(self.selector.overlays, [])

    def test_small_drag_right_click_escape_and_close_cancel(self) -> None:
        for action in (
            lambda o: (self._mouse(o, "press", 10, 10), self._mouse(o, "release", 14, 14)),
            lambda o: self._mouse(o, "press", 10, 10, Qt.RightButton),
            lambda o: o.keyPressEvent(_key(Qt.Key_Escape)),
            lambda o: o.close(),
        ):
            self.selector = RegionSelector()
            events: list[str] = []
            self.selector.cancelled.connect(lambda events=events: events.append("cancelled"))
            self.selector.show()
            action(self.selector.overlays[0])
            self.assertEqual(events, ["cancelled"])

    def test_crop_uses_physical_pixels_on_scaled_screens(self) -> None:
        shot = QPixmap(300, 150)
        shot.setDevicePixelRatio(1.5)
        shot.fill(QColor("white"))
        painter = QPainter(shot)
        painter.fillRect(QRect(20, 20, 40, 20), QColor("red"))
        painter.end()
        part = crop(shot, QRect(20, 20, 40, 20))
        self.assertEqual((part.width(), part.height(), part.devicePixelRatio()), (60, 30, 1.0))
        image = part.toImage()
        for x, y in ((0, 0), (59, 29)):
            self.assertEqual(image.pixelColor(x, y).name(), "#ff0000")


if __name__ == "__main__":
    unittest.main()
