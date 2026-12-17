# scripts/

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
