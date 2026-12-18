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


# --- Spec 03, rules 5 and 10 ---

DUP_ID_CSV = """\
message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint
M1,C1,app,2026-08-18T08:00:00Z,,s,first text,,low
M1,C2,app,2026-08-18T08:10:00Z,,s,second text,,low
M3,C1,app,2026-08-18T09:00:00Z,,s,first text,,low
"""


def test_categories_are_copied_by_row_position_not_by_message_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import pandas as pd

    import app.analysis as analysis
    from app.classify import RowResult

    # Spec 04: enrich calls classify_rows (category + optional LLM severity per row); the fake
    # plugs in there now. Inputs and expected categories are unchanged from spec 03.
    # Spec 05: classify_rows also takes a budget and returns (results, warnings); call site only.
    def fake_classify_rows(df: pd.DataFrame, settings: object, **kwargs: object):
        # originals in file order: row 0 (M1, C1) and row 1 (M1, C2)
        assert df["body"].tolist() == ["first text", "second text"]
        return [RowResult("payment", None, "llm"), RowResult("account", None, "llm")], []

    monkeypatch.setattr(analysis, "classify_rows", fake_classify_rows)
    src = tmp_path / "dup_ids.csv"
    src.write_text(DUP_ID_CSV, encoding="utf-8")

    report = analyze(src, now=parse_now("2026-08-18T10:00:00Z"))
    assert [m["category"] for m in report["messages"]] == ["payment", "account", "payment"]
    assert [m["duplicate_of"] for m in report["messages"]] == [None, None, "M1"]


ZWNJ_CSV = (
    "message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint\n"
    "M1,C1,app,2026-08-18T08:00:00Z,,\u0645\u06cc\u200c\u062e\u0648\u0627\u0645,"
    "\u0645\u06cc\u200c\u062e\u0648\u0627\u0645 \u0643\u062a\u0627\u0628,"
    "BZ-\u06f4\u06f8\u06f2\u06f1\u06f9,low\n"
    "M2,C1,app,2026-08-18T09:00:00Z,,\u0645\u06cc\u200c\u062e\u0648\u0627\u0645,"
    "\u0645\u06cc\u062e\u0648\u0627\u0645 \u06a9\u062a\u0627\u0628,,low\n"
)


def test_report_keeps_original_characters_and_latin_order_ref(tmp_path: Path) -> None:
    src = tmp_path / "zwnj.csv"
    src.write_text(ZWNJ_CSV, encoding="utf-8")
    report = analyze(src, now=parse_now("2026-08-18T10:00:00Z"), include_details=True)
    first, second = report["messages"]
    # body and subject shown to Sara keep ZWNJ and the Arabic kaf as typed
    assert first["body"] == "\u0645\u06cc\u200c\u062e\u0648\u0627\u0645 \u0643\u062a\u0627\u0628"
    assert first["subject"] == "\u0645\u06cc\u200c\u062e\u0648\u0627\u0645"
    assert first["order_ref"] == "BZ-48219"
    # the resend (no ZWNJ, Persian keheh) is still found
    assert second["duplicate_of"] == "M1"
    assert report["total_unique_messages"] == 1


# --- Spec 04: severity from content, answered-by-group, new detail fields ---------------------
# now = Sat 2026-08-22 10:30Z = 14:00 Tehran (1405/05/31, a workday). 05:30Z = 09:00 Tehran,
# so a message received then has waited 300 business minutes (left = 120 - 300 = -180).

SAT_NOW = "2026-08-22T10:30:00Z"
HEADER = "message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint\n"
DOUBLE = "Charged twice,I was charged twice for order BZ-1"


def _report(tmp_path: Path, rows: str, now: str = SAT_NOW) -> tuple[dict, list]:
    from app.analysis import analyze_with_warnings

    src = tmp_path / "export.csv"
    src.write_text(HEADER + rows, encoding="utf-8")
    return analyze_with_warnings(src, now=parse_now(now), include_details=True)


def _by_id(report: dict) -> dict[str, dict]:
    return {m["message_id"]: m for m in report["messages"]}


def test_group_is_answered_when_a_resend_was_answered(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, (
        # hint "high" so the starter (hint rule, no group answers) fails on the group logic
        f"M1,C1,app,2026-08-22T05:30:00Z,,{DOUBLE},,high\n"
        f"M2,C1,app,2026-08-22T06:30:00Z,2026-08-22T07:00:00Z,{DOUBLE},,high\n"
    ))
    m1 = _by_id(report)["M1"]
    assert report["urgent_message_ids"] == []
    assert m1["is_urgent"] is False
    assert m1["needs_attention"] is False
    assert m1["business_minutes_left"] is None


def test_resend_answer_later_than_now_does_not_count(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, (
        f"M1,C1,app,2026-08-22T05:30:00Z,,{DOUBLE},,low\n"
        f"M2,C1,app,2026-08-22T06:30:00Z,2026-08-22T12:00:00Z,{DOUBLE},,low\n"
    ))
    m1, m2 = _by_id(report)["M1"], _by_id(report)["M2"]
    assert (m1["is_urgent"], m1["needs_attention"], m1["business_minutes_left"]) == (True, True, -180)
    assert report["urgent_message_ids"] == ["M1"]
    # the resend copies the original's severity by row position, but is never urgent or in the list
    assert (m2["high_severity"], m2["severity"]) == (True, "high")
    assert (m2["is_urgent"], m2["needs_attention"], m2["business_minutes_left"]) == (False, False, None)


def test_real_resend_pattern_answered_before_its_own_receipt(tmp_path: Path) -> None:
    # like M197310c4 -> M7ba4da42: the resend carries the original's answer time
    report, warnings = _report(tmp_path, (
        f"M1,C1,app,2026-08-22T05:30:00Z,2026-08-22T06:00:00Z,{DOUBLE},,high\n"
        f"M2,C1,app,2026-08-22T07:00:00Z,2026-08-22T06:00:00Z,{DOUBLE},,high\n"
    ))
    assert report["urgent_message_ids"] == []
    assert _by_id(report)["M2"]["duplicate_of"] == "M1"
    assert "answered_before_received" not in {w["code"] for w in warnings}


def test_original_answered_before_received_is_answered_with_a_warning(tmp_path: Path) -> None:
    report, warnings = _report(tmp_path, f"M1,C1,app,2026-08-22T06:00:00Z,2026-08-22T05:30:00Z,{DOUBLE},,high\n")
    assert report["urgent_message_ids"] == []
    by_code = {w["code"]: w for w in warnings}
    assert by_code["answered_before_received"]["message_ids"] == ["M1"]


def test_severity_hint_is_ignored(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, (
        # loud trivia marked high by the support system
        "T1,C1,app,2026-08-22T05:30:00Z,,SCANDAL!!!,THE STICKER IS MISSING FROM MY BOX!!! URGENT!!!,,high\n"
        # a double charge marked low
        f"T2,C2,app,2026-08-22T05:30:00Z,,{DOUBLE},,low\n"
    ))
    assert report["urgent_message_ids"] == ["T2"]  # the starter says ["T1"] (audit finding 5)
    t1, t2 = _by_id(report)["T1"], _by_id(report)["T2"]
    assert (t1["high_severity"], t1["severity"], t1["severity_hint"]) == (False, "normal", "high")
    assert (t1["is_urgent"], t1["needs_attention"], t1["business_minutes_left"]) == (False, False, None)
    assert (t2["high_severity"], t2["severity"], t2["severity_hint"]) == (True, "high", "low")
    assert (t2["is_urgent"], t2["needs_attention"], t2["business_minutes_left"]) == (True, True, -180)


def test_unknown_received_at_still_needs_attention(tmp_path: Path) -> None:
    report, _ = _report(tmp_path, f"M1,C1,app,yesterday,,{DOUBLE},,low\n")
    m1 = _by_id(report)["M1"]
    assert (m1["needs_attention"], m1["business_minutes_left"], m1["is_urgent"]) == (True, None, False)


def test_llm_high_raises_severity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pandas as pd

    import app.analysis as analysis
    from app.classify import RowResult

    def fake_classify_rows(df: pd.DataFrame, settings: object, **kwargs: object):  # spec 05 call site
        return [RowResult("other", "high", "llm") for _ in range(len(df))], []

    monkeypatch.setattr(analysis, "classify_rows", fake_classify_rows)
    report, _ = _report(tmp_path, "M1,C1,app,2026-08-22T05:30:00Z,,Careers,Do you have open positions?,,low\n")
    m1 = _by_id(report)["M1"]
    assert (m1["high_severity"], m1["is_urgent"], m1["business_minutes_left"]) == (True, True, -180)


def test_keyword_path_returns_no_llm_severity() -> None:
    import pandas as pd

    from app.classify import classify_rows
    from app.config import get_settings

    df = pd.DataFrame({"message_id": ["M1"], "subject": ["Charged twice"], "body": ["I was charged twice"]})
    [result], _ = classify_rows(df, get_settings())  # spec 05: returns (results, warnings)
    assert result.severity is None
    assert result.category == "payment"


def test_cli_output_has_no_detail_fields(sample_csv: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.json"
    main(["analyze", "--input", str(sample_csv), "--output", str(out), "--now", "2026-10-26T12:00:00Z"])
    for m in json.loads(out.read_text(encoding="utf-8"))["messages"]:
        assert set(m) == {"message_id", "category", "is_urgent", "order_ref", "duplicate_of"}


def test_cli_fails_on_invalid_sla_before_reading_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", "abc")
    with pytest.raises(ValueError, match="URGENT_SLA_BUSINESS_HOURS"):
        main(["analyze", "--input", str(tmp_path / "missing.csv"), "--output", str(tmp_path / "o.json")])


# Real exports at their export time (data/EXPORT_INFO.txt), keyword path. Expected values were
# measured with a separately written tagger (specs/04-severity-labels.md), not with app code.
_DATA_DIRS = [Path(__file__).resolve().parents[2] / "data", Path("/data")]


def _find(name: str) -> Path:
    for d in _DATA_DIRS:
        if (d / name).exists():
            return d / name
    pytest.skip(f"{name} not found in {', '.join(map(str, _DATA_DIRS))}")


REAL = [
    ("messages_sample.csv", "2026-08-24T07:00:00Z", 117, 55, 29),
    ("eval_messages.csv", "2026-04-15T07:00:00Z", 52, 28, 15),
]


@pytest.mark.parametrize(("name", "now", "high", "attention", "urgent"), REAL)
def test_real_export_severity_and_urgency(name: str, now: str, high: int, attention: int, urgent: int) -> None:
    report = analyze(_find(name), now=parse_now(now), include_details=True)
    assert len(report["urgent_message_ids"]) == urgent  # the starter's hint rule gives 27 / 13
    originals = [m for m in report["messages"] if m["duplicate_of"] is None]
    in_list = [m for m in originals if m["needs_attention"]]
    assert sum(m["high_severity"] for m in originals) == high
    assert len(in_list) == attention
    # urgent-count invariant: overdue rows of the attention list == urgent ids
    overdue = {m["message_id"] for m in in_list if m["business_minutes_left"] is not None and m["business_minutes_left"] <= 0}
    assert overdue == set(report["urgent_message_ids"])
    assert all(m["business_minutes_left"] is not None for m in in_list)  # no unknown times in these exports


@pytest.mark.parametrize(("name", "now", "high", "attention", "urgent"), REAL)
def test_real_export_cli_urgent_count(
    name: str, now: str, high: int, attention: int, urgent: int, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out.json"
    assert main(["analyze", "--input", str(_find(name)), "--output", str(out), "--now", now]) == 0
    assert capsys.readouterr().out.endswith(f", {urgent} urgent\n")
    assert len(json.loads(out.read_text(encoding="utf-8"))["urgent_message_ids"]) == urgent
