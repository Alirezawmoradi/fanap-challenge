// Fake fetch implementations injected into HttpClient (spec 07, decision 27c): no global mocking.

export interface FakeCall {
  url: string;
  init: RequestInit;
}

/** Records every call and answers with `respond(call)`. */
export function fakeFetch(respond: (call: FakeCall) => Response | Promise<Response>) {
  const calls: FakeCall[] = [];
  const fetch = ((input: RequestInfo | URL, init: RequestInit = {}) => {
    const call = { url: String(input), init };
    calls.push(call);
    return Promise.resolve().then(() => respond(call));
  }) as typeof globalThis.fetch;
  return { fetch, calls };
}

/** Never answers; rejects with an AbortError when the request's signal aborts, like real fetch. */
export function hangingFetch() {
  return fakeFetch(
    (call) =>
      new Promise<Response>((_resolve, reject) => {
        const signal = call.init.signal;
        const abort = () => reject(new DOMException('The operation was aborted.', 'AbortError'));
        if (signal?.aborted) abort();
        signal?.addEventListener('abort', abort);
      }),
  );
}

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

export function textResponse(body: string, status: number): Response {
  return new Response(body, { status, headers: { 'Content-Type': 'text/html' } });
}
