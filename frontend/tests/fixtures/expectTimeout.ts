// Shared by the services test: an endpoint call is still pending at timeoutMs - 1 and rejects
// with TimeoutError at timeoutMs (spec 07, decision 27).
import { Api } from '../../src/services/api';
import { TimeoutError } from '../../src/services/apiErrors';
import { hangingFetch } from './fakeFetch';

/** Pending at timeoutMs - 1, TimeoutError at timeoutMs. */
export async function expectTimeout(start: (api: Api) => Promise<unknown>, timeoutMs: number) {
  vi.useFakeTimers();
  const result = start(new Api('/api', hangingFetch().fetch)).then(
    () => 'resolved',
    (e: unknown) => e,
  );
  await vi.advanceTimersByTimeAsync(timeoutMs - 1);
  expect(await Promise.race([result, Promise.resolve('pending')])).toBe('pending');
  await vi.advanceTimersByTimeAsync(1);
  expect(await result).toBeInstanceOf(TimeoutError);
}
