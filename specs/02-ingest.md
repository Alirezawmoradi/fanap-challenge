# Spec 02: ingest (reading the support export)

Status: approved.

## Goal
Load every message of the export, with correct UTC timestamps, without silently dropping or misreading any row. Anything that can't be read is kept and reported, never hidden.

## Findings this spec fixes
- Audit finding 6: Jalali timestamps become NaT. An unreadable `received_at` **drops the row** (sample: 35 of 652 messages missing from `out.json`, eval: 18 of 332). An unreadable `answered_at` makes the message look **unanswered**, which can create false urgent messages (sample 28, eval 14).

## Data facts (profiled from both exports)
| | sample (654 rows) | eval (333 rows) |
|---|---|---|
| `received_at`: ISO / Jalali Persian digits / Jalali Latin digits | 617 / 19 / 16 | 314 / 10 / 8 |
| `answered_at`: ISO / Jalali Persian / Jalali Latin / empty | 431 / 14 / 14 / 195 | 215 / 7 / 7 / 104 |
| fully blank rows | 2 | 1 |
| empty `message_id` in a non-blank row, duplicate `message_id` | 0, 0 | 0, 0 |

- Every Jalali value is `YYYY/MM/DD HH:MM`, year 1405, inside the export's date range. UTF-8, no BOM.
- Jalali = Tehran local time is supported by the data: on rows with one Jalali and one ISO timestamp (53 sample + 27 eval), the Tehran reading gives 0 answers before their message; a UTC reading would give 13 + 6.

## In scope
- `backend/app/ingest.py`: timestamp parsing, blank rows, keeping unreadable rows, warnings.
- `backend/app/normalize.py` (new): digit normalization (Persian `۰-۹` and Arabic-Indic `٠-٩` → Latin) and stripping invisible characters. Only what ingest needs; orders (finding 8) and dedup (finding 7) will reuse it.
- `backend/app/jalali.py` (new, or inside `normalize.py`; decided while coding): Jalali → Gregorian conversion.
- Minimal guard in `urgency.py`: a message whose `received_at` is unknown is `is_urgent: false` (otherwise the naive-datetime check from spec 01 would raise on `NaT` and fail the whole file).
- Warnings surfaced in the API response and on the CLI's stderr.

## Rules and decisions (with your answers)
1. **Jalali timestamps are Tehran local time** (Asia/Tehran, +03:30), converted to UTC. *(Q1: default)*
2. **Accepted formats** *(Q2: default)*:
   - ISO-8601 with `Z` or an offset. A single space instead of `T` is accepted (`2026-08-22 08:58:00Z`). *(Review fix (b), approved.)*
   - Jalali `YYYY/M/D HH:MM`, optional `:SS`, digits Latin, Persian or Arabic-Indic.
     - Month and day may have one or two digits (`1405/6/1`, `1405/06/01`). *(Review fix (b), approved.)*
     - Date and time are separated by one or more spaces. *(Review fix (b), approved.)*
     - Hour, minute and second stay two digits.
   - Surrounding whitespace and invisible characters (ZWNJ, ZWJ, RLM/LRM, NBSP, BOM) are tolerated.
   - Anything else is **unparseable** (rules 7 and 8).
3. **ISO without an offset** is read as UTC, like the rest of the export. *(Q3: default)*
4. **Jalali conversion: a general algorithm, no runtime dependency.** *(Q4)*
   - `jdatetime` is added as a **test-only** dependency.
   - A test compares our conversion with `jdatetime` on **every day from 1390/01/01 to 1420/12/end**.
   - A date that doesn't exist is unparseable. Examples: `1405/12/30` (1405 is not a leap year), `1405/07/31`, `1405/13/01`.
5. **Fully blank rows** are not messages. They are dropped, get no `messages[]` entry, and their count is reported as a warning. *(Q5: default)*
6. **A row with an empty `message_id` but other fields filled** is treated the same way: dropped and counted, because it can't appear in `messages[]` without an id. *(Q6: default)*
7. **Unparseable or empty `received_at`** *(Q7)*. An empty `received_at` in a row that isn't blank is as unknown as an unreadable one, so it is handled the same way. *(Decided while coding, approved.)*
   - The row is **kept** in `messages[]` (contract: one entry per message), with `received_at` unknown (NaT) and `is_urgent: false` (no clock can be computed).
   - A warning lists the message ids.
   - **A high-severity message with an unknown `received_at` must still appear in the attention list, flagged "time unknown". It must never disappear.** That part is frontend work, in a later spec; this spec only has to keep the row and make the "time unknown" state visible in the data (`received_at: null` in the API).
8. **Unparseable non-empty `answered_at`** (e.g. `-`, `pending`, garbage) *(Q8)*:
   - It is treated as **unanswered**, plus a warning listing the message ids.
   - Same principle as severity: a false alarm is cheaper than a hidden urgent message, so a junk value must not hide a message.
   - After this fix unparseable values should be rare, so the cost is small.
9. **Duplicate `message_id`**: both rows are kept (`messages[]` stays one entry per row) and a warning is added. *(Q9: default)*
10. **Shared normalization module** `app/normalize.py`. *(Q10: default)*
11. **Resends may have `answered_at < received_at`.** *(Q11)*
    - The data has 8 (sample) + 1 (eval) such rows. All are resends from the same customer, sent after the original was answered, and they carry the original's `answered_at`.
    - Ingest keeps both values **as they are** (no correction).
    - **The urgency spec must treat such a message as answered.**
12. **Where warnings go** *(Q12: default)*:
    - **API:** a new key `warnings` in the `/api/analyze` response: a list of objects (`code`, `message`, `message_ids`).
      - **Always present**, possibly empty (`[]` for a clean file), so the frontend never has to check whether the key exists. *(Decided while writing the tests, approved.)*
      - **`blank_rows`** has its **count in `message`** and `message_ids: []`, because blank rows have no id. *(Decided while writing the tests, approved.)*
    - **CLI:** `out.json` keys are **unchanged**, and the stdout line is unchanged. Warnings go to **stderr**.
13. **Interface.** `load_messages(source) -> DataFrame` keeps its signature for existing callers. A new function returns `(DataFrame, warnings)`, and `analyze()` uses it to pass warnings on.

## Edge cases (each one is a test)
- ISO `...Z`, ISO with `+03:30`, ISO without an offset (→ UTC).
- Jalali Latin digits `1405/06/01 23:20` → `2026-08-23T19:50:00Z`.
- Jalali Persian digits `۱۴۰۵/۰۵/۲۳ ۱۱:۵۲` → `2026-08-14T08:22:00Z`.
- Jalali Arabic-Indic digits, Jalali with `:SS`.
- Jalali with one-digit month/day (`1405/6/1 23:20`, also with Persian digits), with several spaces before the time.
- ISO with a space instead of `T`, with `Z` and with an offset.
- Still unparseable: no time, a three-digit month, no space between date and time, two spaces in ISO.
- Jalali after midnight Tehran that is still the previous day in UTC: `1405/01/22 00:33` → `2026-04-10T21:03:00Z`.
- Surrounding spaces, ZWNJ, RLM/LRM, NBSP around a timestamp.
- Invalid Jalali dates: `1405/12/30`, `1405/07/31`, `1405/13/01`, `1405/00/10`, hour `24:00`.
- Leap year: `1403/12/30` is valid. The expected value is checked against `jdatetime`.
- Conversion matches `jdatetime` on every day of 1390–1420.
- A fully blank row → dropped, counted in a warning. A row with only `message_id` empty → dropped, counted.
- Empty `received_at` in a non-blank row → row kept, `received_at` NaT, `bad_received_at` warning with its id.
- Unparseable `received_at` → row kept, `received_at` NaT, `is_urgent: false`, warning with its id. `analyze()` and the CLI don't crash.
- Unparseable `answered_at` (`-`, `pending`) → unanswered, warning with its id.
- Duplicate `message_id` → both kept, warning.
- `answered_at < received_at` → both values kept as they are.
- CLI on a file with a blank row and a bad timestamp: `out.json` keys unchanged, stdout line unchanged, warnings on stderr.
- **Real data:** both exports load with all 652 + 332 non-blank rows, 0 NaT in `received_at`, and 0 NaT in a non-empty `answered_at`. The test looks for the files in the repo's `data/` and in `/data` (Docker), and **skips (does not fail)** when neither is found.
- Existing tests in `test_ingest.py`, `test_analysis.py` and `test_api.py` stay unchanged and pass. *(Q14: default)*

## Out of scope
- Treating resends with `answered_at < received_at` as answered: urgency spec.
- Dedup ordering: a message with an unknown `received_at` sorts last, so it can never be a group's original. Revisit in the dedup spec.
- Showing "time unknown" and the warnings in the UI: frontend spec.
- Order IDs and dedup normalization beyond the shared digit helper (findings 7 and 8).
- Holidays and years outside 1405 for business time (spec 01).

## Open points (resolved)
- **Test-only dependency:** `jdatetime` goes in `requirements.txt` with a `# test-only` comment (pytest is already there), so the comparison test also runs in Docker.
- **Warning codes:** `blank_rows`, `missing_message_id`, `bad_received_at`, `bad_answered_at`, `duplicate_message_id`.

## Acceptance
- All the tests above pass. Their expected values are checked independently: conversion against `jdatetime`, and the hand-picked examples by you.
- `python -m app.cli analyze` on the sample export writes 652 `messages[]` entries (was 617, measured), and on the eval export 332 (was 314, measured).
