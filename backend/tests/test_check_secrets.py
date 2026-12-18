"""scripts/check_secrets.py: the seed's cache keys and the cache tests' literal hashes are not secrets.

The seed (backend/app/llm_seed.json) is keyed by SHA-256 hex (spec 05, decision 10), so every key is
a 64-character hex run. Only those JSON keys in that one file are skipped: any other rule, and the
same text anywhere else, is still reported.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "check_secrets.py"
if not SCRIPT.exists():
    pytest.skip(f"{SCRIPT} not found (run with the repo mounted)", allow_module_level=True)

KEY_A = "007a4ef23585765cd331e8c34995320a8682b4437e99f8adf1c399e69c67f10e"
KEY_B = "00a2e6722d421cf1a81d7aadab4426bfd5d3d749cc88064c15343a15820d914e"
SEED_TEXT = (
    '{\n "format": 1,\n "entries": {\n'
    f'  "{KEY_A}": {{\n   "category": "account",\n   "severity": "low",\n   "model": "m",\n   "prompt_version": 1\n  }},\n'
    f'  "{KEY_B}": {{\n   "category": "refund",\n   "severity": null,\n   "model": "m",\n   "prompt_version": 1\n  }}\n'
    ' }\n}\n'
)


@pytest.fixture
def cs(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("check_secrets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    seed = tmp_path / "backend" / "app" / "llm_seed.json"
    seed.parent.mkdir(parents=True)
    monkeypatch.setattr(module, "SEED", seed)
    return module, seed


def _rules(found):
    return [(f.name, line, rule) for f, line, rule, _ in found]


def test_seed_json_keys_are_not_flagged(cs) -> None:
    module, seed = cs
    seed.write_text(SEED_TEXT, encoding="utf-8")
    assert module.scan([seed]) == []


def test_the_same_keys_in_another_file_are_flagged(cs, tmp_path) -> None:
    module, _ = cs
    other = tmp_path / "other.json"
    other.write_text(SEED_TEXT, encoding="utf-8")
    assert _rules(module.scan([other])) == [("other.json", 4, "hex_run"), ("other.json", 10, "hex_run")]


def test_a_hex_value_in_the_seed_is_still_flagged(cs) -> None:
    module, seed = cs
    seed.write_text(SEED_TEXT.replace('"model": "m"', f'"model": "{KEY_B}"', 1), encoding="utf-8")
    assert _rules(module.scan([seed])) == [("llm_seed.json", 8, "hex_run")]


def test_other_rules_still_apply_to_the_seed(cs) -> None:
    module, seed = cs
    seed.write_text(SEED_TEXT.replace('"model": "m"', '"model": "sk-or-v1-abcdef123456"', 1), encoding="utf-8")
    assert _rules(module.scan([seed])) == [("llm_seed.json", 8, "sk-or")]


def test_a_key_of_another_length_in_the_seed_is_flagged(cs) -> None:
    module, seed = cs
    seed.write_text(SEED_TEXT.replace(KEY_A, KEY_A + "ab"), encoding="utf-8")
    assert _rules(module.scan([seed])) == [("llm_seed.json", 4, "hex_run")]


def test_cache_test_hashes_are_allowed(cs, tmp_path) -> None:
    module, _ = cs
    # The five literal cache_key values in backend/tests/test_llm_cache.py, checked by the user.
    assert module.scan([REPO / "backend" / "tests" / "test_llm_cache.py"]) == []


def test_the_committed_seed_passes(cs) -> None:
    module, _ = cs
    real = REPO / "backend" / "app" / "llm_seed.json"
    module.SEED = real
    assert len(real.read_text(encoding="utf-8")) > 0
    assert module.scan([real]) == []
