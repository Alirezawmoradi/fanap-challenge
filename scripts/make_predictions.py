"""Make and check predictions.csv from the CLI's out.json for the eval export. Not part of the app.

    # 1. the CLI (contract command), eval export, seed on, now = eval export time (data/EXPORT_INFO.txt)
    docker compose run --rm backend python -m app.cli analyze \
        --input /data/eval_messages.csv --output /data/out_eval.json --now 2026-04-15T07:00:00Z
    # 2. convert, then check (plain Python, no app imports)
    python scripts/make_predictions.py make  data/out_eval.json predictions.csv
    python scripts/make_predictions.py check data/out_eval.json predictions.csv data/eval_messages.csv

The checker reads the raw eval CSV with the csv module, independently of the app's ingest.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from collections import Counter
from pathlib import Path

HEADER = ["message_id", "category", "is_urgent"]
CATEGORIES = {"delivery", "payment", "refund", "product_quality", "account", "other"}


def make(out_json: Path, dest: Path) -> None:
    report = json.loads(out_json.read_text(encoding="utf-8"))
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(HEADER)
    for m in report["messages"]:
        w.writerow([m["message_id"], m["category"], "true" if m["is_urgent"] else "false"])
    dest.write_bytes(buf.getvalue().encode("utf-8"))  # UTF-8, no BOM, LF
    print(f"wrote {dest}: {len(report['messages'])} rows")


def check(out_json: Path, pred: Path, eval_csv: Path) -> int:
    results: list[tuple[str, bool, str]] = []
    ok = lambda name, cond, detail="": results.append((name, bool(cond), detail))

    raw = pred.read_bytes()
    ok("UTF-8, no BOM", not raw.startswith(b"\xef\xbb\xbf"))
    try:
        text = raw.decode("utf-8")
        ok("decodes as UTF-8", True)
    except UnicodeDecodeError as exc:
        ok("decodes as UTF-8", False, str(exc))
        text = raw.decode("utf-8", errors="replace")
    rows = list(csv.reader(io.StringIO(text, newline="")))
    ok("header exactly message_id,category,is_urgent", rows and rows[0] == HEADER, repr(rows[0] if rows else None))
    body = rows[1:]
    ok("every row has 3 fields", all(len(r) == 3 for r in body))

    with eval_csv.open(encoding="utf-8", newline="") as fh:
        ev = [r for r in csv.DictReader(fh) if any((v or "").strip() for v in r.values())]
    ok("exactly 332 rows", len(body) == 332 == len(ev), f"predictions {len(body)}, non-blank eval rows {len(ev)}")
    pred_ids = Counter(r[0] for r in body)
    eval_ids = Counter(r["message_id"] for r in ev)
    ok("each message_id appears once", all(v == 1 for v in pred_ids.values()), str([k for k, v in pred_ids.items() if v > 1]))
    ok("ids match the eval file exactly", set(pred_ids) == set(eval_ids) and all(v == 1 for v in eval_ids.values()),
       f"missing {sorted(set(eval_ids) - set(pred_ids))[:5]}, extra {sorted(set(pred_ids) - set(eval_ids))[:5]}")
    ok("rows in eval file order", [r[0] for r in body] == [r["message_id"] for r in ev])
    cats = Counter(r[1] for r in body)
    ok("categories only from the 6", set(cats) <= CATEGORIES, str(dict(cats)))
    flags = Counter(r[2] for r in body)
    ok("is_urgent only lowercase true/false", set(flags) <= {"true", "false"}, str(dict(flags)))

    report = json.loads(out_json.read_text(encoding="utf-8"))
    by_id = {m["message_id"]: m for m in report["messages"]}
    true_ids = [r[0] for r in body if r[2] == "true"]
    ok("exactly 15 true", len(true_ids) == 15, str(len(true_ids)))
    ok("true ids == urgent_message_ids in out.json", set(true_ids) == set(report["urgent_message_ids"])
       and len(report["urgent_message_ids"]) == len(set(report["urgent_message_ids"])))
    ok("every true row is an original", all(by_id[i]["duplicate_of"] is None for i in true_ids))
    pred_cat = {r[0]: r[1] for r in body}
    dups = [(i, m["duplicate_of"]) for i, m in by_id.items() if m["duplicate_of"] is not None]
    bad = [(d, o) for d, o in dups if pred_cat[d] != pred_cat[o]]
    ok("resends carry their original's category", not bad, f"{len(dups)} resends, {len(bad)} differ {bad[:3]}")
    ok("matches out.json row for row", all(
        r[1] == by_id[r[0]]["category"] and (r[2] == "true") == by_id[r[0]]["is_urgent"] for r in body))

    for name, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    print(f"categories: {dict(sorted(cats.items()))}; is_urgent: {dict(flags)}; "
          f"unique {report['total_unique_messages']}; resends {len(dups)}")
    failed = sum(not p for _, p, _ in results)
    print("ALL CHECKS PASSED" if not failed else f"{failed} CHECK(S) FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    mode, *args = sys.argv[1:]
    if mode == "make":
        make(Path(args[0]), Path(args[1]))
    elif mode == "check":
        sys.exit(check(Path(args[0]), Path(args[1]), Path(args[2])))
    else:
        raise SystemExit("usage: make OUT_JSON DEST | check OUT_JSON PRED EVAL_CSV")
