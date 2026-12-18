import Panel from '../../ui/Panel';
import { fa } from '../../../constants/fa';
import type { Message } from '../../../types/api';
import { cx } from '../../../utils/cx';
import { formatTehranDateTime } from '../../../utils/date';
import { toPersianDigits } from '../../../utils/digits';
import { categoryLabel, channelLabel, sourceLabel } from '../../../utils/labels';
import OrderText from '../OrderText';
import styles from './MessagesTable.module.css';

const MAX_ROWS = 200;

/** Every row of the export (decision 25). Customer text is React text only (audit 14). */
export default function MessagesTable({ messages }: { messages: readonly Message[] }) {
  const rows = messages.slice(0, MAX_ROWS);
  const c = fa.table.columns;
  return (
    <Panel className={styles.panel} aria-labelledby="table-title">
      <div className={styles.head}>
        <h2 id="table-title">{fa.table.title}</h2>
        {messages.length > MAX_ROWS && (
          <span>{fa.table.showing(toPersianDigits(MAX_ROWS), toPersianDigits(messages.length))}</span>
        )}
      </div>
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th>{c.id}</th>
              <th>{c.received}</th>
              <th>{c.channel}</th>
              <th>{c.category}</th>
              <th>{c.severity}</th>
              <th>{c.subject}</th>
              <th>{c.body}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((m, i) => (
              // By position: an export can repeat a message_id (duplicate_message_id warning).
              <tr key={i}>
                <td>
                  <bdi>{m.message_id}</bdi>
                </td>
                <td className={styles.num}>{formatTehranDateTime(m.received_at)}</td>
                <td>{channelLabel(m.channel)}</td>
                <td title={m.category_source}>
                  {categoryLabel(m.category)} <span className={styles.muted}>· {sourceLabel(m.category_source)}</span>
                </td>
                <td className={styles.nowrap}>
                  <i className={cx(styles.dot, m.high_severity && styles.high)} aria-hidden="true" />
                  {m.high_severity ? fa.table.severity.high : fa.table.severity.normal}
                </td>
                <td dir="auto" className={styles.subject}>
                  {m.subject}
                </td>
                {m.duplicate_of ? (
                  <td className={styles.muted}>
                    {fa.table.duplicateOf}
                    <bdi>{m.duplicate_of}</bdi>
                  </td>
                ) : (
                  <td dir="auto" className={styles.text}>
                    <OrderText text={m.body} />
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
