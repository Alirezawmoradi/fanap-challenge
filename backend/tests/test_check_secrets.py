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

# Built at runtime so this file doesn't trip the scanner itself.
KEY_A = "ab" * 32
KEY_B = "cd" * 32
FAKE_OR_KEY = "sk-or-" + "v1-abcdef123456"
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
    assert _rules(module.scan([seed])) == [("llm_seed.json", 7, "hex_run")]


def test_other_rules_still_apply_to_the_seed(cs) -> None:
    module, seed = cs
    seed.write_text(SEED_TEXT.replace('"model": "m"', '"model": "' + FAKE_OR_KEY + '"', 1), encoding="utf-8")
    assert _rules(module.scan([seed])) == [("llm_seed.json", 7, "sk-or")]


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


# --- Which files: by default what git would publish; explicit paths otherwise -------------------------

import shutil
import subprocess
import types

GIT_CMD = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]


@pytest.fixture
def repo(cs, monkeypatch, tmp_path):
    """A fake repo root: a clean tracked file, an untracked file with a key, an ignored .env with a key."""
    module, _ = cs
    root = tmp_path / "repo"
    (root / "sub").mkdir(parents=True)
    (root / "clean.txt").write_text("nothing here\n", encoding="utf-8")
    (root / "sub" / "leak.md").write_text(f"oops {FAKE_OR_KEY}\n", encoding="utf-8")
    (root / ".env").write_text(f"LLM_API_KEY={FAKE_OR_KEY}\n", encoding="utf-8")
    monkeypatch.setattr(module, "ROOT", root)
    return module, root


def _fake_git(listing: bytes, calls: list, returncode: int = 0):
    def run(cmd, **kwargs):
        calls.append((cmd, kwargs.get("cwd")))
        if returncode:
            raise subprocess.CalledProcessError(returncode, cmd, output=b"", stderr=b"fatal: not a git repository")
        return subprocess.CompletedProcess(cmd, 0, stdout=listing, stderr=b"")
    return types.SimpleNamespace(run=run, CalledProcessError=subprocess.CalledProcessError)


def test_default_scans_what_git_would_publish(repo, monkeypatch, capsys) -> None:
    module, root = repo
    calls: list = []
    # .env is git-ignored, so git doesn't list it; a listed file deleted from disk is skipped.
    monkeypatch.setattr(module, "subprocess", _fake_git(b"clean.txt\0sub/leak.md\0deleted.txt\0", calls))
    assert module.main([]) == 1
    assert calls == [(GIT_CMD, root)]
    out = capsys.readouterr().out.replace("\\", "/")
    assert "sub/leak.md:1: sk-or" in out
    assert ".env" not in out and "deleted.txt" not in out


def test_default_clean_when_published_files_are_clean(repo, monkeypatch, capsys) -> None:
    module, _ = repo
    monkeypatch.setattr(module, "subprocess", _fake_git(b"clean.txt\0", []))
    assert module.main([]) == 0
    assert "clean: 1 file(s) scanned" in capsys.readouterr().out


def test_explicit_paths_scan_only_those_and_never_call_git(repo, monkeypatch, tmp_path, capsys) -> None:
    module, root = repo
    calls: list = []
    monkeypatch.setattr(module, "subprocess", _fake_git(b"", calls))
    transcript = tmp_path / "outside" / "session.jsonl"  # e.g. a transcript before it goes into AI_LOGS
    transcript.parent.mkdir()
    transcript.write_text(f'{{"text": "{FAKE_OR_KEY}"}}\n', encoding="utf-8")
    assert module.main([str(transcript)]) == 1
    assert module.main([str(root / "clean.txt")]) == 0
    assert module.main([str(root / ".env")]) == 1  # named explicitly, so scanned even though ignored
    assert calls == []


def test_git_failure_is_an_error_not_clean(repo, monkeypatch, capsys) -> None:
    module, _ = repo
    monkeypatch.setattr(module, "subprocess", _fake_git(b"", [], returncode=128))
    assert module.main([]) == 2
    err = capsys.readouterr().err
    assert "git ls-files" in err and "clean" not in err


def test_missing_git_is_an_error_not_clean(repo, monkeypatch, capsys) -> None:
    module, _ = repo

    def no_git(cmd, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(module, "subprocess", types.SimpleNamespace(run=no_git, CalledProcessError=subprocess.CalledProcessError))
    assert module.main([]) == 2
    assert "git" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("git") is None, reason="git not installed (the backend image has none)")
def test_default_with_real_git_skips_ignored_files(repo, capsys) -> None:
    module, root = repo
    (root / ".gitignore").write_text(".env\n", encoding="utf-8")
    git = lambda *a: subprocess.run(["git", *a], cwd=root, check=True, capture_output=True)
    git("init", "-q")
    git("add", "clean.txt", ".gitignore")  # tracked; sub/leak.md stays untracked but not ignored
    assert module.main([]) == 1
    out = capsys.readouterr().out.replace("\\", "/")
    assert "sub/leak.md:1: sk-or" in out
    assert ".env" not in out
