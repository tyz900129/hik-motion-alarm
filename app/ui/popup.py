# coding=utf-8
"""报警弹窗：显示截图、填写事件描述、按处置方式抑制后续报警。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from .. import config, db
from .widgets import pixmap_from, set_label_pixmap


class AlarmPopup(QDialog):
    """移动侦测报警弹出窗口（置顶、非模态）。"""

    # 记录ID, 抑制分钟数, 处置动作
    handled = Signal(int, int, str)

    def __init__(self, record: dict, cfg: dict | None = None, parent=None):
        super().__init__(parent)
        self.record = dict(record)
        self.cfg = dict(cfg or config.load_config())
        self.setWindowTitle("移动侦测报警")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self.resize(720, 660)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        title = QLabel(
            f"{self.record.get('camera_name') or '未知摄像头'} · {self.record.get('alarm_type') or '移动侦测'}"
        )
        title.setObjectName("PopupTitle")
        root.addWidget(title)

        meta = QLabel(f"报警时间：{self.record.get('alarm_time') or '-'}")
        meta.setObjectName("SubText")
        root.addWidget(meta)

        image_label = QLabel()
        image_label.setObjectName("Snapshot")
        image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image_label.setMinimumSize(680, 360)
        root.addWidget(image_label, 1)

        pixmap = pixmap_from(
            image=self.record.get("image"), path=self.record.get("image_path") or None
        )
        set_label_pixmap(image_label, pixmap, 680, 360)

        desc_hint = QLabel("事件描述（可填写现场情况、处理结果等）")
        desc_hint.setObjectName("FieldLabel")
        root.addWidget(desc_hint)

        self.desc_edit = QTextEdit()
        self.desc_edit.setPlaceholderText("例如：东门通道有人闯入，已通知安保到场处理")
        self.desc_edit.setFixedHeight(84)
        self.desc_edit.setPlainText(self.record.get("description") or "")
        root.addWidget(self.desc_edit)

        suppress_row = QHBoxLayout()
        suppress_row.setSpacing(10)
        suppress_label = QLabel("填写描述后，该摄像头不再报警")
        suppress_label.setObjectName("FieldLabel")
        suppress_row.addWidget(suppress_label)

        self.suppress_combo = QComboBox()
        self.suppress_combo.addItem("不抑制", 0)
        options = config.suppress_options(self.cfg)
        for minutes in options:
            self.suppress_combo.addItem(config.format_minutes(minutes), minutes)
        default_minutes = int(self.cfg.get("desc_suppress_default_minutes", options[0]))
        if default_minutes > 0 and default_minutes not in options:
            self.suppress_combo.addItem(config.format_minutes(default_minutes), default_minutes)
        index = self.suppress_combo.findData(default_minutes)
        self.suppress_combo.setCurrentIndex(max(index, 0))
        suppress_row.addWidget(self.suppress_combo)
        suppress_row.addStretch(1)
        root.addLayout(suppress_row)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        hint = QLabel(f"记录编号 #{self.record.get('id')}")
        hint.setObjectName("SubText")
        buttons.addWidget(hint)
        buttons.addStretch(1)

        ignore_btn = QPushButton("忽略本次")
        ignore_btn.setObjectName("Danger")
        ignore_btn.setToolTip(
            f"忽略后该摄像头 {config.format_minutes(int(self.cfg.get('ignore_suppress_minutes', 30)))}内不再报警"
        )
        ignore_btn.clicked.connect(self._ignore)
        buttons.addWidget(ignore_btn)

        later_btn = QPushButton("稍后处理")
        later_btn.setToolTip(
            f"稍后处理会暂停报警 {config.format_minutes(int(self.cfg.get('later_suppress_minutes', 5)))}"
        )
        later_btn.clicked.connect(self._later)
        buttons.addWidget(later_btn)

        save_btn = QPushButton("填写并保存")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._save)
        buttons.addWidget(save_btn)

        root.addLayout(buttons)

        # 保持引用，避免窗口被回收
        self._image_label = image_label

    def _save(self) -> None:
        db.update_alarm(
            int(self.record["id"]),
            description=self.desc_edit.toPlainText().strip(),
            status="已处理",
        )
        minutes = int(self.suppress_combo.currentData() or 0)
        self.handled.emit(int(self.record["id"]), minutes, "已处理")
        self.accept()

    def _ignore(self) -> None:
        db.update_alarm(
            int(self.record["id"]),
            description=self.desc_edit.toPlainText().strip(),
            status="已忽略",
        )
        minutes = int(self.cfg.get("ignore_suppress_minutes", 30) or 0)
        self.handled.emit(int(self.record["id"]), minutes, "忽略")
        self.accept()

    def _later(self) -> None:
        # 稍后处理：记录保持未处理，仅暂停该摄像头报警
        minutes = int(self.cfg.get("later_suppress_minutes", 5) or 0)
        self.handled.emit(int(self.record["id"]), minutes, "稍后处理")
        self.reject()