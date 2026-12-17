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
