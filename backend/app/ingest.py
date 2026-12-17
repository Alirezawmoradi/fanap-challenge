"""Loading the support-system CSV export into a DataFrame (spec: specs/02-ingest.md).

Nothing is dropped or misread silently: rows that can't be fully read are kept
(or, for blank rows, counted) and reported as warnings.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Any

import pandas as pd

from .jalali import jalali_to_gregorian
from .normalize import strip_invisible, to_latin_digits
from .sla import TEHRAN

COLUMNS: list[str] = [
    "message_id",
    "customer_id",
    "channel",
    "received_at",
    "answered_at",
    "subject",
    "body",
    "order_ref",
    "severity_hint",
]

# Not named "Warning": that would shadow Python's built-in Warning class.
IngestWarning = dict[str, Any]  # {"code": str, "message": str, "message_ids": list[str]}

# Jalali: one- or two-digit month/day, one or more spaces before the time (spec 02, rule 2).
_JALALI = re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2}) +(\d{2}):(\d{2})(?::(\d{2}))?")
# ISO: "T" or a single space between date and time.
_ISO = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d")


def parse_timestamp(value: str) -> pd.Timestamp | None:
    """Parse one export timestamp into a UTC ``pd.Timestamp``.

    - ISO-8601 with ``Z`` or an offset (``T`` or one space before the time); without
      an offset it is read as UTC.
    - Jalali ``YYYY/M/D HH:MM[:SS]`` (one- or two-digit month/day, one or more spaces
      before the time) in Latin, Persian or Arabic-Indic digits, read as Tehran local time.

    Returns ``None`` for an empty value; raises ``ValueError`` if it can't be read.
    """
    text = to_latin_digits(strip_invisible(value or ""))
    if not text:
        return None

    match = _JALALI.fullmatch(text)
    if match:
        y, m, d, hh, mm, ss = match.groups()
        day = jalali_to_gregorian(int(y), int(m), int(d))
        local = datetime(day.year, day.month, day.day, int(hh), int(mm), int(ss or 0), tzinfo=TEHRAN)
        return pd.Timestamp(local).tz_convert("UTC")

    if _ISO.match(text):
        parsed = datetime.fromisoformat(text)  # raises ValueError on impossible dates
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return pd.Timestamp(parsed).tz_convert("UTC")

    raise ValueError(f"unrecognized timestamp: {value!r}")


def _warning(code: str, message: str, message_ids: list[str] | None = None) -> IngestWarning:
    return {"code": code, "message": message, "message_ids": message_ids or []}


def read_export(source: str | Path | IO[bytes] | IO[str]) -> tuple[pd.DataFrame, list[IngestWarning]]:
    """Read a support export: one row per message, in file order, plus warnings."""
    df = pd.read_csv(source, dtype=str, keep_default_na=False)

    missing = [c for c in COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"export is missing columns: {', '.join(missing)}")

    df = df[COLUMNS].fillna("")
    warnings: list[IngestWarning] = []

    # Fully blank rows are not messages (spec 02, decision 5).
    blank = df.apply(lambda row: all(strip_invisible(v) == "" for v in row), axis=1)
    if blank.any():
        warnings.append(_warning("blank_rows", f"Skipped {int(blank.sum())} fully blank row(s)."))
    df = df[~blank]

    for col in ("message_id", "customer_id", "channel", "order_ref", "severity_hint"):
        df[col] = df[col].str.strip()
    df["severity_hint"] = df["severity_hint"].str.lower()

    # A row without an id can't appear in messages[] (decision 6).
    no_id = df["message_id"] == ""
    if no_id.any():
        warnings.append(
            _warning("missing_message_id", f"Skipped {int(no_id.sum())} row(s) without a message_id.")
        )
    df = df[~no_id].reset_index(drop=True)

    received, bad_received = _parse_column(df, "received_at", empty_is_bad=True)
    answered, bad_answered = _parse_column(df, "answered_at", empty_is_bad=False)
    df["received_at"] = received
    df["answered_at"] = answered

    if bad_received:
        # Kept with an unknown time (decision 7); never dropped.
        warnings.append(
            _warning(
                "bad_received_at",
                f"{len(bad_received)} message(s) have an unreadable received_at; their time is unknown.",
                bad_received,
            )
        )
    if bad_answered:
        # Treated as unanswered (decision 8): a false alarm beats a hidden urgent message.
        warnings.append(
            _warning(
                "bad_answered_at",
                f"{len(bad_answered)} message(s) have an unreadable answered_at; treated as unanswered.",
                bad_answered,
            )
        )

    dup_ids = df.loc[df["message_id"].duplicated(keep=False), "message_id"].unique().tolist()
    if dup_ids:
        warnings.append(
            _warning("duplicate_message_id", f"{len(dup_ids)} message_id(s) appear more than once.", dup_ids)
        )

    return df, warnings


def _parse_column(df: pd.DataFrame, col: str, empty_is_bad: bool) -> tuple[pd.Series, list[str]]:
    values: list[pd.Timestamp | None] = []
    bad: list[str] = []
    for message_id, raw in zip(df["message_id"], df[col]):
        try:
            ts = parse_timestamp(raw)
        except ValueError:
            ts = None
            bad.append(message_id)
        else:
            if ts is None and empty_is_bad:
                bad.append(message_id)
        values.append(ts)
    return pd.Series(values, index=df.index, dtype="datetime64[ns, UTC]"), bad


def load_messages(source: str | Path | IO[bytes] | IO[str]) -> pd.DataFrame:
    """Read a support export and return one row per message, in file order (no warnings)."""
    df, _ = read_export(source)
    return df
