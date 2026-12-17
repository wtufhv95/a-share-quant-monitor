from __future__ import annotations

from datetime import datetime, time

from app.time_utils import now_bj

MORNING_START = time(9, 15, 0)
MORNING_END = time(11, 30, 0)
AFTERNOON_START = time(13, 0, 0)
AFTERNOON_END = time(15, 0, 0)


def get_trading_session_status(dt: datetime | None = None) -> tuple[bool, str]:
    """Check whether Beijing time is inside standard A-share trading sessions (Mon-Fri 09:15-11:30, 13:00-15:00)."""
    current = dt or now_bj()
    if current.weekday() >= 5:
        return False, "周末休市"

    t = current.time()
    if MORNING_START <= t <= MORNING_END:
        return True, "早盘交易中 (09:15-11:30)"
    if MORNING_END < t < AFTERNOON_START:
        return False, "午间休市 (11:30-13:00)"
    if AFTERNOON_START <= t <= AFTERNOON_END:
        return True, "午盘交易中 (13:00-15:00)"
    if t < MORNING_START:
        return False, "盘前未开盘"
    return False, "今日已收盘"
