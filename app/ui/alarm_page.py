# coding=utf-8
"""报警记录页：查询、截图预览、填写事件描述、状态处理。"""
from __future__ import annotations

import os

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import config, db
from .widgets import ImagePreviewDialog, pixmap_from, set_label_pixmap

STATUS_OPTIONS = ["全部", "未处理", "已处理", "已忽略"]


class AlarmPage(QWidget):
    # 摄像头ID, 抑制分钟数, 处置动作
    suppress_requested = Signal(int, int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.records: list[dict] = []
        self.current: dict | None = None
        self._ignore_minutes = 30

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        # ---------- 筛选栏 ----------
        filters = QHBoxLayout()
        filters.setSpacing(8)

        self.camera_combo = QComboBox()
        self.camera_combo.addItem("全部摄像头", None)
        self.camera_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.camera_combo)

        self.status_combo = QComboBox()
        self.status_combo.addItems(STATUS_OPTIONS)
        self.status_combo.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.status_combo)

        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("yyyy-MM-dd")
        self.start_date.setDate(QDate.currentDate().addDays(-7))
        filters.addWidget(self.start_date)

        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDisplayFormat("yyyy-MM-dd")
        self.end_date.setDate(QDate.currentDate())
        filters.addWidget(self.end_date)

        self.keyword_edit = QLineEdit()
        self.keyword_edit.setPlaceholderText("搜索描述 / 摄像头 / 类型")
        self.keyword_edit.setClearButtonEnabled(True)
        self.keyword_edit.returnPressed.connect(self.refresh)
        filters.addWidget(self.keyword_edit, 1)

        query_btn = QPushButton("查询")
        query_btn.setObjectName("Primary")
        query_btn.clicked.connect(self.refresh)
        filters.addWidget(query_btn)

        reset_btn = QPushButton("重置")
        reset_btn.clicked.connect(self._reset_filters)
        filters.addWidget(reset_btn)
        root.addLayout(filters)

        # ---------- 列表 + 详情 ----------
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["报警时间", "摄像头", "报警类型", "状态", "事件描述"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._on_select_row)
        self.table.doubleClicked.connect(lambda _: self._preview_image())
        splitter.addWidget(self.table)

        detail = QFrame()
        detail.setObjectName("Card")
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(16, 14, 16, 14)
        detail_layout.setSpacing(10)

        detail_title = QLabel("报警详情")
        detail_title.setObjectName("CardTitle")
        detail_layout.addWidget(detail_title)

        self.detail_image = QLabel()
        self.detail_image.setObjectName("Snapshot")
        self.detail_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail_image.setMinimumHeight(240)
        detail_layout.addWidget(self.detail_image, 1)

        self.detail_meta = QLabel("请选择左侧报警记录查看详情")
        self.detail_meta.setObjectName("SubText")
        self.detail_meta.setWordWrap(True)
        detail_layout.addWidget(self.detail_meta)

        self.desc_edit = QTextEdit()
        self.desc_edit.setPlaceholderText("填写事件描述，例如现场情况、处理经过、责任人等")
        self.desc_edit.setFixedHeight(96)
        detail_layout.addWidget(self.desc_edit)

        suppress_row = QHBoxLayout()
        suppress_row.setSpacing(8)
        suppress_label = QLabel("标记已处理后抑制")
        suppress_label.setObjectName("FieldLabel")
        suppress_row.addWidget(suppress_label)

        self.suppress_combo = QComboBox()
        suppress_row.addWidget(self.suppress_combo)

        self.suppress_hint = QLabel("")
        self.suppress_hint.setObjectName("SubText")
        suppress_row.addWidget(self.suppress_hint)
        suppress_row.addStretch(1)
        detail_layout.addLayout(suppress_row)

        row1 = QHBoxLayout()
        row1.setSpacing(8)
        save_btn = QPushButton("保存描述")
        save_btn.setObjectName("Primary")
        save_btn.setToolTip("仅保存描述，不改变状态与抑制规则")
        save_btn.clicked.connect(self._save_description)
        row1.addWidget(save_btn)

        preview_btn = QPushButton("查看大图")
        preview_btn.clicked.connect(self._preview_image)
        row1.addWidget(preview_btn)
        row1.addStretch(1)
        detail_layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        done_btn = QPushButton("标记已处理")
        done_btn.clicked.connect(lambda: self._set_status("已处理"))
        row2.addWidget(done_btn)

        ignore_btn = QPushButton("标记已忽略")
        ignore_btn.clicked.connect(lambda: self._set_status("已忽略", self._ignore_minutes))
        row2.addWidget(ignore_btn)

        delete_btn = QPushButton("删除记录")
        delete_btn.setObjectName("Danger")
        delete_btn.clicked.connect(self._delete_record)
        row2.addWidget(delete_btn)
        row2.addStretch(1)
        detail_layout.addLayout(row2)

        splitter.addWidget(detail)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([760, 480])
        root.addWidget(splitter, 1)

        self.set_suppression_options(config.load_config())
        self.refresh()

    # ---------------- 数据 ----------------

    def set_suppression_options(self, cfg: dict) -> None:
        """按系统设置刷新可选的抑制时长。"""
        current = self.suppress_combo.currentData()
        options = config.suppress_options(cfg)
        default = int(cfg.get("desc_suppress_default_minutes", options[0]) or 0)

        self.suppress_combo.blockSignals(True)
        self.suppress_combo.clear()
        self.suppress_combo.addItem("不抑制", 0)
        for minutes in options:
            self.suppress_combo.addItem(config.format_minutes(minutes), minutes)
        if default > 0 and default not in options:
            self.suppress_combo.addItem(config.format_minutes(default), default)
        index = self.suppress_combo.findData(current if current is not None else default)
        self.suppress_combo.setCurrentIndex(max(index, 0))
        self.suppress_combo.blockSignals(False)

        self._ignore_minutes = int(cfg.get("ignore_suppress_minutes", 30) or 0)
        self.suppress_hint.setText(f"忽略后抑制 {config.format_minutes(self._ignore_minutes)}")

    def set_cameras(self, cameras: list[dict]) -> None:
        current = self.camera_combo.currentData()
        self.camera_combo.blockSignals(True)
        self.camera_combo.clear()
        self.camera_combo.addItem("全部摄像头", None)
        for camera in cameras:
            self.camera_combo.addItem(camera.get("name", ""), camera["id"])
        index = self.camera_combo.findData(current)
        self.camera_combo.setCurrentIndex(max(index, 0))
        self.camera_combo.blockSignals(False)

    def refresh(self) -> None:
        camera_id = self.camera_combo.currentData()
        status = self.status_combo.currentText()
        start = self.start_date.date().toString("yyyy-MM-dd") + " 00:00:00"
        end = self.end_date.date().toString("yyyy-MM-dd") + " 23:59:59"
        keyword = self.keyword_edit.text().strip()

        self.records = db.list_alarms(
            camera_id=camera_id,
            status=None if status == "全部" else status,
            keyword=keyword or None,
            start=start,
            end=end,
        )

        self.table.blockSignals(True)
        self.table.setRowCount(len(self.records))
        for row, record in enumerate(self.records):
            time_item = QTableWidgetItem(record.get("alarm_time", ""))
            time_item.setData(Qt.ItemDataRole.UserRole, record["id"])
            self.table.setItem(row, 0, time_item)
            self.table.setItem(row, 1, QTableWidgetItem(record.get("camera_name", "")))
            self.table.setItem(row, 2, QTableWidgetItem(record.get("alarm_type", "")))
            self.table.setItem(row, 3, QTableWidgetItem(record.get("status", "")))
            desc = record.get("description", "")
            self.table.setItem(row, 4, QTableWidgetItem(desc.replace("\n", " ")))
        self.table.blockSignals(False)

        if not self.records:
            self.current = None
            self.detail_image.clear()
            self.detail_image.setText("暂无截图")
            self.detail_meta.setText("暂无报警记录")
            self.desc_edit.setPlainText("")

    def _reset_filters(self) -> None:
        self.camera_combo.setCurrentIndex(0)
        self.status_combo.setCurrentIndex(0)
        self.start_date.setDate(QDate.currentDate().addDays(-7))
        self.end_date.setDate(QDate.currentDate())
        self.keyword_edit.clear()
        self.refresh()

    def _on_select_row(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self.records):
            return
        self._load_detail(self.records[row])

    def _load_detail(self, record: dict) -> None:
        self.current = record
        pixmap = pixmap_from(path=record.get("image_path") or None)
        set_label_pixmap(self.detail_image, pixmap, 440, 260)
        self.detail_meta.setText(
            f"时间：{record.get('alarm_time', '-')}\n"
            f"摄像头：{record.get('camera_name', '-')}\n"
            f"类型：{record.get('alarm_type', '-')}　状态：{record.get('status', '-')}"
        )
        self.desc_edit.setPlainText(record.get("description", ""))

    # ---------------- 操作 ----------------

    def _save_description(self) -> None:
        if self.current is None:
            QMessageBox.information(self, "提示", "请先选择一条报警记录")
            return
        description = self.desc_edit.toPlainText().strip()
        db.update_alarm(int(self.current["id"]), description=description)
        self.current["description"] = description
        row = self.table.currentRow()
        if row >= 0:
            self.table.item(row, 4).setText(description.replace("\n", " "))
        QMessageBox.information(self, "已保存", "事件描述已保存")

    def _set_status(self, status: str, minutes: int | None = None) -> None:
        if self.current is None:
            QMessageBox.information(self, "提示", "请先选择一条报警记录")
            return
        db.update_alarm(int(self.current["id"]), status=status)
        if minutes is None:
            minutes = int(self.suppress_combo.currentData() or 0)
        camera_id = self.current.get("camera_id")
        if camera_id and minutes > 0:
            reason = "已处理" if status == "已处理" else "忽略"
            self.suppress_requested.emit(int(camera_id), int(minutes), reason)
        self.refresh()

    def _preview_image(self) -> None:
        if self.current is None:
            return
        pixmap = pixmap_from(path=self.current.get("image_path") or None)
        if pixmap.isNull():
            QMessageBox.information(self, "提示", "该报警没有可用截图")
            return
        ImagePreviewDialog(
            f"{self.current.get('camera_name', '')} - {self.current.get('alarm_time', '')}",
            pixmap,
            self,
        ).exec()

    def _delete_record(self) -> None:
        if self.current is None:
            QMessageBox.information(self, "提示", "请先选择一条报警记录")
            return
        answer = QMessageBox.question(
            self,
            "删除确认",
            "确定删除该条报警记录及其截图？删除后不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        image_path = self.current.get("image_path") or ""
        db.delete_alarm(int(self.current["id"]))
        if image_path and os.path.exists(image_path):
            try:
                os.remove(image_path)
            except OSError:
                pass
        self.current = None
        self.refresh()