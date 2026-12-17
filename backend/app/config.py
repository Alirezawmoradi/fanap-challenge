"""Runtime configuration, read from environment variables."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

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
LLM_REASONING_VALUES = ("off", "on")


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


def get_settings() -> Settings:
    return Settings(
        urgent_sla_business_hours=_sla_business_hours(),
        llm_base_url=_optional("LLM_BASE_URL"),
        llm_api_key=_optional("LLM_API_KEY"),
        llm_model=os.environ.get("LLM_MODEL", "").strip() or "gpt-4o-mini",
        llm_timeout_seconds=_llm_timeout_seconds(),
        llm_batch_size=_llm_batch_size(),
        llm_reasoning=_llm_reasoning(),
    )
