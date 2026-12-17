"""Text normalization shared by ingest, orders and dedup (spec 02, decision 10)."""
from __future__ import annotations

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
