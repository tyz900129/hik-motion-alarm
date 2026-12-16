# coding=utf-8
"""远程喊话：输入文本，经摄像头对讲通道播放。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from .widgets import TalkWorker


class TalkDialog(QDialog):
    def __init__(self, camera: dict, cfg: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)
        self.cfg = dict(cfg or {})
        self._worker: TalkWorker | None = None
        self.setWindowTitle(f"远程喊话 - {camera.get('name') or ''}")
        self.resize(560, 260)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)

        desc = QLabel(
            "输入要播报的文字，系统会合成为语音并通过摄像头对讲通道播放。\n"
            "需要摄像头支持双向对讲，且音量足够。"
        )
        desc.setObjectName("SubText")
        desc.setWordWrap(True)
        root.addWidget(desc)

        addr = QLabel(
            f"设备：{camera.get('host')}:{camera.get('port')}　通道 {camera.get('channel')}"
        )
        addr.setObjectName("SubText")
        root.addWidget(addr)

        self.text_edit = QLineEdit(self.cfg.get("talk_text") or "您已进入监控区域，请注意安全")
        self.text_edit.setPlaceholderText("例如：您已进入监控区域，请立即离开")
        root.addWidget(self.text_edit)

        self.status_label = QLabel("")
        self.status_label.setObjectName("SubText")
        self.status_label.setWordWrap(True)
        root.addWidget(self.status_label, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)

        self.send_btn = QPushButton("发送语音")
        self.send_btn.setObjectName("Primary")
        self.send_btn.clicked.connect(self._send)
        buttons.addWidget(self.send_btn)
        root.addLayout(buttons)

    def _send(self) -> None:
        if self._worker is not None:
            return
        text = self.text_edit.text().strip()
        if not text:
            QMessageBox.warning(self, "提示", "请先输入要播报的文字")
            return
        self.send_btn.setEnabled(False)
        self.status_label.setText("正在合成语音并发送…")
        worker = TalkWorker(self.camera, text, self)
        self._worker = worker
        worker.done.connect(self._on_done)
        worker.start()

    def _on_done(self, ok: bool, message: str) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            worker.deleteLater()
        self.send_btn.setEnabled(True)
        self.status_label.setText(message)
        if not ok:
            QMessageBox.warning(self, "喊话失败", message)

    def closeEvent(self, event) -> None:
        if self._worker is not None and self._worker.isRunning():
            self.status_label.setText("正在发送，请稍候…")
            event.ignore()
            return
        super().closeEvent(event)

    def done(self, result: int) -> None:  # 防止 Esc 关闭时线程仍在运行
        if self._worker is not None and self._worker.isRunning():
            self.status_label.setText("正在发送，请稍候…")
            return
        super().done(result)