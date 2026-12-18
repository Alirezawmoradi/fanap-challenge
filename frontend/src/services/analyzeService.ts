import type { AnalyzeResult } from '../types/api';

export async function analyze(file: File, now?: string): Promise<AnalyzeResult> {
  const form = new FormData();
  form.append('file', file);
  const qs = now ? `?now=${encodeURIComponent(now)}` : '';
  const res = await fetch(`/api/analyze${qs}`, { method: 'POST', body: form });
  if (!res.ok) {
    throw new Error(`Analyze failed (${res.status}): ${await res.text()}`);
  }
  return res.json();
}
