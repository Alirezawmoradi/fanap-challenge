// The one HTTP client every service uses (spec 07, decisions 27a-27c). No React, no app state.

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

export interface RequestOptions {
  timeoutMs: number;
  signal?: AbortSignal;
  query?: Record<string, string>;
}

type FetchImpl = typeof globalThis.fetch;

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

export class HttpClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: FetchImpl;

  constructor(options: { baseUrl?: string; fetch?: FetchImpl } = {}) {
    this.baseUrl = options.baseUrl ?? '';
    // Looked up at call time and called as a plain function (an unbound window.fetch throws).
    this.fetchImpl = options.fetch ?? ((input, init) => globalThis.fetch(input, init));
  }

  /** POST JSON, or FormData as is; resolves with the parsed JSON reply. */
  async post<T>(path: string, body: unknown, { timeoutMs, signal, query }: RequestOptions): Promise<T> {
    const url = this.baseUrl + path + (query ? `?${new URLSearchParams(query)}` : '');
    const isForm = body instanceof FormData;

    // One controller for the request, aborted by our timeout or by the caller's signal.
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

export const httpClient = new HttpClient();
