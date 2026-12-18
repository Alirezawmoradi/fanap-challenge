import type { AttentionTimeItem, Message } from '../types/api';

export type AttentionTime = Pick<AttentionTimeItem, 'row' | 'needs_attention' | 'business_minutes_left'>;

export interface AttentionRowEntry {
  row: number; // index in messages[]
  message: Message;
  minutesLeft: number;
}

export interface TimeUnknownEntry {
  row: number;
  message: Message;
}

export interface Attention {
  rows: AttentionRowEntry[]; // the attention-row elements, in display order
  timeUnknown: TimeUnknownEntry[]; // the separate «زمان نامشخص» block
  overdueCount: number; // urgent-count: rows with minutes <= 0
}

function receivedTime(m: Message): number {
  // Parsed, not compared as strings: "…Z" and "…+03:30" must order by the real instant.
  const t = m.received_at ? Date.parse(m.received_at) : NaN;
  return Number.isNaN(t) ? Number.POSITIVE_INFINITY : t;
}

/** The attention list, the time-unknown block and urgent-count from one source (spec 07, 6-8):
 *  most overdue first, then closest to breach; ties by received time, then row. */
export function buildAttention(messages: readonly Message[], times: readonly AttentionTime[]): Attention {
  const rows: AttentionRowEntry[] = [];
  const timeUnknown: TimeUnknownEntry[] = [];
  for (const t of times) {
    const message = messages[t.row];
    if (!message || !t.needs_attention) continue;
    if (t.business_minutes_left === null) timeUnknown.push({ row: t.row, message });
    else rows.push({ row: t.row, message, minutesLeft: t.business_minutes_left });
  }
  rows.sort(
    (a, b) =>
      a.minutesLeft - b.minutesLeft || receivedTime(a.message) - receivedTime(b.message) || a.row - b.row,
  );
  timeUnknown.sort((a, b) => a.row - b.row);
  return { rows, timeUnknown, overdueCount: rows.filter((r) => r.minutesLeft <= 0).length };
}
