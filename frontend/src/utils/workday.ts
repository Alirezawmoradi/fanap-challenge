// The workday strip's marker (spec 07, 28l). Clock arithmetic only: where the time of day falls in
// 09:00-17:00 Tehran. It knows nothing about weekends or holidays (business time stays in the
// backend), so the strip never says open or closed. Tehran is a fixed UTC+03:30 in 2026 (no DST;
// checked in the backend's business-time tests).
const TEHRAN_OFFSET_MINUTES = 210;
const OPENS = 9 * 60;
const CLOSES = 17 * 60;

/** 0 at or before 09:00 Tehran, 1 at or after 17:00, linear in between. */
export function workdayPosition(epochMs: number): number {
  const minuteOfDay = (((Math.floor(epochMs / 60_000) + TEHRAN_OFFSET_MINUTES) % 1440) + 1440) % 1440;
  return Math.min(1, Math.max(0, (minuteOfDay - OPENS) / (CLOSES - OPENS)));
}
