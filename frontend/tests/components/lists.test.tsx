// Spec 07, decisions 10 and 25 [lists]: the attention list keeps every row in the DOM (QA counts
// them against urgent-count); the messages table is paged 25 rows at a time. Driven through the
// whole page as in App.contract.test.tsx: the Api singleton's methods are replaced, no fetch, no LLM.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import App from '../../src/App';
import { Api } from '../../src/services/api';
import type { AnalyzeResult } from '../../src/types/api';
import { message, timesReply, T0 } from '../fixtures/analyzeResult';

const COUNT = 60; // more than two table pages, and more rows than any page or window would hold

/** 60 high-severity, unanswered messages, row i with i - 10 business minutes left (10 overdue). */
function result(): AnalyzeResult {
  const messages = Array.from({ length: COUNT }, (_, i) => message(i, { business_minutes_left: i - 10 }));
  return {
    total_unique_messages: COUNT,
    category_counts: { payment: COUNT },
    urgent_message_ids: [],
    messages,
    warnings: [],
    sla_business_minutes: 120,
    attention_candidates: messages.map((m, row) => ({
      row,
      message_id: m.message_id,
      received_at: m.received_at,
      first_answered_at: null,
    })),
  };
}

beforeEach(() => {
  vi.spyOn(Api.prototype, 'analyze').mockResolvedValue(result());
  vi.spyOn(Api.prototype, 'attentionTimes').mockResolvedValue(
    timesReply(
      T0,
      Array.from({ length: COUNT }, (_, i): [number, number] => [i, i - 10]),
    ),
  );
});

afterEach(() => {
  vi.restoreAllMocks();
});

async function upload() {
  fireEvent.change(screen.getByTestId('upload-input'), {
    target: { files: [new File(['x'], 'eval_messages.csv', { type: 'text/csv' })] },
  });
  fireEvent.click(screen.getByTestId('analyze-button'));
  await waitFor(() => expect(screen.getAllByTestId('attention-row').length).toBeGreaterThan(0));
  await waitFor(() => expect(Api.prototype.attentionTimes).toHaveBeenCalled());
}

const tableRows = () => within(screen.getByRole('table')).getAllByRole('row').slice(1); // minus the header
const pager = () => screen.getByRole('navigation', { name: 'صفحه‌های جدول پیام‌ها' });
const next = () => within(pager()).getByRole('button', { name: 'بعدی' });
const previous = () => within(pager()).getByRole('button', { name: 'قبلی' });

describe('attention list: no pagination, no virtualization', () => {
  it('every one of the 60 attention rows is in the DOM, and urgent-count counts the overdue ones', async () => {
    render(<App />);
    await upload();
    expect(screen.getAllByTestId('attention-row')).toHaveLength(COUNT);
    expect(screen.getByTestId('urgent-count')).toHaveAttribute('data-count', '11'); // minutes -10..0
  });
});

describe('messages table: 25 rows per page', () => {
  it('shows the first 25 rows, page 1 of 3 and the range, with previous disabled', async () => {
    render(<App />);
    await upload();
    expect(tableRows()).toHaveLength(25);
    expect(within(tableRows()[0]).getByText('M0')).toBeInTheDocument();
    expect(within(pager()).getByText('صفحه‌ی ۱ از ۳')).toBeInTheDocument();
    expect(within(pager()).getByText('نمایش ۱ تا ۲۵ از ۶۰')).toBeInTheDocument();
    expect(previous()).toBeDisabled();
    expect(next()).toBeEnabled();
  });

  it('next and previous move one page; next is disabled on the last page', async () => {
    render(<App />);
    await upload();
    fireEvent.click(next());
    expect(within(tableRows()[0]).getByText('M25')).toBeInTheDocument();
    expect(within(pager()).getByText('صفحه‌ی ۲ از ۳')).toBeInTheDocument();
    expect(within(pager()).getByText('نمایش ۲۶ تا ۵۰ از ۶۰')).toBeInTheDocument();
    expect(previous()).toBeEnabled();

    fireEvent.click(next());
    expect(tableRows()).toHaveLength(10);
    expect(within(pager()).getByText('نمایش ۵۱ تا ۶۰ از ۶۰')).toBeInTheDocument();
    expect(next()).toBeDisabled();

    fireEvent.click(previous());
    expect(within(tableRows()[0]).getByText('M25')).toBeInTheDocument();
  });

  it('the page buttons are native buttons', async () => {
    render(<App />);
    await upload();
    expect(next().tagName).toBe('BUTTON');
    expect(previous().tagName).toBe('BUTTON');
  });

  it('a new upload goes back to page 1', async () => {
    render(<App />);
    await upload();
    fireEvent.click(next());
    expect(within(pager()).getByText('صفحه‌ی ۲ از ۳')).toBeInTheDocument();

    await upload();
    await waitFor(() => expect(within(pager()).getByText('صفحه‌ی ۱ از ۳')).toBeInTheDocument());
    expect(within(tableRows()[0]).getByText('M0')).toBeInTheDocument();
    expect(previous()).toBeDisabled();
  });
});
