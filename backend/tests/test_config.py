"""Spec 04, decisions 10 and 16: the SLA setting (empty = default 2 h, invalid = fail at startup)."""
from __future__ import annotations

from pathlib import Path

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


# --- Spec 05, decisions 9, 10, 17 and 18: cache and seed paths ---

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("raw", [None, "", "  "])
def test_cache_path_default(monkeypatch: pytest.MonkeyPatch, raw) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_CACHE_PATH", raising=False)
    else:
        monkeypatch.setenv("LLM_CACHE_PATH", raw)
    assert get_settings().llm_cache_path == BACKEND / ".cache" / "llm_cache.json"


def test_cache_path_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_CACHE_PATH", "/cache/llm_cache.json")
    assert get_settings().llm_cache_path == Path("/cache/llm_cache.json")


def test_seed_path_default_is_the_committed_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_SEED_PATH", raising=False)
    assert get_settings().llm_seed_path == BACKEND / "app" / "llm_seed.json"


@pytest.mark.parametrize("raw", ["", "  "])
def test_empty_seed_path_disables_the_seed(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("LLM_SEED_PATH", raw)
    assert get_settings().llm_seed_path is None


def test_seed_path_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_SEED_PATH", "/tmp/seed.json")
    assert get_settings().llm_seed_path == Path("/tmp/seed.json")


def test_tests_never_use_the_real_cache_or_the_seed() -> None:
    # conftest.py (decision 18): the cache goes to a temp dir, the seed is off, so the spec 04
    # keyword-path numbers stay what they are.
    settings = get_settings()
    assert settings.llm_seed_path is None
    assert BACKEND not in settings.llm_cache_path.parents


# --- Spec 06, decisions 17 and 22: draft timeout and draft cache path ---

@pytest.mark.parametrize(
    ("raw", "seconds"),
    [(None, 20.0), ("", 20.0), ("  ", 20.0), ("12.5", 12.5), ("1", 1.0), ("109.9", 109.9)],
)
def test_llm_draft_timeout_seconds(monkeypatch: pytest.MonkeyPatch, raw, seconds) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_DRAFT_TIMEOUT_SECONDS", raising=False)
    else:
        monkeypatch.setenv("LLM_DRAFT_TIMEOUT_SECONDS", raw)
    assert get_settings().llm_draft_timeout_seconds == seconds


@pytest.mark.parametrize("raw", ["abc", "0", "-1", "nan", "inf", "110", "200"])
def test_invalid_llm_draft_timeout_fails(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    # >= 110 would let a draft request reach nginx's proxy_read_timeout (120 s).
    monkeypatch.setenv("LLM_DRAFT_TIMEOUT_SECONDS", raw)
    with pytest.raises(ValueError, match="LLM_DRAFT_TIMEOUT_SECONDS"):
        get_settings()


def test_draft_timeout_is_independent_of_the_classification_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "60")
    monkeypatch.delenv("LLM_DRAFT_TIMEOUT_SECONDS", raising=False)
    settings = get_settings()
    assert (settings.llm_timeout_seconds, settings.llm_draft_timeout_seconds) == (60.0, 20.0)


@pytest.mark.parametrize("raw", [None, "", "  "])
def test_draft_cache_path_default(monkeypatch: pytest.MonkeyPatch, raw) -> None:
    if raw is None:
        monkeypatch.delenv("LLM_DRAFT_CACHE_PATH", raising=False)
    else:
        monkeypatch.setenv("LLM_DRAFT_CACHE_PATH", raw)
    assert get_settings().llm_draft_cache_path == BACKEND / ".cache" / "draft_cache.json"


def test_draft_cache_path_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_DRAFT_CACHE_PATH", "/cache/draft_cache.json")
    assert get_settings().llm_draft_cache_path == Path("/cache/draft_cache.json")
