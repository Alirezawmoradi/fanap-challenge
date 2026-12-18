import type { AttentionCandidate, AttentionTimesResult } from '../types/api';
import { httpClient, type HttpClient } from './http';

export const ATTENTION_TIMEOUT_MS = 10_000;

export function createAttentionService(client: HttpClient) {
  return {
    /** Business minutes at the browser's `now` for the upload's candidates, echoed as given. No LLM. */
    times(now: string, items: readonly AttentionCandidate[], signal?: AbortSignal): Promise<AttentionTimesResult> {
      return client.post<AttentionTimesResult>('/api/attention-times', { now, items }, { timeoutMs: ATTENTION_TIMEOUT_MS, signal });
    },
  };
}

export const attentionService = createAttentionService(httpClient);
