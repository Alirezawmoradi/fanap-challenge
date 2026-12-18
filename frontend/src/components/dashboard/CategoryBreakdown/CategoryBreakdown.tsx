import Panel from '../../ui/Panel';
import { fa } from '../../../constants/fa';
import { CATEGORIES, type Category } from '../../../types/api';
import { formatPercentFa, toPersianDigits } from '../../../utils/digits';
import { categoryLabel } from '../../../utils/labels';
import styles from './CategoryBreakdown.module.css';

interface Props {
  /** Only the categories that occur (audit 17): a missing one is 0. */
  counts: Partial<Record<Category, number>>;
  total: number;
}

export default function CategoryBreakdown({ counts, total }: Props) {
  return (
    <Panel className={styles.panel} aria-labelledby="categories-title">
      <h2 id="categories-title" className={styles.title}>
        {fa.categories.title} <span>{fa.categories.unique(toPersianDigits(total))}</span>
      </h2>
      <ul className={styles.list}>
        {CATEGORIES.map((category) => {
          const count = counts[category] ?? 0;
          const share = total > 0 ? Math.min(100, (count / total) * 100) : 0;
          return (
            <li key={category} className={styles.item}>
              <span>{categoryLabel(category)}</span>
              <span className={styles.track} aria-hidden="true">
                <span className={styles.fill} style={{ inlineSize: `${share}%` }} />
              </span>
              <span className={styles.count}>{toPersianDigits(count)}</span>
              <span className={styles.pct}>{formatPercentFa(count, total)}</span>
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
