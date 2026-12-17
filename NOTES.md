# Notes (source for WRITEUP.md)

## Method
- SDD + TDD: spec in CLAUDE.md → failing tests → code. The AI drafts tests; expected values are verified independently before implementing (see AI_LOGS/README.md).

## Bugs found in the starter code
| # | Bug | How found | Proof | Fix |
|---|-----|-----------|-------|-----|
| 2 | `sla.py` computes in UTC, not Asia/Tehran | reading the code | `test_opening_is_0900_tehran_not_0900_utc` fails | Convert inputs to `ZoneInfo("Asia/Tehran")` and compute day boundaries in Tehran time; `tzdata` added to requirements |
| 3 | `sla.py` work week is Mon–Fri, not Sat–Wed | reading the code + old `test_business_hours_skip_weekend` treats Friday as a workday | `test_thursday_is_closed`: got 480 min, expected 0 | `BUSINESS_WEEKDAYS = {5, 6, 0, 1, 2}` (Sat–Wed) |
| 4 | `sla.py` has no holidays | reading the code | `test_nowruz_1405_01_01_to_04_is_closed`: got 960 min, expected 0 | Hard-coded `HOLIDAYS_1405` (26 Gregorian dates, each with its Jalali date in a comment); `is_business_day` excludes them |
| 3b | Starter test `test_business_hours_skip_weekend` encoded the wrong week: Friday 16:00 → Monday 10:00 = 2 h, i.e. Friday counted as a workday | reading the test while auditing `sla.py` | against the correct week it would have to fail, so it locked the bug in | Replaced by the Sat–Wed equivalent: Wed 16:00 → Sat 10:00 Tehran = 2 h (it failed on the old code with 20.5 h) |
| 6 | `ingest.py` parsed only ISO timestamps. Jalali values (Latin and Persian digits) became NaT: a NaT `received_at` **dropped the row silently** (`dropna`), and a NaT `answered_at` made an answered message look **unanswered** | data profiling (timestamp shapes per column) | `test_cli_with_messy_export`: got `['M1']`, expected `['M1','M2','M3']`; CLI on the real sample wrote 617 of 652 messages, eval 314 of 332 | `parse_timestamp` reads ISO and Jalali (Tehran time, any digit type, invisible chars stripped) via a dependency-free Jalali converter tested against `jdatetime` on every day of 1390–1420; unreadable `received_at` kept with unknown time + warning; unreadable `answered_at` = unanswered + warning; blank rows counted; warnings in the API (`warnings`) and on CLI stderr. After: 652 / 332 entries, and eval urgent 24 → 17 (Jalali answers are now seen as answers) |

## Assumptions (and how each was checked)
- **Jalali timestamps in the export are Tehran local time.** They carry no timezone. Checked with the rule "an answer can't come before its message": on the 80 rows (53 sample + 27 eval) that have one Jalali and one ISO (UTC) timestamp, reading Jalali as Tehran time puts every answer after its message, while reading it as UTC puts 19 answers before their messages. Example: M4dc3e5a4 was received `۱۴۰۵/۰۵/۲۳ ۰۶:۵۴` and answered `2026-08-14T03:40:00Z` (07:10 Tehran). As Tehran time it was answered 16 min later; as UTC it would have been answered 3 h before it arrived.
- **The brief's holiday list is complete and authoritative** for 1405, even where it differs from time.ir (see Verification). Ad-hoc government closures are not counted.

- **An unreadable non-empty `answered_at` counts as unanswered** (spec 02, rule 8). Claude Code proposed the opposite ("someone replied, we just don't know when"). We chose unanswered + a warning: if a future export writes `-` or `pending` for "not answered yet", the other choice would silently hide urgent messages from Sara. A wrong guess here costs Sara a few seconds; the other wrong guess costs a broken 2-hour promise nobody notices. Same principle as severity: a false alarm is cheaper than a missed urgent message.
- **Rows are never dropped silently** (spec 02). A row whose `received_at` can't be read stays in `messages[]` with `is_urgent: false` and a warning; a high-severity one must still show in the attention list as "time unknown". Only fully blank rows / rows without an id are dropped, and they are counted in a warning.

## Verification
- Tests run with Python 3.12 (same as the Docker image) and the pinned `requirements.txt` in a scratch venv, because Docker Desktop was not running: `pytest` → 37 passed after spec 01, 100 passed after spec 02. Still to do: re-run inside `docker compose` once Docker is available.
- Business-time test dates and weekdays (incl. all 26 holidays of 1405) checked against `jdatetime`, independently of the code under test.

- **The brief's holiday list was checked against the official calendar (time.ir), and it doesn't fully match.** `scripts/check_holidays.py` asks holidayapi.ir (data from time.ir) about each of the 26 dates. All solar-calendar holidays match (Nowruz, 1405/01/12–13, 03/14–15, 11/22, 12/29), and some lunar ones do too (01/25, 12/20). But 11 dates are not official holidays on time.ir: 03/07, 04/06, 05/15, 05/25, 06/01, 06/10, 08/24, 10/03, 10/17, 11/05, 12/10. All of them fall where lunar (Islamic calendar) holidays usually are. Lunar holidays move about 11 days a year and depend on moon sighting, so calendars published in advance are estimates. Three more (04/05, 05/23, 12/21) are holidays only because they're Fridays; time.ir has no other reason for them.
  - Decision: keep the brief's list. It is the spec, and the graders' expected results are built from it. For example, 1405/06/01 (the day before the sample export) is one of the mismatches, so following time.ir would change the sample's numbers.
  - Why it matters in production: the holiday list can't be fixed once a year. See `scripts/README.md`: a daily sync plus a manual override for Sara.

## Where the AI misled us / mistakes caught
- **A wrong number in a spec, caught before review.** Claude Code's draft of spec 02 said the CLI writes 619 entries for the sample export today; re-running it gave 617. Claude Code corrected it itself after re-measuring. Lesson kept: numbers in a spec are re-measured, not remembered.
- **A red test that would have gone green for the wrong reason.** Claude's first `test_no_time_counted_after_1700_tehran` used a Sunday. The old code treats Sunday as a day off, so it returned 0 and passed without exposing the timezone bug. Caught by Claude when the first run showed one new test passing that should have failed; moved to Monday (a workday in both the old and the correct week). Lesson: check that each red test fails *for the reason it names*.
- **Helper conversion is not verification.** Claude worked out the holiday dates by month arithmetic. That shares assumptions with the code, so the expected values were checked separately against `jdatetime` (see Verification).
