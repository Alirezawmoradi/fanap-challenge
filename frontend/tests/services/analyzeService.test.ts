// Spec 07, decisions 2, 27, 27b.
import { AbortedError, HttpClient } from '../../src/services/http';
import { analyzeService, createAnalyzeService } from '../../src/services/analyzeService';
import { expectTimeout } from '../fixtures/expectTimeout';
import { fakeFetch, hangingFetch, jsonResponse } from '../fixtures/fakeFetch';

afterEach(() => {
  vi.useRealTimers();
});

describe('analyzeService', () => {
  it('posts the file as multipart with the browser now in the query (addition A)', async () => {
    const fake = fakeFetch(() => jsonResponse({ messages: [] }));
    const file = new File(['message_id\n'], 'export.csv', { type: 'text/csv' });
    const service = createAnalyzeService(new HttpClient({ fetch: fake.fetch }));
    await expect(service.analyze(file, '2026-10-26T07:00:00.000Z')).resolves.toEqual({ messages: [] });
    const { url, init } = fake.calls[0];
    expect(url).toBe('/api/analyze?now=2026-10-26T07%3A00%3A00.000Z');
    expect(init.method).toBe('POST');
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get('file')).toBe(file);
  });

  it('times out after 125 s (backend budget 90 s; nginx answers first at 120 s)', async () => {
    const file = new File(['x'], 'e.csv');
    await expectTimeout((c) => createAnalyzeService(c).analyze(file, '2026-10-26T07:00:00.000Z'), 125_000);
  });

  it('passes an external signal through to the pending request', async () => {
    // Aborted while the request is still pending: after it has finished there is nothing to cancel.
    const fake = hangingFetch();
    const controller = new AbortController();
    const result = createAnalyzeService(new HttpClient({ fetch: fake.fetch }))
      .analyze(new File(['x'], 'e.csv'), '2026-10-26T07:00:00.000Z', controller.signal)
      .catch((e: unknown) => e);
    await Promise.resolve(); // let the request start
    expect(fake.calls).toHaveLength(1);
    controller.abort();
    expect(fake.calls[0].init.signal?.aborted).toBe(true); // combined with the timeout signal
    expect(await result).toBeInstanceOf(AbortedError);
  });
});

it('the default instance exists for the app', () => {
  expect(typeof analyzeService.analyze).toBe('function');
});
