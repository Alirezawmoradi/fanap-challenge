"""Redact secrets from exported AI session transcripts before they are committed to AI_LOGS.

Usage (from the repo root):
    python scripts/redact_transcripts.py AI_LOGS/02-claude-code-sessions/transcripts

Rewrites every .jsonl / .json / .md / .txt file under the folder in place and prints how many
values were redacted per file. Then run `python scripts/check_secrets.py` as the final gate.

Why it exists: during spec 05 a pytest assertion diff printed the Settings dataclass, including part
of the OpenRouter key, into a Claude Code transcript (see NOTES.md). That key was rotated, but no key,
old or new, may be published. The script never prints a matched value.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REDACTED = "[REDACTED]"

PATTERNS = [
    # OpenRouter / OpenAI-style keys, wherever they appear.
    re.compile(r"sk-or-v1-[A-Za-z0-9]{8,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    # The key field inside a dataclass repr or a JSON object (quoted value).
    re.compile(r"(llm_api_key\s*=\s*\\?['\"])[^'\"\\]*(\\?['\"])", re.IGNORECASE),
    re.compile(r"(\\?\"llm_api_key\\?\"\s*:\s*\\?\")[^\"\\]*(\\?\")", re.IGNORECASE),
    # Environment-style assignments: LLM_API_KEY=value (up to whitespace or a quote).
    re.compile(r"(LLM_API_KEY=)(?![\s'\"]|$|\[REDACTED\])[^\s'\"\\]+"),
    # A repr truncated by pytest ("Se...<tail>', llm_model=..."): the key's tail without its prefix.
    re.compile(r"(\.\.\.)[0-9A-Za-z]{12,}(?=\\?['\"],\s*llm_model=)"),
    # Authorization headers.
    re.compile(r"(Bearer\s+)[A-Za-z0-9._-]{16,}"),
]


def redact_text(text: str) -> tuple[str, int]:
    total = 0
    for pat in PATTERNS:
        if pat.groups == 2:
            text, n = pat.subn(lambda m: f"{m.group(1)}{REDACTED}{m.group(2)}", text)
        elif pat.groups == 1:
            text, n = pat.subn(lambda m: f"{m.group(1)}{REDACTED}", text)
        else:
            text, n = pat.subn(REDACTED, text)
        total += n
    return text, total


def main(folder: str) -> int:
    root = Path(folder)
    if not root.is_dir():
        print(f"not a folder: {root}", file=sys.stderr)
        return 2
    grand = 0
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() not in {".jsonl", ".json", ".md", ".txt"} or not path.is_file():
            continue
        original = path.read_text(encoding="utf-8", errors="surrogateescape")
        redacted, n = redact_text(original)
        if n:
            path.write_text(redacted, encoding="utf-8", errors="surrogateescape")
            print(f"{path}: {n} value(s) redacted")
            grand += n
    print(f"total redacted: {grand}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "AI_LOGS/02-claude-code-sessions/transcripts"))
