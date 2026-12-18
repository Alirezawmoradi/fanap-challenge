// Draft warnings arrive as "<code>: <Persian sentence>" (spec 06, decision 18; spec 07, decision 16).

export interface DraftWarning {
  code: string | null; // null: no code prefix, the whole string is shown
  text: string;
}

const CODE_PREFIX = /^([a-z_]+): /;

/** Splits at the first ": " after a lowercase code; anything else is shown whole. */
export function parseDraftWarning(warning: string): DraftWarning {
  const match = CODE_PREFIX.exec(warning);
  return match ? { code: match[1], text: warning.slice(match[0].length) } : { code: null, text: warning };
}

/** Codes where another click can't help, so no retry is offered (spec 07, decision 17). */
const NO_RETRY = new Set(['llm_not_configured', 'llm_auth', 'empty_message']);

export function isRetryable(codes: ReadonlyArray<string | null>): boolean {
  return !codes.some((code) => code !== null && NO_RETRY.has(code));
}
