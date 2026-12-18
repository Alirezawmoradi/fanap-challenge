#!/usr/bin/env sh
# Run the WHOLE backend test suite in the backend image, with the LLM blanked and every path the
# tests look for mounted. A partial mount doesn't fail: tests skip silently (spec 07, NOTES.md).
#
#   sh scripts/test_backend.sh            # from the repo root; extra args go to pytest
#   sh scripts/test_backend.sh -k attention
#
# Expected: only one skip, "git not installed (the backend image has none)". Any other SKIPPED
# line means a mount is missing. The current backend code is mounted, so no rebuild is needed.
set -eu
cd "$(dirname "$0")/.."
R="$(pwd)"
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: don't rewrite the container paths below

exec docker compose run --rm --no-deps \
  -e LLM_API_KEY= -e LLM_BASE_URL= \
  -v "$R/backend:/app" \
  -v "$R/backend:/backend:ro" \
  -v "$R:/repo:ro" \
  -v "$R/specs:/specs:ro" \
  -v "$R/scripts:/scripts:ro" \
  -v "$R/docker-compose.yml:/docker-compose.yml:ro" \
  -v "$R/.gitignore:/.gitignore:ro" \
  backend python -m pytest -q -p no:cacheprovider -rs "$@"
