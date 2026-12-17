# Spec 01: business time (SLA clock)

Status: approved. Decisions were made while planning (see AI_LOGS/01-planning-chat).

## Goal
Count how many business minutes a message has waited, so urgency and the "minutes left" countdown are right.

## In scope
- `business_minutes_between(start, end) -> int`: whole business minutes in `[start, end)`, rounded down.
- `business_hours_between` stays as a thin wrapper (`minutes / 60`) for existing callers.

## Rules (from the brief)
- Business hours: Saturday–Wednesday, 09:00–17:00, Asia/Tehran.
- Closed: Thursday, Friday, and the 1405 public holidays listed in the brief.
- Tehran is a fixed UTC+03:30: Iran has had no daylight saving time since 1402 (2023); the last DST was in 1401 (2022). Inputs may be in any timezone and are converted to Tehran.

## Decisions
1. Holidays are a hard-coded set of Gregorian dates, each with its Jalali source date next to it. No Jalali library at runtime (fewer dependencies for `docker compose up`). The conversion was checked once with `jdatetime`.
2. Return integer minutes, not float hours. QA reads `data-business-minutes-left` as an integer, and "exactly 120 is urgent" must compare exactly.
3. Rounded down: 119 min 59 s counts as 119.
4. Add `tzdata` to requirements (Windows and slim images may lack the tz database).
5. Building opening/closing times with `datetime.combine(day, 09:00, tzinfo=Asia/Tehran)` is safe because there is no DST since 1402: no local time is skipped or repeated. If DST ever returns, this must be revisited. A test checks that the zone is +03:30 in both winter and summer.
6. Naive datetimes (no timezone) raise `ValueError`, checked before anything else, so even an empty or reversed interval doesn't hide them. Python's `astimezone()` would otherwise treat them as the server's local time, which differs between a Windows laptop, the Docker container (UTC) and production: a silent, machine-dependent error in deadlines. Callers must pass timezone-aware values (ingest parses to UTC, `parse_now` returns UTC).

## Edge cases (each one is a test)
- Wed 16:30 → deadline Sat 10:30.
- Message at 02:00 → clock starts 09:00 the same day.
- Message on Thu/Fri → clock starts Sat 09:00.
- Message received during a holiday (2026-04-14 11:00) → clock starts Wed 09:00.
- Nowruz 1405/01/01–04 fully closed; day before 1405/01/12.
- 1405/01/25 (Tue 2026-04-14): the day before the eval export. 1405/06/01 (Sun 2026-08-23): the day before the sample export.
- A holiday outside Farvardin (1405/08/24 = Sun 2026-11-15).
- Empty or reversed interval → 0.
- Naive start, end or both → `ValueError` (also for an empty or reversed interval, and through `business_hours_between`).

## Out of scope
- Holidays of other years (the brief gives 1405 only).
- Parsing Jalali timestamps from the CSV (that's ingest, spec 02).

## Acceptance
All tests in `backend/tests/test_sla.py` pass, and their expected values were verified independently of the code.
