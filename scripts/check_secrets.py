"""Scan files for leaked API keys before committing transcripts.

    python scripts/check_secrets.py              # scans AI_LOGS/
    python scripts/check_secrets.py PATH [PATH]  # scans AI_LOGS/ plus the given files/folders

Exits 1 if anything is found, 0 if clean. It prints the file, line, rule and match length, never
the matched text itself, so running it can't leak the key a second time.

Rules:
- ``sk-or``: an OpenRouter key (``sk-or-`` followed by at least 6 key characters).
- ``llm_api_key``: ``llm_api_key=`` / ``LLM_API_KEY=`` with a non-empty value, quoted (as in a dataclass
  repr: the name, an equals sign, then the value in quotes) or env-style at the start of a line (``LLM_API_KEY=...``).
- ``hex_run``: 32 or more hex characters in a row. Added because the real leak (spec 05, see
  NOTES.md) was a *truncated* repr: pytest cut it before ``llm_api_key='sk-or-``, so only the key's
  hex tail was printed and neither rule above would have matched. It also flags git SHAs and
  SHA-256 hashes: check those by eye.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PATHS = [ROOT / "AI_LOGS"]

# Known fake values used in tests (backend/tests/test_config.py). Never put a real key here.
ALLOWED = {"sk-or-v1-fake0000test0000secret0000"}

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("sk-or", re.compile(r"sk-or-[A-Za-z0-9_\-]{6,}")),
    ("llm_api_key", re.compile(r"""llm_api_key\s*=\s*(['"])(?!None\1)[^'"\s]+\1""", re.I)),
    # Env-style: upper-case only (Python code like `llm_api_key=_optional(...)` is not a value), one line.
    ("llm_api_key", re.compile(r"^[ \t]*(?:export[ \t]+)?LLM_API_KEY[ \t]*=[ \t]*['\"]?(?!None\b)[^\s'\"#]+", re.M)),
    ("hex_run", re.compile(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32,}(?![0-9a-fA-F])")),
]


def _files(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            out.extend(f for f in sorted(p.rglob("*")) if f.is_file() and ".git" not in f.parts)
        else:
            print(f"warning: {p} does not exist, skipped", file=sys.stderr)
    return out


def scan(paths: list[Path]) -> list[tuple[Path, int, str, int]]:
    found: list[tuple[Path, int, str, int]] = []
    for f in _files(paths):
        text = f.read_text(encoding="utf-8", errors="ignore")
        for rule, pattern in RULES:
            for m in pattern.finditer(text):
                if any(a in m.group(0) for a in ALLOWED):
                    continue
                line = text.count("\n", 0, m.start()) + 1
                found.append((f, line, rule, len(m.group(0))))
    return sorted(set(found))


def main(argv: list[str]) -> int:
    paths = DEFAULT_PATHS + [Path(a).resolve() for a in argv]
    found = scan(paths)
    for f, line, rule, length in found:
        try:
            shown = f.relative_to(ROOT)
        except ValueError:
            shown = f
        print(f"{shown}:{line}: {rule} ({length} chars)")
    if found:
        print(f"FOUND {len(found)} possible secret(s). Redact them before committing.", file=sys.stderr)
        return 1
    print(f"clean: {len(_files(paths))} file(s) scanned")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
