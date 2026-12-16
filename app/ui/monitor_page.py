# coding=utf-8
"""实时监控页：摄像头卡片、启停监控、手动抓拍。"""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import db, schedule
from ..monitor import STATE_TEXT, MonitorManager
from .theme import STATUS_COLORS, WARNING_TEXT
from .widgets import ImagePreviewDialog, SnapshotWorker, pixmap_from, page_hint


class CameraCard(QFrame):
    def __init__(self, camera: dict, page: "MonitorPage"):
        super().__init__()
        self.camera = dict(camera)
        self.setObjectName("Card")
        self.setMinimumWidth(330)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel(self.camera.get("name") or "未命名")
        title.setObjectName("CardTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.dot = QLabel()
        self.dot.setFixedSize(10, 10)
        self.dot.setStyleSheet(f"background: {STATUS_COLORS['stopped']}; border-radius: 5px;")
        header.addWidget(self.dot)
        self.state_label = QLabel("未监控")
        self.state_label.setObjectName("SubText")
        header.addWidget(self.state_label)
        layout.addLayout(header)

        addr = QLabel(
            f"{self.camera.get('host')}:{self.camera.get('port')}　通道 {self.camera.get('channel')}"
        )
        addr.setObjectName("SubText")
        layout.addWidget(addr)

        self.arm_label = QLabel("")
        self.arm_label.setObjectName("ArmBadge")
        layout.addWidget(self.arm_label, 0, Qt.AlignmentFlag.AlignLeft)
        self.refresh_arm_status()

        self.last_label = QLabel("最近报警：-")
        self.last_label.setObjectName("SubText")
        layout.addWidget(self.last_label)

        self.suppress_label = QLabel("")
        self.suppress_label.setStyleSheet(f"color: {WARNING_TEXT}; font-weight: 600;")
        self.suppress_label.setVisible(False)
        layout.addWidget(self.suppress_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.toggle_btn = QPushButton("开始监控")
        self.toggle_btn.setObjectName("Primary")
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(lambda: page.toggle_camera(self.camera))
        buttons.addWidget(self.toggle_btn)

        snap_btn = QPushButton("手动抓拍")
        snap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        snap_btn.clicked.connect(lambda: page.manual_snapshot(self.camera))
        buttons.addWidget(snap_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self.set_status("stopped", "")

    def set_status(self, state: str, message: str) -> None:
        color = STATUS_COLORS.get(state, STATUS_COLORS["stopped"])
        self.dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
        text = STATE_TEXT.get(state, state)
        self.state_label.setText(text)
        if message and state in ("error", "connecting", "reconnecting"):
            self.state_label.setToolTip(message)
        else:
            self.state_label.setToolTip("")
        running = state in ("running", "connecting", "reconnecting")
        self.toggle_btn.setText("停止监控" if running else "开始监控")
        self.toggle_btn.setObjectName("Danger" if running else "Primary")
        # 重新应用样式，objectName 变化后需要刷新
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)

    def set_last_alarm(self, text: str) -> None:
        self.last_label.setText(f"最近报警：{text}")

    def refresh_arm_status(self) -> None:
        rules = db.list_arm_rules(int(self.camera["id"]))
        info = schedule.armed_info(rules, datetime.now())
        self.arm_label.setText(info["text"])
        self.arm_label.setProperty("armed", "true" if info["armed"] else "false")
        self.arm_label.setToolTip(
            f"{info['detail']}\n可在「摄像头管理 → 布防时段」中修改"
        )
        self.arm_label.style().unpolish(self.arm_label)
        self.arm_label.style().polish(self.arm_label)

    def set_suppression(self, info: dict | None) -> None:
        if not info or not info.get("active"):
            self.suppress_label.setVisible(False)
            self.suppress_label.setText("")
            return
        self.suppress_label.setText(
            f"报警已抑制至 {info.get('until_text', '')}"
            f"（{info.get('reason') or '处理后'} {info.get('minutes')} 分钟）"
        )
        self.suppress_label.setVisible(True)


class MonitorPage(QWidget):
    def __init__(self, manager: MonitorManager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.cameras: list[dict] = []
        self.cards: dict[int, CameraCard] = {}
        self._workers: set = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        toolbar.addStretch(1)

        self.start_all_btn = QPushButton("全部开始")
        self.start_all_btn.setObjectName("Primary")
        self.start_all_btn.clicked.connect(self.start_all)
        toolbar.addWidget(self.start_all_btn)

        self.stop_all_btn = QPushButton("全部停止")
        self.stop_all_btn.clicked.connect(self.stop_all)
        toolbar.addWidget(self.stop_all_btn)
        root.addLayout(toolbar)

        root.addWidget(
            page_hint(
                "提示：需要在摄像头端开启「移动侦测」并勾选「通知监控中心」，本系统通过 ISAPI 报警流接收事件。"
            )
        )

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("ScrollBody")
        self.grid = QGridLayout(body)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        for col in range(3):
            self.grid.setColumnStretch(col, 1)
        self.scroll.setWidget(body)
        root.addWidget(self.scroll, 1)

        self._empty_label = QLabel("暂无摄像头，请先到「摄像头管理」中添加")
        self._empty_label.setObjectName("SubText")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # 定时检查抑制是否到期，到期后自动隐藏卡片上的提示
        self._suppress_timer = QTimer(self)
        self._suppress_timer.setInterval(30000)
        self._suppress_timer.timeout.connect(self._refresh_suppression)
        self._suppress_timer.start()

    def _refresh_suppression(self) -> None:
        for camera_id in list(self.cards.keys()):
            self.manager.is_suppressed(int(camera_id))
        # 同步刷新布防徽标，跨过时段边界后自动切换为布防 / 已撤防
        for card in self.cards.values():
            card.refresh_arm_status()

    def set_cameras(self, cameras: list[dict]) -> None:
        self.cameras = [dict(item) for item in cameras]
        while self.grid.count():
            item = self.grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.cards.clear()

        if not self.cameras:
            self.grid.addWidget(self._empty_label, 0, 0, 1, 3)
            return

        for index, camera in enumerate(self.cameras):
            card = CameraCard(camera, self)
            state = self.manager.state_of(int(camera["id"]))
            card.set_status(state.get("state", "stopped"), state.get("message", ""))
            card.set_suppression(self.manager.suppression_of(int(camera["id"])))
            self.grid.addWidget(card, index // 3, index % 3)
            self.cards[int(camera["id"])] = card
        self.grid.setRowStretch(self.grid.rowCount(), 1)

    def update_suppression(self, payload: dict) -> None:
        card = self.cards.get(int(payload.get("camera_id", 0)))
        if card is not None:
            card.set_suppression(payload)

    def update_status(self, payload: dict) -> None:
        card = self.cards.get(int(payload.get("camera_id", 0)))
        if card is not None:
            card.set_status(payload.get("state", "stopped"), payload.get("message", ""))

    def set_last_alarm(self, camera_id: int, alarm_time: str) -> None:
        card = self.cards.get(int(camera_id))
        if card is not None:
            card.set_last_alarm(alarm_time)

    def start_all(self) -> None:
        enabled = [item for item in self.cameras if item.get("enabled")]
        if not enabled:
            QMessageBox.information(self, "提示", "没有已启用的摄像头")
            return
        self.manager.start_all(enabled)

    def stop_all(self) -> None:
        self.manager.stop_all()

    def toggle_camera(self, camera: dict) -> None:
        camera_id = int(camera["id"])
        if self.manager.is_running(camera_id):
            self.manager.stop_camera(camera_id)
        else:
            self.manager.start_camera(camera)

    def manual_snapshot(self, camera: dict) -> None:
        worker = SnapshotWorker(camera, self)
        self._workers.add(worker)

        def on_done(ok: bool, data: bytes, error: str) -> None:
            self._workers.discard(worker)
            worker.deleteLater()
            if not ok:
                QMessageBox.warning(self, "抓图失败", error or "未知错误")
                return
            dialog = ImagePreviewDialog(f"抓拍 - {camera.get('name')}", pixmap_from(image=data), self)
            dialog.exec()

        worker.done.connect(on_done)
        worker.start()