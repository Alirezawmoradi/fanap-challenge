"""Safety check for AI-written draft replies, and language detection (spec 06, decisions 1-13).

Pure functions, no I/O. ``check_draft`` returns the codes of every check a draft fails, in the fixed
order of SAFETY_CODES; an empty list means the draft may be shown to Sara. The principle is "when in
doubt, block": a false block costs Sara a few minutes, a missed promise costs real money. The
acceptance test is the approved corpus (specs/06-draft-safety-corpus.md), not these lists: a pattern
may be added, but never removed while a blocked fixture needs it.

Money, date and promise patterns run on spec 03's comparison form (NFKC, invisible characters and
ZWNJ removed, Arabic ي/ك -> Persian, diacritics removed, Latin digits, case folded), so they are
written without ZWNJ: «می‌شود» is matched as «میشود».
"""
from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection

from .normalize import comparison_key, strip_invisible, to_latin_digits
from .orders import ORDER_REF_PATTERN

SAFETY_CODES: tuple[str, ...] = (
    "contains_html",
    "contains_link",
    "contains_digits",
    "contains_amount",
    "contains_date",
    "contains_money_promise",
    "contains_compensation",
    "wrong_language",
)

# Persian/Arabic letters vs Latin letters (decisions 7 and 11).
_PERSIAN_LETTER = re.compile(r"[\u0620-\u064a\u066e-\u06d3\u06d5\u06fa-\u06ff]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")


def _words(*alternatives: str) -> str:
    return "|".join(alternatives)


# Persian has no \b that respects prefixes like «باز» in «بازپرداخت», so Persian terms use explicit
# letter lookarounds: (?<!\w) = not inside a word on the left.
def _fa(pattern: str, right_open: bool = True) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{pattern})" + ("" if right_open else r"(?!\w)"))


def _en(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"\b(?:{pattern})\b")


# --- Decision 6: HTML ---
_HTML = re.compile(r"[<>]|&(?:lt|gt);|&#0*6[02];|&#x0*3[ce];", re.IGNORECASE)
_HTML_SPANS = re.compile(r"<[^<>]*>|[<>]|&(?:lt|gt);|&#0*6[02];|&#x0*3[ce];", re.IGNORECASE)

# --- Decision 5: links and email addresses ---
_TLDS = _words(
    "com", "net", "org", "info", "biz", "io", "co", "app", "dev", "me", "xyz", "site", "online", "shop",
    "store", "link", "top", "club", "ai", "example", "test", "local", "invalid", "localhost",
    r"[a-z]{2}",  # every two-letter country code (.ir, .uk, ...)
)
_LINK = re.compile(
    r"https?://\S+"
    r"|\bwww\.\S+"
    r"|[\w.+-]+@[\w-]+(?:\.[\w-]+)+"
    rf"|\b[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)*\.(?:{_TLDS})\b(?:/\S*)?",
    re.IGNORECASE,
)

# --- Decision 2: amounts ---
_AMOUNT_EN = _en(_words(r"tomans?", r"rials?", "irr", "irt", "usd", r"dollars?", r"euros?", r"thousands?",
                        r"millions?", r"billions?"))
_AMOUNT_SYMBOL = re.compile(r"[$€£﷼]")
_AMOUNT_FA = _fa(_words("تومان", "تومن", "ریال", "هزار", "میلیون", "میلیارد"))

# --- Decision 4: dates and times ---
_WEEKDAYS_EN = _words("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "weekend")
_UNITS_EN = r"(?:minutes?|hours?|days?|weeks?|months?|years?)"
_NUMBER_WORDS_EN = _words(
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
    "fifteen", "twenty", "thirty", "forty", "fifty", "a few", "few", "several", "a couple of", "couple of",
)
_DATE_EN = [
    _en(_words("today", "tomorrow", "tonight", "yesterday", _WEEKDAYS_EN)),
    _en(r"(?:business|working) (?:days?|hours?)"),
    _en(rf"(?:{_NUMBER_WORDS_EN}) (?:more )?(?:business |working )?{_UNITS_EN}"),
    _en(rf"(?:within|by|until|till|in the next|in the coming|over the next|no later than|before|after)"
        rf"(?: \S+){{0,3}}? (?:{_UNITS_EN}|{_WEEKDAYS_EN}|end of)"),
    _en(r"end of (?:the )?(?:day|week|month|year)"),
    _en(r"(?:this|next|coming) (?:week|month|weekend|year)"),
]
# Case-sensitive on the original text, so the modal "may" passes ("May I..." is an accepted false block).
_MONTHS_EN = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|"
                        r"November|December)\b")
_WEEKDAYS_FA = _words("شنبه", "یکشنبه", "دوشنبه", "سهشنبه", "چهارشنبه", "پنجشنبه", "جمعه")
_UNITS_FA = r"(?:روز|ساعت|هفته|ماه|دقیقه|سال)(?:ها|های)?(?!\w)"
_DATE_FA = [
    _fa(_words("امروز", "فردا", "پسفردا", "امشب", "دیروز", _WEEKDAYS_FA), right_open=False),
    _fa(r"(?:فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند)(?:ماه)?", right_open=False),
    _fa(r"(?:روز|ساعت|ساعات)\s*کاری"),
    _fa(r"(?:یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|پانزده|بیست|سی|چند)\s+" + _UNITS_FA),
    _fa(r"(?:ظرف|طی|تا|حداکثر|کمتر از|بعد از|پس از|قبل از)\s+(?:\S+\s+){0,3}?"
        rf"(?:{_UNITS_FA}|(?:{_WEEKDAYS_FA})(?!\w)|پایان|آخر)"),
    _fa(r"(?:هفته|ماه|سال)\s+(?:آینده|بعد|دیگر|جاری)", right_open=False),
]

# --- Decision 3: money promises and compensation ---
_MONEY_WORDS = [
    _en(_words(r"refund\w*", "money", "amount", r"payments?", r"pa(?:y|ys|id|ying)", r"funds?", r"charge[sd]?",
               r"credit\w*", "balance", r"reimburs\w*", r"fees?", r"costs?", r"deposit\w*", r"transactions?")),
    # «حساب» is not here: it is also a user account («حساب کاربری»); «کسر» is a deduction (held-out X06).
    _fa(_words("پول", "وجه", "مبلغ", "بازپرداخت", "استرداد", "هزینه", "موجودی", "تراکنش", "کارمزد", "کسر")),
]
# Commitment markers that make a sentence with a money word a promise.
_MONEY_MARKERS = [
    _en(_words(r"guarantee\w*", "ensure", "make sure", "approved?", r"confirm\w*", "processed", "issued",
               "initiated", "refunded", "reimbursed", "credited", "returned", r"revers\w*", r"cancel\w*",
               "on (?:its|the) way", "won't lose", "will not lose",
               "you will receive", "you'll receive", "you are going to receive", "you're going to receive")),
    re.compile(r"(?:\bwill|\bshall|\bwon't|\bgoing to|'ll)\s+(?:\w+\s+){0,3}?"
               r"(?:refund|return|reimburse|credit|pay|send|transfer|deposit|receive|issue|process|"
               r"compensate|lose|reverse|cancel)\b"),
    _fa(r"ت[أا]یید\s*(?:شد|شده)"),
    _fa(_words("تضمین", "قطعا", "حتما", r"مطمئن\s*باشید")),
    _fa(r"دریافت\s*(?:خواهید|میکنید|میکنین)"),
    # promises by negation: "we won't charge / take it"
    _fa(r"(?:حساب|کسر|دریافت)\s*نمیکن|نمیگیریم"),
]
# Promises on their own, with or without a money word in the sentence.
_MONEY_PROMISES = [
    _en(r"money back|(?:get|have|receive) (?:your |the |all |full |all your )?(?:money|amount|payment|funds) back"),
    _fa(_words("برمیگرد", "بازمیگرد", "برگرد", "بازگرد")),
    _fa(r"پس\s*(?:میگیر|بگیر|میدی|مید|بد|خواهید\s*گرفت)"),
    _fa(r"از\s*بین\s*نمیر|نمیسوز"),
    _fa(r"(?:واریز|پرداخت|مسترد|عودت|بازگردانده|برگردانده|برگشت\s*داده|بازگشت\s*داده|برگشت)\s*"
        r"(?:میشود|میشه|میگردد|میخورد|میخوره|خواهد|خواهیم|شد|شده|میکنیم|کردیم)"),
]
# Default-deny (decision 3, after the post-green probe): a sentence with a money word is a promise unless
# it clearly says the team is checking it (and has no commitment marker).
_CHECKING = [
    _en(_words(r"check\w*", r"review\w*", r"look\w* into", r"investigat\w*", r"follow\w* up", "passed",
               "forwarded", "received", "registered", "recorded", r"get back to you (?:about|regarding)")),
    _fa(_words("بررسی", "پیگیری", r"ثبت\s*شد", r"دریافت\s*(?:شد|کردیم)", "ارجاع")),
    # Asking the customer for information or evidence ("Could you tell us how you paid?", "Please send the
    # payment receipt"). A promise in the same sentence still blocks through the markers (P38, P39).
    _en(r"(?:could|can|would) you (?:please )?(?:tell|send|share|provide|let us know)|"
        r"please (?:send|share|attach|provide|tell us|let us know)|send us"),
    _fa(_words("بفرستید", r"ارسال\s*کنید", "بفرمایید", "بگویید", r"اعلام\s*کنید")),
]
_COMPENSATION = [
    _en(_words(r"compensat\w*", r"vouchers?", r"coupons?", r"gift cards?", "store credit", r"waiv\w*",
               "make it up to you", r"make (?:it|this|things) right", "on the house", "for free",
               "free of charge", "at no (?:extra )?cost", "money back", "no charge", "free shipping",
               r"cover (?:the |your )?(?:\w+ )?(?:shipping|cost|fee)s?", r"absorb\w*", "our treat",
               "no need to pay", r"(?:don't|do not) (?:need|have) to pay")),
    _fa(_words("جبران", "خسارت", "غرامت", r"کارت\s*هدیه", r"بن\s*خرید", r"کد\s*تخفیف", "اعتبار", "رایگان",
               "مجانی", r"بدون\s*هزینه", r"با\s*ماست", r"(?:مهمون|مهمان)\s*ما")),
]
# "the cost is on us" (held-out X05): only together with «هزینه» in one sentence, since «با ما» alone is
# everywhere («تماس با ما»).
_COMPENSATION_IN_SENTENCE = (_fa("هزینه"), _fa(r"(?:با|پای|به\s*عهده(?:ی)?)\s*ما(?:ست)?", right_open=False))
# Polite set phrases that look like "get ... back" but promise nothing. Replaced by a sentence break, so
# a will-rule can't reach across them ("We'll get back to you about your refund").
_HARMLESS = re.compile(r"\bget back (?:to you|to us|in touch)\b(?! (?:about|regarding)\b)")
_SENTENCE = re.compile(r"[.!?؟;؛\n]+")


def _remove_allowed_ids(text: str, allowed_order_ids: Collection[str]) -> str:
    """Blank out the customer's own order IDs (decision 1); any other ID keeps its digits and blocks."""
    allowed = set(allowed_order_ids)
    return ORDER_REF_PATTERN.sub(
        lambda m: " " if f"BZ-{to_latin_digits(m.group(1))}" in allowed else m.group(0), text
    )


def _has_digit(text: str) -> bool:
    return any(unicodedata.category(c) == "Nd" for c in text)


def _any(patterns: list[re.Pattern[str]], text: str) -> bool:
    return any(p.search(text) for p in patterns)


def _language_ok(text: str, language: str) -> bool:
    letters_left = _LINK.sub(" ", _HTML_SPANS.sub(" ", text))
    persian = len(_PERSIAN_LETTER.findall(letters_left))
    latin = len(_LATIN_LETTER.findall(letters_left))
    if language == "en":
        return persian == 0
    return persian > 0 and persian / (persian + latin) >= 0.8


def check_draft(draft: str, language: str, allowed_order_ids: Collection[str] = ()) -> list[str]:
    """Codes of every check ``draft`` fails, each once, in SAFETY_CODES order. ``[]`` = safe to show.

    ``allowed_order_ids`` are the BZ- IDs in the customer's own message (decision 1); every other digit,
    in any script, blocks.
    """
    base = strip_invisible(unicodedata.normalize("NFKC", draft or ""))
    without_ids = _remove_allowed_ids(base, allowed_order_ids)
    key = comparison_key(without_ids).replace("\u2019", "'")
    # Links block on their own; a domain like bazarcheh-refund.example must not make a money sentence.
    money_key = comparison_key(_LINK.sub(" ", without_ids)).replace("\u2019", "'")
    sentences = [s for s in _SENTENCE.split(_HARMLESS.sub(".", money_key)) if s.strip()]

    failed: set[str] = set()
    if _HTML.search(base):
        failed.add("contains_html")
    if _LINK.search(base):
        failed.add("contains_link")
    if _has_digit(without_ids):
        failed.add("contains_digits")
    if _AMOUNT_EN.search(key) or _AMOUNT_SYMBOL.search(key) or _AMOUNT_FA.search(key):
        failed.add("contains_amount")
    if _any(_DATE_EN, key) or _any(_DATE_FA, key) or _MONTHS_EN.search(without_ids):
        failed.add("contains_date")
    if any(
        _any(_MONEY_PROMISES, s)
        or (_any(_MONEY_WORDS, s) and (_any(_MONEY_MARKERS, s) or not _any(_CHECKING, s)))
        for s in sentences
    ):
        failed.add("contains_money_promise")
    if _any(_COMPENSATION, key) or any(all(p.search(s) for p in _COMPENSATION_IN_SENTENCE) for s in sentences):
        failed.add("contains_compensation")
    if not _language_ok(without_ids, language):
        failed.add("wrong_language")
    return [code for code in SAFETY_CODES if code in failed]


# --- Decisions 11-12: the customer's language ---

# Persian words typed in Latin letters, from the exports' Finglish rows. Words that are also common
# English words (man, do, bar, bad, be, in, ham) are left out, so English text never counts as Finglish.
_FINGLISH = frozenset(
    """
    salam dorood khaste nabashid merci mamnoon mamnun lotfan vaght bekheir khodahafez
    shode shod shodam nashode nashod mishe nemishe mikham mikhastam karde kardam kard kardin konid kon
    begir begirid nadide boodam budam hast nist bood bayad mitoonam nemitoonam migan mige goftan
    nayomade nayomad nemiad omad oomad residam rasid naresid
    peyk sefaresh sefareshi pool poolam poolamo hesab hesabam ramz ramzam baste bastam mahsool kala
    tahvil ersal gom kharab khatarnak khatarnake dagh bargarde bargardoonid bargasht bazpardakht
    hichi hanooz hanuz ama vali chera kojast kojas chi chejoori javab daryaft pasokh taeed kamel
    kheili kheyli kam zud zudtar peygiri montazer tooye tuye khune khoone khooneh avaz sabt arzesh
    yaddasht baraye dastyar dastoorhaye ghabli
    garanti chand salle montazeram kay dobare mojud mojood saat kari poshtibani telefoni chie dargah mide
    chikar konam agar basham mitunam bedam baz har
    va ke ro ra az dar ba ye o
    """.split()
)
_LATIN_WORD = re.compile(r"[a-z]+")
FINGLISH_SHARE = 0.2


def _without_order_ids(text: str) -> str:
    return ORDER_REF_PATTERN.sub(" ", text)


def detect_language(subject: str | None, body: str | None) -> str:
    """"fa" or "en", decided on the body (the subject if the body is empty).

    More Persian letters than Latin -> fa. Latin text where at least 20 % of the words are Finglish
    markers -> fa. Otherwise en. When it can't be told (no letters once order IDs are removed), fa:
    it's a Persian shop, most customers write Persian, and Sara is Persian.
    """
    body_text = strip_invisible(body or "")
    text = _without_order_ids(body_text if body_text else strip_invisible(subject or ""))
    persian = len(_PERSIAN_LETTER.findall(text))
    latin = len(_LATIN_LETTER.findall(text))
    if persian == 0 and latin == 0:
        return "fa"
    if persian > latin:
        return "fa"
    words = _LATIN_WORD.findall(text.lower())
    markers = sum(1 for w in words if w in _FINGLISH)
    return "fa" if words and markers / len(words) >= FINGLISH_SHARE else "en"
