# coding=utf-8
"""界面主题样式（深色）。"""
from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"


def _asset(name: str) -> str:
    return str(ASSET_DIR / name).replace("\\", "/")


STYLE = """
* { font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: 13px; }
QMainWindow, QDialog { background: #0f1318; }
QWidget#Root, QWidget#Content, QStackedWidget#Pages { background: #0f1318; }
QWidget#Sidebar { background: #141a21; border-right: 1px solid #232c36; }
QWidget#ScrollBody { background: transparent; }
QLabel, QCheckBox, QRadioButton { background: transparent; }
QLabel#Brand { color: #f2f6fa; font-size: 17px; font-weight: 700; }
QLabel#BrandSub { color: #6f7c8a; font-size: 11px; }
QLabel#PageTitle { color: #f2f6fa; font-size: 20px; font-weight: 600; }
QLabel#SubText { color: #8b98a6; }
QLabel#FieldLabel { color: #9aa7b4; }
QLabel#CardTitle { color: #f2f6fa; font-size: 15px; font-weight: 600; }
QLabel#PopupTitle { color: #ff7b72; font-size: 17px; font-weight: 700; }
QLabel#Snapshot { background: #0b0f13; border: 1px solid #232c36; border-radius: 8px; color: #5e6b78; }
QFrame#Card { background: #161d25; border: 1px solid #232c36; border-radius: 10px; }
QPushButton#NavButton {
    background: transparent; border: none; border-radius: 6px;
    padding: 10px 14px; text-align: left; color: #9aa7b4;
}
QPushButton#NavButton:hover { background: #1b232d; color: #e8eef5; }
QPushButton#NavButton:checked { background: #1f2a36; color: #4ea1ff; font-weight: 600; }
QPushButton {
    background: #202a35; border: 1px solid #2c3947; border-radius: 6px;
    padding: 6px 14px; color: #dbe3ec;
}
QPushButton:hover { background: #27333f; border-color: #3a4a5c; }
QPushButton:pressed { background: #1b242d; }
QPushButton:disabled { color: #5e6b78; border-color: #232c36; }
QPushButton#Primary { background: #2f80ed; border-color: #2f80ed; color: #ffffff; }
QPushButton#Primary:hover { background: #3d8ff5; }
QPushButton#Danger { color: #ff7b72; border-color: #4a2529; background: #241618; }
QPushButton#Danger:hover { background: #2d1b1e; }
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTextEdit {
    background: #111820; border: 1px solid #2c3947; border-radius: 6px;
    padding: 6px 8px; color: #e4ebf3; selection-background-color: #2f80ed;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {
    border-color: #2f80ed;
}
QComboBox QAbstractItemView {
    background: #161d25; border: 1px solid #2c3947;
    selection-background-color: #2f80ed; selection-color: #ffffff; outline: none;
}
QComboBox::drop-down, QDateEdit::drop-down {
    border: none; width: 22px; background: transparent;
}
QComboBox::down-arrow, QDateEdit::down-arrow {
    image: url("__ICON_DOWN__"); width: 10px; height: 6px; margin-right: 7px;
}
QSpinBox::up-button, QSpinBox::down-button {
    width: 18px; border: none; background: #1b232d;
}
QSpinBox::up-arrow { image: url("__ICON_UP__"); width: 9px; height: 5px; }
QSpinBox::down-arrow { image: url("__ICON_DOWN__"); width: 9px; height: 5px; }
QTableWidget {
    background: #141a21; alternate-background-color: #171f28;
    border: 1px solid #232c36; border-radius: 8px; gridline-color: #202832; outline: none;
}
QTableWidget::item { padding: 6px; }
QTableWidget::item:selected { background: #1f2f42; color: #ffffff; }
QHeaderView::section {
    background: #1b232d; color: #93a1b0; border: none;
    border-bottom: 1px solid #232c36; padding: 8px; font-weight: 600;
}
QTableCornerButton::section { background: #1b232d; border: none; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2c3947; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #3a4a5c; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #2c3947; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QCheckBox { color: #dbe3ec; spacing: 8px; }
QCheckBox::indicator {
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #3a4a5c; background: #111820;
}
QCheckBox::indicator:checked {
    background: #2f80ed; border-color: #2f80ed; image: url("__ICON_CHECK__");
}
QSlider::groove:horizontal { height: 4px; background: #232c36; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #2f80ed; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: #4ea1ff;
}
QSplitter::handle { background: transparent; }
QToolTip { background: #1b232d; color: #dbe3ec; border: 1px solid #2c3947; padding: 4px; }
QStatusBar { background: #141a21; color: #9aa7b4; border-top: 1px solid #232c36; }
"""

STYLE = (
    STYLE.replace("__ICON_DOWN__", _asset("chevron-down.svg"))
    .replace("__ICON_UP__", _asset("chevron-up.svg"))
    .replace("__ICON_CHECK__", _asset("check.svg"))
)

STATUS_COLORS = {
    "running": "#27ae60",
    "connecting": "#f2c94c",
    "reconnecting": "#f2c94c",
    "error": "#eb5757",
    "stopped": "#6b7684",
}