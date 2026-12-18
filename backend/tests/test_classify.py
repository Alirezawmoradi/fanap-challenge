"""Spec 05: orchestration of classification (cache -> seed -> LLM -> rules), batching, budget,
failures, warnings, and the new API fields. Every LLM call goes to a fake transport.
"""
from __future__ import annotations

import itertools
import json
import re
from pathlib import Path

import httpx
import pandas as pd
import pytest

import app.classify as classify
from app.classify import RowResult, classify_rows
from app.config import CATEGORIES, get_settings
from app.llm import Classification, LLMClient
from app.llm_cache import LLMCache, cache_key
from tests.test_dedup import M9D7, M755

FAKE_KEY = "sk-or-v1-fake0000test0000secret0000"
OPENROUTER = "https://openrouter.ai/api/v1"
MODEL = "nvidia/nemotron-3.5-super-vl:free"


# --- Fakes ------------------------------------------------------------------------------------------

class FakeLLM:
    """Answers each request from ``answer(subject, body) -> (category, severity)``.

    ``failures`` maps a request index (0-based) to an httpx.Response, an exception, or a function
    that edits the result rows before they are sent back.
    """

    def __init__(self, answer=None, failures=None):
        self.answer = answer or (lambda subject, body: ("other", "low"))
        self.failures = failures or {}
        self.requests: list[list[tuple[str, str]]] = []
        self.timeouts: list[float] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        user = json.loads(request.content)["messages"][1]["content"]
        items = re.findall(r'<message i="(\d+)">\nsubject: (.*?)\nbody: (.*?)\n</message>', user, re.S)
        n = len(self.requests)
        self.requests.append([(s, b) for _, s, b in items])
        self.timeouts.append(request.extensions["timeout"]["read"])
        failure = self.failures.get(n)
        if isinstance(failure, (httpx.Response, Exception)):
            if isinstance(failure, Exception):
                raise failure
            return failure
        rows = []
        for i, s, b in items:
            category, severity = self.answer(s, b)
            rows.append({"i": int(i), "category": category, "severity": severity})
        if callable(failure):
            rows = failure(rows)
        content = json.dumps({"results": rows})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})

    @property
    def sizes(self) -> list[int]:
        return [len(r) for r in self.requests]


def _llm(monkeypatch, fake: FakeLLM | None = None) -> FakeLLM:
    """Configure an LLM and route every LLMClient that classify creates to the fake."""
    fake = fake or FakeLLM()
    monkeypatch.setenv("LLM_BASE_URL", OPENROUTER)
    monkeypatch.setenv("LLM_API_KEY", FAKE_KEY)
    monkeypatch.setenv("LLM_MODEL", MODEL)
    ticks = itertools.count(0, 100)  # the client's pacing clock: always far apart, never sleeps
    monkeypatch.setattr(
        classify, "LLMClient",
        lambda settings: LLMClient(settings, transport=httpx.MockTransport(fake), clock=lambda: next(ticks), sleep=lambda s: None),
    )
    return fake


def _df(*rows: tuple[str, str, str]) -> pd.DataFrame:
    return pd.DataFrame({"message_id": [r[0] for r in rows], "subject": [r[1] for r in rows], "body": [r[2] for r in rows]})


def _many(n: int) -> pd.DataFrame:
    return _df(*[(f"M{k}", "s", f"message number {k}") for k in range(n)])


def _by_number(subject: str, body: str) -> tuple[str, str]:
    k = int(body.rsplit(" ", 1)[1])
    return CATEGORIES[k % 6], "low"


def _cache_entries() -> dict:
    path = get_settings().llm_cache_path
    return json.loads(path.read_text(encoding="utf-8"))["entries"] if path.exists() else {}


def _fallbacks(warnings: list[dict]) -> list[tuple[str, list[str]]]:
    return [(w["reason"], w["message_ids"]) for w in warnings if w["code"] == "llm_fallback"]


CHARGED = ("M1", "Charged twice", "I was charged twice")          # rules: high; keywords: payment
PASSWORD = ("M2", "Password", "I forgot my password")             # rules: not high; keywords: account
THANKS = ("M3", "Thank you", "Just wanted to say thanks, my order arrived quickly and I am very happy.")  # keywords: delivery (wrong)


# --- A. Lookup order and keys -------------------------------------------------------------------------

def test_no_llm_configured_uses_rules_without_warnings() -> None:
    results, warnings = classify_rows(_df(CHARGED, PASSWORD), get_settings())
    assert results == [RowResult("payment", None, "rules"), RowResult("account", None, "rules")]
    assert warnings == []


def test_seed_answers_without_an_llm(monkeypatch, tmp_path: Path) -> None:
    seed = tmp_path / "seed.json"
    seed.write_text(json.dumps({"format": 1, "entries": {
        cache_key(THANKS[1], THANKS[2]): {"category": "other", "severity": "low", "model": MODEL, "prompt_version": 1},
    }}), encoding="utf-8")
    monkeypatch.setenv("LLM_SEED_PATH", str(seed))
    results, warnings = classify_rows(_df(THANKS, PASSWORD), get_settings())
    assert results == [RowResult("other", "low", "seed"), RowResult("account", None, "rules")]
    assert warnings == []


def test_runtime_cache_beats_seed_and_llm(monkeypatch, tmp_path: Path) -> None:
    fake = _llm(monkeypatch, FakeLLM(lambda s, b: ("account", "low")))
    seed = tmp_path / "seed.json"
    k = cache_key(CHARGED[1], CHARGED[2])
    seed.write_text(json.dumps({"format": 1, "entries": {k: {"category": "payment", "severity": "high", "model": MODEL, "prompt_version": 1}}}), encoding="utf-8")
    monkeypatch.setenv("LLM_SEED_PATH", str(seed))
    cache = LLMCache(get_settings().llm_cache_path, None)
    cache.put(k, Classification("refund", "medium"), MODEL)
    cache.save()
    results, _ = classify_rows(_df(CHARGED, PASSWORD), get_settings())
    assert results == [RowResult("refund", "medium", "cache"), RowResult("account", "low", "llm")]
    assert fake.requests == [[(PASSWORD[1], PASSWORD[2])]]  # only the uncached row is sent


def test_llm_answers_are_cached_for_the_next_run(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(lambda s, b: ("other", "low")))
    first, _ = classify_rows(_df(THANKS), get_settings())
    second, _ = classify_rows(_df(THANKS), get_settings())
    assert first == [RowResult("other", "low", "llm")]
    assert second == [RowResult("other", "low", "cache")]
    assert len(fake.requests) == 1
    assert list(_cache_entries()) == [cache_key(THANKS[1], THANKS[2])]


def test_same_text_in_one_run_is_sent_once(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(lambda s, b: ("payment", "high")))
    other_customer = ("M9", CHARGED[1], CHARGED[2])
    results, _ = classify_rows(_df(CHARGED, other_customer), get_settings())
    assert results == [RowResult("payment", "high", "llm")] * 2
    assert fake.sizes == [1]


def test_resend_variants_share_one_request_slot(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(lambda s, b: ("delivery", "low")))
    results, _ = classify_rows(_df(("A", "tracking code", M755), ("B", "tracking code", M9D7)), get_settings())
    assert results == [RowResult("delivery", "low", "llm")] * 2
    assert fake.sizes == [1]


def test_answers_follow_row_position_not_message_id(monkeypatch) -> None:
    _llm(monkeypatch, FakeLLM(lambda s, b: ("delivery", "low") if b == "first text" else ("refund", "medium")))
    results, _ = classify_rows(_df(("M1", "a", "first text"), ("M1", "b", "second text")), get_settings())
    assert results == [RowResult("delivery", "low", "llm"), RowResult("refund", "medium", "llm")]


# --- B. Batching ----------------------------------------------------------------------------------------

def test_65_messages_go_in_batches_of_30_30_5(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(_by_number))
    results, warnings = classify_rows(_many(65), get_settings())
    assert fake.sizes == [30, 30, 5]
    assert [r.category for r in results] == [CATEGORIES[k % 6] for k in range(65)]
    assert {r.source for r in results} == {"llm"}
    assert warnings == []


def test_cache_is_saved_after_each_batch_and_an_error_doesnt_stop_the_run(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(_by_number, failures={1: httpx.Response(500, text="boom")}))
    results, warnings = classify_rows(_many(65), get_settings())
    assert fake.sizes == [30, 30, 5]  # batch 3 is still sent after a 500
    assert [r.source for r in results] == ["llm"] * 30 + ["rules"] * 30 + ["llm"] * 5
    assert results[30] == RowResult("other", None, "rules")  # keyword fallback for "message number 30"
    assert len(_cache_entries()) == 35
    assert _fallbacks(warnings) == [("error", [f"M{k}" for k in range(30, 60)])]


# --- C. Failures ----------------------------------------------------------------------------------------

def test_429_stops_the_run(monkeypatch) -> None:
    fake = _llm(monkeypatch, FakeLLM(_by_number, failures={0: httpx.Response(429, json={"error": {"message": "rate-limited"}})}))
    results, warnings = classify_rows(_many(65), get_settings())
    assert fake.sizes == [30]  # batches 2 and 3 are never sent
    assert {r.source for r in results} == {"rules"}
    assert _fallbacks(warnings) == [("rate_limited", [f"M{k}" for k in range(65)])]
    assert _cache_entries() == {}  # failed answers are never cached


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failure_stops_the_run(monkeypatch, status: int) -> None:
    fake = _llm(monkeypatch, FakeLLM(_by_number, failures={1: httpx.Response(status, json={"error": {"message": "bad key"}})}))
    results, warnings = classify_rows(_many(65), get_settings())
    assert fake.sizes == [30, 30]  # batch 3 is never sent
    assert [r.source for r in results] == ["llm"] * 30 + ["rules"] * 35
    assert _fallbacks(warnings) == [("auth", [f"M{k}" for k in range(30, 65)])]


def test_invalid_output_falls_back_for_that_batch_and_continues(monkeypatch) -> None:
    bad = httpx.Response(200, json={"choices": [{"message": {"content": "I cannot help."}, "finish_reason": "stop"}]})
    fake = _llm(monkeypatch, FakeLLM(_by_number, failures={0: bad}))
    results, warnings = classify_rows(_many(65), get_settings())
    assert fake.sizes == [30, 30, 5]
    assert [r.source for r in results] == ["rules"] * 30 + ["llm"] * 35
    assert _fallbacks(warnings) == [("invalid_output", [f"M{k}" for k in range(30)])]


def test_one_invalid_row_falls_back_alone_and_is_retried_next_run(monkeypatch) -> None:
    def break_row_1(rows):
        rows[1]["category"] = "shipping"
        return rows

    _llm(monkeypatch, FakeLLM(lambda s, b: ("other", "low"), failures={0: break_row_1}))
    results, warnings = classify_rows(_df(THANKS, PASSWORD), get_settings())
    assert results == [RowResult("other", "low", "llm"), RowResult("account", None, "rules")]
    assert _fallbacks(warnings) == [("invalid_output", ["M2"])]
    assert list(_cache_entries()) == [cache_key(THANKS[1], THANKS[2])]

    again = _llm(monkeypatch, FakeLLM(lambda s, b: ("account", "low")))
    results, _ = classify_rows(_df(THANKS, PASSWORD), get_settings())
    assert again.requests == [[(PASSWORD[1], PASSWORD[2])]]
    assert results == [RowResult("other", "low", "cache"), RowResult("account", "low", "llm")]


def test_one_warning_per_reason_in_order_of_first_occurrence(monkeypatch) -> None:
    def break_row_1(rows):
        rows[1]["category"] = "shipping"
        return rows

    _llm(monkeypatch, FakeLLM(_by_number, failures={0: break_row_1, 1: httpx.Response(429)}))
    _, warnings = classify_rows(_many(65), get_settings())
    assert _fallbacks(warnings) == [
        ("invalid_output", ["M1"]),
        ("rate_limited", [f"M{k}" for k in range(30, 65)]),
    ]


def test_fallback_warning_shape(monkeypatch) -> None:
    _llm(monkeypatch, FakeLLM(failures={0: httpx.Response(429)}))
    _, warnings = classify_rows(_df(CHARGED, PASSWORD, THANKS), get_settings())
    [w] = warnings
    assert w["code"] == "llm_fallback"
    assert w["reason"] == "rate_limited"
    assert w["message_ids"] == ["M1", "M2", "M3"]
    assert "3" in w["message"]
    assert FAKE_KEY not in json.dumps(warnings)


def test_rows_sharing_a_text_all_get_the_fallback_id(monkeypatch) -> None:
    _llm(monkeypatch, FakeLLM(failures={0: httpx.Response(500)}))
    _, warnings = classify_rows(_df(CHARGED, ("M9", CHARGED[1], CHARGED[2])), get_settings())
    assert _fallbacks(warnings) == [("error", ["M1", "M9"])]


# --- D. Budget ----------------------------------------------------------------------------------------

class BudgetClock:
    def __init__(self, *times: float):
        self.times = list(times)

    def __call__(self) -> float:
        return self.times.pop(0)


def test_dashboard_budget_shortens_timeouts_then_stops(monkeypatch) -> None:
    # classify_rows reads its clock once at the start and once before each batch it would send.
    # Start t=0; batch 1 at t=0 (90 s left -> timeout min(90, 60) = 60); batch 2 at t=50
    # (40 s left -> timeout 40); batch 3 at t=95 (budget gone -> not sent).
    fake = _llm(monkeypatch, FakeLLM(_by_number))
    results, warnings = classify_rows(_many(65), get_settings(), budget_seconds=90, clock=BudgetClock(0, 0, 50, 95))
    assert fake.sizes == [30, 30]
    assert fake.timeouts == [60.0, 40.0]
    assert [r.source for r in results] == ["llm"] * 60 + ["rules"] * 5
    assert _fallbacks(warnings) == [("budget", [f"M{k}" for k in range(60, 65)])]


def test_no_batch_starts_with_less_than_15_seconds_left(monkeypatch) -> None:
    # Start t=0; batch 1 at t=0 (sent); before batch 2 at t=80 only 10 s are left, under the 15 s
    # minimum (about 2x the measured 6.7 s per batch): a request now would almost surely time out
    # and waste one of the 50 daily requests, so it is not sent and the rest falls back.
    fake = _llm(monkeypatch, FakeLLM(_by_number))
    results, warnings = classify_rows(_many(65), get_settings(), budget_seconds=90, clock=BudgetClock(0, 0, 80))
    assert fake.sizes == [30]
    assert [r.source for r in results] == ["llm"] * 30 + ["rules"] * 35
    assert _fallbacks(warnings) == [("budget", [f"M{k}" for k in range(30, 65)])]


def test_cli_has_no_budget(monkeypatch) -> None:
    def no_clock() -> float:
        raise AssertionError("the clock must not be read without a budget")

    fake = _llm(monkeypatch, FakeLLM(_by_number))
    results, warnings = classify_rows(_many(65), get_settings(), budget_seconds=None, clock=no_clock)
    assert fake.sizes == [30, 30, 5]
    assert fake.timeouts == [60.0, 60.0, 60.0]
    assert warnings == []


def test_cache_hits_need_no_budget(monkeypatch) -> None:
    _llm(monkeypatch, FakeLLM(lambda s, b: ("other", "low")))
    classify_rows(_df(THANKS), get_settings())
    fake = _llm(monkeypatch, FakeLLM())
    results, warnings = classify_rows(_df(THANKS), get_settings(), budget_seconds=90, clock=BudgetClock(0))
    assert results == [RowResult("other", "low", "cache")]
    assert fake.requests == [] and warnings == []


# --- E. Cache warnings pass through ---------------------------------------------------------------

def test_unreadable_cache_warns_and_classification_continues(monkeypatch) -> None:
    path = get_settings().llm_cache_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{{{ not json", encoding="utf-8")
    results, warnings = classify_rows(_df(PASSWORD), get_settings())
    assert results == [RowResult("account", None, "rules")]
    assert [w["code"] for w in warnings] == ["llm_cache_unreadable"]


# --- F. Analysis, API and CLI ---------------------------------------------------------------------

CSV_HEADER = "message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint\n"
NOW = "2026-08-24T07:00:00Z"


def _csv(tmp_path: Path, rows: str) -> Path:
    p = tmp_path / "export.csv"
    p.write_text(CSV_HEADER + rows, encoding="utf-8")
    return p


def _analyze(path: Path):
    from app.analysis import analyze_with_warnings, parse_now

    report, warnings = analyze_with_warnings(path, now=parse_now(NOW), include_details=True)
    return {m["message_id"]: m for m in report["messages"]}, warnings


def test_api_fields_source_llm_severity_and_disagreement(monkeypatch, tmp_path: Path) -> None:
    answers = {"Charged twice": ("payment", "medium"), "Password": ("account", "high"), "Do you deliver on weekends?": ("delivery", "low")}
    _llm(monkeypatch, FakeLLM(lambda s, b: answers[s]))
    path = _csv(tmp_path, (
        "M1,C1,app,2026-08-22T05:30:00Z,,Charged twice,I was charged twice,,low\n"
        "M2,C2,app,2026-08-22T05:30:00Z,,Password,I forgot my password,,low\n"
        "M3,C3,app,2026-08-22T05:30:00Z,,Do you deliver on weekends?,Do you deliver to Ahvaz on weekends and public holidays?,,low\n"
        "M5,C1,app,2026-08-22T06:00:00Z,,Charged twice,I was charged twice,,low\n"   # resend of M1
    ))
    m, _ = _analyze(path)
    pick = lambda x: (x["category"], x["category_source"], x["severity_llm"], x["high_severity"], x["severity_disagreement"])
    assert pick(m["M1"]) == ("payment", "llm", "medium", True, True)    # rules high, model medium
    assert pick(m["M2"]) == ("account", "llm", "high", True, False)     # model high, rules not: not flagged
    assert pick(m["M3"]) == ("delivery", "llm", "low", False, False)
    assert m["M5"]["duplicate_of"] == "M1"
    assert pick(m["M5"]) == pick(m["M1"])                               # resend copies the original


def test_api_fields_on_rules_fallback(monkeypatch, tmp_path: Path) -> None:
    _llm(monkeypatch, FakeLLM(failures={0: httpx.Response(429)}))
    path = _csv(tmp_path, "M1,C1,app,2026-08-22T05:30:00Z,,Charged twice,I was charged twice,,low\n")
    m, warnings = _analyze(path)
    assert (m["M1"]["category_source"], m["M1"]["severity_llm"], m["M1"]["high_severity"], m["M1"]["severity_disagreement"]) == (
        "rules", None, True, False,
    )
    assert _fallbacks(warnings) == [("rate_limited", ["M1"])]


def test_api_passes_the_90_second_budget(monkeypatch, sample_csv: Path) -> None:
    from fastapi.testclient import TestClient

    import app.api as api

    seen: dict = {}

    def spy(source, now=None, settings=None, include_details=False, llm_budget_seconds=None):
        seen["budget"] = llm_budget_seconds
        return {"total_unique_messages": 0, "category_counts": {}, "urgent_message_ids": [], "messages": []}, []

    monkeypatch.setattr(api, "analyze_with_warnings", spy)
    with sample_csv.open("rb") as fh:
        assert TestClient(api.app).post("/api/analyze", files={"file": ("e.csv", fh, "text/csv")}).status_code == 200
    assert seen["budget"] == 90


def test_api_returns_200_with_fallback_warnings(monkeypatch, sample_csv: Path) -> None:
    from fastapi.testclient import TestClient

    from app.api import app

    _llm(monkeypatch, FakeLLM(failures={0: httpx.Response(429)}))
    with sample_csv.open("rb") as fh:
        r = TestClient(app).post("/api/analyze", params={"now": "2026-10-26T12:00:00Z"}, files={"file": ("e.csv", fh, "text/csv")})
    assert r.status_code == 200
    assert [w["reason"] for w in r.json()["warnings"] if w["code"] == "llm_fallback"] == ["rate_limited"]


def test_cli_has_no_budget_and_keeps_its_contract(monkeypatch, tmp_path: Path, capsys) -> None:
    import app.cli as cli

    seen: dict = {}
    real = cli.analyze_with_warnings

    def spy(*args, **kwargs):
        seen["budget"] = kwargs.get("llm_budget_seconds")
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "analyze_with_warnings", spy)
    _llm(monkeypatch, FakeLLM(failures={0: httpx.Response(429)}))
    src = _csv(tmp_path, "M1,C1,app,2026-08-22T05:30:00Z,,Charged twice,I was charged twice,,low\n")
    out = tmp_path / "out.json"
    assert cli.main(["analyze", "--input", str(src), "--output", str(out), "--now", NOW]) == 0
    assert seen["budget"] is None
    report = json.loads(out.read_text(encoding="utf-8"))
    assert set(report) == {"total_unique_messages", "category_counts", "urgent_message_ids", "messages"}
    assert set(report["messages"][0]) == {"message_id", "category", "is_urgent", "order_ref", "duplicate_of"}
    captured = capsys.readouterr()
    assert "warning [llm_fallback]" in captured.err
    assert "M1" in captured.err
    assert captured.out.startswith(f"wrote {out}: 1 unique messages, ")


def test_transitional_message_id_path_is_gone() -> None:
    import app.llm as llm

    assert not hasattr(llm, "MessageToClassify")
    assert not hasattr(llm.LLMClient, "classify")
