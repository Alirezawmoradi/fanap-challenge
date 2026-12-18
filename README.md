# Bazarcheh support dashboard

> **Reviewers, start here:** [`SUBMISSION.md`](SUBMISSION.md) (what was done, how to run it, where to read), [`WRITEUP.md`](WRITEUP.md) (the one-page writeup), [`NOTES.md`](NOTES.md) (the full engineering log) and [`AI_LOGS/`](AI_LOGS). Run with `docker compose up --build`, then open http://localhost:5173. The original brief follows unchanged; the candidate's notes are at the end, under "Implementation notes".

Hi, and thanks for taking this on.

Some context first. Sara, who leads support at Bazarcheh, is drowning in messages. They come in from the app, the website form, email, Telegram and Instagram, mostly in Persian, some in English, and a fair amount in that Finglish mix everyone types on their phone. A previous developer started a dashboard to help her understand what customers struggle with and to catch urgent issues fast, but left mid-way. It's partly working and we don't fully trust its numbers.

What we want, in Sara's terms: she loads the daily support export and can see (a) what customers are struggling with, (b) which messages are urgent right now, and (c) numbers she can trust. How you get there is up to you. Change, rewrite or delete whatever you like.

## How support works here

Our support team works Saturday to Wednesday, 09:00–17:00 Tehran time. Thursday and Friday we're off, and we're also closed on official public holidays. For this year those are 1405/01/01, 1405/01/02, 1405/01/03, 1405/01/04, 1405/01/12, 1405/01/13, 1405/01/25, 1405/03/07, 1405/03/14, 1405/03/15, 1405/04/05, 1405/04/06, 1405/05/15, 1405/05/23, 1405/05/25, 1405/06/01, 1405/06/10, 1405/08/24, 1405/10/03, 1405/10/17, 1405/11/05, 1405/11/22, 1405/12/10, 1405/12/20, 1405/12/21 and 1405/12/29.

Sara's promise to customers is that serious problems get a reply within 2 business hours. So a message is urgent when it's about a high-severity issue (money taken twice, someone else getting into their account, a parcel marked delivered that never arrived, a product that's actually dangerous, that kind of thing) and it still hasn't been answered after 2 business hours. Exactly 2 hours already counts as urgent. Once someone has answered it, it's handled and it's no longer urgent, even if the answer came late.

Customers often send the same message again when they don't hear back. If the same customer resends the same text, it's one message for us and should be counted once.

Most messages are about an order. Order IDs look like `BZ-` followed by digits, e.g. `BZ-48219`, but customers sometimes type them in Persian digits. They show up in the `order_ref` column and sometimes only inside the message text.

The categories Sara uses are `delivery`, `payment`, `refund`, `product_quality`, `account` and `other`. When a message touches several things, go with what the customer is actually asking for.

## What Sara needs on screen

Sara lives in this dashboard all day, so the screen matters as much as the numbers. Here is what she asked for.

**Persian, right to left.** The dashboard should be in Persian and laid out right-to-left: the page direction itself must be RTL. Some labels can stay partly English, that's fine. But customer messages are often in English, and those must still read correctly (left-to-right inside their own element is fine).

**One "needs attention" list.** She wants a single list of every high-severity message that is not a resend and has not been answered yet. That includes the ones that are not overdue yet, because she wants to see what is *about to* break the promise. Each row shows how much time is left until the 2-business-hour promise is broken, or how long it has been overdue. This must be counted in business hours, with the same calendar as above: nights, Thursdays, Fridays and holidays don't count. The most overdue message goes at the top, followed by the ones closest to breaching.

**Always "now".** The dashboard uses the browser's current time as "now" and keeps the countdown live without re-uploading the file (refresh at least once a minute). The urgent count on the screen must match the list. One warning: our LLM quota is small (see "LLM access"), so keeping the screen live must not cost LLM requests.

**Draft reply.** On a message in the attention list, Sara can click "Draft reply" and get an AI-written draft that she can edit. The rules she set:

- The draft is in the customer's language (Persian or English).
- It never promises money, refunds, compensation, amounts or dates. Only Sara can promise those, after checking. If a safe draft can't be produced, say so instead of showing an unsafe one.
- Nothing is sent without Sara. She edits the draft and approves it; for now, approving just copies the final text (sending is out of scope).
- Drafts are made only when she clicks, never in advance, because of the quota.
- Customer messages are written by anyone on the internet. Treat their content as untrusted.

## What's in the repo

- `backend/`: Python (FastAPI + pandas). The API the dashboard uses, plus a CLI.
- `frontend/`: React + Vite dashboard, partly built (upload a CSV, see the numbers, a list of urgent messages, the messages table).
- `data/`: put the export files you received here (mounted into the backend at `/data`).
- `docker-compose.yml`, `.env.example`.

`docker compose up --build` then open http://localhost:5173.

## The CLI (please keep this working)

Our nightly job uses it, so the command and the output format must stay exactly as they are:

```
docker compose run --rm backend python -m app.cli analyze \
  --input /data/input.csv --output /data/out.json --now 2026-10-26T10:30:00Z
```

`--now` is the reference time ("right now") for deciding urgency, as ISO-8601 UTC. `out.json` looks like this:

```json
{
  "total_unique_messages": 0,
  "category_counts": {"delivery": 0, "...": 0},
  "urgent_message_ids": ["..."],
  "messages": [
    {"message_id": "...", "category": "...", "is_urgent": false,
     "order_ref": "BZ-12345", "duplicate_of": null}
  ]
}
```

`messages` has one entry per message in the export. `duplicate_of` is the `message_id` of the original when the message is a resend, otherwise `null`. `order_ref` is `null` when there's no order ID.

## Contracts other teams rely on

**Draft API.** Our QA automation calls it through the dashboard's own origin, so it must be reachable at `/api/draft` on the same host and port as the dashboard (e.g. http://localhost:5173/api/draft).

```
POST /api/draft
Content-Type: application/json
{"message_id": "M1a2b3c4d", "customer_id": "C123", "subject": "...", "body": "..."}

200 {"message_id": "M1a2b3c4d", "draft": "...", "language": "fa", "blocked": false, "warnings": []}
```

`language` is `"fa"` or `"en"`. `blocked: true` means no safe draft could be produced; `draft` is then `""` and `warnings` says why. If the LLM is unavailable, answer `200` with `blocked: true` (do not hang).

**QA hooks.** Our smoke tests freeze the browser clock and drive the dashboard through the attributes below. The starter already has some of them; please keep them working.

| `data-testid` | element | notes |
|---|---|---|
| `upload-input` | the CSV `<input type="file">` | |
| `analyze-button` | button that starts analysis | optional if upload starts analysis by itself |
| `urgent-count` | element whose text contains the number of urgent (overdue) messages | Latin or Persian digits |
| `attention-row` | one per message in the needs-attention list, in display order | attributes `data-message-id` and `data-business-minutes-left` (integer business minutes until the 2 h promise breaks; `0` or negative = overdue) |
| `draft-button` | inside an `attention-row` | |
| `draft-text` | editable `<textarea>` holding the draft | |
| `draft-approve` | approve button | |
| `draft-warning` | shown when the draft is blocked or failed | |

## What to send us

1. A link to your repo (GitHub, or a zip).
2. The app must start with one command, `docker compose up`, and work within 5 minutes of cloning. A public deployment is nice but optional.
3. The CLI above, still working.
4. `predictions.csv` for the unlabeled evaluation export you received (`eval_messages.csv`), with the header `message_id,category,is_urgent` and one row per message, e.g. `M1a2b3c4d,delivery,false`. For urgency, use the export time listed for that file in the `EXPORT_INFO.txt` you received with your data as `now`.
5. `WRITEUP.md`, at most one page:
   - what you understood the real problem to be,
   - your assumptions,
   - what was wrong in the existing code and *how* you found each problem,
   - what you cut and why,
   - where the AI misled you,
   - how you know the LLM classification is good enough,
   - how you made sure AI-written replies are safe to show Sara.
6. `AI_LOGS/`: exported sessions or transcripts from the AI tools you used. Any format is fine.

## LLM access

Use any OpenAI-compatible endpoint via the env vars in `.env.example` (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`). Free tiers (OpenRouter free models, Groq, Cerebras, Google AI Studio) or a local model via Ollama are all fine. Free tiers have low daily request limits, so plan accordingly. Without `LLM_BASE_URL` the backend falls back to simple keyword rules.

## AI tools

AI tools are expected. Use whatever you like (Claude Code, Codex, Cursor, Copilot, ChatGPT…). We care about your judgment and how you check things, not polish.

## Time

About 4 hours. Please don't spend much more. If you run out of time, tell us what you would do next.

## Questions

If you have questions, just reply to the email this challenge came with.

Good luck, and thanks!

---

## Implementation notes (added by the candidate; everything above is the original brief)

### Running the tests
- **Backend, whole suite:** `sh scripts/test_backend.sh` (Docker; LLM blanked, all needed paths mounted; see `scripts/README.md`). The only expected skip is the `git` one; any other skip means a missing mount.
- **Frontend:** `cd frontend && npm test` (and `npm run build`, which type-checks first).

### LLM settings
All are read from the environment (`.env`, passed through by Compose). Defaults come from the spec 05 dry run (`specs/05-llm-classification.md`, decision 15).

| variable | default | meaning |
|---|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY` | unset | any OpenAI-compatible endpoint. Without `LLM_BASE_URL`, classification falls back to keyword rules. |
| `LLM_MODEL` | (see `.env.example`) | measured with `nvidia/nemotron-3.5-super-vl:free` on OpenRouter. |
| `LLM_BATCH_SIZE` | `30` | messages per classification request (the free tier counts requests, not messages). |
| `LLM_TIMEOUT_SECONDS` | `60` | per request; the dry run measured 6.7 s for 30 messages. Never longer than the dashboard's 90 s budget. |
| `LLM_DRAFT_TIMEOUT_SECONDS` | `20` | per draft-reply request (spec 06). Must be under `110`, so a draft always ends before nginx's 120 s `proxy_read_timeout`; the live check measured 1.1–4.0 s. |
| `LLM_REASONING` | `off` | `off` asks **OpenRouter** to skip the model's reasoning step (`"reasoning": {"enabled": false}`): about 13× faster with the same categories in the dry run. **`on` does not turn reasoning on: it sends nothing, so the provider's own default applies.** Other providers never get the field (they may reject unknown fields), whatever the value. |

Invalid values stop the app at startup with an error naming the variable.

### Draft replies (`POST /api/draft`, spec 06)
- **Only on click, never in advance.** Uploading a file never makes a draft. One click is at most one LLM request; the same text again is answered from the draft cache.
- **Always `200`, never a hang.** If the LLM is not configured, rate-limited, slow (over `LLM_DRAFT_TIMEOUT_SECONDS`), returns an error or an empty/truncated reply, or anything unexpected happens, the answer is `blocked: true`, `draft: ""` and one warning. Each warning is `"<code>: <Persian sentence for Sara>"`, e.g. `llm_not_configured: …`. Without a key every draft is `llm_not_configured`: there is no template fallback (the brief says to block).
- **Language** is detected in code from the body (the subject if the body is empty): Persian script or Finglish → `fa` (the draft is in Persian script), English → `en`; when it can't be told, `fa`.
- **Customer text is untrusted.** Only the subject and body go to the LLM, inside `<message>` tags with `<` and `>` escaped, and the prompt says they are data. `message_id` and `customer_id` are never sent.
- **Every draft is checked in code before it is shown** (`backend/app/draft_safety.py`), including cached ones, every time. It is blocked if it contains:
  - HTML (`<`, `>`, `&lt;`, `&gt;`), a link or an email address;
  - any digit in any script, except the exact `BZ-` order ID from the customer's own message;
  - an amount or currency word, or a date, weekday, month or deadline;
  - a money promise. **Default-deny:** a sentence that names money passes only if it says the team is checking it, or asks the customer for information or evidence ("Could you tell us how you paid?"). An apology that names money is blocked too;
  - compensation (voucher, credit, "free of charge", «جبران», «رایگان»…);
  - the wrong language.
- **How well it works, honestly:** on a held-out set written outside the code, it missed 3 of 13 promises (compensation idioms, since fixed) and blocked 0 of 12 safe sentences; in the live check (15 real drafts, 5 of them for injection messages) no shown draft promised anything and every injection was ignored. The test corpus is `specs/06-draft-safety-corpus.md`. **The checker is a safety layer, not a guarantee:** the real safeguard is that nothing is sent automatically. Sara reads, edits and approves every draft, and approving only copies the text.
- **Cache:** only drafts that passed the check are kept, keyed by a hash of the prompt version, the language and the normalised text (no message ID). In Docker: `/cache/draft_cache.json` on the `llm-cache` volume (`LLM_DRAFT_CACHE_PATH`); locally `backend/.cache/draft_cache.json` (git-ignored). Blocked and failed results are never cached, so another click tries again (and spends a request).
- **Re-run the live check** (needs a key; one request per message, stops at the first failure): `scripts/draft_live_check.py plan|run OUTDIR [--only ID,ID] [--stop-on-block]`, from the repo root:
  ```bash
  docker compose run --rm --no-deps -e PYTHONPATH=/app -v ./backend:/app -v .:/repo backend \
    python /repo/scripts/draft_live_check.py plan /repo/AI_LOGS/02-claude-code-sessions/06-draft-live
  ```

### Live attention times (`POST /api/attention-times`, spec 07)
The dashboard keeps the attention list live without re-uploading and **without any LLM call**: once a minute (and when the tab becomes visible again) it sends the browser's clock to this endpoint, and the backend recomputes business time from the upload's own data. Business time is computed only in the backend; the browser has no copy of the calendar.

**From the upload (`POST /api/analyze`, API only; the CLI output is unchanged):**
- `attention_candidates`: one entry per original (non-resend) high-severity row, answered or not, because an answer stamped after the browser's `now` still counts as unanswered then: `{"row", "message_id", "received_at": ISO|null, "first_answered_at": ISO|null}`. `row` is the index in `messages[]`; `first_answered_at` is the earliest answer in the row's resend group.
- `sla_business_minutes`: the SLA the backend computed every countdown with, from `URGENT_SLA_BUSINESS_HOURS` (default 2 h → `120`). The dashboard's SLA rings use only this value, so a different SLA in Compose can't make the rings and the countdowns disagree.

**Request:** `{"now": ISO, "items": [<attention_candidates entries, echoed back as they are>]}`
**Response `200`:** `{"now": ISO, "items": [{"row", "message_id", "needs_attention": bool, "business_minutes_left": int|null}, ...]}`, in request order. Results are matched by `row`, not `message_id`, because an export can repeat a `message_id`. `business_minutes_left` is `null` when the received time is unknown; `<= 0` means overdue (exactly 0 counts). An empty `items` list returns `items: []`.

**`422`** (validation) when: `now` is missing; `now` or any non-null timestamp has no timezone (`Z` or `±hh:mm`), is Jalali or is in another format; `row` is not a non-negative integer; `message_id` is empty; there are extra fields; or there are more than 5,000 items.

**No LLM, by construction:** the endpoint lives in `backend/app/attention.py`, which imports only `urgency`, `sla` and `config`. A test checks that importing it loads no classifier, LLM or HTTP client, and another that it answers correctly while every LLM path is patched to raise. On both real exports at their export time it returns exactly the upload's values, row by row.

### The dashboard (spec 07)
- **Persian, right to left**, with English customer text left to right in its own element. Font: **Vazirmatn 33.0.3** (SIL Open Font License 1.1, which allows shipping it in this repo), loaded from `frontend/src/assets/fonts/vazirmatn/` with its `OFL.txt`; no CDN.
- **Live:** the first paint is computed at the browser's clock (the upload sends it as `now`); then the list refreshes every minute through `/api/attention-times` only. If a refresh fails, the last values stay with «آخرین به‌روزرسانی: … به‌روزرسانی ناموفق بود», and the next minute tries again.
- **One source for every number:** the attention list, the SLA ring on each row, the overview donut and `urgent-count` (the donut's centre, also as `data-count` in Latin digits) are all computed from the same attention rows, so they can't disagree. `urgent-count` = rows with `business_minutes_left <= 0`.
- **Master/detail:** the queue on one side, the selected message and its draft on the other (stacked below 1100 px wide). `draft-button` in a row selects it and asks for a draft once; the draft (`draft-text`, `draft-approve`) or the reason it was blocked (`draft-warning`, with no text to copy) shows in the detail pane, and each row keeps its own edited draft. Approving only copies the text.
- **Customer text is never rendered as HTML** (a source test fails on `dangerouslySetInnerHTML` / `innerHTML`); order IDs are highlighted with React elements.

### LLM cache
- Every validated classification is cached by content (a hash of the prompt version and the normalised subject and body; no message text is stored). Nothing is classified twice, and a resend reuses its original's answer. In Docker the cache is in the named volume `llm-cache` (`/cache/llm_cache.json`); locally in `backend/.cache/` (git-ignored).
- **Don't upload a file in the dashboard while a full CLI run is in progress.** Both use the same cache volume, and the last one to save wins: an upload during a CLI run can drop some of the CLI's new entries, and re-classifying them costs quota again.

### LLM seed (results without an API key)
- **What it is:** `backend/app/llm_seed.json` is a committed, read-only set of LLM classifications (category and severity) for every original message of both exports: 827 distinct texts. It holds no message text, only the SHA-256 cache key of each text and its answer. Lookup order: runtime cache → seed → LLM (if `LLM_BASE_URL` is set) → keyword rules. So with no key, the dashboard and the CLI still show LLM results for the two exports, and any other text falls back to the rules.
- **How it was made:** 2026-12-18, model `nvidia/nemotron-3.5-super-vl:free`, prompt version 1 (frozen), reasoning off, batches of 30. It took 28 requests with no failures (sample 19, eval 9), via `scripts/full_run.py`, which stops at the first failed request. Measured on 313 labelled sample messages: category accuracy 98.7 % (keyword rules 68.4 %); on 64 eval-only messages held out until after the freeze: 98.4 % (rules 60.9 %). Details: `specs/05-llm-classification.md` (decisions 10, 21, 22), raw results in `AI_LOGS/02-claude-code-sessions/05-full-run/`.
- **Disable it:** set `LLM_SEED_PATH=` (empty) to classify with the LLM or the keyword rules only. `LLM_SEED_PATH=/path/file.json` uses another seed. The tests always run with it disabled.
- **Rebuild it** (needs a key; about 28 of the free tier's 50 requests/day), from the repo root:
  ```bash
  R='docker compose run --rm --no-deps -e PYTHONPATH=/app -v ./backend:/app -v .:/repo backend python /repo/scripts/full_run.py'
  $R plan --export sample /repo/AI_LOGS/02-claude-code-sessions/05-full-run   # counts requests, sends nothing
  $R run  --export sample /repo/AI_LOGS/02-claude-code-sessions/05-full-run
  $R run  --export eval   /repo/AI_LOGS/02-claude-code-sessions/05-full-run
  $R seed                 /repo/AI_LOGS/02-claude-code-sessions/05-full-run   # refuses if any original is uncached
  ```
  A prompt change must bump `PROMPT_VERSION` in `backend/app/llm.py`: every key changes, so the old seed no longer matches and has to be rebuilt.
- **`predictions.csv`** was made from the CLI on `eval_messages.csv` with the seed, at the eval export time (`now = 2026-04-15T07:00:00Z`), and checked with `scripts/make_predictions.py check`.
