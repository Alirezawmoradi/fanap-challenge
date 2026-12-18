import { useCallback, useEffect, useReducer, useRef } from 'react';
import api from '../services/api';
import { AbortedError } from '../services/apiErrors';
import type { AnalyzeResult } from '../types/api';
import { toFailure, type Failure } from '../utils/errors';

export interface AnalysisState {
  status: 'idle' | 'loading' | 'success' | 'error';
  result: AnalyzeResult | null;
  error: Failure | null;
  /** Goes up when an upload starts; drafts and the live refresh reset on it. */
  generation: number;
}

type Action =
  | { type: 'start'; generation: number }
  | { type: 'success'; result: AnalyzeResult }
  | { type: 'failure'; error: Failure };

const initial: AnalysisState = { status: 'idle', result: null, error: null, generation: 0 };

function reducer(state: AnalysisState, action: Action): AnalysisState {
  switch (action.type) {
    case 'start':
      return { status: 'loading', result: null, error: null, generation: action.generation };
    case 'success':
      return { ...state, status: 'success', result: action.result };
    case 'failure': // the previous result stays cleared (spec 07, decision 26)
      return { ...state, status: 'error', result: null, error: action.error };
  }
}

/** Upload an export with the browser's now (spec 07, addition A); a new upload aborts the old one. */
export function useAnalysis() {
  const [state, dispatch] = useReducer(reducer, initial);
  const controllerRef = useRef<AbortController | null>(null);
  const generationRef = useRef(0);

  const analyze = useCallback((file: File) => {
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const generation = ++generationRef.current;
    dispatch({ type: 'start', generation });
    api.analyze(file, new Date(Date.now()).toISOString(), controller.signal).then(
      (result) => {
        if (generationRef.current === generation) dispatch({ type: 'success', result });
      },
      (error: unknown) => {
        if (generationRef.current !== generation || error instanceof AbortedError) return;
        dispatch({ type: 'failure', error: toFailure(error) });
      },
    );
  }, []);

  useEffect(() => () => controllerRef.current?.abort(), []);

  return { state, analyze };
}
