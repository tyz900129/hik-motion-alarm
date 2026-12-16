# coding=utf-8
"""全局配置与目录管理。"""
from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
SNAPSHOT_DIR = DATA_DIR / "snapshots"
CONFIG_FILE = DATA_DIR / "config.json"
DB_FILE = DATA_DIR / "alarms.db"

DEFAULT_CONFIG = {
    "voice_enabled": True,
    "voice_text": "注意，{camera} 检测到移动",
    "voice_rate": 0,
    "voice_use_osd": True,
    "talk_text": "您已进入监控区域，请注意安全",
    "popup_enabled": True,
    "cooldown_seconds": 10,
    "motion_only": True,
    "auto_start": False,
    # 处置后的报警抑制时长（分钟，0 表示不抑制）
    "ignore_suppress_minutes": 30,
    "later_suppress_minutes": 5,
    "desc_suppress_default_minutes": 30,
    "desc_suppress_options": "10,30,60,120,240",
}


def parse_minutes(text: str) -> list[int]:
    """把「10,30,60」形式的文本解析为分钟列表。"""
    values: list[int] = []
    for part in str(text or "").replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            minutes = int(float(part))
        except ValueError:
            continue
        if minutes > 0 and minutes not in values:
            values.append(minutes)
    return sorted(values)


def suppress_options(cfg: dict) -> list[int]:
    """填写描述后可供选择的抑制时长（分钟）。"""
    options = parse_minutes(cfg.get("desc_suppress_options", ""))
    return options or [10, 30, 60, 120, 240]


def format_minutes(minutes: int) -> str:
    minutes = int(minutes or 0)
    if minutes <= 0:
        return "不抑制"
    if minutes < 60:
        return f"{minutes} 分钟"
    if minutes % 60 == 0:
        return f"{minutes // 60} 小时"
    return f"{minutes // 60} 小时 {minutes % 60} 分"


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    ensure_dirs()
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        try:
            loaded = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except (OSError, ValueError):
            pass
    return cfg


def save_config(cfg: dict) -> None:
    ensure_dirs()
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")