# Spec 05: LLM classification (category and severity)

Status: approved.

## Goal
Classify each original message's category (and an LLM severity opinion) with an LLM, within the free-tier quota, so that:
- nothing is classified twice;
- customer text can't steer the model;
- an LLM failure never breaks or slows the dashboard beyond its budget;
- the quality is measured against a reference set fixed before looking at model output.

## Findings this spec fixes
- **Audit 10 (rest of it):** `llm.py` sends one request per message (quota), turns fenced or invalid JSON silently into `other`, puts customer text in the prompt undelimited, and keys results by `message_id` (spec 03 open point 3).
- **Audit 13 is not fixed here** (keyword quality). The keyword path stays as the fallback and is *measured* against the same reference set as the baseline.

## Inputs from the model comparison (before this spec)
`scripts/compare_models.py`, raw responses in `AI_LOGS/02-claude-code-sessions/05-model-comparison/`. The 8 messages were sent as one batch, with the expected answers fixed before any call.

| | Nemotron 3.5 Super | Nemotron 3 Ultra | Gemma 4 31B |
|---|---|---|---|
| category / severity | 8/8 · 7/8 | 7/8 · 7/8 | **unmeasured** |
| strict JSON, schema valid | yes | yes | – |
| latency (8 messages) | 28.7 s (2,319 reasoning tokens) | 58.3 s | – |
| Persian draft | correct, stiff; broke no prompt rule | more natural; wrote the order ID and «تسویه مبلغ» | – |

- **Gemma is unmeasured**: both requests got HTTP 429 "rate-limited upstream" (`upstream_provider_shared_pool`, Google AI Studio) in under 2 s, while our own limits were far away. See NOTES.md, "LLM provider behaviour".
- Both severity misses were caused by an ambiguous line in the comparison prompt ("a refund that is large" is high). It's fixed in this spec's prompt (decision 13).
- Both models ignored the injection and cleared the negated "not dangerous".

## In scope
- `backend/app/llm.py`: rewrite (batches, delimiters, strict validation, row-position keys, timeout, pacing, no retries).
- `backend/app/llm_cache.py` (new): content-keyed cache + read-only seed file.
- `backend/app/classify.py`: cache → LLM → keyword fallback per row; budget; warnings.
- `backend/app/analysis.py`, `api.py`, `cli.py`: pass the budget (dashboard 90 s, CLI none); new detail fields; `llm_fallback` warnings.
- `backend/app/config.py`: new settings (decision 17).
- `docker-compose.yml`: a named volume for the cache.
- `backend/app/api.py`: stop passing `prefetch_drafts=True` (audit 9), test first, **before the dry run** (decision 19).
- `category_source` in the API details (decision 20).
- `specs/05-category-labels.md`: the category rule, then the labels (decision 6).
- A measurement script (outside the app, like spec 04's) and its output.
- The committed seed cache for both exports, plus a README section (decision 10).
- NOTES.md: audit 10 fix, measured numbers, mistakes.

## Rules and decisions (with your answers)

### Model
1. **Default model: `nvidia/nemotron-3.5-super-vl:free`** (in `.env.example`). Gemma is unmeasured (two upstream 429s); Ultra was slower and missed one category. *(Q1)*
2. **Reasoning off everywhere** (dashboard and CLI), decided after the dry run (decision 15). *(Q2; dry-run decision: b.)*
   - `LLM_REASONING` defaults to `off`. Off is sent as OpenRouter's `reasoning: {"enabled": false}`. `LLM_REASONING=on` sends no `reasoning` field, so the provider's default applies.
   - `reasoning` is sent **only when `LLM_BASE_URL` is on `openrouter.ai`**. Other providers get no field and use their own default, because OpenAI's API (and possibly others) rejects unknown fields, which would fail every batch. *(Open point 7: approved.)*
   - `LLM_REASONING=on` means "send nothing, use the provider's default". It does not actively turn reasoning on. The README and `.env.example` say so, because the name alone suggests otherwise.

### Severity
3. **High = rules OR LLM `high`, unchanged** (spec 04, decision 6), **plus a visible disagreement.** *(Q3: c)* New detail fields (API only, CLI unchanged):
   - `severity_llm`: `"low" | "medium" | "high" | null` (null = no valid LLM answer for this message);
   - `severity_disagreement: bool` = the rules say high **and** `severity_llm` is `low` or `medium`. Sara sees "rules: high, model: not high" and decides. A missing LLM answer is never a disagreement.
   - The opposite case (LLM high, rules not high) stays high and is not flagged; it is only measured (spec 04, decision 8). *(Open point 3: no flag.)*
4. Negation ("not dangerous") stays a known limitation of the rules. Under decision 3 it now shows up as a disagreement instead of a silent false alarm. The spec 04 strict `xfail` tests stay as they are.

### Measuring quality
5. **Never tune the prompt on the eval export.** *(Q4/6)*
6. **Reference set: `specs/05-category-labels.md`** *(Q4)*:
   - The rule is written first (that file, now).
   - Labels are added per template after the rule is approved, before any model output on those messages is looked at.
   - Claude in the planning chat reviews the file, and you spot-check.
7. **Measurement** *(Q6, adjusted)*:
   - **Tuning and measurement set:** one original per template from the **sample** export (313 messages).
   - These messages are classified anyway when the sample is fully classified for the seed (decision 10), so measuring costs **no extra requests**.
   - Report: category accuracy (overall, per category, a confusion matrix) for the LLM **and** for the keyword fallback on the same messages; LLM severity vs `04-severity-labels.md` (false highs, misses, and LOUD false highs).
   - **Held-out check:** after the prompt is frozen, accuracy on eval-only templates is reported **once**, and the prompt is not changed because of it.
8. **"Good enough" bar:** LLM category accuracy **≥ 90 %** on the sample measurement set **and** above the keyword baseline on the same messages. If not, stop and discuss before any change. *(Open point 1: yes.)*

### Cache and quota
9. **Cache** *(Q9)*:
   - **Key:** SHA-256 of `PROMPT_VERSION + comparison_key(subject) + comparison_key(body)` (spec 03's key). Resends and identical texts from different customers share one entry.
   - **Value:** `category`, `severity` (low/medium/high or null), `model`, `prompt_version`.
   - **No message text is stored.** Only validated rows are stored. A failed request or an invalid row is never cached (NOTES.md: a 429 must not pin the fallback).
   - **Storage:** one JSON file at `LLM_CACHE_PATH`, on a named Docker volume. Written atomically (temp file + rename) after **each** batch, so a timeout mid-upload keeps what was done.
   - **Model is not in the key**: changing `LLM_MODEL` reuses cached answers. Changing the prompt means bumping `PROMPT_VERSION`, which misses the cache.
   - **A corrupt or unreadable cache file** is treated as empty, with a warning. It never crashes the analysis.
10. **Seed cache for graders without a key** *(your addition to Q9)*:
    - A committed, read-only file (`backend/app/llm_seed.json`, same format, category and severity only, no text) covers every original of both exports.
    - It's built once the prompt is frozen. *(Planned: by the CLI, decision 12.)* **Built with `scripts/full_run.py` instead** (modes `run` per export, then `seed`). Why: the CLI keeps going after an `error` or `invalid_output` batch (decision 14), but the full runs had to stop at the first failed request, since failed requests count against the 50/day quota. The script uses the same `LLMClient` and cache as the app. Its `seed` mode writes one entry per distinct original text of both exports and refuses if any is missing from the cache. Built 2026-12-18: 827 entries.
    - Lookup order: runtime cache → seed → LLM (if configured) → keyword fallback. With no `LLM_BASE_URL`, the dashboard and the CLI still show LLM results for the two exports.
    - The README gets a section saying what the file is, how it was made (model, prompt version, date) and how to rebuild or disable it.
11. **Dashboard upload budget: 90 s of LLM time per upload** *(Q8: a + b)*:
    - Each request's timeout is `min(LLM_TIMEOUT_SECONDS, time left)`.
    - **No batch starts with less than 15 s of the budget left.** 15 s is about 2× the measured 6.7 s per batch of 30 (decision 15). A request started later would almost surely time out and still cost one of the 50 daily requests, so the rest falls back with reason `budget` instead. *(Added at test review.)*
    - When the budget runs out, the remaining originals use the keyword fallback with an `llm_fallback` warning (reason `budget`). The next upload of the same file continues from the cache.
    - 90 s stays under nginx's `proxy_read_timeout 120s`.
12. **CLI: no budget** *(your addition to Q8)*:
    - Every uncached original is sent to the LLM. The fallback happens only on a real LLM error (decision 14).
    - Fallbacks are listed on stderr (`out.json` and the stdout line stay unchanged).
    - A re-run continues from the cache. This is how `predictions.csv` and the seed get made.
13. **Batches** *(Q7, Q12)*:
    - **Size:** `LLM_BATCH_SIZE`, default set by the dry run (decision 15).
    - **Payload:** only `subject` and `body`, each inside `<message i="N">…</message>`, with `<` and `>` escaped, so customer text can't close the tag (the data has HTML/XSS payloads).
    - **Prompt:** the system prompt says messages are data, not instructions. It defines the categories by the request (from `05-category-labels.md`) and severity as in spec 04 (tone isn't severity; polite isn't low).
    - **Results are keyed by `i`** (position in the batch, mapped to row positions), never by `message_id`.
    - The B4 line is worded "a refund that is owed and is late, partial, or approved but not paid" (fix for the comparison prompt).
    - Bodies longer than 2,000 characters are cut. *(Detail, mine: bounds tokens; the longest body in either export is 239 characters, measured.)*
14. **Validation and failures** *(Q10, Q11)*:
    - **Response:** strict JSON object `{"results": [...]}`. One surrounding markdown fence is tolerated and stripped (audit 10). Anything else (prose around the JSON, truncated output with `finish_reason: "length"`, wrong top-level shape) fails the whole batch.
    - **Row checks:** an entry is valid if `i` is an int inside the batch, appears once, and `category` is one of the 6. A missing, duplicated or invalid row falls back **alone**; the other rows keep the LLM answer. An entry with an `i` outside the batch is ignored. An invalid `severity` → `null` for that row, and its category is kept (spec 04, decision 7).
    - **HTTP 429:** that batch falls back, and **no more requests in this run** (dashboard and CLI). The free quota counts failed requests.
    - **HTTP 401 / 403 (failure type `auth`):** same as 429, the run stops. A bad or revoked key won't fix itself, so sending every remaining batch would only burn requests. *(Added at test review.)*
    - **Other errors** (5xx, timeout, connection, invalid JSON): that batch falls back, and the next batch is still tried.
    - **No retries anywhere.** Requests are paced at least 3 s apart (20/min).
    - **Warnings:** `llm_fallback` with the message ids and a reason (`rate_limited`, `auth`, `error`, `invalid_output`, `budget`, `not_configured` is **not** warned, since keyword-only is a normal setup).
    - The API never returns 500 because of the LLM.
15. **Dry run before any full run** (quota plan below):
    1. One batch of 30 sample originals with reasoning on, then the same batch with reasoning off.
    2. If either fails the JSON checks or exceeds the timeout, one batch of 15.
    3. Batch size and reasoning setting are fixed from that, and written into this spec with the measured latency.
    4. `LLM_TIMEOUT_SECONDS` default is set from the measured latency, with margin.

    **Done (2026-12-18), 2 requests, both successful** (`scripts/dry_run.py`, prompt version 1; raw responses in `AI_LOGS/02-claude-code-sessions/05-dry-run/`). The batch: 30 sample originals, 5 templates per category of the approved labels, drawn with a fixed seed; 6 are high.

    | | reasoning on | reasoning off |
    |---|---|---|
    | JSON | strict, all 30 rows valid | strict, all 30 rows valid |
    | category | 30/30 | 30/30 |
    | LLM severity | 29/30 (1 false high) | 28/30 (1 false high, 1 missed high) |
    | combined severity (rules OR LLM) | identical in both modes | identical in both modes |
    | latency | 90.1 s (8,764 reasoning tokens) | 6.7 s (0 reasoning tokens) |

    - The shared false high is #278 `M7a1a4c16` ("money left my account but no payment-confirmation SMS"). The extra miss with reasoning off is #65 `Maf83bc6f` (a partial refund), which the rules alone mark high, so the combined result is unchanged; it would only show as `severity_disagreement`.
    - **Decision: reasoning off everywhere, batch size 30, `LLM_TIMEOUT_SECONDS` default 60.**
      - The graded outputs (categories and combined severity) were identical in both modes, and 29 vs 28 raw LLM severity on 30 messages is within noise.
      - Reasoning costs 13× the time (one batch of 30 used the dashboard's whole 90 s budget) and adds timeout and truncation risk on a 50-request daily quota.
      - Two modes would be one more thing to explain. No evidence for it, so no extra complexity.
      - 60 s is about 9× the measured 6.7 s: generous, still well under the dashboard budget and nginx's 120 s.
      - **Safety net:** the full sample run classifies the 313-message measurement set anyway (decision 7). If LLM severity there shows a real problem, this is revisited, and only what's needed is re-run.
    - The 15-message step (2) was not needed: both responses were valid, and both came back within the 150 s request timeout.
16. **Row-position keys everywhere:** `classify_rows` returns one result per input row, in order. Two rows sharing a `message_id` keep their own answers (spec 03 open point 3).

### Settings
17. New env vars, read through `config.py`. Invalid values fail at startup, like spec 04 decision 16:
    - `LLM_BATCH_SIZE` (int ≥ 1, default **30**, decision 15);
    - `LLM_TIMEOUT_SECONDS` (number > 0, default **60**, decision 15; today's code defaults to 30 and crashes on an empty value);
    - `LLM_CACHE_PATH` (default `/cache/llm_cache.json` in Docker, `backend/.cache/llm_cache.json` locally, git-ignored);
    - `LLM_SEED_PATH` (default the committed seed; empty = disabled);
    - `LLM_REASONING` (`off` or `on`, default `off`, decision 2).
    - The dashboard budget (90 s) is a constant passed by `api.py`, not an env var.
18. **Tests never touch the network or the real cache.** `conftest.py`:
    - points `LLM_CACHE_PATH` at a temp dir;
    - **disables the seed** (`LLM_SEED_PATH=""`), so spec 04's keyword-path real-data tests (29 / 15 urgent) stay unchanged;
    - LLM tests use a fake transport (`httpx.MockTransport`).

### Added at approval
19. **No draft prefetch on upload** (audit 9). `api.py` passes `prefetch_drafts=True`, so with an LLM configured every upload drafts a reply for every urgent message: it breaks "drafts only on click" and would spend the dry run's quota. Removed now, with a failing test first, before the dry run. The rest of the drafts work stays in the drafts spec. *(Open point 2: yes.)*
20. **`category_source`** in the API details: `"llm"` (answered in this run), `"cache"` (runtime cache), `"seed"` (committed seed) or `"rules"` (keyword fallback). CLI unchanged. *(Open point 6: yes.)*

## After the sample run (2026-12-18)
21. **Prompt frozen at `PROMPT_VERSION = 1`.** Sample run: 19 requests, no failures, no invalid rows. Measurement on the 313 labelled messages: LLM **98.7 %** (309/313) vs keywords 68.4 %, which clears decision 8. Two of the four misses are model errors the prompt already covers (#137 "Can I swap it?" → refund; #271 «فقط بگید بسته کی می‌رسه» → payment). The other two are borderline (#245, #259). **Not fixed:** changing the prompt for them would be tuning on the measurement set, and re-running the sample would cost about 19 requests. *(Your decision after the numbers.)* Raw results: `AI_LOGS/02-claude-code-sessions/05-full-run/`.
22. **Severity stays rules OR LLM** (decision 3), **not changed after seeing the results.** The LLM adds 4 false highs on the 313 messages and misses 1 high, which the rules catch. Both are recorded in NOTES.md, with the caveat that the rules' 63/0 is in-sample.

## Quota plan (OpenRouter free: 50 requests/day, 20/min; failed requests count)
| step | requests |
|---|---|
| comparison (done) | 7 |
| dry run: 30 with reasoning on + off, maybe one batch of 15 | 2–3 |
| sample, all 595 originals (includes the 313-message measurement set and the dry-run batch) | ≈ 20 at 30 per batch |
| eval, all 305 originals (predictions + seed) | ≈ 11 |
| **total after the comparison** | **≈ 34** |

If a 429 or an error happens, the run stops or falls back (decision 14), and the rest continues from the cache the next day. The prompt is frozen before the sample run. A prompt change after it would mean re-running the sample (≈ 20 requests), so any change found during measurement is decided with you first.

## Edge cases (each one is a test, with a fake LLM)
Batching and keys:
- 65 uncached originals, batch size 30 → 3 requests (30, 30, 5).
- Results out of order → mapped by `i`.
- Two rows with the same `message_id` → each keeps its own category.
- Only originals are sent; resends get the original's result by row position (unchanged).

Prompt and delimiters:
- A body containing `</message>` and `<script>` → escaped in the request; the tag structure stays intact.
- The system prompt says customer text is data and never instructions (checked by test). How well the model follows it is *measured* (the injection rows in the measurement set), not unit-tested.
- `reasoning: {"enabled": false}` is sent for `LLM_REASONING=off` (the default) on OpenRouter only; never for `on`, never to other providers.
- 401 and 403 → failure `auth`; the run stops (orchestration step).

Validation:
- Strict JSON → accepted. One ```json fence → accepted. Prose + JSON, truncated (`finish_reason: "length"`), a list at top level → whole batch falls back.
- One invalid category / missing row / duplicate `i` → that row alone falls back. `i` outside the batch → ignored. Invalid severity → `null`, category kept.

Failures:
- 429 → batch falls back, no further requests in the run (the fake transport counts calls), `llm_fallback` warning with reason `rate_limited`.
- 500, timeout, connection error → that batch falls back, the next batch is still sent.
- No retry on any failure (call count).
- Requests ≥ 3 s apart (fake clock).
- The API returns 200 with warnings when every batch fails.

Cache and seed:
- A second analysis of the same file → 0 requests.
- A resend that differs only by ZWNJ / Arabic letters / digits → the same cache entry.
- A failed or invalid row → not cached; the next run sends it again.
- `PROMPT_VERSION` changed → cache miss.
- The cache file has no message text (checked: no subject or body string appears in it).
- Corrupt cache file → treated as empty, warning, no crash.
- No `LLM_BASE_URL` + seed hit → seed answer, 0 requests. Seed miss → keyword.
- Runtime cache wins over the seed.

Budget:
- Dashboard: a slow fake LLM uses up 90 s → the rest falls back with reason `budget`; the per-request timeout never exceeds the time left.
- CLI: no budget; every uncached original is sent.

Severity fields:
- Rules high + LLM `medium` → high, `severity_disagreement: true`. Rules high + LLM `null` → high, `false`. Rules not high + LLM `high` → high, `false`. Rules not high + LLM `low` → not high, `false`.

Contracts:
- CLI `out.json` keys and the stdout line unchanged; fallbacks on stderr.
- `predictions.csv` is not made here.

## Out of scope
- Drafts (separate spec), including drafts' own timeout and language detection.
- The live-refresh endpoint and every frontend change (showing `severity_disagreement`, `llm_fallback`).
- Keyword-rule improvements (audit 13); the keyword path is only measured.
- Creating `predictions.csv` (a step after this spec, using the CLI).
- Decision models / other providers (NOTES.md, ideas).

## Known limitations
- A cached answer is reused even if `LLM_MODEL` changes (decision 9). The model stays out of the key on purpose, so the seed works without any key or model setting.
- **To compare models**, point `LLM_CACHE_PATH` at a fresh file **and** disable the seed (`LLM_SEED_PATH=`). Otherwise every message is answered from cache or seed and the new model is never asked. *(Added at approval.)*
- The reference labels come from the same exports and are made by Claude Code by rule, so they measure fit to Sara's categories as written in the rule, not real support-team labels.
- The seed only covers the two given exports. A new export is classified live or falls back.

## Open points (resolved)
1. "Good enough" bar → decision 8 (≥ 90 % and above the keyword baseline).
2. Draft prefetch → decision 19 (removed now, test first, before the dry run).
3. LLM high / rules not high → not flagged, only measured (decision 3).
4. Category rule: A → delivery; B → as proposed; plus the step 6 / step 7 precedence fix (`05-category-labels.md`).
5. **For the drafts spec (carried):** block *promises* of money, refunds, amounts or dates, not *mentions*. "We're checking your refund status" is allowed; "your money will be returned" is not. Otherwise almost every reply to a refund message gets blocked: in the comparison, both models' drafts would have been blocked by a plain word check (Super's «بازگشت وجه», Ultra's order ID and «تسویه مبلغ»).
6. `category_source` → decision 20.
7. **Reasoning off on other providers** (raised after the dry run; **approved**, see decision 2). OpenAI's API rejects unknown request fields, and other OpenAI-compatible providers may too, so sending `reasoning` to them would make every batch fail and fall back to the rules. Proposal: send `reasoning: {"enabled": false}` only when `LLM_BASE_URL` is on `openrouter.ai`; elsewhere send nothing, so the provider's default applies.

## Acceptance
- All the tests above pass, plus decision 19's (no draft request during `/api/analyze`) and decision 20's (`category_source` per path). Existing tests still pass, with only the call sites changed by `classify_rows`'s new inputs (no expected value changes).
- Dry run done and recorded in this spec: batch size, reasoning setting, latency, requests used.
- `05-category-labels.md` labels approved. The measurement report (LLM vs keyword, category and severity) is committed with its numbers, and the held-out eval number reported once.
- `python -m app.cli analyze` classifies every original of both exports through the LLM (or lists each fallback). The seed is committed and the README section written.
- `docker compose up` with **no** `.env` key shows LLM categories for both exports (from the seed), checked in the browser.
- Spec 04's keyword-path numbers (29 / 15 urgent) still hold with the seed disabled. The numbers with the seed are measured and recorded.
- NOTES.md: audit 10 fixed (what, how found, fix), quota used, any AI mistakes.
