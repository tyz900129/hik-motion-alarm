# coding=utf-8
"""主窗口：侧边导航 + 四个功能页 + 报警弹窗调度。"""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import config, db
from ..monitor import MonitorManager
from ..voice import VoiceAlarm
from .alarm_page import AlarmPage
from .camera_page import CameraPage
from .monitor_page import MonitorPage
from .popup import AlarmPopup
from .settings_page import SettingsPage
from .widgets import TalkWorker


class MainWindow(QMainWindow):
    PAGE_TITLES = ["实时监控", "报警记录", "摄像头管理", "系统设置"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("海康威视移动侦测报警系统")
        self.resize(1280, 840)

        self.cfg = config.load_config()
        self.voice = VoiceAlarm(self)
        self.voice.set_rate(int(self.cfg.get("voice_rate", 0)))
        self.manager = MonitorManager(lambda: self.cfg, self)

        self._popup_queue: deque = deque()
        self._active_popup: AlarmPopup | None = None
        # 自动喊话后台线程：同一摄像头同时只播放一条，避免对讲通道互相覆盖
        self._talk_workers: set[TalkWorker] = set()
        self._talk_cameras: set[int] = set()

        self._build_ui()
        self._connect_signals()
        self.reload_cameras()

        if self.cfg.get("auto_start"):
            QTimer.singleShot(600, self.monitor_page.start_all)

    # ---------------- 界面 ----------------

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("Content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 20, 24, 20)
        content_layout.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(12)
        self.title_label = QLabel(self.PAGE_TITLES[0])
        self.title_label.setObjectName("PageTitle")
        header.addWidget(self.title_label)
        header.addStretch(1)
        self.header_status = QLabel("监控中 0/0 路")
        self.header_status.setObjectName("SubText")
        header.addWidget(self.header_status)
        content_layout.addLayout(header)

        self.stack = QStackedWidget()
        self.stack.setObjectName("Pages")
        self.monitor_page = MonitorPage(self.manager)
        self.alarm_page = AlarmPage()
        self.camera_page = CameraPage(self.manager)
        self.settings_page = SettingsPage(self.voice)
        for page in (self.monitor_page, self.alarm_page, self.camera_page, self.settings_page):
            self.stack.addWidget(page)
        content_layout.addWidget(self.stack, 1)

        outer.addWidget(content, 1)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(200)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 16)
        layout.setSpacing(6)

        brand = QLabel("海康移动侦测\n报警管理")
        brand.setObjectName("Brand")
        layout.addWidget(brand)

        sub = QLabel("Motion Detection Alarm")
        sub.setObjectName("BrandSub")
        layout.addWidget(sub)
        layout.addSpacing(16)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        for index, title in enumerate(self.PAGE_TITLES):
            button = QPushButton(title)
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, idx=index: self.switch_page(idx))
            self.nav_group.addButton(button, index)
            layout.addWidget(button)
            if index == 0:
                button.setChecked(True)

        layout.addStretch(1)
        footer = QLabel("ISAPI 报警流 · 本地存储")
        footer.setObjectName("BrandSub")
        footer.setWordWrap(True)
        layout.addWidget(footer)
        return sidebar

    def _connect_signals(self) -> None:
        self.manager.alarm_created.connect(self.on_alarm)
        self.manager.status_changed.connect(self.monitor_page.update_status)
        self.manager.status_changed.connect(self.camera_page.update_status)
        self.manager.status_changed.connect(self.update_header_status)
        self.manager.suppression_changed.connect(self.monitor_page.update_suppression)
        self.camera_page.cameras_changed.connect(self.reload_cameras)
        self.alarm_page.suppress_requested.connect(self._on_suppress_requested)
        self.settings_page.saved.connect(self.on_settings_saved)

    # ---------------- 页面切换 ----------------

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.title_label.setText(self.PAGE_TITLES[index])
        button = self.nav_group.button(index)
        if button is not None:
            button.setChecked(True)
        if index == 1:
            self.alarm_page.refresh()
        elif index == 3:
            self.settings_page.reload()

    # ---------------- 摄像头 ----------------

    def reload_cameras(self) -> None:
        cameras = db.list_cameras()
        active_ids = {int(item["id"]) for item in cameras if item.get("enabled")}
        self.manager.stop_missing(active_ids)
        self.monitor_page.set_cameras(cameras)
        self.camera_page.reload()
        self.alarm_page.set_cameras(cameras)
        self.update_header_status()

    def update_header_status(self, _payload: dict | None = None) -> None:
        cameras = self.monitor_page.cameras
        running = sum(1 for item in cameras if self.manager.is_running(int(item["id"])))
        self.header_status.setText(f"监控中 {running}/{len(cameras)} 路")

    # ---------------- 报警 ----------------

    def on_alarm(self, record: dict) -> None:
        camera_id = record.get("camera_id")
        if camera_id is not None:
            self.monitor_page.set_last_alarm(int(camera_id), record.get("alarm_time", ""))

        self._auto_talk(record)

        if self.cfg.get("voice_enabled", True):
            template = self.cfg.get("voice_text") or "注意，{camera} 检测到移动"
            name = record.get("camera_name") or ""
            if self.cfg.get("voice_use_osd", True):
                name = (record.get("device_name") or "").strip() or name
            self.voice.speak(template.replace("{camera}", name))

        if self.cfg.get("popup_enabled", True):
            self._popup_queue.append(record)
            self._show_next_popup()

        if self.stack.currentWidget() is self.alarm_page:
            self.alarm_page.refresh()

    # ---------------- 自动喊话 ----------------

    def _auto_talk(self, record: dict) -> None:
        """按摄像头绑定的预设话术，自动通过摄像头对讲喇叭播放。"""
        camera_id = record.get("camera_id")
        if not camera_id:
            return
        camera_id = int(camera_id)
        camera = db.get_camera(camera_id)
        if camera is None or not camera.get("auto_talk"):
            return
        preset_id = int(camera.get("talk_preset_id") or 0)
        preset = db.get_preset(preset_id) if preset_id else None
        if preset is None:
            return
        text = (preset.get("content") or "").strip()
        if not text:
            return
        name = camera.get("name") or f"#{camera_id}"
        if camera_id in self._talk_cameras:
            self.statusBar().showMessage(f"{name} 上一次自动喊话尚未结束，本次跳过", 5000)
            return

        self._talk_cameras.add(camera_id)
        worker = TalkWorker(camera, text, self)
        self._talk_workers.add(worker)

        def on_done(ok: bool, message: str) -> None:
            self._talk_cameras.discard(camera_id)
            self._talk_workers.discard(worker)
            worker.deleteLater()
            prefix = "自动喊话完成" if ok else "自动喊话失败"
            self.statusBar().showMessage(f"{name} {prefix}：{message}", 8000)

        worker.done.connect(on_done)
        self.statusBar().showMessage(f"{name} 触发移动侦测，正在自动喊话…", 5000)
        worker.start()

    def _show_next_popup(self) -> None:
        if self._active_popup is not None:
            return
        while self._popup_queue:
            record = self._popup_queue.popleft()
            camera_id = record.get("camera_id")
            # 该摄像头已在抑制期内，不再弹窗（记录仍保留在报警记录中）
            if camera_id and self.manager.is_suppressed(int(camera_id)):
                continue
            popup = AlarmPopup(record, self.cfg, self)
            popup.handled.connect(self._on_popup_handled)
            popup.finished.connect(self._on_popup_finished)
            self._active_popup = popup
            popup.show()
            popup.raise_()
            popup.activateWindow()
            return

    def _on_popup_handled(self, alarm_id: int, minutes: int, action: str) -> None:
        record = db.get_alarm(int(alarm_id))
        camera_id = record.get("camera_id") if record else None
        if camera_id:
            self.manager.suppress_camera(int(camera_id), minutes, action)
            # 同一摄像头排队中的弹窗直接丢弃
            self._popup_queue = deque(
                item for item in self._popup_queue if item.get("camera_id") != camera_id
            )
        if self.stack.currentWidget() is self.alarm_page:
            self.alarm_page.refresh()

    def _on_suppress_requested(self, camera_id: int, minutes: int, reason: str) -> None:
        self.manager.suppress_camera(int(camera_id), minutes, reason)

    def _on_popup_finished(self, _result: int) -> None:
        popup = self._active_popup
        self._active_popup = None
        if popup is not None:
            popup.deleteLater()
        QTimer.singleShot(0, self._show_next_popup)

    # ---------------- 设置 ----------------

    def on_settings_saved(self, cfg: dict) -> None:
        self.cfg.update(cfg)
        self.alarm_page.set_suppression_options(self.cfg)

    # ---------------- 退出 ----------------

    def closeEvent(self, event) -> None:
        self._popup_queue.clear()
        popup = self._active_popup
        self._active_popup = None
        if popup is not None:
            popup.close()
        self.manager.shutdown()
        for worker in list(self._talk_workers):
            if worker.isRunning():
                worker.wait(2000)
                if worker.isRunning():
                    worker.terminate()
                    worker.wait(500)
        self._talk_workers.clear()
        self._talk_cameras.clear()
        event.accept()