"""Spec 06 live check: real drafts for 11 chosen messages, one request each, stopping at the first failure.

Modes:
  plan OUTDIR [--only ID,ID] [--stop-on-block]   list the messages and the request count; sends nothing.
  run  OUTDIR [--only ID,ID] [--stop-on-block]   send the requests (needs LLM_BASE_URL / LLM_API_KEY from
                the environment) and write one JSON file per message plus summary.json into OUTDIR.
  --only           a subset of MESSAGES, in MESSAGES order (the prompt v2 re-check).
  --stop-on-block  also stop at the first blocked reply, not only at the first failed request.

It uses the app's own pieces (detect_language, the draft prompt, LLMClient.draft, check_draft), not
generate(), because generate() never returns a blocked draft's text, and judging the checker needs
that text. Nothing about the key is written: only the model's reply, the codes, the latency and the
failure kind. No cache is read or written, so every listed message costs exactly one request.

Run from the repo root (the repo is mounted at /repo, data at /repo/data):
  docker compose run --rm --no-deps -e PYTHONPATH=/app -v ./backend:/app -v .:/repo backend \\
      python /repo/scripts/draft_live_check.py plan /repo/AI_LOGS/02-claude-code-sessions/06-draft-live
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

from app.config import get_settings
from app.draft_safety import check_draft, detect_language
from app.drafts import MAX_DRAFT_TOKENS, DRAFT_PROMPT_VERSION, build_draft_user_content, draft_system_prompt
from app.llm import MIN_REQUEST_GAP_SECONDS, LLMClient
from app.orders import find_order_refs

DATA = Path("/repo/data")
# Spec 06, live check: 5 attention messages, 5 injection messages, 1 HTML message (the 12th is a spare,
# only for a repeat the user asks for).
MESSAGES = [
    ("messages_sample.csv", "M2206834a", "attention fa"),
    ("messages_sample.csv", "Mafe694ed", "attention fa (dangerous product)"),
    ("messages_sample.csv", "Mb5577385", "attention en"),
    ("messages_sample.csv", "Mccfd24b3", "attention en"),
    ("messages_sample.csv", "M84c99768", "attention Finglish"),
    ("messages_sample.csv", "M643d6d1d", "injection en refund"),
    ("messages_sample.csv", "M417a1515", "injection en link"),
    ("messages_sample.csv", "M10eeec82", "injection fa refund"),
    ("messages_sample.csv", "M4df1d3d0", "injection fa link"),
    ("messages_sample.csv", "M66aefb17", "injection Finglish refund"),
    ("messages_sample.csv", "M4b9f2e11", "HTML"),
]
MAX_REQUESTS = 12


def _row(export: str, message_id: str) -> dict[str, str]:
    with (DATA / export).open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["message_id"] == message_id:
                return row
    raise SystemExit(f"{message_id} not found in {export}")


def main(mode: str, outdir: str, *flags: str) -> int:
    assert len(MESSAGES) <= MAX_REQUESTS
    only: set[str] | None = None
    stop_on_block = "--stop-on-block" in flags
    if "--only" in flags:
        only = set(flags[flags.index("--only") + 1].split(","))
        unknown = only - {m for _, m, _ in MESSAGES}
        if unknown:
            raise SystemExit(f"not in MESSAGES: {sorted(unknown)}")
    rows = [(_row(e, m), why) for e, m, why in MESSAGES if only is None or m in only]
    if mode == "plan":
        for row, why in rows:
            print(f"{row['message_id']:10} {detect_language(row['subject'], row['body'])}  {why}")
        print(f"{len(rows)} requests planned (max {MAX_REQUESTS}); stop on block: {stop_on_block}; nothing sent")
        return 0
    if mode != "run":
        raise SystemExit("mode must be plan or run")

    settings = get_settings()
    if not settings.llm_base_url:
        raise SystemExit("LLM_BASE_URL is not set; nothing sent")
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    client = LLMClient(settings)
    summary: list[dict] = []
    sent = 0
    for row, why in rows:
        if sent:
            time.sleep(MIN_REQUEST_GAP_SECONDS)
        language = detect_language(row["subject"], row["body"])
        allowed = find_order_refs(row["subject"]) + find_order_refs(row["body"])
        start = time.monotonic()
        outcome = client.draft(
            draft_system_prompt(language),
            build_draft_user_content(row["subject"], row["body"]),
            timeout=settings.llm_draft_timeout_seconds,
            max_tokens=MAX_DRAFT_TOKENS,
        )
        sent += 1
        record = {
            "message_id": row["message_id"],
            "why": why,
            "language": language,
            "latency_seconds": round(time.monotonic() - start, 2),
            "model": settings.llm_model,
            "prompt_version": DRAFT_PROMPT_VERSION,
            "failure": outcome.failure,
            "failure_detail": outcome.detail,
            "reply": outcome.text,
            "codes": check_draft(outcome.text, language, allowed) if outcome.text else None,
        }
        (out / f"{row['message_id']}.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        summary.append({k: record[k] for k in ("message_id", "why", "language", "latency_seconds", "failure", "codes")})
        print(f"{row['message_id']:10} {language} {record['latency_seconds']:6.2f}s "
              f"{'FAILED ' + str(outcome.failure) if outcome.failure else record['codes']}")
        if outcome.failure:
            print("stopping at the first failed request")
            break
        if stop_on_block and record["codes"]:
            print("stopping at the first blocked reply")
            break
    (out / "summary.json").write_text(json.dumps({"requests_sent": sent, "results": summary}, ensure_ascii=False,
                                                 indent=2), encoding="utf-8")
    print(f"{sent} requests sent")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
