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


# --- Spec 05, decisions 9 and 17: the runtime cache lives on a named volume ---

def _compose_text() -> str:
    if not COMPOSE.exists():
        pytest.skip(f"{COMPOSE} not found")
    return COMPOSE.read_text(encoding="utf-8")


def test_backend_cache_is_on_a_named_volume() -> None:
    text = _compose_text()
    assert re.search(r"^\s+LLM_CACHE_PATH:\s*/cache/llm_cache\.json\s*$", text, re.M)
    assert re.search(r"^\s+-\s*llm-cache:/cache\s*$", text, re.M)
    assert re.search(r"^volumes:\s*\n\s+llm-cache:", text, re.M)


def test_compose_does_not_override_the_seed() -> None:
    # The committed seed is in the image; graders without a key must get it (decision 10).
    assert "LLM_SEED_PATH" not in _compose_text()


def test_local_cache_folder_is_git_ignored() -> None:
    gitignore = COMPOSE.parent / ".gitignore"
    if not gitignore.exists():
        pytest.skip(f"{gitignore} not found")
    lines = [line.strip() for line in gitignore.read_text(encoding="utf-8").splitlines()]
    assert ".cache/" in lines or "backend/.cache/" in lines


# --- Spec 06, decisions 17 and 22: draft timeout passed through, draft cache on the same volume ---

def test_backend_passes_the_draft_timeout_through() -> None:
    text = _compose_text()
    assert re.search(r"^\s+LLM_DRAFT_TIMEOUT_SECONDS:\s*\$\{LLM_DRAFT_TIMEOUT_SECONDS:-\}\s*$", text, re.M)


def test_backend_draft_cache_is_on_the_cache_volume() -> None:
    text = _compose_text()
    assert re.search(r"^\s+LLM_DRAFT_CACHE_PATH:\s*/cache/draft_cache\.json\s*$", text, re.M)
