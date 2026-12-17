"""Spec 04, decisions 10 and 16: the SLA setting (empty = default 2 h, invalid = fail at startup)."""
from __future__ import annotations

import pytest

from app.config import get_settings


@pytest.mark.parametrize(
    ("raw", "minutes"),
    [
        ("2", 120),
        ("1.5", 90),
        ("", 120),     # empty (e.g. `URGENT_SLA_BUSINESS_HOURS=` outside Compose) = unset
        ("   ", 120),
    ],
)
def test_sla_minutes(monkeypatch: pytest.MonkeyPatch, raw: str, minutes: int) -> None:
    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", raw)
    assert get_settings().urgent_sla_minutes == minutes


def test_sla_unset_is_two_hours(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("URGENT_SLA_BUSINESS_HOURS", raising=False)
    assert get_settings().urgent_sla_minutes == 120


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf", "0.001"])
def test_invalid_sla_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    # "0.001" h = 0.06 min, rounds to 0 minutes: invalid like 0
    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", raw)
    with pytest.raises(ValueError, match="URGENT_SLA_BUSINESS_HOURS"):
        get_settings()
