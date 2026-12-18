// Mirrors the backend responses (backend/app/analysis.py build_report, attention.py, drafts.py).
export const CATEGORIES = [
  'delivery',
  'payment',
  'refund',
  'product_quality',
  'account',
  'other',
] as const;

export type Category = (typeof CATEGORIES)[number];

export type CategorySource = 'llm' | 'cache' | 'seed' | 'rules';

export interface Message {
  message_id: string;
  category: Category;
  is_urgent: boolean;
  order_ref: string | null;
  duplicate_of: string | null;
  customer_id: string;
  channel: string;
  received_at: string | null; // null when unreadable ("time unknown", spec 02)
  answered_at: string | null;
  subject: string;
  body: string;
  severity: string | null;
  high_severity: boolean;
  severity_llm: string | null;
  severity_disagreement: boolean;
  category_source: CategorySource;
  severity_hint: string | null;
  needs_attention: boolean;
  business_minutes_left: number | null;
}

export interface AnalyzeWarning {
  code: string;
  message: string;
  message_ids?: string[];
  reason?: string;
}

/** One high-severity original, echoed back to /api/attention-times as is (spec 07, decision 1). */
export interface AttentionCandidate {
  row: number;
  message_id: string;
  received_at: string | null;
  first_answered_at: string | null;
}

export interface AnalyzeResult {
  total_unique_messages: number;
  category_counts: Partial<Record<Category, number>>; // only the categories that occur (audit 17)
  urgent_message_ids: string[];
  messages: Message[];
  warnings: AnalyzeWarning[];
  attention_candidates: AttentionCandidate[];
  /** The SLA the backend computed every countdown with (spec 07, decision 5a). */
  sla_business_minutes: number;
}

/** One result of /api/attention-times; `row` is the index in messages[]. */
export interface AttentionTimeItem {
  row: number;
  message_id: string;
  needs_attention: boolean;
  business_minutes_left: number | null;
}

export interface AttentionTimesResult {
  now: string;
  items: AttentionTimeItem[];
}

export interface Draft {
  message_id: string;
  draft: string;
  language: 'fa' | 'en';
  blocked: boolean;
  warnings: string[];
}
