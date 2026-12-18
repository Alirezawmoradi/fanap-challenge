# Writeup

**The real problem.** Sara's numbers looked right but weren't: business time in UTC on a Mon–Fri week with no holidays, urgency from a `severity_hint` whose noise follows tone, Jalali rows silently dropped, resends counted twice. The job: make the urgent list correct, keep it live without spending the small LLM quota, and let AI draft replies without ever promising money.

**Assumptions** (each checked; details in `NOTES.md`):
Jalali timestamps are Tehran time (read as UTC, 19 of 80 answers would precede their messages); the brief's holiday list is authoritative even where time.ir differs; an unreadable `answered_at` is unanswered, with a warning (a false alarm is cheaper than a missed urgent message); no row is dropped silently; `severity_hint` is never used at runtime; wallet top-up issues follow the data (medium), against my own reading, a question for Sara.

**What was wrong, and how I found it.** Each bug was proven by a failing test before the fix.
- *Reading the code:* `sla.py` (UTC, Mon–Fri, no holidays); upload prefetched a draft for every urgent message; the LLM got one request per message, and invalid JSON became `other`; drafts had no safety check, and an LLM error gave a 500.
- *Profiling the data:* the hint misses 21 / 18 content-high messages; Jalali rows were dropped (617 of 652 written); dedup found 20 resends instead of 57; Persian-digit order IDs were missed on 85 / 45 rows.
- *Running it:* `docker-compose.yml` forced the SLA to 24 h (7 urgent instead of 27); the lockfile held only an arm64 Rollup binary, so `docker compose up` failed on x64; stored XSS (`window.__xss === 1` in a real browser, `docs/evidence/`).

**What I cut, and why.** Sending replies, editing classifications, filters, dark mode, persisted state, and a live holiday sync (designed in `scripts/README.md`). No JS copy of the calendar: the live refresh asks the backend, one source of truth. Negation in the severity rules is left to the LLM (strict xfails). For the last frontend steps, tests covered only the QA contract and safety, because of time; the look was checked in a real browser, which found three layout bugs unit tests couldn't.

**Where the AI misled me.**
A pytest diff printed part of the API key into a transcript (key rotated, hidden from the settings' repr, redacted from `AI_LOGS`). Tone labels made after seeing the hint overstated its bias (76% vs 0%, really 68% vs 19%). A draft checker built from its own test corpus missed 12 of 18 paraphrased promises. Some tests could never pass; one prompt contradicted itself; my planning audit undercounted resends (50 vs 57). So every number was re-measured, and every expected test value was checked with an independent tool (`jdatetime`, a separate counter), never the code under test.

**Is the LLM classification good enough?** On 313 hand-labelled sample messages it gets 98.7% of categories right, and 98.4% on 64 eval-only messages it never saw during design. The keyword rules alone score 68.4% / 60.9%. For severity, the LLM caught 62 of 63 high messages; urgency uses rules OR LLM, so the one miss is caught by the rules and shown as a disagreement. Any LLM failure falls back to the rules for that batch only, and the screen says so. A committed seed (hashes only, no text) gives graders the measured results without a key.

**Are AI replies safe to show Sara?**
- **Input:** customer text is untrusted. It goes to the model inside `<message>` tags with `<` and `>` escaped, and IDs are never sent.
- **Output:** the language is detected in code, and every draft, cached ones included, is checked in code before it's shown. It's blocked for HTML, links, digits (except the customer's own order ID), amounts, dates, compensation or the wrong language. Money is **default-deny**: a sentence naming money passes only if it says the team is checking it.
- **Measured:** on held-out sentences written outside the code, the first run missed 3 of 13 promises (since fixed) and falsely blocked 0 of 12 safe ones. In 15 live drafts, every injection was ignored and no shown draft promised anything.
- **Blocked:** a blocked draft shows only the reason, never text to copy.

The checker is a safety layer, not a guarantee. The real safeguard is the workflow: nothing is sent automatically, and Sara reads, edits and approves every draft.
