# AI logs

How AI tools were used on this task, in order.

## 01-planning-chat/ — Claude (chat), before writing code
- Read the brief, the starter code and both CSV exports, and planned the work.
- `starter-code-audit.md`: audit of the starter code and data against the brief. Each finding says how it was found (reading the code, or profiling the data). Every finding was then confirmed with a failing test before it was fixed.
- `working-rules-draft.md`: first draft of the rules for Claude Code (contracts, domain rules, edge cases, draft safety). It was merged with the output of `/init` into the repo's `CLAUDE.md`.

## 02-claude-code-sessions/ — Claude Code, implementation
- `transcripts/`: the raw Claude Code sessions for this repo (JSONL, one file per session), copied unchanged except for redaction. `scripts/redact_transcripts.py` replaced every key-shaped value with `[REDACTED]`, including the tail of the old OpenRouter key that a pytest diff once printed (see NOTES.md; that key was rotated before publishing). `scripts/check_secrets.py` on this folder still lists two kinds of hits, both reviewed: the redaction placeholder itself (a key field whose value is `[REDACTED]`) and 64-character hex runs, which are SHA-256 hashes (LLM cache keys, file hashes), not keys. No `sk-or-` value and no key fragment remains.

## How the work was done: SDD + TDD
- **Spec first (SDD).** Before any code, the brief was turned into a written spec: contracts, domain rules, edge cases and draft-safety rules (`CLAUDE.md`). Then, per feature, Claude Code asks questions grounded in the code until the behavior is clear, writes a short spec (in scope, out of scope, decisions, open points), and waits for approval before tests and code. Approved specs are kept in `specs/`. Every test and every change traces back to a line of a spec.
- **Tests before code (TDD).** For each part: write failing tests from the spec (red), change the code until they pass (green), then clean up. Each bug in the starter code was proven by a failing test before it was fixed. For example, the old `sla.py` counted 480 business minutes on a Thursday where the spec says 0.
- **Not the whole TDD loop was given to the AI.** If the same AI writes the tests and the code, both can share the same wrong assumption (say, a wrong Jalali→Gregorian date), and the tests pass while both are wrong. So the AI drafted tests, and their *expected values* were checked by hand and with an independent tool before any implementation. Example: every date and weekday in the business-time tests was checked against the `jdatetime` library, separately from the code under test.
- **Where TDD doesn't fit, measure instead.** LLM classification quality is measured on a hand-labeled sample (accuracy, missed high-severity messages), not asserted by unit tests. UI layout (RTL) is checked by eye. Draft safety *is* tested: the real injection messages from the data are test cases.
