"""Time handling for the Agent Activity Registry.

Every timestamp written to disk is ISO 8601 with an explicit UTC offset. The
display layer converts to ``Asia/Shanghai`` (UTC+08:00) for the human daily
report; nothing else is allowed to reinterpret "today" in local time.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

DISPLAY_TZ = ZoneInfo("Asia/Shanghai")
UTC = timezone.utc

_ISO_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
_COMPACT_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")


def utc_now() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def to_iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("refusing to serialize a naive datetime")
    return value.astimezone(UTC).replace(microsecond=0).isoformat()


def now_iso() -> str:
    return to_iso(utc_now())


def parse_iso(value: str) -> datetime:
    """Parse an ISO 8601 timestamp and require an explicit offset."""
    if not isinstance(value, str) or not _ISO_RE.match(value):
        raise ValueError(f"not a timezone-aware ISO 8601 timestamp: {value!r}")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError(f"timestamp has no offset: {value!r}")
    return parsed.astimezone(UTC)


def is_iso(value: object) -> bool:
    try:
        parse_iso(value)  # type: ignore[arg-type]
        return True
    except ValueError:
        return False


def compact_stamp(value: datetime | None = None) -> str:
    return (value or utc_now()).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def display(value: str | None, *, timezone_name: str | None = None) -> str:
    if not value:
        return "-"
    try:
        parsed = parse_iso(value)
    except ValueError:
        return value
    zone = ZoneInfo(timezone_name) if timezone_name else DISPLAY_TZ
    return parsed.astimezone(zone).strftime("%Y-%m-%d %H:%M %Z")


def shanghai_day_window(day: str | None = None) -> tuple[datetime, datetime]:
    """Return the [start, end) UTC window for a Shanghai calendar day."""
    target = date.fromisoformat(day) if day else datetime.now(DISPLAY_TZ).date()
    start = datetime.combine(target, time.min, tzinfo=DISPLAY_TZ)
    end = start + timedelta(days=1)
    return start.astimezone(UTC), end.astimezone(UTC)


def in_window(value: str | None, start: datetime, end: datetime) -> bool:
    if not value:
        return False
    try:
        parsed = parse_iso(value)
    except ValueError:
        return False
    return start <= parsed < end
