"""High severity from what the customer wrote (spec: specs/04-severity-urgency.md).

`severity_hint` is never read here: per message it is wrong in both directions, and its noise
follows tone (polite -> low, shouting -> high). These rules decide from content only; the LLM
can add a "high" on top (rules OR LLM), never take one away.

Patterns run on `normalize.comparison_key` text: NFKC, invisible characters (incl. ZWNJ)
removed, Arabic ي/ك -> Persian ی/ک, diacritics removed, Latin digits, casefolded. So they are
written without ZWNJ (`تحویلشده`, `ندادهام`), with Persian letters and in lower case.

Groups (decisions 1-2; the labels per template are in specs/04-severity-labels.md):
  A1 double / unauthorised charge, A2 account takeover, A3 delivered but not received,
  A4 dangerous product, B1 money taken but no order, B2 parcel lost, B3 money taken in excess,
  B4 refund late AND large / partial / weeks / approved-but-unpaid, B6 damaged delivery and the
  courier left without a receipt.
Deliberately not high: tone alone (`!!!`, URGENT, فوری), wallet top-up missing (B5), a routine
late refund, a higher price only shown at checkout. These have no pattern here.

Known limitation (decision 9): the phrases come from these exports, so they fit this data and
may miss new wording; the LLM is the path for generalizing.
"""
from __future__ import annotations

import re

from .normalize import comparison_key

# A short window inside one sentence of one field: it can't cross a sentence end or the " || "
# between subject and body, so a parcel word in the subject can't reach a "lost" in the body.
_NEAR = r"[^.!?؟|]{0,60}"
_ACCOUNT = r"(\b(account|hesab)|حساب)"
_PARCEL = r"(بسته|مرسوله|پست|\bbaste\b|\bparcel)"
_LOST = r"(گم شده|\bgom shode\b)"
_HACK = r"(\bhack|هک)"

_GROUPS: dict[str, tuple[str, ...]] = {
    "A1_double_or_unauthorised_charge": (
        r"\b(charged|deducted|debited)\b[^.!?]{0,40}\btwice\b",
        r"\bdouble (charge|payment)\b",
        r"دو ?بار[^.!؟]{0,30}(برداشت|کسر|کم) شد",
        r"\bdo ?bar az (hesab|kart)",
        r"تراکنش تکراری",
        r"\bdid not authori[sz]e\b",
        r"\bunauthori[sz]ed (charge|transaction|payment)",
        r"transaction on my card[^.]{0,60}\bdid not make\b",
        r"انجام ندادهام|انجام نداده ام",
        r"برداشت غیرمجاز",
    ),
    "A2_account_takeover": (
        r"\bsomeone (accessed|logged into|got into)\b",
        r"\bcompromised\b",
        # "hack" alone is not a takeover ("a hack to get free shipping"): it needs an account word
        _ACCOUNT + _NEAR + _HACK,
        _HACK + _NEAR + _ACCOUNT,
        r"\b(unfamiliar|unknown) device\b",
        r"\blogin i did not make\b",
        r"دستگاه ناشناس",
        r"کسی وارد حساب",
        r"شخص دیگری[^.]{0,30}حساب",
        r"بدون اطلاع من (عوض|تغییر)",
        r"لینک مشکوک",
    ),
    "A3_delivered_not_received": (
        r"\b(marked|shows|showing|listed) as delivered\b",
        r"\bstatus (shode |is |says )?delivered\b",
        r"تحویل ?شده (ثبت|نشان)",
    ),
    "A4_dangerous_product": (
        r"\bdangerous\b",
        r"\bfire hazard\b",
        r"\bspark(s|ed|ing)?\b",
        r"\b(swell|swelled|swollen)\b",
        r"\bkhatarnak",
        r"خطرناک",
        r"جرقه",
        r"دود کرد",
        r"بوی سوختگی",
        r"آتش ?سوزی",
        r"باد کرده",
        r"\bbad karde\b",
    ),
    "B1_money_taken_no_order": (
        r"\bno order (appears|and no confirmation|was (placed|registered))",
        r"(left|taken from) my (account|card)[^.]{0,40}\bno order\b",
        r"سفارشی (در پنل )?ثبت نشده",
        r"سفارشم ثبت نشد",
    ),
    "B2_parcel_lost": (
        r"\b(declared|marked|reported) lost\b",
        # "lost" alone is not a lost parcel ("رمزم گم شده", a lost discount code): it needs a parcel word
        _PARCEL + _NEAR + _LOST,
        _LOST + _NEAR + _PARCEL,
        r"مفقود",
        r"بسته ثبت نشده",
    ),
    "B3_money_taken_in_excess": (
        r"اضافه ?تر از (حسابم|کارتم)",
        r"\b(charged|deducted) (more|extra) than\b",
    ),
    "B4_refund_late_large_or_partial": (
        r"\bnot been refunded after weeks\b",
        r"\bonly part of it back\b",
        r"\brefund the rest\b",
        r"بخشی برگشته",
        r"هنوز برنگشته",
        r"هنوز عودت",
        r"هنوز به حسابم واریز نشده",
        r"قرار بود برگرد[^!؟]{0,40}هنوز خبری نیست",
        r"\bbayad bargarde ama hichi nashode\b",
        r"کارمزد ارسال رو هم کم",
    ),
    "B6_damaged_delivery_courier_left": (
        r"بدون گرفتن رسید",
    ),
}

_COMPILED = {group: tuple(re.compile(p) for p in patterns) for group, patterns in _GROUPS.items()}


def matched_groups(subject: str | None, body: str | None) -> list[str]:
    """The high-severity groups whose phrases appear in the message (empty = not high)."""
    text = comparison_key(f"{subject or ''} || {body or ''}")
    return [group for group, patterns in _COMPILED.items() if any(p.search(text) for p in patterns)]


def is_high_by_rules(subject: str | None, body: str | None) -> bool:
    return bool(matched_groups(subject, body))


def is_high_severity(subject: str | None, body: str | None, llm_severity: str | None = None) -> bool:
    """Rules OR LLM (decision 6): either saying high is enough, because a missed urgent message
    costs more than a false alarm. Only the exact value "high" raises; the LLM can't lower."""
    return llm_severity == "high" or is_high_by_rules(subject, body)
