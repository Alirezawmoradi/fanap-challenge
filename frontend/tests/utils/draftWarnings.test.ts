// Spec 07, decisions 16-17: a blocked draft shows each warning's Persian sentence with its code;
// retry is not offered where it can't help. Warning strings: generated from the backend.
import { isRetryable, parseDraftWarning } from '../../src/utils/draftWarnings';
import { DRAFT_WARNINGS, type DraftWarningCode } from '../fixtures/draftWarnings';

const CODES = Object.keys(DRAFT_WARNINGS) as DraftWarningCode[];

describe('parseDraftWarning', () => {
  it('knows all 16 backend codes', () => {
    expect(CODES).toHaveLength(16);
  });

  it.each(CODES)('splits %s into its code and Persian sentence', (code) => {
    const parsed = parseDraftWarning(DRAFT_WARNINGS[code]);
    expect(parsed.code).toBe(code);
    expect(parsed.text).toBe(DRAFT_WARNINGS[code].slice(code.length + 2));
    expect(parsed.text).not.toContain(code);
  });

  it('gives the exact sentence for contains_amount', () => {
    expect(parseDraftWarning(DRAFT_WARNINGS.contains_amount)).toEqual({
      code: 'contains_amount',
      text: 'پیش‌نویس شامل مبلغ بود و نمایش داده نشد. لطفاً پاسخ را خودتان بنویسید.',
    });
  });

  it('splits at the first ": " only', () => {
    expect(parseDraftWarning('contains_html: a: b')).toEqual({ code: 'contains_html', text: 'a: b' });
  });

  it.each(['Something went wrong', 'Error 500: upstream', 'Contains_Html: x', ': x'])(
    'a warning without a code prefix is shown whole: %s',
    (warning) => {
      expect(parseDraftWarning(warning)).toEqual({ code: null, text: warning });
    },
  );
});

describe('isRetryable', () => {
  it.each(['llm_not_configured', 'llm_auth', 'empty_message'] as const)('no retry for %s', (code) => {
    expect(isRetryable([code])).toBe(false);
  });

  it.each(CODES.filter((c) => !['llm_not_configured', 'llm_auth', 'empty_message'].includes(c)))(
    'retry offered for %s',
    (code) => {
      expect(isRetryable([code])).toBe(true);
    },
  );

  it('no retry when any warning rules it out', () => {
    expect(isRetryable(['contains_amount', 'llm_auth'])).toBe(false);
  });

  it('retry offered for an unknown or missing code (it may be transient)', () => {
    expect(isRetryable([null])).toBe(true);
  });
});
