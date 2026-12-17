"""Category classification: LLM when configured, keyword rules otherwise."""
from __future__ import annotations

import pandas as pd

from .config import Settings
from .llm import Classification, LLMClient, MessageToClassify

SEVERITIES: frozenset[str] = frozenset({"low", "medium", "high"})

KEYWORDS: dict[str, tuple[str, ...]] = {
    "refund": (
        "refund", "money back", "bargasht", "pas bedid",
        "مرجوع", "بازگشت وجه", "برگشت پول", "پول برنگشته", "استرداد", "عودت",
    ),
    "payment": (
        "payment", "paid", "charged", "card", "wallet", "invoice", "factor", "pardakht",
        "پرداخت", "برداشت", "کارت", "کیف پول", "فاکتور", "تراکنش", "درگاه",
    ),
    "delivery": (
        "delivery", "deliver", "arrive", "arrived", "shipping", "courier", "tracking", "package", "parcel",
        "tahvil", "ersal", "post",
        "ارسال", "تحویل", "مرسوله", "پیک", "بسته", "پست", "کد رهگیری",
    ),
    "product_quality": (
        "broken", "damaged", "defective", "quality", "fake", "not working", "wrong item",
        "different item", "manual", "install", "colour", "color", "kharab", "rang", "taviz",
        "خراب", "شکسته", "کیفیت", "معیوب", "تقلبی", "کار نمی", "رنگ", "لک", "راهنما",
        "نصب", "مشخصات", "تعویض", "بو ",
    ),
    "account": (
        "account", "password", "login", "log in", "sign in", "otp", "hesab", "ramz",
        "حساب", "رمز", "ورود", "پسورد", "کد تایید", "شماره موبایل",
    ),
}

CATEGORY_ORDER: tuple[str, ...] = ("refund", "payment", "account", "product_quality", "delivery")


def classify_keywords(subject: str, body: str) -> str:
    text = f"{subject} {body}".lower()
    for category in CATEGORY_ORDER:
        if any(word in text for word in KEYWORDS[category]):
            return category
    return "other"


def _valid_severity(value: str | None) -> str | None:
    """The LLM's severity if it is one of low/medium/high, else None (the rules decide)."""
    value = (value or "").strip().lower()
    return value if value in SEVERITIES else None


def classify_rows(df: pd.DataFrame, settings: Settings) -> list[Classification]:
    """Category and optional LLM severity per row of ``df``, in row order (spec 04, decision 7).

    The keyword path has no severity (``None``): high severity then comes from severity.py alone.
    """
    if not settings.llm_base_url:
        return [
            Classification(category=classify_keywords(s, b), severity=None)
            for s, b in zip(df["subject"], df["body"])
        ]

    client = LLMClient(settings)
    batch = [
        MessageToClassify(message_id=m, subject=s, body=b)
        for m, s, b in zip(df["message_id"], df["subject"], df["body"])
    ]
    # Still keyed by message_id and one request per message: the classification spec rewrites
    # this (batching, JSON validation, row-position keys; spec 03 open point 3).
    results = client.classify(batch)
    return [
        Classification(category=results[m].category, severity=_valid_severity(results[m].severity))
        if m in results
        else Classification(category="other", severity=None)
        for m in df["message_id"]
    ]


def classify_messages(df: pd.DataFrame, settings: Settings) -> pd.Series:
    """Return a category per row of ``df`` (thin wrapper over ``classify_rows``)."""
    return pd.Series([c.category for c in classify_rows(df, settings)], index=df.index, dtype=object)
