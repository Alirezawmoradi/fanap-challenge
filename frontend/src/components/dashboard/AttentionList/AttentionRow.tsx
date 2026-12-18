import Badge from '../../ui/Badge';
import Button from '../../ui/Button';
import { fa } from '../../../constants/fa';
import type { DraftState } from '../../../hooks/useDraft';
import { cx } from '../../../utils/cx';
import { formatTehranDateTime } from '../../../utils/date';
import { breachLevel } from '../../../utils/duration';
import { categoryLabel, channelLabel, sourceLabel } from '../../../utils/labels';
import type { AttentionRowEntry } from '../../../utils/sortAttention';
import OrderText from '../OrderText';
import Countdown from './Countdown';
import SlaRing from './SlaRing';
import styles from './AttentionList.module.css';

interface Props {
  entry: AttentionRowEntry;
  slaMinutes: number;
  selected: boolean;
  draft: DraftState | undefined;
  onSelect: () => void;
  onDraft: () => void;
}

export default function AttentionRow({ entry, slaMinutes, selected, draft, onSelect, onDraft }: Props) {
  const { message: m, minutesLeft } = entry;
  const level = breachLevel(minutesLeft);
  const loading = draft?.status === 'loading';
  return (
    <article
      data-testid="attention-row"
      data-message-id={m.message_id}
      data-business-minutes-left={minutesLeft}
      aria-current={selected ? 'true' : undefined}
      className={cx(styles.row, styles[level], selected && styles.selected)}
    >
      <SlaRing minutesLeft={minutesLeft} slaMinutes={slaMinutes} />
      <Countdown minutesLeft={minutesLeft} />
      <div className={styles.msg}>
        <h3 className={styles.subject}>
          <button type="button" className={styles.subjectButton} dir="auto" onClick={onSelect}>
            {m.subject || fa.row.noSubject}
          </button>
          {m.severity_disagreement && <Badge tone="info">{fa.row.disagreement}</Badge>}
        </h3>
        <p className={styles.preview} dir="auto">
          <OrderText text={m.body} />
        </p>
        <div className={styles.meta}>
          <span className={styles.category} title={m.category_source}>
            {categoryLabel(m.category)} <span>· {sourceLabel(m.category_source)}</span>
          </span>
          <span>{channelLabel(m.channel)}</span>
          <span className={styles.num}>{formatTehranDateTime(m.received_at)}</span>
          {m.order_ref && <bdi>{m.order_ref}</bdi>}
        </div>
      </div>
      <div className={styles.go}>
        <Button
          variant="outline"
          data-testid="draft-button"
          aria-label={fa.row.draftAria(m.message_id)}
          disabled={loading}
          onClick={onDraft}
        >
          {loading ? fa.row.drafting : fa.row.draft}
        </Button>
        {draft?.status === 'ready' && <span className={styles.draftState}>{fa.row.draftReady}</span>}
        {(draft?.status === 'blocked' || draft?.status === 'error') && (
          <span className={styles.draftState}>{fa.row.draftProblem}</span>
        )}
      </div>
    </article>
  );
}
