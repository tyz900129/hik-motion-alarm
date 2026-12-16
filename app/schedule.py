# coding=utf-8
"""布防时段：按摄像头、星期、起止时间判断当前是否处于布防时段。

约定：
- 摄像头未设置（或全部停用）时段规则时，视为全天布防，保持原有行为；
- 每条规则可勾选一周中的多天，星期以时段开始当天为准；
- 结束时间早于开始时间表示跨夜到次日（如 22:00 - 06:00）；
- 开始 00:00、结束 24:00 表示全天 24 小时。
"""
from __future__ import annotations

from datetime import datetime, timedelta

WEEKDAY_SHORT = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
ALL_DAYS = frozenset(range(7))
DAY_MINUTES = 24 * 60


def parse_days(value) -> set[int]:
    """把 '0,1,2' 或集合解析为星期集合（0=周一 … 6=周日）。"""
    if isinstance(value, (set, list, tuple)):
        items = value
    else:
        items = str(value or "").replace("，", ",").split(",")
    days: set[int] = set()
    for item in items:
        try:
            day = int(str(item).strip()) if isinstance(item, str) else int(item)
        except (TypeError, ValueError):
            continue
        if 0 <= day <= 6:
            days.add(day)
    return days


def dump_days(days) -> str:
    return ",".join(str(day) for day in sorted(parse_days(days)))


def format_days(value) -> str:
    days = parse_days(value)
    if not days:
        return "未选择"
    if days == ALL_DAYS:
        return "每天"
    if days == {0, 1, 2, 3, 4}:
        return "工作日"
    if days == {5, 6}:
        return "周末"
    return "、".join(WEEKDAY_SHORT[day] for day in sorted(days))


def format_clock(minutes: int) -> str:
    minutes = int(minutes)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def format_time(rule: dict) -> str:
    start = int(rule.get("start_min") or 0)
    end = int(rule.get("end_min") or 0)
    if start == 0 and end >= DAY_MINUTES:
        return "全天（24 小时）"
    text = f"{format_clock(start)} - {format_clock(end)}"
    if end < start:
        text += "（次日）"
    return text


def describe_rule(rule: dict) -> str:
    return f"{format_days(rule.get('days'))} {format_time(rule)}"


def _rule_covers(rule: dict, when: datetime) -> bool:
    days = parse_days(rule.get("days"))
    if not days:
        return False
    start = int(rule.get("start_min") or 0) * 60
    end = int(rule.get("end_min") or 0) * 60
    seconds = when.hour * 3600 + when.minute * 60 + when.second
    today = when.weekday()
    if today in days:
        if start < end:
            if start <= seconds < end:
                return True
        elif seconds >= start:  # 跨夜（end <= start）：从当天 start 到次日 end
            return True
    yesterday = (today - 1) % 7
    if yesterday in days and end <= start and seconds < end:
        return True
    return False


def is_armed(rules: list[dict], when: datetime | None = None) -> bool:
    when = when or datetime.now()
    enabled = [rule for rule in rules if rule.get("enabled", 1)]
    if not enabled:
        return True
    return any(_rule_covers(rule, when) for rule in enabled)


def next_transition(rules: list[dict], when: datetime | None = None) -> datetime | None:
    """下一次布防状态切换的时间点；未设置规则或全天布防时返回 None。"""
    when = when or datetime.now()
    enabled = [rule for rule in rules if rule.get("enabled", 1)]
    if not enabled:
        return None
    base = when.replace(second=0, microsecond=0)
    candidates: list[datetime] = []
    for offset in range(0, 9):
        midnight = base.replace(hour=0, minute=0) + timedelta(days=offset)
        for rule in enabled:
            for minutes in (int(rule.get("start_min") or 0), int(rule.get("end_min") or 0)):
                if 0 <= minutes <= DAY_MINUTES:
                    moment = midnight + timedelta(minutes=minutes)
                    if moment > when:
                        candidates.append(moment)
    candidates.sort()
    current = is_armed(enabled, when)
    for moment in candidates:
        if is_armed(enabled, moment) != current:
            return moment
    return None


def moment_label(target: datetime | None, now: datetime | None = None) -> str:
    """把时间点格式化为「18:00 / 次日 08:00 / 周三 08:00」。"""
    if target is None:
        return ""
    now = now or datetime.now()
    days = (target.date() - now.date()).days
    clock = target.strftime("%H:%M")
    if days <= 0:
        return clock
    if days == 1:
        return f"次日 {clock}"
    return f"{WEEKDAY_SHORT[target.weekday()]} {clock}"


def armed_info(rules: list[dict], when: datetime | None = None) -> dict:
    when = when or datetime.now()
    enabled = [rule for rule in rules if rule.get("enabled", 1)]
    armed = is_armed(rules, when)
    nxt = next_transition(rules, when)
    if not enabled:
        text = "全天布防"
        detail = "未设置时段规则，默认全天布防"
    elif armed:
        text = f"布防中 · 至 {moment_label(nxt, when)}" if nxt else "布防中 · 全天"
        detail = "当前在布防时段内"
    else:
        text = f"已撤防 · {moment_label(nxt, when)} 布防" if nxt else "已撤防"
        detail = "当前不在布防时段内，移动侦测事件会被忽略"
    return {"armed": armed, "next": nxt, "text": text, "detail": detail}
