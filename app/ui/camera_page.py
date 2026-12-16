# coding=utf-8
"""摄像头管理页：增删改、连接测试、开启移动侦测上报。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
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
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import config, db
from ..monitor import STATE_TEXT, MonitorManager
from .talk_dialog import TalkDialog
from .widgets import CapabilityWorker, EnableMotionWorker, TestCameraWorker, form_label


class CameraDialog(QDialog):
    def __init__(self, camera: dict | None = None, parent=None):
        super().__init__(parent)
        self.camera = dict(camera or {})
        self.setWindowTitle("编辑摄像头" if camera else "添加摄像头")
        self.resize(500, 460)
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
        root.addLayout(form)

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

    def _current_data(self, require_name: bool = True) -> dict | None:
        data = {
            "name": self.name_edit.text().strip(),
            "host": self.host_edit.text().strip(),
            "port": self.port_spin.value(),
            "username": self.user_edit.text().strip(),
            "password": self.pwd_edit.text(),
            "channel": self.channel_spin.value(),
            "enabled": self.enabled_check.isChecked(),
        }
        if not data["host"]:
            QMessageBox.warning(self, "提示", "请填写摄像头 IP 地址")
            return None
        if require_name and not data["name"]:
            QMessageBox.warning(self, "提示", "请填写摄像头名称")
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
        toolbar.addStretch(1)

        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.reload)
        toolbar.addWidget(refresh_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["名称", "地址", "端口", "通道", "启用", "监控状态"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setMinimumSectionSize(80)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4, 5):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.doubleClicked.connect(lambda _: self.edit_camera())
        root.addWidget(self.table, 1)

    def reload(self) -> None:
        self._cameras = db.list_cameras()
        self.table.setRowCount(len(self._cameras))
        for row, camera in enumerate(self._cameras):
            name_item = QTableWidgetItem(camera.get("name", ""))
            name_item.setData(Qt.ItemDataRole.UserRole, camera["id"])
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, QTableWidgetItem(camera.get("host", "")))
            self.table.setItem(row, 2, QTableWidgetItem(str(camera.get("port", 80))))
            self.table.setItem(row, 3, QTableWidgetItem(str(camera.get("channel", 1))))
            self.table.setItem(row, 4, QTableWidgetItem("是" if camera.get("enabled") else "否"))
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

    def update_status(self, payload: dict) -> None:
        camera_id = int(payload.get("camera_id", 0))
        state = payload.get("state", "stopped")
        for row, camera in enumerate(self._cameras):
            if int(camera["id"]) != camera_id:
                continue
            item = self.table.item(row, 5)
            if item is None:
                item = QTableWidgetItem()
                self.table.setItem(row, 5, item)
            item.setText(STATE_TEXT.get(state, state))
            break