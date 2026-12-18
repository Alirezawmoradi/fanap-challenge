"""Scan files for leaked API keys before committing transcripts.

    python scripts/check_secrets.py              # scans what git would publish
    python scripts/check_secrets.py PATH [PATH]  # scans only the given files/folders

Default: the files of ``git ls-files --cached --others --exclude-standard``: tracked files plus
untracked ones that aren't git-ignored. So ``.env`` and anything else git-ignored is never read,
without hard-coding names. Explicit paths are scanned whatever git thinks of them, e.g. a Claude
Code transcript before it is copied into AI_LOGS.

Exits 1 if anything is found, 0 if clean, 2 if git can't list the files (never "clean" then). It prints the file, line, rule and match length, never
the matched text itself, so running it can't leak the key a second time.

Rules:
- ``sk-or``: an OpenRouter key (``sk-or-`` followed by at least 6 key characters).
- ``llm_api_key``: ``llm_api_key=`` / ``LLM_API_KEY=`` with a non-empty value, quoted (as in a dataclass
  repr: the name, an equals sign, then the value in quotes) or env-style at the start of a line (``LLM_API_KEY=...``).
- ``hex_run``: 32 or more hex characters in a row. Added because the real leak (spec 05, see
  NOTES.md) was a *truncated* repr: pytest cut it before ``llm_api_key='sk-or-``, so only the key's
  hex tail was printed and neither rule above would have matched. It also flags git SHAs and
  SHA-256 hashes: check those by eye.

Not reported (each is public by design, spec 05):
- the JSON keys of the LLM seed (``backend/app/llm_seed.json``): exactly 64 hex characters in the
  position of an object key. Every other rule, and any hex value in that file, is still checked.
- the five literal ``cache_key`` values in ``backend/tests/test_llm_cache.py`` (in ``ALLOWED``).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GIT_CMD = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"]

# Known fake values used in tests (backend/tests/test_config.py). Never put a real key here.
ALLOWED = {
    "sk-or-v1-fake0000test0000secret0000",
    # backend/tests/test_llm_cache.py: cache_key() of fixed test texts, recomputed by the user.
    "ddbe53f851a7648aad4fcd728584b039a11d77515cb3938ea9c99732b27c4a18",
    "bd9bcdfe5f4e981704d7e21a216b6c432ebc54602771b2c4c72163041c646435",
    "558bdf1df88f5e529bd1396c9b6a16f1f6f0ef6b1b9a3c33bb67faad8fa40aee",
    "5be668714755b1d93321770e41262327c645808dbde69fb3185c65f9d48d7717",
    "5a0a2b76858bf8cc147613f783d84cd22c0047d142ba0d9ce13fcedf953b57ed",
}

# The LLM seed: SHA-256 cache keys (no message text) as JSON object keys.
SEED = ROOT / "backend" / "app" / "llm_seed.json"
SEED_KEY = re.compile(r'^[ \t]*"([0-9a-f]{64})"[ \t]*:', re.M)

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
        seed_keys = {m.start(1) for m in SEED_KEY.finditer(text)} if f.resolve() == SEED.resolve() else set()
        for rule, pattern in RULES:
            for m in pattern.finditer(text):
                if any(a in m.group(0) for a in ALLOWED):
                    continue
                if rule == "hex_run" and m.start() in seed_keys and len(m.group(0)) == 64:
                    continue
                line = text.count("\n", 0, m.start()) + 1
                found.append((f, line, rule, len(m.group(0))))
    return sorted(set(found))


def published_files() -> list[Path]:
    """What git would publish, relative to ROOT. Listed files missing from disk are skipped."""
    result = subprocess.run(GIT_CMD, cwd=ROOT, capture_output=True, check=True)
    names = [n for n in result.stdout.decode("utf-8").split("\0") if n]
    return [ROOT / n for n in names if (ROOT / n).is_file()]


def main(argv: list[str]) -> int:
    if argv:
        paths = [Path(a).resolve() for a in argv]
    else:
        try:
            paths = published_files()
        except (OSError, subprocess.CalledProcessError) as exc:
            print(f"error: `{' '.join(GIT_CMD[:-1])}` failed ({type(exc).__name__}); nothing was scanned. "
                  "Pass the paths to scan explicitly.", file=sys.stderr)
            return 2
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
