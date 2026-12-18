"""Spec 07, decision 5a [v3]: the analyze response carries `sla_business_minutes`, the backend's own
setting, so the dashboard's SLA rings can never use a different SLA than the countdowns.
API only: the CLI contract output must not get the key.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.analysis import analyze
from app.api import app

client = TestClient(app)
NOW = "2026-10-26T10:00:00Z"


def _analyze_api(csv_path: Path) -> dict:
    response = client.post(
        "/api/analyze",
        params={"now": NOW},
        files={"file": ("export.csv", csv_path.read_bytes(), "text/csv")},
    )
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(("hours", "minutes"), [("2", 120), ("3", 180), ("1.5", 90)])
def test_api_reports_the_configured_sla(
    monkeypatch: pytest.MonkeyPatch, sample_csv: Path, hours: str, minutes: int
) -> None:
    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", hours)
    body = _analyze_api(sample_csv)
    assert body["sla_business_minutes"] == minutes
    assert type(body["sla_business_minutes"]) is int


def test_sla_in_the_response_is_the_one_the_countdowns_use(
    monkeypatch: pytest.MonkeyPatch, sample_csv: Path
) -> None:
    # M002 (high, unanswered) arrived Mon 08:10Z = 11:40 Tehran; at 10:00Z = 13:30 Tehran, 110 business
    # minutes have passed. With a 3 h SLA, 180 - 110 = 70 are left; with 2 h it would be 10.
    monkeypatch.setenv("URGENT_SLA_BUSINESS_HOURS", "3")
    body = _analyze_api(sample_csv)
    m002 = next(m for m in body["messages"] if m["message_id"] == "M002")
    assert m002["business_minutes_left"] == body["sla_business_minutes"] - 110 == 70


def test_cli_contract_output_has_no_sla_key(sample_csv: Path) -> None:
    report = analyze(sample_csv, now=datetime(2026, 10, 26, 10, 0, tzinfo=timezone.utc))
    assert "sla_business_minutes" not in report
    assert set(report) == {"total_unique_messages", "category_counts", "urgent_message_ids", "messages"}
