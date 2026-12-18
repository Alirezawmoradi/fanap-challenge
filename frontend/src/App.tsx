import { useCallback, useMemo, useState } from 'react';
import Banner from './components/ui/Banner';
import Spinner from './components/ui/Spinner';
import AttentionList from './components/dashboard/AttentionList';
import DetailPane from './components/dashboard/DetailPane';
import Footer from './components/dashboard/Footer';
import MessagesTable from './components/dashboard/MessagesTable';
import NoticesBand from './components/dashboard/NoticesBand';
import Overview from './components/dashboard/Overview';
import TopBar from './components/dashboard/TopBar';
import { fa } from './constants/fa';
import { useAnalysis } from './hooks/useAnalysis';
import { useDraft } from './hooks/useDraft';
import { useLiveAttention } from './hooks/useLiveAttention';
import { useSelection } from './hooks/useSelection';
import type { DraftRequest } from './services/api';
import type { Message } from './types/api';
import type { Failure } from './utils/errors';
import { splitRows, type AttentionRowEntry } from './utils/sortAttention';
import styles from './App.module.css';

const draftRequest = (m: Message): DraftRequest => ({
  message_id: m.message_id,
  customer_id: m.customer_id,
  subject: m.subject,
  body: m.body,
});

function UploadError({ error }: { error: Failure }) {
  return (
    <Banner tone="error" role="alert">
      <b>{fa.upload.failed}</b>
      {error.kind === 'api' ? (
        <small className={styles.detail} dir="ltr">
          {error.detail}
        </small>
      ) : (
        <small className={styles.detail}>{fa.upload[error.kind]}</small>
      )}
    </Banner>
  );
}

/** Layout and wiring only (spec 07, architecture): logic lives in the hooks. */
export default function App() {
  const { state, analyze } = useAnalysis();
  const result = state.result;
  const { attention, lastUpdated, refreshFailed } = useLiveAttention(result);
  const { drafts, request, edit } = useDraft(state.generation);
  const presentRows = useMemo(() => attention.rows.map((r) => r.row), [attention]);
  const { selected, select, clear } = useSelection(state.generation, presentRows);
  const [focusTick, setFocusTick] = useState(0);

  // One source for every number: rows, urgent-count and the donut (28m).
  const split = useMemo(() => splitRows(attention.rows), [attention]);
  const selectedEntry = attention.rows.find((r) => r.row === selected) ?? null;

  const onSelect = useCallback(
    (entry: AttentionRowEntry) => {
      select(entry.row);
      setFocusTick((t) => t + 1);
    },
    [select],
  );
  // draft-button: select, and request only if this row has no draft yet (decision 15).
  const onDraft = (entry: AttentionRowEntry) => {
    onSelect(entry);
    if (drafts[entry.row] === undefined) request(entry.row, draftRequest(entry.message));
  };

  return (
    <>
      <TopBar onAnalyze={analyze} loading={state.status === 'loading'} />
      <main className={styles.wrap}>
        {state.status === 'idle' && <p className={styles.hint}>{fa.app.hint}</p>}
        {state.status === 'loading' && (
          <p className={styles.hint}>
            <Spinner /> {fa.upload.loading}
          </p>
        )}
        {state.status === 'error' && state.error && <UploadError error={state.error} />}
        {result && (
          <>
            <Overview
              split={split}
              slaMinutes={result.sla_business_minutes}
              totalUnique={result.total_unique_messages}
              categoryCounts={result.category_counts}
            />
            <NoticesBand warnings={result.warnings} lastUpdated={lastUpdated} refreshFailed={refreshFailed} />
            <div className={styles.work}>
              <AttentionList
                attention={attention}
                slaMinutes={result.sla_business_minutes}
                selectedRow={selected}
                drafts={drafts}
                onSelect={onSelect}
                onDraft={onDraft}
              />
              <DetailPane
                entry={selectedEntry}
                draft={selectedEntry ? drafts[selectedEntry.row] : undefined}
                focusTick={focusTick}
                onEdit={(text) => selectedEntry && edit(selectedEntry.row, text)}
                onRetry={() => selectedEntry && request(selectedEntry.row, draftRequest(selectedEntry.message))}
                onClose={clear}
              />
            </div>
            {/* Keyed by the upload: a new upload starts the table again on page 1 (decision 25). */}
            <MessagesTable key={state.generation} messages={result.messages} />
          </>
        )}
        <Footer />
      </main>
    </>
  );
}
