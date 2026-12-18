import { useEffect, useMemo, useState } from 'react';
import api from '../services/api';
import { AbortedError } from '../services/apiErrors';
import type { AnalyzeResult } from '../types/api';
import { buildAttention, type Attention, type AttentionTime } from '../utils/sortAttention';

/** Live refresh period: the brief asks for at least once a minute. */
export const REFRESH_INTERVAL_MS = 60_000;

interface LiveState {
  forResult: AnalyzeResult | null;
  times: AttentionTime[];
  lastUpdated: number | null; // when the values on screen were computed
  refreshFailed: boolean;
}

/** The upload's own values, computed at the browser's now it was sent with (addition A). */
function fromUpload(result: AnalyzeResult | null): LiveState {
  if (!result) return { forResult: null, times: [], lastUpdated: null, refreshFailed: false };
  const times = result.attention_candidates.map(({ row }) => ({
    row,
    needs_attention: result.messages[row]?.needs_attention ?? false,
    business_minutes_left: result.messages[row]?.business_minutes_left ?? null,
  }));
  return { forResult: result, times, lastUpdated: Date.now(), refreshFailed: false };
}

export interface LiveAttention {
  attention: Attention;
  lastUpdated: number | null;
  refreshFailed: boolean;
}

/** Keeps the attention list live: refresh right after the upload, every minute and when the tab
 *  comes back, with the browser's Date.now(). Only /api/attention-times: no LLM (spec 07, 1-4). */
export function useLiveAttention(result: AnalyzeResult | null): LiveAttention {
  const [stored, setStored] = useState(() => fromUpload(result));
  // A new upload resets during render, so not even one render shows the old upload's rows.
  let live = stored;
  if (stored.forResult !== result) {
    live = fromUpload(result);
    setStored(live);
  }

  useEffect(() => {
    if (!result) return;
    let active = true;
    let current: AbortController | null = null;

    const refresh = () => {
      current?.abort(); // a newer refresh wins; the older reply is discarded
      const controller = new AbortController();
      current = controller;
      const sentAt = Date.now();
      api.attentionTimes(new Date(sentAt).toISOString(), result.attention_candidates, controller.signal).then(
        (reply) => {
          if (!active || current !== controller) return;
          setStored((s) => (s.forResult === result ? { ...s, times: reply.items, lastUpdated: sentAt, refreshFailed: false } : s));
        },
        (error: unknown) => {
          if (!active || current !== controller || error instanceof AbortedError) return;
          setStored((s) => (s.forResult === result ? { ...s, refreshFailed: true } : s)); // keep the values
        },
      );
    };
    const onVisibility = () => {
      if (document.visibilityState === 'visible') refresh();
    };

    refresh();
    const timer = setInterval(refresh, REFRESH_INTERVAL_MS);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener('visibilitychange', onVisibility);
      current?.abort();
    };
  }, [result]);

  const attention = useMemo(() => buildAttention(result?.messages ?? [], live.times), [result, live.times]);
  return { attention, lastUpdated: live.lastUpdated, refreshFailed: live.refreshFailed };
}
