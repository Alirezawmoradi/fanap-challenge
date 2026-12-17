"""Content-keyed cache of LLM classifications, plus a committed read-only seed (spec 05, decisions 9-10).

The key is a hash of the prompt version and the comparison form of subject and body (spec 03), so a
resend or the same text from another customer is classified once, and a prompt change misses. The
file holds no message text, only validated answers: a failed request or an invalid row is never
stored, so a 429 can't pin the keyword fallback. Reading and writing never raise: an unreadable
file counts as empty, and a failed write keeps the old file; both add a warning.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .config import CATEGORIES
from .llm import PROMPT_VERSION, SEVERITIES, Classification
from .normalize import comparison_key

FORMAT = 1


def cache_key(subject: str, body: str, prompt_version: int = PROMPT_VERSION) -> str:
    """SHA-256 hex of the prompt version and the normalised subject and body.

    comparison_key collapses every whitespace run, so the newline separators can't be faked by text.
    """
    text = f"{prompt_version}\n{comparison_key(subject or '')}\n{comparison_key(body or '')}"
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _valid(category: Any, severity: Any) -> bool:
    return category in CATEGORIES and (severity is None or severity in SEVERITIES)


def _warning(code: str, message: str) -> dict[str, Any]:
    return {"code": code, "message": message, "message_ids": []}


def _load(path: Path | None, code: str, what: str) -> tuple[dict[str, dict], list[dict[str, Any]]]:
    """Entries of a cache file. Missing file: empty, silent. Unreadable: empty plus one warning."""
    if path is None or not path.exists():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, [_warning(code, f"{what} could not be read; treated as empty")]
    entries = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(entries, dict):
        return {}, [_warning(code, f"{what} has an unknown format; treated as empty")]
    good = {
        k: v for k, v in entries.items()
        if isinstance(k, str) and isinstance(v, dict) and _valid(v.get("category"), v.get("severity"))
    }
    skipped = len(entries) - len(good)
    if skipped:
        return good, [_warning(code, f"{what}: {skipped} invalid entries skipped")]
    return good, []


class LLMCache:
    """Runtime cache (read-write, at ``path``) in front of the seed (read-only, at ``seed_path``)."""

    def __init__(self, path: Path | None, seed_path: Path | None) -> None:
        self._path = path
        self._entries, cache_warnings = _load(path, "llm_cache_unreadable", "LLM cache file")
        self._seed, seed_warnings = _load(seed_path, "llm_seed_unreadable", "LLM seed file")
        self.warnings: list[dict[str, Any]] = cache_warnings + seed_warnings

    def get(self, key: str) -> tuple[Classification, str] | None:
        for entries, source in ((self._entries, "cache"), (self._seed, "seed")):
            entry = entries.get(key)
            if entry is not None:
                return Classification(entry["category"], entry.get("severity")), source
        return None

    def put(self, key: str, classification: Classification, model: str) -> None:
        """Store a validated answer. Anything else is a bug in the caller, so it raises."""
        if not _valid(classification.category, classification.severity):
            raise ValueError(f"refusing to cache an invalid classification: {classification!r}")
        self._entries[key] = {
            "category": classification.category,
            "severity": classification.severity,
            "model": model,
            "prompt_version": PROMPT_VERSION,
        }

    def save(self) -> None:
        """Write the runtime entries atomically (temp file + rename). Never raises; the seed is never written."""
        if self._path is None:
            return
        tmp: str | None = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=self._path.name, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"format": FORMAT, "entries": self._entries}, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, self._path)
            tmp = None
        except OSError as exc:
            self.warnings.append(_warning("llm_cache_write_failed", f"LLM cache could not be saved: {type(exc).__name__}"))
        finally:
            if tmp is not None and os.path.exists(tmp):
                os.unlink(tmp)
