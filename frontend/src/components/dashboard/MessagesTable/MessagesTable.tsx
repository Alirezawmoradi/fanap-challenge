import { useState } from 'react';
import Pagination from '../../ui/Pagination';
import Panel from '../../ui/Panel';
import { fa } from '../../../constants/fa';
import type { Message } from '../../../types/api';
import { cx } from '../../../utils/cx';
import { formatTehranDateTime } from '../../../utils/date';
import { toPersianDigits } from '../../../utils/digits';
import { paginate } from '../../../utils/pagination';
import { categoryLabel, channelLabel, sourceLabel } from '../../../utils/labels';
import OrderText from '../OrderText';
import styles from './MessagesTable.module.css';

const PAGE_SIZE = 25;

/** Every row of the export, 25 per page (decision 25). Customer text is React text only (audit 14).
 *  App keys this component by the upload, so a new upload starts again on page 1. */
export default function MessagesTable({ messages }: { messages: readonly Message[] }) {
  const [requestedPage, setPage] = useState(1);
  const { page, pageCount, start, end } = paginate(messages.length, requestedPage, PAGE_SIZE);
  const rows = messages.slice(start, end);
  const c = fa.table.columns;
  const p = fa.table.pages;
  return (
    <Panel className={styles.panel} aria-labelledby="table-title">
      <div className={styles.head}>
        <h2 id="table-title">{fa.table.title}</h2>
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
              <tr key={start + i}>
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
      {pageCount > 1 && (
        <Pagination
          page={page}
          pageCount={pageCount}
          onPageChange={setPage}
          label={p.label}
          previousLabel={p.previous}
          nextLabel={p.next}
          pageText={p.page(toPersianDigits(page), toPersianDigits(pageCount))}
          rangeText={p.range(toPersianDigits(start + 1), toPersianDigits(end), toPersianDigits(messages.length))}
        />
      )}
    </Panel>
  );
}
