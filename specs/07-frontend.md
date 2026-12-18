# Spec 07: frontend (Persian RTL dashboard, live attention list, draft UI, XSS fix)

Status: approved (2026-12-18), with the additions marked *[approval]*.

## Goal
Sara loads the export and sees, in Persian and right to left: what customers struggle with, which messages need a reply now and how much business time is left on each, with numbers that match each other and stay live without re-uploading or spending LLM quota. She can ask for a draft reply, edit it and copy it. Customer text can never run as code.

## Findings this spec fixes (audit, `AI_LOGS/01-planning-chat/starter-code-audit.md`)
Each one is confirmed with a failing test first.
- **14** `MessagesTable.tsx` renders the body with `dangerouslySetInnerHTML`: **stored XSS**. Confirmed in a real browser (`docs/evidence/xss-before.png`, `window.__xss === 1`).
- **15** `AttentionList.tsx`: wall-clock minutes instead of business minutes; it shows only ids that are already urgent (not "about to breach"); sorted by id; no live refresh; the draft is in a `<div>` (no `draft-text` textarea), there's no approve or warning, and draft errors are unhandled.
- **16** `SummaryTiles.tsx`: `urgent-count` comes from `urgent_message_ids`, not from the overdue rows of the list.
- **17** `CategoryBreakdown.tsx`: crashes when a category is missing from `category_counts` (the backend only sends categories that occur) and shows `NaN%` when the total is 0.
- **18** `index.html`: `lang="en"`, no `dir="rtl"`, English UI.
- **19** `UploadForm.tsx`: a manual "now" override read as UTC; the dashboard must use the browser clock.

## Data facts (measured 2026-12-18, both exports at their own export time, LLM blanked)
| export | attention | overdue (= `urgent_message_ids`) | time unknown | `severity_disagreement` in attention | rows with HTML payloads |
|---|---|---|---|---|---|
| sample | 57 | 31 | 0 | 0 | 2 (`Mf53f46c0`, `M4b9f2e11`), none in attention |
| eval | 28 | 15 | 0 | 0 | 2 (`M31d28010`, `M3f70405c`), none in attention |

17 attention bodies per export are English only. Time-unknown rows and disagreements never happen in the real data, so they are tested with fixtures only.

## Decisions (with your answers)

### A. Live refresh
1. **New stateless backend endpoint `POST /api/attention-times`** *(Q1: a, with your conditions)*. Business time stays in the backend, the one source of truth; there is no JS copy of the calendar.
   - **The analyze response gets a new top-level key `attention_candidates`** (API only, the CLI contract is unchanged): one entry per original (non-resend) high-severity row, whether answered or not, because an answer stamped after `now` still counts as unanswered at `now`:
     `{"row": <index in messages[]>, "message_id", "received_at": ISO|null, "first_answered_at": ISO|null}`.
     `first_answered_at` = the earliest `answered_at` of the row's resend group, independent of `now`. "Answered by `now`" ⇔ `first_answered_at <= now`, which is the same rule as `_group_answered_at`. The frontend echoes these entries back as they are, so it selects nothing and computes nothing.
   - **Request:** `{"now": ISO, "items": [candidate, ...]}`. **Response 200:** `{"now": ISO, "items": [{"row", "message_id", "needs_attention", "business_minutes_left": int|null}, ...]}`, in request order. The frontend maps results back **by `row`**, not by `message_id`, because the exports can contain two rows with the same `message_id` (the `duplicate_message_id` warning).
   - **Validation → 422** (pydantic): `now` and every non-null timestamp must be ISO-8601 **with** a timezone (`Z` or `±hh:mm`). Naive timestamps, Jalali timestamps, other formats, `now` missing, `row` not a non-negative integer, an empty `message_id`, extra fields, and **more than 5,000 items** are rejected. The exports have about 650 rows and about 120 candidates, so 5,000 leaves room without allowing an unbounded body. An empty `items` list is valid and returns `items: []`.
   - **It cannot call an LLM.** The endpoint lives in its own module (`app/attention.py`), which imports only `urgency`, `sla` and `config`. Tests: (a) in a fresh interpreter, importing that module does not load `app.classify`, `app.llm`, `app.drafts` or `httpx`; (b) the endpoint answers correctly while the LLM client is patched to raise.
   - **Same numbers as the upload:** for both real exports, at their export time, the endpoint fed with `attention_candidates` returns exactly the `needs_attention` / `business_minutes_left` of the analyze response, row by row (skipped if the data files are missing).
2. **First paint already uses the browser's now** *(your addition A)*. The upload sends `now = new Date(Date.now()).toISOString()` with `POST /api/analyze`, so the first render's minutes, rows and `urgent-count` are computed at the browser's now, with no default-to-server-time value in between. As soon as the result arrives, one `attention-times` request goes out with a fresh `Date.now()`. With a frozen clock it returns the same values, so nothing on screen changes. With a real clock it corrects for the time the upload took (up to about 90 s with the LLM budget).
   - Test: with the clock frozen, the very first render after the upload already has the expected rows, order, `data-business-minutes-left` and `urgent-count`, and no render in between ever showed different values (every render is recorded).
3. **Timing** *(Q2: default)*: after the first-paint refresh, every 60 s, plus one refresh when the tab becomes visible again. Each tick sends the browser's `Date.now()`.
4. **On failure** *(Q3: default)*: keep the last values, show «آخرین به‌روزرسانی: HH:MM؛ به‌روزرسانی ناموفق بود» (Tehran time, Persian digits), and try again on the next tick. A reply that belongs to an older upload, or comes after a newer refresh, is discarded (generation counter + `AbortController`). A new upload or unmount aborts the in-flight request.
5. **The "now" override field is removed** *(Q4: default)*.

### B. Attention list, time unknown, urgent-count
6. **Rows** *(Q5: default)*: messages whose latest values have `needs_attention: true` and an integer `business_minutes_left`. Sorted by `business_minutes_left` ascending (most overdue first, then closest to breach), then `received_at`, then `row`. Each row is an `attention-row` with `data-message-id` and an integer `data-business-minutes-left` (Latin digits).
7. **Time-unknown messages** (`needs_attention: true`, `business_minutes_left: null`) go in **a separate «زمان نامشخص» block above the list, outside the `attention-row` elements** *(Q6: your alternative)*. So every `attention-row` has an integer attribute and a QA loop never hits a missing value. The block explains that the received time couldn't be read and the message should be checked by hand. It is hidden when empty. The rows use `data-testid="time-unknown-row"` with `data-message-id`.
8. **`urgent-count`** = the number of `attention-row` elements whose minutes are `<= 0`, counted from the same array that renders the list *(Q7: default)*. Time-unknown messages are not counted, which matches the backend (`is_urgent: false`). `urgent_message_ids` is no longer used on screen. Visible digits are Persian. **The `urgent-count` element also has `data-count` with the same number as a Latin integer** (a QA regex `\d` doesn't match Persian digits in JS). *[approval]*
9. **Countdown text** *(Q8: default)*: Persian digits, business time in hours and minutes, never days:
   - positive: «۱ ساعت و ۲۰ دقیقه کاری مانده»; under an hour: «۲۵ دقیقه کاری مانده»;
   - exactly 0: «مهلت همین حالا تمام شد» (overdue, counted);
   - negative: «۳ ساعت و ۵ دقیقه کاری از مهلت گذشته»; whole hours drop «و ۰ دقیقه».
10. **Row content** *(Q9: default)*: subject; body clamped to 3 lines with «بیشتر» / «کمتر»; order ID; channel; category (Persian label + source, decision 13); received time as a Jalali date and time in Tehran (`Intl.DateTimeFormat('fa-IR-u-ca-persian', {timeZone: 'Asia/Tehran'})`, display only); the countdown. Customer text (subject, body, draft) gets `dir="auto"`, so English reads LTR inside its own element; IDs are wrapped in `<bdi>`.
11. **A message that leaves the list on a refresh disappears, with its open draft** *(Q10: default)*. **Known limitation**, recorded below: if Sara is editing a draft for a message whose `answered_at` passes the browser's now, the draft vanishes. In real use the answers in an export are already in the past, so this almost never happens.

### C. Model signals and warnings
12. **`severity_disagreement`** *(Q11: default)*: a badge on the row, «قواعد: فوری · مدل: غیرفوری». The row stays in the list.
13. **`category_source`** *(Q12: default)*: a small label next to the category in the attention row and the table: «مدل» for `llm` / `cache` / `seed`, «قواعد کلیدواژه» for `rules`. The exact source (`llm`, `cache`, `seed`, `rules`) is in `title`.
14. **Warnings** *(Q13: default)*:
    - `llm_fallback`: a banner above the results, one line per reason: «N پیام با قواعد کلیدواژه دسته‌بندی شد: <reason in Persian>» (`rate_limited`, `auth`, `error`, `invalid_output`, `budget`).
    - Other codes (`blank_rows`, unreadable timestamps, `answered_before_received`, `duplicate_message_id`, `missing_message_id`, `llm_cache_write_failed`): a collapsed «هشدارهای فایل (N)» panel with Persian text per code, plus the affected message ids.
    - An unknown code shows the backend's English `message` (`dir="ltr"`).
    - Both are hidden when there are no warnings.

### D. Draft UI
15. **Flow** *(Q14: default)*. A `draft-button` in each attention row:
    - Click → exactly one `POST /api/draft` with that row's `message_id`, `customer_id`, `subject`, `body`. While it runs, the button shows «در حال نوشتن…» and is disabled for that row.
    - Success (`blocked: false`) → a `draft-text` `<textarea>` with the draft, `dir` from `language` (`fa` → `rtl`, `en` → `ltr`), and `draft-approve` («تأیید و کپی»).
    - Approve copies the **current, edited** textarea text to the clipboard and shows «کپی شد». It is disabled when the text is empty or whitespace. Nothing is sent anywhere.
    - Never fetched on upload, on a refresh or on render: only on a click.
16. **Blocked or failed** *(Q15: default)*: a `draft-warning` lists every warning. It shows the Persian sentence (the text after `"<code>: "`) with the code in small grey text; a warning without a code prefix is shown whole. There is **no textarea and no approve button**, so nothing unsafe can be copied. A network error, timeout, non-200 reply or invalid JSON also gives a `draft-warning`, with a frontend Persian sentence. All 16 codes from spec 06 (`empty_message`, `llm_not_configured`, `llm_rate_limited`, `llm_auth`, `llm_timeout`, `llm_error`, `llm_invalid_output`, `internal_error`, `contains_html`, `contains_link`, `contains_digits`, `contains_amount`, `contains_date`, `contains_money_promise`, `contains_compensation`, `wrong_language`) are tested to show their sentence.
17. **Retry** *(Q16: default)*: «دوباره تلاش کن (یک درخواست از سهمیه)». It is not offered for `llm_not_configured`, `llm_auth` or `empty_message`, where a retry can't help.
18. **Clipboard failure** *(Q17: default)*: when `navigator.clipboard` is missing or rejects, select the textarea text and show «کپی خودکار ممکن نشد؛ Ctrl+C بزنید».
19. **Draft state** *(Q18: default)*: kept per row (`row`, not `message_id`), including edits; it survives the per-minute refresh and is cleared by a new upload.

### E. XSS (audit 14)
20. **Customer text is only ever rendered as React text** *(Q19: default)*. Order IDs are highlighted by splitting the string (`utils/orderIds.ts` returns text/ID segments) into `<mark>` elements, never HTML strings. Tests:
    - `MessagesTable` and `AttentionRow` render the real payload `<img src=x onerror="window.__xss=1">`: the container has no `<img>`, the payload shows as literal text, and `window.__xss` is `undefined`;
    - a source test fails if `dangerouslySetInnerHTML` or `innerHTML` appears anywhere under `src/`.
21. **`docs/evidence/xss-after.png`** *(Q20: a)*: **you** take it by hand after the fix (clean `docker compose up --build`, upload `eval_messages.csv`, `window.__xss` in DevTools must be `undefined`). I record the result in NOTES.md.

### F. Look and scope
22. **Category labels** *(Q21: default)*: ارسال (delivery), پرداخت (payment), بازگشت وجه (refund), کیفیت کالا (product_quality), حساب کاربری (account), سایر (other).
23. **Page level** *(Q22)*: `<html lang="fa" dir="rtl">`, Persian `<title>`. **Font: Vazirmatn 33.0.3** (SIL OFL), from the files you added in `src/assets/fonts/vazirmatn/` (Regular, Medium, Bold woff2 + `OFL.txt`, which stays next to them). Loaded with `@font-face` in `styles/fonts.css`, `font-display: swap`, fallback `Tahoma, "Segoe UI", system-ui, sans-serif`. No CDN, no npm package, nothing downloaded. Committed with the license in the font step. NOTES.md gets: Vazirmatn was chosen because its OFL license allows committing it to a public repo; a commercial Persian font (IRANYekan) was rejected because its license forbids that.
24. **CategoryBreakdown** *(Q23: default)*: a missing category = 0; total 0 = «۰٪»; Persian digits; one decimal place («۴۰٫۰٪»).
25. **MessagesTable** *(Q24: default)*: keeps the 200-row cap (with «نمایش ۲۰۰ از N»); resend label «تکراری از <id>»; unknown `received_at` → «نامشخص»; no filters or search.
26. **States**:
    - before upload: only the upload form and a one-line hint;
    - uploading: «در حال تحلیل… ممکن است تا دو دقیقه طول بکشد» with a spinner; the analyze button is disabled;
    - upload error: «تحلیل فایل ناموفق بود» plus the backend's `detail` in small LTR text; the previous result is cleared;
    - empty attention list: «پیامی در انتظار پاسخ نیست» and `urgent-count` «۰».
27. **Request timeouts** (`services/api.ts`): analyze 125 s (the backend's 90 s LLM budget plus parsing, just over nginx's 120 s, so nginx answers first); attention-times 10 s; draft 30 s (backend draft timeout 20 s, under nginx 120 s). A timeout is a failure handled as in decisions 4, 16 and 26.

### F2. Accessibility *[approval]*
28a. **Announced messages:** `draft-warning` and the upload error have `role="alert"`; the refresh-failed notice has `aria-live="polite"` (it can repeat every minute, so it must not interrupt).
28b. **Each `draft-button` has an accessible name that includes the message id**, e.g. `aria-label` «نوشتن پیش‌نویس پاسخ برای پیام M1a2b3c4d» (the template lives in `constants/fa.ts`).
28c. **The countdown is not a live region:** no `aria-live`, `role="timer"`, `role="status"` or `role="alert"` on the countdown, the attention rows or the list (57 rows would be announced every minute).

### F3. Services design *[spec change, 2026-12-18; replaced at the step 7 review by the developer's decision]*
27a. **One `Api` class in one file, `services/api.ts`, used as a frozen singleton.** It holds every endpoint as a method, `analyze(file, now, signal)`, `attentionTimes(now, items, signal)` and `draft(message, signal)`, each with its own timeout from decision 27, plus one private `request<T>()` with all the shared logic. The constructor takes `baseUrl` (default `'/api'`) and a `fetch` implementation (default: the global `fetch`, looked up at call time), so tests build their own `Api` with a fake fetch instead of mocking the global. The bottom of the file: `const api = new Api(); Object.freeze(api); export default api;`, and the class is exported too. The error classes live in their own file, `services/apiErrors.ts`, imported by `api.ts` and by every module that checks them *[changed at the developer's request after step 7]*. No other files in `services/`. `request<T>()` owns:
   - a per-request timeout through an `AbortController`, whose timer is **always cleared in `finally`**;
   - an optional external `signal` (a new upload, unmount) merged by hand with the timeout (jsdom has no `AbortSignal.any`): whichever fires first aborts the request;
   - `!res.ok` → a typed `ApiError` with `status` and the backend's `detail` (FastAPI `{"detail": ...}`, else the response text);
   - invalid JSON in a 2xx reply → `ApiError`;
   - a distinct `TimeoutError` for the timeout, and an external abort reported as an `AbortedError`, never as a timeout;
   - a fetch rejection (failed connection) → a typed `NetworkError` that keeps the original error in `cause`; an `AbortError` is still reported as an abort. Unwrapped, a bug in our own code (also a `TypeError`) would be shown to Sara as a connection problem and hidden. *[step 6 review]*
   - no `try/catch` that only rethrows.
27b. **Why one class** *(the developer's decision)*: one place to see every endpoint the dashboard calls; with three endpoints it isn't a god class. This replaces the earlier `HttpClient` + three service files design (decision 27b of the first version); behaviour and every approved expected value stay the same. The code is written fresh, not copied from anywhere.
27c. **Tests:** `tests/services/api.test.ts` builds `new Api('/api', fakeFetch)` and checks, through the endpoint methods, URL, method, body, timeout per endpoint, timer cleared on success and on every error, external abort, already-aborted signal, timeout winning over a later abort, `ApiError` status and detail, invalid JSON, `NetworkError` with `cause`. Hook and component tests replace the singleton's methods with `vi.spyOn(Api.prototype, ...)` (the instance is frozen, so its own properties can't be replaced) and never touch `fetch`.

### F4. Visual design *[spec change, 2026-12-18]*
A calm working dashboard that Sara uses all day, not a landing page.
28d. **Colour carries meaning only.** Red for overdue (minutes `<= 0`), amber for near breach (`0 <` minutes `<= 30`), neutral for everything else. The threshold is a token: `--near-breach-minutes: 30` in `tokens.css`, mirrored by `NEAR_BREACH_MINUTES = 30` in `constants/`, which the code uses (CSS can't compare numbers), with a test that the two agree. Badges for model signals (`severity_disagreement`, `category_source`, `llm_fallback`) are muted (neutral or soft tint), not alarming.
28e. **The numbers that matter are read at a glance:** `urgent-count` large at the top, next to the attention and unique totals; each row's countdown prominent, at the same inline-start position in every row, with tabular figures (`font-variant-numeric: tabular-nums`) so the digits line up.
28f. **Type and spacing:** Vazirmatn (decision 23), a type scale and a spacing scale as tokens (`--font-size-*`, `--space-*`), plus colour, radius and focus-ring tokens. No gradients and no decorative animation; the only motion is the spinner, and it stops under `prefers-reduced-motion: reduce`.
28g. **Accessibility of the look:** visible keyboard focus on every interactive element (`:focus-visible` ring token); text and badge colours meet WCAG AA contrast (4.5:1 for text), checked with the token values; **state is never shown by colour alone**: the countdown text says overdue (decision 9), and the near-breach state also has a text marker («نزدیک مهلت»).
28h. **Checked by eye:** you review the look in the browser after the components step; I tell you when it's ready. Unit tests cover only the checkable parts: the state class/marker per threshold (30 → near, 31 → neutral, 0 → overdue), the token/constant agreement, and the reduced-motion rule present in the CSS.

### G. Quota
28. **0 LLM requests in this spec** *(Q26)*. Frontend tests use fixtures (an `Api` with a fake fetch for the services test, replaced `Api` methods for hooks and components; no backend, no LLM); the backend endpoint tests run with the LLM unset (`conftest.py`). The real-browser check uses the `llm_not_configured` path, which costs nothing. **At the very end I ask you before one real draft click.**

## Architecture
```
src/
  main.tsx, App.tsx          (layout and wiring only)
  services/  api.ts (the Api class with every endpoint and the shared request logic, and the frozen default instance),
             apiErrors.ts (ApiError, TimeoutError, AbortedError, NetworkError)
  hooks/     useAnalysis.ts, useLiveAttention.ts, useDraft.ts, useClipboard.ts
  components/ui/         generic, reusable: Button, Badge, Card, Banner, Collapsible, StatTile, Spinner
  components/dashboard/  UploadForm, SummaryTiles, CategoryBreakdown, AttentionList (+ AttentionRow, Countdown),
                         TimeUnknownBlock, DraftPanel, WarningsPanel, MessagesTable
                         (each component in its own folder: Component.tsx, Component.module.css, index.ts)
  utils/     digits.ts, duration.ts, date.ts, orderIds.ts, sortAttention.ts (pure functions)
  constants/fa.ts   (every Persian string: category labels, warnings, buttons)
  types/api.ts
  assets/fonts/, styles/ (tokens.css, fonts.css, global.css)
tests/   mirrors src (components/, hooks/, services/, utils/), plus setup.ts and fixtures/
```
Rules:
- `components/ui` knows nothing about Bazarcheh: no fetch, no fixed Persian text, no API types. Props only.
- Dashboard components never fetch. Their data comes from props or hooks.
- `services` have no React and no state.
- Logic lives in hooks.
- `utils` are pure functions.
- No Persian string literals in JSX; they all live in `constants/fa.ts`. The backend's Persian draft warnings are data and are shown as received (spec 06, decision 18).
- Each component has its own CSS Module. Design tokens are CSS variables (`styles/tokens.css`). RTL uses CSS logical properties (`margin-inline-start`, `padding-inline-end`, `inset-inline-start`, `text-align: start`), never left/right.
- No state library: `useReducer` in hooks. **No new packages.**
- A source test enforces the two checkable rules: no Persian letters in `.tsx` files outside `constants/`, and no `fetch(` outside `services/`.

## Order of work (one concern per commit)
1. This spec (after your OK).
2. **Pure move/refactor, no behaviour change**: files move into the structure above (`format.ts` → `utils/format.ts`, `styles.css` → `styles/global.css`, components → `components/dashboard/<Name>/`, tests → `tests/`); `tsconfig.json` and the vitest config include `tests/`. The existing 5 tests (2 files) are green before and after (command and output shown).
3. Backend: `attention_candidates` + `POST /api/attention-times`: red tests, then code.
4. Fonts + tokens + page RTL (`index.html`) + NOTES.md font line.
5. `utils` (red → green), 6. `services`, 7. `hooks`, 8. `components/ui`, 9. dashboard components, including the XSS fix and audit 15–17 (red → green each, test and implementation commits separate). After step 9 I tell you the look is ready for your review in the browser (decision 28h).
   - **Step 9 checklist** *[added at step 5 review]*: give `Message.received_at` its honest type `string | null` and `AnalyzeResult.category_counts` its honest type `Partial<Record<Category, number>>` (both kept narrow in `types/api.ts` since step 5 so the starter components still type-check), together with the failing tests for audit 15 (time unknown) and audit 17 (missing category, total 0). Step 9 isn't done while either narrow type remains.
10. Real-browser check (`docker compose up --build`, both exports, frozen-clock check of `urgent-count` vs rows, draft via `llm_not_configured`), then your XSS screenshot and NOTES.md.

## Tests (traced to the decisions)
- **Backend** (pytest): candidate selection (originals only, high only, answered ones included, `first_answered_at` = the group's earliest, including an answer on a resend); endpoint results for not overdue, exactly 0, overdue, unknown time, answered before `now`, answered after `now`, a Thursday/holiday `now` (it reuses `sla`); all the 422 cases in decision 1; 5,000 items OK and 5,001 rejected; rows with a duplicate `message_id` kept apart by `row`; the no-classifier import test and the raising-LLM test; the real-export consistency test.
- **utils**: Persian digits (including negatives); duration text for 0, 1, 59, 60, 61, 120, -1, -60, -2370; Jalali/Tehran date; order ID segments (Latin, Persian and Arabic-Indic digits, `XBZ-1` not highlighted, HTML payload kept as text); sort order with ties.
- **services**: `Api` built with a fake fetch (decision 27c); the analyze query includes `now`; each endpoint uses its own timeout; the draft body has exactly the four fields.
- **hooks** (fake timers + mocked `Date.now()`): first paint at the browser's now (addition A, every render recorded); one refresh right after the upload, then every 60 s, plus on `visibilitychange`; a failure keeps the values and sets the stale state; stale replies discarded; a new upload aborts and resets; `useDraft` never fetches without a click, handles blocked/error/retry rules; `useClipboard` success and fallback.
- **components**: every QA `data-testid` present on the right element (`upload-input`, `analyze-button`, `urgent-count`, `attention-row` + both attributes, `draft-button` inside a row, `draft-text` is a `<textarea>`, `draft-approve`, `draft-warning`); `urgent-count` = rows with minutes `<= 0`, and its `data-count` is the same Latin integer; the roles and names of 28a–28c (alerts present, draft button names contain the message id, no live region on the countdown, rows or list); time-unknown rows outside `attention-row`; all 16 draft codes show their sentence; no textarea when blocked; approve copies the edited text; English text in `dir="auto"`; page `dir="rtl"` (index.html test); the XSS tests; audit 17's missing category and total 0; the source-rule tests.
- **By eye, not unit tests**: the look (font, spacing, RTL layout with mixed text) in a real browser; the XSS screenshot (yours).

## Acceptance criteria
- `npm test` and `npm run build` green; `pytest` green with `LLM_API_KEY` / `LLM_BASE_URL` blanked.
- In the real browser (Docker), on both exports: the `attention-row` count equals the API's attention count at the same now; `urgent-count` equals the rows with minutes `<= 0`; the list updates within a minute without re-uploading, and the network panel shows only `attention-times` requests on ticks (no `analyze`, no `draft`).
- `window.__xss` is `undefined` after uploading `eval_messages.csv` (your screenshot `docs/evidence/xss-after.png`).
- 0 LLM requests used, unless you approve the one draft click at the end.
- The CLI output and `POST /api/draft` are unchanged (the existing tests still pass).
- **README** documents `POST /api/attention-times` (request, response, the 422 rules, no LLM) and the dashboard's behaviour (live refresh, draft flow, font and its license). *[approval]*
- **NOTES.md** records this spec's decisions and every mistake caught, as for the other specs. *[approval]*

## Out of scope
Dark mode; mobile layouts beyond the table scrolling sideways; sending replies; editing classifications; filters or search; keeping drafts or results across a page reload (Sara uploads again, which costs no LLM request because of the cache); a JS copy of the business calendar.

## Known limitations
- A draft vanishes if its message leaves the list on a refresh (decision 11).
- Between ticks the countdown can be up to a minute old (the brief requires at least one refresh a minute).
- `category_source` shows where an answer came from, not how confident it is.

## Open points (resolved)
1. Time-unknown messages get **no draft button**, because `draft-button` belongs inside an `attention-row` and they are outside it (decision 7). They never occur in the real data. *(Default, approved.)*
2. `first_answered_at` reveals nothing new to the browser (`answered_at` is already in `messages[]`). *(OK.)*
