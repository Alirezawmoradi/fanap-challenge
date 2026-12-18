"""Spec 07, decision 1: `attention_candidates` in the analyze response and `POST /api/attention-times`.

The live refresh recomputes business time from candidates the upload returned, with no LLM.
SLA is 120 business minutes (conftest). Times are UTC; Tehran = UTC+03:30, so 09:00 Tehran = 05:30Z.
Weekdays were checked with Python's `date.strftime('%a')`; 2026-11-15 (Sun) is 1405/08/24, a brief holiday.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.analysis import analyze
from app.api import app

client = TestClient(app)
BACKEND_DIR = Path(__file__).resolve().parents[1]

# --- attention_candidates (analyze response) ---------------------------------------------------

# Mon 2026-10-26. Rows (index = position in messages[]):
# 0 H1  high, unanswered                        -> candidate
# 1 H2  high, answered 07:30; its resend R2 was answered earlier (06:45) -> candidate, first answer 06:45
# 2 R2  resend of H2                            -> not a candidate (resend)
# 3 H3  high, unanswered; its resend R3 answered 09:00 -> candidate, first answer 09:00
# 4 R3  resend of H3                            -> not a candidate
# 5 L1  not high                                -> not a candidate
# 6 U1  high, unreadable received_at            -> candidate, received_at null
# 7 MD  high (customer C6)                      -> candidate
# 8 MD  high, same message_id, other customer   -> candidate, kept apart by row
CANDIDATES_CSV = """\
message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint
H1,C1,app,2026-10-26T06:00:00Z,,Charged twice,I was charged twice for my order.,,low
H2,C2,app,2026-10-26T06:00:00Z,2026-10-26T07:30:00Z,Charged twice,I was charged twice for my order.,,low
R2,C2,app,2026-10-26T06:20:00Z,2026-10-26T06:45:00Z,Charged twice,I was charged twice for my order.,,low
H3,C3,app,2026-10-26T06:00:00Z,,Charged twice,I was charged twice for my order.,,low
R3,C3,app,2026-10-26T06:30:00Z,2026-10-26T09:00:00Z,Charged twice,I was charged twice for my order.,,low
L1,C4,app,2026-10-26T06:00:00Z,,Password,I forgot my password,,high
U1,C5,app,yesterday,,Charged twice,I was charged twice for my order.,,low
MD,C6,app,2026-10-26T06:00:00Z,,Charged twice,I was charged twice for my order.,,low
MD,C7,app,2026-10-26T06:10:00Z,,Charged twice,I was charged twice for my order.,,low
"""

EXPECTED_CANDIDATES = [
    {"row": 0, "message_id": "H1", "received_at": "2026-10-26T06:00:00Z", "first_answered_at": None},
    {"row": 1, "message_id": "H2", "received_at": "2026-10-26T06:00:00Z", "first_answered_at": "2026-10-26T06:45:00Z"},
    {"row": 3, "message_id": "H3", "received_at": "2026-10-26T06:00:00Z", "first_answered_at": "2026-10-26T09:00:00Z"},
    {"row": 6, "message_id": "U1", "received_at": None, "first_answered_at": None},
    {"row": 7, "message_id": "MD", "received_at": "2026-10-26T06:00:00Z", "first_answered_at": None},
    {"row": 8, "message_id": "MD", "received_at": "2026-10-26T06:10:00Z", "first_answered_at": None},
]


def _analyze(csv_text: str, now: str) -> dict:
    response = client.post(
        "/api/analyze",
        params={"now": now},
        files={"file": ("export.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200
    return response.json()


def test_candidates_are_high_originals_with_group_first_answer() -> None:
    body = _analyze(CANDIDATES_CSV, "2026-10-26T08:00:00Z")
    assert body["attention_candidates"] == EXPECTED_CANDIDATES


def test_candidates_do_not_depend_on_now() -> None:
    # An answer stamped after `now` is still listed: the candidate set is fixed per upload.
    early = _analyze(CANDIDATES_CSV, "2026-10-26T06:10:00Z")["attention_candidates"]
    late = _analyze(CANDIDATES_CSV, "2026-10-28T12:00:00Z")["attention_candidates"]
    assert early == late == EXPECTED_CANDIDATES


def test_candidate_row_points_at_its_message() -> None:
    body = _analyze(CANDIDATES_CSV, "2026-10-26T08:00:00Z")
    for c in body["attention_candidates"]:
        assert body["messages"][c["row"]]["message_id"] == c["message_id"]


def test_candidates_are_not_in_the_cli_contract(sample_csv: Path) -> None:
    report = analyze(sample_csv)
    assert set(report) == {"total_unique_messages", "category_counts", "urgent_message_ids", "messages"}


# --- POST /api/attention-times: results ------------------------------------------------------------

def _item(row: int = 0, received: str | None = "2026-10-26T06:00:00Z", answered: str | None = None) -> dict:
    return {"row": row, "message_id": f"M{row}", "received_at": received, "first_answered_at": answered}


def _times(now: str, items: list[dict]) -> dict:
    response = client.post("/api/attention-times", json={"now": now, "items": items})
    assert response.status_code == 200, response.text
    return response.json()


def _one(now: str, item: dict) -> tuple[bool, int | None]:
    result = _times(now, [item])["items"][0]
    return result["needs_attention"], result["business_minutes_left"]


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-10-26T07:00:00Z", (True, 60)),  # Mon 09:30 -> 10:30 Tehran: 60 min waited
        ("2026-10-26T08:00:00Z", (True, 0)),  # exactly 120 min: overdue, 0
        ("2026-10-26T08:01:00Z", (True, -1)),
        ("2026-10-26T08:00:59Z", (True, 0)),  # whole minutes, rounded down (spec 01)
    ],
)
def test_minutes_left_counts_business_minutes(now: str, expected: tuple[bool, int]) -> None:
    assert _one(now, _item()) == expected


def test_wednesday_1630_is_due_saturday_1030() -> None:
    # Wed 2026-10-28 16:30 Tehran (13:00Z) -> Sat 2026-10-31 10:30 Tehran (07:00Z): 30 + 90 = 120
    assert _one("2026-10-31T07:00:00Z", _item(received="2026-10-28T13:00:00Z")) == (True, 0)


def test_thursday_counts_nothing() -> None:
    # Wed 16:00 Tehran (12:30Z) -> Thu 13:30 Tehran: only Wed 16:00-17:00 counts
    assert _one("2026-10-29T10:00:00Z", _item(received="2026-10-28T12:30:00Z")) == (True, 60)


def test_holiday_counts_nothing() -> None:
    # Sat 2026-11-14 16:30 Tehran (13:00Z); Sun 11-15 is 1405/08/24 (holiday); Mon 10:00 Tehran (06:30Z)
    assert _one("2026-11-16T06:30:00Z", _item(received="2026-11-14T13:00:00Z")) == (True, 30)


@pytest.mark.parametrize(
    ("answered", "expected"),
    [
        ("2026-10-26T06:30:00Z", (False, None)),  # answered before now
        ("2026-10-26T07:00:00Z", (False, None)),  # answered exactly at now counts as answered
        ("2026-10-26T09:00:00Z", (True, 60)),  # answer stamped after now: still unanswered at now
    ],
)
def test_first_answer_against_now(answered: str, expected: tuple[bool, int | None]) -> None:
    assert _one("2026-10-26T07:00:00Z", _item(answered=answered)) == expected


def test_unknown_received_at_is_time_unknown() -> None:
    assert _one("2026-10-26T07:00:00Z", _item(received=None)) == (True, None)


def test_unknown_received_at_but_answered_is_not_in_the_list() -> None:
    assert _one("2026-10-26T07:00:00Z", _item(received=None, answered="2026-10-26T06:30:00Z")) == (False, None)


def test_response_keeps_order_rows_and_duplicate_ids_apart() -> None:
    items = [
        {"row": 8, "message_id": "MD", "received_at": "2026-10-26T06:10:00Z", "first_answered_at": None},
        {"row": 7, "message_id": "MD", "received_at": "2026-10-26T06:00:00Z", "first_answered_at": None},
    ]
    body = _times("2026-10-26T07:00:00Z", items)
    assert body["items"] == [
        {"row": 8, "message_id": "MD", "needs_attention": True, "business_minutes_left": 70},
        {"row": 7, "message_id": "MD", "needs_attention": True, "business_minutes_left": 60},
    ]


def test_now_is_echoed_in_utc() -> None:
    body = _times("2026-10-26T10:30:00+03:30", [_item()])
    assert body["now"] == "2026-10-26T07:00:00Z"
    assert body["items"][0]["business_minutes_left"] == 60


def test_browser_iso_with_milliseconds_is_accepted() -> None:
    # Date.prototype.toISOString() always writes milliseconds
    assert _times("2026-10-26T07:00:00.000Z", [_item()])["items"][0]["business_minutes_left"] == 60


def test_empty_items_is_valid() -> None:
    assert _times("2026-10-26T07:00:00Z", []) == {"now": "2026-10-26T07:00:00Z", "items": []}


def test_five_thousand_items_are_accepted() -> None:
    items = [_item(row=i) for i in range(5000)]
    assert len(_times("2026-10-26T07:00:00Z", items)["items"]) == 5000


# --- POST /api/attention-times: validation (422) ---------------------------------------------------

def _status(payload: object) -> int:
    return client.post("/api/attention-times", json=payload).status_code


GOOD_NOW = "2026-10-26T07:00:00Z"


@pytest.mark.parametrize(
    "now",
    [
        "2026-10-26T07:00:00",  # naive: no timezone
        "2026-10-26",  # date only
        "1405/08/04 10:30",  # Jalali
        "۲۰۲۶-۱۰-۲۶T07:00:00Z",  # Persian digits
        "yesterday",
        "",
        1793000000,  # a number, not an ISO string
        None,
    ],
)
def test_bad_now_is_422(now: object) -> None:
    assert _status({"now": now, "items": []}) == 422


@pytest.mark.parametrize("field", ["received_at", "first_answered_at"])
@pytest.mark.parametrize("value", ["2026-10-26T06:00:00", "1405/08/04 09:30", "yesterday", "", 1793000000])
def test_bad_item_timestamp_is_422(field: str, value: object) -> None:
    item = _item()
    item[field] = value
    assert _status({"now": GOOD_NOW, "items": [item]}) == 422


@pytest.mark.parametrize("row", [-1, "1", 1.5, True, None])
def test_bad_row_is_422(row: object) -> None:
    item = _item()
    item["row"] = row
    assert _status({"now": GOOD_NOW, "items": [item]}) == 422


@pytest.mark.parametrize("message_id", ["", None, 5])
def test_bad_message_id_is_422(message_id: object) -> None:
    item = _item()
    item["message_id"] = message_id
    assert _status({"now": GOOD_NOW, "items": [item]}) == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"items": []},  # now missing
        {"now": GOOD_NOW},  # items missing
        {"now": GOOD_NOW, "items": "x"},
        {"now": GOOD_NOW, "items": [], "extra": 1},  # extra top-level field
        {"now": GOOD_NOW, "items": [{**_item(), "category": "refund"}]},  # extra item field
        {"now": GOOD_NOW, "items": [{"row": 0, "message_id": "M0", "received_at": None}]},  # field missing
        [],
    ],
)
def test_bad_shape_is_422(payload: object) -> None:
    assert _status(payload) == 422


def test_more_than_five_thousand_items_is_422() -> None:
    items = [_item(row=i) for i in range(5001)]
    assert _status({"now": GOOD_NOW, "items": items}) == 422


def test_non_json_body_is_422() -> None:
    response = client.post(
        "/api/attention-times", content=b"not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


# --- No LLM: by construction and at runtime ---------------------------------------------------------

def test_attention_module_does_not_import_the_classifier_or_any_llm_code() -> None:
    code = (
        "import json, sys; import app.attention; "
        "print(json.dumps(sorted(m for m in sys.modules if m.startswith('app.') or m.split('.')[0] == 'httpx')))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=BACKEND_DIR, capture_output=True, text=True, check=True
    ).stdout
    loaded = set(json.loads(out))
    forbidden = {"app.classify", "app.llm", "app.drafts", "app.draft_safety", "app.analysis", "httpx"}
    assert "app.attention" in loaded
    assert loaded.isdisjoint(forbidden), sorted(loaded & forbidden)


def test_endpoint_works_while_every_llm_path_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    import dataclasses

    import httpx

    from app import classify, llm
    from app.config import get_settings

    # Built before the patches, with no injected transport: the real network path. The URL is
    # unroutable and only this object sees it; the endpoint's own settings still have no LLM.
    real_client = llm.LLMClient(dataclasses.replace(get_settings(), llm_base_url="http://llm.invalid/v1"))

    def boom(*_args, **_kwargs):
        raise AssertionError("attention-times must not reach the LLM")

    # The network transport, not httpx.Client.send: Starlette's TestClient is an httpx.Client
    # with its own (non-HTTPTransport) transport, so patching Client.send broke the test itself.
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", boom)
    monkeypatch.setattr(llm.LLMClient, "__init__", boom)
    monkeypatch.setattr(classify, "classify_rows", boom)

    # Sanity: the patches really cover the LLM's HTTP path, so this test fails if they ever stop.
    with pytest.raises(AssertionError, match="must not reach the LLM"):
        real_client.draft("system", "user", timeout=1.0, max_tokens=5)

    assert _one("2026-10-26T07:00:00Z", _item()) == (True, 60)


# --- Same numbers as the upload, on the real exports ------------------------------------------------

_DATA_DIRS = [Path(__file__).resolve().parents[2] / "data", Path("/data")]


def _data_file(name: str) -> Path:
    for d in _DATA_DIRS:
        if (d / name).is_file():
            return d / name
    pytest.skip(f"{name} not found in {', '.join(map(str, _DATA_DIRS))}")


@pytest.mark.parametrize(
    ("name", "now"),
    [("messages_sample.csv", "2026-08-24T07:00:00Z"), ("eval_messages.csv", "2026-04-15T07:00:00Z")],
)
def test_refresh_matches_the_upload_on_real_exports(name: str, now: str) -> None:
    body = _analyze(_data_file(name).read_text(encoding="utf-8"), now)
    candidates = body["attention_candidates"]
    times = _times(now, candidates)["items"]
    assert [t["row"] for t in times] == [c["row"] for c in candidates]
    for t in times:
        m = body["messages"][t["row"]]
        assert (t["needs_attention"], t["business_minutes_left"]) == (m["needs_attention"], m["business_minutes_left"])
    # every attention message of the upload is a candidate
    attention_rows = {i for i, m in enumerate(body["messages"]) if m["needs_attention"]}
    assert attention_rows == {t["row"] for t in times if t["needs_attention"]}
