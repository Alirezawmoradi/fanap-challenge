"""Jalali (Persian) -> Gregorian date conversion, no runtime dependency (spec 02, decision 4).

Uses the widely used "jalaali" algorithm (break years of the Jalali leap cycle, after
Borkowski). Tests compare it with jdatetime on every day of 1390-1420.
"""
from __future__ import annotations

from datetime import date, timedelta

# Years in which the 33-year leap pattern restarts; valid for Jalali years -61 .. 3177.
_BREAKS = (-61, 9, 38, 199, 426, 686, 756, 818, 1111, 1181, 1210, 1635, 2060, 2097, 2192,
           2262, 2324, 2394, 2456, 3178)


def _cal(jy: int) -> tuple[bool, int, int]:
    """Return (is_leap, gregorian_year, march_day_of_farvardin_1) for Jalali year ``jy``."""
    if not _BREAKS[0] <= jy < _BREAKS[-1]:
        raise ValueError(f"Jalali year {jy} out of supported range")
    gy = jy + 621
    leap_j = -14
    jp = _BREAKS[0]
    jump = 0
    for jm in _BREAKS[1:]:
        jump = jm - jp
        if jy < jm:
            break
        leap_j += jump // 33 * 8 + jump % 33 // 4
        jp = jm
    n = jy - jp
    leap_j += n // 33 * 8 + (n % 33 + 3) // 4
    if jump % 33 == 4 and jump - n == 4:
        leap_j += 1
    leap_g = gy // 4 - (gy // 100 + 1) * 3 // 4 - 150
    march = 20 + leap_j - leap_g
    if jump - n < 6:
        n = n - jump + (jump + 4) // 33 * 33
    leap = ((n + 1) % 33 - 1) % 4
    return leap == 0, gy, march


def month_length(jy: int, jm: int) -> int:
    if not 1 <= jm <= 12:
        raise ValueError(f"Jalali month {jm} out of range")
    if jm <= 6:
        return 31
    if jm <= 11:
        return 30
    return 30 if _cal(jy)[0] else 29


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Convert a Jalali date; raises ``ValueError`` if the date doesn't exist."""
    if not 1 <= jd <= month_length(jy, jm):
        raise ValueError(f"Jalali date {jy}/{jm:02d}/{jd:02d} does not exist")
    _, gy, march = _cal(jy)
    offset = (jm - 1) * 31 if jm <= 7 else 186 + (jm - 7) * 30
    return date(gy, 3, march) + timedelta(days=offset + jd - 1)
