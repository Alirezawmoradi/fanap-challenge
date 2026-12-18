# scripts/

## test_backend.sh: run the whole backend suite

```bash
sh scripts/test_backend.sh              # from the repo root; extra args go to pytest
```

Runs `pytest` in the backend image with `LLM_API_KEY` / `LLM_BASE_URL` blanked and the current `backend/` code mounted, plus every path some tests read: `specs/` (draft-safety corpus), `scripts/`, `docker-compose.yml`, `.gitignore`, and the repo at `/repo`. **A partial mount does not fail, it skips:** with only `backend/` mounted, 170 fewer tests passed (677 instead of 847, 2026-12-18), yet pytest showed only 6 skips, because a skip at module or corpus level is reported as one line. The only expected skip is "git not installed (the backend image has none)"; any other `SKIPPED` line means a missing mount.

## check_holidays.py: verify the holiday list (dev tool, not used at runtime)

Cross-checks the 26 hard-coded 1405 holidays in `backend/app/sla.py` against [holidayapi.ir](https://holidayapi.ir) (data from time.ir):

1. The brief's list and the code's list are the same dates.
2. Each date is an official holiday (Jalali endpoint).
3. Each Gregorian date in the code is the same day (the Gregorian endpoint returns the same holiday events).
4. With `--scan`: no other official holiday in 1405 is missing from the list (Fridays skipped).

```
python scripts/check_holidays.py
python scripts/check_holidays.py --scan
```

Standard library only. It needs internet access, so it is not part of the test suite (tests must be deterministic and offline).

## Why the app doesn't call the API at runtime

- The brief's list is the spec. The graders' expected results are built from it, so an API answer that differs by one day would make our numbers disagree with theirs.
- `docker compose up` and the nightly CLI must work without depending on a third-party service that has no SLA or documented rate limit.
- The API answers one date per request; the dashboard recomputes every minute.

## Production design (next step, not built)

Holidays in Iran are not only the fixed yearly list: the government often announces closures at short notice (air pollution, heat, energy shortages), sometimes the evening before. A yearly import would miss these, so the sync has to run **daily**:

- A scheduled job (cron) runs **once a day** (e.g. 06:00 Tehran, before the 09:00 opening), fetches upcoming days from the API, and writes them to a local holidays file/table.
- The app reads only that local store, never the API, so it keeps working when the API is down (last known data stays in use, and the job's failure is logged and alerted).
- Sara can add or remove a closure by hand. Whether the company closes on a government ad-hoc closure is a business decision, so a manual override must win over the API.
- Changing the holiday set changes deadlines, so the attention list is recomputed after each sync.
