import type { Draft, Message } from '../types/api';
import { httpClient, type HttpClient } from './http';

/** The backend's draft timeout is 20 s, well under nginx's 120 s. */
export const DRAFT_TIMEOUT_MS = 30_000;

export type DraftRequest = Pick<Message, 'message_id' | 'customer_id' | 'subject' | 'body'>;

export function createDraftService(client: HttpClient) {
  return {
    /** One draft, only ever on Sara's click. Sends exactly the four contract fields. */
    request(message: DraftRequest, signal?: AbortSignal): Promise<Draft> {
      const { message_id, customer_id, subject, body } = message;
      return client.post<Draft>('/api/draft', { message_id, customer_id, subject, body }, { timeoutMs: DRAFT_TIMEOUT_MS, signal });
    },
  };
}

export const draftService = createDraftService(httpClient);
