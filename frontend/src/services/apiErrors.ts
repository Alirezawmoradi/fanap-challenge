// Errors thrown by the Api class (services/api.ts), checked by the hooks and utils/errors.ts.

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
