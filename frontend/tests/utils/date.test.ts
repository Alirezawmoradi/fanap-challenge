// Spec 07, decisions 4 and 10: Jalali date and time in Tehran, display only.
// Tehran is UTC+03:30 all year (no DST since 1402). 1405/01/01 = 2026-03-21; 1405/06/01 = 2026-08-23;
// 1405/08/01 = 2026-10-23.
import { formatTehranClock, formatTehranDateTime } from '../../src/utils/date';

describe('formatTehranDateTime', () => {
  it.each([
    ['2026-10-26T07:00:00Z', '۱۴۰۵/۰۸/۰۴ ۱۰:۳۰'],
    ['2026-03-21T05:30:00Z', '۱۴۰۵/۰۱/۰۱ ۰۹:۰۰'], // Nowruz, 09:00 Tehran
    ['2026-08-23T20:30:00Z', '۱۴۰۵/۰۶/۰۲ ۰۰:۰۰'], // still 08-23 in UTC, already the next day in Tehran
  ])('%s -> %s', (iso, expected) => {
    expect(formatTehranDateTime(iso)).toBe(expected);
  });

  it.each([null, '', 'yesterday'])('unknown or unreadable (%s) -> نامشخص', (value) => {
    expect(formatTehranDateTime(value)).toBe('نامشخص');
  });
});

describe('formatTehranClock', () => {
  it('shows hours and minutes in Tehran with Persian digits', () => {
    expect(formatTehranClock(Date.parse('2026-10-26T07:12:00Z'))).toBe('۱۰:۴۲');
    expect(formatTehranClock(Date.parse('2026-10-26T20:45:00Z'))).toBe('۰۰:۱۵');
  });
});
