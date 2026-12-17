from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app.analysis import analyze, parse_now
from app.cli import main


def test_category_counts_use_unique_messages(sample_csv: Path) -> None:
    report = analyze(sample_csv, now=parse_now("2026-10-26T10:00:00Z"))
    assert report["total_unique_messages"] == 3
    assert sum(report["category_counts"].values()) == 3
    assert report["category_counts"]["delivery"] == 1
    assert report["category_counts"]["account"] == 1


def test_cli_writes_output_schema(sample_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    assert main(["analyze", "--input", str(sample_csv), "--output", str(out),
                 "--now", "2026-10-26T12:00:00Z"]) == 0

    report = json.loads(out.read_text(encoding="utf-8"))
    assert set(report) == {"total_unique_messages", "category_counts",
                           "urgent_message_ids", "messages"}
    assert len(report["messages"]) == 4
    first = report["messages"][0]
    assert set(first) == {"message_id", "category", "is_urgent", "order_ref", "duplicate_of"}
    assert first["order_ref"] == "BZ-10234"
    assert report["messages"][2]["duplicate_of"] == "M001"
    assert report["urgent_message_ids"] == ["M002"]


# --- Spec 02: CLI with blank rows and unreadable timestamps ---

MESSY_CSV = """\
message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint
M1,C1,app,2026-08-22T08:58:00Z,,Charged twice,I was charged twice,,high
,,,,,,,,
M2,C2,email,yesterday,,Charged twice,I was charged twice for BZ-1,,high
M3,C3,app,۱۴۰۵/۰۵/۳۱ ۱۰:۰۰,pending,Password,I forgot my password,,low
"""


def test_cli_with_messy_export(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "messy.csv"
    src.write_text(MESSY_CSV, encoding="utf-8")
    out = tmp_path / "out.json"
    assert main(["analyze", "--input", str(src), "--output", str(out), "--now", "2026-08-24T07:00:00Z"]) == 0

    report = json.loads(out.read_text(encoding="utf-8"))
    # contract unchanged: same keys, one entry per message (blank row is not a message)
    assert set(report) == {"total_unique_messages", "category_counts", "urgent_message_ids", "messages"}
    assert [m["message_id"] for m in report["messages"]] == ["M1", "M2", "M3"]
    assert set(report["messages"][1]) == {"message_id", "category", "is_urgent", "order_ref", "duplicate_of"}
    # unknown received_at -> kept, not urgent
    assert report["messages"][1]["is_urgent"] is False

    captured = capsys.readouterr()
    # stdout line unchanged in format; warnings go to stderr only
    assert re.fullmatch(r"wrote .+: \d+ unique messages, \d+ urgent\n", captured.out)
    for code in ("blank_rows", "bad_received_at", "bad_answered_at"):
        assert code in captured.err
    assert "M2" in captured.err
