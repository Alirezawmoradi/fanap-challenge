"""Spec 04, decisions 15 and 17 (audit finding 1): Compose must pass the SLA through, never hard-code it."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"
PASS_THROUGH = "${URGENT_SLA_BUSINESS_HOURS:-2}"


def _sla_values() -> list[str]:
    if not COMPOSE.exists():  # inside the backend image the compose file isn't there
        pytest.skip(f"{COMPOSE} not found")
    text = COMPOSE.read_text(encoding="utf-8")
    return re.findall(r"^\s*-?\s*URGENT_SLA_BUSINESS_HOURS\s*[:=]\s*(.*?)\s*$", text, flags=re.MULTILINE)


def test_compose_passes_the_sla_through_with_the_brief_default() -> None:
    values = _sla_values()
    assert values == [PASS_THROUGH], f"expected exactly one line with {PASS_THROUGH}, got {values}"


def test_compose_never_hard_codes_a_number() -> None:
    for value in _sla_values():
        assert not re.fullmatch(r"""["']?\s*[0-9.]+\s*["']?""", value), f"hard-coded SLA: {value}"
