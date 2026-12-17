"""Urgency rule (spec 02 guard + spec 04): integer business minutes, content severity, never the hint."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from app.urgency import business_minutes_left, is_urgent

TEHRAN = ZoneInfo("Asia/Tehran")
NOW = datetime(2026, 8, 24, 7, 0, tzinfo=timezone.utc)
SLA = 120


def teh(y: int, mo: int, d: int, h: int, mi: int = 0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=TEHRAN)


# --- Spec 02 (call sites updated to the spec 04 signature; expected values unchanged) ---

def test_unknown_received_at_is_not_urgent_and_does_not_raise() -> None:
    assert is_urgent(True, pd.NaT, pd.NaT, NOW, SLA) is False


def test_unknown_received_at_with_none_answered() -> None:
    assert is_urgent(True, pd.NaT, None, NOW, SLA) is False


# --- Spec 04 ---

# Sat 2026-08-22 = 1405/05/31, a workday. Received 09:00 Tehran.
SAT_0900 = teh(2026, 8, 22, 9, 0)


@pytest.mark.parametrize(
    ("now", "urgent", "left"),
    [
        (teh(2026, 8, 22, 10, 59), False, 1),    # 119 business minutes
        (teh(2026, 8, 22, 11, 0), True, 0),      # exactly 120 counts as urgent
        (teh(2026, 8, 22, 11, 1), True, -1),     # 121
    ],
)
def test_boundary_at_exactly_120_minutes(now: datetime, urgent: bool, left: int) -> None:
    assert is_urgent(True, SAT_0900, None, now, SLA) is urgent
    assert business_minutes_left(SAT_0900, now, SLA) == left


def test_wednesday_1630_is_due_saturday_1030() -> None:
    # Wed 2026-08-19 16:30 -> 30 min Wed, Thu/Fri closed, 90 min Sat 2026-08-22
    received = teh(2026, 8, 19, 16, 30)
    assert is_urgent(True, received, None, teh(2026, 8, 22, 10, 29), SLA) is False
    assert is_urgent(True, received, None, teh(2026, 8, 22, 10, 30), SLA) is True
    assert business_minutes_left(received, teh(2026, 8, 22, 10, 30), SLA) == 0


def test_thursday_message_starts_its_clock_saturday_0900() -> None:
    received = teh(2026, 8, 20, 11, 0)  # Thu 1405/05/29
    assert business_minutes_left(received, teh(2026, 8, 22, 10, 59), SLA) == 1
    assert is_urgent(True, received, None, teh(2026, 8, 22, 11, 0), SLA) is True


def test_eval_export_after_holiday_1405_01_25() -> None:
    # Mon 2026-04-13 (1405/01/24) 16:00: 60 min; Tue 1405/01/25 holiday; Wed export 10:30 Tehran: 90 min
    received = teh(2026, 4, 13, 16, 0)
    eval_now = datetime(2026, 4, 15, 7, 0, tzinfo=timezone.utc)
    assert business_minutes_left(received, eval_now, SLA) == -30
    assert is_urgent(True, received, None, eval_now, SLA) is True


def test_answered_after_the_deadline_is_not_urgent() -> None:
    late_answer = teh(2026, 8, 22, 12, 0)  # 180 business minutes after receipt
    assert is_urgent(True, SAT_0900, late_answer, teh(2026, 8, 22, 13, 0), SLA) is False


def test_answer_later_than_now_is_still_unanswered() -> None:
    future_answer = teh(2026, 8, 22, 14, 0)
    assert is_urgent(True, SAT_0900, future_answer, teh(2026, 8, 22, 13, 0), SLA) is True


def test_answered_before_received_counts_as_answered() -> None:
    assert is_urgent(True, SAT_0900, teh(2026, 8, 22, 8, 0), teh(2026, 8, 22, 13, 0), SLA) is False


def test_not_high_severity_is_never_urgent() -> None:
    assert is_urgent(False, SAT_0900, None, teh(2026, 8, 26, 16, 0), SLA) is False


def test_minutes_left_is_none_when_received_at_is_unknown() -> None:
    assert business_minutes_left(pd.NaT, NOW, SLA) is None
    assert business_minutes_left(None, NOW, SLA) is None


def test_sla_comes_from_the_argument() -> None:
    # 1.5 business hours = 90 minutes
    assert is_urgent(True, SAT_0900, None, teh(2026, 8, 22, 10, 29), 90) is False
    assert is_urgent(True, SAT_0900, None, teh(2026, 8, 22, 10, 30), 90) is True
    assert business_minutes_left(SAT_0900, teh(2026, 8, 22, 10, 30), 90) == 0
