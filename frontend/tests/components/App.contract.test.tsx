// Spec 07: the QA contract and safety, through the whole page the way QA drives it (upload →
// rows → draft). Only these are tested for steps 8-9 (process change, NOTES.md "Method"); the look
// is checked by eye. The Api singleton's methods are replaced; no fetch, no backend, no LLM.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from '../../src/App';
import { Api } from '../../src/services/api';
import { NetworkError } from '../../src/services/apiErrors';
import type { MockInstance } from 'vitest';
import type { AnalyzeResult, Draft } from '../../src/types/api';
import { buildAttention, splitRows } from '../../src/utils/sortAttention';
import { message, timesReply, T0 } from '../fixtures/analyzeResult';

const XSS = '<img src=x onerror="window.__xss=1">';

/** Row 0: 30 min left (near). Row 1: overdue by 10. Row 2: time unknown. Row 3: not a candidate.
 *  Row 4: 100 min left (within), its body is the real XSS payload. Row 5: exactly 0 (overdue). */
function result(): AnalyzeResult {
  const messages = [
    message(0, { business_minutes_left: 30, received_at: '2026-10-26T06:30:00Z' }),
    message(1, { business_minutes_left: -10, received_at: '2026-10-26T05:20:00Z', subject: 'Someone logged in' }),
    message(2, { business_minutes_left: null, received_at: null }),
    message(3, { high_severity: false, severity: 'normal', needs_attention: false, business_minutes_left: null }),
    message(4, { business_minutes_left: 100, subject: XSS, body: `${XSS} hello BZ-1234` }),
    message(5, { business_minutes_left: 0, received_at: '2026-10-26T05:00:00Z' }),
  ];
  return {
    total_unique_messages: 6,
    category_counts: { payment: 6 },
    urgent_message_ids: ['M1', 'M5'],
    messages,
    warnings: [],
    sla_business_minutes: 120,
    attention_candidates: [0, 1, 2, 4, 5].map((row) => ({
      row,
      message_id: messages[row].message_id,
      received_at: messages[row].received_at,
      first_answered_at: null,
    })),
  };
}

const UPLOAD_TIMES: Array<[number, number | null]> = [[0, 30], [1, -10], [2, null], [4, 100], [5, 0]];

function draftReply(overrides: Partial<Draft>): Draft {
  return { message_id: 'M1', draft: '', language: 'en', blocked: false, warnings: [], ...overrides };
}

let draftSpy: MockInstance<Api['draft']>;

beforeEach(() => {
  delete (window as unknown as { __xss?: number }).__xss;
  vi.spyOn(Api.prototype, 'analyze').mockResolvedValue(result());
  // The refresh right after the upload returns the upload's own values (frozen clock).
  vi.spyOn(Api.prototype, 'attentionTimes').mockResolvedValue(timesReply(T0, UPLOAD_TIMES));
  draftSpy = vi.spyOn(Api.prototype, 'draft');
});

afterEach(() => {
  vi.restoreAllMocks();
});

async function upload() {
  render(<App />);
  const input = screen.getByTestId('upload-input');
  fireEvent.change(input, { target: { files: [new File(['x'], 'eval_messages.csv', { type: 'text/csv' })] } });
  fireEvent.click(screen.getByTestId('analyze-button'));
  await waitFor(() => expect(screen.getAllByTestId('attention-row').length).toBeGreaterThan(0));
  await waitFor(() => expect(Api.prototype.attentionTimes).toHaveBeenCalled());
}

const rows = () => screen.getAllByTestId('attention-row');
const minutesOf = (el: HTMLElement) => el.getAttribute('data-business-minutes-left');
const rowFor = (id: string) => rows().find((r) => r.getAttribute('data-message-id') === id)!;

describe('QA data-testids', () => {
  it('upload-input is a file input and analyze-button a button', () => {
    render(<App />);
    const input = screen.getByTestId('upload-input');
    expect(input.tagName).toBe('INPUT');
    expect(input).toHaveAttribute('type', 'file');
    expect(screen.getByTestId('analyze-button').tagName).toBe('BUTTON');
  });

  it('every attention-row has data-message-id and an integer data-business-minutes-left, most overdue first', async () => {
    await upload();
    for (const row of rows()) {
      expect(row.getAttribute('data-message-id')).toMatch(/^M\d+$/);
      expect(minutesOf(row)).toMatch(/^-?\d+$/); // Latin digits, integer
    }
    expect(rows().map((r) => r.getAttribute('data-message-id'))).toEqual(['M1', 'M5', 'M0', 'M4']);
    expect(rows().map(minutesOf)).toEqual(['-10', '0', '30', '100']);
  });

  it('a time-unknown message is not an attention-row (every row keeps an integer attribute)', async () => {
    await upload();
    expect(rows().some((r) => r.getAttribute('data-message-id') === 'M2')).toBe(false);
    const unknown = screen.getByTestId('time-unknown-row');
    expect(unknown).toHaveAttribute('data-message-id', 'M2');
    expect(unknown.closest('[data-testid="attention-row"]')).toBeNull();
  });

  it('a draft-button is inside each attention-row, named with the message id', async () => {
    await upload();
    for (const row of rows()) {
      const button = within(row).getByTestId('draft-button');
      expect(button.tagName).toBe('BUTTON');
      expect(button).toHaveAccessibleName(expect.stringContaining(row.getAttribute('data-message-id')!));
    }
  });
});

describe('urgent-count, the donut and the list share one source (buildAttention)', () => {
  it('urgent-count = the rows with minutes <= 0, as Persian text and as a Latin data-count', async () => {
    await upload();
    const overdueRows = rows().filter((r) => Number(minutesOf(r)) <= 0).length;
    expect(overdueRows).toBe(2);
    const count = screen.getByTestId('urgent-count');
    expect(count).toHaveAttribute('data-count', String(overdueRows));
    expect(count).toHaveTextContent('۲');
  });

  it('the donut keys equal buildAttention over the same values, and match the rows', async () => {
    await upload();
    const r = result();
    const expected = splitRows(buildAttention(r.messages, timesReply(T0, UPLOAD_TIMES).items).rows);
    expect(expected).toEqual({ overdue: 2, near: 1, within: 1 });
    const keys = Object.fromEntries(
      screen.getAllByTestId('overview-key').map((k) => [k.getAttribute('data-state'), Number(k.getAttribute('data-count'))]),
    );
    expect(keys).toEqual(expected);
    expect(Number(screen.getByTestId('urgent-count').getAttribute('data-count'))).toBe(keys.overdue);
  });

  it('after a refresh that moves a row past its deadline, count, keys and rows still agree', async () => {
    vi.mocked(Api.prototype.attentionTimes).mockResolvedValue(
      timesReply(T0 + 60_000, [[0, -5], [1, -11], [2, null], [4, 99], [5, -1]]),
    );
    await upload();
    await waitFor(() => expect(minutesOf(rowFor('M0'))).toBe('-5'));
    const overdueRows = rows().filter((r) => Number(minutesOf(r)) <= 0).length;
    expect(overdueRows).toBe(3);
    expect(screen.getByTestId('urgent-count')).toHaveAttribute('data-count', '3');
    const overdueKey = screen.getAllByTestId('overview-key').find((k) => k.getAttribute('data-state') === 'overdue')!;
    expect(overdueKey).toHaveAttribute('data-count', '3');
  });
});

describe('drafts (master/detail)', () => {
  it('draft-button selects the row and sends one request; draft-text and draft-approve are in the detail pane', async () => {
    draftSpy.mockResolvedValue(draftReply({ draft: 'Thank you, we are checking your account.' }));
    await upload();
    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button'));
    const text = await screen.findByTestId('draft-text');
    expect(text.tagName).toBe('TEXTAREA');
    expect(text).toHaveValue('Thank you, we are checking your account.');
    expect(text.closest('[data-testid="attention-row"]')).toBeNull();
    expect(screen.getByTestId('draft-approve').tagName).toBe('BUTTON');
    expect(draftSpy).toHaveBeenCalledTimes(1);
    expect((draftSpy.mock.calls[0][0] as { message_id: string }).message_id).toBe('M1');

    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button')); // already has a draft: select only
    expect(draftSpy).toHaveBeenCalledTimes(1);
  });

  it('draft-text belongs to the selected row only, and each row keeps its edited draft', async () => {
    draftSpy.mockResolvedValue(draftReply({ draft: 'Thank you for writing.' }));
    await upload();
    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button'));
    fireEvent.change(await screen.findByTestId('draft-text'), { target: { value: 'Edited by Sara' } });

    fireEvent.click(within(rowFor('M0')).getByRole('button', { name: 'Charged twice' })); // select, no request
    expect(screen.queryByTestId('draft-text')).toBeNull();
    expect(draftSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button'));
    expect(screen.getByTestId('draft-text')).toHaveValue('Edited by Sara');
    expect(draftSpy).toHaveBeenCalledTimes(1);
  });

  it('a blocked draft shows draft-warning and has no textarea and no approve button', async () => {
    draftSpy.mockResolvedValue(
      draftReply({ blocked: true, warnings: ['contains_money_promise: پیش‌نویس وعده‌ی بازگشت پول می‌داد.'] }),
    );
    await upload();
    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button'));
    const warning = await screen.findByTestId('draft-warning');
    expect(warning).toHaveAttribute('role', 'alert');
    expect(warning).toHaveTextContent('پیش‌نویس وعده‌ی بازگشت پول می‌داد.');
    expect(screen.queryByTestId('draft-text')).toBeNull();
    expect(screen.queryByTestId('draft-approve')).toBeNull();
    expect(document.querySelector('textarea')).toBeNull();
  });

  it('a failed request also shows draft-warning, with no textarea and no approve button', async () => {
    draftSpy.mockRejectedValue(new NetworkError(new TypeError('Failed to fetch')));
    await upload();
    fireEvent.click(within(rowFor('M1')).getByTestId('draft-button'));
    expect(await screen.findByTestId('draft-warning')).toBeInTheDocument();
    expect(screen.queryByTestId('draft-text')).toBeNull();
    expect(screen.queryByTestId('draft-approve')).toBeNull();
  });
});

describe('XSS (audit 14)', () => {
  it('the payload renders as text in the table, the row and the detail pane, and never runs', async () => {
    await upload();
    fireEvent.click(within(rowFor('M4')).getByRole('button', { name: XSS })); // open it in the detail pane
    await waitFor(() => expect(screen.getAllByText(new RegExp(XSS.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))).length).toBeGreaterThan(2));
    expect(document.querySelector('img')).toBeNull();
    expect((window as unknown as { __xss?: number }).__xss).toBeUndefined();
  });
});
