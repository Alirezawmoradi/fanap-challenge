import Panel from '../../ui/Panel';
import { fa } from '../../../constants/fa';
import type { DraftState } from '../../../hooks/useDraft';
import { toPersianDigits } from '../../../utils/digits';
import type { Attention, AttentionRowEntry } from '../../../utils/sortAttention';
import TimeUnknownBlock from '../TimeUnknownBlock';
import AttentionRow from './AttentionRow';
import styles from './AttentionList.module.css';

interface Props {
  attention: Attention;
  slaMinutes: number;
  selectedRow: number | null;
  drafts: Record<number, DraftState>;
  onSelect: (entry: AttentionRowEntry) => void;
  onDraft: (entry: AttentionRowEntry) => void;
}

/** The queue (spec 07, decisions 6-11, 15): most overdue first, then closest to breach.
 *  Every row stays in the DOM, no paging or virtualization: QA counts them against urgent-count
 *  (decision 10). From 1100px up the rows scroll in their own box under the heading (28k). */
export default function AttentionList({ attention, slaMinutes, selectedRow, drafts, onSelect, onDraft }: Props) {
  return (
    <Panel className={styles.panel} aria-labelledby="queue-title">
      <div className={styles.head}>
        <h2 id="queue-title">
          {fa.queue.title} <span className={styles.chip}>{toPersianDigits(attention.rows.length)}</span>
        </h2>
        <small>{fa.queue.order}</small>
      </div>
      <div className={styles.scroll}>
        <TimeUnknownBlock entries={attention.timeUnknown} />
        {attention.rows.length === 0 ? (
          <div className={styles.empty}>
            <span className={styles.emptyRing} aria-hidden="true" />
            <b>{fa.queue.emptyTitle}</b>
            <p>{fa.queue.empty}</p>
          </div>
        ) : (
          <div>
            {attention.rows.map((entry) => (
              <AttentionRow
                key={entry.row}
                entry={entry}
                slaMinutes={slaMinutes}
                selected={entry.row === selectedRow}
                draft={drafts[entry.row]}
                onSelect={() => onSelect(entry)}
                onDraft={() => onDraft(entry)}
              />
            ))}
          </div>
        )}
      </div>
    </Panel>
  );
}
