"""Spec 02: a message with an unknown received_at can't be timed, so it is not urgent (and must not crash)."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from app.urgency import is_urgent

NOW = datetime(2026, 8, 24, 7, 0, tzinfo=timezone.utc)


def test_unknown_received_at_is_not_urgent_and_does_not_raise() -> None:
    assert is_urgent("high", pd.NaT, pd.NaT, NOW, 2) is False


def test_unknown_received_at_with_none_answered() -> None:
    assert is_urgent("high", pd.NaT, None, NOW, 2) is False
