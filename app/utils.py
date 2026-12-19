"""通用小工具：时间、JSON。"""
from datetime import datetime, timedelta, timezone


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def now() -> datetime:
    return datetime.now(timezone.utc)


def add_days_iso(days: int, base: datetime | str | None = None) -> str:
    if base is None:
        base_dt = now()
    elif isinstance(base, str):
        base_dt = parse_iso(base) or now()
    else:
        base_dt = base
    return (base_dt + timedelta(days=days)).isoformat(timespec="seconds")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None
