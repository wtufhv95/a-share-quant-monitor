from datetime import datetime
from zoneinfo import ZoneInfo

BJ_TZ = ZoneInfo("Asia/Shanghai")


def now_bj() -> datetime:
    """Return current Beijing time as naive datetime for consistent SQLite storage."""
    return datetime.now(BJ_TZ).replace(tzinfo=None)


def format_bj(dt: datetime | None) -> str | None:
    """Format a naive Beijing datetime into readable string."""
    if dt is None:
        return None
    return dt.strftime("%Y-%m-%d %H:%M:%S")
