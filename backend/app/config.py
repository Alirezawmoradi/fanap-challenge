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


@dataclass(frozen=True)
class Settings:
    urgent_sla_business_hours: float
    llm_base_url: str | None
    # repr=False: failing tests, logs and tracebacks print reprs, so the secret must not be in it.
    llm_api_key: str | None = field(repr=False)
    llm_model: str
    llm_timeout_seconds: float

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


def get_settings() -> Settings:
    return Settings(
        urgent_sla_business_hours=_sla_business_hours(),
        llm_base_url=_optional("LLM_BASE_URL"),
        llm_api_key=_optional("LLM_API_KEY"),
        llm_model=os.environ.get("LLM_MODEL", "").strip() or "gpt-4o-mini",
        llm_timeout_seconds=float(os.environ.get("LLM_TIMEOUT_SECONDS", "30")),
    )
