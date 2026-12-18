import { ApiError, NetworkError, TimeoutError } from '../services/apiErrors';

/** What went wrong, for the UI. `unknown` is kept apart from `network` so a bug in our own code
 *  is never shown to Sara as a connection problem (spec 07, decision 27a). */
export type Failure =
  | { kind: 'api'; status: number; detail: string }
  | { kind: 'timeout' }
  | { kind: 'network' }
  | { kind: 'unknown' };

export function toFailure(error: unknown): Failure {
  if (error instanceof ApiError) return { kind: 'api', status: error.status, detail: error.detail };
  if (error instanceof TimeoutError) return { kind: 'timeout' };
  if (error instanceof NetworkError) return { kind: 'network' };
  return { kind: 'unknown' };
}
