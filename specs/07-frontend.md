# Spec 07: frontend (Persian RTL dashboard, live attention list, draft UI, XSS fix)

Status: approved (2026-12-18), with the additions marked *[approval]*. Changed for the v3 design (master/detail queue, Fanap Campus visual language) on 2026-12-18, marked *[v3]*; visual reference `docs/design/dashboard-mockup.html` (structure, colours, responsive rules only; every behaviour comes from this spec).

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
5a. **The analyze response gets a top-level `sla_business_minutes`** (integer, API only, the CLI contract is unchanged) *[v3, your answer to v3 Q7]*: the backend's own `Settings.urgent_sla_minutes`, the same value `is_urgent` and `business_minutes_left` use. `URGENT_SLA_BUSINESS_HOURS` stays configurable in Compose (finding 1), so a frontend constant would make the rings wrong while the countdowns stay right: two sources of truth. The SLA rings (28i) read only this field. There is no frontend SLA constant; test fixtures carry the value like any other response field. Test-first in pytest: the value follows the setting (2 h → 120, 3 h → 180, 1.5 h → 90), it is absent from the CLI output, and it is an `int`.

### B. Attention list, time unknown, urgent-count
6. **Rows** *(Q5: default)*: messages whose latest values have `needs_attention: true` and an integer `business_minutes_left`. Sorted by `business_minutes_left` ascending (most overdue first, then closest to breach), then `received_at`, then `row`. Each row is an `attention-row` with `data-message-id` and an integer `data-business-minutes-left` (Latin digits).
7. **Time-unknown messages** (`needs_attention: true`, `business_minutes_left: null`) go in **a separate «زمان نامشخص» block above the list, outside the `attention-row` elements** *(Q6: your alternative)*. So every `attention-row` has an integer attribute and a QA loop never hits a missing value. The block explains that the received time couldn't be read and the message should be checked by hand. It is hidden when empty. The rows use `data-testid="time-unknown-row"` with `data-message-id`.
8. **`urgent-count`** = the number of `attention-row` elements whose minutes are `<= 0`, counted from the same array that renders the list *(Q7: default)*. *[v3]* It is the number in the centre of the overview donut (28j); only the donut's `<svg>` is `aria-hidden`, the number stays readable. Time-unknown messages are not counted, which matches the backend (`is_urgent: false`). `urgent_message_ids` is no longer used on screen. Visible digits are Persian. **The `urgent-count` element also has `data-count` with the same number as a Latin integer** (a QA regex `\d` doesn't match Persian digits in JS). *[approval]*
9. **Countdown text** *(Q8: default)*: Persian digits, business time in hours and minutes, never days:
   - positive: «۱ ساعت و ۲۰ دقیقه کاری مانده»; under an hour: «۲۵ دقیقه کاری مانده»;
   - exactly 0: «مهلت همین حالا تمام شد» (overdue, counted);
   - negative: «۳ ساعت و ۵ دقیقه کاری از مهلت گذشته»; whole hours drop «و ۰ دقیقه».
10. **Row content** *(Q9: default; changed for v3)*: SLA ring (28i); the countdown; subject, as a button that only selects the row (15a); **a one-line body preview** (ellipsis; the full body is in the detail pane, so the 3-line clamp and «بیشتر» / «کمتر» are removed *[v3 Q2]*); order ID; channel; category (Persian label + source, decision 13); received time as a Jalali date and time in Tehran (`Intl.DateTimeFormat('fa-IR-u-ca-persian', {timeZone: 'Asia/Tehran'})`, display only); the countdown. Customer text (subject, body, draft) gets `dir="auto"`, so English reads LTR inside its own element; IDs are wrapped in `<bdi>`.
    *[lists, 2026-12-18, the developer's request]* **No pagination and no virtualization in the list:** the brief asks for one `attention-row` per message and QA counts them against `urgent-count`, so every row stays in the DOM. From 1100px up the queue scrolls inside its own box instead (28k); below 1100px the page scrolls as before.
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
15. **Flow** *(Q14: default; changed for v3)*. Master/detail: the attention list on one side, the **detail pane** for the selected row on the other (28k). A `draft-button` stays in each attention row, as the brief requires:
    - Click → selects that row **and** sends exactly one `POST /api/draft` with that row's `message_id`, `customer_id`, `subject`, `body`. While it runs, the button shows «در حال نوشتن…» and is disabled for that row.
    - **A row that already has a draft** (loading, ready, blocked or error): the click only selects it, never a second request. Retry is only the pane's button (decision 17). *[v3 Q3]*
    - `draft-text`, `draft-approve` and `draft-warning` are rendered **in the detail pane, for the selected row only**. The pane also shows the full body (`dir="auto"`, order IDs as `<mark>`), the facts (order ID, channel, category + source, Jalali received time) and a state badge with the countdown text, coloured by the row's own state (maroon overdue, amber near, navy otherwise).
    - Success (`blocked: false`) → a `draft-text` `<textarea>` with the draft, `dir` from `language` (`fa` → `rtl`, `en` → `ltr`), and `draft-approve` («تأیید و کپی»).
    - Approve copies the **current, edited** textarea text to the clipboard and shows «کپی شد». It is disabled when the text is empty or whitespace. Nothing is sent anywhere.
    - Below a ready draft, a fixed line: «از بررسی ایمنی گذشت: بدون قول پول، مبلغ، تاریخ یا لینک. چیزی خودکار فرستاده نمی‌شود.» *[v3 Q17]*
    - Never fetched on upload, on a refresh, on render or on selection: only on a `draft-button` click.
15a. **Selection** *[v3 Q1, Q4–Q6]*:
    - Clicking a row's subject selects it with **no request**; the pane shows the body and the hint «برای نوشتن پیش‌نویس، دکمه‌ی پیش‌نویس همین پیام را در صف بزنید». The pane has no draft button of its own (a second one outside `attention-row` would confuse QA).
    - On load nothing is selected; the pane shows «یک پیام را از صف انتخاب کنید». No row is selected automatically.
    - The selected row is marked in the list (background + an inline-start bar) and has `aria-current="true"`.
    - The pane's ✕ («بستن») clears the selection. If the selected row leaves the list on a refresh, the pane goes back to the placeholder (and its draft goes, decision 11). A new upload clears the selection.
    - After a click on `draft-button` or a subject, focus moves to the pane's heading (`tabIndex={-1}`), which also scrolls the pane into view when it sits under the list.
    - Selection is kept by `row` in a hook (`useSelection`), like drafts.
16. **Blocked or failed** *(Q15: default)*: a `draft-warning` lists every warning. It shows the Persian sentence (the text after `"<code>: "`) with the code in small grey text; a warning without a code prefix is shown whole. There is **no textarea and no approve button**, so nothing unsafe can be copied. A network error, timeout, non-200 reply or invalid JSON also gives a `draft-warning`, with a frontend Persian sentence. All 16 codes from spec 06 (`empty_message`, `llm_not_configured`, `llm_rate_limited`, `llm_auth`, `llm_timeout`, `llm_error`, `llm_invalid_output`, `internal_error`, `contains_html`, `contains_link`, `contains_digits`, `contains_amount`, `contains_date`, `contains_money_promise`, `contains_compensation`, `wrong_language`) are tested to show their sentence.
17. **Retry** *(Q16: default)*: «دوباره تلاش کن (یک درخواست از سهمیه)». It is not offered for `llm_not_configured`, `llm_auth` or `empty_message`, where a retry can't help.
18. **Clipboard failure** *(Q17: default)*: when `navigator.clipboard` is missing or rejects, select the textarea text and show «کپی خودکار ممکن نشد؛ Ctrl+C بزنید».
19. **Draft state** *(Q18: default)*: kept per row (`row`, not `message_id`), including edits; it survives the per-minute refresh and is cleared by a new upload. *[v3]* Switching the selected row keeps every row's draft and its edits; selecting a row again shows its draft as it was left.

### E. XSS (audit 14)
20. **Customer text is only ever rendered as React text** *(Q19: default)*. Order IDs are highlighted by splitting the string (`utils/orderIds.ts` returns text/ID segments) into `<mark>` elements, never HTML strings. Tests:
    - `MessagesTable` and `AttentionRow` render the real payload `<img src=x onerror="window.__xss=1">`: the container has no `<img>`, the payload shows as literal text, and `window.__xss` is `undefined`;
    - a source test fails if `dangerouslySetInnerHTML` or `innerHTML` appears anywhere under `src/`.
21. **`docs/evidence/xss-after.png`** *(Q20: a)*: **you** take it by hand after the fix (clean `docker compose up --build`, upload `eval_messages.csv`, `window.__xss` in DevTools must be `undefined`). I record the result in NOTES.md.

### F. Look and scope
22. **Category labels** *(Q21: default)*: ارسال (delivery), پرداخت (payment), بازگشت وجه (refund), کیفیت کالا (product_quality), حساب کاربری (account), سایر (other).
23. **Page level** *(Q22)*: `<html lang="fa" dir="rtl">`, Persian `<title>`. **Font: Vazirmatn 33.0.3** (SIL OFL), from the files you added in `src/assets/fonts/vazirmatn/` (Regular, Medium, Bold woff2 + `OFL.txt`, which stays next to them). Loaded with `@font-face` in `styles/fonts.css`, `font-display: swap`, fallback `Tahoma, "Segoe UI", system-ui, sans-serif`. No CDN, no npm package, nothing downloaded. Committed with the license in the font step. NOTES.md gets: Vazirmatn was chosen because its OFL license allows committing it to a public repo; a commercial Persian font (IRANYekan) was rejected because its license forbids that.
24. **CategoryBreakdown** *(Q23: default)*: a missing category = 0; total 0 = «۰٪»; Persian digits; one decimal place («۴۰٫۰٪»).
25. **MessagesTable** *(Q24: default)*: ~~keeps the 200-row cap (with «نمایش ۲۰۰ از N»)~~ *[lists, 2026-12-18, the developer's request]* **pagination, 25 rows per page**, replacing the 200-row cap so every row is reachable. Under the table: «قبلی» / «بعدی» buttons, «صفحه‌ی ۲ از ۱۴» and «نمایش ۲۶ تا ۵۰ از ۳۳۲», Persian digits. The buttons are native `<button>`s, at least 44px tall, `disabled` on the first / last page, inside a `<nav>` with an accessible name («صفحه‌های جدول پیام‌ها»); the range text is `aria-live="polite"` (it changes only on a click). A new upload goes back to page 1 (the table is keyed by the upload's `generation`). With 25 rows or fewer the controls are hidden (one page, nothing to move to; my default). A page change does not scroll the page, so keyboard focus stays on the button that was pressed (my default). The paging maths is a pure function, `utils/pagination.ts`; the controls are a generic `components/ui/Pagination` with no Bazarcheh text (labels and the formatted texts come in as props from `constants/fa.ts`). Rest of the decision unchanged: resend label «تکراری از <id>»; unknown `received_at` → «نامشخص»; no filters or search. It scrolls sideways inside its own container. *[v3, your answer to v3 Q16]* **A «شدت» column**, because the attention list is built on severity and the column explains why a message is in it: «جدی» when `high_severity`, else «عادی», with a dot (maroon-free: navy for جدی, grey for عادی, since maroon means only overdue) and the word, never the dot alone. *(Open point 3: two values, your decision.)*
26. **States**:
    - before upload: the top bar (with the upload controls and the workday strip) and a one-line hint;
    - uploading: «در حال تحلیل… ممکن است تا دو دقیقه طول بکشد» with a spinner; the analyze button is disabled;
    - upload error: «تحلیل فایل ناموفق بود» plus the backend's `detail` in small LTR text; the previous result is cleared;
    - empty attention list: «پیامی در انتظار پاسخ نیست» and `urgent-count` «۰» (the donut is an empty grey ring).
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

### F4. Visual design *[spec change, 2026-12-18; replaced for v3 the same day, the developer's choice after reviewing two earlier mockups]*
A calm working dashboard that Sara uses all day, not a landing page. Visual language from Fanap Campus: cream canvas, navy, maroon, cyan, pill buttons, the circle motif. **The circles carry data** (SLA rings, the overview donut), and **maroon means only overdue**. Structure, colours and responsive rules follow `docs/design/dashboard-mockup.html`; behaviour follows this spec. The mockup's purple labels are QA annotations, not design. No Fanap logo; a small footer credit «تسک استخدامی برای فناپ‌کمپس».
28d. **Colour carries meaning only** *[v3]*.
   - **Maroon `#9A0000`: overdue only** (minutes `<= 0`): countdown text, ring, donut segment, the pane's state badge. Nothing else is maroon: not the brand mark (its dot is cyan), not a non-overdue badge, not the severity dot.
   - **Amber: near breach only** (`0 <` minutes `<= 30`): text `#8F5300`; ring and donut fill `#BD7D12` (the mockup's `#E2A033` is 2.2:1 on the panel, below the 3:1 for graphics *[v3 Q10]*).
   - **Navy `#002D4B`** for everything else: top bar, headings, primary buttons, a within-deadline countdown; the within-deadline ring and segment are slate `#5B7A95`.
   - **Cyan `#009EC4` is the accent, never text and never a button fill** (white on cyan is 3.14:1). The **focus ring is cyan-ink `#00718D`** on cream and on panels (cyan itself is 2.83:1 on cream, below 3:1); plain cyan only on the navy top bar (4.53:1) *[v3 Q13]*.
   - **One success green `#1F7A45`, only for «کپی شد»**. The live-refresh dot is neutral *[v3 Q15]*.
   - Badges for model signals (`severity_disagreement`, `category_source`, `llm_fallback`) stay muted (navy on a pale tint), not alarming.
   - The near-breach threshold is a token: `--near-breach-minutes: 30` in `tokens.css`, mirrored by `NEAR_BREACH_MINUTES = 30` in `constants/` (CSS can't compare numbers), with the existing test that the two agree. Kept as is.
28e. **Surfaces and shape** *[v3]*: cream `#FCF3D6` canvas, navy top bar, white-ish panels (`#FFFDF7`) for the work: three levels, so the eye lands on the queue and the draft. Panels have a 14px radius; buttons and chips are pills (999px); table rows are square. Buttons are pills only for actions.
28f. **Type, spacing and motion:** Vazirmatn (decision 23), a type scale and a spacing scale as tokens (`--font-size-*`, `--space-*`), plus colour, radius and focus-ring tokens; tabular figures (`font-variant-numeric: tabular-nums`) on every number. No gradients. **Motion** *[v3]*: only the one-time fill of the rings and the donut when they first appear (not on a refresh), plus the spinner; both are off under `prefers-reduced-motion: reduce` (the fill is inside `@media (prefers-reduced-motion: no-preference)`).
28g. **Accessibility of the look:** visible keyboard focus on every interactive element (`:focus-visible`, the 28d ring); every text pair meets WCAG AA (4.5:1), measured from the token values and written in a comment in `tokens.css`; graphics that carry state (rings, donut segments, the severity dot) reach 3:1 against their background; **state is never shown by colour alone**: the countdown text says overdue (decision 9), near breach has the text marker «نزدیک مهلت», the donut's split is also written out (28j), and the severity column has a word.
28h. **Checked by eye:** you review the look in the browser after the components step; I tell you when it's ready. *[v3]* Checked by eye, not in jsdom: the layout at 390, 640, 1100 and 1400px wide (no horizontal scroll at 390 outside the table), 44px tap targets, the fill animation and its absence under reduced motion. Unit tests cover the checkable parts: the state class/marker per threshold (30 → near, 31 → neutral, 0 → overdue), the ring fraction, the donut split equal to the list, `urgent-count` = the centre = `data-count`, the token/constant agreement, the contrast values listed in `tokens.css` recomputed from the tokens, and the reduced-motion rule present in the CSS.
28i. **SLA ring per attention row** *[v3]*. SVG, `aria-hidden="true"`; its meaning is the countdown text next to it. Fill = the share of the SLA used: `clamp((sla − minutes) / sla, 0, 1)`, with `sla` = `sla_business_minutes` from the analyze response (5a). So `minutes = sla` → empty, `minutes = 0` → full; overdue → full maroon. Colour by `breachLevel` (overdue / near / normal). Centre: minutes left in Persian digits, «۰» at exactly 0, «!» when overdue.
28j. **Overview donut** *[v3]*: three segments, overdue / near breach / within deadline, sized by their counts; SVG `aria-hidden`. Centre = the overdue count, which **is** `urgent-count` (decision 8). Next to it, as text: a headline «N پیام از مهلت پاسخ (D کاری) گذشته‌اند», where D is `sla_business_minutes` as duration text («۲ ساعت», «۱ ساعت و ۳۰ دقیقه»), so the sentence follows the setting instead of hard-coding two hours and three keys with a dot and a count each («دیرشده», «نزدیک مهلت», «در مهلت»). Time-unknown messages are in none of the three. Beside it, the category breakdown (decision 24) as a panel of bars.
28k. **Layout and responsive** *[v3]*.
   - Top bar: brand, workday strip (28l), upload controls (two pills: «انتخاب فایل», a label around a visually hidden `upload-input`, and `analyze-button` «تحلیل»; the chosen file's name).
   - Below it: overview (28j); a notices band (`llm_fallback` banner, the collapsed file-warnings panel, the last-refresh line and the refresh-failed notice, decisions 4 and 14); the work area: attention list and detail pane side by side (list about 55%, the pane sticky); the messages table; the footer credit.
   - **Below 1100px** the detail pane stacks under the list and is no longer sticky, and the overview wraps. **Below 640px** each row reflows to one column (ring, countdown and button on the first line, the text under them), page padding 16px.
   - *[lists, 2026-12-18]* **The queue has its own scroll box from 1100px up:** the attention panel is at most the viewport height minus the detail pane's sticky offset above and below (`--queue-max-height: calc(100vh - 2 × --space-4)`), its heading «نیاز به رسیدگی» stays at the top (outside the scrolling part), and the time-unknown block and the rows scroll under it with `overflow-y: auto`. The detail pane stays sticky beside it. Keyboard focus stays visible inside the box (the rows' padding is wider than the focus ring and its offset, and `scroll-padding` keeps a focused row off the edge). **Below 1100px there is no inner scroll;** the page scrolls as before.
   - **No horizontal scroll at 390px wide**, except inside the messages table, which scrolls in its own container. **Tap targets at least 44px** on mobile (buttons, the subject button, the ✕, the «انتخاب فایل» label).
28l. **Workday strip** in the top bar *[v3 Q11–Q12]*: the Jalali weekday and date and the browser time in Tehran, a 09:00–17:00 track with a now marker (pinned to the start before 09:00 and to the end after 17:00), and the fixed line «مهلت‌ها فقط در ساعت کاری جلو می‌روند؛ شب، پنجشنبه، جمعه و تعطیلات حساب نمی‌شود». It **never says open or closed**: the frontend has no holiday calendar (out of scope), and the marker position is clock arithmetic in `utils/`, not business-time logic. Its own `useNow` hook reads `Date.now()` every 60 s, so it works before any upload and under QA's frozen clock. It carries no counts.
28m. **One source for every number:** the list, the rings, the donut, its keys and `urgent-count` all come from `buildAttention`; the split (`overdue`, `near`, `within`; `overdue` = `overdueCount`) is `splitRows` over `buildAttention`'s own rows, so they can never disagree. *(A separate function, not a new field: two existing `buildAttention` tests compare its whole result, and their expected values stay unchanged.)*

### G. Quota
28. **0 LLM requests in this spec** *(Q26)*. Frontend tests use fixtures (an `Api` with a fake fetch for the services test, replaced `Api` methods for hooks and components; no backend, no LLM); the backend endpoint tests run with the LLM unset (`conftest.py`). The real-browser check uses the `llm_not_configured` path, which costs nothing. **At the very end I ask you before one real draft click.**

## Architecture
```
src/
  main.tsx, App.tsx          (layout and wiring only)
  services/  api.ts (the Api class with every endpoint and the shared request logic, and the frozen default instance),
             apiErrors.ts (ApiError, TimeoutError, AbortedError, NetworkError)
  hooks/     useAnalysis.ts, useLiveAttention.ts, useDraft.ts, useClipboard.ts, useSelection.ts, useNow.ts [v3]
  components/ui/         generic, reusable: Button (pill), Badge, Panel, Banner, Collapsible, Spinner,
                         ProgressRing, DonutChart, TrackMarker, Pagination [lists]   [v3: Card → Panel, StatTile dropped]
  components/dashboard/  TopBar (+ WorkdayStrip, UploadForm), Overview (donut + headline + keys; replaces
                         SummaryTiles), CategoryBreakdown, NoticesBand (+ WarningsPanel), AttentionList
                         (+ AttentionRow, SlaRing, Countdown), TimeUnknownBlock, DetailPane (replaces DraftPanel),
                         MessagesTable, Footer
                         (each component in its own folder: Component.tsx, Component.module.css, index.ts)
  utils/     digits.ts, duration.ts, date.ts, orderIds.ts, sortAttention.ts, sla.ts (ring fraction),
             workday.ts (strip position), pagination.ts [lists] (pure functions)
  constants/fa.ts   (every Persian string: category labels, warnings, buttons)
  types/api.ts
  assets/fonts/, styles/ (tokens.css, fonts.css, global.css)
tests/   mirrors src (components/, hooks/, services/, utils/), plus setup.ts and fixtures/
```
Rules:
- `components/ui` knows nothing about Bazarcheh: no fetch, no fixed Persian text, no API types. Props only. *[v3]* `ProgressRing` takes a value 0–1 and a tone, `DonutChart` takes segments and a centre slot, `TrackMarker` takes a position 0–1; the SLA, the minutes and the states are mapped in the dashboard components.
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
5. `utils` (red → green), 6. `services`, 7. `hooks` (done before the v3 change).
   *[v3]* Then, each red → green with test and implementation commits separate, and a stop for your check after every red commit:
   - **7a. v3 tokens:** `styles/tokens.css` to the 28d–28e palette and shape; contrast pairs measured and listed in its comment; a test recomputes each listed pair from the token values (AA text 4.5:1, state graphics and focus 3:1); the near-breach token and its test unchanged.
   - **7b. Backend `sla_business_minutes`** (decision 5a), pytest red → green; `types/api.ts` gets the field.
   - **8. `components/ui`** in the v3 style from the start: Button (pill), Badge, Panel, Banner, Collapsible, Spinner, ProgressRing, DonutChart, TrackMarker.
   - **8a. v3 logic:** `buildAttention` split (28m), `utils/sla.ts` (28i), `utils/workday.ts` (28l), `useSelection` (15a), `useNow` (28l).
   - **9. Dashboard components**, including the XSS fix and audit 15–17, the master/detail layout and the severity column. After step 9 I tell you the look is ready for your review in the browser (decision 28h).
   - **Step 9 checklist** *[added at step 5 review]*: give `Message.received_at` its honest type `string | null` and `AnalyzeResult.category_counts` its honest type `Partial<Record<Category, number>>` (both kept narrow in `types/api.ts` since step 5 so the starter components still type-check), together with the failing tests for audit 15 (time unknown) and audit 17 (missing category, total 0). Step 9 isn't done while either narrow type remains.
10. Real-browser check (`docker compose up --build`, both exports, frozen-clock check of `urgent-count` vs rows, draft via `llm_not_configured`), then your XSS screenshot and NOTES.md.

## Tests (traced to the decisions)
*[Process change, 2026-12-18, the developer's decision, recorded in NOTES.md under Method]* For steps 7b–9, only the tests that protect the QA contract and safety are written test-first: the QA `data-testid`s and their attributes, `urgent-count` = overdue rows with the donut, list and count from `buildAttention`, the XSS tests, a blocked draft with no textarea and no approve button, and the backend `sla_business_minutes` cases. The *[v3]* ui, logic, layout, ring and workday-strip tests listed below are not written; those parts are checked by eye in the browser. Existing tests stay green.
- **Backend** (pytest): candidate selection (originals only, high only, answered ones included, `first_answered_at` = the group's earliest, including an answer on a resend); endpoint results for not overdue, exactly 0, overdue, unknown time, answered before `now`, answered after `now`, a Thursday/holiday `now` (it reuses `sla`); all the 422 cases in decision 1; 5,000 items OK and 5,001 rejected; rows with a duplicate `message_id` kept apart by `row`; the no-classifier import test and the raising-LLM test; the real-export consistency test.
- **utils**: Persian digits (including negatives); duration text for 0, 1, 59, 60, 61, 120, -1, -60, -2370; Jalali/Tehran date; order ID segments (Latin, Persian and Arabic-Indic digits, `XBZ-1` not highlighted, HTML payload kept as text); sort order with ties.
- **services**: `Api` built with a fake fetch (decision 27c); the analyze query includes `now`; each endpoint uses its own timeout; the draft body has exactly the four fields.
- **hooks** (fake timers + mocked `Date.now()`): first paint at the browser's now (addition A, every render recorded); one refresh right after the upload, then every 60 s, plus on `visibilitychange`; a failure keeps the values and sets the stale state; stale replies discarded; a new upload aborts and resets; `useDraft` never fetches without a click, handles blocked/error/retry rules; `useClipboard` success and fallback.
- **components**: every QA `data-testid` present on the right element (`upload-input`, `analyze-button`, `urgent-count`, `attention-row` + both attributes, `draft-button` inside a row, `draft-text` is a `<textarea>`, `draft-approve`, `draft-warning`); `urgent-count` = rows with minutes `<= 0`, and its `data-count` is the same Latin integer; the roles and names of 28a–28c (alerts present, draft button names contain the message id, no live region on the countdown, rows or list); time-unknown rows outside `attention-row`; all 16 draft codes show their sentence; no textarea when blocked; approve copies the edited text; English text in `dir="auto"`; page `dir="rtl"` (index.html test); the XSS tests; audit 17's missing category and total 0; the source-rule tests.
- *[v3]* **backend**: `sla_business_minutes` follows the setting (120 / 180 / 90), is an `int`, and is absent from the CLI output.
- *[v3]* **tokens**: every contrast pair listed in `tokens.css` recomputed from the token values meets its threshold; the near-breach token test kept.
- *[v3]* **ui**: Button variants and disabled state, a native `<button>` with its `type`; Badge tones; ProgressRing clamps 0–1 and is `aria-hidden`; DonutChart draws one arc per non-zero segment, sized by share, and renders the centre slot outside the `aria-hidden` SVG; TrackMarker clamps its position; no Persian text and no API types in `components/ui` (source test).
- *[v3]* **logic**: the split for 0, 1, 30, 31, -5 minutes, and `overdue` = `overdueCount`; ring fraction for `sla`, 90, 30, 0, -10 with `sla` 120 and with 180; strip position at 08:59, 09:00, 13:00, 17:00, 17:01 Tehran from UTC instants; `useSelection` select, clear, cleared by a new upload, cleared when the row leaves the list; `useNow` updates every 60 s and stops on unmount.
- *[v3]* **components**: `draft-button` click selects the row and sends exactly one request, a second click on a row with a draft sends none; a subject click selects with no request; `draft-text` / `draft-approve` / `draft-warning` only in the detail pane and only for the selected row; switching rows keeps each row's edited draft; focus moves to the pane heading; ✕ clears; the selected row leaving the list empties the pane; donut centre is `urgent-count` with `data-count`, and the three keys equal the counts of rows by state; every ring's state matches its row's `data-business-minutes-left`; the severity column shows «جدی» / «عادی»; the workday strip has no open/closed text; the footer credit.
- *[lists]* **components**: with 60 attention rows every `attention-row` is in the DOM (no pagination or virtualization); the messages table shows 25 rows per page, next / previous move a page and are disabled at the ends, the range text reads «نمایش ۲۶ تا ۵۰ از …», and a new upload goes back to page 1. **utils**: `paginate` for page size, first / middle / last page, a page out of range clamped, and 0 rows.
- **By eye, not unit tests**: the look (font, spacing, RTL layout with mixed text) in a real browser; *[v3]* the layout at 390, 640, 1100 and 1400px, tap targets, the fill animation; the XSS screenshot (yours).

## Acceptance criteria
- `npm test` and `npm run build` green; `pytest` green with `LLM_API_KEY` / `LLM_BASE_URL` blanked.
- In the real browser (Docker), on both exports: the `attention-row` count equals the API's attention count at the same now; `urgent-count` equals the rows with minutes `<= 0`; the list updates within a minute without re-uploading, and the network panel shows only `attention-times` requests on ticks (no `analyze`, no `draft`).
- `window.__xss` is `undefined` after uploading `eval_messages.csv` (your screenshot `docs/evidence/xss-after.png`).
- 0 LLM requests used, unless you approve the one draft click at the end.
- *[lists]* At 1400px the queue scrolls inside its own box with its heading fixed above the rows and the detail pane sticky beside it; at 390px the page scrolls (no inner box) and there is no page-wide horizontal scroll; every table row is reachable through the page controls.
- *[v3]* At 390px wide no horizontal page scroll (only the table scrolls); the detail pane stacks under the list below 1100px; rows are one column below 640px; with a frozen clock the donut centre, `data-count` and the overdue rows agree.
- The CLI output and `POST /api/draft` are unchanged (the existing tests still pass).
- **README** documents `POST /api/attention-times` (request, response, the 422 rules, no LLM), the analyze response's `sla_business_minutes` *[v3]* and the dashboard's behaviour (live refresh, draft flow, font and its license). *[approval]*
- **NOTES.md** records this spec's decisions and every mistake caught, as for the other specs. *[approval]*

## Out of scope
Dark mode; sending replies; editing classifications; filters or search; keeping drafts or results across a page reload (Sara uploads again, which costs no LLM request because of the cache); a JS copy of the business calendar.

## Known limitations
- A draft vanishes if its message leaves the list on a refresh (decision 11).
- Between ticks the countdown can be up to a minute old (the brief requires at least one refresh a minute).
- `category_source` shows where an answer came from, not how confident it is.

## Open points (v3, resolved)
3. **Severity column values.** *Resolved: «جدی» / «عادی» from `high_severity` (your decision; the three-level ask withdrawn, because the decision is two-valued, `severity_hint` was proved unreliable in spec 04, and `severity_llm` is empty for rule-classified rows).* You asked for «جدی / متوسط / کم», but the app's own severity is two-valued: `high_severity` (rules OR LLM), sent as `severity: "high" | "normal"`. The only three-level values in the response are `severity_llm` (null on the keyword path, and only half of the "rules OR LLM" decision) and `severity_hint` (never used to decide, spec 04). Showing either as «متوسط / کم» would show a value the list isn't built on. **Recommended:** «جدی» / «عادی» from `high_severity`, which is exactly what puts a message in the list. Alternative: «جدی» from `high_severity`, otherwise the LLM's «متوسط» / «کم» when there is one and «عادی» when not.

## Open points (resolved)
1. Time-unknown messages get **no draft button**, because `draft-button` belongs inside an `attention-row` and they are outside it (decision 7). They never occur in the real data. *(Default, approved.)*
2. `first_answered_at` reveals nothing new to the browser (`answered_at` is already in `messages[]`). *(OK.)*
