"""Spec 02, decision 4: Jalali -> Gregorian conversion, checked against jdatetime."""
from __future__ import annotations

from datetime import date, timedelta

import jdatetime
import pytest

from app.jalali import jalali_to_gregorian


def test_matches_jdatetime_every_day_1390_to_1420() -> None:
    day = jdatetime.date(1390, 1, 1)
    last = jdatetime.date(1421, 1, 1) - timedelta(days=1)  # last day of 1420
    checked = 0
    while day <= last:
        assert jalali_to_gregorian(day.year, day.month, day.day) == day.togregorian(), day
        day += timedelta(days=1)
        checked += 1
    assert checked > 11_000  # 31 years, so the loop really ran


def test_known_dates() -> None:
    assert jalali_to_gregorian(1405, 1, 1) == date(2026, 3, 21)
    assert jalali_to_gregorian(1405, 1, 25) == date(2026, 4, 14)
    assert jalali_to_gregorian(1405, 6, 1) == date(2026, 8, 23)
    assert jalali_to_gregorian(1405, 12, 29) == date(2027, 3, 20)


def test_leap_year_1403_has_esfand_30() -> None:
    assert jalali_to_gregorian(1403, 12, 30) == date(2025, 3, 20)


@pytest.mark.parametrize(
    "y, m, d",
    [
        (1405, 12, 30),  # 1405 is not a leap year
        (1405, 7, 31),  # months 7-11 have 30 days
        (1405, 13, 1),
        (1405, 0, 10),
        (1405, 1, 0),
        (1405, 1, 32),
    ],
)
def test_invalid_dates_raise(y: int, m: int, d: int) -> None:
    with pytest.raises(ValueError):
        jalali_to_gregorian(y, m, d)


def test_esfand_30_is_invalid_in_every_non_leap_year_1390_to_1420() -> None:
    for year in range(1390, 1421):
        if jdatetime.date(year, 1, 1).isleap():
            assert jalali_to_gregorian(year, 12, 30) == jdatetime.date(year, 12, 30).togregorian()
        else:
            with pytest.raises(ValueError):
                jalali_to_gregorian(year, 12, 30)
