from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.sla import business_hours_between, business_minutes_between


def _utc(*args: int) -> datetime:
    return datetime(*args, tzinfo=timezone.utc)


# Tehran times are built with a fixed +03:30 offset so the tests don't depend on tzdata.
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _teh(*args: int) -> datetime:
    return datetime(*args, tzinfo=TEHRAN)


def test_business_hours_within_one_day() -> None:
    # Monday 2026-10-26, 10:00 -> 13:30
    assert business_hours_between(_utc(2026, 10, 26, 10, 0), _utc(2026, 10, 26, 13, 30)) == 3.5


def test_business_hours_skip_weekend() -> None:
    # Replaces the starter test, which treated Friday as a workday (see NOTES.md).
    # Wednesday 16:00 -> Saturday 10:00 Tehran: one hour on Wednesday, Thu/Fri closed, one on Saturday.
    start = _teh(2026, 10, 21, 16, 0)
    end = _teh(2026, 10, 24, 10, 0)
    assert business_hours_between(start, end) == 2.0


def test_business_hours_empty_interval() -> None:
    t = _utc(2026, 10, 26, 10, 0)
    assert business_hours_between(t, t) == 0.0


def test_reversed_interval_is_zero() -> None:
    # Spec 01 edge case: end before start (e.g. answered_at before received_at in bad data).
    assert business_minutes_between(_teh(2026, 10, 24, 11, 0), _teh(2026, 10, 24, 9, 0)) == 0


# --- Brief rules: Sat-Wed 09:00-17:00 Asia/Tehran, closed Thu/Fri and 1405 holidays ---
# Each test names the audit finding it covers (2 = timezone, 3 = Sat-Wed week, 4 = holidays).


# Finding 2: timezone


def test_tz_database_gives_fixed_tehran_offset_in_2026() -> None:
    # Iran has had no DST since 1402 (2023): the zone must be +03:30 in both winter and summer.
    zone = ZoneInfo("Asia/Tehran")
    assert datetime(2026, 1, 15, 12, tzinfo=zone).utcoffset() == timedelta(hours=3, minutes=30)
    assert datetime(2026, 7, 15, 12, tzinfo=zone).utcoffset() == timedelta(hours=3, minutes=30)


def test_opening_is_0900_tehran_not_0900_utc() -> None:
    # Sat 2026-10-24 09:00-11:00 Tehran = 05:30-07:30 UTC: two business hours.
    assert business_minutes_between(_teh(2026, 10, 24, 9, 0), _teh(2026, 10, 24, 11, 0)) == 120


def test_no_time_counted_after_1700_tehran() -> None:
    # Mon 2026-10-26 17:00-20:00 Tehran is after closing, even though it is 13:30-16:30 UTC.
    # (Monday, so it is a workday under both the old Mon-Fri and the correct Sat-Wed week.)
    assert business_minutes_between(_teh(2026, 10, 26, 17, 0), _teh(2026, 10, 26, 20, 0)) == 0


def test_message_at_0200_starts_clock_at_0900() -> None:
    # Sun 2026-10-25 02:00 Tehran; the clock starts at 09:00, so 11:00 = 2h.
    assert business_minutes_between(_teh(2026, 10, 25, 2, 0), _teh(2026, 10, 25, 11, 0)) == 120


def test_utc_input_is_converted_to_tehran() -> None:
    # Same instant as the test above, given in UTC: Sat 05:30Z-07:30Z = Sat 09:00-11:00 Tehran.
    assert business_minutes_between(_utc(2026, 10, 24, 5, 30), _utc(2026, 10, 24, 7, 30)) == 120


# Finding 3: Saturday-Wednesday week


def test_saturday_and_sunday_are_full_workdays() -> None:
    assert business_minutes_between(_teh(2026, 10, 24, 0, 0), _teh(2026, 10, 26, 0, 0)) == 960


def test_thursday_is_closed() -> None:
    assert business_minutes_between(_teh(2026, 10, 22, 0, 0), _teh(2026, 10, 23, 0, 0)) == 0


def test_friday_is_closed() -> None:
    assert business_minutes_between(_teh(2026, 10, 23, 0, 0), _teh(2026, 10, 24, 0, 0)) == 0


def test_wednesday_1630_deadline_is_saturday_1030() -> None:
    # Wed 2026-10-21 16:30: 30 min on Wed, then Thu/Fri closed, 90 min on Sat.
    received = _teh(2026, 10, 21, 16, 30)
    assert business_minutes_between(received, _teh(2026, 10, 24, 10, 30)) == 120
    assert business_minutes_between(received, _teh(2026, 10, 24, 10, 29)) == 119


def test_thursday_message_starts_clock_saturday_0900() -> None:
    # Thu 2026-10-22 10:00 -> Sat 2026-10-24 11:00 = 2h (all on Saturday).
    assert business_minutes_between(_teh(2026, 10, 22, 10, 0), _teh(2026, 10, 24, 11, 0)) == 120


# Finding 4: 1405 holidays (Jalali -> Gregorian worked out by hand; 1405/01/01 = 2026-03-21)


def test_nowruz_1405_01_01_to_04_is_closed() -> None:
    # Sat 2026-03-21 .. Tue 2026-03-24 are 1405/01/01-04.
    assert business_minutes_between(_teh(2026, 3, 21, 0, 0), _teh(2026, 3, 25, 0, 0)) == 0


def test_message_before_nowruz_resumes_after_it() -> None:
    # Wed 2026-03-18 16:00 -> Wed 2026-03-25 10:00: 1h before, Thu/Fri + 4 holidays closed, 1h after.
    assert business_minutes_between(_teh(2026, 3, 18, 16, 0), _teh(2026, 3, 25, 10, 0)) == 120


def test_day_before_holiday_1405_01_12() -> None:
    # Tue 2026-03-31 16:30; Wed 04-01 = 1405/01/12 (holiday), Thu 04-02 = 1405/01/13, Fri closed.
    # Deadline is Sat 2026-04-04 10:30.
    assert business_minutes_between(_teh(2026, 3, 31, 16, 30), _teh(2026, 4, 4, 10, 30)) == 120


def test_holiday_1405_01_25_day_before_eval_export() -> None:
    # Tue 2026-04-14 = 1405/01/25 is closed. Mon 16:00 -> Wed 10:00 = 1h + 1h.
    assert business_minutes_between(_teh(2026, 4, 13, 16, 0), _teh(2026, 4, 15, 10, 0)) == 120


def test_eval_export_time_after_holiday() -> None:
    # Eval export = 2026-04-15T07:00Z = Wed 10:30 Tehran; Mon 2026-04-13 09:00 waited 8h Mon + 1.5h Wed.
    assert business_minutes_between(_teh(2026, 4, 13, 9, 0), _utc(2026, 4, 15, 7, 0)) == 570


def test_holiday_later_in_year_1405_08_24() -> None:
    # Sun 2026-11-15 = 1405/08/24 (checks the conversion beyond Farvardin). Sat 16:00 -> Mon 10:00.
    assert business_minutes_between(_teh(2026, 11, 14, 16, 0), _teh(2026, 11, 16, 10, 0)) == 120


def test_message_received_during_holiday_starts_clock_next_opening() -> None:
    # Tue 2026-04-14 11:00 is in the middle of 1405/01/25; the clock starts Wed 09:00.
    received = _teh(2026, 4, 14, 11, 0)
    assert business_minutes_between(received, _teh(2026, 4, 15, 9, 0)) == 0
    assert business_minutes_between(received, _teh(2026, 4, 15, 11, 0)) == 120


def test_holiday_1405_06_01_day_before_sample_export() -> None:
    # Sun 2026-08-23 = 1405/06/01 is closed. Sat 16:00 -> Mon 10:00 = 60 + 60.
    assert business_minutes_between(_teh(2026, 8, 22, 16, 0), _teh(2026, 8, 24, 10, 0)) == 120


def test_sample_export_time_after_holiday() -> None:
    # Sample export = 2026-08-24T07:00Z = Mon 10:30 Tehran; Sat 2026-08-22 09:00 waited 480 + 90.
    assert business_minutes_between(_teh(2026, 8, 22, 9, 0), _utc(2026, 8, 24, 7, 0)) == 570


# Integer minutes (QA reads data-business-minutes-left as an integer; 120 must compare exactly)


def test_minutes_are_int() -> None:
    result = business_minutes_between(_utc(2026, 10, 26, 10, 0), _utc(2026, 10, 26, 10, 30))
    assert type(result) is int


def test_partial_minute_rounds_down() -> None:
    # 119 min 59 s has not yet reached 120 (seconds come from the browser's "now").
    start = _utc(2026, 10, 26, 10, 0)
    assert business_minutes_between(start, start + timedelta(minutes=119, seconds=59)) == 119
    assert business_minutes_between(start, start + timedelta(minutes=120)) == 120


def test_hours_wrapper_matches_minutes() -> None:
    start, end = _utc(2026, 10, 26, 10, 0), _utc(2026, 10, 26, 13, 30)
    assert business_hours_between(start, end) == business_minutes_between(start, end) / 60


# Naive datetimes (spec 01, decision 6): no silent guess about which timezone they are in


def test_naive_start_raises() -> None:
    with pytest.raises(ValueError, match="naive"):
        business_minutes_between(datetime(2026, 10, 24, 9, 0), _teh(2026, 10, 24, 11, 0))


def test_naive_end_raises() -> None:
    with pytest.raises(ValueError, match="naive"):
        business_minutes_between(_teh(2026, 10, 24, 9, 0), datetime(2026, 10, 24, 11, 0))


def test_both_naive_raise_even_for_empty_or_reversed_interval() -> None:
    # The "end <= start -> 0" shortcut must not hide naive input.
    naive = datetime(2026, 10, 24, 9, 0)
    with pytest.raises(ValueError, match="naive"):
        business_minutes_between(naive, naive)
    with pytest.raises(ValueError, match="naive"):
        business_minutes_between(naive + timedelta(hours=2), naive)
    with pytest.raises(ValueError, match="naive"):
        business_minutes_between(naive, naive + timedelta(hours=2))


def test_hours_wrapper_raises_on_naive() -> None:
    with pytest.raises(ValueError, match="naive"):
        business_hours_between(datetime(2026, 10, 24, 9, 0), datetime(2026, 10, 24, 11, 0))
