# Spec 04: severity and urgency

Status: approved.

## Goal
Decide high severity from what the customer wrote, not from `severity_hint`, and decide urgency in exact business minutes with the brief's 2-hour SLA, inside and outside Docker. The API gets per-message fields so the attention list and the live countdown can be built from backend values only.

## Findings this spec fixes
- **Audit 1:** `docker-compose.yml` hard-codes `URGENT_SLA_BUSINESS_HOURS: "24"`, overriding `.env`. In Docker: 7 / 7 urgent (sample / eval) instead of 27 / 13 under today's hint rule.
- **Audit 5:** `urgency.py` trusts `severity_hint` ("reliable"). The data shows it is wrong in both directions (tables below).
- **Audit 10, severity part only:** `classify_messages` drops the LLM's `severity`. The rest of finding 10 (one request per message, fenced JSON → `other`, undelimited customer text, results keyed by `message_id`) belongs to the classification spec.
- **Found while profiling:** `config.py` crashes on an empty `URGENT_SLA_BUSINESS_HOURS` (`ValueError: could not convert string to float: ''`), which is possible outside Compose.

## Data facts (both exports, originals only: 595 sample + 305 eval)

### Method: using the hint to design rules, never at runtime
Per message, `severity_hint` is unreliable. Per template (the data is templated: 377 templates, see `04-severity-labels.md`), it looks like a **noisy copy of a true label**. So the hint's `high` rate in a group of messages is evidence about the group's true label, even though no single hint can be trusted. Each candidate group's rate was compared with two anchors: tier A (the brief's own examples) and the baseline (messages in no tier). A group whose rate is close to tier A counts as high; one close to the baseline doesn't. The hint is used **only here, to design the rules**. The code never reads it to decide severity.

### Result 1: tone drives the hint
**Polite** = the customer's request is phrased as thanks: the body contains one of the 8 request-as-thanks phrases in the data ("Thank you for checking with the courier", "I would be grateful if you could look into it", "I would appreciate an investigation", "I would appreciate your assistance", "Thank you for any help you can offer", "سپاس از پیگیری شما", "سپاسگزارم اگر پیگیری کنید", "ممنون می‌شوم راهنمایی کنید").
- Sign-offs (مرسی, با تشکر, Thanks, …) don't count. They are added on top of unrelated templates, and they don't lower the hint: tier-A blunt messages with a sign-off are 10/11 high, without one 41/64.
- Softened requests that don't thank ("Kindly investigate", "Could you kindly help…") are blunt.
- The full definition and the per-template tags are in `04-severity-labels.md`.

| group | n | hint = high | % |
|---|---|---|---|
| tier A, blunt | 75 | 51 | **68** |
| tier A, polite | 21 | 4 | **19** |
| LOUD (shouting about trivia: sticker, logo, font, button colour) | 27 | 27 | **100** |
| baseline (no tier, no LOUD) | 687 | 86 | 12.5 |

- All 4 polite high-hint messages are one template ("Marked as delivered but never received", 4/4 high). The other 5 polite tier-A templates are 0 of 17.
- **Correction:** the first version of this table (blunt 55/72 = 76%, polite 0/24 = 0%) came from tone tags assigned by judgment *after* seeing the hint counts. All 7 tags that break the precise rule leaned toward the hint: 6 low-hint templates without thanks were tagged polite, and the high-hint "Marked as delivered" (which thanks) was tagged blunt. A review of the labels file (Claude, planning chat) caught it. With the precise rule the effect is smaller, but it is still there. No severity decision changes. See NOTES.md, "Where the AI misled us".

Together these make the hint look like a true label noised by tone: politeness pushes it towards `low`, shouting pushes it to `high`. Consequences:
- Group rates must be compared **blunt vs. blunt** (decision a). A group with polite templates otherwise looks less severe than it is.
- A severity rule must ignore tone in both directions. Polite tier-A messages are high, and LOUD trivia is not (decision 4).

### Result 2: tier B subgroups (hint rate per subgroup)
| subgroup | n | high | % | 95% CI (Wilson) | sample | eval |
|---|---|---|---|---|---|---|
| **A, all** (reference) | 96 | 55 | **57.3** | 47–67 | 36/61 | 19/35 |
| B1 money taken, no order | 10 | 4 | 40.0 | 17–69 | 3/7 | 1/3 |
| B2 parcel lost | 23 | 15 | 65.2 | 45–81 | 11/18 | 4/5 |
| B3 overcharged | 4 | 2 | 50.0 | 15–85 | 2/4 | 0/0 |
| B4 refund late or partial | 39 | 24 | 61.5 | 46–75 | 18/27 | 6/12 |
| B5 wallet top-up missing | 10 | 2 | 20.0 | 6–51 | 0/5 | 2/5 |
| B6 damaged, courier left | 4 | 3 | 75.0 | 30–95 | 3/4 | 0/0 |
| **baseline** (no tier) | 687 | 86 | **12.5** | 10–15 | 48/451 | 38/236 |

Two messages match both A and B4 (a double charge that also says "not refunded yet"). They count as A.

Per template, controlling for tone and topic:
- **B1:** its two polite templates ("Payment taken, no order registered", "کسر وجه بدون ثبت سفارش") are 0 of 4 high. The blunt B1 templates are **4 of 6 (67%)**, the same as blunt A (68%). → **high.** (Re-run with the precise polite rule: the B1 tags didn't change, so neither did the rates.)
- **B2:** without its one polite template, 15 of 22 (68%). → **high.**
- **B4 is two populations.** The routine late refund ("I returned it N days ago, the refund hasn't arrived": Refund not received, pul mojodi, پول مرجوعی برنگشته) is **0 of 7**: 6 medium, 1 low. **All 7 are blunt**: plain statements with no thanks or softened request. Some are only 2 days after the return. So 0 of 7 is topic, not tone. The rest (large amount, partial, weeks overdue, return approved but unpaid) is **24 of 32 (75%)**. → **split:** the rest is high, the routine late refund is not.
- **B3:** n = 4, the data can't decide, so it is decided by meaning. All 4 messages say "X toman *more than the real price was deducted from my account*" (`اضافه‌تر از حسابم کسر شده`), so money was actually taken in excess, the same thing as a double charge. → **high.** The different case, "a higher price was *shown* at checkout" (`higher price showed at payment`, `موقع پرداخت مبلغ بیشتری نشون داد`), charges nothing extra. Its hint rate is 2 of 11 (18%), near the baseline. → **not high.**
- **B5:** 2 of 10 high, 7 of 10 medium, no polite templates. → **not high.** By meaning it resembles B1 (money gone, wallet not credited), but the data says its label was medium. The reasoning and the question for Sara are recorded in NOTES.md, Assumptions ("Wallet top-up missing … is *not* high severity").
- **B6:** 3 of 4. → **high.**
- B3 and B6 have **0 messages in eval**, so these two choices don't affect `predictions.csv`.

### Result 3: what the hint misses and what it falsely flags (unanswered originals at export time)
| | sample | eval |
|---|---|---|
| content-high but hint ≠ high (missed) | 21 (12 already overdue) | 18 (11 overdue) |
| hint = high but not content-high (false alarms) | 12 (3 of them LOUD) | 6 |

### Effect on the attention list (originals, unanswered, at each export's `now`, SLA 2 h)
| rule | sample: list / overdue | eval: list / overdue |
|---|---|---|
| starter: hint == high | 48 / 27 | 19 / 13 |
| starter in Docker (SLA 24 h) | – / 7 | – / 7 |
| **this spec: content rules** (A + B1, B2, B3, B4 without routine, B6) | **55 / 29** | **28 / 15** |

High-severity originals under this spec: 117 sample, 52 eval.

### Open points carried in
- Resends with `answered_at < received_at`: there are 9 (8 sample, 1 eval). All are resends, and each carries **exactly** its original's `answered_at`.
- A resend answered while its original isn't: 0 in both exports. Also 0 rows with `answered_at > now`, and 0 unknown `received_at`.

## In scope
- `backend/app/severity.py` (new): content rules for high severity.
- `backend/app/classify.py`: return an optional LLM severity per row next to the category. The keyword path returns `None`.
- `backend/app/urgency.py`: integer business minutes, `high_severity: bool` input, minutes left.
- `backend/app/analysis.py` (`enrich`, `build_report`): combine severity, answered-by-group, the new API fields, and the `answered_before_received` warning.
- `backend/app/config.py`: SLA parsing (empty → default, invalid → fail at startup); the SLA in minutes.
- `backend/app/api.py`: read settings once at startup, so a bad value stops the server.
- `docker-compose.yml`: SLA pass-through.
- `specs/04-severity-labels.md`: reference set (already drafted, under review).
- NOTES.md: fill the Fix column of finding 1; add finding 5 and the empty-value crash.

## Rules and decisions (with your answers)
1. **Tier A is high** (charged twice / unauthorised charge, account takeover including phishing then wallet emptied, delivered but not received, dangerous product). *(Q1: default)*
2. **Tier B is decided per subgroup from the data**, using the method above *(Q2, a, b, c)*:
   - **High:** B1, B2, B3, B4 (except routine late refund), B6.
   - **Not high:** B5, routine late refund, higher price only shown at checkout.
3. **`severity_hint` is ignored** for severity and urgency. It stays in the API as `severity_hint` for display. *(Q3: default)*
4. **Tone never decides.** `!!!`, URGENT and فوری never make a message high. Polite wording never makes a high message not high. *(Q4: default)*
5. **Reference set:** `specs/04-severity-labels.md`, reviewed by you before it becomes the reference. *(Q5)*
6. **High = rules say high OR the LLM says `high`.** Without an LLM (tests, keyword path), the rules alone decide. *(Q6: default)*
7. **LLM side, scope:** spec 04 only adds the interface. `classify` carries an LLM severity per row: `"low" | "medium" | "high"`, and any other value or a missing one → `None`, so the rules decide. The `llm.py` rewrite (batching, JSON validation, delimiters, row-position keys) is the classification spec, whose prompt must define high severity as in decisions 1–2 and say that tone isn't severity. *(Q7: default)*
8. **No veto** on an LLM `high` for LOUD messages. Instead, the classification spec measures the LLM's false highs against the reference set. *(Q8: default)*
9. **Rules fit this data.** The phrases come from these exports, so the rules will match them very well and may miss new wording. This is stated in WRITEUP, and the LLM is the path for generalizing. *(Q9: default)*
10. **Integer business minutes.** `sla_minutes = round(hours × 60)`. A value that rounds to 0 minutes (e.g. `0.001`) is invalid, like ≤ 0 (decision 16). *(Open point 2: yes.)* Elapsed = `business_minutes_between(received_at, now)`. Urgent ⇔ high ∧ unanswered at `now` ∧ elapsed ≥ `sla_minutes`. *(Q10: default)*
11. **New signature** `is_urgent(high_severity: bool, received_at, answered_at, now, sla_minutes: int)`. The two spec-02 tests in `test_urgency.py` change only how they call it; their expected values stay (`False`). *(Q11: default)*
12. **Answered by group** (open point 1). A group (original + its resends) is answered at the earliest `answered_at` among its members that is ≤ `now`. If no member has one, the group is unanswered. Only the original can be urgent or in the attention list, so this decides the original's state. *(Q12: default)*
13. **An original with `answered_at < received_at`** counts as answered and adds a warning `answered_before_received` with its id. The check is done after dedup, on originals only, so the 9 real resends don't trigger it (0 warnings on today's data). *(Q13: default)*
14. **Severity is decided on originals only** and copied to resends by row position, like categories (spec 03, rule 10). Resends are never urgent and never in the attention list. *(Q14: default)*
15. **Compose:** the line stays, as `URGENT_SLA_BUSINESS_HOURS: ${URGENT_SLA_BUSINESS_HOURS:-2}`. The `:-` form also covers an empty value. *(Q15)*
16. **`config.py` SLA parsing:**
    - unset, empty or whitespace → 2;
    - non-numeric, ≤ 0, `nan`, `inf`, or rounding to 0 minutes → `ValueError` at startup.
    - "Startup" means: the API reads settings once when it starts (FastAPI lifespan), so uvicorn doesn't come up; the CLI fails before reading the file. *(Q16 + your addition)*
17. **Compose test:** reads `docker-compose.yml` as text and asserts the backend's `URGENT_SLA_BUSINESS_HOURS` is exactly `${URGENT_SLA_BUSINESS_HOURS:-2}`, never a literal number. It fails on today's `"24"`. *(Q17)*
18. **LLM timeout:** drafts spec. *(Q18: default)*
19. **API fields** (`include_details` only; CLI unchanged) *(Q19: default)*:
    - `severity`: the computed value, `"high"` or `"normal"` (today it copies the hint).
    - `high_severity`: bool.
    - `needs_attention`: bool = original ∧ high ∧ unanswered at `now`, including a message whose `received_at` is unknown. *(Open point 1: yes.)*
    - `severity_hint`: unchanged.
    - `business_minutes_left`: `sla_minutes − elapsed` (an int, negative when overdue, `0` when exactly 120 min have passed) when `needs_attention` is true and `received_at` is known. `null` otherwise, so `needs_attention: true` with `null` means "time unknown".
20. **CLI acceptance** = the urgent counts at each export time under this rule, re-measured through the real CLI. *(Q20: default)*

## Edge cases (each one is a test)
Severity rules (real messages copied inline, at least one per language each group has: English, Persian, Finglish):
- A1–A4, B1, B2, B3, B4 (large / partial / weeks / approved-but-unpaid), B6 → high.
- **Polite** tier-A and B1 messages (e.g. "Double charge on my card", "تحویل‌شده ثبت شده ولی نرسیده", "کسر وجه بدون ثبت سفارش") → high.
- **LOUD** trivia (sticker, logo, font, nickname, button colour, in fa and en) → not high.
- "Payment failed twice" (a failed payment, not a double charge) → not high.
- Routine late refund (all 3 templates) → not high. A higher price only shown at checkout → not high. Wallet top-up missing → not high.
- A message matching both a high group and a not-high group (double charge + "not refunded yet") → high.
- Matching survives Arabic ي/ك, ZWNJ, Persian digits and case (rules run on `normalize.comparison_key`).
- Empty subject and body → not high (no crash).

Combination:
- Rules high + LLM `None` → high. Rules not high + LLM `high` → high. Rules not high + LLM `medium` / `low` / an invalid value → not high.
- `severity_hint = high` on trivia → not high; `severity_hint = low` on a double charge → high.

Urgency (high severity, SLA 2 h unless stated):
- elapsed 119 → not urgent, left 1; **120 → urgent, left 0**; 121 → urgent, left −1.
- Wed 16:30 Tehran received, `now` Sat 10:30 → exactly 120 → urgent.
- Received Thu → the clock starts Sat 09:00.
- Eval-style: received Mon 2026-04-13 16:00 Tehran, Tue 1405/01/25 holiday, `now` = eval export (Wed 10:30 Tehran) → elapsed 150 → urgent.
- Answered before `now`, even after the deadline → not urgent, not in the attention list.
- `answered_at > now` → unanswered at `now`.
- An original with `answered_at < received_at` → answered + `answered_before_received` warning.
- Not high → never urgent, whatever the elapsed time.
- Unknown `received_at` → not urgent, `business_minutes_left: null`, still high if the content says so.
- SLA from settings: 2 h → 120 min, 1.5 h → 90 min.

Groups:
- Original unanswered, resend answered ≤ `now` → the original is answered: not urgent, not in the list.
- Original unanswered, resend answered > `now` → still unanswered.
- The real pattern: a resend with `answered_at < received_at` that carries the original's time → original answered, resend not urgent, no warning.
- A resend gets its original's severity by row position. A resend is never urgent and has `business_minutes_left: null`.

Config / compose:
- Unset, `""` or `"  "` → 2. `"abc"`, `"0"`, `"-1"`, `"nan"`, `"inf"`, `"0.001"` → `ValueError`. The API fails to start with a bad value.
- The compose test fails on `"24"` and passes on the pass-through form.

Invariant:
- In the API output, the number of attention messages with `business_minutes_left ≤ 0` equals `len(urgent_message_ids)` (checked on both real exports; skipped if the files are missing).

## Out of scope
- The `llm.py` rewrite and the LLM prompt (classification spec). The quality of LLM severity is measured there against the reference set.
- Category keyword fixes (audit 13).
- The live-refresh endpoint and every frontend change (the attention list, `urgent-count`, "time unknown").
- The LLM timeout (drafts spec).

## Known limitations
- The rules are fitted to these exports' phrasing (decision 9). The reference set comes from the same data, so agreement with it is a consistency check, not a measure of how well the rules generalize.
- The tone split uses a phrase rule found in this data (8 request-as-thanks phrases). It describes how the hint was noised in these exports; it is not a claim about customers in general.
- **Out-of-data probes from code review** (made-up messages, not in either export). All five came out high on the first version of the rules:
  1. "کد تخفیفم گم شده" (a lost discount code). **Fixed:** "گم شده" / "gom shode" only counts next to a parcel word (بسته, مرسوله, پست, baste, parcel).
  2. "رمزم گم شده" (a forgotten password). **Fixed:** same rule.
  3. "Is this a hack to get free shipping?" **Fixed:** "hack" / "هک" only counts next to an account word (حساب, account, hesab).
  4. "این محصول اصلاً خطرناک نیست، فقط رنگش فرق داره" (it is *not* dangerous). **Not fixed.**
  5. "The charger is not dangerous, just slow". **Not fixed.**
  - Negation (4, 5) is deliberately not patched with regex. Negation rules are brittle in Persian and English, and a missed negation errs on the safe side (a false alarm, not a missed urgent message). Both are strict `xfail` tests in `test_severity.py`. The real fix is the classification spec's LLM; the remaining problem is that rules OR LLM still flags them, so that spec must decide how an LLM "not high" with a negated danger word is handled.
  - The two fixes kept 0 disagreements with `04-severity-labels.md` on all 900 originals.

## Open points (resolved)
1. **Attention membership in the API:** `needs_attention: bool` added (decision 19). *(Approved.)*
2. **SLA hours that don't give whole minutes:** rounded; 0 minutes is invalid (decisions 10, 16). *(Approved.)*

## Acceptance
- All the tests above pass; existing tests still pass (only the two call sites in decision 11 change).
- The rules reproduce `04-severity-labels.md` on all 900 originals (measured with a script, output shown).
- `python -m app.cli analyze` on the sample at 2026-08-24T07:00:00Z gives **29** urgent, and on the eval at 2026-04-15T07:00:00Z gives **15**, with keyword fallback (no LLM). Measured through the real CLI and shown. Output keys unchanged.
- NOTES.md: finding 1's Fix column filled in; finding 5, the empty-value crash, the tone finding, and the biased-tone-tags mistake recorded. B5 is already in Assumptions (not duplicated).
