# Submission overview

Take-home for Fanap Campus: the Bazarcheh support dashboard. Candidate: **Alireza Moradi**.
This page says what was done and where to look. The one-page writeup the brief asks for is [`WRITEUP.md`](WRITEUP.md).

## Run it

```bash
git clone https://github.com/Alirezawmoradi/fanap-challenge.git && cd fanap-challenge
docker compose up --build
```

Open **http://localhost:5173** and upload `data/eval_messages.csv` or `data/sample_messages.csv`.

- **No key needed.** Without `.env`, every message is classified from a committed seed of the measured LLM results (hashes only, no message text). Drafts then answer `llm_not_configured`, which is the brief's "say so instead of hanging".
- **With a key:** `cp .env.example .env`, then fill in `LLM_BASE_URL` and `LLM_API_KEY`. Any OpenAI-compatible endpoint works.
- **CLI, unchanged:** see "The CLI" in [`README.md`](README.md).
- **Tests:** `sh scripts/test_backend.sh` (backend: 853 passed, the only skip is "git not installed") and `cd frontend && npm test` (frontend: 356 passed).

## Deliverables

| Brief asks for | Where |
|---|---|
| One command, works after cloning | `docker compose up --build`; a clean clone built and started in 106 s on x64 (base images already pulled) |
| CLI still working | `backend/app/cli.py`, same contract |
| `predictions.csv` for `eval_messages.csv` | [`predictions.csv`](predictions.csv), made at `now = 2026-04-15T07:00:00Z` and checked with `scripts/make_predictions.py check` |
| `WRITEUP.md` | [`WRITEUP.md`](WRITEUP.md) |
| `AI_LOGS/` | [`AI_LOGS/`](AI_LOGS): the planning chat, the Claude Code sessions, the raw LLM runs |
| `POST /api/draft` on the dashboard's port | through nginx at `:5173/api/draft` |

## What I did

**1. Fixed the numbers.** Every bug in the starter was proven by a failing test before it was fixed. The full table, with how each bug was found, is in `NOTES.md`.
- **Business time:** Tehran time, the Sat–Wed week, the 26 holidays of 1405, and whole business minutes.
- **Timestamps:** Jalali timestamps are read (Latin and Persian digits) instead of silently dropping rows.
- **Dedup:** resends are detected through Persian/Arabic letters, ZWNJ, invisible characters and digits (57 / 27 resends, not 20 / 10).
- **Order IDs:** Persian and Arabic-Indic digits are read.
- **Severity:** decided from the content (keyword rules OR the LLM), never from the tone-biased `severity_hint`.
- **Docker:** the hard-coded 24-hour SLA in `docker-compose.yml` was removed, and the x64 lockfile that broke `docker compose up` was fixed.

**2. Classified with an LLM, honestly measured.**
- One request per 30 messages, strict JSON, customer text marked as data, no retries.
- Any failure falls back to the rules for that batch only, and the screen says so.
- Accuracy: 98.7% of categories on 313 hand-labelled messages, and 98.4% held out. The keyword rules alone score 68.4%.
- The model and reasoning settings were chosen by measuring (`specs/05-llm-classification.md`).

**3. Made AI drafts safe.**
- Drafts are made only on a click.
- The draft's language is detected in code.
- Every draft is checked in code before it is shown, with default-deny for any sentence that names money.
- Measured on held-out sentences and in a live check where every injection was ignored.
- A blocked draft shows only the reason.

**4. Rebuilt the dashboard.**
- **Persian and RTL**, with English customer text shown LTR in its own element.
- **A master/detail queue in the Fanap Campus visual language.** SLA rings show how much of the 2-hour promise each message has used, and the overview donut's centre is `urgent-count`.
- **Live without re-uploading and without the LLM:** a new endpoint recomputes business time every minute.
- **One source for every number on screen.**
- **The stored XSS is fixed** (`docs/evidence/xss-before.png` → `xss-after.png`).
- **Responsive down to 390 px** (`docs/evidence/ui-*.png`).
- **Every QA `data-testid` is kept**, and the brief's contract was checked in a real browser with a frozen clock: 28 rows / 15 urgent on eval.

## How the work was done

**SDD + TDD with an AI.** I worked with two AI roles: a planning chat (Claude) that audited the starter, reviewed every spec and checked expected values, and Claude Code, which implemented the work.

For every part:
1. Claude Code asked questions.
2. It wrote a spec in `specs/01`–`07`, which I approved.
3. It wrote failing tests. **The expected values were checked independently**, with `jdatetime` and separate counters, never with the code under test.
4. Then it wrote the code.

Each part went on its own branch and was merged through a PR. `NOTES.md` is the full engineering log: assumptions, verification, and **every mistake the AI made and how it was caught**.

**My own decisions** (recorded in `NOTES.md`). These include:
- passing the SLA through Compose instead of hard-coding it;
- treating an unreadable answer time as unanswered;
- rotating the API key after it leaked into a transcript, and redacting it;
- the frontend architecture: `services/` with one frozen `Api` singleton class, `hooks/`, `utils/`, generic `components/ui` vs `components/dashboard`, tests in their own folder, CSS Modules, logical properties, and no new packages;
- the local, OFL-licensed Vazirmatn font instead of a commercial one;
- the v3 visual design after reviewing two earlier mockups;
- taking the SLA from the backend so the rings can't disagree with the countdowns;
- a paginated table but an unpaginated attention list (QA counts every row);
- limiting the last frontend tests to the QA contract and safety, because of time.

## Where to read

| To see | Open |
|---|---|
| The one-page answer to the brief's questions | `WRITEUP.md` |
| Every bug, assumption, check and AI mistake | `NOTES.md` |
| Behaviour, decided before code | `specs/` |
| Rules given to the AI | `CLAUDE.md` |
| How the AI was used | `AI_LOGS/README.md` |
| Settings, endpoints and the dashboard | `README.md`, "Implementation notes" (below the original brief) |
| Screenshots | `docs/evidence/`, `docs/design/` |

## Known limits

- **Holidays:** the holiday list is the brief's, hard-coded for 1405. A daily sync is designed but not built.
- **Negation:** negation in the severity rules is left to the LLM.
- **Drafts:** a draft disappears if its message leaves the list on a refresh.
- **Countdown:** it can be up to a minute old.
- **Draft checker:** it is a safety layer, not a guarantee. Sara approving every draft is the safeguard.
