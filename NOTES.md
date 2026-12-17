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

## Verification
- Tests run with Python 3.12 (same as the Docker image) and the pinned `requirements.txt` in a scratch venv, because Docker Desktop was not running: `pytest` → 37 passed. Still to do: re-run inside `docker compose` once Docker is available.
- Business-time test dates and weekdays (incl. all 26 holidays of 1405) checked against `jdatetime`, independently of the code under test.

- **The brief's holiday list was checked against the official calendar (time.ir), and it doesn't fully match.** `scripts/check_holidays.py` asks holidayapi.ir (data from time.ir) about each of the 26 dates. All solar-calendar holidays match (Nowruz, 1405/01/12–13, 03/14–15, 11/22, 12/29), and some lunar ones do too (01/25, 12/20). But 11 dates are not official holidays on time.ir: 03/07, 04/06, 05/15, 05/25, 06/01, 06/10, 08/24, 10/03, 10/17, 11/05, 12/10. All of them fall where lunar (Islamic calendar) holidays usually are. Lunar holidays move about 11 days a year and depend on moon sighting, so calendars published in advance are estimates. Three more (04/05, 05/23, 12/21) are holidays only because they're Fridays; time.ir has no other reason for them.
  - Decision: keep the brief's list. It is the spec, and the graders' expected results are built from it. For example, 1405/06/01 (the day before the sample export) is one of the mismatches, so following time.ir would change the sample's numbers.
  - Why it matters in production: the holiday list can't be fixed once a year. See `scripts/README.md`: a daily sync plus a manual override for Sara.

## Where the AI misled us / mistakes caught
- **A red test that would have gone green for the wrong reason.** Claude's first `test_no_time_counted_after_1700_tehran` used a Sunday. The old code treats Sunday as a day off, so it returned 0 and passed without exposing the timezone bug. Caught by Claude when the first run showed one new test passing that should have failed; moved to Monday (a workday in both the old and the correct week). Lesson: check that each red test fails *for the reason it names*.
- **Helper conversion is not verification.** Claude worked out the holiday dates by month arithmetic. That shares assumptions with the code, so the expected values were checked separately against `jdatetime` (see Verification).
