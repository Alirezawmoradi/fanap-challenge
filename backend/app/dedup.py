"""Duplicate detection: the same customer resending the same text (spec 03)."""
from __future__ import annotations

import pandas as pd

from .normalize import comparison_key, strip_invisible, to_latin_digits


def normalize_body(text: str) -> str:
    """Comparison key of a message body (spec 03, rules 1-3). Never for display."""
    return comparison_key(text)


def normalize_customer(customer_id: str) -> str:
    """Spec 03, rule 4: trim, drop invisible characters, Latin digits."""
    return to_latin_digits(strip_invisible(customer_id or ""))


def dedup_key(customer_id: str, body: str) -> str | None:
    """Group key, or ``None`` when the row can never be a duplicate (rule 9)."""
    customer = normalize_customer(customer_id)
    text = normalize_body(body)
    if not customer or not text:
        return None
    return f"{customer}|{text}"


def original_positions(df: pd.DataFrame) -> list[int | None]:
    """Row position (0-based) of each resend's original, ``None`` for originals.

    The earliest ``received_at`` in each group is the original; ties keep file
    order; an unknown time (NaT) sorts last, so it is the original only if the
    whole group is NaT (rules 6-9). Positions, not ids, so rows sharing a
    ``message_id`` stay apart (rule 10).
    """
    keys = [dedup_key(c, b) for c, b in zip(df["customer_id"], df["body"])]
    order = pd.DataFrame(
        {"received_at": df["received_at"].to_numpy(), "_key": keys, "_pos": range(len(df))}
    ).sort_values(["received_at", "_pos"], kind="stable", na_position="last")

    original_for_key: dict[str, int] = {}
    result: list[int | None] = [None] * len(df)
    for pos, key in zip(order["_pos"], order["_key"]):
        if key is None:
            continue
        if key in original_for_key:
            result[pos] = original_for_key[key]
        else:
            original_for_key[key] = pos
    return result


def mark_duplicates(df: pd.DataFrame) -> pd.Series:
    """Series aligned to ``df``: the original's message_id for resends, ``None`` for originals."""
    ids = df["message_id"].tolist()
    return pd.Series(
        [None if p is None else ids[p] for p in original_positions(df)],
        index=df.index,
        dtype=object,
    )
