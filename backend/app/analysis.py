"""End-to-end analysis pipeline shared by the API and the CLI."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

import pandas as pd

from .classify import classify_rows
from .config import Settings, get_settings
from .dedup import original_positions
from .drafts import prefetch
from .ingest import IngestWarning, read_export
from .orders import extract_order_ref
from .severity import is_high_by_rules, is_high_severity
from .urgency import business_minutes_left, is_answered, is_urgent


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


def _group_answered_at(df: pd.DataFrame, original_pos: list[int | None], now: datetime) -> list[Any]:
    """Per row: when its resend group (original + resends) was first answered, as of ``now``.

    The earliest ``answered_at`` <= ``now`` of any member, else NaT (spec 04, decision 12). So a
    customer answered on a resend isn't shown as waiting on the original, and an answer stamped
    after ``now`` doesn't count yet.
    """
    first: dict[int, Any] = {}
    for i, (p, answered) in enumerate(zip(original_pos, df["answered_at"])):
        if pd.isna(answered) or answered > now:
            continue
        g = i if p is None else p
        if g not in first or answered < first[g]:
            first[g] = answered
    return [first.get(i if p is None else p, pd.NaT) for i, p in enumerate(original_pos)]


def enrich(
    df: pd.DataFrame, now: datetime, settings: Settings, llm_budget_seconds: float | None = None
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Add order_ref, duplicate_of, category, severity, urgency and attention columns.

    Also returns the classification warnings (spec 05: cache trouble, ``llm_fallback``).
    """
    df = df.copy()
    df["order_ref"] = [extract_order_ref(o, b) for o, b in zip(df["order_ref"], df["body"])]
    original_pos = original_positions(df)
    ids = df["message_id"].tolist()
    df["duplicate_of"] = [None if p is None else ids[p] for p in original_pos]

    # Classify originals only. Spec 03 rule 10 / spec 04 decision 14: copy category and
    # severity to resends by row position, not by message_id, so rows sharing an id can't mix.
    canonical = df["duplicate_of"].isna()
    canonical_pos = [i for i, c in enumerate(canonical) if c]
    originals = df.iloc[canonical_pos]
    results, classify_warnings = classify_rows(originals, settings, budget_seconds=llm_budget_seconds)
    rules_high = {
        pos: is_high_by_rules(subject, body)
        for pos, subject, body in zip(canonical_pos, originals["subject"], originals["body"])
    }
    by_pos = dict(zip(canonical_pos, results))
    source = [i if p is None else p for i, p in enumerate(original_pos)]
    df["category"] = [by_pos[g].category for g in source]
    df["category_source"] = [by_pos[g].source for g in source]
    df["severity_llm"] = pd.Series([by_pos[g].severity for g in source], index=df.index, dtype=object)
    # Rules OR LLM (spec 04, decision 6); flag rules-high that the model calls low/medium (spec 05, decision 3).
    df["high_severity"] = [rules_high[g] or by_pos[g].severity == "high" for g in source]
    df["severity_disagreement"] = [rules_high[g] and by_pos[g].severity in ("low", "medium") for g in source]

    sla = settings.urgent_sla_minutes
    answered = _group_answered_at(df, original_pos, now)
    # Only originals can be urgent or in the attention list (resends count once, via the original).
    df["needs_attention"] = [
        bool(c and h and not is_answered(a, now))
        for c, h, a in zip(canonical, df["high_severity"], answered)
    ]
    df["is_urgent"] = [
        bool(c) and is_urgent(h, r, a, now, sla)
        for c, h, r, a in zip(canonical, df["high_severity"], df["received_at"], answered)
    ]
    df["business_minutes_left"] = pd.Series(
        [business_minutes_left(r, now, sla) if n else None for n, r in zip(df["needs_attention"], df["received_at"])],
        index=df.index,
        dtype=object,
    )
    return df, classify_warnings


def answered_before_received(df: pd.DataFrame) -> list[IngestWarning]:
    """Warn on originals answered before they were received (spec 04, decision 13).

    They still count as answered. Resends are left out: in the data they carry their original's
    answer time, which is expected.
    """
    ids = [
        m
        for m, dup, received, answered in zip(df["message_id"], df["duplicate_of"], df["received_at"], df["answered_at"])
        if dup is None and not pd.isna(received) and not pd.isna(answered) and answered < received
    ]
    if not ids:
        return []
    return [{
        "code": "answered_before_received",
        "message": f"{len(ids)} message(s) have answered_at before received_at; treated as answered",
        "message_ids": ids,
    }]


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
                    "severity": "high" if row.high_severity else "normal",
                    "high_severity": bool(row.high_severity),
                    "severity_llm": row.severity_llm,
                    "severity_disagreement": bool(row.severity_disagreement),
                    "category_source": row.category_source,
                    "severity_hint": row.severity_hint,  # display only, never used to decide
                    "needs_attention": bool(row.needs_attention),
                    "business_minutes_left": (
                        None if row.business_minutes_left is None else int(row.business_minutes_left)
                    ),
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
    llm_budget_seconds: float | None = None,
) -> tuple[dict[str, Any], list[IngestWarning]]:
    """Like ``analyze``, plus the warnings (spec 02, decision 12; spec 05 classification warnings).

    ``llm_budget_seconds``: the dashboard's LLM time budget; None (the CLI) means no budget.
    """
    settings = settings or get_settings()
    now = now or datetime.now(timezone.utc)
    df, warnings = read_export(source)
    df, classify_warnings = enrich(df, now, settings, llm_budget_seconds)
    warnings = warnings + answered_before_received(df) + classify_warnings
    report = build_report(df, include_details=include_details)
    if prefetch_drafts:
        # drafts are generated up front so they are instant when requested
        urgent = set(report["urgent_message_ids"])
        prefetch([m for m in report["messages"] if m["message_id"] in urgent], settings)
    return report, warnings
