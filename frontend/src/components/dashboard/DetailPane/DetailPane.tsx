import { useEffect, useRef } from 'react';
import Badge, { type BadgeTone } from '../../ui/Badge';
import Button from '../../ui/Button';
import Panel from '../../ui/Panel';
import Spinner from '../../ui/Spinner';
import { fa } from '../../../constants/fa';
import { useClipboard } from '../../../hooks/useClipboard';
import type { DraftState } from '../../../hooks/useDraft';
import { formatTehranDateTime } from '../../../utils/date';
import { breachLevel, describeMinutesLeft } from '../../../utils/duration';
import { categoryLabel, channelLabel, sourceLabel } from '../../../utils/labels';
import type { AttentionRowEntry } from '../../../utils/sortAttention';
import OrderText from '../OrderText';
import styles from './DetailPane.module.css';

interface Props {
  entry: AttentionRowEntry | null;
  draft: DraftState | undefined;
  /** Goes up on every selection click: focus moves to the heading (decision 15a). */
  focusTick: number;
  onEdit: (text: string) => void;
  onRetry: () => void;
  onClose: () => void;
}

const BADGE: Record<ReturnType<typeof breachLevel>, BadgeTone> = { overdue: 'overdue', near: 'near', normal: 'brand' };

/** The selected row with its draft (decisions 15-19). draft-text, draft-approve and draft-warning
 *  live only here, for the selected row. A blocked or failed draft has no text and no approve. */
export default function DetailPane({ entry, draft, focusTick, onEdit, onRetry, onClose }: Props) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const textRef = useRef<HTMLTextAreaElement>(null);
  const { status: copyStatus, copy, reset } = useClipboard();
  const row = entry?.row ?? null;

  useEffect(() => {
    if (focusTick > 0) headingRef.current?.focus();
  }, [focusTick]);
  useEffect(() => reset(), [row, reset]);

  if (!entry) {
    return (
      <Panel as="aside" className={styles.pane} aria-labelledby="detail-title">
        <div className={styles.placeholder}>
          <h2 id="detail-title" ref={headingRef} tabIndex={-1}>
            {fa.detail.placeholderTitle}
          </h2>
          <p>{fa.detail.placeholder}</p>
        </div>
      </Panel>
    );
  }

  const { message: m, minutesLeft } = entry;
  return (
    <Panel as="aside" raised className={styles.pane} aria-labelledby="detail-title">
      <div className={styles.top}>
        <button type="button" className={styles.close} aria-label={fa.detail.close} onClick={onClose}>
          <span aria-hidden="true">✕</span>
        </button>
        <Badge tone={BADGE[breachLevel(minutesLeft)]}>{describeMinutesLeft(minutesLeft)}</Badge>
        <h2 id="detail-title" ref={headingRef} tabIndex={-1} dir="auto" className={styles.heading}>
          {m.subject || fa.row.noSubject}
        </h2>
        <dl className={styles.facts}>
          {m.order_ref && (
            <div>
              <dt>{fa.detail.facts.order}</dt>
              <dd>
                <bdi>{m.order_ref}</bdi>
              </dd>
            </div>
          )}
          <div>
            <dt>{fa.detail.facts.channel}</dt>
            <dd>{channelLabel(m.channel)}</dd>
          </div>
          <div>
            <dt>{fa.detail.facts.category}</dt>
            <dd title={m.category_source}>
              {categoryLabel(m.category)} · {sourceLabel(m.category_source)}
            </dd>
          </div>
          <div>
            <dt>{fa.detail.facts.received}</dt>
            <dd className={styles.num}>{formatTehranDateTime(m.received_at)}</dd>
          </div>
        </dl>
      </div>
      <div className={styles.body} dir="auto">
        <OrderText text={m.body} />
      </div>
      <div className={styles.draft}>
        {draft === undefined && <p className={styles.hint}>{fa.detail.hint}</p>}

        {draft?.status === 'loading' && (
          <p className={styles.hint}>
            <Spinner /> {fa.detail.writing}
          </p>
        )}

        {draft?.status === 'ready' && (
          <>
            <div className={styles.draftHead}>
              <label htmlFor="draft-text">
                <b>{fa.detail.draftTitle}</b>
              </label>
              <span className={styles.lang}>{fa.detail.language[draft.language]}</span>
            </div>
            <textarea
              id="draft-text"
              ref={textRef}
              data-testid="draft-text"
              className={styles.textarea}
              dir={draft.language === 'fa' ? 'rtl' : 'ltr'}
              value={draft.text}
              onChange={(e) => {
                onEdit(e.target.value);
                reset();
              }}
            />
            <div className={styles.footer}>
              <span className={styles.safe}>{fa.detail.safe}</span>
              <span className={styles.actions}>
                {copyStatus === 'copied' && <span className={styles.copied}>✓ {fa.detail.copied}</span>}
                {copyStatus === 'manual' && <span className={styles.manual}>{fa.detail.manualCopy}</span>}
                <Button
                  data-testid="draft-approve"
                  disabled={!draft.text.trim()}
                  onClick={() => void copy(draft.text, textRef.current)}
                >
                  {fa.detail.approve}
                </Button>
              </span>
            </div>
          </>
        )}

        {draft?.status === 'blocked' && (
          <div className={styles.warning} data-testid="draft-warning" role="alert">
            <div className={styles.warningHead}>{fa.detail.blockedTitle}</div>
            <div className={styles.warningBody}>
              <ul>
                {draft.warnings.map((w, i) => (
                  <li key={i}>
                    {w.text}
                    {w.code && <code className={styles.code}>{w.code}</code>}
                  </li>
                ))}
              </ul>
              <p>{fa.detail.writeYourself}</p>
              {draft.retryable && (
                <Button variant="outline" onClick={onRetry}>
                  {fa.detail.retry}
                </Button>
              )}
            </div>
          </div>
        )}

        {draft?.status === 'error' && (
          <div className={styles.warning} data-testid="draft-warning" role="alert">
            <div className={styles.warningHead}>{fa.detail.failedTitle}</div>
            <div className={styles.warningBody}>
              <p>{fa.detail.errors[draft.kind]}</p>
              <p>{fa.detail.writeYourself}</p>
              <Button variant="outline" onClick={onRetry}>
                {fa.detail.retry}
              </Button>
            </div>
          </div>
        )}
      </div>
    </Panel>
  );
}
