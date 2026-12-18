// Every backend endpoint the dashboard calls, in one place (spec 07, decisions 27-27c).
// No React and no app state. Used through the frozen default instance at the bottom.
import type { AnalyzeResult, AttentionCandidate, AttentionTimesResult, Draft, Message } from '../types/api';

/** The server answered, but not with success (or not with JSON). */
export class ApiError extends Error {
  name = 'ApiError';
  constructor(
    readonly status: number,
    readonly detail: string,
  ) {
    super(`HTTP ${status}: ${detail}`);
  }
}

/** No answer within the request's own timeout. */
export class TimeoutError extends Error {
  name = 'TimeoutError';
  constructor(readonly timeoutMs: number) {
    super(`no answer within ${timeoutMs} ms`);
  }
}

/** Cancelled by the caller (a new upload, unmount): not a failure to show. */
export class AbortedError extends Error {
  name = 'AbortedError';
  constructor() {
    super('request aborted');
  }
}

/** fetch itself rejected (no connection). The original is kept in `cause`, so a bug in our own
 *  code (also a TypeError) can still be told apart and isn't hidden as a connection problem. */
export class NetworkError extends Error {
  name = 'NetworkError';
  constructor(readonly cause: unknown) {
    super('network request failed');
  }
}

/** The backend's 90 s LLM budget plus parsing; just over nginx's 120 s, so nginx answers first. */
export const ANALYZE_TIMEOUT_MS = 125_000;
export const ATTENTION_TIMEOUT_MS = 10_000;
/** The backend's draft timeout is 20 s, well under nginx's 120 s. */
export const DRAFT_TIMEOUT_MS = 30_000;

export type DraftRequest = Pick<Message, 'message_id' | 'customer_id' | 'subject' | 'body'>;

type FetchImpl = typeof globalThis.fetch;

interface RequestOptions {
  body: unknown; // JSON-encoded, or a FormData sent as is
  timeoutMs: number;
  signal?: AbortSignal;
  query?: Record<string, string>;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

/** FastAPI's `{"detail": ...}` (a string, or a list for 422), else the response text. */
async function readDetail(res: Response): Promise<string> {
  const text = await res.text();
  try {
    const parsed: unknown = JSON.parse(text);
    if (parsed && typeof parsed === 'object' && 'detail' in parsed) {
      const { detail } = parsed as { detail: unknown };
      return typeof detail === 'string' ? detail : JSON.stringify(detail);
    }
  } catch {
    // not JSON (e.g. an nginx error page): the text is the detail
  }
  return text;
}

export class Api {
  private readonly fetchImpl: FetchImpl;

  constructor(
    private readonly baseUrl = '/api',
    fetchImpl?: FetchImpl,
  ) {
    // Looked up at call time and called as a plain function (an unbound window.fetch throws).
    this.fetchImpl = fetchImpl ?? ((input, init) => globalThis.fetch(input, init));
  }

  /** Upload an export; `now` is the browser's clock, so the first paint is already right. */
  analyze(file: File, now: string, signal?: AbortSignal): Promise<AnalyzeResult> {
    const form = new FormData();
    form.append('file', file);
    return this.request<AnalyzeResult>('/analyze', { body: form, query: { now }, timeoutMs: ANALYZE_TIMEOUT_MS, signal });
  }

  /** Business minutes at the browser's `now` for the upload's candidates, echoed as given. No LLM. */
  attentionTimes(now: string, items: readonly AttentionCandidate[], signal?: AbortSignal): Promise<AttentionTimesResult> {
    return this.request<AttentionTimesResult>('/attention-times', { body: { now, items }, timeoutMs: ATTENTION_TIMEOUT_MS, signal });
  }

  /** One draft, only ever on Sara's click. Sends exactly the four contract fields. */
  draft(message: DraftRequest, signal?: AbortSignal): Promise<Draft> {
    const { message_id, customer_id, subject, body } = message;
    return this.request<Draft>('/draft', { body: { message_id, customer_id, subject, body }, timeoutMs: DRAFT_TIMEOUT_MS, signal });
  }

  /** POST with a timeout, the caller's signal merged by hand, and typed errors. */
  private async request<T>(path: string, { body, timeoutMs, signal, query }: RequestOptions): Promise<T> {
    const url = this.baseUrl + path + (query ? `?${new URLSearchParams(query)}` : '');
    const isForm = body instanceof FormData;

    // One controller for the request, aborted by our timeout or by the caller's signal
    // (merged by hand: jsdom, and older browsers, have no AbortSignal.any).
    const controller = new AbortController();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, timeoutMs);
    const onCallerAbort = () => controller.abort();
    if (signal?.aborted) controller.abort();
    else signal?.addEventListener('abort', onCallerAbort, { once: true });

    const stopped = (error: unknown): Error | null => {
      if (timedOut) return new TimeoutError(timeoutMs);
      if (controller.signal.aborted || isAbortError(error)) return new AbortedError();
      return null;
    };

    try {
      let res: Response;
      try {
        res = await this.fetchImpl(url, {
          method: 'POST',
          headers: isForm ? undefined : { 'Content-Type': 'application/json' },
          body: isForm ? body : JSON.stringify(body),
          signal: controller.signal,
        });
      } catch (error) {
        throw stopped(error) ?? new NetworkError(error);
      }
      if (!res.ok) throw new ApiError(res.status, await readDetail(res));
      try {
        return (await res.json()) as T;
      } catch (error) {
        throw stopped(error) ?? new ApiError(res.status, 'the response is not valid JSON');
      }
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener('abort', onCallerAbort);
    }
  }
}

const api = new Api();
Object.freeze(api);
export default api;
