// Spec 07, decisions 15-19: one request per click, kept per row; blocked drafts expose no text;
// retry rules; reset on a new upload.
import { act, renderHook, waitFor } from '@testing-library/react';
import { useDraft } from '../../src/hooks/useDraft';
import { draftService } from '../../src/services/draftService';
import { ApiError, NetworkError, TimeoutError } from '../../src/services/http';
import type { Draft } from '../../src/types/api';
import { message } from '../fixtures/analyzeResult';
import { DRAFT_WARNINGS } from '../fixtures/draftWarnings';

afterEach(() => {
  vi.restoreAllMocks();
});

const m7 = message(7, { message_id: 'MD', subject: 'Charged twice', body: 'I was charged twice' });
const m8 = message(8, { message_id: 'MD', customer_id: 'C8', body: 'دو بار پول کم شد' });

function reply(overrides: Partial<Draft>): Draft {
  return { message_id: 'MD', draft: '', language: 'en', blocked: false, warnings: [], ...overrides };
}

describe('useDraft', () => {
  it('never requests a draft on mount or re-render', () => {
    const spy = vi.spyOn(draftService, 'request');
    const { rerender } = renderHook(({ k }) => useDraft(k), { initialProps: { k: 1 } });
    rerender({ k: 1 });
    expect(spy).not.toHaveBeenCalled();
  });

  it('one click → exactly one request with the message → ready with text and language', async () => {
    const spy = vi.spyOn(draftService, 'request').mockResolvedValue(reply({ draft: 'Thank you for writing.' }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    expect(result.current.drafts[7]).toEqual({ status: 'loading' });
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('ready'));
    expect(result.current.drafts[7]).toEqual({ status: 'ready', text: 'Thank you for writing.', language: 'en' });
    expect(spy).toHaveBeenCalledTimes(1);
    expect(spy.mock.calls[0][0]).toBe(m7);
    expect(spy.mock.calls[0][1]).toBeInstanceOf(AbortSignal);
  });

  it('a second click while the row is loading sends nothing', () => {
    const spy = vi.spyOn(draftService, 'request').mockImplementation(() => new Promise(() => undefined));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    act(() => result.current.request(7, m7));
    expect(spy).toHaveBeenCalledTimes(1);
  });

  it('edits change the text of a ready draft', async () => {
    vi.spyOn(draftService, 'request').mockResolvedValue(reply({ draft: 'Draft' }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('ready'));
    act(() => result.current.edit(7, 'Edited by Sara'));
    expect(result.current.drafts[7]).toMatchObject({ status: 'ready', text: 'Edited by Sara' });
  });

  it('a blocked reply exposes the parsed warnings and no text, even if the reply carried some', async () => {
    vi.spyOn(draftService, 'request').mockResolvedValue(
      reply({ blocked: true, draft: 'We will refund 500,000 toman', warnings: [DRAFT_WARNINGS.contains_amount, DRAFT_WARNINGS.contains_digits] }),
    );
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('blocked'));
    const state = result.current.drafts[7];
    expect(state).toEqual({
      status: 'blocked',
      warnings: [
        { code: 'contains_amount', text: DRAFT_WARNINGS.contains_amount.slice('contains_amount: '.length) },
        { code: 'contains_digits', text: DRAFT_WARNINGS.contains_digits.slice('contains_digits: '.length) },
      ],
      retryable: true,
    });
    expect(JSON.stringify(state)).not.toContain('refund');
  });

  it.each([
    ['llm_not_configured', false],
    ['llm_auth', false],
    ['empty_message', false],
    ['llm_rate_limited', true],
    ['llm_timeout', true],
  ] as const)('blocked with %s → retryable %s', async (code, retryable) => {
    vi.spyOn(draftService, 'request').mockResolvedValue(reply({ blocked: true, warnings: [DRAFT_WARNINGS[code]] }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('blocked'));
    expect(result.current.drafts[7]).toMatchObject({ retryable });
  });

  it.each([
    ['api', new ApiError(502, 'Bad Gateway')],
    ['timeout', new TimeoutError(30_000)],
    ['network', new NetworkError(new TypeError('Failed to fetch'))],
    ['unknown', new TypeError('a bug in our code')],
  ])('a %s failure → error state, retryable', async (kind, error) => {
    vi.spyOn(draftService, 'request').mockRejectedValue(error);
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('error'));
    expect(result.current.drafts[7]).toEqual({ status: 'error', kind, retryable: true });
  });

  it('an unblocked reply with an empty draft breaks the contract → error, not an empty textarea', async () => {
    vi.spyOn(draftService, 'request').mockResolvedValue(reply({ draft: '   ' }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('error'));
    expect(result.current.drafts[7]).toEqual({ status: 'error', kind: 'invalid', retryable: true });
  });

  it('retry after a failure sends one new request', async () => {
    const spy = vi
      .spyOn(draftService, 'request')
      .mockRejectedValueOnce(new TimeoutError(30_000))
      .mockResolvedValueOnce(reply({ draft: 'Second try' }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('error'));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('ready'));
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it('rows with the same message_id keep separate drafts', async () => {
    vi.spyOn(draftService, 'request')
      .mockResolvedValueOnce(reply({ draft: 'For row 7' }))
      .mockResolvedValueOnce(reply({ draft: 'برای ردیف ۸', language: 'fa' }));
    const { result } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('ready'));
    act(() => result.current.request(8, m8));
    await waitFor(() => expect(result.current.drafts[8]?.status).toBe('ready'));
    expect(result.current.drafts[7]).toMatchObject({ text: 'For row 7', language: 'en' });
    expect(result.current.drafts[8]).toMatchObject({ text: 'برای ردیف ۸', language: 'fa' });
  });

  it('a new upload (reset key) clears drafts and aborts a pending request; its late reply is dropped', async () => {
    let resolve!: (d: Draft) => void;
    const spy = vi
      .spyOn(draftService, 'request')
      .mockResolvedValueOnce(reply({ draft: 'Old' }))
      .mockImplementationOnce(() => new Promise((res) => (resolve = res)));
    const { result, rerender } = renderHook(({ k }) => useDraft(k), { initialProps: { k: 1 } });
    act(() => result.current.request(7, m7));
    await waitFor(() => expect(result.current.drafts[7]?.status).toBe('ready'));
    act(() => result.current.request(8, m8));
    rerender({ k: 2 });
    expect(result.current.drafts).toEqual({});
    expect((spy.mock.calls[1][1] as AbortSignal).aborted).toBe(true);
    await act(async () => resolve(reply({ draft: 'Late' })));
    expect(result.current.drafts).toEqual({});
  });

  it('unmounting aborts a pending request', () => {
    const spy = vi.spyOn(draftService, 'request').mockImplementation(() => new Promise(() => undefined));
    const { result, unmount } = renderHook(() => useDraft(1));
    act(() => result.current.request(7, m7));
    unmount();
    expect((spy.mock.calls[0][1] as AbortSignal).aborted).toBe(true);
  });
});
