import { fa } from '../constants/fa';
import { NEAR_BREACH_MINUTES } from '../constants/thresholds';
import { toPersianDigits } from './digits';

export type BreachLevel = 'overdue' | 'near' | 'normal';

/** Colour state of a countdown: 0 or less is overdue (exactly 120 minutes waited counts). */
export function breachLevel(minutesLeft: number): BreachLevel {
  if (minutesLeft <= 0) return 'overdue';
  if (minutesLeft <= NEAR_BREACH_MINUTES) return 'near';
  return 'normal';
}

/** Business hours and minutes, never days: «۳ ساعت و ۵ دقیقه», «۱ ساعت», «۲۵ دقیقه». */
export function hoursAndMinutes(total: number): string {
  const h = Math.floor(total / 60);
  const m = total % 60;
  const parts: string[] = [];
  if (h > 0) parts.push(fa.duration.hours(toPersianDigits(h)));
  if (m > 0 || h === 0) parts.push(fa.duration.minutes(toPersianDigits(m)));
  return parts.join(fa.duration.and);
}

/** Countdown text for business minutes left (spec 07, decision 9). */
export function describeMinutesLeft(minutesLeft: number): string {
  if (minutesLeft === 0) return fa.duration.dueNow;
  if (minutesLeft > 0) return hoursAndMinutes(minutesLeft) + fa.duration.leftSuffix;
  return hoursAndMinutes(-minutesLeft) + fa.duration.overdueSuffix;
}
