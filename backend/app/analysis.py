"""End-to-end analysis pipeline shared by the API and the CLI."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

import pandas as pd

from .classify import classify_messages
from .config import Settings, get_settings
from .dedup import original_positions
from .drafts import prefetch
from .ingest import IngestWarning, read_export
from .orders import extract_order_ref
from .urgency import is_urgent


def parse_now(value: str | None) -> datetime:
    if not value:
        return datetime.now(timezone.utc)
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    return ts.tz_convert("UTC").to_pydatetime()


def _iso(value: Any) -> str | None:
    if value is None or pd.isna(value):
        return None
    return pd.Timestamp(value).tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def enrich(df: pd.DataFrame, now: datetime, settings: Settings) -> pd.DataFrame:
    """Add order_ref, duplicate_of, category and is_urgent columns."""
    df = df.copy()
    df["order_ref"] = [extract_order_ref(o, b) for o, b in zip(df["order_ref"], df["body"])]
    original_pos = original_positions(df)
    ids = df["message_id"].tolist()
    df["duplicate_of"] = [None if p is None else ids[p] for p in original_pos]

    canonical = df["duplicate_of"].isna()
    categories = classify_messages(df[canonical], settings).tolist()
    # Spec 03, rule 10: copy categories to resends by row position, not by
    # message_id, so two rows sharing an id can't overwrite each other.
    by_pos = dict(zip((i for i, c in enumerate(canonical) if c), categories))
    df["category"] = [by_pos[i if p is None else p] for i, p in enumerate(original_pos)]

    df["is_urgent"] = [
        bool(is_canonical)
        and is_urgent(hint, received, answered, now, settings.urgent_sla_business_hours)
        for is_canonical, hint, received, answered in zip(
            canonical, df["severity_hint"], df["received_at"], df["answered_at"]
        )
    ]
    return df


def build_report(df: pd.DataFrame, include_details: bool = False) -> dict[str, Any]:
    unique = df[df["duplicate_of"].isna()]
    counts = unique["category"].value_counts()

    messages: list[dict[str, Any]] = []
    for row in df.itertuples(index=False):
        item: dict[str, Any] = {
            "message_id": row.message_id,
            "category": row.category,
            "is_urgent": bool(row.is_urgent),
            "order_ref": row.order_ref,
            "duplicate_of": row.duplicate_of,
        }
        if include_details:
            item.update(
                {
                    "customer_id": row.customer_id,
                    "channel": row.channel,
                    "received_at": _iso(row.received_at),
                    "answered_at": _iso(row.answered_at),
                    "subject": row.subject,
                    "body": row.body,
                    "severity": row.severity_hint,
                    "severity_hint": row.severity_hint,
                }
            )
        messages.append(item)

    return {
        "total_unique_messages": int(len(unique)),
        "category_counts": {str(k): int(v) for k, v in counts.items()},
        "urgent_message_ids": sorted(unique.loc[unique["is_urgent"], "message_id"].tolist()),
        "messages": messages,
    }


def analyze(
    source: str | Path | IO[bytes] | IO[str],
    now: datetime | None = None,
    settings: Settings | None = None,
    include_details: bool = False,
    prefetch_drafts: bool = False,
) -> dict[str, Any]:
    """Report in the CLI contract format (no warnings)."""
    report, _ = analyze_with_warnings(source, now, settings, include_details, prefetch_drafts)
    return report


def analyze_with_warnings(
    source: str | Path | IO[bytes] | IO[str],
    now: datetime | None = None,
    settings: Settings | None = None,
    include_details: bool = False,
    prefetch_drafts: bool = False,
) -> tuple[dict[str, Any], list[IngestWarning]]:
    """Like ``analyze``, plus the ingest warnings (spec 02, decision 12)."""
    settings = settings or get_settings()
    now = now or datetime.now(timezone.utc)
    df, warnings = read_export(source)
    df = enrich(df, now, settings)
    report = build_report(df, include_details=include_details)
    if prefetch_drafts:
        # drafts are generated up front so they are instant when requested
        urgent = set(report["urgent_message_ids"])
        prefetch([m for m in report["messages"] if m["message_id"] in urgent], settings)
    return report, warnings
