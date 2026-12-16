# coding=utf-8
"""系统设置页：语音、弹窗、冷却时间、数据目录。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import config
from ..voice import VoiceAlarm
from .widgets import form_label, page_hint


class SettingsPage(QWidget):
    saved = Signal(dict)

    def __init__(self, voice: VoiceAlarm, parent=None):
        super().__init__(parent)
        self.voice = voice

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(12)

        title = QLabel("报警设置")
        title.setObjectName("CardTitle")
        card_layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.voice_check = QCheckBox("触发报警时语音播报")
        form.addRow(form_label("语音报警"), self.voice_check)

        self.text_edit = QLineEdit()
        self.text_edit.setPlaceholderText("使用 {camera} 代表摄像头名称")
        form.addRow(form_label("播报内容"), self.text_edit)

        self.osd_check = QCheckBox("语音中的名称优先使用摄像头通道名称 / OSD 文字")
        form.addRow(form_label("名称来源"), self.osd_check)

        rate_row = QHBoxLayout()
        rate_row.setSpacing(10)
        self.rate_slider = QSlider(Qt.Orientation.Horizontal)
        self.rate_slider.setRange(-100, 100)
        self.rate_slider.setSingleStep(10)
        self.rate_slider.valueChanged.connect(self._on_rate_changed)
        rate_row.addWidget(self.rate_slider, 1)
        self.rate_value = QLabel("0")
        self.rate_value.setObjectName("SubText")
        self.rate_value.setFixedWidth(36)
        rate_row.addWidget(self.rate_value)
        test_btn = QPushButton("试听")
        test_btn.clicked.connect(self._test_voice)
        rate_row.addWidget(test_btn)
        form.addRow(form_label("语速"), rate_row)

        self.popup_check = QCheckBox("弹出报警窗口并显示截图")
        form.addRow(form_label("报警弹窗"), self.popup_check)

        self.motion_check = QCheckBox("仅处理移动侦测事件（关闭后越界、遮挡等事件也会报警）")
        form.addRow(form_label("事件范围"), self.motion_check)

        self.cooldown_spin = QSpinBox()
        self.cooldown_spin.setRange(1, 300)
        self.cooldown_spin.setSuffix(" 秒")
        form.addRow(form_label("报警冷却"), self.cooldown_spin)

        self.ignore_spin = QSpinBox()
        self.ignore_spin.setRange(0, 1440)
        self.ignore_spin.setSuffix(" 分钟")
        self.ignore_spin.setSpecialValueText("不抑制")
        form.addRow(form_label("忽略后抑制"), self.ignore_spin)

        self.later_spin = QSpinBox()
        self.later_spin.setRange(0, 1440)
        self.later_spin.setSuffix(" 分钟")
        self.later_spin.setSpecialValueText("不抑制")
        form.addRow(form_label("稍后处理抑制"), self.later_spin)

        self.desc_spin = QSpinBox()
        self.desc_spin.setRange(0, 1440)
        self.desc_spin.setSuffix(" 分钟")
        self.desc_spin.setSpecialValueText("不抑制")
        form.addRow(form_label("描述默认抑制"), self.desc_spin)

        self.desc_options_edit = QLineEdit()
        self.desc_options_edit.setPlaceholderText("例如 10,30,60,120,240（单位：分钟）")
        form.addRow(form_label("可选抑制时长"), self.desc_options_edit)

        self.auto_check = QCheckBox("程序启动后自动开始监控已启用的摄像头")
        form.addRow(form_label("自动监控"), self.auto_check)

        card_layout.addLayout(form)
        card_layout.addWidget(
            page_hint("报警冷却：同一摄像头在该时间内只记录一次报警，避免连续触发产生大量重复记录。")
        )
        card_layout.addWidget(
            page_hint(
                "报警抑制：处置报警后，该摄像头在设定时间内不再记录、播放语音或弹窗。"
                "忽略、稍后处理按固定时长抑制；填写描述时由处理人从「可选抑制时长」中选择。0 表示不抑制。"
            )
        )

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        save_btn = QPushButton("保存设置")
        save_btn.setObjectName("Primary")
        save_btn.clicked.connect(self._save)
        save_row.addWidget(save_btn)
        card_layout.addLayout(save_row)
        root.addWidget(card)

        dir_card = QFrame()
        dir_card.setObjectName("Card")
        dir_layout = QVBoxLayout(dir_card)
        dir_layout.setContentsMargins(20, 16, 20, 16)
        dir_layout.setSpacing(10)

        dir_title = QLabel("数据存储")
        dir_title.setObjectName("CardTitle")
        dir_layout.addWidget(dir_title)

        dir_row = QHBoxLayout()
        dir_row.setSpacing(10)
        self.dir_label = QLabel(str(config.DATA_DIR))
        self.dir_label.setObjectName("SubText")
        self.dir_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        dir_row.addWidget(self.dir_label, 1)

        open_btn = QPushButton("打开截图目录")
        open_btn.clicked.connect(self._open_dir)
        dir_row.addWidget(open_btn)
        dir_layout.addLayout(dir_row)
        dir_layout.addWidget(
            page_hint("报警截图按日期保存在 snapshots 子目录，报警记录保存在 alarms.db（SQLite）。")
        )
        root.addWidget(dir_card)
        root.addStretch(1)

        self.reload()

    def reload(self) -> None:
        cfg = config.load_config()
        self.voice_check.setChecked(bool(cfg.get("voice_enabled", True)))
        self.text_edit.setText(str(cfg.get("voice_text", "")))
        self.osd_check.setChecked(bool(cfg.get("voice_use_osd", True)))
        self.rate_slider.setValue(int(cfg.get("voice_rate", 0)))
        self.rate_value.setText(str(int(cfg.get("voice_rate", 0))))
        self.popup_check.setChecked(bool(cfg.get("popup_enabled", True)))
        self.motion_check.setChecked(bool(cfg.get("motion_only", True)))
        self.cooldown_spin.setValue(int(cfg.get("cooldown_seconds", 10)))
        self.ignore_spin.setValue(int(cfg.get("ignore_suppress_minutes", 30)))
        self.later_spin.setValue(int(cfg.get("later_suppress_minutes", 5)))
        self.desc_spin.setValue(int(cfg.get("desc_suppress_default_minutes", 30)))
        self.desc_options_edit.setText(str(cfg.get("desc_suppress_options", "10,30,60,120,240")))
        self.auto_check.setChecked(bool(cfg.get("auto_start", False)))

    def _on_rate_changed(self, value: int) -> None:
        self.rate_value.setText(str(value))

    def _test_voice(self) -> None:
        template = self.text_edit.text().strip() or "注意，{camera} 检测到移动"
        text = template.replace("{camera}", "东门通道")
        self.voice.set_rate(self.rate_slider.value())
        self.voice.speak(text)

    def _save(self) -> None:
        cfg = {
            "voice_enabled": self.voice_check.isChecked(),
            "voice_text": self.text_edit.text().strip() or "注意，{camera} 检测到移动",
            "voice_use_osd": self.osd_check.isChecked(),
            "voice_rate": self.rate_slider.value(),
            "popup_enabled": self.popup_check.isChecked(),
            "motion_only": self.motion_check.isChecked(),
            "cooldown_seconds": self.cooldown_spin.value(),
            "ignore_suppress_minutes": self.ignore_spin.value(),
            "later_suppress_minutes": self.later_spin.value(),
            "desc_suppress_default_minutes": self.desc_spin.value(),
            "desc_suppress_options": self.desc_options_edit.text().strip() or "10,30,60,120,240",
            "auto_start": self.auto_check.isChecked(),
        }
        config.save_config(cfg)
        self.voice.set_rate(cfg["voice_rate"])
        self.saved.emit(cfg)
        QMessageBox.information(self, "已保存", "设置已保存并立即生效")

    def _open_dir(self) -> None:
        config.ensure_dirs()
        try:
            os.startfile(str(config.DATA_DIR))
        except OSError as exc:
            QMessageBox.warning(self, "打开失败", str(exc))