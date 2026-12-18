"""Spec 05, decisions 7 and 10: full classification runs of the exports, then measurement. Not part of the app.

Run inside the backend container with the current code mounted (settings from the environment,
never from reading .env). The cache is the app's own (LLM_CACHE_PATH, the llm-cache volume):

    docker compose run --rm --no-deps -e PYTHONPATH=/app -v "$PWD/backend:/app" -v "$PWD:/repo" backend \
        python /repo/scripts/full_run.py plan|run|measure|heldout [--export sample|eval] <outdir>

plan     counts the uncached sample originals and the requests a run would send. Sends nothing.
run      classifies them through app.llm.LLMClient in batches of LLM_BATCH_SIZE, saving the cache
         after each batch. STOPS AT THE FIRST FAILED REQUEST of any kind (no retries: failed requests
         count against the free quota), and never sends more than --max-requests.
measure  offline: reads the cache only (no client is built), and scores the 313-message measurement
         set (one sample original per template) against specs/05-category-labels.md and
         specs/04-severity-labels.md, for the LLM and for the keyword baseline.
heldout  offline, run ONCE after the prompt is frozen (decision 7): the same scores on the templates
         that occur only in the eval export (never in the 313-message set). No prompt change follows.

seed     offline: writes backend/app/llm_seed.json (decision 10) from the runtime cache: one entry per
         distinct original text of BOTH exports, same format, no text. Refuses if any is missing.

plan/run take --export (default sample); measure always uses the sample. Neither the API key nor any request header is printed or written;
the run log holds no message text.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter
from pathlib import Path

from dry_run import _mask, _table, _unesc, _ws  # same template matching as the dry run

from app.classify import classify_keywords
from app.config import CATEGORIES, get_settings
from app.dedup import original_positions
from app.ingest import read_export
from app.llm_cache import LLMCache, cache_key
from app.severity import is_high_by_rules

REPO = Path(__file__).resolve().parent.parent
EXPORTS = {"sample": REPO / "data/messages_sample.csv", "eval": REPO / "data/eval_messages.csv"}


def sample_originals(export: str = "sample"):
    df, _ = read_export(EXPORTS[export])
    rows = [
        (df.at[i, "message_id"], "" if df.at[i, "subject"] is None else str(df.at[i, "subject"] or ""),
         "" if df.at[i, "body"] is None else str(df.at[i, "body"] or ""))
        for i, p in enumerate(original_positions(df)) if p is None
    ]
    return df, rows


def pending_groups(cache: LLMCache, rows) -> list[tuple[str, list[int]]]:
    groups: dict[str, list[int]] = {}
    for pos, (_, subject, body) in enumerate(rows):
        key = cache_key(subject, body)
        if cache.get(key) is None:
            groups.setdefault(key, []).append(pos)
    return list(groups.items())


def cmd_plan_or_run(a, settings, send: bool) -> None:
    _, rows = sample_originals(a.export)
    cache = LLMCache(settings.llm_cache_path, settings.llm_seed_path)
    groups = pending_groups(cache, rows)
    size = settings.llm_batch_size
    need = math.ceil(len(groups) / size)
    print(f"model={settings.llm_model} batch={size} timeout={settings.llm_timeout_seconds} "
          f"reasoning={settings.llm_reasoning} cache={settings.llm_cache_path}")
    print(f"{a.export} originals={len(rows)} distinct uncached texts={len(groups)} requests needed={need}")
    print("cache warnings:", [w["code"] for w in cache.warnings])
    if not send:
        return
    if need > a.max_requests:
        raise SystemExit(f"refusing: {need} requests needed, more than --max-requests {a.max_requests}")
    if not settings.llm_base_url or not settings.llm_api_key:
        raise SystemExit("LLM_BASE_URL / LLM_API_KEY not set in the environment")

    from app.llm import LLMClient

    client = LLMClient(settings)
    log: dict = {"model": settings.llm_model, "batch_size": size, "reasoning": settings.llm_reasoning,
                 "requests": [], "stopped": None}
    for n, first in enumerate(range(0, len(groups), size)):
        chunk = groups[first:first + size]
        t0 = time.monotonic()
        outcome = client.classify_batch([(rows[ps[0]][1], rows[ps[0]][2]) for _, ps in chunk])
        latency = round(time.monotonic() - t0, 2)
        invalid = [rows[ps[0]][0] for (_, ps), r in zip(chunk, outcome.results) if r is None] if not outcome.failure else []
        entry = {"request": n + 1, "texts": len(chunk), "latency_s": latency, "failure": outcome.failure,
                 "detail": outcome.detail, "invalid_rows": invalid}
        log["requests"].append(entry)
        print(json.dumps(entry, ensure_ascii=False))
        if outcome.failure:
            log["stopped"] = f"request {n + 1}: {outcome.failure} ({outcome.detail})"
            break
        for (key, _), r in zip(chunk, outcome.results):
            if r is not None:
                cache.put(key, r, settings.llm_model or "")
        cache.save()
    log["cache_warnings"] = cache.warnings
    a.outdir.mkdir(parents=True, exist_ok=True)
    (a.outdir / f"run-log-{a.export}.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    print("stopped:", log["stopped"], "| requests sent:", len(log["requests"]))


def measurement_set(df, rows):
    cats = _table(REPO / "specs/05-category-labels.md", r"\| \d+ \| ")
    sev = _table(REPO / "specs/04-severity-labels.md", r"\| (high|not high) \|")
    assert len(cats) == len(sev) == 377
    ids = {r[0]: r for r in rows}
    out = []
    for c, s in zip(cats, sev):
        subject = "" if c[5] == "*(blank subject)*" else _unesc(c[5])
        ex = _mask(_unesc(c[6]))[:40]
        hit = next((
            r for r in rows
            if _ws(r[1]) == _ws(subject) and (subject or _mask(r[2]).startswith(ex))
        ), None)
        if hit:
            out.append({"template": int(c[0]), "message_id": hit[0], "subject": hit[1], "body": hit[2],
                        "label": c[1], "high": s[0] == "high", "group": s[1]})
    return out


def cmd_measure(a, settings, heldout: bool = False) -> None:
    df, rows = sample_originals()
    items = measurement_set(df, rows)
    if heldout:
        in_sample = {m["template"] for m in items}
        edf, erows = sample_originals("eval")
        items = [m for m in measurement_set(edf, erows) if m["template"] not in in_sample]
    cache = LLMCache(settings.llm_cache_path, None)  # runtime cache only, never the seed
    res = []
    for m in items:
        hit = cache.get(cache_key(m["subject"], m["body"]))
        llm_cat, llm_sev = (hit[0].category, hit[0].severity) if hit else (None, None)
        res.append({**{k: m[k] for k in ("template", "message_id", "label", "high", "group")},
                    "llm": llm_cat, "llm_severity": llm_sev,
                    "keywords": classify_keywords(m["subject"], m["body"]),
                    "rules_high": is_high_by_rules(m["subject"], m["body"])})
    n = len(res)
    missing = [r["message_id"] for r in res if r["llm"] is None]

    def acc(col):
        per = {c: (sum(r[col] == c for r in res if r["label"] == c), sum(r["label"] == c for r in res)) for c in CATEGORIES}
        return sum(r[col] == r["label"] for r in res), per

    def confusion(col):
        cols = list(CATEGORIES) + (["(none)"] if col == "llm" and missing else [])
        return {t: {p: sum(r["label"] == t and (r[col] or "(none)") == p for r in res) for p in cols} for t in CATEGORIES}

    def sev(pred):
        tp = sum(pred(r) and r["high"] for r in res)
        fp = [r for r in res if pred(r) and not r["high"]]
        fn = [r for r in res if r["high"] and not pred(r)]
        return {"labelled_high": sum(r["high"] for r in res), "caught": tp, "false_high": len(fp), "missed": len(fn),
                "loud_false_high": sum(r["group"] == "LOUD" for r in fp),
                "false_high_templates": [(r["template"], r["group"]) for r in fp],
                "missed_templates": [(r["template"], r["group"]) for r in fn]}

    llm_ok, llm_per = acc("llm")
    kw_ok, kw_per = acc("keywords")
    report = {
        "n": n, "llm_missing_from_cache": missing,
        "category": {"llm": {"correct": llm_ok, "per_category": llm_per, "confusion": confusion("llm")},
                     "keywords": {"correct": kw_ok, "per_category": kw_per, "confusion": confusion("keywords")}},
        "severity": {"llm": sev(lambda r: r["llm_severity"] == "high"),
                     "rules": sev(lambda r: r["rules_high"]),
                     "rules_or_llm": sev(lambda r: r["rules_high"] or r["llm_severity"] == "high"),
                     "llm_severity_values": dict(Counter(str(r["llm_severity"]) for r in res))},
        "llm_category_errors": [(r["template"], r["message_id"], r["label"], r["llm"]) for r in res if r["llm"] != r["label"]],
        "rows": res,
    }
    a.outdir.mkdir(parents=True, exist_ok=True)
    (a.outdir / ("heldout.json" if heldout else "measurement.json")).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"{'held-out (eval-only templates)' if heldout else 'measurement'} set: {n} messages; missing from cache: {len(missing)}")
    print(f"category accuracy  LLM {llm_ok}/{n} = {llm_ok / n:.1%}   keywords {kw_ok}/{n} = {kw_ok / n:.1%}")
    for c in CATEGORIES:
        (lo, t), (ko, _) = llm_per[c], kw_per[c]
        print(f"  {c:<16} n={t:<3} LLM {lo}/{t} = {lo / max(t, 1):.0%}   keywords {ko}/{t} = {ko / max(t, 1):.0%}")
    for col in ("llm", "keywords"):
        conf = report["category"][col]["confusion"]
        heads = list(next(iter(conf.values())))
        print(f"confusion ({col}): rows = label, columns = predicted")
        print("  " + " " * 16 + " ".join(f"{h[:8]:>8}" for h in heads))
        for t, row in conf.items():
            print(f"  {t:<16}" + " ".join(f"{row[h]:>8}" for h in heads))
    for k, v in report["severity"].items():
        if k != "llm_severity_values":
            print(f"severity {k:<13} high labelled {v['labelled_high']}: caught {v['caught']}, missed {v['missed']}, "
                  f"false high {v['false_high']} (LOUD {v['loud_false_high']})")
    print("LLM severity values:", report["severity"]["llm_severity_values"])
    print("LLM category errors (template, id, label, llm):")
    for e in report["llm_category_errors"]:
        print("  ", e)
    for k in ("llm", "rules_or_llm"):
        print(f"severity {k}: false high {report['severity'][k]['false_high_templates']} missed {report['severity'][k]['missed_templates']}")


def cmd_seed(a, settings) -> None:
    cache = LLMCache(settings.llm_cache_path, None)
    keys: dict[str, None] = {}
    for export in EXPORTS:
        for _, subject, body in sample_originals(export)[1]:
            keys[cache_key(subject, body)] = None
    entries, missing = {}, 0
    for k in sorted(keys):
        hit = cache.get(k)
        if hit is None:
            missing += 1
            continue
        entries[k] = cache._entries[k]
    if missing:
        raise SystemExit(f"refusing: {missing} of {len(keys)} originals are not in the cache")
    out = REPO / "backend/app/llm_seed.json"
    out.write_text(json.dumps({"format": 1, "entries": entries}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.relative_to(REPO)}: {len(entries)} entries;",
          "models", dict(Counter(e["model"] for e in entries.values())),
          "prompt versions", dict(Counter(e["prompt_version"] for e in entries.values())))
    print("categories", dict(Counter(e["category"] for e in entries.values())),
          "severities", dict(Counter(str(e["severity"]) for e in entries.values())))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("plan", "run", "measure", "heldout", "seed"))
    ap.add_argument("--export", choices=tuple(EXPORTS), default="sample")
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--max-requests", type=int, default=22)
    a = ap.parse_args()
    settings = get_settings()
    if a.mode == "seed":
        cmd_seed(a, settings)
    elif a.mode in ("measure", "heldout"):
        cmd_measure(a, settings, heldout=a.mode == "heldout")
    else:
        cmd_plan_or_run(a, settings, send=a.mode == "run")


if __name__ == "__main__":
    main()
