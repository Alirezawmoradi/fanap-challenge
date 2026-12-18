"""Category classification: LLM when configured, keyword rules otherwise."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd

from .config import Settings
from .llm import LLMClient
from .llm_cache import LLMCache, cache_key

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


@dataclass(frozen=True)
class RowResult:
    """One row's classification. severity is the LLM's opinion (None on the rules path)."""
    category: str
    severity: str | None
    source: str  # "llm" | "cache" | "seed" | "rules" (spec 05, decision 20)


# Spec 05, decision 11: no dashboard batch starts with less than this left of the budget. About
# twice the measured 6.7 s per batch of 30 (decision 15); a later request would almost surely
# time out and still cost one of the 50 daily requests.
MIN_SECONDS_FOR_A_BATCH = 15.0

_REASONS = {
    "rate_limited": "the LLM provider's rate limit was reached",
    "auth": "the LLM provider rejected the API key",
    "error": "the LLM request failed",
    "invalid_output": "the LLM answer was not valid",
    "budget": "the time budget for LLM calls ran out",
}


def _fallback_warning(reason: str, ids: list[str]) -> dict[str, Any]:
    return {
        "code": "llm_fallback",
        "reason": reason,
        "message": f"{len(ids)} message(s) classified by keyword rules: {_REASONS[reason]}",
        "message_ids": ids,
    }


def classify_rows(
    df: pd.DataFrame,
    settings: Settings,
    budget_seconds: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[RowResult], list[dict[str, Any]]]:
    """Category and LLM severity per row of ``df``, in row order, plus warnings (spec 05).

    Order: runtime cache -> seed -> LLM -> keyword rules. Rows are keyed by content, so texts that
    share a key are sent once. Batches of LLM_BATCH_SIZE; the cache is saved after each batch. A 429
    or 401/403 stops the run; any other failure falls back for that batch only. ``budget_seconds``
    (dashboard only; the CLI passes None and the clock is never read) shortens each request's
    timeout, and no batch starts with less than MIN_SECONDS_FOR_A_BATCH left.
    """
    ids = [str(m) for m in df["message_id"]]
    subjects = ["" if pd.isna(x) else str(x) for x in df["subject"]]
    bodies = ["" if pd.isna(x) else str(x) for x in df["body"]]
    results: list[RowResult | None] = [None] * len(ids)

    cache = LLMCache(settings.llm_cache_path, settings.llm_seed_path)
    pending: dict[str, list[int]] = {}  # key -> row positions, in first-seen order
    for pos, (subject, body) in enumerate(zip(subjects, bodies)):
        key = cache_key(subject, body)
        hit = cache.get(key)
        if hit is not None:
            classification, source = hit
            results[pos] = RowResult(classification.category, classification.severity, source)
        else:
            pending.setdefault(key, []).append(pos)

    fallback: dict[str, list[int]] = {}  # reason -> row positions, reasons in first-seen order
    if pending and settings.llm_base_url:
        client = LLMClient(settings)
        groups = list(pending.items())
        started = clock() if budget_seconds is not None else 0.0
        stopped: str | None = None
        for first in range(0, len(groups), settings.llm_batch_size):
            chunk = groups[first:first + settings.llm_batch_size]
            positions = [p for _, ps in chunk for p in ps]
            timeout = None
            if stopped is None and budget_seconds is not None:
                left = budget_seconds - (clock() - started)
                if left < MIN_SECONDS_FOR_A_BATCH:
                    stopped = "budget"
                timeout = left
            if stopped is not None:
                fallback.setdefault(stopped, []).extend(positions)
                continue
            outcome = client.classify_batch([(subjects[ps[0]], bodies[ps[0]]) for _, ps in chunk], timeout=timeout)
            if outcome.failure is not None:
                fallback.setdefault(outcome.failure, []).extend(positions)
                if outcome.failure in ("rate_limited", "auth"):
                    stopped = outcome.failure
            else:
                for (key, ps), answer in zip(chunk, outcome.results):
                    if answer is None:
                        fallback.setdefault("invalid_output", []).extend(ps)
                        continue
                    cache.put(key, answer, settings.llm_model or "")
                    for p in ps:
                        results[p] = RowResult(answer.category, answer.severity, "llm")
            cache.save()

    final = [
        r if r is not None else RowResult(classify_keywords(subjects[i], bodies[i]), None, "rules")
        for i, r in enumerate(results)
    ]
    warnings = _distinct(cache.warnings) + [
        _fallback_warning(reason, [ids[p] for p in sorted(ps)]) for reason, ps in fallback.items()
    ]
    return final, warnings


def _distinct(warnings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One warning per code (a failed save after every batch says the same thing each time)."""
    seen: set[str] = set()
    return [w for w in warnings if not (w["code"] in seen or seen.add(w["code"]))]


def classify_messages(df: pd.DataFrame, settings: Settings) -> pd.Series:
    """Return a category per row of ``df`` (thin wrapper over ``classify_rows``)."""
    results, _ = classify_rows(df, settings)
    return pd.Series([r.category for r in results], index=df.index, dtype=object)
