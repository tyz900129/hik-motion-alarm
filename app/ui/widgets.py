# coding=utf-8
"""通用控件与后台小任务。"""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import isapi


def pixmap_from(image: bytes | None = None, path: str | None = None) -> QPixmap:
    pm = QPixmap()
    if image:
        pm.loadFromData(image)
    elif path:
        pm.load(path)
    return pm


def set_label_pixmap(label: QLabel, pixmap: QPixmap, max_w: int, max_h: int) -> None:
    if pixmap is None or pixmap.isNull():
        label.clear()
        label.setText("暂无截图")
        return
    label.setText("")
    label.setPixmap(
        pixmap.scaled(
            max_w,
            max_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    )


class ImagePreviewDialog(QDialog):
    """大图预览（页内弹窗，不打开外部程序）。"""

    def __init__(self, title: str, pixmap: QPixmap, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title or "截图预览")
        self.resize(960, 680)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        label = QLabel()
        label.setObjectName("Snapshot")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label, 1)

        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignRight)

        self._label = label
        self._source = pixmap
        set_label_pixmap(label, pixmap, 920, 590)

    def resizeEvent(self, event):  # 跟随窗口缩放
        super().resizeEvent(event)
        set_label_pixmap(self._label, self._source, self.width() - 40, self.height() - 90)


class SnapshotWorker(QThread):
    """手动抓图任务。"""

    done = Signal(bool, bytes, str)

    def __init__(self, camera: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)

    def run(self) -> None:
        client = isapi.IsapiClient(self.camera)
        try:
            self.done.emit(True, client.snapshot(), "")
        except Exception as exc:
            self.done.emit(False, b"", str(exc))
        finally:
            client.close()


class TestCameraWorker(QThread):
    """连接测试任务。"""

    done = Signal(bool, str)

    def __init__(self, camera: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)

    def run(self) -> None:
        client = isapi.IsapiClient(self.camera)
        try:
            info = client.device_info()
            snapshot = client.snapshot()
            channel_name = client.read_channel_name() or client.read_osd_text()
            lines = [
                "连接成功",
                f"设备名称：{info.get('deviceName') or '-'}",
                f"设备型号：{info.get('model') or '-'}",
                f"序列号：{info.get('serialNumber') or '-'}",
                f"固件版本：{info.get('firmwareVersion') or '-'}",
                f"通道名称：{channel_name or '未读取到'}",
                f"抓图大小：{len(snapshot)} 字节",
            ]
            self.done.emit(True, "\n".join(lines))
        except Exception as exc:
            self.done.emit(False, str(exc))
        finally:
            client.close()


class EnableMotionWorker(QThread):
    """开启移动侦测上报任务。"""

    done = Signal(bool, str)

    def __init__(self, camera: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)

    def run(self) -> None:
        client = isapi.IsapiClient(self.camera)
        try:
            self.done.emit(True, client.enable_motion_detection())
        except Exception as exc:
            self.done.emit(False, str(exc))
        finally:
            client.close()


class CapabilityWorker(QThread):
    """摄像头能力探测：通道名称、音频、对讲通道、报警事件。"""

    done = Signal(bool, str)

    def __init__(self, camera: dict, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)

    def run(self) -> None:
        client = isapi.IsapiClient(self.camera)
        try:
            info = client.device_info()
            caps = client.capabilities()
            channel_name = client.read_channel_name()
            osd_text = client.read_osd_text()
            lines = [
                f"设备名称：{info.get('deviceName') or '-'}",
                f"设备型号：{info.get('model') or '-'}",
                f"序列号：{info.get('serialNumber') or '-'}",
                f"固件版本：{info.get('firmwareVersion') or '-'}",
                f"通道名称：{channel_name or '未读取到'}",
                f"OSD 文字：{osd_text or '未读取到'}",
                f"音频能力：{'支持' if caps['audio'] else '未声明'}",
            ]
            if caps["two_way_audio"]:
                items = "、".join(
                    f"通道{c['id']}（{c['compression'] or '未知编码'}）"
                    for c in caps["two_way_audio"]
                )
                lines.append(f"双向对讲：支持，{items}")
            else:
                lines.append("双向对讲：未检测到对讲通道，无法远程喊话")
            if caps["events"]:
                lines.append("报警事件：" + "、".join(caps["events"][:12]))
            if not caps["ok"]:
                lines.append("（设备未返回能力集，以上为接口探测结果）")
            self.done.emit(True, "\n".join(lines))
        except Exception as exc:
            self.done.emit(False, str(exc))
        finally:
            client.close()


class TalkWorker(QThread):
    """远程喊话：文本转语音后通过 ISAPI 对讲通道播出。"""

    done = Signal(bool, str)

    def __init__(self, camera: dict, text: str, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)
        self.text = text

    def run(self) -> None:
        client = isapi.IsapiClient(self.camera)
        try:
            channels = client.two_way_audio_channels()
            if not channels:
                raise isapi.IsapiError("未检测到对讲通道，该摄像头可能不支持双向音频")
            compression = str(channels[0].get("compression") or "").lower()
            if "aac" in compression or "g722" in compression:
                raise isapi.IsapiError(f"设备对讲编码为 {compression}，当前仅支持 G.711")
            from ..speech import synthesize_g711

            law = "alaw" if "alaw" in compression else "ulaw"
            data = synthesize_g711(self.text, law)
            channel = str(channels[0].get("id") or "1")
            client.open_two_way_audio(channel)
            try:
                client.send_two_way_audio(channel, data)
            finally:
                client.close_two_way_audio(channel)
            self.done.emit(True, f"已发送约 {len(data) / 8000:.1f} 秒语音到摄像头")
        except Exception as exc:
            self.done.emit(False, str(exc))
        finally:
            client.close()


def form_label(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("FieldLabel")
    return label


def page_hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SubText")
    label.setWordWrap(True)
    return label


def hline_spacer() -> QWidget:
    spacer = QWidget()
    spacer.setFixedHeight(1)
    return spacer