# coding=utf-8
"""SQLite 数据访问：摄像头与报警记录。"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Iterator

from . import config


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


DEFAULT_TALK_PRESETS = (
    ("提示离开", "您已进入监控区域，请立即离开"),
    ("注意安全", "您已进入监控区域，请注意安全"),
    ("禁止停车", "此处禁止停车，请立即驶离"),
)


def init_db() -> None:
    with session() as conn:
        has_presets_table = (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='talk_presets'"
            ).fetchone()
            is not None
        )
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS cameras (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                host TEXT NOT NULL,
                port INTEGER NOT NULL DEFAULT 80,
                username TEXT NOT NULL DEFAULT '',
                password TEXT NOT NULL DEFAULT '',
                channel INTEGER NOT NULL DEFAULT 1,
                enabled INTEGER NOT NULL DEFAULT 1,
                auto_talk INTEGER NOT NULL DEFAULT 0,
                talk_preset_id INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS alarms (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id INTEGER,
                camera_name TEXT NOT NULL DEFAULT '',
                alarm_type TEXT NOT NULL DEFAULT '',
                alarm_time TEXT NOT NULL,
                image_path TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '未处理',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS talk_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS arm_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                camera_id INTEGER NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                days TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6',
                start_min INTEGER NOT NULL DEFAULT 0,
                end_min INTEGER NOT NULL DEFAULT 1440,
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_alarms_time ON alarms(alarm_time);
            CREATE INDEX IF NOT EXISTS idx_alarms_camera ON alarms(camera_id);
            CREATE INDEX IF NOT EXISTS idx_arm_rules_camera ON arm_rules(camera_id);
            """
        )
        # 旧数据库补字段：报警自动喊话开关、绑定的喊话话术预设
        camera_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cameras)")}
        if "auto_talk" not in camera_columns:
            conn.execute("ALTER TABLE cameras ADD COLUMN auto_talk INTEGER NOT NULL DEFAULT 0")
        if "talk_preset_id" not in camera_columns:
            conn.execute(
                "ALTER TABLE cameras ADD COLUMN talk_preset_id INTEGER NOT NULL DEFAULT 0"
            )
        if not has_presets_table:
            for name, content in DEFAULT_TALK_PRESETS:
                conn.execute(
                    "INSERT INTO talk_presets(name, content, created_at) VALUES(?, ?, ?)",
                    (name, content, _now()),
                )


# ---------------- 摄像头 ----------------

def list_cameras(enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM cameras"
    if enabled_only:
        sql += " WHERE enabled = 1"
    sql += " ORDER BY id"
    with session() as conn:
        return [dict(row) for row in conn.execute(sql)]


def get_camera(camera_id: int) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM cameras WHERE id = ?", (camera_id,)).fetchone()
        return dict(row) if row else None


def add_camera(data: dict) -> int:
    with session() as conn:
        cur = conn.execute(
            """INSERT INTO cameras(name, host, port, username, password, channel, enabled,
                                   auto_talk, talk_preset_id, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["name"], data["host"], int(data.get("port") or 80),
                data.get("username", ""), data.get("password", ""),
                int(data.get("channel") or 1), 1 if data.get("enabled", True) else 0,
                1 if data.get("auto_talk", False) else 0,
                int(data.get("talk_preset_id") or 0), _now(),
            ),
        )
        return int(cur.lastrowid)


def update_camera(camera_id: int, data: dict) -> None:
    with session() as conn:
        conn.execute(
            """UPDATE cameras SET name=?, host=?, port=?, username=?, password=?, channel=?, enabled=?,
                                  auto_talk=?, talk_preset_id=?
               WHERE id=?""",
            (
                data["name"], data["host"], int(data.get("port") or 80),
                data.get("username", ""), data.get("password", ""),
                int(data.get("channel") or 1), 1 if data.get("enabled", True) else 0,
                1 if data.get("auto_talk", False) else 0,
                int(data.get("talk_preset_id") or 0), camera_id,
            ),
        )


def delete_camera(camera_id: int) -> None:
    with session() as conn:
        conn.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
        conn.execute("DELETE FROM arm_rules WHERE camera_id = ?", (camera_id,))
        # 保留历史报警记录，仅解除摄像头关联
        conn.execute("UPDATE alarms SET camera_id = NULL WHERE camera_id = ?", (camera_id,))


# ---------------- 报警记录 ----------------

def add_alarm(
    camera_id: int | None,
    camera_name: str,
    alarm_type: str,
    alarm_time: str,
    image_path: str,
    description: str = "",
) -> int:
    with session() as conn:
        cur = conn.execute(
            """INSERT INTO alarms(camera_id, camera_name, alarm_type, alarm_time, image_path,
                                  description, status, created_at)
               VALUES(?, ?, ?, ?, ?, ?, '未处理', ?)""",
            (camera_id, camera_name, alarm_type, alarm_time, image_path, description, _now()),
        )
        return int(cur.lastrowid)


def get_alarm(alarm_id: int) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM alarms WHERE id = ?", (alarm_id,)).fetchone()
        return dict(row) if row else None


def update_alarm(alarm_id: int, description: str | None = None, status: str | None = None) -> None:
    sets: list[str] = []
    params: list = []
    if description is not None:
        sets.append("description = ?")
        params.append(description)
    if status is not None:
        sets.append("status = ?")
        params.append(status)
    if not sets:
        return
    params.append(alarm_id)
    with session() as conn:
        conn.execute(f"UPDATE alarms SET {', '.join(sets)} WHERE id = ?", params)


def list_alarms(
    camera_id: int | None = None,
    status: str | None = None,
    keyword: str | None = None,
    start: str | None = None,
    end: str | None = None,
    limit: int = 500,
) -> list[dict]:
    sql = "SELECT * FROM alarms WHERE 1 = 1"
    params: list = []
    if camera_id:
        sql += " AND camera_id = ?"
        params.append(camera_id)
    if status:
        sql += " AND status = ?"
        params.append(status)
    if start:
        sql += " AND alarm_time >= ?"
        params.append(start)
    if end:
        sql += " AND alarm_time <= ?"
        params.append(end)
    if keyword:
        sql += " AND (description LIKE ? OR camera_name LIKE ? OR alarm_type LIKE ?)"
        like = f"%{keyword}%"
        params.extend([like, like, like])
    sql += " ORDER BY alarm_time DESC, id DESC LIMIT ?"
    params.append(limit)
    with session() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def delete_alarm(alarm_id: int) -> None:
    with session() as conn:
        conn.execute("DELETE FROM alarms WHERE id = ?", (alarm_id,))


# ---------------- 喊话话术预设 ----------------

def list_presets() -> list[dict]:
    with session() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM talk_presets ORDER BY id")]


def get_preset(preset_id: int) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM talk_presets WHERE id = ?", (int(preset_id),)).fetchone()
        return dict(row) if row else None


def add_preset(name: str, content: str) -> int:
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO talk_presets(name, content, created_at) VALUES(?, ?, ?)",
            (name, content, _now()),
        )
        return int(cur.lastrowid)


def update_preset(preset_id: int, name: str, content: str) -> None:
    with session() as conn:
        conn.execute(
            "UPDATE talk_presets SET name = ?, content = ? WHERE id = ?",
            (name, content, int(preset_id)),
        )


def delete_preset(preset_id: int) -> None:
    with session() as conn:
        conn.execute("DELETE FROM talk_presets WHERE id = ?", (int(preset_id),))
        # 解除摄像头与已删除话术的绑定，并关闭自动喊话，避免触发时找不到话术
        conn.execute(
            "UPDATE cameras SET talk_preset_id = 0, auto_talk = 0 WHERE talk_preset_id = ?",
            (int(preset_id),),
        )


# ---------------- 布防时段规则 ----------------

def _normalize_days(days) -> str:
    from . import schedule

    return schedule.dump_days(days)


def list_arm_rules(camera_id: int | None = None) -> list[dict]:
    sql = "SELECT * FROM arm_rules"
    params: list = []
    if camera_id is not None:
        sql += " WHERE camera_id = ?"
        params.append(int(camera_id))
    sql += " ORDER BY start_min, id"
    with session() as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def get_arm_rule(rule_id: int) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM arm_rules WHERE id = ?", (int(rule_id),)).fetchone()
        return dict(row) if row else None


def add_arm_rule(
    camera_id: int,
    name: str,
    days,
    start_min: int,
    end_min: int,
    enabled: bool = True,
) -> int:
    with session() as conn:
        cur = conn.execute(
            """INSERT INTO arm_rules(camera_id, name, days, start_min, end_min, enabled, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?)""",
            (
                int(camera_id),
                (name or "").strip(),
                _normalize_days(days),
                int(start_min),
                int(end_min),
                1 if enabled else 0,
                _now(),
            ),
        )
        return int(cur.lastrowid)


def update_arm_rule(
    rule_id: int,
    name: str,
    days,
    start_min: int,
    end_min: int,
    enabled: bool = True,
) -> None:
    with session() as conn:
        conn.execute(
            """UPDATE arm_rules SET name = ?, days = ?, start_min = ?, end_min = ?, enabled = ?
               WHERE id = ?""",
            (
                (name or "").strip(),
                _normalize_days(days),
                int(start_min),
                int(end_min),
                1 if enabled else 0,
                int(rule_id),
            ),
        )


def delete_arm_rule(rule_id: int) -> None:
    with session() as conn:
        conn.execute("DELETE FROM arm_rules WHERE id = ?", (int(rule_id),))