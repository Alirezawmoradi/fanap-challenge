"""Text normalization shared by ingest, orders and dedup (spec 02, decision 10)."""
from __future__ import annotations

import unicodedata

# Persian (U+06F0-06F9) and Arabic-Indic (U+0660-0669) digits -> Latin.
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# Zero-width and direction marks that customers' keyboards and copy-paste leave behind.
_INVISIBLE = dict.fromkeys(
    map(
        ord,
        "\u200b\u200c\u200d\u200e\u200f"  # ZWSP, ZWNJ, ZWJ, LRM, RLM
        "\u202a\u202b\u202c\u202d\u202e"  # bidi embeddings/overrides
        "\u2066\u2067\u2068\u2069"  # bidi isolates
        "\ufeff\u00ad",  # BOM, soft hyphen
    ),
    None,
)
_SPACES = {ord("\u00a0"): " ", ord("\u202f"): " "}  # NBSP, narrow NBSP


def to_latin_digits(text: str) -> str:
    return text.translate(_DIGITS)


def strip_invisible(text: str) -> str:
    """Remove invisible characters, turn non-breaking spaces into spaces, trim the ends."""
    return text.translate(_INVISIBLE).translate(_SPACES).strip()


# Spec 03, rule 1.3: Arabic -> Persian letters (U+0643 kaf -> U+06A9 keheh,
# U+064A yeh and U+0649 alef maksura -> U+06CC farsi yeh).
_ARABIC_TO_PERSIAN = str.maketrans("\u0643\u064a\u0649", "\u06a9\u06cc\u06cc")
# Spec 03, rule 1.4: Arabic diacritics U+064B-U+0652 and tatweel U+0640.
_DIACRITICS = dict.fromkeys([*range(0x064B, 0x0653), 0x0640], None)


def comparison_key(text: str) -> str:
    """Canonical form of a text for *comparison only* (spec 03, rules 1-3).

    Never use the result for display: it removes ZWNJ, which is part of correct
    Persian spelling, and folds letters and digits.
    """
    text = unicodedata.normalize("NFKC", text or "")
    text = text.translate(_INVISIBLE).translate(_SPACES)
    text = text.translate(_ARABIC_TO_PERSIAN).translate(_DIACRITICS)
    text = to_latin_digits(text)
    return " ".join(text.split()).casefold()
