# coding=utf-8
"""布防时段设置：按摄像头维护「星期 + 起止时间」规则，服务端据此判定是否处理报警。"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QTime, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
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
    QTimeEdit,
    QVBoxLayout,
)

from .. import db, schedule
from .widgets import form_label, page_hint

DAY_NAMES = schedule.WEEKDAY_SHORT


def _repolish(widget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class ArmRuleDialog(QDialog):
    """新增 / 编辑一条布防时段规则。"""

    def __init__(self, rule: dict | None = None, parent=None):
        super().__init__(parent)
        self.rule = dict(rule or {})
        self.setWindowTitle("编辑布防时段" if rule else "新增布防时段")
        self.resize(540, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        title = QLabel(self.windowTitle())
        title.setObjectName("CardTitle")
        root.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.name_edit = QLineEdit(self.rule.get("name", ""))
        self.name_edit.setPlaceholderText("例如：营业时间（可不填）")
        form.addRow(form_label("时段名称"), self.name_edit)

        # 星期选择：快捷按钮 + 7 个复选框
        days_box = QVBoxLayout()
        days_box.setSpacing(8)
        quick_row = QHBoxLayout()
        quick_row.setSpacing(6)
        for text, days in (
            ("每天", range(7)),
            ("工作日", range(5)),
            ("周末", (5, 6)),
            ("全不选", ()),
        ):
            btn = QPushButton(text)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, value=tuple(days): self._set_days(value))
            quick_row.addWidget(btn)
        quick_row.addStretch(1)
        days_box.addLayout(quick_row)

        checks_row = QHBoxLayout()
        checks_row.setSpacing(10)
        selected = schedule.parse_days(self.rule.get("days", "0,1,2,3,4,5,6"))
        if not self.rule:
            selected = set(range(7))
        self.day_checks: list[QCheckBox] = []
        for index, name in enumerate(DAY_NAMES):
            cb = QCheckBox(name)
            cb.setChecked(index in selected)
            self.day_checks.append(cb)
            checks_row.addWidget(cb)
        checks_row.addStretch(1)
        days_box.addLayout(checks_row)
        form.addRow(form_label("重复星期"), days_box)

        time_box = QVBoxLayout()
        time_box.setSpacing(8)
        self.full_day_check = QCheckBox("全天（24 小时）")
        is_full = bool(self.rule) and int(self.rule.get("start_min") or 0) == 0 and int(
            self.rule.get("end_min") or 0
        ) >= schedule.DAY_MINUTES
        self.full_day_check.setChecked(is_full)
        self.full_day_check.toggled.connect(self._on_full_day_toggled)
        time_box.addWidget(self.full_day_check)

        clock_row = QHBoxLayout()
        clock_row.setSpacing(8)
        self.start_edit = QTimeEdit()
        self.start_edit.setDisplayFormat("HH:mm")
        self.end_edit = QTimeEdit()
        self.end_edit.setDisplayFormat("HH:mm")
        for edit in (self.start_edit, self.end_edit):
            edit.setMinimumHeight(34)
        start_min = int(self.rule.get("start_min") or 0)
        end_min = int(self.rule.get("end_min") or 600)
        if is_full:
            start_min, end_min = 0, 0
        self.start_edit.setTime(QTime(start_min // 60 % 24, start_min % 60))
        self.end_edit.setTime(QTime(end_min // 60 % 24, end_min % 60))
        self.start_edit.timeChanged.connect(self._update_time_hint)
        self.end_edit.timeChanged.connect(self._update_time_hint)
        clock_row.addWidget(self.start_edit)
        clock_row.addWidget(QLabel("至"))
        clock_row.addWidget(self.end_edit)
        clock_row.addStretch(1)
        time_box.addLayout(clock_row)

        self.time_hint = QLabel("")
        self.time_hint.setObjectName("SubText")
        self.time_hint.setWordWrap(True)
        time_box.addWidget(self.time_hint)
        form.addRow(form_label("起止时间"), time_box)

        self.enabled_check = QCheckBox("启用该时段")
        self.enabled_check.setChecked(bool(self.rule.get("enabled", 1)))
        form.addRow(form_label("状态"), self.enabled_check)
        root.addLayout(form)

        root.addWidget(
            page_hint(
                "星期按时段开始当天计算：例如周五 22:00 - 周六 06:00，只需勾选周五并设置跨夜时间。"
            )
        )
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

        self._on_full_day_toggled(is_full)

    def _set_days(self, days) -> None:
        chosen = set(days)
        for index, cb in enumerate(self.day_checks):
            cb.setChecked(index in chosen)

    def _on_full_day_toggled(self, checked: bool) -> None:
        self.start_edit.setEnabled(not checked)
        self.end_edit.setEnabled(not checked)
        self._update_time_hint()

    def _update_time_hint(self, *_args) -> None:
        if not hasattr(self, "time_hint"):
            return
        if self.full_day_check.isChecked():
            self.time_hint.setText("全天 24 小时，从 00:00 到 24:00。")
            return
        start = self.start_edit.time()
        end = self.end_edit.time()
        start_min = start.hour() * 60 + start.minute()
        end_min = end.hour() * 60 + end.minute()
        if start_min == end_min:
            self.time_hint.setText("开始与结束时间相同，请调整时间，或勾选「全天」。")
        elif end_min < start_min:
            self.time_hint.setText(
                f"结束早于开始，视为跨夜：{schedule.format_clock(start_min)} 至次日"
                f" {schedule.format_clock(end_min)}。"
            )
        else:
            self.time_hint.setText(
                f"当日 {schedule.format_clock(start_min)} - {schedule.format_clock(end_min)}。"
            )

    def _save(self) -> None:
        days = [index for index, cb in enumerate(self.day_checks) if cb.isChecked()]
        if not days:
            QMessageBox.warning(self, "提示", "请至少选择一个星期")
            return
        if self.full_day_check.isChecked():
            start_min, end_min = 0, schedule.DAY_MINUTES
        else:
            start = self.start_edit.time()
            end = self.end_edit.time()
            start_min = start.hour() * 60 + start.minute()
            end_min = end.hour() * 60 + end.minute()
            if start_min == end_min:
                QMessageBox.warning(
                    self, "提示", "开始与结束时间不能相同；如需全天请勾选「全天（24 小时）」"
                )
                return
        self._data = {
            "name": self.name_edit.text().strip(),
            "days": days,
            "start_min": start_min,
            "end_min": end_min,
            "enabled": self.enabled_check.isChecked(),
        }
        self.accept()

    def data(self) -> dict:
        return dict(getattr(self, "_data", {}))


class ScheduleDialog(QDialog):
    """某路摄像头的布防时段列表：新增、编辑、删除、恢复全天布防。"""

    changed = Signal()

    def __init__(self, camera: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)
        self.camera_id = int(self.camera["id"])
        self._rules: list[dict] = []
        self.setWindowTitle(f"布防时段 - {self.camera.get('name') or ''}")
        self.resize(780, 540)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(10)
        title = QLabel(self.camera.get("name") or "布防时段")
        title.setObjectName("CardTitle")
        header.addWidget(title)
        self.status_badge = QLabel("")
        self.status_badge.setObjectName("ArmBadge")
        header.addWidget(self.status_badge)
        header.addStretch(1)
        root.addLayout(header)

        self.status_detail = QLabel("")
        self.status_detail.setObjectName("SubText")
        self.status_detail.setWordWrap(True)
        root.addWidget(self.status_detail)

        root.addWidget(
            page_hint(
                "未添加时段时默认「全天布防」；一旦存在启用中的时段，该系统只在时段内记录报警、"
                "语音播报、弹窗和自动喊话，其余时间的事件会被直接忽略。"
            )
        )

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        add_btn = QPushButton("新增时段")
        add_btn.setObjectName("Primary")
        add_btn.clicked.connect(self.add_rule)
        toolbar.addWidget(add_btn)

        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self.edit_rule)
        toolbar.addWidget(edit_btn)

        delete_btn = QPushButton("删除")
        delete_btn.setObjectName("Danger")
        delete_btn.clicked.connect(self.delete_rule)
        toolbar.addWidget(delete_btn)

        toolbar.addStretch(1)
        reset_btn = QPushButton("恢复全天布防")
        reset_btn.setToolTip("清空该摄像头的所有时段规则，恢复为全天布防")
        reset_btn.clicked.connect(self.reset_rules)
        toolbar.addWidget(reset_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["时段名称", "重复星期", "起止时间", "启用"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        header_view = self.table.horizontalHeader()
        header_view.setMinimumSectionSize(80)
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header_view.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.doubleClicked.connect(lambda _: self.edit_rule())
        root.addWidget(self.table, 1)

        self.empty_label = QLabel("尚未设置时段规则，当前为全天布防。")
        self.empty_label.setObjectName("SubText")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.empty_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close_btn = QPushButton("完成")
        close_btn.setObjectName("Primary")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        root.addLayout(buttons)

        # 定时刷新当前布防状态，跨过时段边界后无需重开窗口
        self._timer = QTimer(self)
        self._timer.setInterval(20000)
        self._timer.timeout.connect(self._refresh_status)
        self._timer.start()

        self.reload()

    # ---------------- 数据 ----------------

    def reload(self) -> None:
        self._rules = db.list_arm_rules(self.camera_id)
        self.table.setRowCount(len(self._rules))
        for row, rule in enumerate(self._rules):
            name_item = QTableWidgetItem((rule.get("name") or "").strip() or "—")
            name_item.setData(Qt.ItemDataRole.UserRole, int(rule["id"]))
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(schedule.format_days(rule.get("days"))))
            self.table.setItem(row, 2, QTableWidgetItem(schedule.format_time(rule)))
            self.table.setItem(row, 3, QTableWidgetItem("是" if rule.get("enabled", 1) else "否"))
        self.table.setVisible(bool(self._rules))
        self.empty_label.setVisible(not self._rules)
        self._refresh_status()

    def _refresh_status(self) -> None:
        rules = db.list_arm_rules(self.camera_id)
        info = schedule.armed_info(rules, datetime.now())
        self.status_badge.setText(info["text"])
        self.status_badge.setProperty("armed", "true" if info["armed"] else "false")
        _repolish(self.status_badge)

        now = datetime.now()
        if not any(rule.get("enabled", 1) for rule in rules):
            detail = "未设置启用中的时段规则，当前按全天布防处理。"
        elif info["next"] is None:
            detail = "当前处于布防时段内，且没有即将到来的状态切换。"
        else:
            moment = schedule.moment_label(info["next"], now)
            if info["armed"]:
                detail = f"当前在布防时段内，将于 {moment} 结束布防；之后的事件会被忽略。"
            else:
                detail = f"当前不在布防时段内，移动侦测事件会被忽略，将于 {moment} 恢复布防。"
        self.status_detail.setText(detail)

    def selected_rule(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rules):
            return None
        return self._rules[row]

    # ---------------- 操作 ----------------

    def add_rule(self) -> None:
        dialog = ArmRuleDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                db.add_arm_rule(
                    self.camera_id,
                    data["name"],
                    data["days"],
                    data["start_min"],
                    data["end_min"],
                    data["enabled"],
                )
                self.reload()
                self.changed.emit()

    def edit_rule(self) -> None:
        rule = self.selected_rule()
        if rule is None:
            QMessageBox.information(self, "提示", "请先选择一条时段规则")
            return
        dialog = ArmRuleDialog(rule, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                db.update_arm_rule(
                    int(rule["id"]),
                    data["name"],
                    data["days"],
                    data["start_min"],
                    data["end_min"],
                    data["enabled"],
                )
                self.reload()
                self.changed.emit()

    def delete_rule(self) -> None:
        rule = self.selected_rule()
        if rule is None:
            QMessageBox.information(self, "提示", "请先选择一条时段规则")
            return
        label = schedule.describe_rule(rule)
        answer = QMessageBox.question(
            self,
            "删除确认",
            f"确定删除时段「{label}」？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        db.delete_arm_rule(int(rule["id"]))
        self.reload()
        self.changed.emit()

    def reset_rules(self) -> None:
        rules = db.list_arm_rules(self.camera_id)
        if not rules:
            QMessageBox.information(self, "提示", "当前已经是全天布防，无需清空")
            return
        answer = QMessageBox.question(
            self,
            "恢复全天布防",
            "确定清空该摄像头的全部布防时段？\n清空后恢复为全天布防，所有时间都会处理移动侦测报警。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        for rule in rules:
            db.delete_arm_rule(int(rule["id"]))
        self.reload()
        self.changed.emit()
