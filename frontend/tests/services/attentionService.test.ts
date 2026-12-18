// Spec 07, decisions 1, 27, 27b.
import { HttpClient } from '../../src/services/http';
import { attentionService, createAttentionService } from '../../src/services/attentionService';
import { expectTimeout } from '../fixtures/expectTimeout';
import { fakeFetch, jsonResponse } from '../fixtures/fakeFetch';

afterEach(() => {
  vi.useRealTimers();
});

describe('attentionService', () => {
  const items = [{ row: 0, message_id: 'M0', received_at: '2026-10-26T06:00:00Z', first_answered_at: null }];

  it('posts now and the candidates exactly as given', async () => {
    const reply = { now: '2026-10-26T07:00:00Z', items: [] };
    const fake = fakeFetch(() => jsonResponse(reply));
    const service = createAttentionService(new HttpClient({ fetch: fake.fetch }));
    await expect(service.times('2026-10-26T07:00:00.000Z', items)).resolves.toEqual(reply);
    expect(fake.calls[0].url).toBe('/api/attention-times');
    expect(fake.calls[0].init.method).toBe('POST');
    expect(JSON.parse(fake.calls[0].init.body as string)).toEqual({ now: '2026-10-26T07:00:00.000Z', items });
  });

  it('times out after 10 s', async () => {
    await expectTimeout((c) => createAttentionService(c).times('2026-10-26T07:00:00.000Z', items), 10_000);
  });
});

it('the default instance exists for the app', () => {
  expect(typeof attentionService.times).toBe('function');
});
