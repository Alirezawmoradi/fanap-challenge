import DonutChart from '../../ui/DonutChart';
import { fa } from '../../../constants/fa';
import { NEAR_BREACH_MINUTES } from '../../../constants/thresholds';
import type { Category } from '../../../types/api';
import { toPersianDigits } from '../../../utils/digits';
import { hoursAndMinutes } from '../../../utils/duration';
import type { AttentionSplit } from '../../../utils/sortAttention';
import CategoryBreakdown from '../CategoryBreakdown';
import styles from './Overview.module.css';

interface Props {
  /** splitRows over buildAttention's rows: the same source as the list and urgent-count (28m). */
  split: AttentionSplit;
  slaMinutes: number;
  totalUnique: number;
  categoryCounts: Partial<Record<Category, number>>;
}

const KEYS = ['overdue', 'near', 'within'] as const;

export default function Overview({ split, slaMinutes, totalUnique, categoryCounts }: Props) {
  const total = split.overdue + split.near + split.within;
  return (
    <section className={styles.overview} aria-label={fa.overview.label}>
      <DonutChart
        segments={KEYS.map((key) => ({ key, value: split[key], tone: key }))}
        centre={
          <div>
            {/* urgent-count = overdue attention rows (decision 8); data-count in Latin digits for QA. */}
            <b className={styles.count} data-testid="urgent-count" data-count={split.overdue}>
              {toPersianDigits(split.overdue)}
            </b>
            <span className={styles.centreLabel}>{fa.overview.centre}</span>
          </div>
        }
      />
      <div className={styles.headline}>
        <h1>{fa.overview.headline(toPersianDigits(split.overdue), hoursAndMinutes(slaMinutes))}</h1>
        <p>
          {fa.overview.summary(
            toPersianDigits(total),
            toPersianDigits(split.near),
            hoursAndMinutes(NEAR_BREACH_MINUTES),
          )}
        </p>
        <div className={styles.keys}>
          {KEYS.map((key) => (
            <span key={key} className={styles.key} data-testid="overview-key" data-state={key} data-count={split[key]}>
              <i className={styles[key]} aria-hidden="true" />
              {fa.overview.keys[key]} <b>{toPersianDigits(split[key])}</b>
            </span>
          ))}
        </div>
      </div>
      <CategoryBreakdown counts={categoryCounts} total={totalUnique} />
    </section>
  );
}
