# coding=utf-8
"""喊话话术预设管理：维护「名称 + 播报文本」，供摄像头绑定并在报警时自动播放。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from .. import db
from .widgets import form_label, page_hint


class PresetEditDialog(QDialog):
    """新增 / 编辑一条喊话话术。"""

    def __init__(self, preset: dict | None = None, parent=None):
        super().__init__(parent)
        self.preset = dict(preset or {})
        self.setWindowTitle("编辑话术" if preset else "新增话术")
        self.resize(520, 340)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.name_edit = QLineEdit(self.preset.get("name", ""))
        self.name_edit.setPlaceholderText("例如：提示离开")
        form.addRow(form_label("话术名称"), self.name_edit)

        self.content_edit = QTextEdit()
        self.content_edit.setPlaceholderText("例如：您已进入监控区域，请立即离开")
        self.content_edit.setPlainText(self.preset.get("content", ""))
        self.content_edit.setMinimumHeight(120)
        form.addRow(form_label("喊话内容"), self.content_edit)
        root.addLayout(form)

        root.addWidget(page_hint("报警触发时，话术内容会合成为语音并通过摄像头对讲喇叭播放。"))
        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(cancel_btn)
        save_btn = QPushButton("保存")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._save)
        buttons.addWidget(save_btn)
        root.addLayout(buttons)

    def _save(self) -> None:
        name = self.name_edit.text().strip()
        content = self.content_edit.toPlainText().strip()
        if not name:
            QMessageBox.warning(self, "提示", "请填写话术名称")
            return
        if not content:
            QMessageBox.warning(self, "提示", "请填写喊话内容")
            return
        self._data = {"name": name, "content": content}
        self.accept()

    def data(self) -> dict:
        return dict(getattr(self, "_data", {}))


class PresetManagerDialog(QDialog):
    """话术预设列表：新增、编辑、删除。"""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("喊话话术预设")
        self.resize(680, 460)
        self._presets: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        title = QLabel("话术预设")
        title.setObjectName("CardTitle")
        root.addWidget(title)
        root.addWidget(
            page_hint(
                "在这里维护常用的喊话文本。到「摄像头管理」编辑摄像头时，可为每路摄像头绑定不同话术，"
                "并开启「移动侦测报警时自动喊话」。"
            )
        )

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        add_btn = QPushButton("新增话术")
        add_btn.setObjectName("Primary")
        add_btn.clicked.connect(self.add_preset)
        toolbar.addWidget(add_btn)
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self.edit_preset)
        toolbar.addWidget(edit_btn)
        delete_btn = QPushButton("删除")
        delete_btn.setObjectName("Danger")
        delete_btn.clicked.connect(self.delete_preset)
        toolbar.addWidget(delete_btn)
        toolbar.addStretch(1)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["名称", "话术内容"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(True)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(lambda _: self.edit_preset())
        root.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_btn = QPushButton("完成")
        close_btn.setObjectName("Primary")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)

        self.reload()

    def reload(self) -> None:
        self._presets = db.list_presets()
        self.table.setRowCount(len(self._presets))
        for row, preset in enumerate(self._presets):
            name_item = QTableWidgetItem(preset.get("name", ""))
            name_item.setData(Qt.ItemDataRole.UserRole, int(preset["id"]))
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(preset.get("content", "")))
        self.table.resizeRowsToContents()

    def selected_preset(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._presets):
            return None
        return self._presets[row]

    def add_preset(self) -> None:
        dialog = PresetEditDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                db.add_preset(data["name"], data["content"])
                self.reload()
                self.changed.emit()

    def edit_preset(self) -> None:
        preset = self.selected_preset()
        if preset is None:
            QMessageBox.information(self, "提示", "请先选择一条话术")
            return
        dialog = PresetEditDialog(preset, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                db.update_preset(int(preset["id"]), data["name"], data["content"])
                self.reload()
                self.changed.emit()

    def delete_preset(self) -> None:
        preset = self.selected_preset()
        if preset is None:
            QMessageBox.information(self, "提示", "请先选择一条话术")
            return
        answer = QMessageBox.question(
            self,
            "删除确认",
            f"确定删除话术「{preset.get('name')}」？\n绑定了该话术的摄像头会自动关闭自动喊话。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        db.delete_preset(int(preset["id"]))
        self.reload()
        self.changed.emit()
