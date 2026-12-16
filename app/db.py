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


def init_db() -> None:
    with session() as conn:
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

            CREATE INDEX IF NOT EXISTS idx_alarms_time ON alarms(alarm_time);
            CREATE INDEX IF NOT EXISTS idx_alarms_camera ON alarms(camera_id);
            """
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
            """INSERT INTO cameras(name, host, port, username, password, channel, enabled, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["name"], data["host"], int(data.get("port") or 80),
                data.get("username", ""), data.get("password", ""),
                int(data.get("channel") or 1), 1 if data.get("enabled", True) else 0, _now(),
            ),
        )
        return int(cur.lastrowid)


def update_camera(camera_id: int, data: dict) -> None:
    with session() as conn:
        conn.execute(
            """UPDATE cameras SET name=?, host=?, port=?, username=?, password=?, channel=?, enabled=?
               WHERE id=?""",
            (
                data["name"], data["host"], int(data.get("port") or 80),
                data.get("username", ""), data.get("password", ""),
                int(data.get("channel") or 1), 1 if data.get("enabled", True) else 0, camera_id,
            ),
        )


def delete_camera(camera_id: int) -> None:
    with session() as conn:
        conn.execute("DELETE FROM cameras WHERE id = ?", (camera_id,))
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