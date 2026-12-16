# coding=utf-8
"""摄像头管理页：增删改、连接测试、开启移动侦测上报。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import config, db, schedule
from ..monitor import STATE_TEXT, MonitorManager
from .preset_dialog import PresetManagerDialog
from .schedule_dialog import ScheduleDialog
from .talk_dialog import TalkDialog
from .widgets import CapabilityWorker, EnableMotionWorker, TestCameraWorker, form_label


class CameraDialog(QDialog):
    def __init__(self, camera: dict | None = None, parent=None):
        super().__init__(parent)
        self.camera = dict(camera or {})
        self.setWindowTitle("编辑摄像头" if camera else "添加摄像头")
        self.resize(520, 580)
        self._worker = None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.name_edit = QLineEdit(self.camera.get("name", ""))
        self.name_edit.setPlaceholderText("例如：东门通道")
        form.addRow(form_label("名称"), self.name_edit)

        self.host_edit = QLineEdit(self.camera.get("host", ""))
        self.host_edit.setPlaceholderText("摄像头 IP，例如 192.168.1.64")
        form.addRow(form_label("IP 地址"), self.host_edit)

        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(int(self.camera.get("port") or 80))
        form.addRow(form_label("端口"), self.port_spin)

        self.user_edit = QLineEdit(self.camera.get("username", ""))
        self.user_edit.setPlaceholderText("设备登录用户名，例如 admin")
        form.addRow(form_label("用户名"), self.user_edit)

        self.pwd_edit = QLineEdit(self.camera.get("password", ""))
        self.pwd_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(form_label("密码"), self.pwd_edit)

        self.channel_spin = QSpinBox()
        self.channel_spin.setRange(1, 64)
        self.channel_spin.setValue(int(self.camera.get("channel") or 1))
        form.addRow(form_label("通道号"), self.channel_spin)

        self.enabled_check = QCheckBox("启用该路监控")
        self.enabled_check.setChecked(bool(self.camera.get("enabled", 1)))
        form.addRow(form_label("状态"), self.enabled_check)

        self.auto_talk_check = QCheckBox("移动侦测报警时自动通过摄像头喇叭喊话")
        self.auto_talk_check.setChecked(bool(self.camera.get("auto_talk", 0)))
        form.addRow(form_label("自动喊话"), self.auto_talk_check)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self.preset_combo = QComboBox()
        preset_row.addWidget(self.preset_combo, 1)
        manage_btn = QPushButton("管理话术…")
        manage_btn.clicked.connect(self._manage_presets)
        preset_row.addWidget(manage_btn)
        form.addRow(form_label("喊话话术"), preset_row)
        root.addLayout(form)

        self._load_presets()

        self.result_label = QLabel("")
        self.result_label.setObjectName("SubText")
        self.result_label.setWordWrap(True)
        root.addWidget(self.result_label, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.test_btn = QPushButton("测试连接")
        self.test_btn.clicked.connect(self._test)
        buttons.addWidget(self.test_btn)

        self.motion_btn = QPushButton("开启移动侦测上报")
        self.motion_btn.clicked.connect(self._enable_motion)
        buttons.addWidget(self.motion_btn)
        buttons.addStretch(1)

        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(cancel_btn)

        save_btn = QPushButton("保存")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._save)
        buttons.addWidget(save_btn)
        root.addLayout(buttons)

    def _load_presets(self, select_id: int | None = None) -> None:
        current = int(self.camera.get("talk_preset_id") or 0) if select_id is None else int(select_id or 0)
        presets = db.list_presets()
        self.preset_combo.clear()
        if not presets:
            self.preset_combo.addItem("暂无话术，请点击「管理话术…」新增", 0)
        else:
            self.preset_combo.addItem("请选择话术", 0)
            for preset in presets:
                self.preset_combo.addItem(
                    f"{preset.get('name', '')} — {preset.get('content', '')}", int(preset["id"])
                )
        index = self.preset_combo.findData(current)
        self.preset_combo.setCurrentIndex(max(index, 0))

    def _manage_presets(self) -> None:
        current = int(self.preset_combo.currentData() or 0)
        PresetManagerDialog(self).exec()
        self._load_presets(current)

    def _current_data(self, require_name: bool = True) -> dict | None:
        data = {
            "name": self.name_edit.text().strip(),
            "host": self.host_edit.text().strip(),
            "port": self.port_spin.value(),
            "username": self.user_edit.text().strip(),
            "password": self.pwd_edit.text(),
            "channel": self.channel_spin.value(),
            "enabled": self.enabled_check.isChecked(),
            "auto_talk": self.auto_talk_check.isChecked(),
            "talk_preset_id": int(self.preset_combo.currentData() or 0),
        }
        if not data["host"]:
            QMessageBox.warning(self, "提示", "请填写摄像头 IP 地址")
            return None
        if require_name and not data["name"]:
            QMessageBox.warning(self, "提示", "请填写摄像头名称")
            return None
        if data["auto_talk"] and data["talk_preset_id"] <= 0:
            QMessageBox.warning(
                self, "提示", "已开启自动喊话，请先选择喊话话术（可点击「管理话术…」新增）"
            )
            return None
        return data

    def _save(self) -> None:
        data = self._current_data()
        if data is None:
            return
        self._data = data
        self.accept()

    def data(self) -> dict:
        return getattr(self, "_data", {})

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.test_btn.setEnabled(not busy)
        self.motion_btn.setEnabled(not busy)
        if text:
            self.result_label.setText(text)

    def _test(self) -> None:
        data = self._current_data(require_name=False)
        if data is None:
            return
        self._set_busy(True, "正在连接设备，请稍候…")
        worker = TestCameraWorker(data, self)
        self._worker = worker

        def on_done(ok: bool, message: str) -> None:
            self._worker = None
            self._set_busy(False, message)
            worker.deleteLater()

        worker.done.connect(on_done)
        worker.start()

    def _enable_motion(self) -> None:
        data = self._current_data(require_name=False)
        if data is None:
            return
        self._set_busy(True, "正在读取并写入移动侦测配置…")
        worker = EnableMotionWorker(data, self)
        self._worker = worker

        def on_done(ok: bool, message: str) -> None:
            self._worker = None
            self._set_busy(False, message)
            worker.deleteLater()

        worker.done.connect(on_done)
        worker.start()


class CameraPage(QWidget):
    cameras_changed = Signal()

    def __init__(self, manager: MonitorManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self._cameras: list[dict] = []
        self._cap_worker = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        add_btn = QPushButton("添加摄像头")
        add_btn.setObjectName("Primary")
        add_btn.clicked.connect(self.add_camera)
        toolbar.addWidget(add_btn)

        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self.edit_camera)
        toolbar.addWidget(edit_btn)

        delete_btn = QPushButton("删除")
        delete_btn.setObjectName("Danger")
        delete_btn.clicked.connect(self.delete_camera)
        toolbar.addWidget(delete_btn)

        cap_btn = QPushButton("查看能力")
        cap_btn.clicked.connect(self.show_capability)
        toolbar.addWidget(cap_btn)

        talk_btn = QPushButton("远程喊话")
        talk_btn.clicked.connect(self.open_talk)
        toolbar.addWidget(talk_btn)

        preset_btn = QPushButton("话术预设")
        preset_btn.clicked.connect(self.open_presets)
        toolbar.addWidget(preset_btn)

        schedule_btn = QPushButton("布防时段")
        schedule_btn.setToolTip("为选中的摄像头设置移动侦测的启用时间段")
        schedule_btn.clicked.connect(self.open_schedule)
        toolbar.addWidget(schedule_btn)
        toolbar.addStretch(1)

        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.reload)
        toolbar.addWidget(refresh_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["名称", "地址", "端口", "通道", "启用", "自动喊话", "布防时段", "监控状态"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setMinimumSectionSize(72)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4, 5, 6, 7):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.doubleClicked.connect(lambda _: self.edit_camera())
        root.addWidget(self.table, 1)

    def reload(self) -> None:
        self._cameras = db.list_cameras()
        presets = {int(item["id"]): item for item in db.list_presets()}
        self.table.setRowCount(len(self._cameras))
        for row, camera in enumerate(self._cameras):
            name_item = QTableWidgetItem(camera.get("name", ""))
            name_item.setData(Qt.ItemDataRole.UserRole, camera["id"])
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(camera.get("host", "")))
            self.table.setItem(row, 2, QTableWidgetItem(str(camera.get("port", 80))))
            self.table.setItem(row, 3, QTableWidgetItem(str(camera.get("channel", 1))))
            self.table.setItem(row, 4, QTableWidgetItem("是" if camera.get("enabled") else "否"))
            if camera.get("auto_talk"):
                preset = presets.get(int(camera.get("talk_preset_id") or 0))
                talk_text = f"是（{preset.get('name') if preset else '未绑定话术'}）"
            else:
                talk_text = "否"
            self.table.setItem(row, 5, QTableWidgetItem(talk_text))
            rules = db.list_arm_rules(int(camera["id"]))
            schedule_item = QTableWidgetItem(_schedule_summary(rules))
            if rules:
                schedule_item.setToolTip(
                    "\n".join(
                        f"{schedule.describe_rule(rule)}"
                        + ("" if rule.get("enabled", 1) else "（已停用）")
                        for rule in rules
                    )
                )
            else:
                schedule_item.setToolTip("未设置时段规则，默认全天布防")
            self.table.setItem(row, 6, schedule_item)
            self.update_status(
                {
                    "camera_id": camera["id"],
                    "state": self.manager.state_of(int(camera["id"])).get("state", "stopped"),
                    "message": "",
                }
            )

    def selected_camera(self) -> dict | None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._cameras):
            return None
        return self._cameras[row]

    def add_camera(self) -> None:
        dialog = CameraDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                camera_id = db.add_camera(data)
                self.reload()
                self.cameras_changed.emit()
                if data.get("enabled"):
                    camera = db.get_camera(camera_id)
                    if camera is not None:
                        self.manager.start_camera(camera)

    def edit_camera(self) -> None:
        camera = self.selected_camera()
        if camera is None:
            QMessageBox.information(self, "提示", "请先选择一条摄像头记录")
            return
        was_running = self.manager.is_running(int(camera["id"]))
        dialog = CameraDialog(camera, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.data()
            if data:
                self.manager.stop_camera(int(camera["id"]))
                db.update_camera(int(camera["id"]), data)
                self.reload()
                self.cameras_changed.emit()
                if was_running and data.get("enabled"):
                    updated = db.get_camera(int(camera["id"]))
                    if updated is not None:
                        self.manager.start_camera(updated)

    def delete_camera(self) -> None:
        camera = self.selected_camera()
        if camera is None:
            QMessageBox.information(self, "提示", "请先选择一条摄像头记录")
            return
        answer = QMessageBox.question(
            self,
            "删除确认",
            f"确定删除摄像头「{camera.get('name')}」？\n历史报警记录会保留。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.manager.stop_camera(int(camera["id"]))
        db.delete_camera(int(camera["id"]))
        self.reload()
        self.cameras_changed.emit()

    def show_capability(self) -> None:
        camera = self.selected_camera()
        if camera is None:
            QMessageBox.information(self, "提示", "请先选择一条摄像头记录")
            return
        worker = CapabilityWorker(camera, self)
        self._cap_worker = worker

        def on_done(ok: bool, message: str) -> None:
            self._cap_worker = None
            worker.deleteLater()
            if ok:
                QMessageBox.information(self, f"设备能力 - {camera.get('name', '')}", message)
            else:
                QMessageBox.warning(self, "读取失败", message)

        worker.done.connect(on_done)
        worker.start()

    def open_talk(self) -> None:
        camera = self.selected_camera()
        if camera is None:
            QMessageBox.information(self, "提示", "请先选择一条摄像头记录")
            return
        TalkDialog(camera, config.load_config(), self).exec()

    def open_presets(self) -> None:
        dialog = PresetManagerDialog(self)
        dialog.exec()
        self.reload()

    def open_schedule(self) -> None:
        camera = self.selected_camera()
        if camera is None:
            QMessageBox.information(self, "提示", "请先选择一条摄像头记录")
            return
        dialog = ScheduleDialog(camera, self)
        dialog.exec()
        self.reload()
        self.cameras_changed.emit()

    def update_status(self, payload: dict) -> None:
        camera_id = int(payload.get("camera_id", 0))
        state = payload.get("state", "stopped")
        for row, camera in enumerate(self._cameras):
            if int(camera["id"]) != camera_id:
                continue
            item = self.table.item(row, 7)
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(row, 7, item)
            item.setText(STATE_TEXT.get(state, state))
            break


def _schedule_summary(rules: list[dict]) -> str:
    enabled = [rule for rule in rules if rule.get("enabled", 1)]
    if not enabled:
        return "全天布防"
    if len(enabled) == 1:
        return schedule.describe_rule(enabled[0])
    return f"{schedule.describe_rule(enabled[0])} 等 {len(enabled)} 条"