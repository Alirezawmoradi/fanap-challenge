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


# --- Secret hygiene (after the spec 05 key leak, see NOTES.md) ---

FAKE_KEY = "sk-or-v1-fake0000test0000secret0000"  # never a real key


def test_api_key_not_in_settings_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    # A failing assertion, log line or traceback prints reprs: the key must never be in one.
    monkeypatch.setenv("LLM_API_KEY", FAKE_KEY)
    settings = get_settings()
    assert settings.llm_api_key == FAKE_KEY  # still usable by the client
    assert FAKE_KEY not in repr(settings)
    assert FAKE_KEY not in str(settings)


def test_tests_run_without_an_api_key() -> None:
    # conftest.py removes LLM_API_KEY (not only LLM_BASE_URL), so no test can see a real key.
    import os

    assert "LLM_API_KEY" not in os.environ
