# coding=utf-8
"""界面主题样式（清爽绿白浅色主题，保证文字对比度与可读性）。"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QPalette

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"


def _asset(name: str) -> str:
    return str(ASSET_DIR / name).replace("\\", "/")


# 告警/提醒类文字统一使用的深琥珀色（白底对比度约 4.9:1）
WARNING_TEXT = "#9a5b00"

STYLE = """
* { font-family: "Microsoft YaHei", "Segoe UI", sans-serif; font-size: 13px; }
QWidget { color: #1c2b24; }
QMainWindow, QWidget#Root, QWidget#Content, QStackedWidget#Pages { background: #f4f8f5; }
QDialog, QMessageBox { background: #ffffff; }
QWidget#ScrollBody { background: transparent; }
QWidget#Sidebar { background: #ffffff; border-right: 1px solid #e0ebe5; }
QLabel { background: transparent; color: #1c2b24; }

/* 侧边栏 */
QLabel#Brand { color: #123c2d; font-size: 18px; font-weight: 700; }
QLabel#BrandSub { color: #667a70; font-size: 11px; }
QPushButton#NavButton {
    background: transparent; border: none; border-left: 3px solid transparent;
    border-radius: 8px; padding: 10px 12px; text-align: left;
    color: #3d5348; font-size: 14px;
}
QPushButton#NavButton:hover { background: #f1f8f4; color: #143d2e; }
QPushButton#NavButton:checked {
    background: #e4f4ec; color: #0f6a48; font-weight: 700;
    border-left: 3px solid #1a9c6c;
}

/* 文本层级 */
QLabel#PageTitle { color: #13261d; font-size: 21px; font-weight: 700; }
QLabel#SubText { color: #4f6359; }
QLabel#FieldLabel { color: #33493e; }
QLabel#CardTitle { color: #13261d; font-size: 15px; font-weight: 700; }
QLabel#PopupTitle { color: #b3261e; font-size: 18px; font-weight: 700; }
QLabel#Snapshot {
    background: #f2f7f4; border: 1px solid #d7e5de; border-radius: 10px;
    color: #5f7369; padding: 4px;
}
QLabel#ArmBadge {
    border-radius: 10px; padding: 3px 10px; font-size: 12px; font-weight: 600;
}
QLabel#ArmBadge[armed="true"] { background: #dff3e8; color: #0f5c3d; }
QLabel#ArmBadge[armed="false"] { background: #eef1ef; color: #4f6359; }

/* 卡片 */
QFrame#Card { background: #ffffff; border: 1px solid #dfeae4; border-radius: 12px; }

/* 按钮 */
QPushButton {
    background: #ffffff; border: 1px solid #c6d8cf; border-radius: 8px;
    padding: 7px 14px; color: #21362c; font-weight: 500;
}
QPushButton:hover { background: #f1f8f4; border-color: #93bfa9; color: #123c2d; }
QPushButton:pressed { background: #e2f1e9; border-color: #7fb39a; }
QPushButton:focus { border-color: #157a54; }
QPushButton:disabled { background: #f3f6f4; border-color: #e2eae6; color: #9aaba2; }
QPushButton#Primary {
    background: #157a54; border-color: #157a54; color: #ffffff; font-weight: 600;
}
QPushButton#Primary:hover { background: #116a48; border-color: #116a48; color: #ffffff; }
QPushButton#Primary:pressed { background: #0d573a; border-color: #0d573a; }
QPushButton#Primary:focus { border-color: #0a3f2a; }
QPushButton#Primary:disabled { background: #a9cdbd; border-color: #a9cdbd; color: #f4f9f6; }
QPushButton#Danger { background: #fff2f0; border-color: #efc3bc; color: #b3261e; }
QPushButton#Danger:hover { background: #ffe5e1; border-color: #df9f96; color: #8f1d16; }
QPushButton#Danger:pressed { background: #fbd6d1; }
QPushButton#Danger:disabled { background: #f8f3f2; border-color: #ecd9d6; color: #c2a29d; }

/* 输入控件 */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit,
QTextEdit, QPlainTextEdit {
    background: #ffffff; border: 1px solid #c6d8cf; border-radius: 8px;
    padding: 6px 9px; color: #1c2b24;
    selection-background-color: #157a54; selection-color: #ffffff;
}
QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover,
QDateEdit:hover, QTimeEdit:hover, QTextEdit:hover {
    border-color: #93bfa9;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
QDateEdit:focus, QTimeEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {
    border-color: #157a54; background: #fbfefc;
}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled, QDateEdit:disabled,
QTimeEdit:disabled, QTextEdit:disabled {
    background: #f3f6f4; color: #8c9d94; border-color: #dfe8e3;
}
QComboBox QAbstractItemView {
    background: #ffffff; border: 1px solid #c6d8cf; color: #1c2b24;
    selection-background-color: #e4f4ec; selection-color: #0f6a48;
    outline: none; padding: 4px;
}
QComboBox::drop-down, QDateEdit::drop-down, QTimeEdit::drop-down {
    border: none; width: 24px; background: transparent;
}
QComboBox::down-arrow, QDateEdit::down-arrow, QTimeEdit::down-arrow {
    image: url("__ICON_DOWN__"); width: 10px; height: 6px; margin-right: 8px;
}
QSpinBox::up-button, QSpinBox::down-button,
QTimeEdit::up-button, QTimeEdit::down-button {
    width: 20px; border: none; background: transparent;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QTimeEdit::up-button:hover, QTimeEdit::down-button:hover { background: #eef6f2; }
QSpinBox::up-arrow, QTimeEdit::up-arrow { image: url("__ICON_UP__"); width: 9px; height: 5px; }
QSpinBox::down-arrow, QTimeEdit::down-arrow { image: url("__ICON_DOWN__"); width: 9px; height: 5px; }

/* 日历弹层 */
QCalendarWidget QWidget { background: #ffffff; color: #1c2b24; alternate-background-color: #f4f8f5; }
QCalendarWidget QToolButton {
    background: transparent; color: #1c2b24; border: none; padding: 4px 8px; font-weight: 600;
}
QCalendarWidget QToolButton:hover { background: #e4f4ec; border-radius: 6px; }
QCalendarWidget QAbstractItemView:enabled {
    background: #ffffff; color: #1c2b24;
    selection-background-color: #157a54; selection-color: #ffffff; outline: none;
}
QCalendarWidget QAbstractItemView:disabled { color: #9fb0a7; }

/* 表格 */
QTableWidget {
    background: #ffffff; alternate-background-color: #f7fbf9; color: #1c2b24;
    border: 1px solid #dfeae4; border-radius: 10px; gridline-color: #edf3f0;
    outline: none; selection-background-color: #d9f0e4; selection-color: #103d2c;
}
QTableWidget::item { padding: 7px 8px; color: #1c2b24; border: none; }
QTableWidget::item:selected { background: #d9f0e4; color: #103d2c; }
QHeaderView::section {
    background: #eef6f1; color: #344c40; border: none;
    border-bottom: 1px solid #d6e6dd; padding: 8px 10px; font-weight: 600;
}
QTableCornerButton::section { background: #eef6f1; border: none; }

/* 滚动区与滚动条 */
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #c3d7cc; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #a3c1b1; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #c3d7cc; border-radius: 5px; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: #a3c1b1; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* 复选框与滑块 */
QCheckBox, QRadioButton { color: #21362c; spacing: 8px; background: transparent; }
QCheckBox::indicator {
    width: 16px; height: 16px; border-radius: 4px;
    border: 1px solid #a9c2b5; background: #ffffff;
}
QCheckBox::indicator:hover { border-color: #1a9c6c; }
QCheckBox::indicator:checked {
    background: #157a54; border-color: #157a54; image: url("__ICON_CHECK__");
}
QCheckBox::indicator:disabled { background: #f0f4f2; border-color: #d6e1db; }
QSlider::groove:horizontal { height: 4px; background: #d9e6df; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #1a9c6c; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: #157a54;
}
QSlider::handle:horizontal:hover { background: #116a48; }
QSplitter::handle { background: transparent; }

/* 提示与状态栏 */
QToolTip { background: #143d2e; color: #ffffff; border: 1px solid #143d2e; padding: 5px 8px; }
QStatusBar { background: #ffffff; color: #4f6359; border-top: 1px solid #e0ebe5; }
QStatusBar::item { border: none; }
QMessageBox QLabel { color: #1c2b24; }
QMessageBox QPushButton:default {
    background: #157a54; border-color: #157a54; color: #ffffff; font-weight: 600;
}
"""

STYLE = (
    STYLE.replace("__ICON_DOWN__", _asset("chevron-down.svg"))
    .replace("__ICON_UP__", _asset("chevron-up.svg"))
    .replace("__ICON_CHECK__", _asset("check.svg"))
)

STATUS_COLORS = {
    "running": "#12805a",
    "connecting": "#b26a00",
    "reconnecting": "#b26a00",
    "error": "#c0392b",
    "stopped": "#8a9991",
}


def apply_theme(app) -> None:
    """应用 Fusion 风格 + 浅色调色板 + 绿白样式表，避免系统深色模式下文字与背景撞色。"""
    app.setStyle("Fusion")
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f4f8f5"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#1c2b24"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f7fbf9"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#1c2b24"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#21362c"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#157a54"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#143d2e"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#7b8d84"))
    palette.setColor(QPalette.ColorRole.Link, QColor("#0f6a48"))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#8c9d94"))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
