import type { ReactNode } from 'react';
import { cx } from '../../../utils/cx';
import styles from './ProgressRing.module.css';

export type RingTone = 'overdue' | 'near' | 'within' | 'neutral';

export interface ProgressRingProps {
  /** Share filled, 0-1 (clamped). */
  value: number;
  tone?: RingTone;
  size?: number;
  thickness?: number;
  /** Shown in the middle; hidden from assistive tech with the ring. */
  children?: ReactNode;
  className?: string;
}

/** A data ring, decorative for assistive tech: its meaning must also be given as text nearby. */
export default function ProgressRing({ value, tone = 'neutral', size = 52, thickness = 5, children, className }: ProgressRingProps) {
  const r = (size - thickness) / 2;
  const circumference = 2 * Math.PI * r;
  const filled = Math.min(1, Math.max(0, Number.isFinite(value) ? value : 0)) * circumference;
  return (
    <span className={cx(styles.ring, styles[tone], className)} style={{ inlineSize: size, blockSize: size }} aria-hidden="true">
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} className={styles.svg}>
        <circle className={styles.track} cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={thickness} />
        {filled > 0 && (
          <circle
            className={styles.arc}
            cx={size / 2}
            cy={size / 2}
            r={r}
            fill="none"
            strokeWidth={thickness}
            strokeDasharray={`${filled} ${circumference}`}
            strokeLinecap={filled < circumference ? 'round' : 'butt'}
          />
        )}
      </svg>
      {children !== undefined && <span className={styles.centre}>{children}</span>}
    </span>
  );
}
