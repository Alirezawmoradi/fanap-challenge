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


# --- Spec 05, decisions 2, 15 and 17: LLM settings ---

@pytest.mark.parametrize(("raw", "seconds"), [(None, 60.0), ("", 60.0), ("  ", 60.0), ("45", 45.0), ("7.5", 7.5)])
def test_llm_timeout_seconds(monkeypatch: pytest.MonkeyPatch, raw, seconds) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    else:
        monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)
    assert get_settings().llm_timeout_seconds == seconds


@pytest.mark.parametrize("raw", ["abc", "0", "-5", "nan", "inf"])
def test_invalid_llm_timeout_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", raw)
    with pytest.raises(ValueError, match="LLM_TIMEOUT_SECONDS"):
        get_settings()


@pytest.mark.parametrize(("raw", "size"), [(None, 30), ("", 30), ("15", 15), (" 40 ", 40), ("1", 1)])
def test_llm_batch_size(monkeypatch: pytest.MonkeyPatch, raw, size) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_BATCH_SIZE", raising=False)
    else:
        monkeypatch.setenv("LLM_BATCH_SIZE", raw)
    assert get_settings().llm_batch_size == size


@pytest.mark.parametrize("raw", ["0", "-1", "2.5", "abc", "1e3"])
def test_invalid_llm_batch_size_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LLM_BATCH_SIZE", raw)
    with pytest.raises(ValueError, match="LLM_BATCH_SIZE"):
        get_settings()


@pytest.mark.parametrize(("raw", "value"), [(None, "off"), ("", "off"), ("off", "off"), ("ON", "on"), (" on ", "on")])
def test_llm_reasoning(monkeypatch: pytest.MonkeyPatch, raw, value) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_REASONING", raising=False)
    else:
        monkeypatch.setenv("LLM_REASONING", raw)
    assert get_settings().llm_reasoning == value


@pytest.mark.parametrize("raw", ["maybe", "true", "0"])
def test_invalid_llm_reasoning_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LLM_REASONING", raw)
    with pytest.raises(ValueError, match="LLM_REASONING"):
        get_settings()
