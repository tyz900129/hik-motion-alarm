# coding=utf-8
"""海康威视 ISAPI 客户端。

功能：
- 读取设备信息
- 抓图（JPEG 快照）
- 读取/开启移动侦测并勾选「通知监控中心」
- 订阅报警流 /ISAPI/Event/notification/alertStream

仅使用 HTTP + ISAPI，无需 HCNetSDK 动态库，适用于海康 IPC / NVR。
"""
from __future__ import annotations

import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime

import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth


class IsapiError(Exception):
    """ISAPI 交互异常。"""


EVENT_TYPE_NAMES = {
    "VMD": "移动侦测",
    "motiondetection": "移动侦测",
    "motion": "移动侦测",
    "PIR": "人体红外",
    "linedetection": "越界侦测",
    "fielddetection": "区域入侵",
    "regionEntrance": "进入区域",
    "regionExiting": "离开区域",
    "loitering": "徘徊侦测",
    "videoloss": "视频丢失",
    "tamperdetection": "画面遮挡",
    "io": "报警输入",
    "faceDetection": "人脸检测",
    "unattendedBaggage": "遗留物品",
    "attendedBaggage": "物品拿取",
}

MOTION_TYPES = {"VMD", "motiondetection", "motion", "PIR"}


def event_name(event_type: str) -> str:
    return EVENT_TYPE_NAMES.get(event_type, event_type or "未知事件")


def is_motion_event(event_type: str) -> bool:
    return (event_type or "") in MOTION_TYPES


def normalize_time(value: str) -> str:
    """把设备上报的 ISO 时间（2026-12-15T10:20:30+08:00）转为本地展示格式。"""
    if not value:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    text = str(value).strip().replace("T", " ")
    text = text.split("+")[0].replace("Z", "").strip()
    return text[:19]


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_text(root: ET.Element, name: str) -> str:
    for node in root.iter():
        if _local(node.tag) == name:
            return (node.text or "").strip()
    return ""


def _set_text(root: ET.Element, name: str, value: str) -> None:
    for node in root.iter():
        if _local(node.tag) == name:
            node.text = value
            return
    ET.SubElement(root, name).text = value


def parse_alert(xml_text: str) -> dict | None:
    """解析 EventNotificationAlert 报文，提取关键字段。"""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    fields = ("eventType", "eventState", "dateTime", "channelID", "eventDescription", "ipAddress")
    data: dict = {}
    for node in root.iter():
        name = _local(node.tag)
        if name in fields and name not in data:
            data[name] = (node.text or "").strip()
    return data or None


class IsapiClient:
    def __init__(self, camera: dict, timeout: float = 8.0):
        self.host = str(camera.get("host") or "").strip()
        self.port = int(camera.get("port") or 80)
        self.username = str(camera.get("username") or "")
        self.password = str(camera.get("password") or "")
        self.channel = int(camera.get("channel") or 1)
        self.timeout = timeout
        self.base = f"http://{self.host}:{self.port}"
        self._lock = threading.Lock()
        self._active_response = None

    # ---------------- 基础请求 ----------------

    def _session(self, mode: str) -> requests.Session:
        session = requests.Session()
        session.trust_env = False  # 忽略系统代理，避免内网请求被代理拦截
        if mode == "digest":
            session.auth = HTTPDigestAuth(self.username, self.password)
        else:
            session.auth = HTTPBasicAuth(self.username, self.password)
        return session

    def _request(self, method: str, path: str, timeout: float | None = None, **kwargs) -> requests.Response:
        url = self.base + path
        last_status = None
        for mode in ("digest", "basic"):
            with self._session(mode) as session:
                try:
                    response = session.request(
                        method, url, timeout=timeout or self.timeout, **kwargs
                    )
                except requests.RequestException as exc:
                    raise IsapiError(f"连接设备失败：{exc}") from exc
            if response.status_code == 401:
                last_status = 401
                continue
            return response
        if last_status == 401:
            raise IsapiError("认证失败（401），请检查用户名和密码")
        raise IsapiError("请求设备失败")

    def _get_xml(self, path: str) -> str:
        response = self._request("GET", path)
        if response.status_code != 200:
            raise IsapiError(f"读取配置失败，HTTP {response.status_code}")
        return response.text

    # ---------------- 设备能力 ----------------

    def device_info(self) -> dict:
        root = ET.fromstring(self._get_xml("/ISAPI/System/deviceInfo"))
        result = {}
        for name in ("deviceName", "deviceID", "model", "serialNumber", "firmwareVersion", "deviceType"):
            result[name] = _find_text(root, name)
        return result

    def snapshot(self) -> bytes:
        """抓取一路 JPEG 快照。"""
        path = f"/ISAPI/Streaming/channels/{self.channel}01/picture"
        response = self._request("GET", path, timeout=max(self.timeout, 10))
        if response.status_code != 200 or not response.content:
            raise IsapiError(f"抓图失败，HTTP {response.status_code}")
        data = response.content
        if not data.startswith(b"\xff\xd8"):
            raise IsapiError("抓图返回内容不是 JPEG，请检查通道号是否正确")
        return data

    # ---------------- 通道名称 / 能力 ----------------

    def read_channel_name(self) -> str:
        """读取通道名称（设备端「通道名称」配置），失败返回空字符串。"""
        channel = self.channel
        for path in (
            f"/ISAPI/System/Video/inputs/channels/{channel}",
            f"/ISAPI/ContentMgmt/InputProxy/channels/{channel}",
        ):
            try:
                response = self._request("GET", path)
            except IsapiError:
                continue
            if response.status_code != 200 or not response.text.strip():
                continue
            try:
                root = ET.fromstring(response.text)
            except ET.ParseError:
                continue
            name = _find_text(root, "name")
            if name:
                return name
        for path in ("/ISAPI/System/Video/inputs/channels", "/ISAPI/ContentMgmt/InputProxy/channels"):
            try:
                response = self._request("GET", path)
            except IsapiError:
                continue
            if response.status_code != 200 or not response.text.strip():
                continue
            try:
                root = ET.fromstring(response.text)
            except ET.ParseError:
                continue
            for node in root.iter():
                if _local(node.tag) not in ("VideoInputChannel", "InputProxyChannel"):
                    continue
                channel_id = ""
                channel_name = ""
                for child in node:
                    tag = _local(child.tag)
                    if tag == "id":
                        channel_id = (child.text or "").strip()
                    elif tag == "name":
                        channel_name = (child.text or "").strip()
                if channel_name and (not channel_id or channel_id == str(channel)):
                    return channel_name
        return ""

    def capabilities(self) -> dict:
        """探测设备能力：音频、对讲通道、支持的报警事件。"""
        info: dict = {"audio": False, "two_way_audio": [], "events": [], "system": [], "ok": False}
        try:
            response = self._request("GET", "/ISAPI/System/capabilities")
        except IsapiError:
            response = None
        if response is not None and response.status_code == 200 and response.text.strip():
            try:
                root = ET.fromstring(response.text)
            except ET.ParseError:
                root = None
            if root is not None:
                info["ok"] = True
                info["system"] = sorted({_local(child.tag) for child in root})
                for node in root.iter():
                    tag = _local(node.tag)
                    if tag == "AudioCapabilities":
                        info["audio"] = True
                    elif tag == "EventCapabilities":
                        info["events"] = sorted({_local(child.tag) for child in node})
        info["two_way_audio"] = self.two_way_audio_channels()
        if info["two_way_audio"]:
            info["audio"] = True
        return info

    def two_way_audio_channels(self) -> list[dict]:
        try:
            response = self._request("GET", "/ISAPI/System/TwoWayAudio/channels")
        except IsapiError:
            return []
        if response.status_code != 200 or not response.text.strip():
            return []
        try:
            root = ET.fromstring(response.text)
        except ET.ParseError:
            return []
        channels: list[dict] = []
        for node in root.iter():
            if _local(node.tag) not in ("AudioChannel", "TwoWayAudioChannel"):
                continue
            channel_id = ""
            compression = ""
            for child in node:
                tag = _local(child.tag)
                if tag == "id":
                    channel_id = (child.text or "").strip()
                elif tag in ("audioCompressionType", "compressionType"):
                    compression = (child.text or "").strip()
            channels.append({"id": channel_id or "1", "compression": compression})
        if not channels:
            channel_id = _find_text(root, "id")
            if channel_id:
                channels.append(
                    {"id": channel_id, "compression": _find_text(root, "audioCompressionType")}
                )
        return channels

    # ---------------- 双向对讲 ----------------

    def open_two_way_audio(self, channel: str = "1") -> None:
        response = self._request(
            "PUT",
            f"/ISAPI/System/TwoWayAudio/channels/{channel}/open",
            data=b"",
            headers={"Content-Type": "application/octet-stream"},
        )
        if response.status_code not in (200, 201, 204):
            raise IsapiError(f"开启对讲失败，HTTP {response.status_code}")

    def close_two_way_audio(self, channel: str = "1") -> None:
        try:
            self._request(
                "PUT",
                f"/ISAPI/System/TwoWayAudio/channels/{channel}/close",
                data=b"",
                headers={"Content-Type": "application/octet-stream"},
            )
        except IsapiError:
            pass

    def send_two_way_audio(self, channel: str, data: bytes, chunk_size: int = 1280) -> None:
        """按 8k G.711 实时节奏流式推送音频（chunk 1280 字节约 160ms）。"""
        if not data:
            raise IsapiError("音频数据为空")
        url = self.base + f"/ISAPI/System/TwoWayAudio/channels/{channel}/audioData"
        interval = chunk_size / 8000.0
        read_timeout = max(8.0, len(data) / 8000.0 + 4.0)
        for mode in ("digest", "basic"):
            with self._session(mode) as session:
                try:
                    # 先完成一次鉴权，避免流式请求体在 401 重试时被消耗
                    probe = session.get(self.base + "/ISAPI/System/deviceInfo", timeout=self.timeout)
                except requests.RequestException as exc:
                    raise IsapiError(f"发送音频失败：{exc}") from exc
                if probe.status_code == 401:
                    continue
                if probe.status_code != 200:
                    raise IsapiError(f"发送音频失败，鉴权异常 HTTP {probe.status_code}")

                sent = {"bytes": 0}

                def body():
                    for offset in range(0, len(data), chunk_size):
                        chunk = data[offset:offset + chunk_size]
                        sent["bytes"] += len(chunk)
                        yield chunk
                        time.sleep(interval)

                headers = {
                    "Content-Type": "application/octet-stream",
                    "Content-Length": str(len(data)),
                }
                try:
                    response = session.put(
                        url, data=body(), headers=headers, timeout=(5, read_timeout)
                    )
                except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
                    if sent["bytes"] >= len(data):
                        return  # 设备播完才回包/断开，音频已全部发送
                    raise IsapiError("发送音频超时")
                except requests.RequestException as exc:
                    raise IsapiError(f"发送音频失败：{exc}") from exc
                if response.status_code not in (200, 201, 204):
                    raise IsapiError(f"发送音频失败，HTTP {response.status_code}")
                return
        raise IsapiError("认证失败（401），请检查用户名和密码")

    # ---------------- OSD 文字 ----------------

    def _osd_paths(self) -> list[str]:
        channel = self.channel
        return [
            f"/ISAPI/System/Video/inputs/channels/{channel}/overlays",
            f"/ISAPI/ContentMgmt/InputProxy/channels/{channel}/overlays",
            f"/ISAPI/System/Video/inputs/channels/{channel}/overlays/text",
        ]

    def read_osd_text(self) -> str:
        """读取摄像头 OSD 叠加文字（通常是通道名称），失败返回空字符串。"""
        for path in self._osd_paths():
            response = self._request("GET", path)
            if response.status_code != 200 or not response.text.strip():
                continue
            text = self._extract_osd_text(response.text)
            if text:
                return text
        return ""

    @staticmethod
    def _extract_osd_text(xml_text: str) -> str:
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return ""
        enabled_texts: list[str] = []
        all_texts: list[str] = []
        for node in root.iter():
            if _local(node.tag) != "TextOverlay":
                continue
            display = ""
            enabled = None
            for child in node:
                name = _local(child.tag)
                if name == "displayText":
                    display = (child.text or "").strip()
                elif name == "enabled":
                    enabled = (child.text or "").strip().lower() in ("true", "1")
            if not display:
                continue
            all_texts.append(display)
            if enabled is not False:
                enabled_texts.append(display)
        if enabled_texts:
            return enabled_texts[0]
        return all_texts[0] if all_texts else ""

    # ---------------- 移动侦测配置 ----------------

    def _motion_paths(self) -> list[str]:
        return [
            f"/ISAPI/System/Video/inputs/channels/{self.channel}/motionDetection",
            f"/ISAPI/ContentMgmt/InputProxy/channels/{self.channel}/motionDetection",
        ]

    def read_motion_detection(self) -> tuple[str, str]:
        last_error = "未知错误"
        for path in self._motion_paths():
            response = self._request("GET", path)
            if response.status_code == 200 and response.text.strip():
                return path, response.text
            last_error = f"HTTP {response.status_code}"
        raise IsapiError(f"读取移动侦测配置失败（{last_error}）")

    def enable_motion_detection(self) -> str:
        """开启移动侦测并勾选通知监控中心，返回结果说明。"""
        path, text = self.read_motion_detection()
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise IsapiError("设备返回的移动侦测配置无法解析") from exc

        namespace = root.tag[1:].split("}")[0] if root.tag.startswith("{") else ""
        if namespace:
            ET.register_namespace("", namespace)

        _set_text(root, "enabled", "true")
        _set_text(root, "notifySurveillanceCenter", "true")

        body = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        response = self._request(
            "PUT", path, data=body, headers={"Content-Type": "application/xml"}
        )
        if response.status_code not in (200, 201):
            raise IsapiError(f"写入移动侦测配置失败，HTTP {response.status_code}")

        _, verify_text = self.read_motion_detection()
        try:
            enabled = _find_text(ET.fromstring(verify_text), "enabled").lower() in ("true", "1")
        except ET.ParseError:
            enabled = False
        if enabled:
            return "移动侦测已开启，并已勾选「通知监控中心」"
        return "配置已提交，但设备返回仍为关闭，请登录摄像头 Web 页面手动开启移动侦测"

    # ---------------- 报警流 ----------------

    def watch(self, stop_event: threading.Event, on_event) -> None:
        """订阅报警流，事件回调 on_event(dict)。阻塞直到断开或 stop_event 置位。"""
        url = self.base + "/ISAPI/Event/notification/alertStream"
        for mode in ("digest", "basic"):
            session = self._session(mode)
            response = None
            try:
                response = session.get(
                    url, stream=True, timeout=(5, 300), headers={"Accept": "application/xml"}
                )
                with self._lock:
                    self._active_response = response
                if response.status_code == 401:
                    continue
                if response.status_code != 200:
                    raise IsapiError(f"订阅报警流失败，HTTP {response.status_code}")
                self._consume_stream(response, stop_event, on_event)
                return
            except requests.RequestException:
                if stop_event.is_set():
                    return
                raise
            finally:
                with self._lock:
                    self._active_response = None
                if response is not None:
                    try:
                        response.close()
                    except Exception:
                        pass
                session.close()
        raise IsapiError("认证失败（401），请检查用户名和密码")

    @staticmethod
    def _consume_stream(response, stop_event: threading.Event, on_event) -> None:
        buffer = b""
        start_mark = b"<EventNotificationAlert"
        end_mark = b"</EventNotificationAlert>"
        for chunk in response.iter_content(chunk_size=1024):
            if stop_event.is_set():
                return
            if not chunk:
                continue
            buffer += chunk
            while True:
                start = buffer.find(start_mark)
                if start < 0:
                    if len(buffer) > 8192:
                        buffer = buffer[-8192:]
                    break
                end = buffer.find(end_mark, start)
                if end < 0:
                    if len(buffer) > 262144:
                        buffer = buffer[-131072:]
                    break
                block = buffer[start:end + len(end_mark)]
                buffer = buffer[end + len(end_mark):]
                event = parse_alert(block.decode("utf-8", "ignore"))
                if event:
                    on_event(event)

    def close(self) -> None:
        """中断正在进行的报警流（供停止监控时调用）。"""
        with self._lock:
            response = self._active_response
            self._active_response = None
        if response is not None:
            try:
                response.close()
            except Exception:
                pass