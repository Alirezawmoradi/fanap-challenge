// Spec 07, decision 27a/27c: one HttpClient owns timeout, abort, errors and JSON; tests inject fetch.
import { AbortedError, ApiError, HttpClient, NetworkError, TimeoutError, httpClient } from '../../src/services/http';
import { fakeFetch, hangingFetch, jsonResponse, textResponse } from '../fixtures/fakeFetch';

afterEach(() => {
  vi.useRealTimers();
});

describe('HttpClient: requests', () => {
  it('posts JSON to baseUrl + path and returns the parsed reply', async () => {
    const fake = fakeFetch(() => jsonResponse({ ok: 1 }));
    const client = new HttpClient({ baseUrl: 'http://x', fetch: fake.fetch });
    await expect(client.post('/api/thing', { a: 1 }, { timeoutMs: 1000 })).resolves.toEqual({ ok: 1 });
    expect(fake.calls).toHaveLength(1);
    const { url, init } = fake.calls[0];
    expect(url).toBe('http://x/api/thing');
    expect(init.method).toBe('POST');
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json');
    expect(init.body).toBe('{"a":1}');
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it('sends FormData as is, without a Content-Type (the browser adds the boundary)', async () => {
    const fake = fakeFetch(() => jsonResponse({}));
    const form = new FormData();
    form.append('k', 'v');
    await new HttpClient({ fetch: fake.fetch }).post('/api/up', form, { timeoutMs: 1000 });
    expect(fake.calls[0].init.body).toBe(form);
    expect(new Headers(fake.calls[0].init.headers).has('Content-Type')).toBe(false);
  });

  it('encodes query parameters', async () => {
    const fake = fakeFetch(() => jsonResponse({}));
    await new HttpClient({ fetch: fake.fetch }).post('/api/analyze', {}, {
      timeoutMs: 1000,
      query: { now: '2026-10-26T07:00:00.000Z' },
    });
    expect(fake.calls[0].url).toBe('/api/analyze?now=2026-10-26T07%3A00%3A00.000Z');
  });

  it('the shared instance is an HttpClient', () => {
    expect(httpClient).toBeInstanceOf(HttpClient);
  });
});

describe('HttpClient: errors', () => {
  async function failure(response: Response): Promise<unknown> {
    const client = new HttpClient({ fetch: fakeFetch(() => response).fetch });
    return client.post('/api/x', {}, { timeoutMs: 1000 }).then(
      () => 'resolved',
      (e: unknown) => e,
    );
  }

  it('!res.ok → ApiError with the status and FastAPI detail', async () => {
    const e = await failure(jsonResponse({ detail: 'uploaded file is empty' }, 400));
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({ status: 400, detail: 'uploaded file is empty' });
  });

  it('a structured detail (422 from pydantic) becomes its JSON text', async () => {
    const detail = [{ loc: ['body', 'now'], msg: 'Field required', type: 'missing' }];
    const e = await failure(jsonResponse({ detail }, 422));
    expect(e).toMatchObject({ status: 422, detail: JSON.stringify(detail) });
  });

  it('a non-JSON error page (e.g. nginx 502) → ApiError with the text', async () => {
    const e = await failure(textResponse('<html>Bad Gateway</html>', 502));
    expect(e).toMatchObject({ status: 502, detail: '<html>Bad Gateway</html>' });
  });

  it('invalid JSON in a 2xx reply → ApiError', async () => {
    const e = await failure(new Response('not json', { status: 200 }));
    expect(e).toBeInstanceOf(ApiError);
    expect(e).toMatchObject({ status: 200 });
  });

  it('a fetch rejection → NetworkError that keeps the original in cause', async () => {
    const boom = new TypeError('Failed to fetch');
    const client = new HttpClient({ fetch: (() => Promise.reject(boom)) as typeof fetch });
    const e = await client.post('/api/x', {}, { timeoutMs: 1000 }).catch((err: unknown) => err);
    expect(e).toBeInstanceOf(NetworkError);
    expect((e as NetworkError).cause).toBe(boom);
  });

  it('an AbortError from fetch is still an AbortedError, not a NetworkError', async () => {
    const abort = new DOMException('The operation was aborted.', 'AbortError');
    const client = new HttpClient({ fetch: (() => Promise.reject(abort)) as typeof fetch });
    const e = await client.post('/api/x', {}, { timeoutMs: 1000 }).catch((err: unknown) => err);
    expect(e).toBeInstanceOf(AbortedError);
    expect(e).not.toBeInstanceOf(NetworkError);
  });
});

describe('HttpClient: timeout and abort', () => {
  it('times out after timeoutMs with a TimeoutError, not before', async () => {
    vi.useFakeTimers();
    const client = new HttpClient({ fetch: hangingFetch().fetch });
    const result = client.post('/api/slow', {}, { timeoutMs: 1000 }).then(
      () => 'resolved',
      (e: unknown) => e,
    );
    await vi.advanceTimersByTimeAsync(999);
    const settled = await Promise.race([result, Promise.resolve('pending')]);
    expect(settled).toBe('pending');
    await vi.advanceTimersByTimeAsync(1);
    expect(await result).toBeInstanceOf(TimeoutError);
  });

  it.each([
    ['success', () => jsonResponse({})],
    ['ApiError', () => jsonResponse({ detail: 'x' }, 500)],
  ])('clears its timer after %s', async (_name, respond) => {
    vi.useFakeTimers();
    const client = new HttpClient({ fetch: fakeFetch(respond).fetch });
    await client.post('/api/x', {}, { timeoutMs: 1000 }).catch(() => undefined);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('clears its timer after a network error', async () => {
    vi.useFakeTimers();
    const client = new HttpClient({ fetch: (() => Promise.reject(new TypeError('x'))) as typeof fetch });
    await client.post('/api/x', {}, { timeoutMs: 1000 }).catch(() => undefined);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('an external abort rejects with AbortedError, never TimeoutError, and clears the timer', async () => {
    vi.useFakeTimers();
    const controller = new AbortController();
    const client = new HttpClient({ fetch: hangingFetch().fetch });
    const result = client.post('/api/x', {}, { timeoutMs: 1000, signal: controller.signal }).catch((e: unknown) => e);
    controller.abort();
    const e = await result;
    expect(e).toBeInstanceOf(AbortedError);
    expect(e).not.toBeInstanceOf(TimeoutError);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('an already-aborted signal rejects with AbortedError', async () => {
    const controller = new AbortController();
    controller.abort();
    const client = new HttpClient({ fetch: hangingFetch().fetch });
    await expect(client.post('/api/x', {}, { timeoutMs: 1000, signal: controller.signal })).rejects.toBeInstanceOf(
      AbortedError,
    );
  });

  it('the timeout wins when it fires before the external signal', async () => {
    vi.useFakeTimers();
    const controller = new AbortController();
    const client = new HttpClient({ fetch: hangingFetch().fetch });
    const result = client.post('/api/x', {}, { timeoutMs: 500, signal: controller.signal }).catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(500);
    controller.abort(); // too late: already timed out
    expect(await result).toBeInstanceOf(TimeoutError);
  });
});
