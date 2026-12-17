"""Business-time arithmetic for the support SLA (spec: specs/01-business-time.md).

Support works Saturday-Wednesday, 09:00-17:00 Asia/Tehran, and is closed on
Thursday, Friday and the 1405 public holidays listed in the brief.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

TEHRAN = ZoneInfo("Asia/Tehran")  # fixed UTC+03:30: no DST since 1402 (2023) (needs the tzdata package on Windows/slim)

BUSINESS_START = time(9, 0)
BUSINESS_END = time(17, 0)

# datetime.weekday(): Monday=0 ... Sunday=6. Saturday-Wednesday are open.
BUSINESS_WEEKDAYS = frozenset({5, 6, 0, 1, 2})

# Official 1405 holidays from the brief, as Gregorian dates. Hard-coded (no Jalali
# library at runtime); the conversion was checked against jdatetime.
HOLIDAYS_1405: frozenset[date] = frozenset(
    {
        date(2026, 3, 21),  # 1405/01/01
        date(2026, 3, 22),  # 1405/01/02
        date(2026, 3, 23),  # 1405/01/03
        date(2026, 3, 24),  # 1405/01/04
        date(2026, 4, 1),  # 1405/01/12
        date(2026, 4, 2),  # 1405/01/13
        date(2026, 4, 14),  # 1405/01/25
        date(2026, 5, 28),  # 1405/03/07
        date(2026, 6, 4),  # 1405/03/14
        date(2026, 6, 5),  # 1405/03/15
        date(2026, 6, 26),  # 1405/04/05
        date(2026, 6, 27),  # 1405/04/06
        date(2026, 8, 6),  # 1405/05/15
        date(2026, 8, 14),  # 1405/05/23
        date(2026, 8, 16),  # 1405/05/25
        date(2026, 8, 23),  # 1405/06/01
        date(2026, 9, 1),  # 1405/06/10
        date(2026, 11, 15),  # 1405/08/24
        date(2026, 12, 24),  # 1405/10/03
        date(2027, 1, 7),  # 1405/10/17
        date(2027, 1, 25),  # 1405/11/05
        date(2027, 2, 11),  # 1405/11/22
        date(2027, 3, 1),  # 1405/12/10
        date(2027, 3, 11),  # 1405/12/20
        date(2027, 3, 12),  # 1405/12/21
        date(2027, 3, 20),  # 1405/12/29
    }
)


def is_business_day(day: date) -> bool:
    """True if ``day`` (a Tehran calendar date) is a working day."""
    return day.weekday() in BUSINESS_WEEKDAYS and day not in HOLIDAYS_1405


def _require_aware(value: datetime, name: str) -> None:
    # A naive datetime would be read as the server's local time by astimezone(),
    # which differs between machines (spec 01, decision 6).
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} is a naive datetime; pass a timezone-aware value")


def business_hours_between(start: datetime, end: datetime) -> float:
    """Business hours in ``[start, end)``; thin wrapper kept for existing callers."""
    return business_minutes_between(start, end) / 60.0


def business_minutes_between(start: datetime, end: datetime) -> int:
    """Whole business minutes in the half-open interval ``[start, end)``.

    Inputs must be timezone-aware (naive values raise ``ValueError``); they are
    converted to Tehran time.
    Rounded down: a message has not waited 120 minutes until the full 120 have passed.
    """
    _require_aware(start, "start")
    _require_aware(end, "end")
    if end <= start:
        return 0

    start = start.astimezone(TEHRAN)
    end = end.astimezone(TEHRAN)

    total = timedelta(0)
    day = start.date()
    while day <= end.date():
        if is_business_day(day):
            # Safe only because Tehran has had no DST since 1402 (2023): every local time exists
            # exactly once, so combining a date with 09:00/17:00 can't land in a skipped or
            # repeated hour. If Iran ever brings DST back, revisit this (and the 02:00 edge cases).
            opens = datetime.combine(day, BUSINESS_START, tzinfo=TEHRAN)
            closes = datetime.combine(day, BUSINESS_END, tzinfo=TEHRAN)
            lo = max(opens, start)
            hi = min(closes, end)
            if hi > lo:
                total += hi - lo
        day += timedelta(days=1)

    return int(total.total_seconds() // 60)
