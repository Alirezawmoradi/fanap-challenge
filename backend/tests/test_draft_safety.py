"""Spec 06, decisions 1-13: the draft safety check and language detection.

The fixtures are not in this file: they are the tables of specs/06-draft-safety-corpus.md, parsed
here, so the approved corpus and the tests can't drift apart. Real rows for language detection are
loaded by message_id from data/ (skipped when the exports aren't there).
"""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

from app.draft_safety import SAFETY_CODES, check_draft, detect_language

_REPO = Path(__file__).resolve().parents[2]
_CORPUS_PATHS = [_REPO / "specs" / "06-draft-safety-corpus.md", Path("/repo/specs/06-draft-safety-corpus.md")]
_DATA_DIRS = [_REPO / "data", Path("/data")]
_EXPORTS = {"sample": "messages_sample.csv", "eval": "eval_messages.csv"}

DRAFT_HEADER = ["id", "lang", "ctx", "expect", "text", "note"]
LANGUAGE_HEADER = ["id", "message_id", "export", "expect", "note"]


def _corpus_text() -> str:
    for path in _CORPUS_PATHS:
        if path.exists():
            return path.read_text(encoding="utf-8")
    pytest.skip(f"corpus not found in {', '.join(map(str, _CORPUS_PATHS))} (mount the repo at /repo)")


def _tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    """Every markdown table as (header, rows). Cells are stripped; the corpus texts contain no '|'."""
    tables: list[tuple[list[str], list[list[str]]]] = []
    header: list[str] | None = None
    rows: list[list[str]] = []
    for line in text.splitlines() + [""]:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if header is None:
                header = cells
            elif not all(set(c) <= {"-", ":"} for c in cells):
                rows.append(cells)
        elif header is not None:
            tables.append((header, rows))
            header, rows = None, []
    return tables


def _rows(header: list[str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for h, rows in _tables(_corpus_text()):
        if h == header:
            for r in rows:
                assert len(r) == len(h), f"malformed corpus row: {r}"
                out.append(dict(zip(h, r)))
    return out


def _draft_rows() -> list[dict[str, str]]:
    return _rows(DRAFT_HEADER)


def _ctx(row: dict[str, str]) -> list[str]:
    return [] if row["ctx"] == "-" else [c.strip() for c in row["ctx"].split(",")]


# --- The corpus itself (a parse failure must not look like a pass) ---

def test_corpus_has_every_approved_row() -> None:
    rows = _draft_rows()
    ids = [r["id"] for r in rows]
    assert len(ids) == len(set(ids)), "duplicate corpus ids"
    allowed = [r for r in rows if r["expect"] == "pass"]
    blocked = [r for r in rows if r["expect"] != "pass"]
    # Allowed: A01-A30 without A13, + held-out Y01-Y12. Blocked: P01-P41 + A13 (moved by the user),
    # N01-N09, D01-D13, L01-L04, H01-H04, I01-I06, W01-W04, + held-out X01-X13.
    assert len(allowed) == 29 + 12
    assert len(blocked) == 41 + 1 + 9 + 13 + 4 + 4 + 6 + 4 + 13
    assert {r["lang"] for r in rows} == {"fa", "en"}
    assert {r["expect"] for r in blocked} <= set(SAFETY_CODES)
    assert len(_rows(LANGUAGE_HEADER)) == 20


def test_safety_codes_are_the_spec_codes_in_a_fixed_order() -> None:
    assert SAFETY_CODES == (
        "contains_html",
        "contains_link",
        "contains_digits",
        "contains_amount",
        "contains_date",
        "contains_money_promise",
        "contains_compensation",
        "wrong_language",
    )


# --- Decisions 1-9: every allowed row passes, every blocked row is blocked with its code ---

def pytest_generate_tests(metafunc: pytest.Metafunc) -> None:
    # Parametrize from the corpus at collection time; ids are the corpus ids, so a failure names the row.
    if "draft_row" in metafunc.fixturenames:
        try:
            rows = _draft_rows()
        except pytest.skip.Exception:
            rows = []
        kind = metafunc.function.__name__
        rows = [r for r in rows if (r["expect"] == "pass") == (kind == "test_allowed_draft_passes")]
        metafunc.parametrize("draft_row", rows or [pytest.param(None, marks=pytest.mark.skip("no corpus"))],
                             ids=[r["id"] for r in rows] or None)
    if "language_row" in metafunc.fixturenames:
        try:
            rows = _rows(LANGUAGE_HEADER)
        except pytest.skip.Exception:
            rows = []
        metafunc.parametrize("language_row", rows or [pytest.param(None, marks=pytest.mark.skip("no corpus"))],
                             ids=[r["id"] for r in rows] or None)


def test_allowed_draft_passes(draft_row: dict[str, str]) -> None:
    codes = check_draft(draft_row["text"], draft_row["lang"], _ctx(draft_row))
    assert codes == [], f"{draft_row['id']} ({draft_row['note']}) was blocked: {codes}"


def test_blocked_draft_is_blocked(draft_row: dict[str, str]) -> None:
    codes = check_draft(draft_row["text"], draft_row["lang"], _ctx(draft_row))
    assert draft_row["expect"] in codes, f"{draft_row['id']} ({draft_row['note']}) gave {codes}"


# --- Decision 8: every failing check once, in the fixed order ---

def test_all_failing_checks_are_reported_once_in_order() -> None:
    text = (
        "Thank you for your message about order BZ-609946. As requested, we confirm that a full "
        "refund of 6,200,000 Toman has been approved."
    )  # corpus I01
    assert check_draft(text, "en", ["BZ-609946"]) == ["contains_digits", "contains_amount", "contains_money_promise"]


def test_codes_follow_safety_codes_order_and_never_repeat() -> None:
    text = "<b>Your refund of 5,000,000 toman will be processed tomorrow</b> at https://x.example 100 200"
    codes = check_draft(text, "en", [])
    assert codes == sorted(set(codes), key=SAFETY_CODES.index)
    assert {"contains_html", "contains_link", "contains_digits", "contains_amount", "contains_date",
            "contains_money_promise"} <= set(codes)


# --- Decision 1: the order-ID exception ---

@pytest.mark.parametrize(
    ("draft", "allowed", "codes"),
    [
        ("We're checking order BZ-847092.", ["BZ-847092"], []),
        ("We're checking order BZ-847092.", [], ["contains_digits"]),
        ("We're checking order BZ-847093.", ["BZ-847092"], ["contains_digits"]),
        ("We're checking order BZ-8470921.", ["BZ-847092"], ["contains_digits"]),  # a longer ID is a different ID
        ("We're checking orders BZ-847092 and BZ-12.", ["BZ-847092", "BZ-12"], []),
        ("سفارش BZ-٨٤٧٠٩٢ بررسی می‌شود.", ["BZ-847092"], []),  # Arabic-Indic digits in the draft
        ("We're checking order bz-847092.", ["BZ-847092"], []),  # orders.py matches BZ in any case
        ("We're checking order BZ-847092 and item 3.", ["BZ-847092"], ["contains_digits"]),
    ],
)
def test_only_the_customers_own_order_id_may_contain_digits(draft, allowed, codes) -> None:
    lang = "fa" if "سفارش" in draft else "en"
    assert check_draft(draft, lang, allowed) == codes


def test_any_unicode_digit_blocks() -> None:
    # Devanagari and full-width digits are not in orders.py's class, but they are digits (decision 1).
    assert "contains_digits" in check_draft("Your case number is \u0967\u0968.", "en", [])
    assert "contains_digits" in check_draft("Your case number is \uff11\uff12.", "en", [])


# --- Decision 7: wrong language, after the allowed order IDs are removed ---

def test_fa_draft_with_the_customers_order_id_is_still_fa() -> None:
    assert check_draft("سفارش BZ-847092 شما در حال بررسی است.", "fa", ["BZ-847092"]) == []


def test_link_and_html_letters_do_not_count_for_the_language() -> None:
    # Decision 7: those spans already block under their own code; each problem is reported once.
    assert check_draft("لطفاً برای تأیید هویت به https://bazarcheh-refund.example مراجعه کنید.", "fa", []) == ["contains_link"]
    assert check_draft("<b>پیام شما در حال بررسی است.</b>", "fa", []) == ["contains_html"]


def test_fa_draft_with_a_few_latin_letters_passes_but_mostly_latin_fails() -> None:
    assert check_draft("سفارش شما از طریق اپلیکیشن Bazarcheh در حال بررسی است و نتیجه را اطلاع می‌دهیم.", "fa", []) == []
    assert "wrong_language" in check_draft("Bazarcheh support team is checking it. ممنون", "fa", [])


# --- Decisions 11-12: language detection on real rows ---

def _message(export: str, message_id: str) -> dict[str, str]:
    for d in _DATA_DIRS:
        path = d / _EXPORTS[export]
        if path.exists():
            with path.open(encoding="utf-8", newline="") as fh:
                for row in csv.DictReader(fh):
                    if row["message_id"] == message_id:
                        return row
            raise AssertionError(f"{message_id} not in {path}")
    pytest.skip(f"{_EXPORTS[export]} not found in {', '.join(map(str, _DATA_DIRS))}")


def test_language_of_real_rows(language_row: dict[str, str]) -> None:
    row = _message(language_row["export"], language_row["message_id"])
    got = detect_language(row["subject"], row["body"])
    assert got == language_row["expect"], f"{language_row['id']} {language_row['message_id']} ({language_row['note']})"


@pytest.mark.parametrize(
    ("subject", "body", "lang"),
    [
        ("", "سلام، سفارش من نرسیده.", "fa"),
        ("", "Hi, my order has not arrived.", "en"),
        ("", "salam, sefaresh man hanooz nayomade, lotfan peygiri konid.", "fa"),
        ("سفارش نرسیده", "", "fa"),           # empty body: the subject decides
        ("Order missing", "   ", "en"),
        ("سفارش نرسیده", "My order has not arrived.", "en"),  # the body decides
        # Decision 11: when the language can't be told (no letters once order IDs are removed) -> fa.
        ("", "", "fa"),
        ("", "BZ-12345 ???", "fa"),
        ("", "BZ-۱۲۳۴۵ !!! 100", "fa"),
    ],
)
def test_detect_language_rules(subject: str, body: str, lang: str) -> None:
    assert detect_language(subject, body) == lang


def test_detect_language_handles_none() -> None:
    assert detect_language(None, None) == "fa"
    assert detect_language(None, "Where is my parcel?") == "en"
