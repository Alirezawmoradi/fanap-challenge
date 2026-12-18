from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_upload(sample_csv: Path) -> None:
    with sample_csv.open("rb") as fh:
        response = client.post(
            "/api/analyze",
            params={"now": "2026-10-26T12:00:00Z"},
            files={"file": ("export.csv", fh, "text/csv")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["total_unique_messages"] == 3
    assert body["messages"][0]["received_at"] == "2026-10-26T08:00:00Z"


# --- Spec 02: warnings and unknown received_at in the API response ---

MESSY_CSV = """\
message_id,customer_id,channel,received_at,answered_at,subject,body,order_ref,severity_hint
M1,C1,app,2026-08-22T08:58:00Z,,Charged twice,I was charged twice,,high
,,,,,,,,
M2,C2,email,yesterday,,Charged twice,I was charged twice for BZ-1,,high
M3,C3,app,1405/05/31 10:00,pending,Password,I forgot my password,,low
"""


def _post(csv_text: str) -> dict:
    response = client.post(
        "/api/analyze",
        params={"now": "2026-08-24T07:00:00Z"},
        files={"file": ("export.csv", csv_text.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200
    return response.json()


def test_analyze_returns_warnings() -> None:
    body = _post(MESSY_CSV)
    by_code = {w["code"]: w for w in body["warnings"]}
    assert set(by_code) == {"blank_rows", "bad_received_at", "bad_answered_at"}
    assert by_code["bad_received_at"]["message_ids"] == ["M2"]
    assert by_code["bad_answered_at"]["message_ids"] == ["M3"]
    assert all(isinstance(w["message"], str) and w["message"] for w in body["warnings"])


def test_unknown_received_at_is_null_and_message_kept() -> None:
    body = _post(MESSY_CSV)
    m2 = next(m for m in body["messages"] if m["message_id"] == "M2")
    assert m2["received_at"] is None
    assert m2["is_urgent"] is False


def test_jalali_received_at_returned_as_utc_iso() -> None:
    body = _post(MESSY_CSV)
    m3 = next(m for m in body["messages"] if m["message_id"] == "M3")
    assert m3["received_at"] == "2026-08-22T06:30:00Z"  # 1405/05/31 10:00 Tehran
    assert m3["answered_at"] is None  # "pending" -> unanswered


def test_clean_export_has_empty_warnings(sample_csv: Path) -> None:
    body = _post(sample_csv.read_text(encoding="utf-8"))
    assert body["warnings"] == []


# --- Spec 04: detail fields and startup validation ---

def test_analyze_returns_severity_and_attention_fields() -> None:
    body = _post(MESSY_CSV)
    for m in body["messages"]:
        assert {"severity", "high_severity", "severity_hint", "needs_attention", "business_minutes_left"} <= set(m)
    m2 = next(m for m in body["messages"] if m["message_id"] == "M2")
    # "I was charged twice" with an unreadable received_at: in the list, time unknown
    assert (m2["needs_attention"], m2["business_minutes_left"]) == (True, None)


def test_api_does_not_start_with_an_invalid_sla(monkeypatch) -> None:
    import pytest

    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", "abc")
    with pytest.raises(ValueError, match="URGENT_SLA_BUSINESS_HOURS"):
        with TestClient(app):
            pass


# --- Spec 05, decision 19 (audit 9): drafts only on click, never prefetched on upload ---

def test_upload_never_prefetches_drafts(monkeypatch) -> None:
    import app.api as api
    import app.drafts as drafts

    # Record only that it was called: its arguments include Settings, whose repr holds the API key.
    # Spec 06, decision 26: prefetch() is gone, so the spy is on generate(), in both places it can be
    # reached from (the module, and the name api.py imported).
    calls: list[bool] = []
    monkeypatch.setattr(drafts, "generate", lambda *args, **kwargs: calls.append(True))
    monkeypatch.setattr(api, "generate", lambda *args, **kwargs: calls.append(True))
    # MESSY_CSV has an unanswered double charge (M1) that is overdue at `now`, so a prefetch
    # would have something to draft.
    body = _post(MESSY_CSV)
    assert "M1" in body["urgent_message_ids"]
    assert calls == []


# --- Spec 06: POST /api/draft (contract, decisions 12, 18, 26) ---

def test_prefetch_is_removed() -> None:
    import inspect

    import app.analysis as analysis
    import app.drafts as drafts

    assert not hasattr(drafts, "prefetch")
    assert not hasattr(analysis, "prefetch")
    for fn in (analysis.analyze, analysis.analyze_with_warnings):
        assert "prefetch_drafts" not in inspect.signature(fn).parameters


def _draft(payload: dict):
    return client.post("/api/draft", json=payload)


def test_draft_without_llm_is_200_blocked_not_configured() -> None:
    # conftest.py unsets LLM_BASE_URL: the graders' no-key setup.
    response = _draft({"message_id": "M1", "customer_id": "C1", "subject": "Charged twice",
                       "body": "I was charged twice for order BZ-598826."})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"message_id", "draft", "language", "blocked", "warnings"}
    assert body["message_id"] == "M1"
    assert (body["draft"], body["language"], body["blocked"]) == ("", "en", True)
    assert len(body["warnings"]) == 1 and body["warnings"][0].startswith("llm_not_configured: ")


def test_draft_language_is_detected_even_when_blocked() -> None:
    body = _draft({"message_id": "M1", "subject": "", "body": "سلام، سفارش من هنوز نرسیده."}).json()
    assert body["language"] == "fa" and body["blocked"] is True


@pytest.mark.parametrize("payload", [
    {"message_id": "M1"},
    {"message_id": "M1", "subject": None, "body": None},
    {"message_id": "M1", "customer_id": None, "subject": "", "body": ""},
])
def test_draft_with_missing_or_null_text_is_200_empty_message(payload) -> None:
    response = _draft(payload)
    assert response.status_code == 200
    body = response.json()
    assert body["blocked"] is True and body["draft"] == ""
    assert [w.split(":", 1)[0] for w in body["warnings"]] == ["empty_message"]


def test_draft_without_message_id_is_a_caller_error() -> None:
    assert _draft({"subject": "Hi", "body": "Where is my parcel?"}).status_code == 422


def test_unexpected_exception_is_200_internal_error(monkeypatch) -> None:
    import app.api as api

    def boom(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(api, "generate", boom)
    response = _draft({"message_id": "M9", "subject": "Charged twice", "body": "I was charged twice."})
    assert response.status_code == 200
    body = response.json()
    assert body["message_id"] == "M9"
    assert (body["draft"], body["blocked"], body["language"]) == ("", True, "en")
    assert [w.split(":", 1)[0] for w in body["warnings"]] == ["internal_error"]
    assert "unexpected" not in response.text  # no exception text reaches the client


def test_customer_id_is_accepted_and_not_passed_on(monkeypatch) -> None:
    import app.api as api

    seen: list[tuple] = []

    def spy(*args, **kwargs):
        seen.append(args + tuple(kwargs.values()))
        return {"message_id": "M1", "draft": "", "language": "en", "blocked": True, "warnings": ["llm_error: x"]}

    monkeypatch.setattr(api, "generate", spy)
    assert _draft({"message_id": "M1", "customer_id": "C_SECRET_CUST_9", "subject": "s", "body": "b"}).status_code == 200
    assert seen and "C_SECRET_CUST_9" not in repr(seen)
