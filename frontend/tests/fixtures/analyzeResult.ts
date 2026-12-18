// A small analyze reply shaped like the backend's (backend/app/analysis.py, include_details=True).
import type { AnalyzeResult, AttentionTimeItem, Message } from '../../src/types/api';

export function message(row: number, overrides: Partial<Message> = {}): Message {
  return {
    message_id: `M${row}`,
    category: 'payment',
    is_urgent: false,
    order_ref: null,
    duplicate_of: null,
    customer_id: `C${row}`,
    channel: 'app',
    received_at: '2026-10-26T06:00:00Z',
    answered_at: null,
    subject: 'Charged twice',
    body: 'I was charged twice',
    severity: 'high',
    high_severity: true,
    severity_llm: 'high',
    severity_disagreement: false,
    category_source: 'seed',
    severity_hint: 'high',
    needs_attention: true,
    business_minutes_left: 30,
    ...overrides,
  };
}

/** Row 0: 30 min left. Row 1: overdue by 10. Row 2: time unknown. Row 3: not high, not a candidate.
 *  Values as the upload computed them at T0 = 2026-10-26T07:00:00Z. */
export function analyzeResult(): AnalyzeResult {
  const messages = [
    message(0, { business_minutes_left: 30, received_at: '2026-10-26T06:30:00Z' }),
    message(1, { business_minutes_left: -10, received_at: '2026-10-26T05:20:00Z', is_urgent: true }),
    message(2, { business_minutes_left: null, received_at: null as unknown as string }),
    message(3, { high_severity: false, severity: 'normal', needs_attention: false, business_minutes_left: null }),
  ];
  return {
    total_unique_messages: 4,
    category_counts: { payment: 4 } as AnalyzeResult['category_counts'],
    urgent_message_ids: ['M1'],
    messages,
    warnings: [],
    sla_business_minutes: 120,
    attention_candidates: [0, 1, 2].map((row) => ({
      row,
      message_id: messages[row].message_id,
      received_at: messages[row].received_at,
      first_answered_at: null,
    })),
  };
}

export const T0 = Date.parse('2026-10-26T07:00:00Z');

/** An attention-times reply in the backend's shape. */
export function timesReply(now: number, items: Array<[row: number, minutes: number | null, needs?: boolean]>) {
  return {
    now: new Date(now).toISOString().replace('.000Z', 'Z'),
    items: items.map(([row, minutes, needs = true]): AttentionTimeItem => ({
      row,
      message_id: `M${row}`,
      needs_attention: needs,
      business_minutes_left: needs ? minutes : null,
    })),
  };
}
