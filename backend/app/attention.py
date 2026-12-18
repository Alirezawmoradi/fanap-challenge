"""Live refresh of the attention list: ``POST /api/attention-times`` (spec 07, decision 1).

Recomputes ``needs_attention`` and ``business_minutes_left`` for the candidates an upload
returned (``attention_candidates``), at the browser's ``now``. Stateless, and it cannot call an
LLM: this module imports only the business-time code and the settings, never the classifier
(a test checks the import graph).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from .config import get_settings
from .urgency import business_minutes_left, is_answered

MAX_ITEMS = 5000  # exports have ~650 rows / ~120 candidates; bounds the request body

# ISO-8601 with a timezone, Latin digits only ([0-9], not \d, which also matches Persian digits).
_ISO_WITH_ZONE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?(Z|[+-][0-9]{2}:[0-9]{2})"
)


def _parse_iso_with_zone(value: Any) -> datetime:
    if not isinstance(value, str) or not _ISO_WITH_ZONE.fullmatch(value):
        raise ValueError("must be an ISO-8601 timestamp with a timezone, e.g. 2026-10-26T07:00:00Z")
    return datetime.fromisoformat(value).astimezone(timezone.utc)


IsoTimestamp = Annotated[datetime, BeforeValidator(_parse_iso_with_zone)]


class AttentionItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row: Annotated[int, Field(strict=True, ge=0)]
    message_id: Annotated[str, Field(strict=True, min_length=1)]
    received_at: IsoTimestamp | None
    first_answered_at: IsoTimestamp | None


class AttentionTimesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    now: IsoTimestamp
    items: Annotated[list[AttentionItem], Field(max_length=MAX_ITEMS)]


def _utc_iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def attention_times(now: datetime, items: list[AttentionItem], sla_minutes: int) -> list[dict[str, Any]]:
    """Same rules as the upload (``analysis.enrich``): a candidate is a high-severity original, so it
    needs attention while its group is unanswered at ``now``; the clock runs only if its time is known."""
    results = []
    for item in items:
        needs = not is_answered(item.first_answered_at, now)
        results.append(
            {
                "row": item.row,
                "message_id": item.message_id,
                "needs_attention": needs,
                "business_minutes_left": business_minutes_left(item.received_at, now, sla_minutes) if needs else None,
            }
        )
    return results


router = APIRouter()


@router.post("/api/attention-times")
def post_attention_times(req: AttentionTimesRequest) -> dict[str, Any]:
    return {
        "now": _utc_iso(req.now),
        "items": attention_times(req.now, req.items, get_settings().urgent_sla_minutes),
    }
