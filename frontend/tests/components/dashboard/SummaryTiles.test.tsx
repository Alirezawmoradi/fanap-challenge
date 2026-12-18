import { render, screen } from '@testing-library/react';
import SummaryTiles from '../../../src/components/dashboard/SummaryTiles';

describe('SummaryTiles', () => {
  it('shows totals', () => {
    render(<SummaryTiles total={1200} urgent={7} />);
    expect(screen.getByTestId('urgent')).toHaveTextContent('7');
  });
});
