import type { AnalyzeResult } from '../types/api';
import { httpClient, type HttpClient } from './http';

/** The backend's 90 s LLM budget plus parsing; just over nginx's 120 s, so nginx answers first. */
export const ANALYZE_TIMEOUT_MS = 125_000;

export function createAnalyzeService(client: HttpClient) {
  return {
    /** Upload an export; `now` is the browser's clock, so the first paint is already right. */
    analyze(file: File, now: string, signal?: AbortSignal): Promise<AnalyzeResult> {
      const form = new FormData();
      form.append('file', file);
      return client.post<AnalyzeResult>('/api/analyze', form, { query: { now }, timeoutMs: ANALYZE_TIMEOUT_MS, signal });
    },
  };
}

export const analyzeService = createAnalyzeService(httpClient);
