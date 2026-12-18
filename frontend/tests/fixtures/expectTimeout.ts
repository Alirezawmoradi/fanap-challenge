// Shared by the service tests: a service call is still pending at timeoutMs - 1 and rejects
// with TimeoutError at timeoutMs (spec 07, decision 27).
import { HttpClient, TimeoutError } from '../../src/services/http';
import { hangingFetch } from './fakeFetch';

/** Pending at timeoutMs - 1, TimeoutError at timeoutMs. */
export async function expectTimeout(start: (client: HttpClient) => Promise<unknown>, timeoutMs: number) {
  vi.useFakeTimers();
  const result = start(new HttpClient({ fetch: hangingFetch().fetch })).then(
    () => 'resolved',
    (e: unknown) => e,
  );
  await vi.advanceTimersByTimeAsync(timeoutMs - 1);
  expect(await Promise.race([result, Promise.resolve('pending')])).toBe('pending');
  await vi.advanceTimersByTimeAsync(1);
  expect(await result).toBeInstanceOf(TimeoutError);
}
