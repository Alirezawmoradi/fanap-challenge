from __future__ import annotations

from pathlib import Path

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
    import app.analysis as analysis

    # Record only that it was called: its arguments include Settings, whose repr holds the API key.
    calls: list[bool] = []
    monkeypatch.setattr(analysis, "prefetch", lambda *args, **kwargs: calls.append(True))
    # MESSY_CSV has an unanswered double charge (M1) that is overdue at `now`, so a prefetch
    # would have something to draft.
    body = _post(MESSY_CSV)
    assert "M1" in body["urgent_message_ids"]
    assert calls == []
