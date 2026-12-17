from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import pytest

from app.ingest import load_messages, parse_timestamp, read_export


def test_loads_all_clean_rows(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    assert list(df["message_id"]) == ["M001", "M002", "M003", "M004"]
    assert "does not work" in df.loc[3, "body"]


def test_iso_timestamps_are_utc(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    assert df.loc[0, "received_at"] == pd.Timestamp("2026-10-26T08:00:00Z")
    assert str(df["received_at"].dt.tz) == "UTC"
    assert pd.isna(df.loc[1, "answered_at"])


# --- Spec 02: timestamps, blank rows, unreadable values, warnings ---

HEADER = "message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint"


def _csv(*rows: str) -> io.StringIO:
    return io.StringIO("\n".join([HEADER, *rows]) + "\n")


def _row(mid: str, received: str = "2026-08-22T08:58:00Z", answered: str = "", severity: str = "low") -> str:
    return f"{mid},C1,app,{received},{answered},subj,body of {mid},,{severity}"


def _codes(warnings: list[dict]) -> dict[str, dict]:
    return {w["code"]: w for w in warnings}


@pytest.mark.parametrize(
    "raw, expected",
    [
        # ISO (decisions 2, 3)
        ("2026-08-22T08:58:00Z", "2026-08-22T08:58:00Z"),
        ("2026-08-22T12:28:00+03:30", "2026-08-22T08:58:00Z"),
        ("2026-08-22T08:58:00", "2026-08-22T08:58:00Z"),  # no offset -> UTC
        # Jalali = Tehran local time (decision 1)
        ("1405/06/01 23:20", "2026-08-23T19:50:00Z"),
        ("۱۴۰۵/۰۵/۲۳ ۱۱:۵۲", "2026-08-14T08:22:00Z"),
        ("١٤٠٥/٠١/٢٥ ١٤:٣٢:١٥", "2026-04-14T11:02:15Z"),  # Arabic-Indic digits, with seconds
        ("1405/01/22 00:33", "2026-04-10T21:03:00Z"),  # after midnight Tehran, previous day UTC
        ("1403/12/30 10:00", "2025-03-20T06:30:00Z"),  # leap year
        # surrounding whitespace and invisible characters
        ("\u200f 1405/06/01 23:20\u200c\u00a0", "2026-08-23T19:50:00Z"),
        ("  2026-08-22T08:58:00Z\t", "2026-08-22T08:58:00Z"),
        # common unambiguous variants (review fix (b))
        ("1405/6/1 23:20", "2026-08-23T19:50:00Z"),  # one-digit month and day
        ("1405/06/1 23:20", "2026-08-23T19:50:00Z"),
        ("1405/6/01 23:20", "2026-08-23T19:50:00Z"),
        ("۱۴۰۵/۶/۱ ۲۳:۲۰", "2026-08-23T19:50:00Z"),
        ("1405/06/01   23:20", "2026-08-23T19:50:00Z"),  # several spaces before the time
        ("2026-08-22 08:58:00Z", "2026-08-22T08:58:00Z"),  # space instead of T
        ("2026-08-22 12:28:00+03:30", "2026-08-22T08:58:00Z"),
    ],
)
def test_parse_timestamp(raw: str, expected: str) -> None:
    result = parse_timestamp(raw)
    assert result == pd.Timestamp(expected)
    assert str(result.tz) == "UTC"


@pytest.mark.parametrize("raw", ["", "   ", "\u200c"])
def test_parse_timestamp_empty_is_none(raw: str) -> None:
    assert parse_timestamp(raw) is None


@pytest.mark.parametrize(
    "raw",
    [
        "-",
        "pending",
        "yesterday",
        "1405/12/30 10:00",  # 1405 is not a leap year
        "1405/07/31 10:00",
        "1405/13/01 10:00",
        "1405/00/10 10:00",
        "1405/06/01 24:00",
        "1405/06/01 23:60",
        "1405/06/01",  # no time
        "2026-13-01T00:00:00Z",
        "1405/6/1",  # one-digit month/day, still no time
        "1405/006/01 23:20",  # three-digit month
        "1405/06/0123:20",  # no space between date and time
        "2026-08-22  08:58:00Z",  # two spaces in ISO
    ],
)
def test_parse_timestamp_unreadable_raises(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_timestamp(raw)


def test_blank_rows_dropped_and_counted() -> None:
    df, warnings = read_export(_csv(_row("M1"), ",,,,,,,,", _row("M2"), ",,,,,,,,"))
    assert list(df["message_id"]) == ["M1", "M2"]
    blank = _codes(warnings)["blank_rows"]
    assert "2" in blank["message"]
    assert blank["message_ids"] == []


def test_row_without_message_id_dropped_and_counted() -> None:
    df, warnings = read_export(_csv(_row("M1"), _row("")))
    assert list(df["message_id"]) == ["M1"]
    assert "missing_message_id" in _codes(warnings)
    assert "blank_rows" not in _codes(warnings)


def test_jalali_rows_are_kept_and_parsed() -> None:
    df, warnings = read_export(_csv(_row("M1", "1405/06/01 23:20"), _row("M2", "۱۴۰۵/۰۵/۲۳ ۰۶:۵۴", "2026-08-14T03:40:00Z")))
    assert list(df["message_id"]) == ["M1", "M2"]
    assert df.loc[0, "received_at"] == pd.Timestamp("2026-08-23T19:50:00Z")
    assert df.loc[1, "received_at"] == pd.Timestamp("2026-08-14T03:24:00Z")
    assert df.loc[1, "answered_at"] == pd.Timestamp("2026-08-14T03:40:00Z")
    assert warnings == []


def test_jalali_answered_at_counts_as_answered() -> None:
    df, _ = read_export(_csv(_row("M1", "2026-08-14T05:36:00Z", "۱۴۰۵/۰۵/۲۳ ۱۱:۵۲")))
    assert df.loc[0, "answered_at"] == pd.Timestamp("2026-08-14T08:22:00Z")


def test_bad_received_at_keeps_row_with_unknown_time() -> None:
    df, warnings = read_export(_csv(_row("M1"), _row("M2", "yesterday", severity="high"), _row("M3")))
    assert list(df["message_id"]) == ["M1", "M2", "M3"]
    assert pd.isna(df.loc[1, "received_at"])
    assert _codes(warnings)["bad_received_at"]["message_ids"] == ["M2"]


def test_empty_received_at_keeps_row_with_unknown_time() -> None:
    # Spec 02 rule 7: empty is as unknown as unreadable.
    df, warnings = read_export(_csv(_row("M1"), _row("M2", received="", severity="high")))
    assert list(df["message_id"]) == ["M1", "M2"]
    assert pd.isna(df.loc[1, "received_at"])
    assert _codes(warnings)["bad_received_at"]["message_ids"] == ["M2"]


@pytest.mark.parametrize("junk", ["-", "pending"])
def test_bad_answered_at_is_unanswered_with_warning(junk: str) -> None:
    df, warnings = read_export(_csv(_row("M1", answered=junk)))
    assert pd.isna(df.loc[0, "answered_at"])
    assert _codes(warnings)["bad_answered_at"]["message_ids"] == ["M1"]


def test_empty_answered_at_is_unanswered_without_warning() -> None:
    df, warnings = read_export(_csv(_row("M1", answered="")))
    assert pd.isna(df.loc[0, "answered_at"])
    assert warnings == []


def test_duplicate_message_id_keeps_both_rows() -> None:
    df, warnings = read_export(_csv(_row("M1"), _row("M1", "2026-08-22T09:30:00Z")))
    assert len(df) == 2
    assert _codes(warnings)["duplicate_message_id"]["message_ids"] == ["M1"]


def test_answered_before_received_is_kept_as_is() -> None:
    # Resends carry the original's answered_at (decision 11); ingest must not correct it.
    df, warnings = read_export(_csv(_row("M1", "2026-08-17T17:53:00Z", "2026-08-17T14:28:00Z")))
    assert df.loc[0, "received_at"] == pd.Timestamp("2026-08-17T17:53:00Z")
    assert df.loc[0, "answered_at"] == pd.Timestamp("2026-08-17T14:28:00Z")
    assert warnings == []


def test_load_messages_keeps_its_signature() -> None:
    df = load_messages(_csv(_row("M1", "1405/06/01 23:20"), ",,,,,,,,"))
    assert isinstance(df, pd.DataFrame)
    assert list(df["message_id"]) == ["M1"]


# Real exports: skip when the files aren't there (repo data/ locally, /data in Docker)

_DATA_DIRS = [Path(__file__).resolve().parents[2] / "data", Path("/data")]


def _find(name: str) -> Path:
    for d in _DATA_DIRS:
        if (d / name).is_file():
            return d / name
    pytest.skip(f"{name} not found in {', '.join(map(str, _DATA_DIRS))}")


@pytest.mark.parametrize("name, rows, blanks", [("messages_sample.csv", 652, 2), ("eval_messages.csv", 332, 1)])
def test_real_export_loads_every_message(name: str, rows: int, blanks: int) -> None:
    path = _find(name)
    df, warnings = read_export(path)
    assert len(df) == rows
    assert df["received_at"].isna().sum() == 0
    raw = pd.read_csv(path, dtype=str, keep_default_na=False)
    raw = raw[raw["message_id"].str.strip() != ""].reset_index(drop=True)
    answered = raw["answered_at"].str.strip() != ""
    assert df.loc[answered.values, "answered_at"].isna().sum() == 0
    assert set(_codes(warnings)) == {"blank_rows"}
    assert str(blanks) in _codes(warnings)["blank_rows"]["message"]
