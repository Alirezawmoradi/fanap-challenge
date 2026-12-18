import { fa } from '../constants/fa';

// Display only: business time is computed by the backend. Built from parts so the layout doesn't
// depend on the ICU version's separators.
const TEHRAN = 'Asia/Tehran';

const dateTimeFormat = new Intl.DateTimeFormat('fa-IR-u-ca-persian-nu-arabext', {
  timeZone: TEHRAN,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

const clockFormat = new Intl.DateTimeFormat('fa-IR-u-nu-arabext', {
  timeZone: TEHRAN,
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
});

function part(parts: Intl.DateTimeFormatPart[], type: Intl.DateTimeFormatPartTypes): string {
  return parts.find((p) => p.type === type)?.value ?? '';
}

/** Jalali date and time in Tehran, «۱۴۰۵/۰۸/۰۴ ۱۰:۳۰»; «نامشخص» for a missing or unreadable value. */
export function formatTehranDateTime(iso: string | null): string {
  if (!iso) return fa.unknown;
  const time = Date.parse(iso);
  if (Number.isNaN(time)) return fa.unknown;
  const p = dateTimeFormat.formatToParts(time);
  return `${part(p, 'year')}/${part(p, 'month')}/${part(p, 'day')} ${part(p, 'hour')}:${part(p, 'minute')}`;
}

/** Tehran wall-clock time, «۱۰:۴۲», for "last updated" (spec 07, decision 4). */
export function formatTehranClock(epochMs: number): string {
  const p = clockFormat.formatToParts(epochMs);
  return `${part(p, 'hour')}:${part(p, 'minute')}`;
}
