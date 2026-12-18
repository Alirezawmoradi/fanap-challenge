// Spec 07, decisions 2-4, 6-8: first paint at the browser's now, a refresh right after the upload,
// then every 60 s and on tab return; failures keep the values; stale replies are discarded; no LLM.
import { act, renderHook } from '@testing-library/react';
import { useLiveAttention } from '../../src/hooks/useLiveAttention';
import { analyzeService } from '../../src/services/analyzeService';
import { attentionService } from '../../src/services/attentionService';
import { draftService } from '../../src/services/draftService';
import { NetworkError } from '../../src/services/http';
import type { AnalyzeResult } from '../../src/types/api';
import { analyzeResult, T0, timesReply } from '../fixtures/analyzeResult';

type Snapshot = { rows: Array<[number, number]>; timeUnknown: number[]; overdue: number };

function snapshot(a: ReturnType<typeof useLiveAttention>): Snapshot {
  return {
    rows: a.attention.rows.map((r) => [r.row, r.minutesLeft]),
    timeUnknown: a.attention.timeUnknown.map((r) => r.row),
    overdue: a.attention.overdueCount,
  };
}

// What the fixture's upload computed at T0: row 1 overdue by 10, row 0 30 min left, row 2 unknown.
const AT_T0: Snapshot = { rows: [[1, -10], [0, 30]], timeUnknown: [2], overdue: 1 };
const SAME_AS_T0 = timesReply(T0, [[0, 30], [1, -10], [2, null]]);

function setVisibility(state: 'visible' | 'hidden') {
  Object.defineProperty(document, 'visibilityState', { value: state, configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
}

async function flush() {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(T0);
  Object.defineProperty(document, 'visibilityState', { value: 'visible', configurable: true });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe('useLiveAttention', () => {
  it('is empty and sends nothing without a result', async () => {
    const spy = vi.spyOn(attentionService, 'times');
    const { result } = renderHook(() => useLiveAttention(null));
    await flush();
    expect(snapshot(result.current)).toEqual({ rows: [], timeUnknown: [], overdue: 0 });
    expect(spy).not.toHaveBeenCalled();
  });

  it('first paint uses the upload values; with a frozen clock no render ever shows anything else (addition A)', async () => {
    vi.spyOn(attentionService, 'times').mockResolvedValue(SAME_AS_T0);
    const renders: Snapshot[] = [];
    const reply = analyzeResult();
    renderHook(() => {
      const live = useLiveAttention(reply);
      renders.push(snapshot(live));
      return live;
    });
    expect(renders[0]).toEqual(AT_T0); // the very first render, before any refresh reply
    await flush(); // the first-paint refresh answers with the same values
    expect(renders.length).toBeGreaterThan(0);
    for (const r of renders) expect(r).toEqual(AT_T0);
  });

  it('refreshes once right after the upload with the browser now and the candidates as given', async () => {
    const spy = vi.spyOn(attentionService, 'times').mockResolvedValue(SAME_AS_T0);
    const reply = analyzeResult();
    renderHook(() => useLiveAttention(reply));
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);
    const [now, items, signal] = spy.mock.calls[0];
    expect(now).toBe('2026-10-26T07:00:00.000Z');
    expect(items).toBe(reply.attention_candidates);
    expect(signal).toBeInstanceOf(AbortSignal);
  });

  it('refreshes every 60 s with the new Date.now() and applies the reply', async () => {
    const spy = vi
      .spyOn(attentionService, 'times')
      .mockResolvedValueOnce(SAME_AS_T0)
      .mockResolvedValueOnce(timesReply(T0 + 60_000, [[0, 29], [1, -11], [2, null]]));
    const reply = analyzeResult();
    const { result } = renderHook(() => useLiveAttention(reply));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(59_999);
    });
    expect(spy).toHaveBeenCalledTimes(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(spy).toHaveBeenCalledTimes(2);
    expect(spy.mock.calls[1][0]).toBe('2026-10-26T07:01:00.000Z');
    expect(snapshot(result.current)).toEqual({ rows: [[1, -11], [0, 29]], timeUnknown: [2], overdue: 1 });
  });

  it('rows, order and urgent-count change together when a row crosses the deadline', async () => {
    vi.spyOn(attentionService, 'times')
      .mockResolvedValueOnce(SAME_AS_T0)
      .mockResolvedValueOnce(timesReply(T0 + 60_000, [[0, 0], [1, -11], [2, null]]));
    const reply = analyzeResult();
    const { result } = renderHook(() => useLiveAttention(reply));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(snapshot(result.current)).toEqual({ rows: [[1, -11], [0, 0]], timeUnknown: [2], overdue: 2 });
  });

  it('a message answered by now leaves the list', async () => {
    vi.spyOn(attentionService, 'times').mockResolvedValue(timesReply(T0, [[0, 30], [1, null, false], [2, null]]));
    const reply = analyzeResult();
    const { result } = renderHook(() => useLiveAttention(reply));
    await flush();
    expect(snapshot(result.current)).toEqual({ rows: [[0, 30]], timeUnknown: [2], overdue: 0 });
  });

  it('refreshes when the tab becomes visible again, not when it is hidden', async () => {
    const spy = vi.spyOn(attentionService, 'times').mockResolvedValue(SAME_AS_T0);
    const reply = analyzeResult();
    renderHook(() => useLiveAttention(reply));
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);
    act(() => setVisibility('hidden'));
    await flush();
    expect(spy).toHaveBeenCalledTimes(1);
    act(() => setVisibility('visible'));
    await flush();
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it('a failed refresh keeps the last values and marks them stale until the next success', async () => {
    vi.spyOn(attentionService, 'times')
      .mockResolvedValueOnce(SAME_AS_T0)
      .mockRejectedValueOnce(new NetworkError(new TypeError('Failed to fetch')))
      .mockResolvedValueOnce(timesReply(T0 + 120_000, [[0, 28], [1, -12], [2, null]]));
    const reply = analyzeResult();
    const { result } = renderHook(() => useLiveAttention(reply));
    await flush();
    expect(result.current.refreshFailed).toBe(false);
    expect(result.current.lastUpdated).toBe(T0);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(result.current.refreshFailed).toBe(true);
    expect(snapshot(result.current)).toEqual(AT_T0);
    expect(result.current.lastUpdated).toBe(T0); // the time of the values still shown
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(result.current.refreshFailed).toBe(false);
    expect(result.current.lastUpdated).toBe(T0 + 120_000);
  });

  it('a newer refresh aborts the pending one, whose late reply is discarded', async () => {
    let resolveFirst!: (v: ReturnType<typeof timesReply>) => void;
    const spy = vi
      .spyOn(attentionService, 'times')
      .mockImplementationOnce(() => new Promise((res) => (resolveFirst = res)))
      .mockResolvedValueOnce(timesReply(T0 + 60_000, [[0, 29], [1, -11], [2, null]]));
    const reply = analyzeResult();
    const { result } = renderHook(() => useLiveAttention(reply));
    await flush();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000); // the first refresh is still pending
    });
    expect((spy.mock.calls[0][2] as AbortSignal).aborted).toBe(true);
    await act(async () => resolveFirst(timesReply(T0, [[0, 99], [1, 99], [2, null]])));
    expect(snapshot(result.current).rows).toEqual([[1, -11], [0, 29]]);
  });

  it('a new upload resets: the old refresh is aborted and its reply discarded', async () => {
    let resolveOld!: (v: ReturnType<typeof timesReply>) => void;
    const spy = vi
      .spyOn(attentionService, 'times')
      .mockImplementationOnce(() => new Promise((res) => (resolveOld = res)))
      .mockResolvedValueOnce(timesReply(T0, [[0, 5]]));
    const first = analyzeResult();
    const second: AnalyzeResult = { ...analyzeResult(), attention_candidates: [first.attention_candidates[0]] };
    second.messages = second.messages.map((m, i) => (i === 0 ? { ...m, business_minutes_left: 5 } : { ...m, needs_attention: false, business_minutes_left: null }));
    const { result, rerender } = renderHook(({ r }) => useLiveAttention(r), { initialProps: { r: first } });
    await flush();
    rerender({ r: second });
    expect((spy.mock.calls[0][2] as AbortSignal).aborted).toBe(true);
    expect(snapshot(result.current)).toEqual({ rows: [[0, 5]], timeUnknown: [], overdue: 0 }); // second upload's own values
    await act(async () => resolveOld(timesReply(T0, [[0, -99], [1, -99], [2, null]])));
    await flush();
    expect(snapshot(result.current)).toEqual({ rows: [[0, 5]], timeUnknown: [], overdue: 0 });
  });

  it('unmounting stops the timer and aborts a pending refresh', async () => {
    const spy = vi.spyOn(attentionService, 'times').mockImplementation(() => new Promise(() => undefined));
    const reply = analyzeResult();
    const { unmount } = renderHook(() => useLiveAttention(reply));
    await flush();
    unmount();
    expect((spy.mock.calls[0][2] as AbortSignal).aborted).toBe(true);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(180_000);
    });
    expect(spy).toHaveBeenCalledTimes(1);
  });

  it('never calls analyze or draft, however long it runs (live costs no LLM request)', async () => {
    const analyze = vi.spyOn(analyzeService, 'analyze');
    const draft = vi.spyOn(draftService, 'request');
    const times = vi.spyOn(attentionService, 'times').mockResolvedValue(SAME_AS_T0);
    const reply = analyzeResult();
    renderHook(() => useLiveAttention(reply));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10 * 60_000);
    });
    expect(times).toHaveBeenCalledTimes(11); // right after the upload + 10 ticks
    expect(analyze).not.toHaveBeenCalled();
    expect(draft).not.toHaveBeenCalled();
  });
});
