"""Cross-check the hard-coded 1405 holidays against holidayapi.ir (data from time.ir).

Verification only: the app never calls this API at runtime (see scripts/README.md).

    python scripts/check_holidays.py          # check the 26 dates in sla.py
    python scripts/check_holidays.py --scan   # also scan every day of 1405 for holidays missing from the list

Standard library only, so it runs without the backend's dependencies.
Exit code 0 = everything matches, 1 = mismatches found, 2 = API unreachable.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

API = "https://holidayapi.ir"
SLA_FILE = Path(__file__).resolve().parent.parent / "backend" / "app" / "sla.py"

# The list exactly as the brief (README.md) gives it.
BRIEF_1405 = (
    "01/01 01/02 01/03 01/04 01/12 01/13 01/25 03/07 03/14 03/15 04/05 04/06 05/15 "
    "05/23 05/25 06/01 06/10 08/24 10/03 10/17 11/05 11/22 12/10 12/20 12/21 12/29"
).split()

# Lines in sla.py look like:  date(2026, 3, 21),  # 1405/01/01
ENTRY = re.compile(r"date\((\d{4}),\s*(\d{1,2}),\s*(\d{1,2})\),\s*#\s*1405/(\d{2})/(\d{2})")


def fetch(path: str, retries: int = 3) -> dict:
    url = f"{API}/{path}"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bazarcheh-holiday-check"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            if attempt == retries - 1:
                raise
            time.sleep(1 + attempt)
    raise RuntimeError("unreachable")


def holiday_events(data: dict) -> list[str]:
    return [e.get("description", "") for e in data.get("events", []) if e.get("is_holiday")]


def reason_events(data: dict) -> list[str]:
    """Holiday events other than the weekly Friday (a Friday is a holiday on its own)."""
    return [d for d in holiday_events(data) if d.strip() != "جمعه"]


def load_sla_entries() -> list[tuple[date, str]]:
    text = SLA_FILE.read_text(encoding="utf-8")
    return [(date(int(y), int(m), int(d)), f"{jm}/{jd}") for y, m, d, jm, jd in ENTRY.findall(text)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scan", action="store_true", help="scan all of 1405 for missing holidays")
    args = parser.parse_args()

    problems = 0
    entries = load_sla_entries()
    print(f"sla.py: {len(entries)} holiday entries; brief: {len(BRIEF_1405)} dates")

    in_code = {j for _, j in entries}
    for j in sorted(set(BRIEF_1405) ^ in_code):
        where = "brief only" if j in BRIEF_1405 else "sla.py only"
        print(f"  MISMATCH  1405/{j} is in {where}")
        problems += 1

    try:
        for g, j in sorted(entries):
            jal = fetch(f"jalali/1405/{j}")
            greg = fetch(f"gregorian/{g.year}/{g.month:02d}/{g.day:02d}")
            ok_holiday = bool(jal.get("is_holiday")) and bool(greg.get("is_holiday"))
            # Same day? Then both endpoints return the same holiday events.
            ok_conversion = holiday_events(jal) == holiday_events(greg)
            if not (ok_holiday and ok_conversion):
                status = "MISMATCH"
            elif not reason_events(jal):
                status = "FRI-ONLY"  # a holiday only because it is a Friday; the brief's reason isn't confirmed
            else:
                status = "ok"
            if status != "ok":
                problems += 1
            reason = "; ".join(holiday_events(jal)) or "(no holiday event)"
            print(f"  {status:8s}  1405/{j} = {g} {g:%a}  {reason}")
            if not ok_conversion:
                print(f"            jalali endpoint: {holiday_events(jal)}  gregorian endpoint: {holiday_events(greg)}")
            time.sleep(0.2)

        if args.scan:
            known = {g for g, _ in entries}
            day, end = date(2026, 3, 21), date(2027, 3, 20)  # 1405/01/01 .. 1405/12/29
            print("Scanning 1405 for official holidays not in the list (Fridays skipped)...")
            while day <= end:
                if day.weekday() != 4 and day not in known:  # 4 = Friday
                    data = fetch(f"gregorian/{day.year}/{day.month:02d}/{day.day:02d}")
                    if data.get("is_holiday"):
                        problems += 1
                        print(f"  MISSING   {day} {day:%a}  {'; '.join(holiday_events(data))}")
                    time.sleep(0.2)
                day += timedelta(days=1)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"API unreachable: {exc}")
        return 2

    print("all dates match" if problems == 0 else f"{problems} problem(s) found")
    return 0 if problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
