# Spec 03: dedup (resends) and order references

Status: approved.

## Goal
Count each customer resend once, pointing it at the earliest original, and read every order ID (Latin, Persian or Arabic-Indic digits, in the `order_ref` field or only in the body) as `BZ-<Latin digits>`. Both reuse `normalize.py` (spec 02, decision 10).

## Findings this spec fixes
- Audit finding 7: `dedup.py` normalization misses Arabic→Persian letters, Persian/Arabic digits, ZWNJ and invisible characters.
- Audit finding 8: `orders.py` regex `[0-9]` misses Persian/Arabic digits, and the result isn't normalized to Latin. Today's code returns a wrong or missing `order_ref` on **85 sample / 45 eval** rows.

## Data facts (profiled from both exports, after spec 02 ingest)
Duplicates found (same customer), adding one normalization step at a time:

| step | sample (652 msgs) | eval (332 msgs) |
|---|---|---|
| raw body | 15 | 6 |
| + NFC, whitespace collapse, lower-case (starter code) | 20 | 10 |
| + Arabic→Persian letters | 44 | 22 |
| + remove ZWNJ and other invisible characters | 50 | 26 |
| + Persian/Arabic-Indic digits → Latin | **57** | **27** |
| + NFKC | 57 | 27 |

- **The audit's 50 / 22 is replaced by the measured 57 / 27.** The audit replaced ZWNJ with a space instead of removing it; that exact key (ZWNJ→space + digits) reproduces 50 / 22. But ZWNJ also appears *inside* words in resends (`ما‌نتو` vs `مانتو`, `نمی‌اد` vs `نمیاد`), where a space splits the word and the pair no longer matches. Removing ZWNJ finds 7 more sample pairs and 5 more eval pairs (ZWNJ→space + digits gives eval 22; removal + digits gives 27).
- Digit-only differences are real resends: `BZ-508017` vs `BZ-۵۰۸۰۱۷`, `249,000` vs `۲۴۹,۰۰۰` in otherwise identical text (7 sample, 1 eval).
- With the full key, no two messages of the same customer remain > 80 % similar without matching: diacritics (tanwin), hamza forms and punctuation never decide a pair.
- Groups: sample 51 × 2 and 3 × 3, eval 27 × 2. Largest gap inside a group: 7 h 57 min.
- Inside a group, subject, channel, `order_ref` field and `severity_hint` are always equal. No ties on `received_at`, no NaT.
- The original is *later in the file* than its resend in 35 sample / 15 eval groups, so the earliest-by-time rule matters.
- Answered pattern (original, resends): answered/unanswered 26 / 15, none answered 13 / 10, all answered 12 / 2; "resend answered, original not" never occurs.
- Same body from different customers: 32 / 14 bodies (must stay separate). No duplicate `message_id`.
- Order IDs: always upper-case `BZ-` with an ASCII hyphen and 5–6 digits, digit script Latin, Persian or Arabic-Indic, never mixed in one ID. Field present 362 / 190 (Persian/Arabic digits in 69 / 40 of them). ID only in the body: 76 / 18. Field and body both present: 199 / 95, never conflicting. No row with two different IDs, no ID in a subject, no bare digit runs without `BZ-`.

## In scope
- `backend/app/normalize.py`: a comparison-key function for text.
- `backend/app/dedup.py`: use that key; grouping rules below. `normalize_body` stays as a thin wrapper.
- `backend/app/orders.py`: new pattern and Latin normalization.
- `backend/app/analysis.py`: map categories from originals to duplicates by row position, not by `message_id` (open point from spec 02).

## Rules and decisions (with your answers)
1. **Dedup key for the body**, in this order *(Q1: yes)*:
   1. Unicode NFKC.
   2. Remove invisible characters anywhere in the text: ZWNJ U+200C, ZWJ U+200D, ZWSP U+200B, LRM/RLM U+200E/F, bidi embeddings/isolates U+202A–202E and U+2066–2069, BOM U+FEFF, soft hyphen U+00AD. NBSP and narrow NBSP become spaces.
   3. **Arabic → Persian letters** (direction stated in code points, because RTL rendering can flip it visually):
      - U+0643 ARABIC LETTER KAF `ك` → U+06A9 KEHEH `ک`
      - U+064A ARABIC LETTER YEH `ي` → U+06CC FARSI YEH `ی`
      - U+0649 ALEF MAKSURA `ى` → U+06CC FARSI YEH `ی`
   4. Remove Arabic diacritics U+064B–U+0652 (tanwin, harakat, shadda, sukun) and tatweel U+0640. *(Q3: yes)*
   5. Persian `۰-۹` (U+06F0–06F9) and Arabic-Indic `٠-٩` (U+0660–0669) digits → Latin.
   6. Collapse every whitespace run to one space, trim, `casefold()`.
2. **ZWNJ is removed, not turned into a space.** `می‌خوام` and `می خوام` are *not* the same key. *(Q2: no; the audit's ZWNJ→space key undercounted, see data facts.)*
3. **Not in the key:** punctuation (`!!!` vs `!`), hamza forms (`أ` vs `ا`), and the subject. Only the body is compared. *(Q4: yes)*
4. **Customer ID** goes through strip + invisible removal + digit normalization before comparison. *(Q5: yes)*
5. **The key is for comparison only, never for display.** Subject, body and drafts shown to Sara keep their original characters (ZWNJ is correct Persian spelling). The key function lives in `normalize.py`, with a docstring saying so. *(Q6: yes; carried over from spec 02 review.)*
6. **No time window.** A resend weeks later is still a resend. *(Q7: yes)*
7. **Chains point at the earliest original.** In a group of 3+, every resend's `duplicate_of` is the earliest message, never the previous resend. *(Q8: yes)*
8. **Original = earliest `received_at`; ties keep file order.** A message with unknown `received_at` (NaT) joins its group but is never the original, unless every member is NaT, then file order decides. *(Q9: accepted)*
9. **Empty body or empty customer ID → never a duplicate** (and never anyone's original), because "same customer, same text" can't be established. *(Q10: yes)*
10. **Categories are copied to duplicates by row position**, so two rows sharing a `message_id` can't overwrite each other's category. `duplicate_of` still holds the original's `message_id` (spec 02 already warns on duplicate ids). *(Q11: fix now)*
11. **Order ID pattern** *(Q13–15: defaults)*:
    - `BZ` case-insensitive, not directly preceded by a Latin letter or digit (`XBZ-1` doesn't match).
    - Then a hyphen: ASCII `-` or a Unicode dash (U+2010 ‐, U+2011 ‑, U+2013 –, U+2014 —, U+2212 −). Invisible characters around the hyphen are tolerated.
    - Then one or more digits from an explicit class `[0-9۰-۹٠-٩]` (not `\d`, which also matches e.g. Devanagari), mixed scripts allowed, taken as a whole run, no length limit.
    - No hyphen (`BZ48219`), a space instead of the hyphen (`BZ 48219`) or a space after the hyphen (`BZ- 48219`) → not an order ID. No spaces anywhere inside the ID. *(Added after test review: `BZ- 48219` is explicitly rejected.)*
    - Output: `BZ-` + Latin digits, e.g. `BZ-۴۸۲۱۹` → `BZ-48219`.
12. **Field vs. body** *(Q16: default)*: the `order_ref` field wins; if it is empty or has no valid ID, scan the body; if the body has several IDs, take the first. A field/body conflict is not warned about.
13. **Tests** *(Q17: default)*: unit tests on synthetic strings (one per variant), regression tests on real pairs copied inline from the exports, and the 57 / 27 counts recorded here as a measured check (not a test that reads `data/`).

## Edge cases (each one is a test)
Dedup key / grouping:
- Arabic `ي`/`ك`/`ى` vs Persian `ی`/`ک` → same key; the reverse spelling also matches (both map to Persian).
- ZWNJ inside a word, ZWNJ at the end, trailing LRM/RLM/BOM → same key.
- `می‌خوام` vs `می خوام` → different keys (rule 2).
- Persian and Arabic-Indic digits vs Latin digits in the body → same key.
- Tanwin/tatweel (`لطفاً` vs `لطفا`) → same key.
- Extra spaces, tabs, newlines, NBSP, upper/lower case → same key.
- Punctuation difference (`!!!` vs `!`) → different keys.
- Same text, different customers → not duplicates.
- Customer ID with surrounding invisible characters → same customer.
- Resend earlier in the file than the original → `duplicate_of` = the earlier-by-time message.
- Group of 3 → both resends point at the earliest.
- Tie on `received_at` → file order.
- NaT member → never the original; all-NaT group → file order.
- Two rows with empty body from the same customer → neither is a duplicate. Same for empty customer ID.
- Two rows with the same `message_id` and different categories → each keeps its own category (analysis level).
- Real pairs: `M755fc126`/`M9d77a127` (digits + spaces), `Mc680e327`/`M8272d116` (mid-word ZWNJ + digits), `M12204337`/`M5fb5cc40` (eval, digits + ZWNJ).
- The returned key keeps no ZWNJ, but the body in the report keeps its original characters.

Order IDs:
- `BZ-۴۸۲۱۹` and `BZ-٤٨٢١٩` in the field → `BZ-48219`.
- ID only in the body, Persian digits → Latin.
- Mixed scripts `BZ-۴8٢19` → `BZ-48219`.
- `bz-77310` → `BZ-77310` (existing test).
- Unicode dash `BZ–48219`, invisible character `BZ-\u200c48219` → `BZ-48219`.
- `BZ48219`, `BZ 48219`, `BZ- 48219`, `XBZ-48219`, `2BZ-48219`, bare `48219`, `BZ-`, Devanagari digits → `None`.
- Field with invalid content (e.g. `BZ-`) → falls back to body.
- Body with two IDs → first one.
- Field and body disagree → field wins.

## Out of scope
- Fuzzy / similarity-based dedup (no near-misses in the data).
- Using the subject, channel or a time window in the key.
- Urgency changes (see open point 1).
- Changing how text is displayed.

## Known limitations
- **No time window means short generic messages merge across days.** If the same customer sends the same short text on different days (e.g. `ممنون` twice, a week apart), the second one becomes a duplicate of the first. Accepted: the brief defines a resend as same customer + same text, and such messages carry no issue to triage, so merging them loses nothing Sara needs.

## Open points
1. **For the urgency spec: a resend that was answered while its original was not.** The attention list only holds originals (non-duplicates). If Sara replies to the *resend* and not the original, the original still looks unanswered and stays in the attention list, and may count as overdue in `urgent-count`, even though the customer got an answer. The data never has this case (the pattern "resend answered, original not" occurs 0 times in either export), but it is plausible. Proposal to decide there: treat a group as answered at the earliest `answered_at` of any of its members (only if that time is ≤ `now`). *(Q12: carried to the urgency spec, not built here.)*
2. Carried over from spec 02: resends with `answered_at < received_at` (they carry the original's answer time) must be treated as answered by the urgency spec.
3. **For the classification spec: the LLM path also keys results by `message_id`.** `classify.classify_messages` maps the LLM's answers back to rows with `results[message_id]`, so two rows sharing an id would get the same category there, before `analysis.py` sees them. Rule 10 fixes only the copy from originals to duplicates in `analysis.py`; the classification spec must key LLM batches by row position (or a per-row token) too. Not in today's data (no duplicate ids). *(Found while writing the rule 10 test.)*

## Acceptance
- All edge-case tests above pass; existing tests still pass.
- `python -m app.cli analyze` on the sample gives 57 duplicates (652 − 57 = 595 unique) and on the eval gives 27 (305 unique), measured and shown with the command output.
- Every non-null `order_ref` in both outputs matches `^BZ-[0-9]+$`; every row with an ID in the field or body gets one: 438 sample (362 field + 76 body-only), 208 eval (190 + 18); the rest are `null`.
- CLI output keys and format unchanged.
- NOTES.md: findings 7 and 8 (what, how found, fix), and the audit's undercount (50 / 22 → 57 / 27, ZWNJ→space).
