// Spec 07, decisions 15, 27, 27b.
import { HttpClient } from '../../src/services/http';
import { createDraftService, draftService } from '../../src/services/draftService';
import { expectTimeout } from '../fixtures/expectTimeout';
import { fakeFetch, jsonResponse } from '../fixtures/fakeFetch';

afterEach(() => {
  vi.useRealTimers();
});

describe('draftService', () => {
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

  it('posts exactly message_id, customer_id, subject and body', async () => {
    const reply = { message_id: 'M1', draft: 'x', language: 'en', blocked: false, warnings: [] };
    const fake = fakeFetch(() => jsonResponse(reply));
    const service = createDraftService(new HttpClient({ fetch: fake.fetch }));
    await expect(service.request(message)).resolves.toEqual(reply);
    expect(fake.calls[0].url).toBe('/api/draft');
    expect(JSON.parse(fake.calls[0].init.body as string)).toEqual({
      message_id: 'M1',
      customer_id: 'C1',
      subject: 'Charged twice',
      body: 'I was charged twice',
    });
  });

  it('times out after 30 s (backend draft timeout 20 s)', async () => {
    await expectTimeout((c) => createDraftService(c).request(message), 30_000);
  });
});

it('the default instance exists for the app', () => {
  expect(typeof draftService.request).toBe('function');
});
