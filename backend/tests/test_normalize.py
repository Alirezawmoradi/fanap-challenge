"""Spec 02, decision 10: shared normalization helpers (only what ingest needs)."""
from __future__ import annotations

from app.normalize import strip_invisible, to_latin_digits


def test_persian_digits_to_latin() -> None:
    assert to_latin_digits("۱۴۰۵/۰۵/۲۳ ۱۱:۵۲") == "1405/05/23 11:52"


def test_arabic_indic_digits_to_latin() -> None:
    assert to_latin_digits("١٤٠٥/٠١/٢٥ ١٤:٣٢") == "1405/01/25 14:32"


def test_latin_and_other_text_unchanged() -> None:
    assert to_latin_digits("BZ-123 سفارش") == "BZ-123 سفارش"


def test_strip_invisible_removes_surrounding_marks_and_spaces() -> None:
    # RLM, LRM, ZWNJ, ZWJ, NBSP, BOM and ordinary whitespace around the value
    value = "\ufeff\u200f \u00a01405/06/01 23:20\u200c\u200d\u200e\t"
    assert strip_invisible(value) == "1405/06/01 23:20"


def test_strip_invisible_keeps_inner_single_space() -> None:
    assert strip_invisible("1405/06/01\u200c 23:20") == "1405/06/01 23:20"


# --- Spec 03, rules 1-5: comparison key (for dedup only, never for display) ---
# Arabic/Persian letters and invisible characters are written as \u escapes so RTL
# rendering in an editor can't hide or flip them.

import app.normalize as normalize  # noqa: E402


def comparison_key(text: str) -> str:
    # Looked up at call time so each test fails on its own until the function exists.
    return normalize.comparison_key(text)


def test_key_maps_arabic_letters_to_persian() -> None:
    # U+0643 kaf -> U+06A9 keheh, U+064A yeh -> U+06CC farsi yeh, U+0649 alef maksura -> U+06CC
    assert comparison_key("\u0643\u064a\u0649") == "\u06a9\u06cc\u06cc"


def test_key_keeps_persian_letters() -> None:
    assert comparison_key("\u06a9\u06cc") == "\u06a9\u06cc"


def test_key_removes_zwnj_inside_a_word_and_at_the_end() -> None:
    # "ما‌نتو‌" -> "مانتو"
    assert comparison_key("\u0645\u0627\u200c\u0646\u062a\u0648\u200c") == "\u0645\u0627\u0646\u062a\u0648"


def test_key_removes_other_invisible_characters() -> None:
    # BOM, RLM, LRM, ZWSP, ZWJ, soft hyphen, RLE, RLI around/inside "سلام"
    text = "\ufeff\u200f\u0633\u0644\u200b\u0627\u0645\u200e\u200d\u00ad\u202b\u2067"
    assert comparison_key(text) == "\u0633\u0644\u0627\u0645"


def test_key_zwnj_is_removed_not_turned_into_a_space() -> None:
    # Rule 2: "می‌خوام" and "می خوام" are different keys.
    assert comparison_key("\u0645\u06cc\u200c\u062e\u0648\u0627\u0645") == "\u0645\u06cc\u062e\u0648\u0627\u0645"
    assert comparison_key("\u0645\u06cc \u062e\u0648\u0627\u0645") == "\u0645\u06cc \u062e\u0648\u0627\u0645"


def test_key_turns_persian_and_arabic_indic_digits_to_latin() -> None:
    assert comparison_key("BZ-۵۰۸۰۱۷ ٢٤٩,٠٠٠") == "bz-508017 249,000"


def test_key_removes_diacritics_and_tatweel() -> None:
    # "لطفاً" (with tanwin U+064B) -> "لطفا"
    assert comparison_key("\u0644\u0637\u0641\u0627\u064b") == "\u0644\u0637\u0641\u0627"
    # "سلـــام" (tatweel U+0640) -> "سلام"
    assert comparison_key("\u0633\u0644\u0640\u0640\u0640\u0627\u0645") == "\u0633\u0644\u0627\u0645"
    # "مُحَمَّد" (damma, fatha, shadda) -> "محمد"
    assert comparison_key("\u0645\u064f\u062d\u064e\u0645\u0651\u064e\u062f") == "\u0645\u062d\u0645\u062f"


def test_key_collapses_whitespace_and_casefolds() -> None:
    assert comparison_key("  Hello\t\nTHERE\u00a0 \u202ffriend ") == "hello there friend"


def test_key_applies_nfkc() -> None:
    # Arabic presentation form of kaf (U+FED9) -> kaf -> Persian keheh; full-width digits -> Latin
    assert comparison_key("\ufed9") == "\u06a9"
    assert comparison_key("\uff11\uff12") == "12"


def test_key_keeps_punctuation_and_hamza() -> None:
    # Rule 3: not in the key.
    assert comparison_key("why!!!") == "why!!!"
    assert comparison_key("why!!!") != comparison_key("why!")
    # "تأیید" (alef with hamza U+0623) stays different from "تایید"
    assert comparison_key("\u062a\u0623\u06cc\u06cc\u062f") != comparison_key("\u062a\u0627\u06cc\u06cc\u062f")


def test_key_of_empty_or_invisible_only_text_is_empty() -> None:
    assert comparison_key("") == ""
    assert comparison_key(" \u200c\u200f\t") == ""
