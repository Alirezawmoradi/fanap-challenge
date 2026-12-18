// Spec 07, decisions 2, 15, 27, 27a-27c: one Api class with every endpoint and the shared request
// logic; tests build their own Api with a fake fetch (no global mocking).
import api, { Api } from '../../src/services/api';
import { AbortedError, ApiError, NetworkError, TimeoutError } from '../../src/services/apiErrors';
import { expectTimeout } from '../fixtures/expectTimeout';
import { fakeFetch, hangingFetch, jsonResponse, textResponse } from '../fixtures/fakeFetch';

afterEach(() => {
  vi.useRealTimers();
});

const NOW = '2026-10-26T07:00:00.000Z';
const items = [{ row: 0, message_id: 'M0', received_at: '2026-10-26T06:00:00Z', first_answered_at: null }];
// A full message: only the four contract fields may be sent (spec 06: customer text only via subject/body).
const message = {
  message_id: 'M1',
  customer_id: 'C1',
  subject: 'Charged twice',
  body: 'I was charged twice',
  category: 'payment',
  received_at: '2026-10-26T06:00:00Z',
  severity_hint: 'high',
};

describe('the default instance', () => {
  it('is a frozen Api', () => {
    expect(api).toBeInstanceOf(Api);
    expect(Object.isFrozen(api)).toBe(true);
  });
});

describe('Api.analyze', () => {
  it('posts the file as multipart, without a Content-Type, with the browser now in the query (addition A)', async () => {
    const fake = fakeFetch(() => jsonResponse({ messages: [] }));
    const file = new File(['message_id\n'], 'export.csv', { type: 'text/csv' });
    await expect(new Api('/api', fake.fetch).analyze(file, NOW)).resolves.toEqual({ messages: [] });
    const { url, init } = fake.calls[0];
    expect(url).toBe('/api/analyze?now=2026-10-26T07%3A00%3A00.000Z');
    expect(init.method).toBe('POST');
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get('file')).toBe(file);
    expect(new Headers(init.headers).has('Content-Type')).toBe(false); // the browser adds the boundary
  });

  it('times out after 125 s (backend budget 90 s; nginx answers first at 120 s)', async () => {
    await expectTimeout((a) => a.analyze(new File(['x'], 'e.csv'), NOW), 125_000);
  });

  it('passes an external signal through to the pending request', async () => {
    // Aborted while the request is still pending: after it has finished there is nothing to cancel.
    const fake = hangingFetch();
    const controller = new AbortController();
    const result = new Api('/api', fake.fetch)
      .analyze(new File(['x'], 'e.csv'), NOW, controller.signal)
      .catch((e: unknown) => e);
    await Promise.resolve(); // let the request start
    expect(fake.calls).toHaveLength(1);
    controller.abort();
    expect(fake.calls[0].init.signal?.aborted).toBe(true); // merged with the timeout signal
    expect(await result).toBeInstanceOf(AbortedError);
  });
});

describe('Api.attentionTimes', () => {
  it('posts JSON to baseUrl + path and returns the parsed reply', async () => {
    const reply = { now: '2026-10-26T07:00:00Z', items: [] };
    const fake = fakeFetch(() => jsonResponse(reply));
    await expect(new Api('http://x/api', fake.fetch).attentionTimes(NOW, items)).resolves.toEqual(reply);
    expect(fake.calls).toHaveLength(1);
    const { url, init } = fake.calls[0];
    expect(url).toBe('http://x/api/attention-times');
    expect(init.method).toBe('POST');
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json');
    expect(init.signal).toBeInstanceOf(AbortSignal);
  });

  it('posts now and the candidates exactly as given', async () => {
    const fake = fakeFetch(() => jsonResponse({ now: '2026-10-26T07:00:00Z', items: [] }));
    await new Api('/api', fake.fetch).attentionTimes(NOW, items);
    expect(fake.calls[0].url).toBe('/api/attention-times');
    expect(JSON.parse(fake.calls[0].init.body as string)).toEqual({ now: NOW, items });
  });

  it('times out after 10 s', async () => {
    await expectTimeout((a) => a.attentionTimes(NOW, items), 10_000);
  });
});

describe('Api.draft', () => {
  it('posts exactly message_id, customer_id, subject and body', async () => {
    const reply = { message_id: 'M1', draft: 'x', language: 'en', blocked: false, warnings: [] };
    const fake = fakeFetch(() => jsonResponse(reply));
    await expect(new Api('/api', fake.fetch).draft(message)).resolves.toEqual(reply);
    expect(fake.calls[0].url).toBe('/api/draft');
    expect(fake.calls[0].init.method).toBe('POST');
    expect(JSON.parse(fake.calls[0].init.body as string)).toEqual({
      message_id: 'M1',
      customer_id: 'C1',
      subject: 'Charged twice',
      body: 'I was charged twice',
    });
  });

  it('times out after 30 s (backend draft timeout 20 s)', async () => {
    await expectTimeout((a) => a.draft(message), 30_000);
  });
});

describe('request: errors (shared by every endpoint; checked through draft)', () => {
  async function failure(response: Response): Promise<unknown> {
    return new Api('/api', fakeFetch(() => response).fetch).draft(message).then(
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
    const e = await new Api('/api', (() => Promise.reject(boom)) as typeof fetch).draft(message).catch((err: unknown) => err);
    expect(e).toBeInstanceOf(NetworkError);
    expect((e as NetworkError).cause).toBe(boom);
  });

  it('an AbortError from fetch is still an AbortedError, not a NetworkError', async () => {
    const abort = new DOMException('The operation was aborted.', 'AbortError');
    const e = await new Api('/api', (() => Promise.reject(abort)) as typeof fetch).draft(message).catch((err: unknown) => err);
    expect(e).toBeInstanceOf(AbortedError);
    expect(e).not.toBeInstanceOf(NetworkError);
  });
});

describe('request: timer and abort (shared by every endpoint)', () => {
  it.each([
    ['success', () => jsonResponse({ message_id: 'M1', draft: 'x', language: 'en', blocked: false, warnings: [] })],
    ['ApiError', () => jsonResponse({ detail: 'x' }, 500)],
  ])('clears its timer after %s', async (_name, respond) => {
    vi.useFakeTimers();
    await new Api('/api', fakeFetch(respond).fetch).draft(message).catch(() => undefined);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('clears its timer after a network error', async () => {
    vi.useFakeTimers();
    await new Api('/api', (() => Promise.reject(new TypeError('x'))) as typeof fetch).draft(message).catch(() => undefined);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('an external abort rejects with AbortedError, never TimeoutError, and clears the timer', async () => {
    vi.useFakeTimers();
    const controller = new AbortController();
    const result = new Api('/api', hangingFetch().fetch).draft(message, controller.signal).catch((e: unknown) => e);
    controller.abort();
    const e = await result;
    expect(e).toBeInstanceOf(AbortedError);
    expect(e).not.toBeInstanceOf(TimeoutError);
    expect(vi.getTimerCount()).toBe(0);
  });

  it('an already-aborted signal rejects with AbortedError', async () => {
    const controller = new AbortController();
    controller.abort();
    await expect(new Api('/api', hangingFetch().fetch).draft(message, controller.signal)).rejects.toBeInstanceOf(
      AbortedError,
    );
  });

  it('the timeout wins when it fires before the external signal', async () => {
    vi.useFakeTimers();
    const controller = new AbortController();
    const result = new Api('/api', hangingFetch().fetch)
      .attentionTimes(NOW, items, controller.signal)
      .catch((e: unknown) => e);
    await vi.advanceTimersByTimeAsync(10_000);
    controller.abort(); // too late: already timed out
    expect(await result).toBeInstanceOf(TimeoutError);
  });
});
