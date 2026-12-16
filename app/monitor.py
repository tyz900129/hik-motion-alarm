# coding=utf-8
"""摄像头监控线程与报警管理。"""
from __future__ import annotations

import threading
import time
from datetime import datetime

from PySide6.QtCore import QObject, QThread, Signal

from . import config, db, schedule
from .isapi import IsapiClient, event_name, is_motion_event, normalize_time

STATE_TEXT = {
    "running": "监控中",
    "connecting": "连接中",
    "reconnecting": "重连中",
    "error": "异常",
    "stopped": "未监控",
}


class CameraWorker(QThread):
    """单路摄像头的报警流监听线程。"""

    event = Signal(dict)
    state = Signal(int, str, str)  # 摄像头ID, 状态, 说明

    def __init__(self, camera: dict, cfg_provider, parent=None):
        super().__init__(parent)
        self.camera = dict(camera)
        self._cfg = cfg_provider
        self._stop = threading.Event()
        self._client: IsapiClient | None = None
        self._client_lock = threading.Lock()
        self._last_alarm = 0.0
        self._device_name = ""

    def stop(self) -> None:
        self._stop.set()
        with self._client_lock:
            client = self._client
        if client is not None:
            client.close()

    def run(self) -> None:
        camera_id = int(self.camera["id"])
        first = True
        while not self._stop.is_set():
            client = IsapiClient(self.camera)
            with self._client_lock:
                self._client = client
            if not self._device_name:
                self._device_name = self._read_device_name(client)
            if first:
                self.state.emit(camera_id, "connecting", "正在连接报警流…")
            else:
                self.state.emit(camera_id, "reconnecting", "正在重连报警流…")
            try:
                client.watch(self._stop, lambda evt, c=client: self._on_event(c, evt))
                if self._stop.is_set():
                    break
                self.state.emit(camera_id, "error", "报警流已断开")
            except Exception as exc:  # 网络/认证等异常，进入重连
                if self._stop.is_set():
                    break
                self.state.emit(camera_id, "error", str(exc))
            finally:
                with self._client_lock:
                    self._client = None
            first = False
            if self._stop.wait(5):
                break
        self.state.emit(camera_id, "stopped", "监控已停止")

    def _read_device_name(self, client: IsapiClient) -> str:
        """优先使用设备通道名称，其次 OSD 叠加文字。"""
        for getter in (client.read_channel_name, client.read_osd_text):
            try:
                name = getter()
            except Exception:
                name = ""
            if name:
                return name
        return ""

    def _on_event(self, client: IsapiClient, evt: dict) -> None:
        event_type = evt.get("eventType", "")
        state = (evt.get("eventState") or "").strip().lower()
        if state and state != "active":
            return
        cfg = self._cfg()
        if cfg.get("motion_only", True) and not is_motion_event(event_type):
            return

        cooldown = float(cfg.get("cooldown_seconds", 10) or 0)
        now = time.monotonic()
        if now - self._last_alarm < cooldown:
            return
        self._last_alarm = now

        image = b""
        error = ""
        try:
            image = client.snapshot()
        except Exception as exc:
            error = str(exc)

        self.event.emit(
            {
                "camera_id": int(self.camera["id"]),
                "camera_name": self.camera.get("name", ""),
                "device_name": self._device_name,
                "alarm_type": event_name(event_type),
                "alarm_time": normalize_time(evt.get("dateTime", "")),
                "image": image,
                "snapshot_error": error,
                "raw_event_type": event_type,
            }
        )


class MonitorManager(QObject):
    """管理所有摄像头的监听线程，并负责落库、截图存储。"""

    alarm_created = Signal(dict)
    status_changed = Signal(dict)
    suppression_changed = Signal(dict)
    log = Signal(str)

    def __init__(self, cfg_provider, parent=None):
        super().__init__(parent)
        self._cfg = cfg_provider
        self._workers: dict[int, CameraWorker] = {}
        self._cameras: dict[int, dict] = {}
        self._states: dict[int, dict] = {}
        # 摄像头ID -> {"until": 时间戳, "minutes": 分钟, "reason": 处置动作}
        self._suppress: dict[int, dict] = {}
        # 非布防时段忽略日志的节流时间戳（摄像头ID -> monotonic）
        self._disarmed_log: dict[int, float] = {}

    # ---------------- 启停 ----------------

    def is_running(self, camera_id: int) -> bool:
        return camera_id in self._workers

    def state_of(self, camera_id: int) -> dict:
        return self._states.get(camera_id, {"state": "stopped", "message": ""})

    def states(self) -> dict[int, dict]:
        return dict(self._states)

    def start_camera(self, camera: dict) -> None:
        camera_id = int(camera["id"])
        if camera_id in self._workers:
            return
        self._cameras[camera_id] = dict(camera)
        worker = CameraWorker(camera, self._cfg, self)
        worker.event.connect(lambda payload, cam=dict(camera): self._on_event(cam, payload))
        worker.state.connect(self._on_state)
        self._workers[camera_id] = worker
        worker.start()
        self.log.emit(f"开始监控：{camera.get('name')}")

    def stop_camera(self, camera_id: int) -> None:
        worker = self._workers.pop(camera_id, None)
        if worker is None:
            return
        worker.stop()
        if not worker.wait(5000):
            worker.terminate()
            worker.wait(1000)
        worker.deleteLater()
        self._states[int(camera_id)] = {"state": "stopped", "message": "监控已停止"}
        self.status_changed.emit(self._status_payload(int(camera_id), "stopped", "监控已停止"))
        self.log.emit(f"停止监控：{self._cameras.get(int(camera_id), {}).get('name', camera_id)}")

    def start_all(self, cameras: list[dict]) -> None:
        for camera in cameras:
            if camera.get("enabled"):
                self.start_camera(camera)

    def stop_all(self) -> None:
        for camera_id in list(self._workers.keys()):
            self.stop_camera(camera_id)

    def stop_missing(self, valid_ids: set[int]) -> None:
        for camera_id in list(self._workers.keys()):
            if camera_id not in valid_ids:
                self.stop_camera(camera_id)

    def shutdown(self) -> None:
        self.stop_all()

    # ---------------- 内部 ----------------

    def _status_payload(self, camera_id: int, state: str, message: str) -> dict:
        camera = self._cameras.get(camera_id, {})
        return {
            "camera_id": camera_id,
            "camera_name": camera.get("name", ""),
            "state": state,
            "state_text": STATE_TEXT.get(state, state),
            "message": message,
        }

    def _on_state(self, camera_id: int, state: str, message: str) -> None:
        self._states[int(camera_id)] = {"state": state, "message": message}
        self.status_changed.emit(self._status_payload(int(camera_id), state, message))

    # ---------------- 报警抑制 ----------------

    def suppress_camera(self, camera_id: int | None, minutes: int, reason: str = "") -> None:
        """处置报警后，在指定分钟数内不再对该摄像头产生报警记录/弹窗/播报。"""
        minutes = int(minutes or 0)
        if not camera_id or minutes <= 0:
            return
        camera_id = int(camera_id)
        self._suppress[camera_id] = {
            "until": time.time() + minutes * 60,
            "minutes": minutes,
            "reason": reason,
        }
        self.suppression_changed.emit(self._suppression_payload(camera_id))
        self.log.emit(
            f"{self._cameras.get(camera_id, {}).get('name', camera_id)} 报警已抑制 "
            f"{config.format_minutes(minutes)}（{reason or '处理后'}）"
        )

    def clear_suppression(self, camera_id: int) -> None:
        if self._suppress.pop(int(camera_id), None) is not None:
            self.suppression_changed.emit(self._suppression_payload(int(camera_id)))

    def suppression_of(self, camera_id: int) -> dict | None:
        camera_id = int(camera_id)
        if camera_id not in self._suppress:
            return None
        return self._suppression_payload(camera_id)

    def is_suppressed(self, camera_id: int) -> bool:
        """是否处于抑制期（到期会自动清除并通知界面）。"""
        return self._in_suppression(int(camera_id))

    def _suppression_payload(self, camera_id: int) -> dict:
        camera = self._cameras.get(camera_id, {})
        entry = self._suppress.get(camera_id)
        if not entry:
            return {
                "camera_id": camera_id,
                "camera_name": camera.get("name", ""),
                "active": False,
            }
        return {
            "camera_id": camera_id,
            "camera_name": camera.get("name", ""),
            "active": True,
            "until": datetime.fromtimestamp(entry["until"]).strftime("%Y-%m-%d %H:%M:%S"),
            "until_text": datetime.fromtimestamp(entry["until"]).strftime("%H:%M:%S"),
            "minutes": entry["minutes"],
            "reason": entry["reason"],
        }

    def _in_suppression(self, camera_id: int) -> bool:
        """判断是否仍在抑制期；到期自动清除并通知界面。"""
        entry = self._suppress.get(camera_id)
        if not entry:
            return False
        if time.time() < entry["until"]:
            return True
        self._suppress.pop(camera_id, None)
        self.suppression_changed.emit(self._suppression_payload(camera_id))
        return False

    def _on_event(self, camera: dict, payload: dict) -> None:
        camera_id = int(camera["id"])
        # 布防时段判定（服务端）：不在时段内直接忽略，不落库、不弹窗、不播报、不自动喊话
        if not schedule.is_armed(db.list_arm_rules(camera_id), datetime.now()):
            last = self._disarmed_log.get(camera_id, 0.0)
            if time.monotonic() - last > 60:
                self._disarmed_log[camera_id] = time.monotonic()
                name = camera.get("name") or camera_id
                self.log.emit(f"{name} 当前不在布防时段，已忽略移动侦测事件")
            return
        if self._in_suppression(camera_id):
            return

        image = payload.get("image") or b""
        image_path = ""
        if image:
            day = datetime.now().strftime("%Y%m%d")
            folder = config.SNAPSHOT_DIR / day
            folder.mkdir(parents=True, exist_ok=True)
            filename = f"cam{camera['id']}_{datetime.now().strftime('%H%M%S_%f')[:-3]}.jpg"
            path = folder / filename
            try:
                path.write_bytes(image)
                image_path = str(path)
            except OSError as exc:
                self.log.emit(f"截图保存失败：{exc}")

        alarm_id = db.add_alarm(
            camera_id=int(camera["id"]),
            camera_name=camera.get("name", ""),
            alarm_type=payload.get("alarm_type", ""),
            alarm_time=payload.get("alarm_time") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            image_path=image_path,
        )
        record = db.get_alarm(alarm_id)
        if record is None:
            return
        record["image"] = image
        record["device_name"] = payload.get("device_name") or ""
        self.alarm_created.emit(record)