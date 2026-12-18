import { render, screen } from '@testing-library/react';
import CategoryBreakdown from '../../../src/components/dashboard/CategoryBreakdown';

describe('CategoryBreakdown', () => {
  it('renders all six categories when all are present', () => {
    const counts = { delivery: 4, payment: 2, refund: 1, product_quality: 1, account: 1, other: 1 };
    render(<CategoryBreakdown counts={counts} total={10} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(6);
    // Spec 07, decision 24: Persian digits, one decimal («۴۰٫۰٪»); the starter showed "40.0%".
    expect(screen.getByText('۴۰٫۰٪')).toBeInTheDocument();
  });

  // Audit 17: the backend sends only the categories that occur; the starter crashed on a missing one.
  it('shows a missing category as 0 instead of crashing', () => {
    render(<CategoryBreakdown counts={{ delivery: 3 }} total={3} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(6);
    expect(screen.getByText('۱۰۰٫۰٪')).toBeInTheDocument();
    // A missing category out of a non-zero total is 0 with one decimal, as utils/digits' approved 0-of-10 case.
    expect(screen.getAllByText('۰٫۰٪')).toHaveLength(5);
  });

  it('shows ۰٪, not NaN%, when the total is 0', () => {
    render(<CategoryBreakdown counts={{}} total={0} />);
    expect(screen.getAllByText('۰٪')).toHaveLength(6);
    expect(screen.queryByText(/NaN/)).toBeNull();
  });
});
