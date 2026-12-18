"""Generate frontend/tests/fixtures/draftWarnings.ts from backend/app/drafts.py (spec 07, step 7).

The frontend tests need every draft warning exactly as the API returns it ("<code>: <Persian text>",
spec 06, decision 18). Copying them by hand risks typos, so this script reads WARNING_TEXT (and the
sentence parts it is built from) straight out of drafts.py with `ast`, without importing the backend
(no dependencies, no LLM settings), and writes the fixture.

    python -I scripts/gen_draft_warnings_fixture.py        # from the repo root
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "backend" / "app" / "drafts.py"
TARGET = ROOT / "frontend" / "tests" / "fixtures" / "draftWarnings.ts"
CONSTANTS = {"_WRITE_IT_YOURSELF", "_RETRY", "_HIDDEN", "WARNING_TEXT"}


def warning_text() -> dict[str, str]:
    namespace: dict[str, object] = {}
    for node in ast.parse(SOURCE.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        if any(isinstance(t, ast.Name) and t.id in CONSTANTS for t in targets):
            exec(compile(ast.Module([node], []), str(SOURCE), "exec"), namespace)  # string constants only
    return namespace["WARNING_TEXT"]  # type: ignore[return-value]


def main() -> None:
    text = warning_text()
    lines = [
        '// GENERATED from backend/app/drafts.py: WARNING_TEXT, formatted like warning(code) as "<code>: <text>"',
        "// (spec 06, decision 18). Every draft warning the API can return. Regenerate instead of editing by hand:",
        "// python -I scripts/gen_draft_warnings_fixture.py",
        "export const DRAFT_WARNINGS = {",
        *(f"  {code}: {json.dumps(f'{code}: {sentence}', ensure_ascii=False)}," for code, sentence in text.items()),
        "} as const;",
        "",
        "export type DraftWarningCode = keyof typeof DRAFT_WARNINGS;",
        "",
    ]
    TARGET.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"{len(text)} codes -> {TARGET.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
