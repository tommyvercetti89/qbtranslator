"""
Açık ve koyu tema.

Tasarım kuralı: kaynak metin nötr zeminde, çeviri turkuaz zeminde durur.
Yalnızca düz renk kullanılır; saydamlık, bulanıklık ve gölge çizdirilmez.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from qbtranslator.core.paths import ASSETS_DIR

# "Segoe UI Variable Text" yalnızca Windows 11'de vardır.
FONT_FAMILIES = ("Segoe UI Variable Text", "Segoe UI")
FONT_SIZE = 15


@dataclass(frozen=True)
class Palette:
    dark: bool
    ground: str
    source: str
    ink: str
    soft: str
    faint: str
    line: str
    field: str
    active: str
    hover: str
    primary: str
    on_primary: str
    target: str
    target_deep: str
    on_target: str
    target_soft: str
    link: str
    selected: str
    danger: str
    ok: str


LIGHT = Palette(
    dark=False,
    ground="#f1f4f2",
    source="#ffffff",
    ink="#12201f",
    soft="#55615f",
    faint="#6b7774",
    line="#d5dcd9",
    field="#aab8b4",
    active="#dde5e1",
    hover="#e6ece9",
    primary="#12201f",
    on_primary="#ffffff",
    target="#0c5c5e",
    target_deep="#0a4b4d",
    on_target="#ffffff",
    target_soft="#c3e4e1",
    link="#0c5c5e",
    selected="#dcebe9",
    danger="#a3261d",
    ok="#0c5c5e",
)

DARK = Palette(
    dark=True,
    ground="#111514",
    source="#191e1d",
    ink="#edf2f0",
    soft="#a3b0ac",
    faint="#84918d",
    line="#29302e",
    field="#4a5552",
    active="#29302e",
    hover="#222827",
    primary="#edf2f0",
    on_primary="#111514",
    target="#0d4547",
    target_deep="#093436",
    on_target="#f3fbfa",
    target_soft="#a9d3cf",
    link="#7cc9c3",
    selected="#16383a",
    danger="#ff9b8f",
    ok="#7cc9c3",
)

_current = LIGHT


def palette() -> Palette:
    """Etkin tema renkleri. Elle çizim yapan bileşenler her çizimde buradan okur."""
    return _current


def apply_theme(app: QApplication, preference: str) -> Palette:
    """Temayı uygular. preference: "system", "light" veya "dark"."""
    global _current
    hints = app.styleHints()
    wanted = {
        "light": Qt.ColorScheme.Light,
        "dark": Qt.ColorScheme.Dark,
    }.get(preference, Qt.ColorScheme.Unknown)
    # Yerel pencere başlığı ve sistem iletişim kutuları da aynı temaya uyar.
    hints.setColorScheme(wanted)
    dark = preference == "dark" or (
        preference != "light" and hints.colorScheme() == Qt.ColorScheme.Dark
    )
    _current = DARK if dark else LIGHT
    app.setPalette(_qt_palette(_current))
    app.setStyleSheet(build_qss(_current))
    return _current


def _qt_palette(p: Palette) -> QPalette:
    result = QPalette()
    for role, color in (
        (QPalette.Window, p.ground),
        (QPalette.WindowText, p.ink),
        (QPalette.Base, p.source),
        (QPalette.AlternateBase, p.ground),
        (QPalette.Text, p.ink),
        (QPalette.Button, p.ground),
        (QPalette.ButtonText, p.ink),
        (QPalette.ToolTipBase, p.source),
        (QPalette.ToolTipText, p.ink),
        (QPalette.PlaceholderText, p.faint),
        (QPalette.Highlight, p.target),
        (QPalette.HighlightedText, p.on_target),
        (QPalette.Link, p.link),
    ):
        result.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        result.setColor(QPalette.Disabled, role, QColor(p.faint))
    return result


def build_qss(p: Palette) -> str:
    # Windows teması değişince Qt liste ve menü yazı tiplerini sistemden yeniden okur;
    # stil sayfasındaki yazı tipi bundan etkilenmez.
    families = ", ".join(f'"{name}"' for name in FONT_FAMILIES)
    check = (ASSETS_DIR / "check.png").as_posix()
    return f"""
QWidget {{ color: {p.ink}; font-family: {families}; font-size: {FONT_SIZE}px; }}
QMainWindow, QDialog, QMessageBox, QWidget#Root {{ background: {p.ground}; }}
QWidget#Popup {{ background: {p.field}; }}
QLabel {{ background: transparent; }}
QLabel#Title {{ font-size: 25px; font-weight: 600; }}
QLabel#Strong {{ font-weight: 600; }}
QLabel#Soft {{ color: {p.soft}; }}
QLabel[tone="error"], QLabel#Soft[tone="error"] {{ color: {p.danger}; }}
QLabel[tone="ok"], QLabel#Soft[tone="ok"] {{ color: {p.ok}; }}

QFrame#Line {{ background: {p.line}; border: none; }}
QFrame#Banner {{ background: {p.selected}; }}

QPushButton {{
    min-height: 26px; padding: 7px 15px; border-radius: 8px;
    background: transparent; border: 1px solid {p.field};
}}
QPushButton:hover {{ background: {p.hover}; }}
QPushButton:pressed {{ background: {p.active}; }}
QPushButton:focus {{ border-color: {p.link}; }}
QPushButton:disabled {{ color: {p.faint}; border-color: {p.line}; }}
QPushButton#Primary {{
    background: {p.primary}; color: {p.on_primary};
    border-color: {p.primary}; font-weight: 600;
}}
QPushButton#Primary:disabled {{ background: {p.active}; color: {p.faint}; border-color: {p.active}; }}
QPushButton#Flat, QPushButton#Nav, QPushButton#Icon, QPushButton#Side {{ border-color: transparent; }}
QPushButton#Flat:focus, QPushButton#Nav:focus, QPushButton#Icon:focus,
QPushButton#Side:focus, QPushButton#Recent:focus {{ border-color: {p.link}; }}
QPushButton#Icon {{ padding: 7px; min-width: 24px; }}
QPushButton#Nav {{ color: {p.soft}; }}
QPushButton#Nav:checked, QPushButton#Icon:checked {{ background: {p.active}; color: {p.ink}; }}
QPushButton#Side {{ text-align: left; }}
QPushButton#Side:checked {{ background: {p.target}; color: {p.on_target}; font-weight: 600; }}
QPushButton#Select {{ text-align: left; padding: 7px 34px 7px 11px; }}
QPushButton[arrow="true"] {{ padding-right: 34px; }}
QPushButton#Recent {{ border-color: transparent; padding: 0; min-height: 52px; }}
QPushButton#Link {{ border: none; padding: 7px 0; color: {p.link}; }}
QPushButton#Link:hover {{ text-decoration: underline; background: transparent; }}
QPushButton#Danger {{ color: {p.danger}; }}

QWidget#SourcePane {{ background: {p.source}; }}
QWidget#TargetPane {{ background: {p.target}; }}
QWidget#TargetPane QLabel {{ color: {p.target_soft}; }}
QWidget#TargetPane QPushButton {{
    color: {p.on_target}; background: {p.target_deep}; border-color: {p.target_deep};
}}
QWidget#TargetPane QPushButton:hover {{ border-color: {p.target_soft}; }}
QWidget#TargetPane QPushButton:focus {{ border-color: {p.on_target}; }}
QWidget#TargetPane QPushButton:disabled {{ color: {p.target_soft}; background: {p.target}; }}
QWidget#TargetPane QPushButton#Main {{
    background: {p.on_target}; color: {p.target_deep}; border-color: {p.on_target}; font-weight: 600;
}}
QWidget#TargetPane QPushButton#Main:disabled {{
    background: {p.target}; color: {p.target_soft}; border-color: {p.target_deep};
}}
QWidget#TargetPane QPushButton#Plain {{ background: transparent; border-color: transparent; }}
QWidget#TargetPane QPushButton#Plain:focus {{ border-color: {p.target_soft}; }}

QPlainTextEdit#SourceText, QPlainTextEdit#TargetText {{ border: none; background: transparent; padding: 0; }}
QPlainTextEdit#SourceText {{ font-size: 20px; }}
QPlainTextEdit#TargetText {{
    color: {p.on_target}; font-size: 24px; font-weight: 500;
    selection-background-color: {p.on_target}; selection-color: {p.target_deep};
}}
QPlainTextEdit#TargetText[long="true"] {{ font-size: 18px; }}

QLabel#PopupSource {{ font-size: 16px; font-weight: 500; }}
QWidget#TargetPane QLabel#PopupResult {{ color: {p.on_target}; font-size: 24px; font-weight: 600; }}
QWidget#TargetPane QLabel#PopupResult[long="true"] {{ font-size: 17px; font-weight: 500; }}

QLineEdit, QSpinBox, QComboBox {{
    min-height: 26px; padding: 7px 11px; border: 1px solid {p.field}; border-radius: 8px;
    background: {p.source}; selection-background-color: {p.target}; selection-color: {p.on_target};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {p.link}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {p.faint}; border-color: {p.line}; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox QAbstractItemView {{
    background: {p.source}; border: 1px solid {p.field}; outline: 0; padding: 4px;
    selection-background-color: {p.selected}; selection-color: {p.ink};
}}

QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{
    width: 20px; height: 20px; border-radius: 5px; border: 1px solid {p.field}; background: {p.source};
}}
QCheckBox::indicator:focus {{ border-color: {p.link}; }}
QCheckBox::indicator:checked {{ background: {p.target}; border-color: {p.target}; image: url("{check}"); }}

QRadioButton {{ spacing: 8px; }}
QRadioButton::indicator {{
    width: 14px; height: 14px; border-radius: 8px; border: 1px solid {p.field}; background: {p.source};
}}
QRadioButton::indicator:checked {{
    width: 6px; height: 6px; border: 5px solid {p.link}; background: {p.source};
}}
QRadioButton::indicator:focus {{ border-color: {p.link}; }}

QFrame#Option {{ border-radius: 8px; }}
QFrame#Option[on="true"] {{ background: {p.selected}; }}

QListView, QListWidget {{ background: transparent; border: none; outline: 0; }}
QFrame#Picker {{ background: {p.source}; border: 1px solid {p.field}; }}
QFrame#Picker QListWidget::item {{ padding: 8px 10px; border-radius: 6px; }}
QFrame#Picker QListWidget::item:hover {{ background: {p.hover}; }}
QFrame#Picker QListWidget::item:selected {{ background: {p.selected}; color: {p.ink}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget#Page {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p.field}; min-height: 28px; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QWidget#TargetPane QScrollBar::handle:vertical {{ background: {p.target_soft}; }}
QToolTip {{ background: {p.source}; color: {p.ink}; border: 1px solid {p.field}; padding: 6px; }}
"""
