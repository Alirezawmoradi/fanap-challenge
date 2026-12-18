from __future__ import annotations

import pytest

from app.orders import extract_order_ref


def test_order_ref_from_field() -> None:
    assert extract_order_ref("BZ-48219", "") == "BZ-48219"


def test_order_ref_from_body_when_field_empty() -> None:
    assert extract_order_ref("", "my order bz-77310 is late") == "BZ-77310"
    assert extract_order_ref("", "no order mentioned") is None


# --- Spec 03, rules 11-12 ---

@pytest.mark.parametrize(
    "field",
    [
        "BZ-\u06f4\u06f8\u06f2\u06f1\u06f9",  # Persian  ۴۸۲۱۹
        "BZ-\u0664\u0668\u0662\u0661\u0669",  # Arabic-Indic  ٤٨٢١٩
        "BZ-\u06f48\u066219",  # mixed scripts  ۴8٢19
    ],
)
def test_field_with_persian_or_arabic_digits_becomes_latin(field: str) -> None:
    assert extract_order_ref(field, "") == "BZ-48219"


def test_body_only_with_persian_digits_becomes_latin() -> None:
    # "سفارش BZ-۵۰۸۰۱۷ نرسیده"
    body = "\u0633\u0641\u0627\u0631\u0634 BZ-\u06f5\u06f0\u06f8\u06f0\u06f1\u06f7 \u0646\u0631\u0633\u06cc\u062f\u0647"
    assert extract_order_ref("", body) == "BZ-508017"


def test_persian_letter_right_before_bz_is_allowed() -> None:
    # "سفارشBZ-123": the boundary rule only forbids a Latin letter or digit before BZ
    assert extract_order_ref("", "\u0633\u0641\u0627\u0631\u0634BZ-123") == "BZ-123"


@pytest.mark.parametrize("dash", ["\u2010", "\u2011", "\u2013", "\u2014", "\u2212"])
def test_unicode_dashes_are_accepted(dash: str) -> None:
    assert extract_order_ref("", f"order BZ{dash}48219 late") == "BZ-48219"


@pytest.mark.parametrize(
    "text",
    [
        "BZ-\u200c48219",  # ZWNJ after the hyphen
        "BZ\u200f-48219",  # RLM before the hyphen
        "\u200eBZ-48219\u200e",  # LRM around the ID
    ],
)
def test_invisible_characters_around_the_hyphen_are_tolerated(text: str) -> None:
    assert extract_order_ref("", text) == "BZ-48219"


@pytest.mark.parametrize(
    "text",
    [
        "BZ48219",  # no hyphen
        "BZ 48219",  # space instead of hyphen
        "BZ- 48219",  # space after hyphen
        "XBZ-48219",  # Latin letter before BZ
        "2BZ-48219",  # digit before BZ
        "48219",  # bare digits
        "BZ-",  # no digits
        "BZ-\u096a\u096e\u0968\u0967\u096f",  # Devanagari digits are not accepted
    ],
)
def test_not_an_order_id(text: str) -> None:
    assert extract_order_ref(text, "") is None
    assert extract_order_ref("", text) is None


def test_digit_run_is_taken_whole_and_stops_at_non_digit() -> None:
    assert extract_order_ref("", "BZ-4821934567 please") == "BZ-4821934567"
    assert extract_order_ref("", "BZ-48219abc") == "BZ-48219"


def test_invalid_field_falls_back_to_body() -> None:
    assert extract_order_ref("BZ-", "order BZ-77310 is late") == "BZ-77310"
    assert extract_order_ref("\u06f4\u06f8\u06f2\u06f1\u06f9", "order BZ-77310 is late") == "BZ-77310"


def test_body_with_two_ids_takes_the_first() -> None:
    assert extract_order_ref("", "BZ-111 and also BZ-222") == "BZ-111"


def test_field_wins_over_body() -> None:
    assert extract_order_ref("BZ-111", "my order BZ-222") == "BZ-111"


# --- Spec 06, decision 1: every order ID in a text (the IDs a draft may repeat) ---

def test_find_order_refs_returns_every_id_normalized_in_order_without_repeats() -> None:
    from app.orders import find_order_refs

    text = "سفارش BZ-۸۴۷۰۹۲ و BZ-12، و دوباره BZ-847092"
    assert find_order_refs(text) == ["BZ-847092", "BZ-12"]


@pytest.mark.parametrize("text", [None, "", "no order here", "XBZ-1", "BZ 123"])
def test_find_order_refs_empty(text) -> None:
    from app.orders import find_order_refs

    assert find_order_refs(text) == []
