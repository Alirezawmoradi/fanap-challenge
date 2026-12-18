import Collapsible from '../../ui/Collapsible';
import { fa } from '../../../constants/fa';
import type { AnalyzeWarning } from '../../../types/api';
import { formatTehranClock } from '../../../utils/date';
import { toPersianDigits } from '../../../utils/digits';
import styles from './NoticesBand.module.css';

interface Props {
  warnings: readonly AnalyzeWarning[];
  lastUpdated: number | null;
  refreshFailed: boolean;
}

/** llm_fallback lines, the collapsed file warnings (decision 14) and the live-refresh line (decision 4). */
export default function NoticesBand({ warnings, lastUpdated, refreshFailed }: Props) {
  const fallback = warnings.filter((w) => w.code === 'llm_fallback');
  const other = warnings.filter((w) => w.code !== 'llm_fallback');
  const time = lastUpdated === null ? '' : formatTehranClock(lastUpdated);
  return (
    <div className={styles.band}>
      {fallback.map((w, i) => (
        <span key={i} className={styles.fallback}>
          {fa.notices.fallback(
            toPersianDigits(w.message_ids?.length ?? 0),
            (w.reason && fa.notices.reasons[w.reason]) || fa.notices.reasons.error,
          )}
        </span>
      ))}
      {other.length > 0 && (
        <Collapsible summary={fa.notices.fileWarnings(toPersianDigits(other.length))}>
          <ul className={styles.warnings}>
            {other.map((w, i) => (
              <li key={i}>
                {fa.notices.codes[w.code] ?? <span dir="ltr">{w.message}</span>}
                {w.message_ids && w.message_ids.length > 0 && (
                  <span className={styles.ids}>
                    {w.message_ids.map((id) => (
                      <bdi key={id}>{id}</bdi>
                    ))}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </Collapsible>
      )}
      <span className={styles.live}>
        <i aria-hidden="true" />
        {refreshFailed ? null : fa.notices.live(time)}
        {/* Polite and only filled on failure: the minute tick itself is never announced (28a, 28c). */}
        <span aria-live="polite" className={styles.failed}>
          {refreshFailed ? fa.notices.refreshFailed(time) : ''}
        </span>
      </span>
    </div>
  );
}
