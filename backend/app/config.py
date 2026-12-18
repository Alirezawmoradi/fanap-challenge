"""Runtime configuration, read from environment variables."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

CATEGORIES: tuple[str, ...] = (
    "delivery",
    "payment",
    "refund",
    "product_quality",
    "account",
    "other",
)


DEFAULT_SLA_BUSINESS_HOURS = 2.0  # the brief: serious problems get a reply within 2 business hours
# Spec 05, decision 15 (dry run): 30 messages per batch answered in 6.7 s with reasoning off.
DEFAULT_LLM_TIMEOUT_SECONDS = 60.0
DEFAULT_LLM_BATCH_SIZE = 30
# Spec 06, decision 17: one short draft, reasoning off. Below 110 s so a draft request always ends
# before nginx's proxy_read_timeout (120 s).
DEFAULT_LLM_DRAFT_TIMEOUT_SECONDS = 20.0
MAX_LLM_DRAFT_TIMEOUT_SECONDS = 110.0
LLM_REASONING_VALUES = ("off", "on")
BACKEND_DIR = Path(__file__).resolve().parents[1]
DEFAULT_LLM_CACHE_PATH = BACKEND_DIR / ".cache" / "llm_cache.json"  # git-ignored; Compose uses a volume
DEFAULT_LLM_SEED_PATH = BACKEND_DIR / "app" / "llm_seed.json"       # committed, read-only (decision 10)
DEFAULT_LLM_DRAFT_CACHE_PATH = BACKEND_DIR / ".cache" / "draft_cache.json"  # spec 06, decision 22


@dataclass(frozen=True)
class Settings:
    urgent_sla_business_hours: float
    llm_base_url: str | None
    # repr=False: failing tests, logs and tracebacks print reprs, so the secret must not be in it.
    llm_api_key: str | None = field(repr=False)
    llm_model: str
    llm_timeout_seconds: float
    llm_batch_size: int
    # "off": ask OpenRouter to skip reasoning; "on": send nothing, the provider's default applies.
    llm_reasoning: str
    llm_cache_path: Path
    llm_seed_path: Path | None  # None = seed disabled
    llm_draft_timeout_seconds: float = DEFAULT_LLM_DRAFT_TIMEOUT_SECONDS
    llm_draft_cache_path: Path = DEFAULT_LLM_DRAFT_CACHE_PATH

    @property
    def urgent_sla_minutes(self) -> int:
        """The SLA in whole business minutes (spec 04, decision 10)."""
        return round(self.urgent_sla_business_hours * 60)


def _optional(name: str) -> str | None:
    value = os.environ.get(name, "").strip()
    return value or None


def _sla_business_hours() -> float:
    """URGENT_SLA_BUSINESS_HOURS: unset or empty -> 2; anything not giving >= 1 whole minute fails.

    Empty is treated as unset because `KEY=` in a .env file is common outside Compose (spec 04,
    decision 16). A bad value raises instead of silently changing which messages are urgent.
    """
    raw = os.environ.get("URGENT_SLA_BUSINESS_HOURS", "").strip()
    if not raw:
        return DEFAULT_SLA_BUSINESS_HOURS
    try:
        hours = float(raw)
    except ValueError:
        raise ValueError(f"URGENT_SLA_BUSINESS_HOURS must be a number of hours, got {raw!r}") from None
    if not math.isfinite(hours) or round(hours * 60) < 1:
        raise ValueError(f"URGENT_SLA_BUSINESS_HOURS must be at least one minute, got {raw!r}")
    return hours


def _llm_timeout_seconds() -> float:
    """LLM_TIMEOUT_SECONDS: unset or empty -> 60; must be a finite number > 0 (spec 05, decision 17)."""
    raw = os.environ.get("LLM_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_LLM_TIMEOUT_SECONDS
    try:
        seconds = float(raw)
    except ValueError:
        raise ValueError(f"LLM_TIMEOUT_SECONDS must be a number of seconds, got {raw!r}") from None
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError(f"LLM_TIMEOUT_SECONDS must be a positive number of seconds, got {raw!r}")
    return seconds


def _llm_draft_timeout_seconds() -> float:
    """LLM_DRAFT_TIMEOUT_SECONDS: unset or empty -> 20; must be finite, > 0 and < 110 (spec 06, decision 17)."""
    raw = os.environ.get("LLM_DRAFT_TIMEOUT_SECONDS", "").strip()
    if not raw:
        return DEFAULT_LLM_DRAFT_TIMEOUT_SECONDS
    try:
        seconds = float(raw)
    except ValueError:
        raise ValueError(f"LLM_DRAFT_TIMEOUT_SECONDS must be a number of seconds, got {raw!r}") from None
    if not math.isfinite(seconds) or not 0 < seconds < MAX_LLM_DRAFT_TIMEOUT_SECONDS:
        raise ValueError(
            f"LLM_DRAFT_TIMEOUT_SECONDS must be more than 0 and less than {MAX_LLM_DRAFT_TIMEOUT_SECONDS:g} "
            f"seconds (nginx gives up at 120), got {raw!r}"
        )
    return seconds


def _llm_draft_cache_path() -> Path:
    """LLM_DRAFT_CACHE_PATH: unset or empty -> backend/.cache/draft_cache.json (spec 06, decision 22)."""
    raw = os.environ.get("LLM_DRAFT_CACHE_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_LLM_DRAFT_CACHE_PATH


def _llm_batch_size() -> int:
    """LLM_BATCH_SIZE: unset or empty -> 30; must be a whole number >= 1 (spec 05, decision 17)."""
    raw = os.environ.get("LLM_BATCH_SIZE", "").strip()
    if not raw:
        return DEFAULT_LLM_BATCH_SIZE
    if not raw.isdigit() or int(raw) < 1:
        raise ValueError(f"LLM_BATCH_SIZE must be a whole number of at least 1, got {raw!r}")
    return int(raw)


def _llm_reasoning() -> str:
    """LLM_REASONING: unset or empty -> "off"; otherwise "off" or "on", any case (spec 05, decision 2)."""
    raw = os.environ.get("LLM_REASONING", "").strip().lower()
    if not raw:
        return "off"
    if raw not in LLM_REASONING_VALUES:
        raise ValueError(f"LLM_REASONING must be 'off' or 'on', got {raw!r}")
    return raw


def _llm_cache_path() -> Path:
    """LLM_CACHE_PATH: unset or empty -> backend/.cache/llm_cache.json (spec 05, decision 17)."""
    raw = os.environ.get("LLM_CACHE_PATH", "").strip()
    return Path(raw) if raw else DEFAULT_LLM_CACHE_PATH


def _llm_seed_path() -> Path | None:
    """LLM_SEED_PATH: unset -> the committed seed; set but empty -> disabled (spec 05, decision 17)."""
    if "LLM_SEED_PATH" not in os.environ:
        return DEFAULT_LLM_SEED_PATH
    raw = os.environ["LLM_SEED_PATH"].strip()
    return Path(raw) if raw else None


def get_settings() -> Settings:
    return Settings(
        urgent_sla_business_hours=_sla_business_hours(),
        llm_base_url=_optional("LLM_BASE_URL"),
        llm_api_key=_optional("LLM_API_KEY"),
        llm_model=os.environ.get("LLM_MODEL", "").strip() or "gpt-4o-mini",
        llm_timeout_seconds=_llm_timeout_seconds(),
        llm_batch_size=_llm_batch_size(),
        llm_reasoning=_llm_reasoning(),
        llm_cache_path=_llm_cache_path(),
        llm_seed_path=_llm_seed_path(),
        llm_draft_timeout_seconds=_llm_draft_timeout_seconds(),
        llm_draft_cache_path=_llm_draft_cache_path(),
    )
