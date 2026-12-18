"""Spec 05, decisions 9, 10, 17 and 18: the content-keyed LLM cache and the read-only seed.

Only validated classifications are stored, never message text. Every test uses tmp_path: nothing
here touches the real cache or the committed seed.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from app.llm import Classification
from app.llm_cache import LLMCache, cache_key
from tests.test_dedup import M9D7, M755, M827, MC68  # real resend pairs from the exports

MODEL = "nvidia/nemotron-3.5-super-vl:free"
PAY_HIGH = Classification("payment", "high")
DEL_LOW = Classification("delivery", "low")


# --- Key ----------------------------------------------------------------------------------------

def test_key_is_sha256_of_version_and_normalised_subject_and_body() -> None:
    # Literal values computed with plain hashlib, outside the code under test:
    # sha256("1\ncharged twice\ni was charged twice")
    assert cache_key("Charged twice", "I was charged twice") == (
        "ddbe53f851a7648aad4fcd728584b039a11d77515cb3938ea9c99732b27c4a18"
    )
    # Same text, normalised by comparison_key (case, spaces), gives the same key.
    assert cache_key("  CHARGED   twice ", "I was charged\ttwice") == cache_key("Charged twice", "I was charged twice")


def test_key_changes_with_the_prompt_version() -> None:
    # sha256("2\ncharged twice\ni was charged twice")
    assert cache_key("Charged twice", "I was charged twice", prompt_version=2) == (
        "bd9bcdfe5f4e981704d7e21a216b6c432ebc54602771b2c4c72163041c646435"
    )


def test_subject_and_body_cannot_run_into_each_other() -> None:
    # sha256("1\na b\nc") vs sha256("1\na\nb c")
    assert cache_key("a b", "c") == "558bdf1df88f5e529bd1396c9b6a16f1f6f0ef6b1b9a3c33bb67faad8fa40aee"
    assert cache_key("a", "b c") == "5be668714755b1d93321770e41262327c645808dbde69fb3185c65f9d48d7717"


def test_empty_subject_and_body_have_a_key() -> None:
    assert cache_key("", "") == "5a0a2b76858bf8cc147613f783d84cd22c0047d142ba0d9ce13fcedf953b57ed"  # sha256("1\n\n")


def test_real_resends_share_one_key() -> None:
    assert cache_key("tracking code", M755) == cache_key("tracking code", M9D7)  # Persian digits, extra spaces
    assert cache_key("", MC68) == cache_key("", M827)  # mid-word ZWNJ, Persian digits


def test_different_subject_or_body_gives_a_different_key() -> None:
    assert cache_key("Charged twice", "x") != cache_key("Charged once", "x")
    assert cache_key("s", "I was charged twice") != cache_key("s", "I was charged twice!")


def test_key_holds_no_text() -> None:
    assert re.fullmatch(r"[0-9a-f]{64}", cache_key("Only part of my order arrived", "BZ-609946"))


# --- Runtime cache --------------------------------------------------------------------------------

def test_missing_file_is_an_empty_cache_without_warning(tmp_path: Path) -> None:
    cache = LLMCache(tmp_path / "none.json", None)
    assert cache.get(cache_key("a", "b")) is None
    assert cache.warnings == []


def test_put_then_get_in_the_same_run(tmp_path: Path) -> None:
    cache = LLMCache(tmp_path / "c.json", None)
    k = cache_key("Charged twice", "I was charged twice")
    cache.put(k, PAY_HIGH, MODEL)
    assert cache.get(k) == (PAY_HIGH, "cache")


def test_saved_entries_are_read_by_the_next_run(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    k = cache_key("Charged twice", "I was charged twice")
    first = LLMCache(path, None)
    first.put(k, PAY_HIGH, MODEL)
    first.save()
    assert LLMCache(path, None).get(k) == (PAY_HIGH, "cache")
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "format": 1,
        "entries": {k: {"category": "payment", "severity": "high", "model": MODEL, "prompt_version": 1}},
    }


def test_null_severity_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    k = cache_key("s", "b")
    c = LLMCache(path, None)
    c.put(k, Classification("other", None), MODEL)
    c.save()
    assert LLMCache(path, None).get(k) == (Classification("other", None), "cache")


def test_the_file_holds_no_message_text(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    texts = [
        ("Only part of my order arrived", "Only one of the boxes from order BZ-609946 was delivered."),
        ("نمایش اشتباه نام", "اسم من توی صفحه فاکتور به شکل <script>window.__xss=1</script> نمایش داده میشه."),
    ]
    c = LLMCache(path, None)
    for s, b in texts:
        c.put(cache_key(s, b), DEL_LOW, MODEL)
    c.save()
    raw = path.read_text(encoding="utf-8")
    for fragment in ("Only part", "boxes", "BZ-609946", "609946", "نمایش", "اسم", "script", "xss"):
        assert fragment not in raw


@pytest.mark.parametrize(
    "bad",
    [Classification("shipping", "high"), Classification("payment", "urgent"), Classification("", None)],
)
def test_invalid_classifications_are_never_stored(tmp_path: Path, bad: Classification) -> None:
    with pytest.raises(ValueError):
        LLMCache(tmp_path / "c.json", None).put(cache_key("s", "b"), bad, MODEL)


@pytest.mark.parametrize("content", ["{{{ not json", "[]", '{"format": 1}', '{"format": 1, "entries": []}', '{"format": 2, "entries": {}}'])
def test_unreadable_file_is_an_empty_cache_with_a_warning(tmp_path: Path, content: str) -> None:
    path = tmp_path / "c.json"
    path.write_text(content, encoding="utf-8")
    cache = LLMCache(path, None)
    assert cache.get(cache_key("a", "b")) is None
    assert [w["code"] for w in cache.warnings] == ["llm_cache_unreadable"]


def test_bad_entries_are_skipped_and_good_ones_kept(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    good, bad1, bad2 = cache_key("g", "g"), cache_key("b1", "b1"), cache_key("b2", "b2")
    path.write_text(json.dumps({"format": 1, "entries": {
        good: {"category": "refund", "severity": "medium", "model": MODEL, "prompt_version": 1},
        bad1: {"category": "shipping", "severity": "high", "model": MODEL, "prompt_version": 1},
        bad2: "not an object",
    }}), encoding="utf-8")
    cache = LLMCache(path, None)
    assert cache.get(good) == (Classification("refund", "medium"), "cache")
    assert cache.get(bad1) is None and cache.get(bad2) is None
    assert [w["code"] for w in cache.warnings] == ["llm_cache_unreadable"]
    assert "2" in cache.warnings[0]["message"]  # says how many were skipped


def test_save_replaces_an_unreadable_file_with_a_valid_one(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text("{{{ not json", encoding="utf-8")
    cache = LLMCache(path, None)
    k = cache_key("s", "b")
    cache.put(k, DEL_LOW, MODEL)
    cache.save()
    assert LLMCache(path, None).get(k) == (DEL_LOW, "cache")


def test_save_creates_missing_folders(tmp_path: Path) -> None:
    path = tmp_path / "a" / "b" / "c.json"
    cache = LLMCache(path, None)
    cache.put(cache_key("s", "b"), DEL_LOW, MODEL)
    cache.save()
    assert path.exists()


def test_failed_save_keeps_the_old_file_and_never_raises(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "c.json"
    old_key = cache_key("old", "old")
    first = LLMCache(path, None)
    first.put(old_key, DEL_LOW, MODEL)
    first.save()
    before = path.read_bytes()

    second = LLMCache(path, None)
    second.put(cache_key("new", "new"), PAY_HIGH, MODEL)

    def boom(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    second.save()  # must not raise: a cache write failure never breaks the analysis
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["c.json"]  # no temp file left behind
    assert [w["code"] for w in second.warnings] == ["llm_cache_write_failed"]


def test_save_keeps_entries_from_the_file_it_loaded(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    a, b = cache_key("a", "a"), cache_key("b", "b")
    one = LLMCache(path, None)
    one.put(a, DEL_LOW, MODEL)
    one.save()
    two = LLMCache(path, None)
    two.put(b, PAY_HIGH, MODEL)
    two.save()
    three = LLMCache(path, None)
    assert three.get(a) == (DEL_LOW, "cache") and three.get(b) == (PAY_HIGH, "cache")


def test_no_path_means_memory_only(tmp_path: Path) -> None:
    cache = LLMCache(None, None)
    k = cache_key("s", "b")
    cache.put(k, DEL_LOW, MODEL)
    assert cache.get(k) == (DEL_LOW, "cache")
    cache.save()  # no-op, no error
    assert list(tmp_path.iterdir()) == []


# --- Seed -------------------------------------------------------------------------------------------

def _write(path: Path, entries: dict) -> None:
    path.write_text(json.dumps({"format": 1, "entries": entries}), encoding="utf-8")


def _entry(category: str, severity: str | None) -> dict:
    return {"category": category, "severity": severity, "model": MODEL, "prompt_version": 1}


def test_seed_hit_says_seed(tmp_path: Path) -> None:
    seed = tmp_path / "seed.json"
    k = cache_key("Charged twice", "I was charged twice")
    _write(seed, {k: _entry("payment", "high")})
    assert LLMCache(tmp_path / "c.json", seed).get(k) == (PAY_HIGH, "seed")


def test_runtime_cache_wins_over_the_seed(tmp_path: Path) -> None:
    seed, path = tmp_path / "seed.json", tmp_path / "c.json"
    k = cache_key("s", "b")
    _write(seed, {k: _entry("payment", "high")})
    _write(path, {k: _entry("delivery", "low")})
    assert LLMCache(path, seed).get(k) == (DEL_LOW, "cache")


def test_the_seed_is_never_written_or_copied(tmp_path: Path) -> None:
    seed, path = tmp_path / "seed.json", tmp_path / "c.json"
    seed_key, new_key = cache_key("seed", "seed"), cache_key("new", "new")
    _write(seed, {seed_key: _entry("payment", "high")})
    before = seed.read_bytes()
    cache = LLMCache(path, seed)
    cache.put(new_key, DEL_LOW, MODEL)
    cache.save()
    assert seed.read_bytes() == before
    assert list(json.loads(path.read_text(encoding="utf-8"))["entries"]) == [new_key]


def test_missing_seed_is_silently_empty(tmp_path: Path) -> None:
    cache = LLMCache(tmp_path / "c.json", tmp_path / "no-seed.json")
    assert cache.get(cache_key("a", "b")) is None
    assert cache.warnings == []


def test_unreadable_seed_is_empty_with_a_warning(tmp_path: Path) -> None:
    seed = tmp_path / "seed.json"
    seed.write_text("{{{ not json", encoding="utf-8")
    cache = LLMCache(tmp_path / "c.json", seed)
    assert cache.get(cache_key("a", "b")) is None
    assert [w["code"] for w in cache.warnings] == ["llm_seed_unreadable"]
