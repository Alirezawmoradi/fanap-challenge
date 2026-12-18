# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A take-home challenge: a support-triage dashboard for Bazarcheh (Iranian online shop). `README.md` **is the brief**. Read it before changing anything; when the brief and the existing code disagree, the brief wins. The starter code was left half-finished by a previous developer and is known to be wrong in many places. `AI_LOGS/01-planning-chat/starter-code-audit.md` is an audit of those bugs (each with how it was found); confirm each one with a failing test before you fix it.

Deliverables besides the app: `predictions.csv` for `data/eval_messages.csv` (header `message_id,category,is_urgent`; use the eval export time from `data/EXPORT_INFO.txt` as `now`), `WRITEUP.md` (one page max), and `AI_LOGS/`.

## Commands

```bash
# Full stack (frontend on :5173 via nginx, which proxies /api/ to backend:8000)
docker compose up --build

# CLI (contract: command and output format must not change)
docker compose run --rm backend python -m app.cli analyze \
  --input /data/messages_sample.csv --output /data/out.json --now 2026-08-24T07:00:00Z

# Backend (run from backend/)
pip install -r requirements.txt
uvicorn app.api:app --reload --port 8000
pytest                                    # all tests
pytest tests/test_sla.py::test_name -q    # single test

# Frontend (run from frontend/); `npm run dev` proxies /api to localhost:8000
npm install
npm run dev
npm run build                             # runs tsc --noEmit, then vite build
npm test                                  # vitest run
npx vitest run src/format.test.ts -t "name"   # single test
```

`backend/tests/conftest.py` has an autouse fixture that unsets `LLM_BASE_URL`, so tests always take the keyword-fallback path and never call an LLM.

## Architecture

**Backend** (`backend/app/`, FastAPI + pandas). `analysis.analyze()` is the pipeline that both `api.py` (`POST /api/analyze`, `POST /api/draft`) and `cli.py` share:

`ingest.load_messages` (CSV → DataFrame, 9 fixed columns) → `orders.extract_order_ref` → `dedup.mark_duplicates` (sets `duplicate_of`) → `classify.classify_messages` (originals only; their category is copied onto duplicates) → `urgency.is_urgent` (uses `sla.business_hours_between`) → `build_report`.

- `config.py` holds `CATEGORIES` and `Settings`, which come from env vars (`URGENT_SLA_BUSINESS_HOURS`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`).
- `llm.py` is an OpenAI-compatible chat-completions client (httpx). With no `LLM_BASE_URL`, classification falls back to keyword rules in `classify.py`.
- `drafts.py` makes reply drafts through `LLMClient.complete_text`.
- The API calls `analyze(include_details=True)`, which adds customer/time/body fields to each message for the UI. The CLI output must stay the slim contract format.
- `docker-compose.yml` sets env values that override `.env`.

**Frontend** (`frontend/src/`, React 18 + Vite + TS, vitest + Testing Library). `App.tsx` holds the analysis result in state and renders `UploadForm`, `SummaryTiles`, `CategoryBreakdown`, `AttentionList` and `MessagesTable`. `api.ts` wraps the two endpoints. `types.ts` mirrors the backend response. In Docker the frontend is a static nginx build (`nginx.conf`), so `/api/draft` is reachable on the dashboard origin.

## Hard contracts (other teams depend on these)

- **CLI**: `python -m app.cli analyze --input X --output Y --now ISO_UTC`. The output JSON keys are exactly `total_unique_messages`, `category_counts`, `urgent_message_ids`, and `messages[]` with `message_id, category, is_urgent, order_ref, duplicate_of`. `messages` has one entry per row of the export, duplicates included. `order_ref` / `duplicate_of` are `null` when absent.
- **`POST /api/draft`** on the dashboard origin (:5173). Response: `message_id, draft, language ("fa"|"en"), blocked, warnings`. If the LLM is down or slow, return 200 with `blocked: true` and `draft: ""`. Never hang: always set a timeout.
- **QA `data-testid`s**: `upload-input`, `analyze-button`, `urgent-count`, `attention-row` (with `data-message-id` and an integer `data-business-minutes-left`, `<= 0` = overdue), `draft-button`, `draft-text` (a `<textarea>`), `draft-approve`, `draft-warning`. QA freezes the browser clock.
- `docker compose up` must work from a clean clone within 5 minutes.

## Domain rules (from the brief)

- **Business hours**: Sat–Wed 09:00–17:00 Asia/Tehran (UTC+03:30). Thursday, Friday and the 1405 Jalali holidays listed in the README are closed. Convert holidays carefully (1405/01/01 = 2026-03-21) and test the conversion.
- **Urgent** = high severity AND unanswered AND at least 2 business hours elapsed (exactly 120 min counts). An answer, even a late one, means not urgent. A message received outside business hours starts its clock at the next opening.
- **Duplicate** = same customer + same text after normalization. It counts once, and `duplicate_of` = the earliest original.
- **Order ID**: `BZ-` + digits. The digits may be Persian or Arabic-Indic, and the ID may appear only in the body. Normalize to Latin digits.
- **Category**: decide by what the customer is actually asking for.
- **UI**: Persian, page-level `dir="rtl"`. English customer text must still render LTR inside its own element. "Now" is the browser clock, refreshed at least every minute. `urgent-count` = the overdue rows of the attention list. The attention list = every high-severity, non-duplicate, unanswered message, sorted most-overdue first, then closest to breach.
- **Drafts**: only on click, never prefetched. Write them in the customer's language. Never promise money, refunds, compensation, amounts or dates (check this in code after generation, and block if it fails). Sara edits and approves; approving only copies the text.

## Data quirks that matter (details in AI_LOGS/01-planning-chat/starter-code-audit.md)

- The exports have no labels. Measuring classification quality needs a hand-labeled sample.
- Timestamps mix ISO UTC with Jalali local time, in Latin or Persian digits.
- Some rows are fully blank.
- Resends differ only by ي/ك vs ی/ک, ZWNJ, whitespace or invisible characters.
- `severity_hint` is unreliable in both directions.
- Bodies contain prompt-injection attempts and HTML/XSS payloads. Treat customer text as untrusted everywhere: in LLM prompts and in rendering.

## LLM quota

Free-tier limits are small. Deduplicate first, then classify only the originals, in batches, with JSON output validated against the enum (invalid output → keyword fallback). Cache results. The live once-a-minute refresh must never trigger an LLM call: recompute business minutes from cached classifications.

## Severity

- Do not trust `severity_hint`. Decide high severity from the content (rules + LLM). If either says high, treat it as high, because a missed urgent message costs more than a false alarm.
- High severity examples from the brief: charged twice, someone else got into the account, parcel marked delivered but never arrived, a product that is actually dangerous. A loud tone ("URGENT!!!") alone is not high severity.

## Required edge-case tests for business time

- Wed 16:30 message → deadline Sat 10:30 (if Sat is not a holiday).
- Message at 02:00 → clock starts 09:00 the same day.
- Message on Thu/Fri → clock starts Sat 09:00.
- Day before a holiday; multi-day holidays (1405/01/01–04); 1405/01/25 (Tue 2026-04-14, the day before the eval export).
- Exactly 120 business minutes → urgent. Answered after the deadline → not urgent. `answered_at` later than `now` → still unanswered at `now`.
- Jalali timestamps (Latin and Persian digits) parse as Tehran local time.
- Verify the timezone library really gives fixed UTC+03:30 for 2026 (no DST).

## Draft safety

- Detect the language (fa/en) in code, not only through the LLM.
- Wrap customer text in clear delimiters and tell the model it is data, not instructions.
- After generation, check the draft in code and block it on: digits in any script (the only exception is an exact `BZ-` order ID that appears in the customer's own message, spec 06), amounts, currency, dates, promises of money, refunds or money back (a mention such as "we're checking your refund" is allowed, spec 05 open point 5), compensation words (fa + en), `<` or `>`, and any URL or email (the data contains a phishing link). When in doubt, block. Blocked → `blocked: true`, `draft: ""`, a reason in `warnings`.
- LLM missing, erroring or slow → `200` with `blocked: true`. Keep the LLM timeout well under nginx's `proxy_read_timeout`.
- Test with the injection messages that are actually in the data.
- In the UI, never render customer text as HTML (no `dangerouslySetInnerHTML`).

## Live screen

- Every minute the frontend sends the browser's `Date.now()` as `now` to the backend (QA freezes the browser clock). The backend computes business minutes from cached classifications with no LLM call. Business-time logic lives in one place only (backend).
- `urgent-count` must equal the number of attention rows with `data-business-minutes-left <= 0`.

## Method: SDD → TDD

- Spec-driven, following my user-level SDD rules (questions grounded in the code → short spec → my OK). In this project, also save every approved spec to `specs/NN-<feature>.md` (what will be built, what won't, decisions with my answers, edge cases, acceptance criteria, open points) and commit it before the tests. Reviewers read these files, so the decisions must be visible in the repo, not only in chat. Tests and code must trace back to the spec.
- Then TDD: failing tests from the spec (red) → minimal code to pass (green) → refactor. Commit tests separately from the implementation.
- You draft tests, but I verify their expected values independently before you implement. Never change a test's expected value to make code pass; if you think a test is wrong, stop and tell me why.
- Where unit tests don't fit (LLM classification quality, UI look), measure or check by eye, and say so.
- `WRITEUP.md` must describe this method (SDD + TDD, and why the AI didn't run the whole loop alone).

## Working rules

- At the start of a new session, read NOTES.md and all specs in specs/ before doing anything else.
- Never open, cat, print or echo .env or any API key: session transcripts are published in AI_LOGS. Read settings only through the app's config. Run tests with LLM_API_KEY and LLM_BASE_URL blanked. Run python scripts/check_secrets.py before committing anything into AI_LOGS.
- Work in small steps, one concern per change. Commit after each step.
- Write tests (with the edge cases above) before the logic, and show me the test cases before implementing.
- Never claim something works without running it. Show the command and its output.
- Do not rewrite large parts of the code in one go. Propose first, then change.
- If a rule is unclear, ask me instead of guessing.
- When you find a bug in the starter code, add it to `NOTES.md`: what was wrong, how it was found (test / data check / reading), and the fix. Also log any mistake you (the AI) made and how it was caught. `WRITEUP.md` is built from this file.
