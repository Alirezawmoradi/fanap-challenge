"""Order reference extraction (spec 03, rules 11-12)."""
from __future__ import annotations

import re

from .normalize import strip_invisible, to_latin_digits

# Explicit digit class: Latin, Persian, Arabic-Indic. Not \d, which matches every
# Unicode digit (e.g. Devanagari).
_DIGITS = "0-9\u06f0-\u06f9\u0660-\u0669"
# ASCII hyphen, U+2010 hyphen, U+2011 non-breaking hyphen, U+2013 en dash,
# U+2014 em dash, U+2212 minus.
_DASHES = "\\-\u2010\u2011\u2013\u2014\u2212"

ORDER_REF_PATTERN = re.compile(
    rf"(?<![A-Za-z0-9])BZ[{_DASHES}]([{_DIGITS}]+)", re.IGNORECASE
)


def find_order_ref(text: str | None) -> str | None:
    """Return the first ``BZ-<digits>`` reference in ``text`` as ``BZ-`` + Latin digits."""
    if not text:
        return None
    # Invisible characters are dropped first so they can't sit between BZ, the
    # hyphen and the digits. Spaces stay, so `BZ 1` and `BZ- 1` don't match.
    match = ORDER_REF_PATTERN.search(strip_invisible(text))
    if match is None:
        return None
    return f"BZ-{to_latin_digits(match.group(1))}"


def find_order_refs(text: str | None) -> list[str]:
    """Every ``BZ-<digits>`` reference in ``text``, as ``BZ-`` + Latin digits, first-seen order, no repeats.

    Spec 06, decision 1: these are the only order IDs a draft reply may repeat.
    """
    if not text:
        return []
    refs = (f"BZ-{to_latin_digits(m.group(1))}" for m in ORDER_REF_PATTERN.finditer(strip_invisible(text)))
    return list(dict.fromkeys(refs))


def extract_order_ref(order_ref: str | None, body: str | None) -> str | None:
    """Prefer the explicit ``order_ref`` field; fall back to scanning the body."""
    return find_order_ref(order_ref) or find_order_ref(body)
