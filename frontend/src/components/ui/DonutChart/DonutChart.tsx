import type { ReactNode } from 'react';
import { cx } from '../../../utils/cx';
import styles from './DonutChart.module.css';

export type DonutTone = 'overdue' | 'near' | 'within';

export interface DonutSegment {
  key: string;
  value: number;
  tone: DonutTone;
}

export interface DonutChartProps {
  segments: readonly DonutSegment[];
  size?: number;
  thickness?: number;
  /** Rendered over the middle, outside the aria-hidden SVG, so it stays readable. */
  centre?: ReactNode;
  className?: string;
}

/** Segments sized by their share of the total; an empty track when the total is 0. */
export default function DonutChart({ segments, size = 168, thickness = 16, centre, className }: DonutChartProps) {
  const r = (size - thickness) / 2;
  const circumference = 2 * Math.PI * r;
  const total = segments.reduce((sum, s) => sum + Math.max(0, s.value), 0);
  let start = 0;
  return (
    <div className={cx(styles.donut, className)} style={{ inlineSize: size, blockSize: size }}>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} className={styles.svg} aria-hidden="true">
        <circle className={styles.track} cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={thickness} />
        {total > 0 &&
          segments.map((s) => {
            const length = (Math.max(0, s.value) / total) * circumference;
            const offset = -start;
            start += length;
            if (length <= 0) return null;
            return (
              <circle
                key={s.key}
                className={cx(styles.arc, styles[s.tone])}
                cx={size / 2}
                cy={size / 2}
                r={r}
                fill="none"
                strokeWidth={thickness}
                strokeDasharray={`${length} ${circumference}`}
                strokeDashoffset={offset}
              />
            );
          })}
      </svg>
      {centre !== undefined && <div className={styles.centre}>{centre}</div>}
    </div>
  );
}
