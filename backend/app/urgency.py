"""Urgency rule for the support dashboard (spec: specs/04-severity-urgency.md).

A message is urgent when it is high severity (decided from content, see severity.py; never from
`severity_hint`), still unanswered at ``now``, and has waited at least the SLA in business
minutes. Exactly the SLA counts as urgent. Minutes are whole integers, so the comparison is exact
and matches the `data-business-minutes-left` the UI shows (<= 0 = overdue).
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from .sla import business_minutes_between


def _missing(value: object) -> bool:
    return value is None or bool(pd.isna(value))


def business_minutes_left(received_at: datetime | None, now: datetime, sla_minutes: int) -> int | None:
    """SLA minus the business minutes waited: negative when overdue, 0 at exactly the SLA.

    ``None`` when ``received_at`` is unknown (spec 02, decision 7): no clock can run.
    """
    if _missing(received_at):
        return None
    return sla_minutes - business_minutes_between(received_at, now)


def is_answered(answered_at: datetime | None, now: datetime) -> bool:
    """Answered at ``now``. A late answer still counts; an answer stamped after ``now`` doesn't
    exist yet. An answer stamped before receipt counts as answered (decision 13)."""
    return not _missing(answered_at) and answered_at <= now


def is_urgent(
    high_severity: bool,
    received_at: datetime | None,
    answered_at: datetime | None,
    now: datetime,
    sla_minutes: int,
) -> bool:
    if not high_severity or is_answered(answered_at, now):
        return False
    left = business_minutes_left(received_at, now, sla_minutes)
    return left is not None and left <= 0
