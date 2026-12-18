// Spec 07, decisions 2, 4, 26: upload with the browser's now, error states, abort on a new upload.
import { act, renderHook, waitFor } from '@testing-library/react';
import { useAnalysis } from '../../src/hooks/useAnalysis';
import { analyzeService } from '../../src/services/analyzeService';
import { ApiError, NetworkError, TimeoutError } from '../../src/services/http';
import { analyzeResult, T0 } from '../fixtures/analyzeResult';

const file = new File(['message_id\n'], 'export.csv', { type: 'text/csv' });

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

function deferred<T>() {
  let resolve!: (v: T) => void;
  let reject!: (e: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('useAnalysis', () => {
  it('starts idle with no result and sends nothing', () => {
    const spy = vi.spyOn(analyzeService, 'analyze');
    const { result } = renderHook(() => useAnalysis());
    expect(result.current.state).toMatchObject({ status: 'idle', result: null, error: null, generation: 0 });
    expect(spy).not.toHaveBeenCalled();
  });

  it("uploads with the browser's Date.now() as now (addition A) and stores the result", async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    vi.setSystemTime(T0);
    const reply = analyzeResult();
    const spy = vi.spyOn(analyzeService, 'analyze').mockResolvedValue(reply);
    const { result } = renderHook(() => useAnalysis());
    act(() => result.current.analyze(file));
    expect(result.current.state.status).toBe('loading');
    expect(result.current.state.generation).toBe(1);
    await waitFor(() => expect(result.current.state.status).toBe('success'));
    expect(result.current.state.result).toBe(reply);
    expect(spy).toHaveBeenCalledTimes(1);
    const [sentFile, sentNow, signal] = spy.mock.calls[0];
    expect(sentFile).toBe(file);
    expect(sentNow).toBe('2026-10-26T07:00:00.000Z');
    expect(signal).toBeInstanceOf(AbortSignal);
  });

  it.each([
    ['api', new ApiError(400, 'uploaded file is empty'), { kind: 'api', status: 400, detail: 'uploaded file is empty' }],
    ['timeout', new TimeoutError(125_000), { kind: 'timeout' }],
    ['network', new NetworkError(new TypeError('Failed to fetch')), { kind: 'network' }],
    ['unknown', new TypeError("Cannot read properties of undefined (reading 'x')"), { kind: 'unknown' }],
  ])('a %s failure clears the previous result and records the error kind', async (_n, error, expected) => {
    const spy = vi.spyOn(analyzeService, 'analyze').mockResolvedValueOnce(analyzeResult()).mockRejectedValueOnce(error);
    const { result } = renderHook(() => useAnalysis());
    act(() => result.current.analyze(file));
    await waitFor(() => expect(result.current.state.status).toBe('success'));
    act(() => result.current.analyze(file));
    await waitFor(() => expect(result.current.state.status).toBe('error'));
    expect(result.current.state.result).toBeNull();
    expect(result.current.state.error).toEqual(expected);
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it('a new upload aborts the pending one, and the old reply is ignored', async () => {
    const first = deferred<ReturnType<typeof analyzeResult>>();
    const second = analyzeResult();
    const spy = vi
      .spyOn(analyzeService, 'analyze')
      .mockImplementationOnce(() => first.promise)
      .mockResolvedValueOnce(second);
    const { result } = renderHook(() => useAnalysis());
    act(() => result.current.analyze(file));
    act(() => result.current.analyze(file));
    const firstSignal = spy.mock.calls[0][2] as AbortSignal;
    expect(firstSignal.aborted).toBe(true);
    await waitFor(() => expect(result.current.state.result).toBe(second));
    await act(async () => first.resolve(analyzeResult())); // a late reply for the old upload
    expect(result.current.state.result).toBe(second);
    expect(result.current.state.generation).toBe(2);
  });

  it('unmounting aborts a pending upload', () => {
    const spy = vi.spyOn(analyzeService, 'analyze').mockImplementation(() => new Promise(() => undefined));
    const { result, unmount } = renderHook(() => useAnalysis());
    act(() => result.current.analyze(file));
    unmount();
    expect((spy.mock.calls[0][2] as AbortSignal).aborted).toBe(true);
  });
});
