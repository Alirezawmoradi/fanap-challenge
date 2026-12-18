import { useCallback, useEffect, useRef, useState } from 'react';
import api, { type DraftRequest } from '../services/api';
import { AbortedError } from '../services/apiErrors';
import type { Draft } from '../types/api';
import { isRetryable, parseDraftWarning, type DraftWarning } from '../utils/draftWarnings';
import { toFailure } from '../utils/errors';

export type DraftState =
  | { status: 'loading' }
  | { status: 'ready'; text: string; language: Draft['language'] }
  // No text at all when blocked: an unsafe draft can't be shown or copied (spec 07, decision 16).
  | { status: 'blocked'; warnings: DraftWarning[]; retryable: boolean }
  | { status: 'error'; kind: 'api' | 'timeout' | 'network' | 'unknown' | 'invalid'; retryable: true };

function fromReply(reply: Draft): DraftState {
  if (reply.blocked) {
    const warnings = reply.warnings.map(parseDraftWarning);
    return { status: 'blocked', warnings, retryable: isRetryable(warnings.map((w) => w.code)) };
  }
  // The contract says an unblocked draft is non-empty; an empty one is an error, not an empty textarea.
  if (!reply.draft.trim()) return { status: 'error', kind: 'invalid', retryable: true };
  return { status: 'ready', text: reply.draft, language: reply.language };
}

/** Drafts per attention row (by `row`, not message_id), only on click. `resetKey` is the upload
 *  generation: a new upload clears every draft and aborts pending requests (spec 07, 15-19). */
export function useDraft(resetKey: number) {
  const [drafts, setDrafts] = useState<Record<number, DraftState>>({});
  const [draftsKey, setDraftsKey] = useState(resetKey);
  const pending = useRef(new Map<number, AbortController>());

  if (draftsKey !== resetKey) {
    setDraftsKey(resetKey);
    setDrafts({});
  }

  useEffect(() => {
    const requests = pending.current;
    return () => {
      requests.forEach((controller) => controller.abort());
      requests.clear();
    };
  }, [resetKey]);

  const request = useCallback((row: number, message: DraftRequest) => {
    if (pending.current.has(row)) return; // one request per row at a time
    const controller = new AbortController();
    pending.current.set(row, controller);
    setDrafts((d) => ({ ...d, [row]: { status: 'loading' } }));

    const settle = (next: DraftState | null) => {
      if (pending.current.get(row) !== controller) return; // reset or replaced: drop it
      pending.current.delete(row);
      if (next) setDrafts((d) => ({ ...d, [row]: next }));
    };
    api.draft(message, controller.signal).then(
      (reply) => settle(fromReply(reply)),
      (error: unknown) =>
        settle(error instanceof AbortedError ? null : { status: 'error', kind: toFailure(error).kind, retryable: true }),
    );
  }, []);

  const edit = useCallback((row: number, text: string) => {
    setDrafts((d) => {
      const current = d[row];
      return current?.status === 'ready' ? { ...d, [row]: { ...current, text } } : d;
    });
  }, []);

  return { drafts, request, edit };
}
