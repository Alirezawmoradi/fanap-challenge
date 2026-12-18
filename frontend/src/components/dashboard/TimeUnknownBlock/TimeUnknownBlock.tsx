import { fa } from '../../../constants/fa';
import type { TimeUnknownEntry } from '../../../utils/sortAttention';
import { channelLabel } from '../../../utils/labels';
import styles from './TimeUnknownBlock.module.css';

/** High-severity messages whose received time couldn't be read: outside the attention rows, so
 *  every attention-row keeps an integer minutes attribute (spec 07, decision 7). Hidden when empty. */
export default function TimeUnknownBlock({ entries }: { entries: readonly TimeUnknownEntry[] }) {
  if (entries.length === 0) return null;
  return (
    <div className={styles.block}>
      <span className={styles.q} aria-hidden="true">?</span>
      <div>
        <b>{fa.queue.unknownTitle}</b> · {fa.queue.unknownHint}
        <ul className={styles.list}>
          {entries.map(({ row, message }) => (
            <li key={row} data-testid="time-unknown-row" data-message-id={message.message_id}>
              <span dir="auto">{message.subject || fa.row.noSubject}</span> · {channelLabel(message.channel)} ·{' '}
              <bdi>{message.message_id}</bdi>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
