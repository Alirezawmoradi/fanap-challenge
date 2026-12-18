// Spec 07, decisions 6-8: the attention rows, the time-unknown block and urgent-count all come
// from one pure function over the messages and the latest attention-times items.
import { buildAttention, splitRows, type AttentionTime } from '../../src/utils/sortAttention';
import type { Message } from '../../src/types/api';

function msg(row: number, received_at: string | null, message_id = `M${row}`): Message {
  return { message_id, received_at } as Message; // only the fields buildAttention reads
}

const messages: Message[] = [
  msg(0, '2026-10-26T06:00:00Z'),
  msg(1, '2026-10-26T06:10:00Z'),
  msg(2, null),
  msg(3, '2026-10-26T06:00:00Z'),
  msg(4, '2026-10-26T05:50:00Z'),
  msg(5, '2026-10-26T06:20:00Z'),
  msg(6, '2026-10-26T06:10:00Z'),
];

const times: AttentionTime[] = [
  { row: 0, needs_attention: true, business_minutes_left: 30 },
  { row: 1, needs_attention: true, business_minutes_left: -10 },
  { row: 2, needs_attention: true, business_minutes_left: null }, // time unknown
  { row: 3, needs_attention: false, business_minutes_left: null }, // answered by now
  { row: 4, needs_attention: true, business_minutes_left: -10 }, // same minutes as row 1, received earlier
  { row: 5, needs_attention: true, business_minutes_left: 0 },
  { row: 6, needs_attention: true, business_minutes_left: -10 }, // same minutes and time as row 1: by row
];

describe('buildAttention', () => {
  it('sorts most overdue first, then received_at, then row; splits off time unknown; counts overdue', () => {
    const result = buildAttention(messages, times);
    expect(result.rows.map((r) => [r.row, r.minutesLeft])).toEqual([
      [4, -10],
      [1, -10],
      [6, -10],
      [5, 0],
      [0, 30],
    ]);
    expect(result.rows[0].message).toBe(messages[4]);
    expect(result.timeUnknown.map((r) => r.row)).toEqual([2]);
    expect(result.overdueCount).toBe(4); // -10, -10, -10 and 0; not the time-unknown one
  });

  it('urgent-count equals the rows with minutes <= 0', () => {
    const result = buildAttention(messages, times);
    expect(result.overdueCount).toBe(result.rows.filter((r) => r.minutesLeft <= 0).length);
  });

  it('keeps rows that share a message_id apart, by row', () => {
    const same = [msg(0, '2026-10-26T06:00:00Z', 'MD'), msg(1, '2026-10-26T06:10:00Z', 'MD')];
    const result = buildAttention(same, [
      { row: 1, needs_attention: true, business_minutes_left: 70 },
      { row: 0, needs_attention: true, business_minutes_left: 60 },
    ]);
    expect(result.rows.map((r) => [r.row, r.message.message_id, r.minutesLeft])).toEqual([
      [0, 'MD', 60],
      [1, 'MD', 70],
    ]);
  });

  it('breaks minute ties by the real received time, not by the string', () => {
    // 09:35+03:30 is 06:05Z, earlier than 06:10Z, but sorts after it as a string
    const mixed = [msg(0, '2026-10-26T06:10:00+00:00'), msg(1, '2026-10-26T09:35:00+03:30'), msg(2, '2026-10-26T06:07:00Z')];
    const result = buildAttention(mixed, [
      { row: 0, needs_attention: true, business_minutes_left: -5 },
      { row: 1, needs_attention: true, business_minutes_left: -5 },
      { row: 2, needs_attention: true, business_minutes_left: -5 },
    ]);
    expect(result.rows.map((r) => r.row)).toEqual([1, 2, 0]); // 06:05Z, 06:07Z, 06:10Z
  });

  it('orders the time-unknown block by row', () => {
    const result = buildAttention([msg(0, null), msg(1, null)], [
      { row: 1, needs_attention: true, business_minutes_left: null },
      { row: 0, needs_attention: true, business_minutes_left: null },
    ]);
    expect(result.timeUnknown.map((r) => r.row)).toEqual([0, 1]);
  });

  it('ignores an item whose row is not in messages', () => {
    const result = buildAttention([msg(0, '2026-10-26T06:00:00Z')], [
      { row: 5, needs_attention: true, business_minutes_left: -1 },
    ]);
    expect(result).toEqual({ rows: [], timeUnknown: [], overdueCount: 0 });
  });

  it('is empty for no items', () => {
    expect(buildAttention(messages, [])).toEqual({ rows: [], timeUnknown: [], overdueCount: 0 });
  });

  it('does not change its inputs', () => {
    const before = JSON.stringify(times);
    buildAttention(messages, times);
    expect(JSON.stringify(times)).toBe(before);
  });
});

// Spec 07, 28m [v3]: the donut's split comes from the same function as the rows and urgent-count.
describe('buildAttention split', () => {
  it('splits the rows into overdue (<= 0), near breach (1-30) and within deadline (> 30)', () => {
    const ms = [0, 1, 2, 3, 4, 5].map((r) => msg(r, '2026-10-26T06:00:00Z'));
    const result = buildAttention(ms, [
      { row: 0, needs_attention: true, business_minutes_left: 31 },
      { row: 1, needs_attention: true, business_minutes_left: 30 },
      { row: 2, needs_attention: true, business_minutes_left: 1 },
      { row: 3, needs_attention: true, business_minutes_left: 0 },
      { row: 4, needs_attention: true, business_minutes_left: -5 },
      { row: 5, needs_attention: true, business_minutes_left: null }, // time unknown: in none of the three
    ]);
    const split = splitRows(result.rows);
    expect(split).toEqual({ overdue: 2, near: 2, within: 1 });
    expect(split.overdue).toBe(result.overdueCount);
    expect(split.overdue + split.near + split.within).toBe(result.rows.length);
  });
});
