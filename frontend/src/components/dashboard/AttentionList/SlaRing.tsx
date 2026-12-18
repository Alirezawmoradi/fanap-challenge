import ProgressRing, { type RingTone } from '../../ui/ProgressRing';
import { toPersianDigits } from '../../../utils/digits';
import { breachLevel } from '../../../utils/duration';
import { slaUsedFraction } from '../../../utils/sla';

const TONE: Record<ReturnType<typeof breachLevel>, RingTone> = { overdue: 'overdue', near: 'near', normal: 'within' };

/** Share of the SLA used (28i); hidden from assistive tech, the countdown text says the same. */
export default function SlaRing({ minutesLeft, slaMinutes, size }: { minutesLeft: number; slaMinutes: number; size?: number }) {
  return (
    <ProgressRing value={slaUsedFraction(minutesLeft, slaMinutes)} tone={TONE[breachLevel(minutesLeft)]} size={size}>
      {minutesLeft < 0 ? '!' : toPersianDigits(minutesLeft)}
    </ProgressRing>
  );
}
