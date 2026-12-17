from __future__ import annotations

from pathlib import Path

import pandas as pd

from app.dedup import mark_duplicates, normalize_body
from app.ingest import load_messages


def test_normalize_body_whitespace_and_case() -> None:
    assert normalize_body("  Hello   THERE\n friend ") == "hello there friend"


def test_resent_message_marked_as_duplicate(sample_csv: Path) -> None:
    df = load_messages(sample_csv)
    dups = mark_duplicates(df)
    assert dups.tolist() == [None, None, "M001", None]


def test_same_text_from_different_customers_is_not_duplicate() -> None:
    df = pd.DataFrame(
        {
            "message_id": ["A", "B"],
            "customer_id": ["C1", "C2"],
            "body": ["Where is my parcel?", "Where is my parcel?"],
            "received_at": pd.to_datetime(["2026-10-26T08:00:00Z", "2026-10-26T08:05:00Z"]),
        }
    )
    assert mark_duplicates(df).tolist() == [None, None]


# --- Spec 03: grouping rules and real resend pairs ---

def _df(rows: list[tuple[str, str, str, str | None]]) -> pd.DataFrame:
    """rows: (message_id, customer_id, body, received_at ISO or None for unknown)."""
    return pd.DataFrame(
        {
            "message_id": [r[0] for r in rows],
            "customer_id": [r[1] for r in rows],
            "body": [r[2] for r in rows],
            "received_at": pd.to_datetime([r[3] for r in rows], utc=True),
        }
    )


# Real pairs copied from the exports (spec 03, edge cases).
# Sample M755fc126 / M9d77a127: Persian digits in the ID, extra spaces.
M755 = "salam salam, tracking code sefaresh BZ-508017 kar nemikone, mishe check konid?"
M9D7 = " salam salam, tracking code sefaresh BZ-\u06f5\u06f0\u06f8\u06f0\u06f1\u06f7 kar  nemikone, mishe check konid?"

# Sample Mc680e327 / M8272d116: mid-word ZWNJ and Persian digits; the original (M8272d116)
# is later in the file but earlier in time.
_TAIL = (
    " \u0628\u0647 \u0627\u0631\u0648\u0645\u06cc\u0647 \u0628\u0631{zw}\u0633\u062f\u060c "
    "\u0637\u0628\u0642 \u0627\u0639\u0644\u0627\u0645 \u067e\u0633\u062a \u06af\u0645 "
    "\u0634\u062f\u0647 \u0627\u0633\u062a. \u0646\u06cc\u0627\u0632 \u0628\u0647 "
    "\u0631\u0633\u06cc\u062f\u06af\u06cc \u062c\u062f\u06cc \u062f\u0627\u0631\u0645."
)
MC68 = (
    "\u062f\u0631\u0648\u062f \u0645\u0631\u0633\u0648\u0644\u0647 \u0645\u0627\u200c\u0646\u062a\u0648 "
    "\u0628\u0647 \u0627\u0631\u0632\u0634 \u06f2\u06f4\u06f9,\u06f0\u06f0\u06f0 \u062a\u0648\u0645\u0627\u0646 "
    "\u06a9\u0647 \u0642\u0631\u0627\u0631 \u0628\u0648\u062f" + _TAIL.format(zw="\u200c")
)
M827 = (
    "\u062f\u0631\u0648\u062f \u0645\u0631\u0633\u0648\u0644\u0647 \u0645\u0627\u0646\u062a\u0648 "
    "\u0628\u0647 \u0627\u0631\u0632\u0634 249,000 \u062a\u0648\u0645\u0627\u0646 "
    "\u06a9\u0647 \u0642\u0631\u0627\u0631 \u0628\u0648\u062f" + _TAIL.format(zw="")
)

# Eval M12204337 / M5fb5cc40: Persian digits in the ID, ZWNJ added in one word.
_EVAL_HEAD = (
    "\u0645\u06cc\u200c\u062e\u0648\u0627\u0645 \u062a\u0648\u0636\u06cc\u062d\u0627\u062a "
    "\u0633\u0641\u0627\u0631\u0634 BZ-"
)
_EVAL_TAIL = (
    " \u0631\u0648 \u0639\u0648\u0636 \u06a9\u0646\u0645!!! \u0641\u0648\u0631\u0627\u064b!!! "
    "\u0686\u0631\u0627 \u062c\u0648\u0627\u0628 \u0646\u0645\u06cc{zw}\u062f\u06cc\u062f\u061f\u061f\u061f"
)
M122 = _EVAL_HEAD + "246647" + _EVAL_TAIL.format(zw="")
M5FB = _EVAL_HEAD + "\u06f2\u06f4\u06f6\u06f6\u06f4\u06f7" + _EVAL_TAIL.format(zw="\u200c")


def test_real_pair_persian_digits_and_extra_spaces() -> None:
    df = _df([
        ("M755fc126", "C40789", M755, "2026-08-18T08:04:00Z"),
        ("M9d77a127", "C40789", M9D7, "2026-08-18T10:42:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "M755fc126"]


def test_real_pair_midword_zwnj_original_later_in_file() -> None:
    df = _df([
        ("Mc680e327", "C66512", MC68, "2026-08-19T21:45:00Z"),
        ("M8272d116", "C66512", M827, "2026-08-19T19:53:00Z"),
    ])
    assert mark_duplicates(df).tolist() == ["M8272d116", None]


def test_real_eval_pair_digits_and_zwnj() -> None:
    df = _df([
        ("M12204337", "C52968", M122, "2026-04-04T07:01:00Z"),
        ("M5fb5cc40", "C52968", M5FB, "2026-04-04T12:49:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "M12204337"]


# "سلام کیف پول" written with Arabic kaf/yeh (U+0643/U+064A) and with Persian keheh/yeh (U+06A9/U+06CC)
ARABIC_SPELLING = "\u0633\u0644\u0627\u0645 \u0643\u064a\u0641 \u067e\u0648\u0644"
PERSIAN_SPELLING = "\u0633\u0644\u0627\u0645 \u06a9\u06cc\u0641 \u067e\u0648\u0644"


def test_arabic_spelling_resend_is_duplicate() -> None:
    df = _df([
        ("A", "C1", PERSIAN_SPELLING, "2026-08-18T08:00:00Z"),
        ("B", "C1", ARABIC_SPELLING, "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A"]


def test_persian_spelling_resend_of_arabic_original_is_duplicate() -> None:
    df = _df([
        ("A", "C1", ARABIC_SPELLING, "2026-08-18T08:00:00Z"),
        ("B", "C1", PERSIAN_SPELLING, "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A"]


def test_zwnj_versus_space_is_not_duplicate() -> None:
    # Rule 2: "می‌خوام" vs "می خوام"
    df = _df([
        ("A", "C1", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0645", "2026-08-18T08:00:00Z"),
        ("B", "C1", "\u0645\u06cc \u062e\u0648\u0627\u0645", "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, None]


def test_punctuation_difference_is_not_duplicate() -> None:
    df = _df([
        ("A", "C1", "where is my parcel!!!", "2026-08-18T08:00:00Z"),
        ("B", "C1", "where is my parcel!", "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, None]


def test_customer_id_with_invisible_marks_and_persian_digits_is_same_customer() -> None:
    df = _df([
        ("A", "C100", "where is my parcel?", "2026-08-18T08:00:00Z"),
        ("B", "\u200fC100\u200c", "where is my parcel?", "2026-08-18T09:00:00Z"),
        ("C", "C\u06f1\u06f0\u06f0", "where is my parcel?", "2026-08-18T10:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A", "A"]


def test_group_of_three_points_at_earliest() -> None:
    df = _df([
        ("A", "C1", "where is my parcel?", "2026-08-18T08:00:00Z"),
        ("B", "C1", "where is my parcel?", "2026-08-18T09:00:00Z"),
        ("C", "C1", "where is my parcel?", "2026-08-18T10:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A", "A"]


def test_group_of_three_out_of_file_order() -> None:
    df = _df([
        ("C", "C1", "where is my parcel?", "2026-08-18T10:00:00Z"),
        ("A", "C1", "where is my parcel?", "2026-08-18T08:00:00Z"),
        ("B", "C1", "where is my parcel?", "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == ["A", None, "A"]


def test_tie_on_received_at_keeps_file_order() -> None:
    df = _df([
        ("A", "C1", "where is my parcel?", "2026-08-18T08:00:00Z"),
        ("B", "C1", "where is my parcel?", "2026-08-18T08:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A"]


def test_unknown_received_at_is_never_the_original() -> None:
    df = _df([
        ("A", "C1", "where is my parcel?", None),
        ("B", "C1", "where is my parcel?", "2026-08-18T08:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == ["B", None]


def test_all_unknown_received_at_uses_file_order() -> None:
    df = _df([
        ("A", "C1", "where is my parcel?", None),
        ("B", "C1", "where is my parcel?", None),
    ])
    assert mark_duplicates(df).tolist() == [None, "A"]


def test_empty_bodies_are_never_duplicates() -> None:
    df = _df([
        ("A", "C1", "", "2026-08-18T08:00:00Z"),
        ("B", "C1", "  \u200c\u200f\t", "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, None]


def test_empty_customer_ids_are_never_duplicates() -> None:
    df = _df([
        ("A", "", "where is my parcel?", "2026-08-18T08:00:00Z"),
        ("B", " \u200c", "where is my parcel?", "2026-08-18T09:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, None]


def test_no_time_window_known_limitation() -> None:
    # Spec 03, known limitation: "ممنون" twice a week apart merges into one.
    df = _df([
        ("A", "C1", "\u0645\u0645\u0646\u0648\u0646", "2026-08-10T08:00:00Z"),
        ("B", "C1", "\u0645\u0645\u0646\u0648\u0646", "2026-08-17T08:00:00Z"),
    ])
    assert mark_duplicates(df).tolist() == [None, "A"]
