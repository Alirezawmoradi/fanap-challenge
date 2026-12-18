import { useCallback, useState } from 'react';

interface SelectionState {
  key: number;
  row: number | null;
}

/** The selected attention row, by `row` (spec 07, decision 15a). Cleared by a new upload
 *  (`resetKey`) and when the row leaves the list; nothing is selected on load. */
export function useSelection(resetKey: number, presentRows: readonly number[]) {
  const [stored, setStored] = useState<SelectionState>({ key: resetKey, row: null });
  let state = stored;
  if (state.key !== resetKey || (state.row !== null && !presentRows.includes(state.row))) {
    state = { key: resetKey, row: null };
    setStored(state); // during render, like the other hooks: not one render shows a stale selection
  }

  const select = useCallback((row: number) => setStored({ key: resetKey, row }), [resetKey]);
  const clear = useCallback(() => setStored({ key: resetKey, row: null }), [resetKey]);

  return { selected: state.row, select, clear };
}
